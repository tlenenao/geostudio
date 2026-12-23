# SPDX-License-Identifier: Apache-2.0
"""GEO-01 : fiche ISO 19139 valide XSD, DCAT-AP valide SHACL — mêmes fonctions qu'en CI."""

from app.dcat import routes as dcat_routes
from scripts.standards_validate import validate_dcat, validate_iso19139
from tests.test_ogc_discovery import _as, _register, env  # noqa: F401  (fixture)

NS = {
    "gmd": "http://www.isotc211.org/2005/gmd",
    "gco": "http://www.isotc211.org/2005/gco",
    "gml": "http://www.opengis.net/gml/3.2",
}


def test_iso19139_of_a_documented_collection_is_xsd_valid(env):  # noqa: F811
    app, client, admin, _regular, _repo = env
    app.dependency_overrides[dcat_routes.get_bbox_provider] = lambda: (
        lambda s, i: [1.0, 45.0, 2.0, 46.0]
    )
    _register(app, client, admin, public=True)
    _as(app, admin)
    client.patch(
        "/v1/collections/incidents",
        json={
            "keywords": ["sécurité"],
            "inspireTheme": "hh",
            "license": "etalab-2.0",
            "contact": "sig@exemple.fr",
            "lineage": "Saisie terrain",
        },
    )
    assert validate_iso19139(client.get("/v1/collections/incidents/metadata").text) == []


def test_iso19139_of_a_bare_collection_is_xsd_valid(env):  # noqa: F811
    app, client, admin, _regular, _repo = env
    app.dependency_overrides[dcat_routes.get_bbox_provider] = lambda: lambda s, i: None
    _register(app, client, admin, public=True)
    assert validate_iso19139(client.get("/v1/collections/incidents/metadata").text) == []


def test_xsd_gate_catches_a_broken_record():
    errors = validate_iso19139(
        '<gmd:MD_Metadata xmlns:gmd="http://www.isotc211.org/2005/gmd"><gmd:nope/></gmd:MD_Metadata>'
    )
    assert errors


def test_shacl_gate_catches_a_dataset_without_title():
    doc = (
        '{"@context": {"dcat": "http://www.w3.org/ns/dcat#"}, "@id": "http://x/d",'
        ' "@type": "dcat:Dataset"}'
    )
    assert validate_dcat(doc)


def test_iso19139_of_a_fully_documented_collection_is_complete_and_xsd_valid(env):  # noqa: F811
    """I07 : en-tête ISO 19115 complet, édition, maintenance et emprise temporelle."""
    import xml.etree.ElementTree as ET

    app, client, admin, _regular, _repo = env
    app.dependency_overrides[dcat_routes.get_bbox_provider] = lambda: lambda s, i: None
    _register(app, client, admin, public=True)
    _as(app, admin)
    r = client.patch(
        "/v1/collections/incidents",
        json={
            "updateFrequency": "annual",
            "version": "2.1",
            "temporalStart": "2020-01-01",
        },
    )
    assert r.status_code == 200, r.text
    xml = client.get("/v1/collections/incidents/metadata").text
    assert validate_iso19139(xml) == []
    root = ET.fromstring(xml)
    assert root.findtext("gmd:metadataStandardName/gco:CharacterString", namespaces=NS)
    assert root.find("gmd:characterSet/gmd:MD_CharacterSetCode", NS).get("codeListValue") == "utf8"
    assert root.findtext(".//gmd:edition/gco:CharacterString", namespaces=NS) == "2.1"
    freq = root.find(".//gmd:MD_MaintenanceFrequencyCode", NS)
    assert freq.get("codeListValue") == "annually"
    assert root.findtext(".//gml:beginPosition", namespaces=NS) == "2020-01-01"
    assert root.find(".//gml:endPosition", NS).get("indeterminatePosition") == "now"


