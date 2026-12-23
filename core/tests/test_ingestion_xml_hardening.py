# SPDX-License-Identifier: Apache-2.0
"""S12 : XXE des lecteurs KML/GML (GDAL) et XML générique (REV-446), mémoire bornée de
l'inspection XML de `/uploads/inspect` (REV-453)."""

import tracemalloc

import pytest

from app.ingestion import parsers
from app.ingestion.parsers import IngestionParseError

MARKER = "XXE_SECRET_MARKER_9f3c"


@pytest.fixture()
def secret_uri(tmp_path):
    path = tmp_path / "secret.txt"
    path.write_text(MARKER)
    return path.as_uri()


def _kml(uri: str) -> bytes:
    return (
        f'<?xml version="1.0"?>\n<!DOCTYPE kml [<!ENTITY xxe SYSTEM "{uri}">]>\n'
        '<kml xmlns="http://www.opengis.net/kml/2.2"><Document><Placemark>'
        "<name>&xxe;</name><description>&xxe;</description>"
        "<Point><coordinates>1,2</coordinates></Point></Placemark></Document></kml>"
    ).encode()


def _gml(uri: str) -> bytes:
    member = (
        '<gml:featureMember><ogr:t fid="t.{i}"><ogr:geometryProperty>'
        '<gml:Point srsName="EPSG:4326"><gml:coordinates>1,2</gml:coordinates></gml:Point>'
        "</ogr:geometryProperty><ogr:name>{v}</ogr:name></ogr:t></gml:featureMember>"
    )
    return (
        f'<?xml version="1.0"?>\n<!DOCTYPE ogr:FeatureCollection '
        f'[<!ENTITY xxe SYSTEM "{uri}">]>\n'
        '<ogr:FeatureCollection xmlns:ogr="http://ogr.maptools.org/" '
        'xmlns:gml="http://www.opengis.net/gml">'
        + member.format(i=0, v="&xxe;")
        + member.format(i=1, v="b")
        + "</ogr:FeatureCollection>"
    ).encode()


def test_kml_with_an_external_entity_is_refused_without_reading_the_file(secret_uri):
    # Le pilote KML de GDAL abandonne l'analyse à tout DOCTYPE (vérifié par exécution).
    content = _kml(secret_uri)
    with pytest.raises(IngestionParseError) as exc:
        list(parsers.parse_kml(content))
    assert MARKER not in str(exc.value)
    with pytest.raises(IngestionParseError):
        parsers.list_layers(content, "x.kml")


def test_gml_external_entity_is_never_expanded(secret_uri):
    # Le pilote GML lit le document mais n'étend pas l'entité externe : champ vide.
    content = _gml(secret_uri)
    rows = list(parsers.parse_gml(content))
    assert [props["name"] for _geom, props in rows] == [None, "b"]
    assert MARKER not in repr(rows)
    assert MARKER not in repr(parsers.list_layers(content, "x.gml"))


def test_generic_xml_external_entity_is_refused(secret_uri):
    content = (
        f'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY xxe SYSTEM "{secret_uri}">]>'
        "<r><e><a>&xxe;</a></e><e><a>b</a></e></r>"
    ).encode()
    with pytest.raises(IngestionParseError) as exc:
        parsers.read_xml_header_fields(content)
    assert MARKER not in str(exc.value)


def test_xml_inspection_memory_does_not_grow_with_the_record_count(tmp_path):
    """REV-453 : le premier passage (`_find_repeated_path`) gardait chaque enregistrement
    fermé attaché à sa racine — pic mesuré 3x la taille du fichier (16 Mo pour 5,5 Mo)."""
    path = tmp_path / "big.xml"
    with path.open("w") as f:
        f.write("<root>")
        for i in range(200_000):
            f.write(f"<r><a>{i}</a><b>x</b></r>")
        f.write("</root>")
    size = path.stat().st_size
    tracemalloc.start()
    try:
        fields = parsers.read_xml_header_fields(path)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert fields == ["a", "b"]
    assert peak < size / 4, f"pic {peak} o pour un fichier de {size} o"
