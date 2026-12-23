# SPDX-License-Identifier: Apache-2.0
"""Opérations sur les bandes : combiner, séparer, retirer, nodata."""

from typing import TYPE_CHECKING, Any

import numpy as np
from duckdb import DuckDBPyConnection
from pydantic import Field, field_validator

from app.pipelines.errors import PipelineRuntimeError
from app.pipelines.ops.raster_processing.base import (
    _OUT_TYPES,
    MAX_BANDS,
    _blocks,
    _copy,
    _derive_per_row,
    _emit_table,
    _fits,
    _item_rows,
    _ItemColumn,
    _no_clash,
    _RowError,
    _Run,
    _same_grid,
    _write,
)

if TYPE_CHECKING:
    from app.pipelines.connector_runtime import SecretResolver

# ------------------------------------------------------------------ band operations


class TransformRasterBandCombineParams(_ItemColumn):
    """Empile en un seul raster multi-bandes les bandes des rasters de toutes les lignes
    (rasters coïncidents : même grille ; au plus 16 bandes au total ; type = le plus large)."""

    nodata: float | None = None


def execute_band_combine(
    conn: DuckDBPyConnection,
    *,
    input_view: str,
    view_name: str,
    params: dict[str, Any],
    secret_resolver: "SecretResolver | None" = None,
    preview: bool = False,
    input_srid: int | None = None,
):
    p = TransformRasterBandCombineParams.model_validate(params)
    op = "transform.rasterBandCombine"
    cols, rows = _item_rows(conn, input_view, p.itemColumn, op)
    _no_clash(op, cols, list(_OUT_TYPES))
    ids = [i for _, i in rows if i]
    if len(ids) < 2:
        raise PipelineRuntimeError(f"{op}: au moins deux rasters sont nécessaires")
    with _Run(op, secret_resolver, preview) as run:
        opened = [run.open(i) for i in ids]
        dss = [d for d, _ in opened]
        try:
            for d in dss[1:]:
                _same_grid(dss[0], d)
        except _RowError as exc:
            raise PipelineRuntimeError(f"{op}: {exc}") from exc
        total = sum(d.count for d in dss)
        if total > MAX_BANDS:
            raise PipelineRuntimeError(f"{op}: plus de {MAX_BANDS} bandes au total")
        dtype = str(np.result_type(*[np.dtype(d.dtypes[0]) for d in dss]))
        nd = p.nodata if p.nodata is not None else dss[0].nodata
        if not _fits(nd, dtype):
            raise PipelineRuntimeError(f"{op}: nodata incompatible avec le type {dtype}")
        out_path = run.path()
        with _write(out_path, dss[0], count=total, dtype=dtype, nodata=nd) as out:
            for win in _blocks(dss[0].width, dss[0].height):
                run.tick()
                parts = [
                    np.ma.filled(
                        d.read(window=win, masked=True).astype(dtype), nd if nd is not None else 0
                    )
                    for d in dss
                ]
                out.write(np.concatenate(parts, axis=0), window=win)
        try:
            res = run.publish(out_path, p.title, [a.limit_collection_id for _, a in opened])
        except _RowError as exc:
            raise PipelineRuntimeError(f"{op}: {exc}") from exc
    _emit_table(
        conn, view_name, [res], {k: v for k, v in _OUT_TYPES.items() if k != "raster_error"}
    )


class TransformRasterBandSeparateParams(_ItemColumn):
    """Sépare le raster de chaque ligne en un raster mono-bande par bande : une ligne de sortie
    par (raster, bande) avec `raster_band`."""


def execute_band_separate(
    conn: DuckDBPyConnection,
    *,
    input_view: str,
    view_name: str,
    params: dict[str, Any],
    secret_resolver: "SecretResolver | None" = None,
    preview: bool = False,
    input_srid: int | None = None,
) -> None:
    p = TransformRasterBandSeparateParams.model_validate(params)
    op = "transform.rasterBandSeparate"
    _, rows = _item_rows(conn, input_view, p.itemColumn, op)
    out_rows: list[dict[str, Any]] = []
    with _Run(op, secret_resolver, preview) as run:
        for _, item_id in rows:
            if item_id is None:
                out_rows.append({"raster_error": "identifiant de raster absent"})
                continue
            ds, asset = run.open(item_id)
            for b in ds.indexes:
                path = run.path()
                _copy(run, ds, path, bands=[b])
                out_rows.append(
                    {
                        "source_item_id": item_id,
                        "raster_band": b,
                        **run.publish(path, f"{p.title} (bande {b})", [asset.limit_collection_id]),
                    }
                )
    _emit_table(
        conn,
        view_name,
        out_rows,
        {"source_item_id": "VARCHAR", "raster_band": "INTEGER", **_OUT_TYPES},
    )


class TransformRasterBandRemoveParams(_ItemColumn):
    """Supprime des bandes (numérotées à partir de 1) du raster de chaque ligne et publie le
    raster restant. Refusé si aucune bande ne resterait."""

    removeBands: list[int] = Field(..., min_length=1, max_length=MAX_BANDS)

    @field_validator("removeBands")
    @classmethod
    def _pos(cls, v: Any):
        if any(b < 1 for b in v):
            raise ValueError("bands are 1-based")
        return v


def execute_band_remove(
    conn: DuckDBPyConnection,
    *,
    input_view: str,
    view_name: str,
    params: dict[str, Any],
    secret_resolver: "SecretResolver | None" = None,
    preview: bool = False,
    input_srid: int | None = None,
) -> None:
    p = TransformRasterBandRemoveParams.model_validate(params)

    def build(run: _Run, ds: Any, asset: Any, out_path: str) -> None:
        keep = [b for b in ds.indexes if b not in set(p.removeBands)]
        if len(keep) == ds.count and not set(p.removeBands) & set(ds.indexes):
            raise _RowError("aucune des bandes demandées n'existe")
        if not keep:
            raise _RowError("toutes les bandes seraient supprimées")
        _copy(run, ds, out_path, bands=keep)

    _derive_per_row(
        conn,
        op="transform.rasterBandRemove",
        view=input_view,
        name=view_name,
        p=p,
        resolver=secret_resolver,
        preview=preview,
        build=build,
    )


class TransformRasterBandNodataParams(_ItemColumn):
    """Définit (ou retire, si `nodata` est vide) la valeur nodata du raster de chaque ligne sans
    toucher aux valeurs de cellule. La valeur s'applique au raster entier (GeoTIFF : un seul
    nodata pour toutes les bandes)."""

    nodata: float | None = None


def execute_band_nodata(
    conn: DuckDBPyConnection,
    *,
    input_view: str,
    view_name: str,
    params: dict[str, Any],
    secret_resolver: "SecretResolver | None" = None,
    preview: bool = False,
    input_srid: int | None = None,
) -> None:

    p = TransformRasterBandNodataParams.model_validate(params)

    def build(run: _Run, ds: Any, asset: Any, out_path: str) -> None:
        _copy(run, ds, out_path, nodata=p.nodata)

    _derive_per_row(
        conn,
        op="transform.rasterBandNodata",
        view=input_view,
        name=view_name,
        p=p,
        resolver=secret_resolver,
        preview=preview,
        build=build,
    )
