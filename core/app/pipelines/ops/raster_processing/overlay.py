# SPDX-License-Identifier: Apache-2.0
"""Superposition vecteur sur raster et drapage de surfaces (SurfaceDraper)."""

import json
import math
from typing import TYPE_CHECKING, Any, Literal

import numpy as np
import pandas as pd
from duckdb import DuckDBPyConnection
from pydantic import BaseModel, Field
from rasterio.warp import transform, transform_geom
from rasterio.windows import Window

from app.pipelines.errors import PipelineRuntimeError
from app.pipelines.ops.raster_processing.base import (
    _OUT_TYPES,
    _columns,
    _copy,
    _emit_join,
    _emit_table,
    _fits,
    _no_clash,
    _require_srid,
    _Run,
)
from app.pipelines.ordering import (
    STABLE_ROW_NUMBER,
    STABLE_SRC,
    numbered,
)
from app.sql_ident import quote_ident_duckdb as _qi

if TYPE_CHECKING:
    from app.pipelines.connector_runtime import SecretResolver

MAX_POINTS = 20_000
MAX_GEOMS = 10_000


# ------------------------------------------------------------ VectorOnRasterOverlayer


class TransformVectorOnRasterParams(BaseModel):
    """Rasterise les géométries de l'entrée sur un raster EXISTANT (`itemId`) : les cellules
    couvertes prennent la valeur `burnValue` (ou celle de `valueColumn`) dans la bande `band`,
    les autres sont inchangées. Publie un nouveau raster (l'original n'est jamais modifié) ;
    `all_touched` brûle toute cellule touchée. Au plus 10 000 géométries."""

    itemId: str = Field(..., min_length=1)
    band: int = Field(1, ge=1)
    burnValue: float = 1.0
    valueColumn: str | None = None
    allTouched: bool = False
    title: str = Field("Raster dérivé", min_length=1, max_length=200)


def execute_vector_on_raster(
    conn: DuckDBPyConnection,
    *,
    input_view: str,
    view_name: str,
    params: dict[str, Any],
    secret_resolver: "SecretResolver | None" = None,
    preview: bool = False,
    input_srid: int | None = None,
):
    p = TransformVectorOnRasterParams.model_validate(params)
    op = "transform.vectorOnRaster"
    _require_srid(op, input_srid)
    cols = _columns(conn, input_view)
    if "geometry" not in cols:
        raise PipelineRuntimeError(f"{op}: input has no 'geometry' column")
    if p.valueColumn and p.valueColumn not in cols:
        raise PipelineRuntimeError(f"{op}: input has no '{p.valueColumn}' column")
    val = f"TRY_CAST({_qi(p.valueColumn)} AS DOUBLE)" if p.valueColumn else "NULL"
    # DATA-02 : en rasterisation la dernière géométrie gravée l'emporte — `input_view` est
    # déjà triée par le runtime (ordre hérité, sinon clé stable : contrat needs_order) ;
    # filtre et LIMIT conservent cet ordre.
    rows = conn.execute(
        f"SELECT ST_AsGeoJSON(geometry), {val} FROM {_qi(input_view)} "
        f"WHERE geometry IS NOT NULL AND NOT ST_IsEmpty(geometry) "
        f"LIMIT {MAX_GEOMS + 1}"
    ).fetchall()
    if len(rows) > MAX_GEOMS:
        raise PipelineRuntimeError(f"{op}: more than {MAX_GEOMS} geometries")
    with _Run(op, secret_resolver, preview) as run:
        ds, asset = run.open(p.itemId)
        if p.band > ds.count:
            raise PipelineRuntimeError(f"{op}: bande {p.band} inexistante")
        src_crs = f"EPSG:{input_srid or 4326}"
        shapes = []
        for gj, v in rows:
            g = transform_geom(src_crs, ds.crs, json.loads(gj))
            burn = float(v) if v is not None else p.burnValue
            if not _fits(burn, ds.dtypes[0]):
                raise PipelineRuntimeError(
                    f"{op}: valeur {burn} incompatible avec le type {ds.dtypes[0]}"
                )
            shapes.append((g, burn))
        from rasterio.features import rasterize

        def post(arr: np.ndarray, win: Window) -> np.ndarray:
            if shapes:
                mask = rasterize(
                    [(g, 1) for g, _ in shapes],
                    out_shape=(win.height, win.width),
                    transform=ds.window_transform(win),
                    all_touched=p.allTouched,
                    dtype="uint8",
                )
                vals = rasterize(
                    shapes,
                    out_shape=(win.height, win.width),
                    transform=ds.window_transform(win),
                    all_touched=p.allTouched,
                    dtype="float64",
                    fill=0.0,
                )
                arr = arr.copy()
                b = p.band - 1
                arr[b] = np.where(mask == 1, vals.astype(arr.dtype), arr[b])
            return arr

        out = run.path()
        _copy(run, ds, out, post=post)
        res = run.publish(out, p.title, [asset.limit_collection_id])
    _emit_table(
        conn, view_name, [res], {k: v for k, v in _OUT_TYPES.items() if k != "raster_error"}
    )


