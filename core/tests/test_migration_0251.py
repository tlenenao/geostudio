# SPDX-License-Identifier: Apache-2.0
"""Migration 0251 (D13) sur base NON VIDE, dans les deux sens (piège n°8) : widgets carte
inline convertis en items `map`, partage copié, révision d'app, audit, downgrade prudent."""

import copy
import json

import pytest
import sqlalchemy as sa

from alembic import command
from app.configs.document_validation import document_warnings
from app.configs.schemas import BuilderConfig
from tests.test_migrations_p09 import _cfg, _scalar, _seed_base
from tests.test_migrations_p09 import throwaway_database_url as _throwaway

pytestmark = pytest.mark.postgis
throwaway_database_url = _throwaway

DS = [{"id": "ds", "type": "features", "service": "core", "layer": "c1", "query": {}}]


def _grid(*items: dict) -> dict:
    return {"type": "grid", "breakpoints": {}, "items": list(items)}


def _map(wid: str, props: dict) -> dict:
    return {"id": wid, "widget": "map", "x": 0, "y": 0, "w": 6, "h": 6, "props": props}


DASHBOARD = {
    "version": 1,
    "kind": "dashboard",
    "dataSources": DS,
    "layout": _grid(
        _map(
            "inline",
            {
                "dataSourceId": "ds",
                "basemapStyle": "https://s/style.json",
                "zoom": 9,
                "center": [4.8, 45.7],
                "cameraPitch": 30,
                "layers": [],
                "popup": {"titleField": "nom"},
            },
        ),
        _map("plain", {"dataSourceId": "ds"}),
        _map("empty", {"dataSourceId": "ds", "layers": [], "basemapStyle": ""}),
    ),
}
# Réglage partiel (zoom seul) + couche invalide (kind inconnu) + couche hors règle d'écriture.
APP = {
    "version": 1,
    "kind": "app",
    "dataSources": DS,
    "layout": _grid(
        _map("partial", {"dataSourceId": "ds", "zoom": 7}),
        _map("bad", {"layers": [{"id": "l", "title": "L", "kind": "nope"}]}),
        _map("loose", {"layers": [{"id": "l", "title": "L", "kind": "raster"}]}),
    ),
}
SITE = {
    "version": 1,
    "kind": "site",
    "pages": [
        {"id": "p1", "name": "Accueil", "layout": _grid(_map("m1", {"center": [2, 47]}))},
        {"id": "p2", "name": "Suite", "layout": _grid(_map("m2", {"zoom": 4}))},
    ],
}


def _ins(conn, sql: str, **params) -> None:
    conn.execute(sa.text(sql), params)


def _add_app(conn, *, app_id: str, tenant: str, owner: str, kind: str, doc: dict, **flags) -> None:
    _ins(
        conn,
        "INSERT INTO items (id, tenant_id, owner_id, resource_type, title, keywords, is_public,"
        " is_published, created_at, updated_at)"
        " VALUES (:id, :t, :o, :k, :title, '[]', :pub, :publ, now(), now())",
        id=app_id,
        t=tenant,
        o=owner,
        k=kind,
        title=f"Titre {app_id}",
        pub=flags.get("public", False),
        publ=flags.get("published", False),
    )
    _ins(
        conn,
        "INSERT INTO configs (id, tenant_id, kind, item_id, current_version, created_at,"
        " updated_at) VALUES (:id, :t, :k, :item, 1, now(), now())",
        id=f"cfg-{app_id}",
        t=tenant,
        k=kind,
        item=app_id,
    )
    conn.execute(
        sa.text(
            "INSERT INTO config_revisions (tenant_id, config_id, version, data, created_at)"
            " VALUES (:t, :c, 1, :data, now())"
        ).bindparams(sa.bindparam("data", type_=sa.JSON)),
        {"t": tenant, "c": f"cfg-{app_id}", "data": doc},
    )


def _seed(conn) -> None:
    _seed_base(conn)  # tenant t1, rôle r1, utilisateur u1
    _ins(conn, "INSERT INTO tenants (id, slug, name, created_at) VALUES ('t2','t2','T2',now())")
    _ins(
        conn,
        "INSERT INTO roles (id, tenant_id, name, slug, is_built_in, privileges, created_at,"
        " updated_at) VALUES ('r2','t2','A','a',true,'[]',now(),now())",
    )
    _ins(
        conn,
        "INSERT INTO users (id, tenant_id, oidc_sub, username, first_name, last_name, is_admin,"
        " role_id, created_at, updated_at)"
        " VALUES ('u2','t2','s2','bob','','',false,'r2',now(),now())",
    )
    _ins(
        conn,
        "INSERT INTO groups (id, tenant_id, name, created_by, created_at)"
        " VALUES ('g1','t1','G','u1',now())",
    )
    _add_app(
        conn, app_id="dash", tenant="t1", owner="u1", kind="dashboard", doc=DASHBOARD, public=True
    )
    _ins(
        conn,
        "INSERT INTO item_shares (item_id, group_id, tenant_id, role)"
        " VALUES ('dash','g1','t1','editor')",
    )
    _add_app(conn, app_id="app", tenant="t2", owner="u2", kind="app", doc=APP, published=True)
    _add_app(conn, app_id="site", tenant="t1", owner="u1", kind="site", doc=SITE)


