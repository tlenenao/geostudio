# SPDX-License-Identifier: Apache-2.0
"""T06 : plans d'exécution gelés des 20 requêtes les plus chaudes.

Chaque entrée appelle la VRAIE fonction de dépôt (pas une copie du SQL) ; le SQL réellement émis
est capturé puis passé à EXPLAIN. La forme du plan (nœuds, tables, index, sans coûts) est comparée
à l'instantané `sql_plans/hot_queries.json`. Un plan qui change (index supprimé, requête réécrite,
prédicat qui n'est plus indexable) fait échouer la porte : la revue juge, puis on régénère avec
`GEOSTUDIO_UPDATE_SQL_PLANS=1 uv run pytest tests/test_sql_plans_frozen.py`.

Déterminisme : TRUNCATE, volume fixe (_ROWS lignes clonées) et ANALYZE dans une seule transaction,
annulée à la fin (rien ne fuit vers les autres tests). `enable_seqscan = off` comme test_p24_scans :
un Seq Scan restant signifie « aucun index ne couvre le prédicat ».
"""

import json
import os
import uuid
from collections.abc import Callable
from pathlib import Path

import pytest
from sqlalchemy import event, text
from sqlalchemy.orm import Session

from app.apikeys.service import authenticate
from app.collections.repository import get_collection, list_visible_collections
from app.configs.models import Config, ConfigRevision
from app.configs.repository import get_config_by_item, list_configs_by_kind_and_tenant
from app.db import init_db, make_engine
from app.features.tile_cache import data_version
from app.history.service import list_entity_history
from app.items.models import Item
from app.items.repository import get_access_facts, get_item, list_items, list_published_items
from app.notifications.repository import (
    count_unread_notifications,
    get_notification_preference,
    list_notifications,
)
from app.outbox.emit import has_subscribers
from app.pipelines.repository import get_latest_run
from app.sharing.repository import roles_for_collections, roles_for_items
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user

SNAPSHOT = Path(__file__).parent / "sql_plans" / "hot_queries.json"
UPDATE = os.environ.get("GEOSTUDIO_UPDATE_SQL_PLANS") == "1"

# Seq Scan toléré : requête -> raison. Toute autre requête chaude doit être servie par un index.
# « FULL » (index parcouru en entier) reste visible dans l'instantané sans être interdit : c'est le
# côté construit d'une jointure par hachage, un choix légitime du planificateur.
_CATALOG = (
    "catalogue : la visibilité est un OU (propriétaire, public, publié, partage) qu'aucun index "
    "B-tree ne sert, et une instance = une organisation (P22) rend tenant_id non sélectif"
)
SEQ_SCAN_ALLOWED: dict[str, str] = {"items.list_all": _CATALOG, "items.list_public": _CATALOG}


def _hot(ctx: dict) -> dict[str, Callable[[Session], object]]:
    t, u, i = ctx["tenant"], ctx["user"], ctx["item"]
    return {
        # Chemin d'authentification, à chaque requête
        "auth.default_tenant": lambda s: get_or_create_default_tenant(s),
        "auth.user_by_sub": lambda s: get_or_create_user(
            s,
            tenant_id=t,
            oidc_sub="sub-1",
            username="alice",
            email=None,
            first_name="",
            last_name="",
        ),
        "auth.api_key": lambda s: authenticate(
            s, token="gsk_abcdefabcdef_" + "x" * 32, tenant_id=t
        ),
        # Catalogue et autorisation can()
        "items.get": lambda s: get_item(s, tenant_id=t, item_id=i, current_user_id=u),
        "items.access_facts": lambda s: get_access_facts(s, tenant_id=t, item_id=i),
        "items.roles": lambda s: roles_for_items(s, tenant_id=t, user_id=u, item_ids=[i]),
        "items.list_all": lambda s: list_items(
            s,
            tenant_id=t,
            current_user_id=u,
            q=None,
            resource_type=None,
            scope="all",
            page=1,
            page_size=12,
        ),
        "items.list_public": lambda s: list_published_items(s, tenant_id=t),
        # Configurations (ouverture d'une app/carte, ordonnanceur d'alertes)
        "configs.by_item": lambda s: get_config_by_item(s, i),
        "configs.by_kind": lambda s: list_configs_by_kind_and_tenant(s, kind="alert", tenant_id=t),
        # Notifications (badge interrogé par le shell)
        "notifications.unread": lambda s: count_unread_notifications(
            s, tenant_id=t, recipient_user_id=u, preference="all"
        ),
        "notifications.list": lambda s: list_notifications(
            s, tenant_id=t, recipient_user_id=u, preference="all", page=1, page_size=20
        ),
        "notifications.preference": lambda s: get_notification_preference(
            s, tenant_id=t, user_id=u
        ),
        # Collections, tuiles et écritures d'entités
        "collections.get": lambda s: get_collection(s, tenant_id=t, collection_id="col"),
        "collections.visible": lambda s: list_visible_collections(
            s, tenant_id=t, user_id=u, can_see_all=False
        ),
        "collections.roles": lambda s: roles_for_collections(
            s, tenant_id=t, user_id=u, collection_ids=["col"]
        ),
        "tiles.data_version": lambda s: data_version(s, "c_col"),
        "outbox.has_subscribers": lambda s: has_subscribers(
            s, tenant_id=t, event_type="feature.changed"
        ),
        "history.entity": lambda s: list_entity_history(
            s, tenant_id=t, collection_id="col", fid="1"
        ),
        # Exécutions de pipelines (vue détaillée, sondée)
        "pipelines.latest_run": lambda s: get_latest_run(s, tenant_id=t, pipeline_item_id=i),
    }


