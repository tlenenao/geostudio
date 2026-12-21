# SPDX-License-Identifier: Apache-2.0
"""Widgets carte inline -> items `map` référencés par props.mapItemId (D13, v0.5-F)

Migration de DONNÉES (aucun objet de schéma). Chaque widget carte d'une app/dashboard/site qui
porte au moins un réglage inline non vide devient un item `map` (même tenant, même propriétaire,
`is_public`/`is_published` et partages de groupe copiés depuis l'app, sinon un lecteur de l'app
ne lirait pas la carte). L'app reçoit une nouvelle révision (l'ancienne reste dans l'historique).
Audit : `item.create` par carte, `config.migrate_map_widgets` par app (acteur `system`).
Un widget dont la carte ne passerait pas la validation d'écriture reste inline (compté).

Le downgrade défait une conversion seulement si ni l'app ni ses cartes n'ont été modifiées depuis
et qu'aucune autre config ne référence ces cartes ; sinon il laisse tout en l'état et le signale.
Une conversion défaite est marquée (`config.migrate_map_widgets.reverted`, l'audit reste
append-only) pour n'être jamais défaite une seconde fois.

Revision ID: 0251
Revises: 0250
Create Date: 2026-12-07
"""

import json
import uuid
from datetime import UTC, datetime

import sqlalchemy as sa

from alembic import op

revision = "0251"
down_revision = "0250"
branch_labels = None
depends_on = None

# Copie figée de app.ingestion.importer.BLANK_BASEMAP_STYLE : fond de repli d'un widget sans
# `basemapStyle`. Jamais lu depuis `get_settings()` : le job de migration (Helm) ne reçoit que
# DATABASE_URL, un déploiement air-gapped recevrait sinon le fond externe.
BLANK_BASEMAP_STYLE = "/basemaps/blank.json"

# Copie figée de app.configs.map_widgets.INLINE_MAP_KEYS (une migration ne suit pas le code).
INLINE_KEYS = (
    "basemapStyle",
    "terrain",
    "center",
    "zoom",
    "cameraPitch",
    "cameraBearing",
    "layers",
)
ACTION = "config.migrate_map_widgets"
REVERTED = f"{ACTION}.reverted"
APP_KINDS = ("app", "dashboard", "site")
BATCH = 200
DEFAULT_CENTER = [2.4, 46.6]  # vue par défaut du widget carte du shell (mapWidget.tsx)
DEFAULT_ZOOM = 5

_JSON = sa.bindparam("data", type_=sa.JSON)
_PAYLOAD = sa.bindparam("payload", type_=sa.JSON)


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _json(value):
    return value if isinstance(value, dict) else json.loads(value)


def _widgets(node: object) -> list[dict]:
    # Copie figée de app.configs.document_validation.widget_nodes (pages, modales comprises).
    found: list[dict] = []
    if isinstance(node, dict):
        if isinstance(node.get("widget"), str):
            found.append(node)
        for value in node.values():
            found += _widgets(value)
    elif isinstance(node, list):
        for value in node:
            found += _widgets(value)
    return found


def _has_inline(props: dict) -> bool:
    return any(props.get(k) not in (None, "", [], {}) for k in INLINE_KEYS)


def _map_document(props: dict, fallback_style: str) -> dict | None:
    """Document `kind: map` équivalent aux réglages du widget, ou None s'il serait refusé à
    l'écriture (schéma strict + règles de `document_warnings`)."""
    from app.configs.document_validation import document_warnings
    from app.configs.schemas import BuilderConfig, MapConfig

    try:
        view: dict = {
            "center": props.get("center") or DEFAULT_CENTER,
            "zoom": float(props.get("zoom") if props.get("zoom") is not None else DEFAULT_ZOOM),
        }
        if props.get("cameraPitch"):
            view["pitch"] = float(props["cameraPitch"])
        if props.get("cameraBearing"):
            view["bearing"] = float(props["cameraBearing"])
        raw: dict = {
            "basemap": {"style": props.get("basemapStyle") or fallback_style},
            "view": view,
            "layers": props.get("layers") or [],
        }
        if props.get("terrain"):
            raw["terrain"] = props["terrain"]
        config = BuilderConfig(kind="map", map=MapConfig.model_validate(raw))
    except (ValueError, TypeError):  # pydantic.ValidationError hérite de ValueError
        return None
    if document_warnings(config):
        return None
    return config.model_dump(by_alias=True, mode="json")