def _rows(url: str, sql: str, **params) -> list:
    eng = sa.create_engine(url)
    try:
        with eng.connect() as conn:
            return list(conn.execute(sa.text(sql), params).all())
    finally:
        eng.dispose()


def _latest(url: str, config_id: str) -> dict:
    data = _scalar(
        url,
        f"SELECT data FROM config_revisions WHERE config_id='{config_id}'"
        " ORDER BY version DESC LIMIT 1",
    )
    return data if isinstance(data, dict) else json.loads(data)


def _widgets(url: str, app: str) -> dict:
    doc = _latest(url, f"cfg-{app}")
    layouts = [doc["layout"]] if doc.get("layout") else [p["layout"] for p in doc["pages"]]
    return {w["id"]: w["props"] for lay in layouts for w in lay["items"]}


def _map_doc(url: str, map_id: str) -> dict:
    data = _scalar(
        url,
        "SELECT r.data FROM config_revisions r JOIN configs c ON c.id = r.config_id"
        f" WHERE c.item_id='{map_id}' AND c.kind='map' AND r.version=1",
    )
    return data if isinstance(data, dict) else json.loads(data)


def _upgrade(url: str) -> None:
    command.upgrade(_cfg(), "0250")
    eng = sa.create_engine(url)
    with eng.begin() as conn:
        _seed(conn)
    eng.dispose()
    command.upgrade(_cfg(), "0251")


def test_0251_converts_inline_widgets_and_round_trips(throwaway_database_url):
    url = throwaway_database_url
    _upgrade(url)

    dash = _widgets(url, "dash")
    map_id = dash["inline"]["mapItemId"]
    assert set(dash["inline"]) == {"dataSourceId", "popup", "mapItemId"}
    assert dash["inline"]["popup"] == {"titleField": "nom"}
    assert dash["plain"] == {"dataSourceId": "ds"}
    assert "mapItemId" not in dash["empty"]  # réglages vides = pas de carte à référencer
    item = _rows(
        url,
        "SELECT tenant_id, owner_id, resource_type, title, is_public, is_published FROM items"
        " WHERE id = :i",
        i=map_id,
    )[0]
    assert tuple(item) == ("t1", "u1", "map", "Titre dash — carte 1", True, False)
    assert _rows(url, "SELECT group_id, role FROM item_shares WHERE item_id = :i", i=map_id) == [
        ("g1", "editor")
    ]
    doc = _map_doc(url, map_id)
    assert doc["kind"] == "map"
    assert doc["map"]["basemap"] == {"style": "https://s/style.json"}
    assert doc["map"]["view"]["center"] == [4.8, 45.7]
    assert doc["map"]["view"]["zoom"] == 9
    assert doc["map"]["view"]["pitch"] == 30
    # La carte créée passe la validation stricte d'écriture (piège « stricte à l'écriture »).
    assert document_warnings(BuilderConfig.model_validate(doc)) == []
    assert _rows(
        url, "SELECT kind, current_version, tenant_id FROM configs WHERE item_id = :i", i=map_id
    ) == [("map", 1, "t1")]

    # Réglages partiels, tenant t2, app publiée : propagation de is_published, fond par défaut.
    app = _widgets(url, "app")
    partial_id = app["partial"]["mapItemId"]
    assert app["partial"] == {"dataSourceId": "ds", "mapItemId": partial_id}
    pdoc = _map_doc(url, partial_id)
    assert pdoc["map"]["view"] == {
        "center": [2.4, 46.6],
        "zoom": 7.0,
        "pitch": None,
        "bearing": None,
    }
    # Repli figé (style vierge), indépendant de CORE_EXTERNAL_BASEMAPS_ENABLED.
    assert pdoc["map"]["basemap"]["style"] == "/basemaps/blank.json"
    assert _rows(
        url, "SELECT tenant_id, owner_id, is_published FROM items WHERE id = :i", i=partial_id
    ) == [("t2", "u2", True)]
    # Couche invalide (schéma) ou refusée à l'écriture : widget laissé inline.
    assert app["bad"] == APP["layout"]["items"][1]["props"]
    assert app["loose"] == APP["layout"]["items"][2]["props"]

    # Site : widgets de chaque page convertis, numérotation par app.
    site = _widgets(url, "site")
    titles = [
        _scalar(url, f"SELECT title FROM items WHERE id = '{site[w]['mapItemId']}'")
        for w in ("m1", "m2")
    ]
    assert titles == ["Titre site — carte 1", "Titre site — carte 2"]

    assert _scalar(url, "SELECT current_version FROM configs WHERE id='cfg-dash'") == 2
    assert _scalar(url, "SELECT count(*) FROM config_revisions WHERE config_id='cfg-dash'") == 2
    audits = _rows(
        url,
        "SELECT tenant_id, actor_kind, object_id, payload FROM audit_log"
        " WHERE action = 'config.migrate_map_widgets' ORDER BY object_id",
    )
    assert [(a[0], a[1], a[2]) for a in audits] == [
        ("t2", "system", "cfg-app"),
        ("t1", "system", "cfg-dash"),
        ("t1", "system", "cfg-site"),
    ]
    dash_payload = audits[1][3] if isinstance(audits[1][3], dict) else json.loads(audits[1][3])
    assert dash_payload == {"fromVersion": 1, "toVersion": 2, "mapItemIds": [map_id]}
    assert _scalar(url, "SELECT count(*) FROM audit_log WHERE action='item.create'") == 4
    assert _scalar(url, "SELECT count(*) FROM items WHERE resource_type='map'") == 4

    command.downgrade(_cfg(), "0250")
    assert _latest(url, "cfg-dash") == DASHBOARD
    assert _latest(url, "cfg-app") == APP
    assert _latest(url, "cfg-site") == SITE
    assert _scalar(url, "SELECT current_version FROM configs WHERE id='cfg-dash'") == 1
    assert _scalar(url, "SELECT count(*) FROM items WHERE resource_type='map'") == 0
    assert _scalar(url, "SELECT count(*) FROM configs WHERE kind='map'") == 0
    assert _scalar(url, "SELECT count(*) FROM item_shares WHERE item_id <> 'dash'") == 0
    assert _rows(url, "SELECT group_id, role FROM item_shares WHERE item_id='dash'") == [
        ("g1", "editor")
    ]

    # Rejouable : remonter reconvertit, sans doublon.
    command.upgrade(_cfg(), "0251")
    assert "mapItemId" in _widgets(url, "dash")["inline"]
    assert _scalar(url, "SELECT count(*) FROM items WHERE resource_type='map'") == 4
    assert _scalar(url, "SELECT current_version FROM configs WHERE id='cfg-dash'") == 2


