# SPDX-License-Identifier: Apache-2.0
"""T04 : contrat cœur ↔ shell sur les 30 routes les plus appelées par le shell.

Le shell est typé depuis `core/openapi.json` (types TS générés, mocks e2e typés QDC-06, parité
des DTO SHELL-09) : tout cela ne prouve rien si le cœur RÉEL ne renvoie pas ce que l'OpenAPI
annonce (route qui rend un `JSONResponse` brut, schéma de réponse vide `{}`). Ce fichier joue
chaque route contre le vrai cœur sur PostGIS et valide le corps :
- route typée : contre le schéma JSON de la réponse 2xx de `core/openapi.json` ;
- route non typée (`{}` ou objet libre) : contre les clés que le shell lit (`reads`, relevées
  dans `shell/src/api/types.ts`). Le jour où la route est typée, `reads` doit disparaître.

Choix des 30 : nombre de sites d'appel dans `shell/src` (hors tests, ItemClient et appels
directs), plus les appels de démarrage de chaque page (`/me`, `/instance`, notifications).
Écartées malgré leur rang : `/geocode` (service tiers), `/routing/route` (Valhalla absent),
`/uploads/inspect` et `/export` (multipart et job), `/aggregate` (lit le lac DuckDB alimenté
par la CDC) : couvertes par leurs suites.
"""

import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
from sqlalchemy import text

from app import db
from app.auth.dependency import get_current_user, get_current_user_optional
from app.db import Base, make_session_factory, request_scoped_session
from app.main import create_app
from app.mapicons.repository import create_icon
from app.notifications.repository import create_notification
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user

REPO = Path(__file__).resolve().parents[2]
SPEC = json.loads((REPO / "core" / "openapi.json").read_text())

_ADMIN = ["id", "title", "description", "tableName", "isPublic", "editable", "geometryType"]
_ADMIN += ["srid", "pkColumn", "permissions", "featureCount", "owner", "attachmentFields"]
_ADMIN += ["sensitiveFields", "license", "producer", "temporalStart", "temporalEnd"]
_INSTANCE = ["readOnly", "etlEnabled", "exportEnabled", "appExportEnabled", "tileset3dEnabled"]
_INSTANCE += ["terrain3dEnabled", "copilotEnabled", "adminToolsEnabled", "quotasEnabled"]
_INSTANCE += ["rasterEnabled", "routingEnabled", "experimentalOpsEnabled"]
_INSTANCE += ["externalBasemapsEnabled"]

# (méthode, chemin OpenAPI, statut attendu, clés lues par le shell si la route n'est pas typée)
ROUTES: list[tuple[str, str, int, list[str] | None]] = [
    ("get", "/v1/me", 200, None),
    ("get", "/v1/instance", 200, _INSTANCE),
    ("get", "/v1/notifications", 200, None),
    ("get", "/v1/metadata-catalog", 200, None),
    ("post", "/v1/configs", 201, None),
    ("get", "/v1/configs/by-item/{item_id}", 200, None),
    ("put", "/v1/configs/by-item/{item_id}", 200, None),
    ("get", "/v1/items", 200, None),
    ("get", "/v1/items/facets", 200, None),
    ("get", "/v1/items/{item_id}", 200, None),
    ("patch", "/v1/items/{item_id}", 200, None),
    ("get", "/v1/items/{item_id}/sharing", 200, None),
    ("put", "/v1/items/{item_id}/sharing", 204, None),
    ("post", "/v1/items/{item_id}/share-links", 201, None),
    ("get", "/v1/items/{item_id}/share-links", 200, None),
    ("get", "/v1/public/items", 200, None),
    ("get", "/v1/public/items/{item_id}", 200, None),
    ("post", "/v1/groups", 201, None),
    ("get", "/v1/groups", 200, None),
    ("post", "/v1/groups/{group_id}/members", 204, None),
    ("get", "/v1/groups/{group_id}/members", 200, None),
    ("get", "/v1/users/directory", 200, ["[].id", "[].username", "[].email"]),
    ("post", "/v1/collections", 201, _ADMIN),
    ("get", "/v1/collections", 200, [f"collections[].{k}" for k in _ADMIN]),
    ("get", "/v1/collections/{collection_id}", 200, _ADMIN),
    (
        "get",
        "/v1/collections/{collection_id}/schema",
        200,
        ["collection", "pk", "geometry.column", "geometry.srid", "fields[].name"]
        + ["fields[].type", "fields[].required"],
    ),
    ("post", "/v1/collections/{collection_id}/items", 201, ["id"]),
    (
        "get",
        "/v1/collections/{collection_id}/items",
        200,
        ["type", "features[].id", "features[].properties", "features[].geometry"],
    ),
    ("get", "/v1/collections/{collection_id}/items/{fid}", 200, ["id", "properties", "geometry"]),
    ("get", "/v1/map-icons", 200, None),
]


def _ok_content(method: str, path: str, status: int) -> tuple[str, dict] | None:
    content = SPEC["paths"][path][method]["responses"][str(status)].get("content") or {}
    return next(iter(content.items()), None)


