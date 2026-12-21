# SPDX-License-Identifier: Apache-2.0
"""GEO-01 : fiche ISO 19139 valide XSD, DCAT-AP valide SHACL — mêmes fonctions qu'en CI."""

from app.dcat import routes as dcat_routes
from scripts.standards_validate import validate_dcat, validate_iso19139
from tests.test_ogc_discovery import _as, _register, env  # noqa: F401  (fixture)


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
