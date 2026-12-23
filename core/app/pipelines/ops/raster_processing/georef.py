# SPDX-License-Identifier: Apache-2.0
"""Géoréférencement : géotransformée, pose et extraction de points de calage (GCP)."""

import json
import math
from typing import TYPE_CHECKING, Any, Literal

import rasterio
from duckdb import DuckDBPyConnection
from pydantic import BaseModel, Field, model_validator
from rasterio.transform import Affine, GroundControlPoint, from_gcps

from app.pipelines.errors import PipelineRuntimeError
from app.pipelines.ops.raster_processing.base import (
    _copy,
    _derive_per_row,
    _emit_table,
    _item_rows,
    _ItemColumn,
    _no_clash,
    _RowError,
    _Run,
)
from app.sql_ident import quote_ident_duckdb as _qi

if TYPE_CHECKING:
    from app.pipelines.connector_runtime import SecretResolver

# ------------------------------------------------------ georeferencing (3 ops)


class TransformRasterGeoreferenceParams(_ItemColumn):
    """Re-géoréférence le raster de chaque ligne sans modifier les cellules ni rééchantillonner :
    soit par coins (`ulx`/`uly` haut-gauche, `lrx`/`lry` bas-droite, raster nord en haut), soit
    par origine + taille de cellule + rotation (degrés, sens trigonométrique). `srid` = code
    EPSG du résultat. Un raster hébergé a toujours un CRS : l'op remplace sa géoréférence."""

    mode: Literal["corners", "origin"]
    srid: int = Field(..., ge=1)
    ulx: float | None = None
    uly: float | None = None
    lrx: float | None = None
    lry: float | None = None
    originX: float | None = None
    originY: float | None = None
    cellWidth: float | None = Field(None, gt=0)
    cellHeight: float | None = Field(None, gt=0)
    rotation: float = 0.0

    @model_validator(mode="after")
    def _need(self):
        need = (
            ("ulx", "uly", "lrx", "lry")
            if self.mode == "corners"
            else ("originX", "originY", "cellWidth", "cellHeight")
        )
        miss = [n for n in need if getattr(self, n) is None]
        if miss:
            raise ValueError(f"mode {self.mode}: missing {miss}")
        for n in need:
            if not math.isfinite(getattr(self, n)):
                raise ValueError(f"{n} must be finite")
        if self.mode == "corners" and (self.lrx <= self.ulx or self.lry >= self.uly):
            raise ValueError("corners must satisfy lrx > ulx and lry < uly")
        return self


def _crs(srid: int, op: str):
    try:
        return rasterio.crs.CRS.from_epsg(srid)
    except Exception as exc:
        raise _RowError(f"EPSG:{srid} inconnu") from exc


def execute_georeference(
    conn: DuckDBPyConnection,
    *,
    input_view: str,
    view_name: str,
    params: dict[str, Any],
    secret_resolver: "SecretResolver | None" = None,
    preview: bool = False,
    input_srid: int | None = None,
) -> None:
    p = TransformRasterGeoreferenceParams.model_validate(params)

    def build(run: _Run, ds: Any, asset: Any, out_path: str) -> None:
        if p.mode == "corners":
            # garanti par _need (mode corners)
            assert p.ulx is not None and p.uly is not None
            assert p.lrx is not None and p.lry is not None
            t = Affine((p.lrx - p.ulx) / ds.width, 0, p.ulx, 0, (p.lry - p.uly) / ds.height, p.uly)
        else:
            assert p.cellHeight is not None  # garanti par _need (mode origine)
            t = (
                Affine.translation(p.originX, p.originY)
                * Affine.rotation(p.rotation)
                * Affine.scale(p.cellWidth, -p.cellHeight)
            )
        _copy(run, ds, out_path, transform_=t, crs=_crs(p.srid, "geo"))

    _derive_per_row(
        conn,
        op="transform.rasterGeoreference",
        view=input_view,
        name=view_name,
        p=p,
        resolver=secret_resolver,
        preview=preview,
        build=build,
    )


class GcpModel(BaseModel):
    col: float = Field(..., description="Colonne pixel")
    row: float = Field(..., description="Ligne pixel")
    x: float
    y: float
    z: float = 0.0


class TransformRasterGcpSetParams(_ItemColumn):
    """Géoréférence le raster de chaque ligne à partir de points de contrôle au sol (au moins 3
    non alignés, au plus 100) : ajuste par moindres carrés une transformation affine (ordre 1 ;
    pas de polynôme d'ordre supérieur ni de spline), publie le raster géoréférencé (cellules
    inchangées, points conservés dans la balise `GS_GCPS`) et ajoute `raster_gcp_rmse`
    (erreur quadratique moyenne en unités du CRS). `srid` = EPSG des coordonnées x/y."""

    gcps: list[GcpModel] = Field(..., min_length=3, max_length=100)
    srid: int = Field(..., ge=1)


