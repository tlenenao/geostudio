# SPDX-License-Identifier: Apache-2.0
"""E05 : pente, exposition, ombrage (MNT), rééchantillonnage et vectorisation d'un raster."""

import json
import math
from typing import Literal

import numpy as np
import pandas as pd
import rasterio
from pydantic import BaseModel, Field, model_validator
from rasterio.enums import Resampling
from rasterio.warp import reproject, transform_geom
from rasterio.windows import Window

from app.pipelines.errors import PipelineRuntimeError
from app.pipelines.ops.raster_processing import cells, overlay
from app.pipelines.ops.raster_processing.base import (
    _blocks,
    _derive_per_row,
    _item_rows,
    _ItemColumn,
    _qi,
    _Run,
    _write,
)
from app.pipelines.ops.raster_processing.cells import _NODATA

# ----------------------------------- E05 : RasterSlope/Aspect/Hillshade, Resampler, Polygones


class TransformRasterTerrainParams(_ItemColumn):
    """Dérive d'un MNT (bande `band` du raster de chaque ligne) la pente (`slope`, en degrés ou
    en pourcentage), l'exposition (`aspect`, degrés depuis le nord, sens horaire ; plat =
    invalide) ou l'ombrage (`hillshade`, 0 à 255, source lumineuse `azimuth`/`altitude` en
    degrés). Gradient de Horn sur le voisinage 3x3 ; une cellule dont le voisinage est incomplet
    (bord du raster, cellule invalide) reste invalide. CRS géographique : distances converties
    en mètres à la latitude de chaque ligne. `zFactor` multiplie les altitudes. Raster flottant
    32 bits, nodata -9999 (FME : RasterSlopeCalculator, RasterAspectCalculator,
    RasterHillshader)."""

    product: Literal["slope", "aspect", "hillshade"]
    band: int = Field(1, ge=1)
    slopeUnit: Literal["degrees", "percent"] = "degrees"
    zFactor: float = Field(1.0, gt=0)
    azimuth: float = Field(315.0, ge=0, le=360)
    altitude: float = Field(45.0, ge=0, le=90)


def execute_terrain(
    conn, *, input_view, view_name, params, secret_resolver=None, preview=False, input_srid=None
):
    p = TransformRasterTerrainParams.model_validate(params)
    az, alt = math.radians(p.azimuth), math.radians(p.altitude)
    light = (math.sin(az) * math.cos(alt), math.cos(az) * math.cos(alt), math.sin(alt))

    def build(run: _Run, ds, asset, out_path: str) -> None:
        if p.band > ds.count:
            raise PipelineRuntimeError(f"transform.rasterTerrain: bande {p.band} inexistante")
        rx, ry = abs(ds.res[0]), abs(ds.res[1])
        with _write(out_path, ds, count=1, dtype="float32", nodata=_NODATA) as out:
            for win in _blocks(ds.width, ds.height):
                run.tick()
                big = Window(win.col_off - 1, win.row_off - 1, win.width + 2, win.height + 2)
                arr = ds.read(p.band, window=big, boundless=True, masked=True)
                z = np.ma.getdata(arr).astype("float64") * p.zFactor
                bad = np.ma.getmaskarray(arr)
                h, w = win.height, win.width

                def at(i: int, j: int, z=z, h=h, w=w) -> np.ndarray:
                    return z[i : i + h, j : j + w]

                invalid = np.zeros((h, w), dtype=bool)
                for i in range(3):
                    for j in range(3):
                        invalid |= bad[i : i + h, j : j + w]
                dx = np.full((h, 1), rx)
                dy = ry
                if ds.crs.is_geographic:
                    rows = np.arange(win.row_off, win.row_off + h) + 0.5
                    ys = ds.transform.f + rows * ds.transform.e  # raster nord en haut
                    cos = np.maximum(np.cos(np.radians(ys)), 1e-6)
                    dx, dy = (rx * 111320.0 * cos)[:, None], ry * 110540.0
                with np.errstate(all="ignore"):
                    dzdx = (
                        (at(0, 2) + 2 * at(1, 2) + at(2, 2)) - (at(0, 0) + 2 * at(1, 0) + at(2, 0))
                    ) / (8 * dx)
                    # lignes vers le bas = vers le sud : dzdy > 0 -> la pente descend vers le nord
                    dzdy = (
                        (at(2, 0) + 2 * at(2, 1) + at(2, 2)) - (at(0, 0) + 2 * at(0, 1) + at(0, 2))
                    ) / (8 * dy)
                    grad = np.hypot(dzdx, dzdy)
                    if p.product == "slope":
                        val = (
                            grad * 100.0
                            if p.slopeUnit == "percent"
                            else np.degrees(np.arctan(grad))
                        )
                    elif p.product == "aspect":
                        val = np.degrees(np.arctan2(-dzdx, dzdy)) % 360.0  # cf. _horn
                        invalid |= grad == 0
                    else:  # normale (-dz/dest, -dz/dnord, 1) normalisée . direction lumière
                        dot = -dzdx * light[0] + dzdy * light[1] + light[2]
                        val = 255.0 * np.clip(dot / np.sqrt(1.0 + grad * grad), 0.0, 1.0)
                res = np.where(invalid | ~np.isfinite(val), _NODATA, val).astype("float32")
                out.write(res, 1, window=win)

    _derive_per_row(
        conn,
        op="transform.rasterTerrain",
        view=input_view,
        name=view_name,
        p=p,
        resolver=secret_resolver,
        preview=preview,
        build=build,
    )


_RESAMPLING = {
    "nearest": Resampling.nearest,
    "bilinear": Resampling.bilinear,
    "cubic": Resampling.cubic,
    "average": Resampling.average,
    "mode": Resampling.mode,
    "min": Resampling.min,
    "max": Resampling.max,
}


