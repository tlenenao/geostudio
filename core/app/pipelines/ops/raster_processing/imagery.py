# SPDX-License-Identifier: Apache-2.0
"""Extraction en blob, tuilage web (WebMapTiler) et récupération d'images (ImageFetcher)."""

import math
import warnings
from typing import TYPE_CHECKING, Any, Literal

import numpy as np
import rasterio
from duckdb import DuckDBPyConnection
from pydantic import BaseModel, Field, field_validator, model_validator
from rasterio.enums import Resampling
from rasterio.io import MemoryFile
from rasterio.transform import Affine
from rasterio.warp import reproject

from app.pipelines.egress import EgressBlockedError, build_guarded_session
from app.pipelines.errors import PipelineRuntimeError
from app.pipelines.ops.raster_processing import base
from app.pipelines.ops.raster_processing.base import (
    _OUT_TYPES,
    _copy,
    _emit_join,
    _emit_table,
    _item_rows,
    _ItemColumn,
    _no_clash,
    _RowError,
    _Run,
)
from app.pipelines.ops.raster_processing.georef import _crs
from app.terrain3d.conversion import LOCAL_ONLY_GDAL

if TYPE_CHECKING:
    from app.pipelines.connector_runtime import SecretResolver

MAX_BLOB_PIXELS = 1_000_000
MAX_BLOB_BYTES = 16_000_000
MAX_TILES = 256
MAX_TILE_BYTES = 64_000_000
MAX_IMAGE_BYTES = 20_000_000
_FETCH_CHUNK = 65_536
_ORIGIN = 20037508.342789244


# ------------------------------------------------------- RasterExtractor / WebMapTiler


def _png_bytes(arr: np.ndarray) -> bytes:
    """arr : (bandes 1..4, h, w) uint8/uint16."""
    with MemoryFile() as mem, warnings.catch_warnings():
        warnings.simplefilter("ignore", rasterio.errors.NotGeoreferencedWarning)
        with mem.open(
            driver="PNG",
            width=arr.shape[2],
            height=arr.shape[1],
            count=arr.shape[0],
            dtype=arr.dtype,
        ) as o:
            o.write(arr)
        return mem.read()


class TransformRasterExtractParams(_ItemColumn):
    """Encode le raster de chaque ligne (au plus 1 million de pixels) en PNG ou GeoTIFF dans une
    colonne binaire `raster_blob` (avec `raster_format`, `raster_width`, `raster_height`). PNG :
    types 8/16 bits, 1 à 4 bandes."""

    format: Literal["png", "gtiff"] = "png"


def execute_extract(
    conn: DuckDBPyConnection,
    *,
    input_view: str,
    view_name: str,
    params: dict[str, Any],
    secret_resolver: "SecretResolver | None" = None,
    preview: bool = False,
    input_srid: int | None = None,
):
    p = TransformRasterExtractParams.model_validate(params)
    op = "transform.rasterExtract"
    cols, rows = _item_rows(conn, input_view, p.itemColumn, op)
    types = {
        "raster_blob": "BLOB",
        "raster_format": "VARCHAR",
        "raster_width": "INTEGER",
        "raster_height": "INTEGER",
        "raster_error": "VARCHAR",
    }
    _no_clash(op, cols, list(types))
    results: dict[int, dict[str, Any]] = {}
    with _Run(op, secret_resolver, preview) as run:
        for rn, item_id in rows:
            if item_id is None:
                results[rn] = {"raster_error": "identifiant de raster absent"}
                continue
            ds, _ = run.open(item_id, max_pixels=MAX_BLOB_PIXELS)
            try:
                if p.format == "png":
                    if ds.dtypes[0] not in ("uint8", "uint16") or ds.count > 4:
                        raise _RowError(
                            "PNG : types 8/16 bits et 4 bandes au plus (utiliser gtiff)"
                        )
                    data = ds.read()
                    blob = _png_bytes(data)
                else:
                    path = run.path()
                    _copy(run, ds, path)
                    with open(path, "rb") as f:
                        blob = f.read(MAX_BLOB_BYTES + 1)
                if len(blob) > MAX_BLOB_BYTES:
                    raise _RowError(f"image encodée trop volumineuse (> {MAX_BLOB_BYTES} octets)")
                results[rn] = {
                    "raster_blob": blob,
                    "raster_format": p.format,
                    "raster_width": ds.width,
                    "raster_height": ds.height,
                }
            except _RowError as exc:
                results[rn] = {"raster_error": str(exc)}
    _emit_join(conn, input_view, view_name, types, results)


