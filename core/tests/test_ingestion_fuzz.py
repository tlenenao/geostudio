# SPDX-License-Identifier: Apache-2.0
"""T03 : fuzzing des analyseurs d'import (CSV, GeoJSON, KML/KMZ, Shapefile zippé, GPX).

Contrat vérifié sur toute entrée, même hostile : le parseur rend des couples
(géométrie à coordonnées finies, dict) ou lève `IngestionParseError` (message montré à
l'utilisateur). Toute autre exception est un défaut : le job d'import finit alors sur
l'erreur interne générique, sans motif exploitable (cf. tasks.run_ingestion_job).

GPX n'a pas de parseur dédié (`_pick_format` le refuse), mais GDAL choisit son pilote sur
le contenu : un GPX déposé sous `.kml` atteint le pilote GPX via `parse_kml`. C'est cette
surface réelle qui est fuzzée. Reproductible : profil Hypothesis `geostudio` (derandomize),
300 exemples par test ; campagne longue : `GS_FUZZ_EXAMPLES=20000 uv run pytest <ce fichier>`."""

import io
import json
import os
import zipfile
from pathlib import Path

import numpy as np
import pytest
import shapely
from hypothesis import example, given, settings
from hypothesis import strategies as st
from pyogrio.raw import write as pyogrio_write
from shapely.geometry import Point

from app.ingestion.parsers import (
    GeometryMode,
    IngestionParseError,
    list_layers,
    parse_csv_latlon,
    parse_geojson,
    parse_jsonlines,
    parse_kml,
    parse_shapefile_zip,
    read_jsonlines_header_fields,
)

LATLON = GeometryMode(kind="latlon", lat_field="lat", lon_field="lon")
AUTO = GeometryMode(kind="latlon")
WKT = GeometryMode(kind="wkt", wkt_field="wkt")
NONE = GeometryMode(kind="none")
FUZZ = settings(max_examples=int(os.environ.get("GS_FUZZ_EXAMPLES", "300")))


def _inspect(content: bytes, filename: str) -> None:
    """Jumelle d'inspection (POST /uploads/inspect) : même contrat d'échec."""
    try:
        list_layers(content, filename)
    except IngestionParseError:
        pass


def _drain(rows) -> None:
    """Consomme le flux ; seule `IngestionParseError` est une issue d'échec admise."""
    try:
        for geom, props in rows:
            assert isinstance(props, dict)
            if geom is not None:
                assert np.isfinite(shapely.get_coordinates(geom)).all(), geom.wkt
    except IngestionParseError:
        pass


# --- mutation d'octets d'un fichier valide (troncature, insertion, remplacement) -------

_TOKENS = [
    b"",
    b"\x00",
    b"\xff\xfe",
    b"<",
    b">",
    b"/>",
    b'"',
    b",",
    b"-",
    b"NaN",
    b"nan",
    b"inf",
    b"1e999",
    b"-1e999",
    b"99999999",
    b"]]]]",
    b"[[[[",
    b"{}",
    b"PK\x03\x04",
    b"<![CDATA[",
    b"&amp;",
    b"&#0;",
]


@st.composite
def _mutated(draw, seed: bytes) -> bytes:
    data = bytearray(seed)
    for _ in range(draw(st.integers(1, 6))):
        pos = draw(st.integers(0, len(data)))
        end = min(len(data), pos + draw(st.integers(0, 16)))
        repl = draw(st.one_of(st.sampled_from(_TOKENS), st.binary(max_size=8)))
        data[pos:end] = repl
    if draw(st.booleans()):
        data = data[: draw(st.integers(0, len(data)))]
    return bytes(data)


# --- GeoJSON ----------------------------------------------------------------------------

_NUM = st.one_of(
    st.floats(allow_nan=True, allow_infinity=True),
    st.integers(-(10**20), 10**20),
)
_COORDS = st.recursive(_NUM, lambda inner: st.lists(inner, max_size=5), max_leaves=30)
_GEOM_TYPES = [
    "Point",
    "MultiPoint",
    "LineString",
    "MultiLineString",
    "Polygon",
    "MultiPolygon",
    "GeometryCollection",
    "Bogus",
]
_JSON = st.recursive(
    st.none() | st.booleans() | _NUM | st.text(max_size=5),
    lambda inner: st.lists(inner, max_size=3) | st.dictionaries(st.text(max_size=4), inner),
    max_leaves=10,
)
_GEOMETRY = st.fixed_dictionaries(
    {"type": st.sampled_from(_GEOM_TYPES)},
    optional={"coordinates": _COORDS, "geometries": st.lists(_JSON, max_size=2)},
)
_FEATURE = st.one_of(
    st.fixed_dictionaries(
        {"type": st.just("Feature"), "geometry": _GEOMETRY | _JSON},
        optional={"properties": _JSON},
    ),
    _JSON,
)
_GEOJSON_SEED = json.dumps(
    {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]},
                "properties": {"nom": "a"},
            }
        ],
    }
).encode()