def _audit(conn, *, tenant_id, action, object_type, object_id, payload, now) -> None:
    conn.execute(
        sa.text(
            "INSERT INTO audit_log (tenant_id, actor_id, actor_kind, action, object_type,"
            " object_id, payload, created_at)"
            " VALUES (:t, NULL, 'system', :a, :ot, :oid, :payload, :now)"
        ).bindparams(_PAYLOAD),
        {
            "t": tenant_id,
            "a": action,
            "ot": object_type,
            "oid": object_id,
            "payload": payload,
            "now": now,
        },
    )


def _create_map(conn, *, tenant_id, owner_id, app_id, title, is_public, is_published, doc) -> str:
    map_id, map_config_id, now = uuid.uuid4().hex, uuid.uuid4().hex, _now()
    conn.execute(
        sa.text(
            "INSERT INTO items (id, tenant_id, owner_id, resource_type, title, keywords,"
            " is_public, is_published, created_at, updated_at)"
            " VALUES (:id, :t, :o, 'map', :title, '[]', :pub, :publ, :now, :now)"
        ),
        {
            "id": map_id,
            "t": tenant_id,
            "o": owner_id,
            "title": title,
            "pub": bool(is_public),
            "publ": bool(is_published),
            "now": now,
        },
    )
    conn.execute(
        sa.text(
            "INSERT INTO configs (id, tenant_id, kind, item_id, current_version, created_at,"
            " updated_at) VALUES (:id, :t, 'map', :item, 1, :now, :now)"
        ),
        {"id": map_config_id, "t": tenant_id, "item": map_id, "now": now},
    )
    conn.execute(
        sa.text(
            "INSERT INTO config_revisions (tenant_id, config_id, version, data, created_at)"
            " VALUES (:t, :c, 1, :data, :now)"
        ).bindparams(_JSON),
        {"t": tenant_id, "c": map_config_id, "data": doc, "now": now},
    )
    conn.execute(
        sa.text(
            "INSERT INTO item_shares (item_id, group_id, tenant_id, role, expires_at)"
            " SELECT :map, group_id, tenant_id, role, expires_at FROM item_shares"
            " WHERE item_id = :app"
        ),
        {"map": map_id, "app": app_id},
    )
    _audit(
        conn,
        tenant_id=tenant_id,
        action="item.create",
        object_type="item",
        object_id=map_id,
        payload={"title": title, "migratedFrom": app_id},
        now=now,
    )
    return map_id


def upgrade() -> None:
    conn = op.get_bind()
    fallback_style = BLANK_BASEMAP_STYLE
    skipped = converted = 0
    last_id = ""
    while True:  # par lots (clé de pagination = configs.id), jamais toutes les configs en mémoire
        rows = conn.execute(
            sa.text(
                "SELECT c.id, c.tenant_id, c.item_id, i.owner_id, i.title, i.is_public,"
                " i.is_published, r.version, r.data"
                " FROM configs c JOIN items i ON i.id = c.item_id"
                " JOIN LATERAL (SELECT version, data FROM config_revisions"
                "   WHERE config_id = c.id ORDER BY version DESC LIMIT 1) r ON true"
                " WHERE c.kind IN :kinds AND c.id > :last ORDER BY c.id LIMIT :n"
            ).bindparams(sa.bindparam("kinds", expanding=True)),
            {"kinds": list(APP_KINDS), "last": last_id, "n": BATCH},
        ).all()
        if not rows:
            break
        last_id = rows[-1][0]
        for config_id, tenant_id, app_id, owner_id, title, pub, publ, version, data in rows:
            doc = _json(data)
            created: list[str] = []
            for node in _widgets(doc):
                props = node.get("props") if isinstance(node.get("props"), dict) else {}
                if node.get("widget") != "map" or props.get("mapItemId") or not _has_inline(props):
                    continue
                map_doc = _map_document(props, fallback_style)
                if map_doc is None:
                    skipped += 1
                    continue
                created.append(
                    _create_map(
                        conn,
                        tenant_id=tenant_id,
                        owner_id=owner_id,
                        app_id=app_id,
                        title=f"{title} — carte {len(created) + 1}",
                        is_public=pub,
                        is_published=publ,
                        doc=map_doc,
                    )
                )
                node["props"] = {k: v for k, v in props.items() if k not in INLINE_KEYS} | {
                    "mapItemId": created[-1]
                }
            if not created:
                continue
            converted += 1
            now, to_version = _now(), version + 1
            conn.execute(
                sa.text(
                    "INSERT INTO config_revisions (tenant_id, config_id, version, data, created_at)"
                    " VALUES (:t, :c, :v, :data, :now)"
                ).bindparams(_JSON),
                {"t": tenant_id, "c": config_id, "v": to_version, "data": doc, "now": now},
            )
            conn.execute(
                sa.text("UPDATE configs SET current_version = :v, updated_at = :now WHERE id = :c"),
                {"v": to_version, "now": now, "c": config_id},
            )
            _audit(
                conn,
                tenant_id=tenant_id,
                action=ACTION,
                object_type="config",
                object_id=config_id,
                now=now,
                payload={"fromVersion": version, "toVersion": to_version, "mapItemIds": created},
            )
    print(f"0251 : {converted} app(s) convertie(s)")
    if skipped:
        print(f"0251 : {skipped} widget(s) carte laissé(s) inline (carte refusée à l'écriture)")