def _typed(schema: dict) -> bool:
    """Un schéma vide ou un objet libre (`additionalProperties: true` sans propriétés) ne dit
    rien au shell — y compris en élément de tableau."""
    s = schema.get("items", schema) if schema.get("type") == "array" else schema
    return bool(s) and not (set(s) <= {"additionalProperties", "title", "type"})


def _has(value: object, key: str) -> bool:
    head, _, rest = key.partition(".")
    name, many = head.removesuffix("[]"), head.endswith("[]")
    if name:
        if not isinstance(value, dict) or name not in value:
            return False
        value = value[name]
    if many:  # liste non vide exigée : une liste vide prouverait la clé par vacuité
        return isinstance(value, list) and bool(value) and all(_has(v, rest) for v in value)
    return not rest or _has(value, rest)


def _violations(route: tuple[str, str, int, list[str] | None], res) -> list[str]:
    method, path, status, reads = route
    where = f"{method.upper()} {path}"
    if res.status_code != status:
        return [f"{where} : {res.status_code} au lieu de {status} ({res.text[:300]})"]
    content = _ok_content(method, path, status)
    if content is None:
        return [] if not res.content else [f"{where} : corps inattendu sur {status}"]
    media, declared = content
    if not res.headers.get("content-type", "").startswith(media):
        return [f"{where} : content-type {res.headers.get('content-type')} au lieu de {media}"]
    body = res.json()
    if reads is not None:
        return [f"{where} : clé lue par le shell absente : {k}" for k in reads if not _has(body, k)]
    schema = {**declared["schema"], "components": SPEC["components"]}
    return [
        f"{where} : {e.json_path} : {e.message[:200]}"
        for e in Draft202012Validator(schema).iter_errors(body)
    ] + [
        f"{where} : {k} vide, schéma de l'élément non confronté" for k in _empty_lists(schema, body)
    ]


def _deref(schema: dict) -> dict:
    ref = schema.get("$ref", "")
    return SPEC["components"]["schemas"][ref.rsplit("/", 1)[-1]] if ref else schema


def _empty_lists(schema: dict, body: object) -> list[str]:
    """Les tableaux d'objets que le shell itère (corps-tableau, ou propriété de premier niveau
    tableau de `$ref`) doivent être non vides : `[]` valide tout schéma d'élément par vacuité."""
    s = _deref(schema)
    if s.get("type") == "array":
        return [] if body else ["$"]
    props = s.get("properties", {})
    return [
        f"$.{k}"
        for k, p in props.items()
        if p.get("type") == "array" and "$ref" in p.get("items", {}) and not (body or {}).get(k)
    ]


def test_contract_routes_are_thirty_distinct_operations():
    assert len({(m, p) for m, p, _, _ in ROUTES}) == len(ROUTES) == 30


@pytest.mark.parametrize("route", ROUTES, ids=lambda r: f"{r[0]} {r[1]}")
def test_route_is_declared_and_typed_or_lists_what_the_shell_reads(route):
    method, path, status, reads = route
    assert method in SPEC["paths"].get(path, {}), f"{path} absent de core/openapi.json"
    assert str(status) in SPEC["paths"][path][method]["responses"]
    content = _ok_content(method, path, status)
    if content is None:
        assert reads is None
        return
    typed = _typed(content[1]["schema"])
    # cliquet : une route typée n'a plus de liste de clés, une route non typée en a une
    assert typed == (reads is None), (
        f"{path} : {'retirer' if typed else 'ajouter'} `reads` "
        f"(schéma {'typé' if typed else 'vide'})"
    )


_SHELL_SRC = [
    p.read_text()
    for p in (REPO / "shell" / "src").rglob("*.ts*")
    if ".test." not in p.name and not {"generated", "test"} & set(p.parts)
]


@pytest.mark.parametrize("route", ROUTES, ids=lambda r: f"{r[0]} {r[1]}")
def test_route_is_still_called_by_the_shell(route):
    # `/items/{item_id}` → `/items/${…}` (le shell interpole), en début de littéral (après un
    # guillemet ou `${coreUrl}`, donc pas dans un commentaire) et suivi d'une fin de chemin
    path = route[1].removeprefix("/v1")
    rx = re.compile(
        r"[`\"}]" + re.sub(r"\\\{[^}]+\\\}", r"\\$\\{[^}]+\\}", re.escape(path)) + r"[`\"?$]"
    )
    assert any(rx.search(src) for src in _SHELL_SRC), f"{path} n'est plus appelée par le shell"


