# SPDX-License-Identifier: Apache-2.0
"""I06 : tuilage serveur d'une collection de bâtiments en 3D Tiles (pur, sans base)."""

import io
import json
import math
import struct
import zipfile

import pytest

from app.tileset3d.buildings import BuildingsTilingError, build_buildings_tileset_zip
from app.tileset3d.storage import validate_tileset_zip


def _square(lon: float, lat: float, d: float = 0.0001, **props) -> dict:
    ring = [[lon, lat], [lon + d, lat], [lon + d, lat + d], [lon, lat + d], [lon, lat]]
    return {
        "type": "Feature",
        "geometry": {"type": "Polygon", "coordinates": [ring]},
        "properties": props,
    }


def _read(zip_bytes: bytes) -> tuple[dict, dict[str, bytes]]:
    zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    files = {n: zf.read(n) for n in zf.namelist()}
    return json.loads(files["tileset.json"]), files


def _glb_of(b3dm: bytes) -> tuple[dict, bytes]:
    assert b3dm[:4] == b"b3dm"
    _, _, length, ft_json, ft_bin, bt_json, bt_bin = struct.unpack("<4sIIIIII", b3dm[:28])
    assert length == len(b3dm)
    glb = b3dm[28 + ft_json + ft_bin + bt_json + bt_bin :]
    assert glb[:4] == b"glTF"
    json_len = struct.unpack("<I", glb[12:16])[0]
    gltf = json.loads(glb[20 : 20 + json_len])
    bin_chunk = glb[20 + json_len + 8 :]
    return gltf, bin_chunk


def _positions(gltf: dict, bin_chunk: bytes) -> list[tuple[float, float, float]]:
    acc = gltf["accessors"][gltf["meshes"][0]["primitives"][0]["attributes"]["POSITION"]]
    view = gltf["bufferViews"][acc["bufferView"]]
    raw = bin_chunk[view["byteOffset"] : view["byteOffset"] + view["byteLength"]]
    flat = struct.unpack(f"<{acc['count'] * 3}f", raw)
    return [flat[i : i + 3] for i in range(0, len(flat), 3)]


def _leaves(tile: dict) -> list[dict]:
    if "children" not in tile:
        return [tile]
    return [leaf for child in tile["children"] for leaf in _leaves(child)]


def test_single_building_is_extruded_to_its_height_and_passes_validation():
    zip_bytes = build_buildings_tileset_zip(
        [_square(2.35, 48.85, hauteur=12.5)], height_field="hauteur", default_height=3.0
    )
    tileset, files = _read(zip_bytes)
    assert tileset["asset"]["version"] == "1.0"
    leaf = _leaves(tileset["root"])[0]
    gltf, bin_chunk = _glb_of(files[leaf["content"]["uri"]])
    ys = [p[1] for p in _positions(gltf, bin_chunk)]  # glTF y = hauteur (y-up)
    assert max(ys) == pytest.approx(12.5, abs=1e-3)
    assert min(ys) == pytest.approx(0.0, abs=1e-3)
    # carré : 2 triangles de toit + 4 murs x 2 triangles = 10 triangles non indexés
    acc = gltf["accessors"][gltf["meshes"][0]["primitives"][0]["attributes"]["POSITION"]]
    assert acc["count"] == 30
    assert tileset["root"]["boundingVolume"]["region"][5] == pytest.approx(12.5)
    # Le zip produit franchit la même validation qu'un tileset téléversé.
    result = validate_tileset_zip(
        io.BytesIO(zip_bytes),  # type: ignore[arg-type]
        max_entries=100,
        max_total_bytes=10**9,
        max_entry_bytes=10**9,
    )
    assert result.tileset_json_path == "tileset.json"