class TransformRasterResampleParams(_ItemColumn):
    """Rééchantillonne le raster de chaque ligne vers une nouvelle taille de cellule
    (`cellSize`, en unités du CRS) OU un pourcentage de sa taille (`scalePercent`, 50 = deux
    fois moins de cellules par côté), sur la même emprise et le même CRS (toutes les bandes,
    même type). `method` : plus proche voisin, bilinéaire, cubique, moyenne, mode, minimum,
    maximum (GDAL). Au plus 16 millions de cellules en sortie (FME : RasterResampler)."""

    cellSize: float | None = Field(None, gt=0)
    scalePercent: float | None = Field(None, gt=0, le=1000)
    method: Literal["nearest", "bilinear", "cubic", "average", "mode", "min", "max"] = "bilinear"

    @model_validator(mode="after")
    def _one(self):
        if (self.cellSize is None) == (self.scalePercent is None):
            raise ValueError("set exactly one of cellSize or scalePercent")
        return self


def execute_resample(
    conn, *, input_view, view_name, params, secret_resolver=None, preview=False, input_srid=None
):
    p = TransformRasterResampleParams.model_validate(params)
    op = "transform.rasterResample"

    def build(run: _Run, ds, asset, out_path: str) -> None:
        x0, b, r, t = ds.bounds
        if p.cellSize is not None:
            w = max(1, round((r - x0) / p.cellSize))
            h = max(1, round((t - b) / p.cellSize))
        else:
            w = max(1, round(ds.width * p.scalePercent / 100))
            h = max(1, round(ds.height * p.scalePercent / 100))
        if w * h > cells.MAX_OUT_PIXELS:
            raise PipelineRuntimeError(
                f"{op}: résultat trop grand ({w}x{h} > {cells.MAX_OUT_PIXELS})"
            )
        dst_t = rasterio.transform.from_bounds(x0, b, r, t, w, h)
        with _write(
            out_path, ds, count=ds.count, dtype=ds.dtypes[0], nodata=ds.nodata,
            transform_=dst_t, width=w, height=h,
        ) as out:  # fmt: skip
            for band in ds.indexes:
                run.tick()
                dst = np.full((h, w), ds.nodata or 0, dtype=ds.dtypes[0])
                reproject(
                    rasterio.band(ds, band),
                    dst,
                    src_transform=ds.transform,
                    src_crs=ds.crs,
                    src_nodata=ds.nodata,
                    dst_transform=dst_t,
                    dst_crs=ds.crs,
                    dst_nodata=ds.nodata,
                    resampling=_RESAMPLING[p.method],
                )
                out.write(dst, band)

    _derive_per_row(
        conn,
        op=op,
        view=input_view,
        name=view_name,
        p=p,
        resolver=secret_resolver,
        preview=preview,
        build=build,
    )


class TransformRasterToPolygonsParams(BaseModel):
    """Vectorise le raster de chaque ligne : un polygone (EPSG:4326, trous compris) par zone
    contiguë (4-connexité) de cellules valides de même valeur dans la bande `band`, avec
    `source_item_id` et `value`. Remplace l'entrée. Écarts FME (RasterToPolygonCoercer) : une
    seule bande (pas de zones « même valeur sur toutes les bandes »), flottants 64 bits réduits
    à 32 bits ; au plus 10 000 polygones par nœud."""

    itemColumn: str = Field("item_id", min_length=1, description="Colonne portant l'id du raster")
    band: int = Field(1, ge=1)


_SHAPES_DTYPES = {"int8": "int16", "float64": "float32"}


def execute_raster_to_polygons(
    conn, *, input_view, view_name, params, secret_resolver=None, preview=False, input_srid=None
):
    from rasterio.features import shapes as _shapes

    p = TransformRasterToPolygonsParams.model_validate(params)
    op = "transform.rasterToPolygons"
    _, ids = _item_rows(conn, input_view, p.itemColumn, op)
    out: list[dict] = []
    with _Run(op, secret_resolver, preview) as run:
        for _, item_id in ids:
            if item_id is None:
                continue
            ds, _ = run.open(item_id)
            if p.band > ds.count:
                raise PipelineRuntimeError(f"{op}: bande {p.band} inexistante")
            band = ds.read(p.band, masked=True)
            dtype = _SHAPES_DTYPES.get(str(band.dtype), str(band.dtype))
            if dtype not in ("int16", "int32", "uint8", "uint16", "float32"):
                raise PipelineRuntimeError(f"{op}: type de cellule {band.dtype} non pris en charge")
            data = np.ma.getdata(band).astype(dtype)
            valid = ~np.ma.getmaskarray(band)
            for geom, value in _shapes(data, mask=valid, transform=ds.transform):
                run.tick()
                if len(out) >= overlay.MAX_GEOMS:
                    raise PipelineRuntimeError(f"{op}: plus de {overlay.MAX_GEOMS} polygones")
                g = transform_geom(ds.crs, "EPSG:4326", geom)
                out.append({"source_item_id": item_id, "value": value, "gj": json.dumps(g)})
    frame = pd.DataFrame(out, columns=["source_item_id", "value", "gj"]).astype(object)
    conn.register("_r2_poly", frame)
    try:
        conn.execute(
            f"CREATE TEMP TABLE {_qi(view_name)} AS SELECT "
            "CAST(source_item_id AS VARCHAR) AS source_item_id, "
            "CAST(value AS DOUBLE) AS value, ST_GeomFromGeoJSON(gj) AS geometry FROM _r2_poly"
        )
    finally:
        conn.unregister("_r2_poly")