def _scalar(conn, sql: str, **params):
    return conn.execute(sa.text(sql), params).scalar()


def _revertible(conn, config_id: str, info: dict) -> bool:
    latest = _scalar(
        conn, "SELECT max(version) FROM config_revisions WHERE config_id = :c", c=config_id
    )
    if latest != info["toVersion"]:
        return False  # app modifiée depuis la migration
    for map_id in info["mapItemIds"]:
        if _scalar(
            conn,
            "SELECT count(*) FROM config_revisions r JOIN configs c ON c.id = r.config_id"
            " WHERE c.item_id = :i AND r.version > 1",
            i=map_id,
        ):
            return False  # carte modifiée depuis la migration
        if _scalar(
            conn,
            "SELECT count(*) FROM config_revisions r JOIN configs c ON c.id = r.config_id"
            " WHERE c.id <> :app AND c.item_id <> :i AND strpos(r.data::text, :i) > 0",
            app=config_id,
            i=map_id,
        ):
            return False  # carte référencée par une autre config
    return True


def downgrade() -> None:
    conn = op.get_bind()
    reverted = {
        row[0]
        for row in conn.execute(
            sa.text("SELECT object_id FROM audit_log WHERE action = :a"), {"a": REVERTED}
        )
    }
    kept = 0
    rows = conn.execute(
        sa.text(
            "SELECT id, tenant_id, object_id, payload FROM audit_log WHERE action = :a"
            " ORDER BY id DESC"
        ),
        {"a": ACTION},
    ).all()
    for audit_id, tenant_id, config_id, payload in rows:
        if str(audit_id) in reverted:
            continue
        info = _json(payload)
        if not _revertible(conn, config_id, info):
            kept += 1
            continue
        conn.execute(
            sa.text("DELETE FROM config_revisions WHERE config_id = :c AND version = :v"),
            {"c": config_id, "v": info["toVersion"]},
        )
        conn.execute(
            sa.text("UPDATE configs SET current_version = :v, updated_at = :now WHERE id = :c"),
            {"v": info["fromVersion"], "now": _now(), "c": config_id},
        )
        for map_id in info["mapItemIds"]:
            p = {"i": map_id}
            conn.execute(
                sa.text(
                    "DELETE FROM config_revisions WHERE config_id IN"
                    " (SELECT id FROM configs WHERE item_id = :i)"
                ),
                p,
            )
            conn.execute(sa.text("DELETE FROM configs WHERE item_id = :i"), p)
            conn.execute(sa.text("DELETE FROM item_shares WHERE item_id = :i"), p)
            conn.execute(sa.text("DELETE FROM items WHERE id = :i"), p)
        _audit(
            conn,
            tenant_id=tenant_id,
            action=REVERTED,
            object_type="audit_log",
            object_id=str(audit_id),
            payload={"configId": config_id},
            now=_now(),
        )
    if kept:
        print(
            f"0251 downgrade : {kept} app(s) ou carte(s) modifiée(s) depuis, laissée(s) en l'état"
        )
