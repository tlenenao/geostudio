# SPDX-License-Identifier: Apache-2.0
"""Infra commune des ops raster : `_Run` (portes, délai, publication), lecture des lignes,
écriture fenêtrée, émission DuckDB, et reader.rasterItems."""

import os
import tempfile
import time
from collections.abc import Callable, Iterator
from contextlib import ExitStack
from types import TracebackType
from typing import Any

import numpy as np
import pandas as pd
import rasterio
from duckdb import DuckDBPyConnection
from fastapi import HTTPException
from pydantic import BaseModel, Field
from rasterio.transform import Affine
from rasterio.windows import Window
from sqlalchemy.orm import Session

from app.auth.dependency import is_raster_enabled
from app.pipelines.errors import PipelineRuntimeError
from app.pipelines.ops.raster import _authorized_asset
from app.pipelines.ordering import (
    STABLE_ROW_NUMBER,
    STABLE_SRC,
    numbered,
)
from app.raster import publish as _publish
from app.raster.service import open_asset
from app.sql_ident import quote_ident_duckdb as _qi
from app.users.models import User

MAX_PIXELS = 4_000_000  # par raster d'entrée
MAX_BANDS = 16
MAX_ROWS = 10  # rasters (lignes) par nœud
MAX_OUT_ITEMS = 20  # items publiés par nœud
MAX_SECONDS = 120.0
BLOCK = 512


class _RowError(Exception):
    """Erreur attachée à UNE ligne (colonne `raster_error`) ; les autres lignes continuent."""


# --------------------------------------------------------------------------- infra


class _Run:
    def __init__(self, op: str, resolver, preview: bool) -> None:
        self.op, self.preview = op, preview
        session = getattr(resolver, "session", None)
        user = getattr(resolver, "user", None)
        if session is None or user is None:
            raise PipelineRuntimeError(f"{op}: aucun acteur pour lire le raster")
        self.session, self.user = session, user
        self.deadline = time.monotonic() + MAX_SECONDS
        self.stack = ExitStack()
        self.tmp = self.stack.enter_context(
            tempfile.TemporaryDirectory(prefix="gs-raster-processing-")
        )
        self.published = 0
        self.keys: list[str] = []
        self._n = 0

    def __enter__(self) -> "_Run":
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.stack.close()
        if exc_type is not None:
            # run en échec : l'item publié sera annulé avec la session, pas l'objet S3
            for key in self.keys:
                _publish.delete_key(key)
            if isinstance(exc, _RowError):
                raise PipelineRuntimeError(f"{self.op}: {exc}") from exc

    def require_publish(self) -> None:
        """Droit de publication vérifié AVANT tout travail coûteux (appel réseau)."""
        if not _publish.can_publish(self.session, self.user):
            raise PipelineRuntimeError(f"{self.op}: privilege 'catalog.manage' required")

    def tick(self) -> None:
        if time.monotonic() > self.deadline:
            raise PipelineRuntimeError(f"{self.op}: délai dépassé ({MAX_SECONDS:.0f} s)")

    def path(self, suffix: str = ".tif") -> str:
        self._n += 1
        return os.path.join(self.tmp, f"f{self._n}{suffix}")

    def open(self, item_id: str, *, max_pixels: int | None = None):
        """Asset autorisé + dataset borné. 404/403 -> PipelineRuntimeError (jamais ligne)."""
        if not is_raster_enabled():
            raise PipelineRuntimeError(f"{self.op} requires CORE_RASTER_ENABLED=true")
        asset = _authorized_asset(self.session, self.user.tenant_id, self.user, item_id, self.op)
        ds = self.stack.enter_context(open_asset(asset))
        max_pixels = MAX_PIXELS if max_pixels is None else max_pixels
        if ds.width * ds.height > max_pixels:
            raise PipelineRuntimeError(
                f"{self.op}: raster '{item_id}' trop grand "
                f"({ds.width}x{ds.height} > {max_pixels} pixels)"
            )
        if ds.count > MAX_BANDS:
            raise PipelineRuntimeError(f"{self.op}: plus de {MAX_BANDS} bandes")
        return ds, asset

    def publish(self, tif: str, title: str, limit_ids: list[Any], filename: str = "pipeline.tif"):
        """Dict de colonnes de sortie. Aperçu : métadonnées seules, rien n'est publié."""
        with rasterio.open(tif) as o:
            w, h, n = o.width, o.height, o.count
        if self.preview:
            return {
                "raster_item_id": None,
                "raster_width": w,
                "raster_height": h,
                "raster_bands": n,
            }
        if self.published >= MAX_OUT_ITEMS:
            raise PipelineRuntimeError(f"{self.op}: plus de {MAX_OUT_ITEMS} rasters produits")
        limits = {x for x in limit_ids if x}
        if len(limits) > 1:
            raise _RowError("rasters sources liés à des collections de limites différentes")
        self.published += 1
        try:
            p = _publish.publish_raster(
                self.session,
                self.user,
                tif_path=tif,
                cog_path=self.path(".cog.tif"),
                title=title,
                limit_collection_id=next(iter(limits), None),
                filename=filename,
                timeout_seconds=max(1, int(self.deadline - time.monotonic())),
                keys=self.keys,
            )
        except _publish.RasterPublishError as exc:
            raise PipelineRuntimeError(f"{self.op}: {exc}") from exc
        except HTTPException as exc:  # QuotaExceededError (quota d'items/stockage)
            raise PipelineRuntimeError(f"{self.op}: {exc.detail}") from exc
        return {
            "raster_item_id": p.item_id,
            "raster_width": p.width,
            "raster_height": p.height,
            "raster_bands": p.bands,
        }