def _shape(node: dict, depth: int = 0) -> list[str]:
    """Nœud de plan sans coûts ni estimations : type, jointure, table, index."""
    label = node["Node Type"]
    for key, fmt in (
        ("Join Type", " {}"),
        ("Strategy", " [{}]"),
        ("Relation Name", " on {}"),
        ("Index Name", " using {}"),
        ("Subplan Name", " ({})"),
    ):
        if key in node:
            label += fmt.format(node[key])
    if "Index Name" in node and "Index Cond" not in node:
        label += " FULL"  # index parcouru en entier : un Seq Scan déguisé, aucun prédicat indexé
    lines = ["  " * depth + label]
    for child in node.get("Plans", []):
        lines += _shape(child, depth + 1)
    return lines


_APP = {
    "kind": "app",
    "layout": {"type": "grid", "items": [{"widget": "map", "x": 0, "y": 0, "w": 4, "h": 4}]},
}


_ROWS = 2000
_CLONES = (
    ("users", "'id', 'u'||g, 'oidc_sub', 's'||g, 'username', 'n'||g"),
    ("items", "'id', 'i'||g, 'owner_id', 'u'||g"),
    (
        "configs",
        "'id', 'c'||g, 'item_id', 'i'||g, 'kind', (ARRAY['app','map','alert','pipe'])[g % 4 + 1]",
    ),
    ("config_revisions", "'id', 100000 + g, 'config_id', 'c'||g"),
)


def _clone_sql(table: str, overrides: str) -> str:
    """Duplique la ligne témoin de `table` :n fois, colonnes `overrides` réécrites (g = 1..n)."""
    return (
        f"INSERT INTO {table} SELECT (jsonb_populate_record(NULL::{table}, "
        f"to_jsonb(r) || jsonb_build_object({overrides}))).* "
        f"FROM (SELECT * FROM {table} LIMIT 1) r, generate_series(1, :n) g"
    )


def _seed(s: Session) -> dict:
    tenant = get_or_create_default_tenant(s)
    user = get_or_create_user(
        s,
        tenant_id=tenant.id,
        oidc_sub="sub-1",
        username="alice",
        email=None,
        first_name="",
        last_name="",
    )
    item_id = uuid.uuid4().hex
    s.add(Item(id=item_id, tenant_id=tenant.id, owner_id=user.id, resource_type="app", title="x"))
    s.flush()
    cid = uuid.uuid4().hex
    s.add(Config(id=cid, tenant_id=tenant.id, kind="app", item_id=item_id, current_version=1))
    s.flush()
    s.add(ConfigRevision(tenant_id=tenant.id, config_id=cid, version=1, data=_APP))
    s.flush()
    # Volume : sur des tables à une ligne, tout plan se vaut (parcours complet d'un index en boucle
    # interne compris). On clone la ligne témoin pour que les plans ressemblent à la production.
    for table, overrides in _CLONES:
        s.execute(text(_clone_sql(table, overrides)), {"n": _ROWS})
    return {"tenant": tenant.id, "user": user.id, "item": item_id}


def _explain(conn, statement: str, params: object) -> list[str]:
    raw = conn.exec_driver_sql("EXPLAIN (FORMAT JSON) " + statement, params).scalar_one()
    return _shape(raw[0]["Plan"])