@pytest.fixture()
def contract_client(core_db, pg_engine, monkeypatch):
    monkeypatch.setenv("CORE_SHARE_LINK_TOKEN_SECRET", "contrat-t04-secret-de-test-32-octets!")
    Base.metadata.create_all(pg_engine)
    with pg_engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS contract_demo"))
        conn.execute(
            text(
                "CREATE TABLE contract_demo (id serial PRIMARY KEY, nom text NOT NULL, "
                "n integer, geom geometry(Point, 4326))"
            )
        )
    Session = make_session_factory(pg_engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        admin = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="contract-admin",
            username="admin",
            email=None,
            first_name="",
            last_name="",
            bootstrap_admin=True,
        )
        other = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="contract-other",
            username="othello",
            email="othello@example.org",
            first_name="",
            last_name="",
        )
        # amorces : `[]` validerait n'importe quel schéma d'élément (cf. `_empty_lists`)
        create_notification(
            s,
            tenant_id=tenant.id,
            recipient_user_id=admin.id,
            kind="export",
            status="succeeded",
            item_id=None,
            item_resource_type=None,
            item_title="Export",
        )
        create_icon(
            s,
            tenant_id=tenant.id,
            created_by=admin.id,
            title="Puits",
            category="eau",
            s3_key=f"{tenant.id}/puits.svg",
            content_type="image/svg+xml",
        )
        s.commit()
        s.expunge_all()
    app = create_app()

    def override_session():
        with request_scoped_session(Session) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    app.dependency_overrides[get_current_user] = lambda: admin
    app.dependency_overrides[get_current_user_optional] = lambda: admin
    yield TestClient(app), other
    with pg_engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS contract_demo"))


_VIEW = {"center": [0, 0], "zoom": 1}
_MAP = {"kind": "map", "map": {"basemap": {"style": "streets"}, "view": _VIEW}}


@pytest.mark.postgis
def test_core_responses_honour_the_contract_the_shell_is_typed_against(contract_client):
    client, other = contract_client
    by_key = {(r[0], r[1]): r for r in ROUTES}
    played: set[tuple[str, str]] = set()
    problems: list[str] = []

    def call(method: str, path: str, url: str, **kw):
        res = client.request(method.upper(), url, **kw)
        played.add((method, path))
        problems.extend(_violations(by_key[(method, path)], res))
        return res

    call("get", "/v1/me", "/v1/me")
    call("get", "/v1/instance", "/v1/instance")
    call("get", "/v1/notifications", "/v1/notifications")
    call("get", "/v1/metadata-catalog", "/v1/metadata-catalog")
    item = call("post", "/v1/configs", "/v1/configs", json={"title": "Carte", "config": _MAP})
    pk = item.json()["itemId"]
    call("get", "/v1/configs/by-item/{item_id}", f"/v1/configs/by-item/{pk}")
    call("put", "/v1/configs/by-item/{item_id}", f"/v1/configs/by-item/{pk}", json=_MAP)
    call("get", "/v1/items", "/v1/items", params={"page": 1, "pageSize": 12})
    call("get", "/v1/items/{item_id}", f"/v1/items/{pk}")
    publish = {"title": "Carte", "isPublished": True, "keywords": ["eau"]}
    call("patch", "/v1/items/{item_id}", f"/v1/items/{pk}", json=publish)
    gid = call("post", "/v1/groups", "/v1/groups", json={"name": "Équipe"}).json()["id"]
    sharing = {"public": True, "groups": [{"groupId": gid, "role": "viewer"}]}
    call("put", "/v1/items/{item_id}/sharing", f"/v1/items/{pk}/sharing", json=sharing)
    call("get", "/v1/items/{item_id}/sharing", f"/v1/items/{pk}/sharing")
    call("get", "/v1/items/facets", "/v1/items/facets")
    links = "/v1/items/{item_id}/share-links"
    call("post", links, f"/v1/items/{pk}/share-links", json={"ttlDays": 7})
    call("get", links, f"/v1/items/{pk}/share-links")
    call("get", "/v1/public/items", "/v1/public/items", params={"page": 1, "pageSize": 12})
    call("get", "/v1/public/items/{item_id}", f"/v1/public/items/{pk}")
    members = "/v1/groups/{group_id}/members"
    call("post", members, f"/v1/groups/{gid}/members", json={"userId": other.id})
    call("get", "/v1/groups", "/v1/groups")
    call("get", members, f"/v1/groups/{gid}/members")
    call("get", "/v1/users/directory", "/v1/users/directory", params={"q": "oth"})
    call("post", "/v1/collections", "/v1/collections", json={"tableName": "contract_demo"})
    cid = "contract_demo"
    call("get", "/v1/collections", "/v1/collections")
    call("get", "/v1/collections/{collection_id}", f"/v1/collections/{cid}")
    call("get", "/v1/collections/{collection_id}/schema", f"/v1/collections/{cid}/schema")
    feature = {
        "type": "Feature",
        "properties": {"nom": "a", "n": 3},
        "geometry": {"type": "Point", "coordinates": [1, 45]},
    }
    feats = "/v1/collections/{collection_id}/items"
    fid = call("post", feats, f"/v1/collections/{cid}/items", json=feature).json()["id"]
    call("get", feats, f"/v1/collections/{cid}/items")
    call("get", feats + "/{fid}", f"/v1/collections/{cid}/items/{fid}")
    call("get", "/v1/map-icons", "/v1/map-icons")

    assert not problems, "\n".join(problems)
    assert played == set(by_key), f"routes du contrat non jouées : {set(by_key) - played}"