def _tile_bounds(z: int, x: int, y: int) -> tuple[float, float, float, float]:
    size = 2 * _ORIGIN / 2**z
    return (
        -_ORIGIN + x * size,
        _ORIGIN - (y + 1) * size,
        -_ORIGIN + (x + 1) * size,
        _ORIGIN - y * size,
    )


def _tile_range(bounds: list[float], z: int) -> tuple[range, range]:
    n = 2**z
    w, s, e, nn = bounds
    lat = lambda v: max(-85.0511, min(85.0511, v))  # noqa: E731

    def xy(lon: float, la: float) -> tuple[float, float]:
        la_r = math.radians(lat(la))
        return (
            (lon + 180.0) / 360.0 * n,
            (1 - math.log(math.tan(la_r) + 1 / math.cos(la_r)) / math.pi) / 2 * n,
        )

    x0, y1 = xy(w, s)
    x1, y0 = xy(e, nn)
    cl = lambda v: max(0, min(n - 1, int(math.floor(v))))  # noqa: E731
    return range(cl(x0), cl(x1) + 1), range(cl(y0), cl(y1) + 1)


class TransformWebMapTilerParams(_ItemColumn):
    """Découpe le raster de chaque ligne en tuiles PNG 256x256 Web Mercator (schéma XYZ) pour
    les niveaux de zoom `minZoom` à `maxZoom` : une ligne par tuile (`z`, `x`, `y`, `tile`).
    Au plus 256 tuiles par nœud ; les tuiles entièrement vides sont omises. Données 8 bits
    utilisées telles quelles, sinon étirées entre `scale` (ou min/max de la bande 1)."""

    minZoom: int = Field(..., ge=0, le=22)
    maxZoom: int = Field(..., ge=0, le=22)
    bands: list[int] = Field(default_factory=lambda: [1], min_length=1, max_length=3)
    scale: list[float] | None = Field(None, min_length=2, max_length=2)

    @model_validator(mode="after")
    def _chk(self):
        if self.maxZoom < self.minZoom:
            raise ValueError("maxZoom must be >= minZoom")
        if len(self.bands) not in (1, 3) or any(b < 1 for b in self.bands):
            raise ValueError("bands: 1 (gris) or 3 (RVB), 1-based")
        if self.scale and not (self.scale[1] > self.scale[0]):
            raise ValueError("scale must be [min, max] with max > min")
        return self