def _deep(open_: bytes, inner: bytes, close: bytes, n: int = 100_000) -> bytes:
    return open_ * n + inner + close * n


@FUZZ
@given(st.lists(_FEATURE, max_size=4))
@example([{"type": "Feature", "geometry": {"type": "Point", "coordinates": [float("nan"), 0]}}])
@example(
    [
        {
            "type": "Feature",
            "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [1e999, 0], [1, 1], [0, 0]]]},
        }
    ]
)
@example([{"type": "Feature", "geometry": {"type": "MultiPolygon", "coordinates": [[], 0.0]}}])
def test_fuzz_geojson_structured(features):
    # json.dumps émet NaN/Infinity, que le décodeur JSON de Python accepte en entrée
    _drain(parse_geojson(json.dumps({"type": "FeatureCollection", "features": features}).encode()))


@FUZZ
@given(_mutated(_GEOJSON_SEED))
@example(b'{"type":"FeatureCollection","features":[' + _deep(b"[", b"", b"]") + b"]}")
@example(
    b'{"type":"FeatureCollection","features":[{"geometry":'
    + _deep(b'{"type":"GeometryCollection","geometries":[', b"", b"]}", 3000)
    + b"}]}"
)
@example(_deep(b"[", b"", b"]"))
def test_fuzz_geojson_bytes(data):
    _drain(parse_geojson(data))


# --- CSV (lat/lon, WKT, sans géométrie) -------------------------------------------------

_CSV_ALPHABET = st.sampled_from(
    list("0123456789.,;|\t\"' \n\r-+eE()abNnIiFf\x00") + ["nan", "inf", "POINT", "POLYGON", "lat"]
)
_CSV_TEXT = st.lists(_CSV_ALPHABET, max_size=80).map("".join)
_WKT_TEXT = st.lists(
    st.sampled_from(
        ["POINT", "LINESTRING", "POLYGON", "MULTIPOINT", "GEOMETRYCOLLECTION", "EMPTY", " Z "]
        + ["(", ")", ",", " ", "0", "1", "-1.5", "nan", "inf", "1e999"]
    ),
    max_size=30,
).map("".join)


@FUZZ
@given(
    header=st.sampled_from(["lat,lon,nom\n", "lat;lon;nom\n", "wkt,nom\n", "", "Latitude\tX\n"]),
    body=_CSV_TEXT,
    mode=st.sampled_from([LATLON, AUTO, WKT, NONE]),
    encoding_noise=st.binary(max_size=3),
)
def test_fuzz_csv(header, body, mode, encoding_noise):
    _drain(parse_csv_latlon((header + body).encode() + encoding_noise, mode))


@FUZZ
@given(_WKT_TEXT)
@example("POINT (nan nan)")
@example("POINT (1e999 0)")
@example("POLYGON ((0 0, inf 0, 1 1, 0 0))")
def test_fuzz_csv_wkt(wkt):
    _drain(parse_csv_latlon(b"wkt,nom\n" + json.dumps(wkt).encode() + b",a\n", WKT))


# --- JSON Lines : jumelle du GeoJSON (même décodeur JSON récursif) ----------------------


@FUZZ
@given(_mutated(b'{"lat": 1, "lon": 2, "nom": {"a": [1]}}\n'))
@example(_deep(b'{"a":', b"1", b"}") + b"\n")
def test_fuzz_jsonlines(data):
    _drain(parse_jsonlines(data, AUTO))
    try:
        read_jsonlines_header_fields(data)
    except IngestionParseError:
        pass


def test_jsonlines_reencoding_too_deep_is_a_parse_error(monkeypatch):
    """Décodage réussi mais ré-encodage qui déborde (Python 3.14, pile CI de 16 Mo) :
    simulé ici pour ne pas dépendre de la taille de pile de la machine."""

    def _overflow(*_args, **_kwargs):
        raise RecursionError("Stack overflow while encoding a JSON object")

    monkeypatch.setattr(json, "dumps", _overflow)
    with pytest.raises(IngestionParseError, match="trop profondément"):
        list(parse_jsonlines(b'{"lat": 1, "lon": 2, "nom": {"a": [1]}}\n', AUTO))


# --- KML / KMZ / GPX (pilotes GDAL) -----------------------------------------------------

_KML_SEED = b"""<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2"><Document>
<Placemark id="p1"><name>a</name><Point><coordinates>2.35,48.85,0</coordinates></Point></Placemark>
<Placemark><name>b</name><Polygon><outerBoundaryIs><LinearRing>
<coordinates>0,0 1,0 1,1 0,0</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark>
</Document></kml>"""