def _affine_rmse(gcps: list[GcpModel], t: Affine) -> float:
    err = 0.0
    for g in gcps:
        x, y = t * (g.col, g.row)
        err += (x - g.x) ** 2 + (y - g.y) ** 2
    return math.sqrt(err / len(gcps))


def execute_gcp_set(
    conn: DuckDBPyConnection,
    *,
    input_view: str,
    view_name: str,
    params: dict[str, Any],
    secret_resolver: "SecretResolver | None" = None,
    preview: bool = False,
    input_srid: int | None = None,
):
    p = TransformRasterGcpSetParams.model_validate(params)
    cols, rows = _item_rows(conn, input_view, p.itemColumn, "transform.rasterGcpSet")
    _no_clash("transform.rasterGcpSet", cols, ["raster_gcp_rmse"])
    try:
        pts = [GroundControlPoint(g.row, g.col, g.x, g.y, g.z) for g in p.gcps]
        t = from_gcps(pts)
    except Exception as exc:
        raise PipelineRuntimeError(
            f"transform.rasterGcpSet: points de contrôle invalides : {exc}"
        ) from exc
    if abs(t.determinant) < 1e-18 or not all(math.isfinite(v) for v in t):
        raise PipelineRuntimeError(
            "transform.rasterGcpSet: points de contrôle alignés ou dégénérés"
        )
    rmse = _affine_rmse(p.gcps, t)
    tag = json.dumps([g.model_dump() for g in p.gcps])

    def build(run: _Run, ds: Any, asset: Any, out_path: str) -> None:
        _copy(run, ds, out_path, transform_=t, crs=_crs(p.srid, "gcp"), tags={"GS_GCPS": tag})

    _derive_per_row(
        conn,
        op="transform.rasterGcpSet",
        view=input_view,
        name=view_name,
        p=p,
        resolver=secret_resolver,
        preview=preview,
        build=build,
    )
    conn.execute(  # colonne d'erreur quadratique : constante de l'ajustement
        f"ALTER TABLE {_qi(view_name)} ADD COLUMN raster_gcp_rmse DOUBLE DEFAULT {rmse!r}"
    )


class TransformRasterGcpExtractParams(_ItemColumn):
    """Extrait les points de contrôle au sol attachés au raster de chaque ligne (GCP GDAL ou
    balise `GS_GCPS` posée par `transform.rasterGcpSet`) : une ligne par point (`gcp_col`,
    `gcp_row`, `gcp_x`, `gcp_y`, `gcp_z`). Un raster sans point ne produit aucune ligne."""


def execute_gcp_extract(
    conn: DuckDBPyConnection,
    *,
    input_view: str,
    view_name: str,
    params: dict[str, Any],
    secret_resolver: "SecretResolver | None" = None,
    preview: bool = False,
    input_srid: int | None = None,
) -> None:

    p = TransformRasterGcpExtractParams.model_validate(params)
    op = "transform.rasterGcpExtract"
    _, rows = _item_rows(conn, input_view, p.itemColumn, op)
    out_rows: list[dict[str, Any]] = []
    with _Run(op, secret_resolver, preview) as run:
        for _, item_id in rows:
            if item_id is None:
                continue
            ds, _ = run.open(item_id)
            pts = [(g.col, g.row, g.x, g.y, g.z) for g in ds.gcps[0]][:100]
            tag = ds.tags().get("GS_GCPS")
            if not pts and tag:
                try:
                    pts = [
                        (g["col"], g["row"], g["x"], g["y"], g.get("z", 0.0))
                        for g in json.loads(tag)
                    ][:100]
                except (ValueError, KeyError, TypeError):
                    pts = []
            for c, r, x, y, z in pts:
                out_rows.append(
                    {
                        "source_item_id": item_id,
                        "gcp_col": c,
                        "gcp_row": r,
                        "gcp_x": x,
                        "gcp_y": y,
                        "gcp_z": z,
                    }
                )
    _emit_table(
        conn,
        view_name,
        out_rows,
        {
            "source_item_id": "VARCHAR",
            "gcp_col": "DOUBLE",
            "gcp_row": "DOUBLE",
            "gcp_x": "DOUBLE",
            "gcp_y": "DOUBLE",
            "gcp_z": "DOUBLE",
        },
    )