def execute_tiler(
    conn: DuckDBPyConnection,
    *,
    input_view: str,
    view_name: str,
    params: dict[str, Any],
    secret_resolver: "SecretResolver | None" = None,
    preview: bool = False,
    input_srid: int | None = None,
):
    p = TransformWebMapTilerParams.model_validate(params)
    op = "transform.webMapTiler"
    _, rows = _item_rows(conn, input_view, p.itemColumn, op)
    out_rows: list[dict[str, Any]] = []
    total_bytes = 0
    with _Run(op, secret_resolver, preview) as run:
        # plan complet AVANT tout calcul : le plafond de tuiles est un plafond de travail
        plan: list[tuple[str, Any, Any, int, int, int]] = []
        for _, item_id in rows:
            if item_id is None:
                continue
            ds, asset = run.open(item_id)
            if max(p.bands) > ds.count:
                raise PipelineRuntimeError(f"{op}: bande inexistante")
            for z in range(p.minZoom, p.maxZoom + 1):
                xs, ys = _tile_range(asset.bounds, z)
                if len(plan) + len(xs) * len(ys) > MAX_TILES:
                    raise PipelineRuntimeError(f"{op}: plus de {MAX_TILES} tuiles")
                plan += [(item_id, ds, asset, z, x, y) for x in xs for y in ys]
        for item_id, ds, asset, z, x, y in plan:
            run.tick()
            b = _tile_bounds(z, x, y)
            dst_t = Affine((b[2] - b[0]) / 256, 0, b[0], 0, -(b[3] - b[1]) / 256, b[3])
            chans = []
            for band in p.bands:
                dst = np.full((256, 256), np.nan, dtype="float32")
                reproject(
                    source=rasterio.band(ds, band),
                    destination=dst,
                    dst_transform=dst_t,
                    dst_crs="EPSG:3857",
                    src_nodata=ds.nodata,
                    dst_nodata=np.nan,
                    resampling=Resampling.bilinear,
                    init_dest_nodata=True,
                )
                chans.append(dst)
            valid = ~np.isnan(chans[0])
            if not valid.any():
                continue
            lo: float | None
            hi: float | None
            if ds.dtypes[0] == "uint8" and not p.scale:
                lo, hi = 0.0, 255.0
            else:
                st = asset.bands[p.bands[0] - 1] if len(asset.bands) >= p.bands[0] else {}
                lo, hi = p.scale or (st.get("min"), st.get("max"))
                if lo is None or hi is None or hi <= lo:
                    raise PipelineRuntimeError(f"{op}: `scale` requis pour ce raster")
            rgb = [np.clip(np.nan_to_num(c, nan=lo), lo, hi) for c in chans]
            arr = np.stack(
                [((c - lo) / (hi - lo) * 255).astype("uint8") for c in rgb]
                + [valid.astype("uint8") * 255]
            )
            blob = _png_bytes(arr)
            total_bytes += len(blob)
            if total_bytes > MAX_TILE_BYTES:
                raise PipelineRuntimeError(
                    f"{op}: tuiles trop volumineuses (> {MAX_TILE_BYTES} octets)"
                )
            out_rows.append({"source_item_id": item_id, "z": z, "x": x, "y": y, "tile": blob})
    _emit_table(
        conn,
        view_name,
        out_rows,
        {
            "source_item_id": "VARCHAR",
            "z": "INTEGER",
            "x": "INTEGER",
            "y": "INTEGER",
            "tile": "BLOB",
        },
    )


# --------------------------------------------------------------------- ImageFetcher


class TransformImageFetchParams(BaseModel):
    """Télécharge l'image (PNG, JPEG ou GeoTIFF) dont l'URL figure dans la colonne `urlColumn`
    de chaque ligne et la publie comme raster hébergé (au plus 10 images, 20 Mo, 4 millions de
    pixels). Une image PNG/JPEG n'a pas de géoréférence : `bounds` [ouest, sud, est, nord] en
    EPSG `srid` est obligatoire ; un GeoTIFF garde la sienne. Appel réseau gardé par l'egress
    SSRF (hôtes internes refusés, IP épinglée) ; refusé en aperçu."""

    urlColumn: str = Field("url", min_length=1)
    bounds: list[float] | None = Field(None, min_length=4, max_length=4)
    srid: int = Field(4326, ge=1)
    title: str = Field("Image importée", min_length=1, max_length=200)

    @field_validator("bounds")
    @classmethod
    def _b(cls, v: Any):
        if v is not None and (not all(math.isfinite(x) for x in v) or v[2] <= v[0] or v[3] <= v[1]):
            raise ValueError(
                "bounds must be [west, south, east, north] with east>west, north>south"
            )
        return v