# -------------------------------------------------------------------- SurfaceDraper


class TransformSurfaceDrapeParams(BaseModel):
    """Drape les points de l'entrée sur un raster d'élévation (MNT) : ajoute `drape_z` (valeur
    du raster sous le point), et `drape_slope` (pente en degrés) / `drape_aspect` (exposition,
    degrés depuis le nord, sens horaire) calculées sur le voisinage 3x3 (méthode de Horn). Points
    hors raster, sur cellule invalide ou géométries non ponctuelles : NULL. La géométrie d'entrée
    est conservée (2D). Pas de triangulation de nuage de points ni de breaklines (contrairement
    à FME). Au plus 20 000 points.

    `mode: geometry` : drape TOUTES les géométries (points, lignes, polygones, multi-parties) et
    remplace `geometry` par sa version 3D (Z = valeur du raster sous chaque sommet, dans le CRS
    d'entrée). `densify` insère des sommets au pas du pixel le long des lignes et des anneaux
    (échantillonnage du relief entre deux sommets) ; sinon seuls les sommets existants sont
    drapés. Un sommet hors raster ou sur cellule invalide prend `outsideZ` ; sans `outsideZ`, la
    ligne garde sa géométrie d'origine et `drape_error` explique pourquoi. Au plus 10 000
    géométries et 500 000 sommets drapés par nœud (densification comprise, estimée avant
    d'être calculée). Sortie 3D : l'écrire dans une collection typée 2D échoue à l'insertion."""

    itemId: str = Field(..., min_length=1)
    band: int = Field(1, ge=1)
    slopeAspect: bool = True
    mode: Literal["attributes", "geometry"] = "attributes"
    densify: bool = True
    outsideZ: float | None = None


def _horn(win: np.ma.MaskedArray, dx: float, dy: float) -> tuple[float | None, float | None]:
    if np.ma.getmaskarray(win).any() or win.shape != (3, 3):
        return None, None
    a = np.ma.getdata(win).astype("float64")
    dzdx = ((a[0, 2] + 2 * a[1, 2] + a[2, 2]) - (a[0, 0] + 2 * a[1, 0] + a[2, 0])) / (8 * dx)
    dzdy = ((a[2, 0] + 2 * a[2, 1] + a[2, 2]) - (a[0, 0] + 2 * a[0, 1] + a[0, 2])) / (8 * dy)
    slope = math.degrees(math.atan(math.hypot(dzdx, dzdy)))
    if dzdx == 0 and dzdy == 0:
        return slope, None  # plat : exposition indéfinie
    # dzdy positif = la valeur croît vers le sud (lignes vers le bas) -> pente descend au nord.
    # Sens de la descente (est, nord) = (-dzdx, +dzdy) ; azimut = atan2(est, nord).
    aspect = math.degrees(math.atan2(-dzdx, dzdy)) % 360.0
    return slope, aspect


