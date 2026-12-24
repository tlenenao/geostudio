# SPDX-License-Identifier: Apache-2.0
"""REV-446 : un KML/GML qui déclare une entité externe n'exfiltre jamais un fichier local
(GDAL/expat ne résout pas les entités externes), ni à l'import ni à l'inspection."""

from pathlib import Path

import pytest

from app.ingestion.parsers import IngestionParseError, list_layers, parse_gml, parse_kml

_SECRET = "s3cr3t-xxe-canary"

_KML = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE kml [<!ENTITY xxe SYSTEM "file://{path}">]>
<kml xmlns="http://www.opengis.net/kml/2.2"><Document><Placemark>
<name>&xxe;</name><description>&xxe;</description>
<Point><coordinates>2.35,48.85</coordinates></Point>
</Placemark></Document></kml>
"""

_GML = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE ogr:FeatureCollection [<!ENTITY xxe SYSTEM "file://{path}">]>
<ogr:FeatureCollection xmlns:ogr="http://ogr.maptools.org/"
  xmlns:gml="http://www.opengis.net/gml">
<gml:featureMember><ogr:villes gml:id="v.1">
<ogr:geometryProperty><gml:Point srsName="EPSG:4326"><gml:coordinates>2.35,48.85</gml:coordinates>
</gml:Point></ogr:geometryProperty>
<ogr:nom>&xxe;</ogr:nom>
</ogr:villes></gml:featureMember>
</ogr:FeatureCollection>
"""


@pytest.fixture()
def secret_file(tmp_path: Path) -> Path:
    p = tmp_path / "secret.txt"
    p.write_text(_SECRET)
    return p


def _never_leaks(parse, payload: bytes) -> None:
    try:
        rows = list(parse(payload))
    except IngestionParseError:
        return  # refus propre : rien n'est lu
    assert rows, "le document doit au moins produire l'entité (sinon le test ne prouve rien)"
    assert _SECRET not in repr(rows)


@pytest.mark.parametrize(
    "template, parse", [(_KML, parse_kml), (_GML, parse_gml)], ids=["kml", "gml"]
)
def test_external_entity_is_not_resolved_on_import(secret_file, template, parse):
    _never_leaks(parse, template.format(path=secret_file).encode())


@pytest.mark.parametrize("template, name", [(_KML, "a.kml"), (_GML, "a.gml")], ids=["kml", "gml"])
def test_external_entity_is_not_resolved_on_inspect(secret_file, template, name):
    try:
        layers = list_layers(template.format(path=secret_file).encode(), name)
    except IngestionParseError:
        return
    assert _SECRET not in repr(layers)