def _blocks(w: int, h: int) -> Iterator[Window]:
    for r in range(0, h, BLOCK):
        for c in range(0, w, BLOCK):
            yield Window(c, r, min(BLOCK, w - c), min(BLOCK, h - r))


def _columns(conn: DuckDBPyConnection, view: str) -> list[str]:
    return [d[0] for d in conn.execute(f"DESCRIBE {_qi(view)}").fetchall()]


def _item_rows(
    conn: DuckDBPyConnection, view: str, col: str, op: str
) -> tuple[list[str], list[tuple[int, str | None]]]:
    cols = _columns(conn, view)
    if col not in cols:
        raise PipelineRuntimeError(f"{op}: input has no '{col}' column")
    rows = conn.execute(
        f"SELECT {STABLE_ROW_NUMBER} AS rn, CAST({_qi(col)} AS VARCHAR) FROM {_qi(view)} "
        f"{STABLE_SRC} LIMIT {MAX_ROWS + 1}"
    ).fetchall()
    if len(rows) > MAX_ROWS:
        raise PipelineRuntimeError(f"{op}: more than {MAX_ROWS} rasters in input")
    return cols, [(rn, (v or "").strip() or None) for rn, v in rows]


def _require_srid(op: str, input_srid: int | None) -> None:
    """SRID 0 = « non défini » (transform.removeSrid) : jamais replié sur 4326 (`or 4326`)."""
    if input_srid == 0:
        raise PipelineRuntimeError(f"{op}: SRID non défini (0) en entrée — reprojection impossible")


def _no_clash(op: str, cols: list[str], new: list[str]) -> None:
    clash = [c for c in new if c in cols]
    if clash:
        raise PipelineRuntimeError(f"{op}: input already has column(s) {clash}")


def _emit_join(
    conn: DuckDBPyConnection,
    view: str,
    name: str,
    types: dict[str, str],
    results: dict[int, dict[str, Any]],
) -> None:
    """Colonnes d'entrée + colonnes de sortie typées (NULL pour les lignes sans résultat)."""
    frame = pd.DataFrame(
        [{"rn": rn, **r} for rn, r in results.items()], columns=["rn", *types]
    ).astype(object)
    conn.register("_r2_res", frame)
    try:
        sel = "".join(f", CAST(r.{_qi(c)} AS {t}) AS {_qi(c)}" for c, t in types.items())
        conn.execute(
            f"CREATE TEMP TABLE {_qi(name)} AS SELECT s.* EXCLUDE (_rn){sel} "
            f"FROM {numbered(_qi(view), '_rn')} s "
            "LEFT JOIN _r2_res r ON r.rn = s._rn ORDER BY s._rn"
        )
    finally:
        conn.unregister("_r2_res")


def _emit_table(
    conn: DuckDBPyConnection, name: str, rows: list[dict[str, Any]], types: dict[str, str]
) -> None:
    frame = pd.DataFrame(rows, columns=list(types)).astype(object)
    conn.register("_r2_tab", frame)
    try:
        sel = ", ".join(f"CAST({_qi(c)} AS {t}) AS {_qi(c)}" for c, t in types.items())
        conn.execute(f"CREATE TEMP TABLE {_qi(name)} AS SELECT {sel} FROM _r2_tab")
    finally:
        conn.unregister("_r2_tab")


_OUT_TYPES = {
    "raster_item_id": "VARCHAR",
    "raster_width": "INTEGER",
    "raster_height": "INTEGER",
    "raster_bands": "INTEGER",
    "raster_error": "VARCHAR",
}


def _fits(value: float | None, dtype: str) -> bool:
    if value is None:
        return True
    dt = np.dtype(dtype)
    if np.issubdtype(dt, np.integer):
        i = np.iinfo(dt)
        return float(value).is_integer() and i.min <= value <= i.max
    return bool(np.isfinite(value)) and abs(value) <= float(np.finfo(dt).max)