def test_0251_downgrade_keeps_apps_and_maps_edited_since(throwaway_database_url):
    url = throwaway_database_url
    _upgrade(url)
    site_maps = [w["mapItemId"] for w in _widgets(url, "site").values()]
    app_map = _widgets(url, "app")["partial"]["mapItemId"]
    eng = sa.create_engine(url)
    with eng.begin() as conn:
        # Le dashboard a été modifié depuis la migration (révision 3).
        edited = copy.deepcopy(_latest(url, "cfg-dash"))
        edited["layout"]["items"][1]["props"]["title"] = "édité"
        conn.execute(
            sa.text(
                "INSERT INTO config_revisions (tenant_id, config_id, version, data, created_at)"
                " VALUES ('t1','cfg-dash',3,:data,now())"
            ).bindparams(sa.bindparam("data", type_=sa.JSON)),
            {"data": edited},
        )
        conn.execute(sa.text("UPDATE configs SET current_version=3 WHERE id='cfg-dash'"))
        # Une carte de l'app de t2 a été modifiée (révision 2) : l'app garde sa référence.
        _ins(
            conn,
            "INSERT INTO config_revisions (tenant_id, config_id, version, data, created_at)"
            " SELECT tenant_id, config_id, 2, data, now() FROM config_revisions r"
            " WHERE r.config_id = (SELECT id FROM configs WHERE item_id = :i)",
            i=app_map,
        )
    eng.dispose()

    command.downgrade(_cfg(), "0250")
    assert _scalar(url, "SELECT current_version FROM configs WHERE id='cfg-dash'") == 3
    assert _scalar(url, "SELECT current_version FROM configs WHERE id='cfg-app'") == 2
    assert _scalar(url, f"SELECT count(*) FROM items WHERE id = '{app_map}'") == 1
    assert _latest(url, "cfg-site") == SITE
    assert (
        _scalar(url, f"SELECT count(*) FROM items WHERE id IN ('{site_maps[0]}','{site_maps[1]}')")
        == 0
    )

    # Une conversion déjà défaite n'est jamais rejouée à l'envers une seconde fois : sinon la
    # révision humaine écrite ensuite, de même numéro que l'ancienne conversion, serait supprimée.
    human = copy.deepcopy(SITE)
    human["pages"][0]["name"] = "Humain"
    eng = sa.create_engine(url)
    with eng.begin() as conn:
        conn.execute(
            sa.text(
                "INSERT INTO config_revisions (tenant_id, config_id, version, data, created_at)"
                " VALUES ('t1','cfg-site',2,:data,now())"
            ).bindparams(sa.bindparam("data", type_=sa.JSON)),
            {"data": human},
        )
        _ins(conn, "UPDATE configs SET current_version = 2 WHERE id = 'cfg-site'")
    eng.dispose()
    command.upgrade(_cfg(), "0251")
    assert _scalar(url, "SELECT current_version FROM configs WHERE id='cfg-site'") == 3
    command.downgrade(_cfg(), "0250")
    assert _latest(url, "cfg-site") == human
    assert _scalar(url, "SELECT current_version FROM configs WHERE id='cfg-site'") == 2
