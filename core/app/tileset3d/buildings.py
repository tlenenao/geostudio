# SPDX-License-Identifier: Apache-2.0
"""I06 : tuilage serveur d'une collection de bâtiments en 3D Tiles 1.0 (décision A24 :
le rendu reste deck.gl `Tile3DLayer`, ce module produit seulement le tileset).

Chaque emprise (Polygon/MultiPolygon WGS84) est extrudée à sa hauteur (champ choisi,
repli sur une hauteur par défaut) : toit triangulé (Delaunay contraint de shapely, déjà
en dépendance) + murs, sans plancher. Les bâtiments sont répartis dans un quadtree sur
leurs centroïdes ; chaque feuille est un `.b3dm` (glTF 2.0 binaire) exprimé dans un
repère local est-nord-haut (ENU) centré sur la feuille, posé sur l'ellipsoïde par la
`transform` de la tuile. Sortie : un zip `tileset.json` + `tiles/*.b3dm`, le même format
que l'hébergement de tilesets téléversés (validé et servi par le même code)."""

import io
import json
import math
import struct
import zipfile
from array import array
from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np
import shapely
from shapely.geometry import MultiPolygon, Polygon, shape
from shapely.geometry.polygon import orient

_A = 6378137.0  # WGS84
_E2 = 6.69437999014e-3
_R = 6371000.0
_MAX_DEPTH = 12


class BuildingsTilingError(ValueError):
    pass


@dataclass
class _Building:
    polygons: list[Polygon]  # lon/lat
    height: float
    lon: float
    lat: float


def _height(props: dict, field: str | None, default: float) -> float:
    raw = props.get(field) if field else None
    try:
        value = float(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default
    return value if math.isfinite(value) and value > 0 else default


def _buildings(features: Iterable[dict], field: str | None, default: float) -> list[_Building]:
    out: list[_Building] = []
    for feat in features:
        geom = feat.get("geometry")
        if not geom or geom.get("type") not in ("Polygon", "MultiPolygon"):
            continue
        g = shape(geom)
        if g.is_empty:
            continue
        polys = list(g.geoms) if isinstance(g, MultiPolygon) else [g]
        c = g.centroid
        out.append(
            _Building(polys, _height(feat.get("properties") or {}, field, default), c.x, c.y)
        )
    return out


def _ecef(lon: float, lat: float) -> tuple[float, float, float]:
    lam, phi = math.radians(lon), math.radians(lat)
    n = _A / math.sqrt(1 - _E2 * math.sin(phi) ** 2)
    return (
        n * math.cos(phi) * math.cos(lam),
        n * math.cos(phi) * math.sin(lam),
        n * (1 - _E2) * math.sin(phi),
    )


class _Enu:
    """Repère est-nord-haut tangent en (lon0, lat0, 0)."""

    def __init__(self, lon0: float, lat0: float):
        lam, phi = math.radians(lon0), math.radians(lat0)
        sl, cl, sp, cp = math.sin(lam), math.cos(lam), math.sin(phi), math.cos(phi)
        self.east = (-sl, cl, 0.0)
        self.north = (-sp * cl, -sp * sl, cp)
        self.up = (cp * cl, cp * sl, sp)
        self.origin = _ecef(lon0, lat0)

    def en(self, lon: float, lat: float) -> tuple[float, float]:
        p = _ecef(lon, lat)
        d = (p[0] - self.origin[0], p[1] - self.origin[1], p[2] - self.origin[2])
        return (
            sum(a * b for a, b in zip(self.east, d, strict=True)),
            sum(a * b for a, b in zip(self.north, d, strict=True)),
        )

    def transform(self) -> list[float]:
        """Matrice 4x4 ENU -> ECEF, ordre colonne (3D Tiles)."""
        return [*self.east, 0.0, *self.north, 0.0, *self.up, 0.0, *self.origin, 1.0]


def _mesh(buildings: list[_Building], enu: _Enu) -> tuple[array, array]:
    """Positions et normales glTF (y = haut, z = -nord), triangles non indexés."""
    pos, nor = array("f"), array("f")

    def tri(a, b, c) -> None:  # a, b, c : (e, n, u) ; ordre direct vu de l'extérieur
        u = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
        v = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
        nx, ny, nz = u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]
        length = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
        for p in (a, b, c):
            pos.extend((p[0], p[2], -p[1]))
            nor.extend((nx / length, nz / length, -ny / length))

    def base(e: float, n: float) -> float:
        # Courbure : le sol s'écarte du plan tangent de (e²+n²)/2R (~2 cm à 500 m).
        return -(e * e + n * n) / (2 * _R)

    for b in buildings:
        for poly in b.polygons:
            local = orient(shapely.transform(poly, lambda xy: _project(enu, xy)), 1.0)
            for t in shapely.constrained_delaunay_triangles(local).geoms:
                (x1, y1), (x2, y2), (x3, y3) = list(t.exterior.coords)[:3]
                if (x2 - x1) * (y3 - y1) - (x3 - x1) * (y2 - y1) < 0:
                    (x2, y2), (x3, y3) = (x3, y3), (x2, y2)
                tri(*((x, y, base(x, y) + b.height) for x, y in ((x1, y1), (x2, y2), (x3, y3))))
            for ring in (local.exterior, *local.interiors):
                coords = list(ring.coords)
                for (x1, y1), (x2, y2) in zip(coords, coords[1:], strict=False):
                    a0, b0 = (x1, y1, base(x1, y1)), (x2, y2, base(x2, y2))
                    a1, b1 = (x1, y1, a0[2] + b.height), (x2, y2, b0[2] + b.height)
                    tri(a0, b0, b1)
                    tri(a0, b1, a1)
    return pos, nor