_MAGIC = {b"\x89PNG": "PNG", b"\xff\xd8\xff": "JPEG", b"II*\x00": "GTiff", b"MM\x00*": "GTiff"}


def _fetch(url: str, run: _Run | None = None) -> bytes:
    """Téléchargement borné en octets ET en durée : `run.tick()` à chaque bloc (un serveur
    goutte-à-goutte ne contourne pas le délai du nœud)."""
    try:
        with build_guarded_session().get(url, stream=True, timeout=(10, 30)) as resp:
            resp.raise_for_status()
            try:
                declared = int(resp.headers.get("Content-Length") or 0)
            except ValueError:
                declared = 0
            if declared > MAX_IMAGE_BYTES:
                raise _RowError("image trop volumineuse")
            buf = bytearray()
            for chunk in resp.iter_content(_FETCH_CHUNK):
                if run is not None:
                    run.tick()
                buf += chunk
                if len(buf) > MAX_IMAGE_BYTES:
                    raise _RowError(f"image trop volumineuse (> {MAX_IMAGE_BYTES} octets)")
            return bytes(buf)
    except EgressBlockedError as exc:
        raise PipelineRuntimeError(f"transform.imageFetch: egress refusé : {exc}") from exc
    except Exception as exc:
        if isinstance(exc, _RowError | PipelineRuntimeError):
            raise
        if type(exc).__module__.startswith(("requests", "urllib3")):
            raise _RowError(f"téléchargement impossible : {type(exc).__name__}") from exc
        raise


def execute_image_fetch(
    conn: DuckDBPyConnection,
    *,
    input_view: str,
    view_name: str,
    params: dict[str, Any],
    secret_resolver: "SecretResolver | None" = None,
    preview: bool = False,
    input_srid: int | None = None,
):
    p = TransformImageFetchParams.model_validate(params)
    op = "transform.imageFetch"
    if preview:
        raise PipelineRuntimeError(f"{op}: indisponible en aperçu (appel réseau et publication)")
    cols, rows = _item_rows(conn, input_view, p.urlColumn, op)
    _no_clash(op, cols, list(_OUT_TYPES))
    results: dict[int, dict[str, Any]] = {}
    with _Run(op, secret_resolver, preview) as run:
        run.require_publish()
        for rn, url in rows:
            run.tick()
            if url is None:
                results[rn] = {"raster_error": "URL absente"}
                continue
            try:
                raw = _fetch(url, run)
                kind = next((v for k, v in _MAGIC.items() if raw.startswith(k)), None)
                if kind is None:
                    raise _RowError("format d'image non pris en charge (PNG, JPEG, GeoTIFF)")
                out = run.path()
                with warnings.catch_warnings(), rasterio.Env(**LOCAL_ONLY_GDAL):
                    warnings.simplefilter("ignore", rasterio.errors.NotGeoreferencedWarning)
                    mem_ctx = MemoryFile(raw)
                    with mem_ctx as mem, mem.open(driver=kind) as src:
                        if src.width * src.height > base.MAX_PIXELS:
                            raise _RowError(f"image trop grande (> {base.MAX_PIXELS} pixels)")
                        if src.count > 4:
                            raise _RowError("plus de 4 bandes")
                        if kind == "GTiff" and src.crs is not None:
                            _copy(run, src, out)
                        else:
                            if p.bounds is None:
                                raise _RowError("image non géoréférencée : `bounds` requis")
                            w, s, e, n = p.bounds
                            t = Affine((e - w) / src.width, 0, w, 0, (s - n) / src.height, n)
                            _copy(run, src, out, transform_=t, crs=_crs(p.srid, op), nodata=None)
                results[rn] = run.publish(out, p.title, [None], "image.tif")
            except _RowError as exc:
                results[rn] = {"raster_error": str(exc)}
    _emit_join(conn, input_view, view_name, _OUT_TYPES, results)