def test_local_frame_is_metric_and_centered_on_the_tile():
    zip_bytes = build_buildings_tileset_zip(
        [_square(2.35, 48.85, d=0.001, h=10)], height_field="h", default_height=3.0
    )
    tileset, files = _read(zip_bytes)
    leaf = _leaves(tileset["root"])[0]
    pts = _positions(*_glb_of(files[leaf["content"]["uri"]]))
    xs = [p[0] for p in pts]
    zs = [p[2] for p in pts]
    # 0,001° de longitude à 48,85° ≈ 73 m ; de latitude ≈ 111 m ; centrés sur le tuile.
    assert max(xs) - min(xs) == pytest.approx(73.4, rel=0.01)
    assert max(zs) - min(zs) == pytest.approx(111.2, rel=0.01)
    assert max(xs) == pytest.approx(-min(xs), rel=0.01)
    # Transform ENU -> ECEF : la translation est le centre sur l'ellipsoïde (~6,37e6 m).
    t = leaf["transform"]
    assert math.dist((0, 0, 0), (t[12], t[13], t[14])) == pytest.approx(6.366e6, rel=0.001)


def test_missing_or_invalid_height_falls_back_to_default():
    zip_bytes = build_buildings_tileset_zip(
        [_square(2.35, 48.85, h=None), _square(2.36, 48.85, h="abc"), _square(2.37, 48.85, h=-4)],
        height_field="h",
        default_height=7.0,
    )
    tileset, files = _read(zip_bytes)
    ys = [
        p[1]
        for leaf in _leaves(tileset["root"])
        for p in _positions(*_glb_of(files[leaf["content"]["uri"]]))
    ]
    assert max(ys) == pytest.approx(7.0, abs=1e-3)
    assert min(ys) == pytest.approx(0.0, abs=0.1)  # aucune hauteur négative extrudée


def test_collection_is_split_into_a_quadtree_of_bounded_tiles():
    feats = [_square(2.30 + i * 0.001, 48.80 + j * 0.001) for i in range(10) for j in range(10)]
    zip_bytes = build_buildings_tileset_zip(
        feats, height_field=None, default_height=5.0, max_per_tile=10
    )
    tileset, files = _read(zip_bytes)
    leaves = _leaves(tileset["root"])
    assert len(leaves) > 1
    assert "content" not in tileset["root"]
    assert tileset["root"]["geometricError"] > 0
    total = 0
    for leaf in leaves:
        assert leaf["geometricError"] == 0
        gltf, _ = _glb_of(files[leaf["content"]["uri"]])
        acc = gltf["accessors"][gltf["meshes"][0]["primitives"][0]["attributes"]["POSITION"]]
        n = acc["count"] // 30
        assert n <= 10
        total += n
    assert total == 100


def test_polygon_with_hole_and_multipolygon_are_extruded():
    outer = [[2.35, 48.85], [2.351, 48.85], [2.351, 48.851], [2.35, 48.851], [2.35, 48.85]]
    hole = [
        [2.3503, 48.8503],
        [2.3503, 48.8507],
        [2.3507, 48.8507],
        [2.3507, 48.8503],
        [2.3503, 48.8503],
    ]
    feats = [
        {
            "type": "Feature",
            "geometry": {"type": "Polygon", "coordinates": [outer, hole]},
            "properties": {},
        },
        {
            "type": "Feature",
            "geometry": {"type": "MultiPolygon", "coordinates": [[outer], [outer]]},
            "properties": {},
        },
    ]
    tileset, files = _read(
        build_buildings_tileset_zip(feats, height_field=None, default_height=4.0)
    )
    leaf = _leaves(tileset["root"])[0]
    gltf, _ = _glb_of(files[leaf["content"]["uri"]])
    count = gltf["accessors"][gltf["meshes"][0]["primitives"][0]["attributes"]["POSITION"]]["count"]
    # trou : 8 triangles de toit (couronne) + 8 murs x 2 ; multipolygone : 2 x 10.
    assert count == (8 + 16) * 3 + 2 * 30


def test_no_polygon_is_an_explicit_error():
    point = {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [2.35, 48.85]},
        "properties": {},
    }
    with pytest.raises(BuildingsTilingError):
        build_buildings_tileset_zip([point], height_field=None, default_height=3.0)