def _capture(core_db, tables: list[str]) -> dict[str, list[dict]]:
    engine = make_engine(core_db)
    init_db(engine)
    out: dict[str, list[dict]] = {}
    try:
        with engine.connect() as conn, conn.begin() as trans:
            s = Session(bind=conn, join_transaction_mode="create_savepoint")
            # TRUNCATE dans la transaction : fichiers neufs (ni lignes ni pages mortes laissées par
            # un test ou run antérieur, qui changeraient relpages donc le plan) ; annulé à la fin.
            conn.execute(text("TRUNCATE " + ", ".join(f'"{t}"' for t in tables) + " CASCADE"))
            # Une table restée vide garde les statistiques d'un test antérieur (ANALYZE sans ligne
            # ne les écrase pas) : son plan dépendait de l'ordre des tests. Purgées ici, dans la
            # même transaction annulée (rôle superutilisateur de la base de test, comme en CI).
            conn.execute(
                text("DELETE FROM pg_statistic WHERE starelid = ANY(CAST(:t AS regclass[]))"),
                {"t": [f'"{t}"' for t in tables]},
            )
            # create_all pose les index d'une table dans l'ordre d'un set (variable d'un process à
            # l'autre) ; à coût égal (deux index au même préfixe), le planificateur départage par
            # OID : le plan dépendait de la base. Index recréés par ordre de nom, même transaction.
            indexes = conn.execute(
                text(
                    "SELECT i.indexrelid::regclass::text, pg_get_indexdef(i.indexrelid) "
                    "FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid "
                    "WHERE i.indrelid = ANY(CAST(:t AS regclass[])) AND NOT EXISTS "
                    "(SELECT 1 FROM pg_constraint k WHERE k.conindid = i.indexrelid) "
                    "ORDER BY c.relname"
                ),
                {"t": [f'"{t}"' for t in tables]},
            ).all()
            for name, _ in indexes:
                conn.exec_driver_sql(f"DROP INDEX {name}")
            for _, ddl in indexes:
                conn.exec_driver_sql(ddl)
            ctx = _seed(s)
            conn.execute(text("ANALYZE"))
            conn.execute(text("SET LOCAL enable_seqscan = off"))
            for name, call in _hot(ctx).items():
                seen: list[tuple[str, object]] = []

                def _grab(_c, _cur, statement, parameters, _ctx, _many, seen=seen):
                    if statement.lstrip().upper().startswith(("SELECT", "WITH")):
                        seen.append((statement, parameters))

                savepoint = s.begin_nested()  # annule les écritures des get_or_create_*
                event.listen(engine, "before_cursor_execute", _grab)
                try:
                    call(s)
                    s.flush()
                finally:
                    event.remove(engine, "before_cursor_execute", _grab)
                    savepoint.rollback()
                out[name] = [
                    {"sql": " ".join(st.split()), "plan": _explain(conn, st, pa)} for st, pa in seen
                ]
            trans.rollback()
    finally:
        engine.dispose()
    return out


@pytest.fixture(scope="module")
def plans(_core_schema, test_db_url):
    _engine, (_probe, tables) = _core_schema
    captured = _capture(test_db_url, tables)
    if UPDATE:
        SNAPSHOT.parent.mkdir(exist_ok=True)
        SNAPSHOT.write_text(json.dumps(captured, indent=2, ensure_ascii=False) + "\n")
    return captured


def test_twenty_hot_queries_are_covered(plans):
    assert len(plans) == 20
    assert all(plans.values()), [n for n, e in plans.items() if not e]  # chaque entrée émet du SQL


def test_no_seq_scan_outside_allowlist(plans):
    offenders = {
        name: [line.strip() for e in entries for line in e["plan"] if "Seq Scan" in line]
        for name, entries in plans.items()
        if name not in SEQ_SCAN_ALLOWED
    }
    assert not {n: v for n, v in offenders.items() if v}, offenders
    stale = [
        n
        for n in SEQ_SCAN_ALLOWED
        if not any("Seq Scan" in ln for e in plans[n] for ln in e["plan"])
    ]
    assert not stale, f"plus de Seq Scan : retirer {stale} de SEQ_SCAN_ALLOWED"


@pytest.mark.parametrize("name", sorted(_hot({"tenant": "", "user": "", "item": ""})))
def test_plan_matches_frozen_snapshot(plans, name):
    frozen = json.loads(SNAPSHOT.read_text())
    assert name in frozen, (
        f"{name} absent de l'instantané : régénérer (GEOSTUDIO_UPDATE_SQL_PLANS=1)"
    )
    assert plans[name] == frozen[name], (
        f"Plan de {name} modifié. Vérifier la cause (index, requête), puis régénérer "
        "avec GEOSTUDIO_UPDATE_SQL_PLANS=1."
    )