def execute_drape(
    conn: DuckDBPyConnection,
    *,
    input_view: str,
    view_name: str,
    params: dict[str, Any],
    secret_resolver: "SecretResolver | None" = None,
    preview: bool = False,
    input_srid: int | None = None,
):
    p = TransformSurfaceDrapeParams.model_validate(params)
    op = "transform.surfaceDrape"
    _require_srid(op, input_srid)
    if p.mode == "geometry":
        return _drape_geometries(
            conn, input_view, view_name, p, secret_resolver, preview, input_srid
        )
    cols = _columns(conn, input_view)
    if "geometry" not in cols:
        raise PipelineRuntimeError(f"{op}: input has no 'geometry' column")
    types = {"drape_z": "DOUBLE", "drape_slope": "DOUBLE", "drape_aspect": "DOUBLE"}
    _no_clash(op, cols, list(types))
    pts = conn.execute(
        f"SELECT {STABLE_ROW_NUMBER} AS rn, "
        f"CASE WHEN geometry IS NOT NULL AND ST_GeometryType(geometry) = 'POINT' "
        f"AND NOT ST_IsEmpty(geometry) THEN ST_X(geometry) END, "
        f"CASE WHEN geometry IS NOT NULL AND ST_GeometryType(geometry) = 'POINT' "
        f"AND NOT ST_IsEmpty(geometry) THEN ST_Y(geometry) END "
        f"FROM {_qi(input_view)} {STABLE_SRC} LIMIT {MAX_POINTS + 1}"
    ).fetchall()
    if len(pts) > MAX_POINTS:
        raise PipelineRuntimeError(f"{op}: more than {MAX_POINTS} points")
    results: dict[int, dict[str, Any]] = {}
    with _Run(op, secret_resolver, preview) as run:
        ds, _ = run.open(p.itemId)
        if p.band > ds.count:
            raise PipelineRuntimeError(f"{op}: bande {p.band} inexistante")
        todo = [(rn, x, y) for rn, x, y in pts if x is not None and y is not None]
        if todo and (input_srid or 4326) != ds.crs.to_epsg():
            xs, ys = transform(
                f"EPSG:{input_srid or 4326}", ds.crs, [t[1] for t in todo], [t[2] for t in todo]
            )
            todo = [(rn, x, y) for (rn, _, _), x, y in zip(todo, xs, ys, strict=True)]
        geographic = ds.crs.is_geographic
        for rn, x, y in todo:
            run.tick()
            if not (math.isfinite(x) and math.isfinite(y)):
                continue
            try:
                r, c = ds.index(x, y)
            except (ValueError, OverflowError):
                continue
            if not (0 <= r < ds.height and 0 <= c < ds.width):
                continue
            win = ds.read(p.band, window=Window(c - 1, r - 1, 3, 3), boundless=True, masked=True)
            if win.mask.shape and win.mask[1, 1]:
                continue
            res: dict[str, float | None] = {"drape_z": float(win[1, 1])}
            if p.slopeAspect:
                rx, ry = abs(ds.res[0]), abs(ds.res[1])
                if geographic:
                    rx, ry = rx * 111320.0 * max(math.cos(math.radians(y)), 1e-6), ry * 110540.0
                res["drape_slope"], res["drape_aspect"] = _horn(win, rx, ry)
            results[rn] = res
    _emit_join(conn, input_view, view_name, types, results)


MAX_DRAPE_VERTICES = 500_000