def _item(client, kind="app", **patch):
    r = client.post(
        "/v1/configs",
        json={
            "title": "Plan <vélo>",
            "config": {"kind": kind, "layout": {"type": "grid", "items": []}},
        },
    )
    assert r.status_code == 201, r.text
    item_id = r.json()["itemId"]
    if patch:
        assert client.patch(f"/v1/items/{item_id}", json=patch).status_code == 200
    return item_id


def test_iso19139_of_an_item_is_complete_and_xsd_valid(env):  # noqa: F811
    """I07 : fiche ISO 19139 des métadonnées d'item (carte, app, tableau de bord…)."""
    import xml.etree.ElementTree as ET

    app, client, admin, _regular, _repo = env
    _as(app, admin)
    item_id = _item(
        client,
        abstract="Pistes & bandes",
        keywords=["mobilité"],
        license="etalab-2.0",
        language="en",
        contentStatus="authoritative",
    )
    r = client.get(f"/v1/items/{item_id}/metadata")
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("application/xml")
    assert validate_iso19139(r.text) == []
    root = ET.fromstring(r.content)
    assert root.findtext("gmd:fileIdentifier/gco:CharacterString", namespaces=NS) == item_id
    assert root.findtext("gmd:hierarchyLevelName/gco:CharacterString", namespaces=NS) == "app"
    assert root.find("gmd:language/gmd:LanguageCode", NS).get("codeListValue") == "eng"
    assert root.findtext(".//gmd:citation//gmd:title/gco:CharacterString", namespaces=NS) == (
        "Plan <vélo>"
    )
    assert root.findtext(".//gmd:abstract/gco:CharacterString", namespaces=NS) == "Pistes & bandes"
    words = [e.text for e in root.iterfind(".//gmd:keyword/gco:CharacterString", NS)]
    assert words == ["mobilité"]
    assert root.find(".//gmd:status/gmd:MD_ProgressCode", NS).get("codeListValue") == "completed"
    assert root.findtext(".//gmd:linkage/gmd:URL", namespaces=NS).endswith(
        f"/records/collections/catalog/items/{item_id}"
    )
    # le record OGC API Records pointe vers sa fiche ISO
    record = client.get(f"/v1/records/collections/catalog/items/{item_id}").json()
    assert any(
        link["rel"] == "describedby" and link["href"].endswith(f"/items/{item_id}/metadata")
        for link in record["links"]
    )


def test_item_iso19139_follows_record_visibility(env):  # noqa: F811
    app, client, admin, _regular, _repo = env
    _as(app, admin)
    private = _item(client)
    published = _item(client, kind="dashboard", isPublished=True)
    assert client.get(f"/v1/items/{private}/metadata").status_code == 200
    _as(app, None)
    assert client.get(f"/v1/items/{private}/metadata").status_code == 404
    assert client.get("/v1/items/nope/metadata").status_code == 404
    anon = client.get(f"/v1/items/{published}/metadata")
    assert anon.status_code == 200 and validate_iso19139(anon.text) == []


def test_item_iso19139_with_thumbnail_extent_and_obsolete_status_is_xsd_valid():
    """Branches non atteintes par l'API de test : vignette, emprise, item déprécié."""
    from types import SimpleNamespace

    from app.records.iso19139 import item_metadata

    item = SimpleNamespace(
        pk="m1",
        resourceType="map",
        language="fr",
        updatedAt="2026-12-01T10:00:00+00:00",
        date="2026-11-01T10:00:00+00:00",
        title="Carte",
        abstract="",
        license="",
        contentStatus="deprecated",
        thumbnailUrl="/items/m1/thumbnail",
        keywords=[],
        bbox=[1.0, 45.0, 2.0, 46.0],
    )
    xml = item_metadata(item=item, base="http://h/v1", record_url="http://h/r", publisher="Org")
    assert validate_iso19139(xml) == []
    assert 'codeListValue="obsolete"' in xml
    assert "http://h/v1/items/m1/thumbnail" in xml and "westBoundLongitude" in xml