_GPX_SEED = b"""<?xml version="1.0"?>
<gpx version="1.1" creator="t" xmlns="http://www.topografix.com/GPX/1/1">
<wpt lat="48.85" lon="2.35"><ele>35</ele><name>a</name></wpt>
<trk><name>t</name><trkseg><trkpt lat="48.85" lon="2.35"/><trkpt lat="48.86" lon="2.36"/>
</trkseg></trk></gpx>"""


def _kmz(kml: bytes) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("doc.kml", kml)
    return buf.getvalue()


@FUZZ
@given(_mutated(_KML_SEED), st.booleans())
def test_fuzz_kml_kmz(kml, as_kmz):
    content = _kmz(kml) if as_kmz else kml
    _drain(parse_kml(content))
    _inspect(content, "f.kmz" if as_kmz else "f.kml")


@FUZZ
@given(_mutated(_GPX_SEED), st.sampled_from([None, "waypoints", "tracks", "track_points"]))
@example(_GPX_SEED.replace(b'lat="48.85"', b'lat="nan"'), "waypoints")
@example(_GPX_SEED.replace(b'lon="2.35"', b'lon="1e999"'), "track_points")
def test_fuzz_gpx_via_kml(gpx, layer):
    _drain(parse_kml(gpx, layer))
    _inspect(gpx, "f.kml")


# --- Shapefile zippé : mutation de chaque membre (.shp/.shx/.dbf/.prj) et du zip ---------


@pytest.fixture(scope="module")
def shapefile_members(tmp_path_factory) -> dict[str, bytes]:
    d: Path = tmp_path_factory.mktemp("fuzz-shp")
    geometry = shapely.to_wkb(np.array([Point(1.0, 45.0), Point(2.0, 46.0)], dtype=object))
    pyogrio_write(
        str(d / "villes.shp"),
        geometry=geometry,
        field_data=[np.array(["A", "B"], dtype=object), np.array([1.5, 2.5])],
        fields=["nom", "val"],
        geometry_type="Point",
        crs="EPSG:2154",
    )
    return {p.name: p.read_bytes() for p in sorted(d.iterdir())}


def _zip(members: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in members.items():
            z.writestr(name, data)
    return buf.getvalue()


def test_shapefile_prj_outside_utf8_is_refused(shapefile_members):
    """pyogrio 0.13 lève UnboundLocalError sur un .prj non UTF-8 (trouvé par fuzzing)."""
    prj = shapefile_members["villes.prj"].replace(b'PROJCS["', b'PROJCS[\xff\xfe"', 1)
    content = _zip({**shapefile_members, "villes.prj": prj})
    with pytest.raises(IngestionParseError):
        list(parse_shapefile_zip(content))
    _inspect(content, "f.zip")


@FUZZ
@given(data=st.data())
def test_fuzz_shapefile_members(shapefile_members, data):
    members = dict(shapefile_members)
    victim = data.draw(st.sampled_from(sorted(members)))
    if data.draw(st.booleans()):
        members[victim] = data.draw(_mutated(members[victim]))
    else:
        del members[victim]
    content = _zip(members)
    _drain(parse_shapefile_zip(content))
    _inspect(content, "f.zip")


@FUZZ
@given(data=st.data())
def test_fuzz_shapefile_zip_bytes(shapefile_members, data):
    content = data.draw(_mutated(_zip(shapefile_members)))
    _drain(parse_shapefile_zip(content))
    _inspect(content, "f.zip")


def test_seeds_parse(shapefile_members):
    """Les graines non mutées s'importent : sinon le fuzzing ne fait qu'exercer le refus."""
    assert len(list(parse_geojson(_GEOJSON_SEED))) == 1
    assert len(list(parse_kml(_KML_SEED))) == 2
    assert len(list(parse_kml(_kmz(_KML_SEED)))) == 2
    assert len(list(parse_kml(_GPX_SEED, "track_points"))) == 2
    assert len(list(parse_shapefile_zip(_zip(shapefile_members)))) == 2
    assert len(list(parse_jsonlines(b'{"lat": 1, "lon": 2, "nom": {"a": [1]}}\n', AUTO))) == 1
    assert len(list(parse_csv_latlon(b"wkt,nom\nPOINT (1 2),a\n", WKT))) == 1


@pytest.mark.parametrize(
    "parse",
    [
        lambda: parse_geojson(
            b'{"type":"FeatureCollection","features":[{"geometry":'
            b'{"type":"LineString","coordinates":[[0,0],[NaN,1]]}}]}'
        ),
        lambda: parse_csv_latlon(b'wkt\n"POINT (1e999 0)"\n', WKT),
        lambda: parse_kml(_GPX_SEED.replace(b'lat="48.85"', b'lat="nan"'), "waypoints"),
    ],
)
def test_non_finite_coordinates_are_refused_explicitly(parse):
    with pytest.raises(IngestionParseError, match="coordonnées non finies"):
        list(parse())