def _drape_geometries(
    conn: DuckDBPyConnection,
    input_view: str,
    view_name: str,
    p: Any,
    secret_resolver: "SecretResolver | None",
    preview,
    input_srid: int | None,
):
    """mode=geometry : géométries 3D drapées (cf. TransformSurfaceDrapeParams)."""
    import shapely

    op = "transform.surfaceDrape"
    cols = _columns(conn, input_view)
    if "geometry" not in cols:
        raise PipelineRuntimeError(f"{op}: input has no 'geometry' column")
    _no_clash(op, cols, ["drape_error"])
    rows = conn.execute(
        f"SELECT {STABLE_ROW_NUMBER} AS rn, CASE WHEN geometry IS NOT NULL AND NOT "
        f"ST_IsEmpty(geometry) THEN ST_AsWKB(geometry) END FROM {_qi(input_view)} "
        f"{STABLE_SRC} LIMIT {MAX_GEOMS + 1}"
    ).fetchall()
    if len(rows) > MAX_GEOMS:
        raise PipelineRuntimeError(f"{op}: more than {MAX_GEOMS} geometries")
    results: dict[int, dict[str, Any]] = {}
    with _Run(op, secret_resolver, preview) as run:
        ds, _ = run.open(p.itemId)
        if p.band > ds.count:
            raise PipelineRuntimeError(f"{op}: bande {p.band} inexistante")
        band = ds.read(p.band, masked=True)  # borné par base.MAX_PIXELS (run.open)
        data, mask = np.ma.getdata(band).astype("float64"), np.ma.getmaskarray(band)
        inv = ~ds.transform
        src = f"EPSG:{input_srid or 4326}"
        reproj = (input_srid or 4326) != ds.crs.to_epsg()
        step = min(abs(ds.res[0]), abs(ds.res[1]))
        total = 0

        def to_raster(xy: np.ndarray) -> np.ndarray:
            xs, ys = transform(src, ds.crs, xy[:, 0].tolist(), xy[:, 1].tolist())
            return np.column_stack([xs, ys])

        def sample(xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
            c, r = inv * (xs, ys)
            c, r = np.floor(c).astype("int64"), np.floor(r).astype("int64")
            ok = (c >= 0) & (c < ds.width) & (r >= 0) & (r < ds.height)
            z = np.full(xs.shape, np.nan)
            z[ok] = np.where(mask[r[ok], c[ok]], np.nan, data[r[ok], c[ok]])
            return z

        for rn, wkb in rows:
            run.tick()
            if wkb is None:
                continue
            g = shapely.force_2d(shapely.from_wkb(bytes(wkb)))
            gr = shapely.transform(g, to_raster) if reproj else g
            dense = p.densify and gr.geom_type not in ("Point", "MultiPoint")
            # Budget estimé AVANT segmentize : une ligne très longue densifiée au pas du pixel
            # allouerait ses sommets avant tout contrôle (sommets existants + longueur / pas).
            est = shapely.get_num_coordinates(gr) + (shapely.length(gr) / step if dense else 0)
            if not math.isfinite(est) or total + est > MAX_DRAPE_VERTICES:
                raise PipelineRuntimeError(f"{op}: more than {MAX_DRAPE_VERTICES} vertices")
            if dense:
                gr = shapely.segmentize(gr, step)
            total += shapely.get_num_coordinates(gr)
            if total > MAX_DRAPE_VERTICES:
                raise PipelineRuntimeError(f"{op}: more than {MAX_DRAPE_VERTICES} vertices")
            xy = shapely.get_coordinates(gr)
            z = sample(xy[:, 0], xy[:, 1])
            if np.isnan(z).any():
                if p.outsideZ is None:
                    results[rn] = {
                        "drape_error": "sommet(s) hors du raster ou sur cellule invalide"
                    }
                    continue
                z = np.where(np.isnan(z), p.outsideZ, z)
            if reproj:
                bx, by = transform(ds.crs, src, xy[:, 0].tolist(), xy[:, 1].tolist())
                xy = np.column_stack([bx, by])
            g3 = shapely.set_coordinates(shapely.force_3d(gr), np.column_stack([xy, z]))
            if not all(np.isfinite(shapely.get_coordinates(g3, include_z=True)).ravel()):
                results[rn] = {"drape_error": "reprojection hors domaine"}
                continue
            results[rn] = {"wkb": shapely.to_wkb(g3)}
    frame = pd.DataFrame(
        [{"rn": rn, "wkb": r.get("wkb"), "drape_error": r.get("drape_error")}
         for rn, r in results.items()],
        columns=["rn", "wkb", "drape_error"],
    ).astype(object)  # fmt: skip
    conn.register("_r2_drape", frame)
    try:
        conn.execute(
            f"CREATE TEMP TABLE {_qi(view_name)} AS SELECT s.* EXCLUDE (_rn) REPLACE ("
            "CASE WHEN r.wkb IS NOT NULL THEN ST_GeomFromWKB(CAST(r.wkb AS BLOB)) "
            "ELSE s.geometry END AS geometry), CAST(r.drape_error AS VARCHAR) AS drape_error "
            f"FROM {numbered(_qi(input_view), '_rn')} s "
            "LEFT JOIN _r2_drape r ON r.rn = s._rn ORDER BY s._rn"
        )
    finally:
        conn.unregister("_r2_drape")