def _project(enu: _Enu, xy):
    return np.array([enu.en(float(x), float(y)) for x, y in xy])


def _pad(data: bytes, align: int, fill: bytes) -> bytes:
    return data + fill * (-len(data) % align)


def _glb(pos: array, nor: array) -> bytes:
    count = len(pos) // 3
    xs, ys, zs = pos[0::3], pos[1::3], pos[2::3]
    bin_ = pos.tobytes() + nor.tobytes()
    vec3 = {"componentType": 5126, "count": count, "type": "VEC3"}
    gltf = {
        "asset": {"version": "2.0", "generator": "GeoStudio"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1}, "material": 0}]}],
        "materials": [
            {
                "pbrMetallicRoughness": {
                    "baseColorFactor": [0.85, 0.85, 0.82, 1.0],
                    "metallicFactor": 0.0,
                    "roughnessFactor": 1.0,
                },
                "doubleSided": True,
            }
        ],
        "buffers": [{"byteLength": len(bin_)}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": len(bin_) // 2, "target": 34962},
            {
                "buffer": 0,
                "byteOffset": len(bin_) // 2,
                "byteLength": len(bin_) // 2,
                "target": 34962,
            },
        ],
        "accessors": [
            {
                **vec3,
                "bufferView": 0,
                "min": [min(xs), min(ys), min(zs)],
                "max": [max(xs), max(ys), max(zs)],
            },
            {**vec3, "bufferView": 1},
        ],
    }
    json_chunk = _pad(json.dumps(gltf, separators=(",", ":")).encode(), 4, b" ")
    bin_chunk = _pad(bin_, 4, b"\0")
    total = 12 + 8 + len(json_chunk) + 8 + len(bin_chunk)
    return (
        struct.pack("<4sII", b"glTF", 2, total)
        + struct.pack("<I4s", len(json_chunk), b"JSON")
        + json_chunk
        + struct.pack("<I4s", len(bin_chunk), b"BIN\0")
        + bin_chunk
    )


def _b3dm(glb: bytes) -> bytes:
    # Table d'entités minimale ; sa fin doit tomber sur un multiple de 8 (spec b3dm).
    ft = json.dumps({"BATCH_LENGTH": 0}).encode()
    ft += b" " * (-(28 + len(ft)) % 8)
    return (
        struct.pack("<4sIIIIII", b"b3dm", 1, 28 + len(ft) + len(glb), len(ft), 0, 0, 0) + ft + glb
    )


def _region(buildings: list[_Building]) -> list[float]:
    w, s, e, n = shapely.total_bounds([p for b in buildings for p in b.polygons])
    top = max(b.height for b in buildings)
    return [math.radians(w), math.radians(s), math.radians(e), math.radians(n), 0.0, float(top)]


def _region_size_m(region: list[float]) -> float:
    dx = (region[2] - region[0]) * _R * math.cos((region[1] + region[3]) / 2)
    dy = (region[3] - region[1]) * _R
    return math.sqrt(dx * dx + dy * dy + region[5] ** 2)


def build_buildings_tileset_zip(
    features: Iterable[dict],
    *,
    height_field: str | None,
    default_height: float,
    max_per_tile: int = 500,
) -> bytes:
    buildings = _buildings(features, height_field, default_height)
    if not buildings:
        raise BuildingsTilingError("aucune emprise de bâtiment (Polygon/MultiPolygon) à extruder")
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        counter = iter(range(1 << 30))

        def node(items: list[_Building], depth: int) -> dict:
            region = _region(items)
            if len(items) <= max_per_tile or depth >= _MAX_DEPTH:
                # ponytail: au-delà de _MAX_DEPTH (centroïdes confondus) la feuille dépasse
                # max_per_tile ; pas de LOD simplifié (refine ADD, feuilles seules chargées).
                lons = [b.lon for b in items]
                lats = [b.lat for b in items]
                enu = _Enu((min(lons) + max(lons)) / 2, (min(lats) + max(lats)) / 2)
                uri = f"tiles/{next(counter)}.b3dm"
                zf.writestr(uri, _b3dm(_glb(*_mesh(items, enu))))
                return {
                    "boundingVolume": {"region": region},
                    "geometricError": 0,
                    "transform": enu.transform(),
                    "content": {"uri": uri},
                }
            mid_lon = (region[0] + region[2]) / 2
            mid_lat = (region[1] + region[3]) / 2
            quads: dict[tuple[bool, bool], list[_Building]] = {}
            for b in items:
                key = (math.radians(b.lon) >= mid_lon, math.radians(b.lat) >= mid_lat)
                quads.setdefault(key, []).append(b)
            return {
                "boundingVolume": {"region": region},
                "geometricError": _region_size_m(region),
                "refine": "ADD",
                "children": [node(q, depth + 1) for q in quads.values()],
            }

        root = node(buildings, 0)
        if "content" in root:  # une seule feuille : un parent sans contenu garde le LOD cohérent
            root = {
                "boundingVolume": root["boundingVolume"],
                "geometricError": _region_size_m(root["boundingVolume"]["region"]),
                "refine": "ADD",
                "children": [root],
            }
        tileset = {
            "asset": {"version": "1.0", "generator": "GeoStudio"},
            "geometricError": root["geometricError"],
            "root": root,
        }
        zf.writestr("tileset.json", json.dumps(tileset))
    return out.getvalue()
