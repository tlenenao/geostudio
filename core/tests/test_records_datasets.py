# SPDX-License-Identifier: Apache-2.0
"""I03 : collection Records `datasets` = les collections de données, alignée sur STAC et DCAT-AP
(mêmes champs source, mêmes portes de lecture, liens croisés vers les trois représentations)."""

from app.dcat import routes as dcat_routes
from app.stac import routes as stac_routes
from tests.test_ogc_discovery import _as, _register, env  # noqa: F401  (fixture)

DATASETS = "/v1/records/collections/datasets/items"
BBOX = [1.0, 45.0, 2.0, 46.0]


def _setup(app, client, admin, *, public=True):
    for mod in (dcat_routes, stac_routes):
        app.dependency_overrides[mod.get_bbox_provider] = lambda: lambda session, info: BBOX
    _register(app, client, admin, public=public)
    _as(app, admin)
    r = client.patch(
        "/v1/collections/incidents",
        json={
            "title": "Incidents routiers",
            "description": "Accidents relevés sur le réseau",
            "keywords": ["sécurité"],
            "inspireTheme": "hh",
            "license": "etalab-2.0",
            "contact": "sig@exemple.fr",
            "temporalStart": "2024-01-01",
            "temporalEnd": "2024-12-31",
        },
    )
    assert r.status_code == 200, r.text


def _path(href: str) -> str:
    return "/" + href.split("://", 1)[1].split("/", 1)[1]


def test_datasets_collection_is_listed(env):  # noqa: F811
    _app, client, *_ = env
    ids = [c["id"] for c in client.get("/v1/records/collections").json()["collections"]]
    assert ids == ["catalog", "datasets"]
    cat = client.get("/v1/records/collections/datasets").json()
    assert (cat["id"], cat["type"], cat["itemType"]) == ("datasets", "Collection", "record")


def test_dataset_record_aligned_with_dcat_and_stac(env):  # noqa: F811
    app, client, admin, _regular, _repo = env
    _setup(app, client, admin)
    r = client.get(f"{DATASETS}/incidents")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/geo+json")
    rec = r.json()
    dcat = client.get("/v1/dcat/datasets/incidents").json()
    stac = client.get("/v1/stac/collections/incidents").json()
    props = rec["properties"]
    assert rec["id"] == dcat["dct:identifier"] == stac["id"]
    assert props["title"] == dcat["dct:title"] == stac["title"]
    assert props["description"] == dcat["dct:description"] == stac["description"]
    assert props["keywords"] == dcat["dcat:keyword"]
    assert props["license"] == stac["license"] == "etalab-2.0"
    assert props["type"] == "dataset"
    assert props["themes"][0]["concepts"] == [{"id": "hh", "url": dcat["dcat:theme"]["@id"]}]
    assert props["contacts"] == [{"emails": [{"value": "sig@exemple.fr"}]}]
    period = dcat["dct:temporal"]
    assert rec["time"] == {
        "interval": [period["dcat:startDate"]["@value"], period["dcat:endDate"]["@value"]]
    }
    assert stac["extent"]["spatial"]["bbox"] == [BBOX]
    assert rec["geometry"]["coordinates"][0][0] == [1.0, 45.0]
    links = {(link["rel"], link["type"]): link["href"] for link in rec["links"]}
    stac_href = links[("alternate", "application/json")]
    dcat_href = links[("alternate", "application/ld+json")]
    iso_href = links[("describedby", "application/xml")]
    items_href = links[("items", "application/geo+json")]
    assert stac_href.endswith("/v1/stac/collections/incidents")
    assert dcat_href.endswith("/v1/dcat/datasets/incidents")
    assert iso_href.endswith("/v1/collections/incidents/metadata")
    assert items_href.endswith("/v1/collections/incidents/items")
    for href in (stac_href, dcat_href, iso_href):
        assert client.get(_path(href)).status_code == 200, href
    # La liste porte le même record que le détail.
    feats = client.get(DATASETS).json()["features"]
    assert feats == [rec]


def test_dataset_records_follow_collection_read_gate(env):  # noqa: F811
    app, client, admin, _regular, _repo = env
    _setup(app, client, admin, public=False)
    assert [f["id"] for f in client.get(DATASETS).json()["features"]] == ["incidents"]
    _as(app, None)
    body = client.get(DATASETS).json()
    assert body["features"] == [] and body["numberMatched"] == 0
    assert client.get(f"{DATASETS}/incidents").status_code == 404


def test_dataset_records_filters_and_paging(env):  # noqa: F811
    app, client, admin, _regular, _repo = env
    _setup(app, client, admin)
    _as(app, None)

    def ids(**params):
        return [f["id"] for f in client.get(DATASETS, params=params).json()["features"]]

    assert ids(q="accidents") == ["incidents"]
    assert ids(q="SÉCURITÉ") == ["incidents"]
    assert ids(q="hydrographie") == []
    assert ids(bbox="1.5,45.5,3,47") == ["incidents"]
    assert ids(bbox="10,10,11,11") == []
    assert ids(bbox="1.5,50,3,51") == []  # longitudes communes, latitudes disjointes
    assert ids(bbox="179,44,1.5,46") == ["incidents"]  # traverse l'antiméridien
    assert ids(bbox="179,44,0.5,46") == []
    assert ids(type="dataset") == ["incidents"]
    assert ids(type="map") == []
    assert client.get(DATASETS, params={"bbox": "x"}).status_code == 400
    body = client.get(DATASETS, params={"limit": 1, "page": 2}).json()
    assert body["numberMatched"] == 1 and body["features"] == []