def _same_grid(a: Any, b: Any) -> None:
    if (
        a.width != b.width
        or a.height != b.height
        or a.crs != b.crs
        or not all(
            abs(x - y) <= 1e-9 * max(1.0, abs(x))
            for x, y in zip(a.transform, b.transform, strict=True)
        )
    ):
        raise _RowError("les rasters n'ont pas la même grille (taille, CRS, géotransformée)")


def _write(
    path: str,
    ds: Any,
    *,
    count: int,
    dtype: str,
    nodata: float | None,
    transform_: Affine | None = None,
    crs=None,
    width: int | None = None,
    height: int | None = None,
    tags: dict[str, Any] | None = None,
):
    out = rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=width or ds.width,
        height=height or ds.height,
        count=count,
        dtype=dtype,
        crs=crs or ds.crs,
        transform=transform_ or ds.transform,
        nodata=nodata,
        tiled=True,
        blockxsize=256,
        blockysize=256,
        compress="deflate",
    )
    if tags:
        out.update_tags(**tags)
    return out


def _copy(
    run: _Run,
    ds: Any,
    out_path: str,
    *,
    bands: list[int] | None = None,
    nodata: Any = "keep",
    transform_: Affine | None = None,
    crs=None,
    post: Callable[..., Any] | None = None,
    tags: dict[str, Any] | None = None,
) -> None:
    """Copie fenêtrée (bandes choisies), géoréférence/nodata surchargeables ; `post(arr, win)`
    peut modifier le bloc (masked array de forme (bandes, h, w)) avant écriture."""
    bands = bands or list(ds.indexes)
    nd = ds.nodata if nodata == "keep" else nodata
    if not _fits(nd, ds.dtypes[0]):
        raise _RowError(f"nodata {nd} incompatible avec le type {ds.dtypes[0]}")
    with _write(
        out_path,
        ds,
        count=len(bands),
        dtype=ds.dtypes[0],
        nodata=nd,
        transform_=transform_,
        crs=crs,
        tags=tags,
    ) as out:
        for win in _blocks(ds.width, ds.height):
            run.tick()
            arr = ds.read(bands, window=win, masked=False)
            if post is not None:
                arr = post(arr, win)
            out.write(arr, window=win)


def _finish_rows(
    conn: DuckDBPyConnection, view, name, cols, results, extra: dict[str, str]
) -> None:
    _emit_join(conn, view, name, {**_OUT_TYPES, **extra}, results)


class _ItemColumn(BaseModel):
    itemColumn: str = Field("item_id", min_length=1, description="Colonne portant l'id du raster")
    title: str = Field("Raster dérivé", min_length=1, max_length=200)


def _derive_per_row(
    conn: DuckDBPyConnection,
    *,
    op: str,
    view: str,
    name: str,
    p: _ItemColumn,
    resolver,
    preview: bool,
    build: Callable[[_Run, Any, Any, str], None],
    title: str | None = None,
) -> None:
    """Une ligne = un raster source -> un raster dérivé (`build(run, ds, asset, out_path)`)."""
    cols, rows = _item_rows(conn, view, p.itemColumn, op)
    _no_clash(op, cols, list(_OUT_TYPES))
    results: dict[int, dict[str, Any]] = {}
    with _Run(op, resolver, preview) as run:
        for rn, item_id in rows:
            run.tick()
            if item_id is None:
                results[rn] = {"raster_error": "identifiant de raster absent"}
                continue
            ds, asset = run.open(item_id)
            out = run.path()
            try:
                build(run, ds, asset, out)
                results[rn] = run.publish(out, title or p.title, [asset.limit_collection_id])
            except _RowError as exc:
                results[rn] = {"raster_error": str(exc)}
    _finish_rows(conn, view, name, cols, results, {})


# ------------------------------------------------------------------ reader.rasterItems


class ReaderRasterItemsParams(BaseModel):
    """Référence des rasters hébergés (items `raster`) : une ligne par raster avec son id, sa
    taille, son nombre de bandes et son SRID — point d'entrée des ops raster du pipeline."""

    itemIds: list[str] = Field(..., min_length=1, max_length=MAX_ROWS)


def read_raster_items(
    conn: DuckDBPyConnection,
    *,
    session: Session,
    tenant_id: str,
    node_id: str,
    params: dict[str, Any],
    view_name: str,
    user: User,
    base_uri: str,
) -> int:
    p = ReaderRasterItemsParams.model_validate(params)
    rows = []
    for item_id in dict.fromkeys(p.itemIds):
        a = _authorized_asset(session, tenant_id, user, item_id, "reader.rasterItems")
        rows.append(
            {
                "item_id": item_id,
                "width": a.width,
                "height": a.height,
                "bands": len(a.bands) or 1,
                "srid": a.srid,
            }
        )
    _emit_table(
        conn,
        view_name,
        rows,
        {
            "item_id": "VARCHAR",
            "width": "INTEGER",
            "height": "INTEGER",
            "bands": "INTEGER",
            "srid": "INTEGER",
        },
    )
    return 4326
