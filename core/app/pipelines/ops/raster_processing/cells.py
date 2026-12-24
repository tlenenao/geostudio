# SPDX-License-Identifier: Apache-2.0
"""Calcul cellule à cellule, convolution, mosaïque, pyramide, statistiques."""

import math
from collections.abc import Callable
from typing import TYPE_CHECKING, Any, Literal

import numpy as np
from duckdb import DuckDBPyConnection
from pydantic import Field, field_validator, model_validator
from rasterio.enums import Resampling
from rasterio.transform import Affine
from rasterio.windows import Window

from app.pipelines.errors import PipelineRuntimeError
from app.pipelines.ops.raster_processing.base import (
    _OUT_TYPES,
    MAX_BANDS,
    _blocks,
    _derive_per_row,
    _emit_join,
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

MAX_OUT_PIXELS = 16_000_000  # mosaïque
_NODATA = -9999.0


# ------------------------------------------------------- RasterCellValueCalculator


class TransformRasterCalcParams(_ItemColumn):
    """Calcule cellule à cellule une opération (somme, différence, produit, quotient, minimum,
    maximum, moyenne) entre le raster de chaque ligne et un second raster : publie un raster
    flottant 32 bits (nodata -9999 si l'une des cellules est invalide ou si la division est par
    zéro). Les deux rasters doivent avoir exactement la même grille."""

    otherItemId: str = Field(..., min_length=1)
    operation: Literal["add", "subtract", "multiply", "divide", "min", "max", "mean"]
    band: int = Field(1, ge=1)
    otherBand: int = Field(1, ge=1)


_CALC: dict[str, Callable[..., Any]] = {
    "add": np.ma.add,
    "subtract": np.ma.subtract,
    "multiply": np.ma.multiply,
    "divide": np.ma.divide,
    "min": np.ma.minimum,
    "max": np.ma.maximum,
    "mean": lambda a, b: (a + b) / 2,
}


def execute_calc(
    conn: DuckDBPyConnection,
    *,
    input_view: str,
    view_name: str,
    params: dict[str, Any],
    secret_resolver: "SecretResolver | None" = None,
    preview: bool = False,
    input_srid: int | None = None,
) -> None:
    p = TransformRasterCalcParams.model_validate(params)

    def build(run: _Run, a: Any, asset_a, out_path: str) -> None:
        b, asset_b = run.open(p.otherItemId)
        _same_grid(a, b)
        if p.band > a.count or p.otherBand > b.count:
            raise _RowError("bande inexistante")
        if asset_a.limit_collection_id != asset_b.limit_collection_id:
            raise _RowError("rasters sources liés à des collections de limites différentes")
        with _write(out_path, a, count=1, dtype="float32", nodata=_NODATA) as out:
            for win in _blocks(a.width, a.height):
                run.tick()
                x = a.read(p.band, window=win, masked=True).astype("float64")
                y = b.read(p.otherBand, window=win, masked=True).astype("float64")
                with np.errstate(all="ignore"):
                    r = np.ma.masked_invalid(_CALC[p.operation](x, y))
                out.write(np.ma.filled(r, _NODATA).astype("float32"), 1, window=win)

    _derive_per_row(
        conn,
        op="transform.rasterCalc",
        view=input_view,
        name=view_name,
        p=p,
        resolver=secret_resolver,
        preview=preview,
        build=build,
    )


# ------------------------------------------------------------------ RasterConvolver


class TransformRasterConvolveParams(_ItemColumn):
    """Applique un noyau de convolution (au plus 7x7, dimensions impaires) à toutes les bandes
    du raster de chaque ligne : lissage, accentuation, contours. Les cellules invalides sont
    ignorées du voisinage (noyau renormalisé) et restent invalides ; le résultat est flottant
    32 bits. Noyau appliqué en corrélation (identique à une convolution pour un noyau
    symétrique)."""

    kernel: list[list[float]] = Field(..., min_length=1, max_length=7)
    normalize: bool = True

    @field_validator("kernel")
    @classmethod
    def _shape(cls, k):
        w = len(k[0]) if k else 0
        if w < 1 or w > 7 or w % 2 == 0 or len(k) % 2 == 0 or any(len(r) != w for r in k):
            raise ValueError("kernel must be a rectangle of odd dimensions, at most 7x7")
        if not all(math.isfinite(v) for r in k for v in r):
            raise ValueError("kernel must hold finite numbers")
        return k

    @model_validator(mode="after")
    def _sum(self):
        if self.normalize and abs(sum(map(sum, self.kernel))) < 1e-12:
            raise ValueError("kernel sums to zero: set normalize=false")
        return self


def execute_convolve(
    conn: DuckDBPyConnection,
    *,
    input_view: str,
    view_name: str,
    params: dict[str, Any],
    secret_resolver: "SecretResolver | None" = None,
    preview: bool = False,
    input_srid: int | None = None,
) -> None:
    p = TransformRasterConvolveParams.model_validate(params)
    k = np.array(p.kernel, dtype="float64")
    if p.normalize:
        k = k / k.sum()
    ky, kx = k.shape[0] // 2, k.shape[1] // 2

    def build(run: _Run, ds: Any, asset: Any, out_path: str) -> None:
        with _write(out_path, ds, count=ds.count, dtype="float32", nodata=_NODATA) as out:
            for win in _blocks(ds.width, ds.height):
                run.tick()
                big = Window(
                    win.col_off - kx, win.row_off - ky, win.width + 2 * kx, win.height + 2 * ky
                )
                arr = ds.read(window=big, boundless=True, masked=True).astype("float64")
                h, w = win.height, win.width
                res = np.full((ds.count, h, w), _NODATA, dtype="float32")
                for b in range(ds.count):
                    valid = ~np.ma.getmaskarray(arr[b])
                    v = np.where(valid, np.ma.getdata(arr[b]), 0.0)
                    num = np.zeros((h, w))
                    den = np.zeros((h, w))
                    for i in range(k.shape[0]):
                        for j in range(k.shape[1]):
                            sl = (slice(i, i + h), slice(j, j + w))
                            num += k[i, j] * v[sl]
                            den += k[i, j] * valid[sl]
                    centre = valid[ky : ky + h, kx : kx + w]
                    if p.normalize:
                        with np.errstate(all="ignore"):
                            val = num / den
                        ok = centre & (np.abs(den) > 1e-12)
                    else:
                        val, ok = num, centre
                    res[b] = np.where(ok, val, _NODATA)
                out.write(res, window=win)

    _derive_per_row(
        conn,
        op="transform.rasterConvolve",
        view=input_view,
        name=view_name,
        p=p,
        resolver=secret_resolver,
        preview=preview,
        build=build,
    )


# ------------------------------------------------------------------ RasterMosaicker


class TransformRasterMosaicParams(_ItemColumn):
    """Fusionne en un seul raster les rasters de toutes les lignes (même CRS, même taille de
    cellule, grilles alignées, même nombre de bandes) : où ils se recouvrent, le premier
    raster valide l'emporte (`first`) ou le dernier (`last`). Publie un raster unique ; pas de
    rééchantillonnage (des grilles décalées sont refusées)."""

    onOverlap: Literal["first", "last"] = "first"
    nodata: float | None = Field(None, description="Obligatoire si le premier raster n'en a pas")


def execute_mosaic(
    conn: DuckDBPyConnection,
    *,
    input_view: str,
    view_name: str,
    params: dict[str, Any],
    secret_resolver: "SecretResolver | None" = None,
    preview: bool = False,
    input_srid: int | None = None,
):
    p = TransformRasterMosaicParams.model_validate(params)
    op = "transform.rasterMosaic"
    cols, rows = _item_rows(conn, input_view, p.itemColumn, op)
    _no_clash(op, cols, list(_OUT_TYPES))
    ids = [i for _, i in rows if i]
    if len(ids) < 2:
        raise PipelineRuntimeError(f"{op}: au moins deux rasters sont nécessaires")
    with _Run(op, secret_resolver, preview) as run:
        opened = [run.open(i) for i in ids]
        dss = [d for d, _ in opened]
        first = dss[0]
        res = (first.transform.a, first.transform.e)
        for d in dss:
            t = d.transform
            if t.b or t.d or t.e >= 0 or t.a <= 0:
                raise PipelineRuntimeError(f"{op}: rasters orientés nord en haut uniquement")
            if d.crs != first.crs or d.count != first.count or d.dtypes[0] != first.dtypes[0]:
                raise PipelineRuntimeError(f"{op}: CRS, bandes ou type différents")
            if abs(t.a - res[0]) > 1e-9 * res[0] or abs(t.e - res[1]) > 1e-9 * abs(res[1]):
                raise PipelineRuntimeError(f"{op}: tailles de cellule différentes")
        left = min(d.transform.c for d in dss)
        top = max(d.transform.f for d in dss)
        right = max(d.transform.c + d.width * res[0] for d in dss)
        bottom = min(d.transform.f + d.height * res[1] for d in dss)
        w, h = round((right - left) / res[0]), round((top - bottom) / -res[1])
        if w * h > MAX_OUT_PIXELS:
            raise PipelineRuntimeError(f"{op}: mosaïque trop grande ({w}x{h} pixels)")
        offs = []
        for d in dss:
            dx, dy = (d.transform.c - left) / res[0], (top - d.transform.f) / -res[1]
            if abs(dx - round(dx)) > 1e-3 or abs(dy - round(dy)) > 1e-3:
                raise PipelineRuntimeError(f"{op}: grilles non alignées (pas de rééchantillonnage)")
            offs.append((round(dx), round(dy)))
        nd = p.nodata if p.nodata is not None else first.nodata
        if nd is None:
            raise PipelineRuntimeError(f"{op}: nodata requis (le premier raster n'en a pas)")
        if not _fits(nd, first.dtypes[0]):
            raise PipelineRuntimeError(f"{op}: nodata incompatible avec le type")
        out_path = run.path()
        with _write(
            out_path,
            first,
            count=first.count,
            dtype=first.dtypes[0],
            nodata=nd,
            transform_=Affine(res[0], 0, left, 0, res[1], top),
            width=w,
            height=h,
        ) as out:
            for win in _blocks(w, h):
                run.tick()
                acc = np.full((first.count, win.height, win.width), nd, dtype=first.dtypes[0])
                filled = np.zeros((win.height, win.width), dtype=bool)
                order = range(len(dss)) if p.onOverlap == "first" else range(len(dss) - 1, -1, -1)
                for i in order:
                    d, (dx, dy) = dss[i], offs[i]
                    c0, r0 = win.col_off - dx, win.row_off - dy
                    if (
                        c0 >= d.width
                        or r0 >= d.height
                        or c0 + win.width <= 0
                        or r0 + win.height <= 0
                    ):
                        continue
                    sw = Window(c0, r0, win.width, win.height)
                    m = d.read(window=sw, boundless=True, masked=True)
                    valid = ~np.ma.getmaskarray(m).all(axis=0)
                    inside = np.zeros_like(valid)
                    ys, xs = np.mgrid[0 : win.height, 0 : win.width]
                    inside = (
                        (c0 + xs >= 0) & (c0 + xs < d.width) & (r0 + ys >= 0) & (r0 + ys < d.height)
                    )
                    take = valid & inside & ~filled
                    acc[:, take] = np.ma.getdata(m)[:, take]
                    filled |= take
                out.write(acc, window=win)
        limits = [a.limit_collection_id for _, a in opened]
        try:
            res_cols = run.publish(out_path, p.title, limits)
        except _RowError as exc:
            raise PipelineRuntimeError(f"{op}: {exc}") from exc
    _emit_table(
        conn, view_name, [res_cols], {k: v for k, v in _OUT_TYPES.items() if k != "raster_error"}
    )


# ------------------------------------------------------------------ RasterPyramider


class TransformRasterPyramidParams(_ItemColumn):
    """Rééchantillonne le raster de chaque ligne en plusieurs résolutions (chaque niveau divise
    la taille par 2 ; au plus 4 niveaux) et publie un raster par niveau : une ligne de sortie
    par (raster, niveau) avec `raster_level`. Moyenne des cellules valides."""

    levels: int = Field(3, ge=1, le=4)
    resampling: Literal["average", "nearest"] = "average"


def execute_pyramid(
    conn: DuckDBPyConnection,
    *,
    input_view: str,
    view_name: str,
    params: dict[str, Any],
    secret_resolver: "SecretResolver | None" = None,
    preview: bool = False,
    input_srid: int | None = None,
) -> None:
    p = TransformRasterPyramidParams.model_validate(params)
    op = "transform.rasterPyramid"
    _, rows = _item_rows(conn, input_view, p.itemColumn, op)
    out_rows: list[dict[str, Any]] = []
    with _Run(op, secret_resolver, preview) as run:
        for _, item_id in rows:
            if item_id is None:
                out_rows.append({"raster_error": "identifiant de raster absent"})
                continue
            ds, asset = run.open(item_id)
            for lvl in range(1, p.levels + 1):
                run.tick()
                f = 2**lvl
                w, h = max(1, ds.width // f), max(1, ds.height // f)
                path = run.path()
                data = ds.read(
                    out_shape=(ds.count, h, w),
                    masked=True,
                    resampling=Resampling[p.resampling],
                )
                nd = ds.nodata
                tr = ds.transform * Affine.scale(ds.width / w, ds.height / h)
                with _write(
                    path,
                    ds,
                    count=ds.count,
                    dtype=ds.dtypes[0],
                    nodata=nd,
                    transform_=tr,
                    width=w,
                    height=h,
                ) as out:
                    out.write(np.ma.filled(data, nd if nd is not None else 0))
                out_rows.append(
                    {
                        "source_item_id": item_id,
                        "raster_level": lvl,
                        **run.publish(path, f"{p.title} (1/{f})", [asset.limit_collection_id]),
                    }
                )
    _emit_table(
        conn,
        view_name,
        out_rows,
        {"source_item_id": "VARCHAR", "raster_level": "INTEGER", **_OUT_TYPES},
    )


# ------------------------------------------------------------ RasterStatisticsCalculator


class TransformRasterStatsParams(_ItemColumn):
    """Calcule les statistiques de bandes du raster de chaque ligne (nombre de cellules valides,
    minimum, maximum, moyenne, écart-type) et les ajoute en colonnes `raster_b<N>_<stat>`.
    Lecture par blocs : aucun raster entier en mémoire."""

    bands: list[int] = Field(default_factory=lambda: [1], min_length=1, max_length=MAX_BANDS)

    @field_validator("bands")
    @classmethod
    def _pos(cls, v: Any):
        if any(b < 1 for b in v):
            raise ValueError("bands are 1-based")
        return list(dict.fromkeys(v))


def _band_stats(run: _Run, ds: Any, band: int) -> dict[str, float | int | None]:
    n, mean, m2, lo, hi = 0, 0.0, 0.0, math.inf, -math.inf
    for win in _blocks(ds.width, ds.height):
        run.tick()
        v = np.ma.compressed(ds.read(band, window=win, masked=True)).astype("float64")
        if v.size == 0:
            continue
        bn, bm = v.size, float(v.mean())
        bm2 = float(((v - bm) ** 2).sum())
        d = bm - mean
        tot = n + bn
        m2 += bm2 + d * d * n * bn / tot
        mean += d * bn / tot
        n = tot
        lo, hi = min(lo, float(v.min())), max(hi, float(v.max()))
    if n == 0:
        return {"count": 0, "min": None, "max": None, "mean": None, "std": None}
    return {"count": n, "min": lo, "max": hi, "mean": mean, "std": math.sqrt(m2 / n)}


def execute_stats(
    conn: DuckDBPyConnection,
    *,
    input_view: str,
    view_name: str,
    params: dict[str, Any],
    secret_resolver: "SecretResolver | None" = None,
    preview: bool = False,
    input_srid: int | None = None,
) -> None:

    p = TransformRasterStatsParams.model_validate(params)
    op = "transform.rasterStats"
    cols, rows = _item_rows(conn, input_view, p.itemColumn, op)
    types = {"raster_error": "VARCHAR"}
    for b in p.bands:
        types.update(
            {
                f"raster_b{b}_count": "BIGINT",
                **{f"raster_b{b}_{s}": "DOUBLE" for s in ("min", "max", "mean", "std")},
            }
        )
    _no_clash(op, cols, list(types))
    results: dict[int, dict[str, Any]] = {}
    with _Run(op, secret_resolver, preview) as run:
        for rn, item_id in rows:
            if item_id is None:
                results[rn] = {"raster_error": "identifiant de raster absent"}
                continue
            ds, _ = run.open(item_id)
            missing = [b for b in p.bands if b > ds.count]
            if missing:
                results[rn] = {"raster_error": f"bande(s) inexistante(s) : {missing}"}
                continue
            r: dict[str, Any] = {}
            for b in p.bands:
                for s, v in _band_stats(run, ds, b).items():
                    r[f"raster_b{b}_{s}"] = v
            results[rn] = r
    _emit_join(conn, input_view, view_name, types, results)
