# SPDX-License-Identifier: Apache-2.0
"""DEPS (v0.6-M, D13b) : analyse des dépendances d'un item — incohérences et confidentialité.
Base PostGIS de test (core_db) ; configs insérées brutes (l'analyse lit le JSON stocké)."""

import json
import uuid

import pytest
from sqlalchemy import event

from app.collections.models import Collection
from app.configs.models import Config, ConfigRevision
from app.db import init_db, make_engine, make_session_factory
from app.items.models import Item
from app.lineage import dependencies
from app.roles.repository import ensure_built_in_roles
from app.sharing import repository as sharing_repo
from app.sharing.models import CollectionShare, ItemShare
from app.tenants.repository import get_or_create_default_tenant
from app.users.models import User
from app.users.repository import get_or_create_user, set_user_role


@pytest.fixture()
def world(core_db):
    """alice (Créateur) possède l'essentiel ; bob (Lecteur) est membre du groupe « terrain » ;
    carol (Créateur) possède des objets qu'alice ne lit pas."""
    engine = make_engine(core_db)
    init_db(engine)
    Session = make_session_factory(engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        roles = ensure_built_in_roles(s, tenant_id=tenant.id)
        ids = {"Session": Session, "tenant": tenant.id}
        for key, slug in (("alice", "creator"), ("bob", "reader"), ("carol", "creator")):
            user = get_or_create_user(
                s,
                tenant_id=tenant.id,
                oidc_sub=key,
                username=key,
                email=None,
                first_name="",
                last_name="",
            )
            set_user_role(
                s, tenant_id=tenant.id, user_id=user.id, role_id=roles[slug].id, role_slug=slug
            )
            ids[key] = user.id
        group = sharing_repo.create_group(
            s, tenant_id=tenant.id, name="terrain", created_by=ids["alice"]
        )
        sharing_repo.add_member(
            s, tenant_id=tenant.id, group_id=group.id, user_id=ids["bob"], caller_id=ids["alice"]
        )
        ids["group"] = group.id
        s.commit()
    yield ids
    engine.dispose()


def item(s, w, kind, title, config, *, owner="alice", public=False, published=False) -> str:
    item_id = uuid.uuid4().hex
    s.add(
        Item(
            id=item_id,
            tenant_id=w["tenant"],
            owner_id=w[owner],
            resource_type=kind,
            title=title,
            is_public=public,
            is_published=published,
        )
    )
    s.flush()
    cfg_id = uuid.uuid4().hex
    s.add(Config(id=cfg_id, tenant_id=w["tenant"], kind=kind, item_id=item_id, current_version=1))
    s.add(ConfigRevision(tenant_id=w["tenant"], config_id=cfg_id, version=1, data=config))
    s.flush()
    return item_id


def collection(s, w, cid, *, owner="alice", public=False) -> str:
    s.add(
        Collection(
            id=cid,
            tenant_id=w["tenant"],
            owner_id=w[owner],
            table_name=cid,
            title=cid.capitalize(),
            pk_column="id",
            is_public=public,
        )
    )
    s.flush()
    return cid


def share_item(s, w, item_id, role="viewer"):
    s.add(ItemShare(item_id=item_id, group_id=w["group"], tenant_id=w["tenant"], role=role))
    s.flush()


def share_collection(s, w, cid, role="viewer"):
    s.add(CollectionShare(collection_id=cid, group_id=w["group"], tenant_id=w["tenant"], role=role))
    s.flush()


def map_config(*collection_ids):
    return {
        "kind": "map",
        "map": {
            "layers": [{"id": f"l{i}", "collectionId": c} for i, c in enumerate(collection_ids)]
        },
    }


def app_config(map_item_id):
    return {
        "kind": "app",
        "layout": {
            "type": "grid",
            "items": [
                {
                    "id": "w1",
                    "widget": "map",
                    "x": 0,
                    "y": 0,
                    "w": 6,
                    "h": 4,
                    "props": {"mapItemId": map_item_id},
                }
            ],
        },
    }


def report(w, who, root_id):
    with w["Session"]() as s:
        return dependencies.dependency_report(s, s.get(User, w[who]), ("item", root_id))


def codes(rep):
    return [(i["code"], i["consumer"]["id"], i["ref"]) for i in rep["issues"]]


def test_unavailable_reference_for_a_missing_collection(world):
    with world["Session"]() as s:
        m = item(s, world, "map", "Carte", map_config("disparue"))
        s.commit()
    rep = report(world, "alice", m)
    assert codes(rep) == [("unavailable_reference", m, "disparue")]
    assert rep["issues"][0]["dependency"] is None and rep["issues"][0]["fix"] is None


# Racine (kind, config(ref)) et objet de Carol illisible par alice que `ref` désigne. Les 3 premiers
# cas ne sont jamais signalés (clé hors DANGLING_KEYS / pipeline / URL), le 4e l'est : dans tous les
# cas la sortie doit être la même que la cible existe (illisible) ou non (relecture B1).
HIDDEN_CASES = {
    "pipeline_collection": (
        "pipeline",
        lambda ref: {
            "kind": "pipeline",
            "pipeline": {
                "nodes": [{"id": "w", "op": "writer.collection", "params": {"collectionId": ref}}]
            },
        },
        lambda s, w: collection(s, w, "secrete", owner="carol"),
    ),
    "dataset_source_pipeline": (
        "dataset",
        lambda ref: {"kind": "dataset", "dataset": {"sourcePipelineId": ref}},
        lambda s, w: item(
            s, w, "pipeline", "Pipeline de Carol", {"kind": "pipeline"}, owner="carol"
        ),
    ),
    "map_url_layer": (
        "map",
        lambda ref: {
            "kind": "map",
            "map": {
                "layers": [
                    {
                        "id": "r",
                        "url": f"https://h.test/api/v1/raster/{ref}/tiles/{{z}}/{{x}}/{{y}}",
                    }
                ]
            },
        },
        lambda s, w: item(s, w, "raster", "MNT de Carol", {"kind": "raster"}, owner="carol"),
    ),
    "app_map_widget": (
        "app",
        app_config,
        lambda s, w: item(s, w, "map", "Carte de Carol", map_config(), owner="carol"),
    ),
}


@pytest.mark.parametrize("case", sorted(HIDDEN_CASES))
def test_full_report_is_identical_for_absent_and_unreadable_targets(world, case):
    """Confidentialité (spec § 7) : le rapport ENTIER (nodes, edges, hiddenCount, sharingChecked,
    truncated, issues) est identique octet pour octet, aux ids près, qu'une référence désigne un
    objet existant illisible ou rien du tout."""
    kind, config, make_hidden = HIDDEN_CASES[case]
    with world["Session"]() as s:
        hidden = make_hidden(s, world)
        r_hidden = item(s, world, kind, "Racine", config(hidden))
        r_absent = item(s, world, kind, "Racine", config("absente"))
        s.commit()

    def normalized(root, ref):
        out = json.dumps(report(world, "alice", root), sort_keys=True)
        return out.replace(root, "R").replace(ref, "X")

    seen = normalized(r_hidden, hidden)
    assert seen == normalized(r_absent, "absente")
    assert "de Carol" not in seen
    signalled = case == "app_map_widget"
    assert ('"unavailable_reference"' in seen) is signalled


def test_never_descends_through_an_unreadable_consumer(world):
    with world["Session"]() as s:
        secret = item(s, world, "map", "Carte secrète", map_config("disparue"), owner="carol")
        a = item(s, world, "app", "App", app_config(secret))
        s.commit()
    rep = report(world, "alice", a)
    assert codes(rep) == [("unavailable_reference", a, secret)]  # rien sur « disparue »
    assert all(n["id"] != secret for n in rep["nodes"])


def test_upstream_nodes_are_readable_only_and_hidden_count_is_downstream_only(world):
    with world["Session"]() as s:
        collection(s, world, "parcelles", public=True)
        m = item(s, world, "map", "Carte", map_config("parcelles"), public=True)
        a = item(s, world, "app", "App", app_config(m), public=True)
        item(s, world, "app", "App de Carol", app_config(m), owner="carol")  # dépendant illisible
        s.commit()
    rep = report(world, "alice", m)
    assert {(n["id"], n["direction"]) for n in rep["nodes"]} == {
        ("parcelles", "upstream"),
        (a, "downstream"),
    }
    assert rep["hiddenCount"] == 1
    assert {(e["from"]["id"], e["to"]["id"]) for e in rep["edges"]} == {(m, "parcelles"), (a, m)}


def test_alert_root_reports_its_unreadable_dataset(world):
    with world["Session"]() as s:
        ds = item(s, world, "dataset", "Jeu de Carol", {"kind": "dataset"}, owner="carol")
        al = item(s, world, "alert", "Alerte", {"kind": "alert", "alert": {"datasetItemId": ds}})
        s.commit()
    assert codes(report(world, "alice", al)) == [("unavailable_reference", al, ds)]


def _dataset_chain(s, w, n):
    """n jeux chaînés par crossFilterLinks (arête de rendu dataset -> dataset) ; ids[-1] = tête,
    ids[0] = queue, à la profondeur n - 1 de la tête."""
    ids = [item(s, w, "dataset", "J0", {"kind": "dataset"})]
    for i in range(1, n):
        ids.append(
            item(
                s,
                w,
                "dataset",
                f"J{i}",
                {
                    "kind": "dataset",
                    "dataset": {"crossFilterLinks": [{"targetDatasetId": ids[-1]}]},
                },
            )
        )
    return ids


def test_depth_limit_is_truncated_never_a_false_unavailable_reference(world):
    """Les objets de profondeur MAX_DEPTH ont leurs références vérifiées contre des cibles de
    profondeur MAX_DEPTH + 1 : lisibles, elles ne sont pas « introuvables » ; l'arrêt est signalé
    par `truncated` (relecture, tâche 2)."""
    with world["Session"]() as s:
        ids = _dataset_chain(s, world, dependencies.MAX_DEPTH + 2)  # queue à la profondeur 6
        s.commit()
    deep = report(world, "alice", ids[-1])
    assert codes(deep) == [] and deep["truncated"] is True
    shallow = report(world, "alice", ids[-2])  # queue à la profondeur 5 : tout est parcouru
    assert codes(shallow) == [] and shallow["truncated"] is False


def test_report_uses_a_constant_number_of_queries(world):
    with world["Session"]() as s:
        collection(s, world, "big", public=True)
        maps = [item(s, world, "map", f"M{i}", map_config("big", "gone")) for i in range(300)]
        root = item(
            s,
            world,
            "app",
            "Racine",
            {
                "kind": "app",
                "layout": {
                    "type": "grid",
                    "items": [
                        {
                            "id": f"w{i}",
                            "widget": "map",
                            "x": 0,
                            "y": 0,
                            "w": 1,
                            "h": 1,
                            "props": {"mapItemId": m},
                        }
                        for i, m in enumerate(maps)
                    ],
                },
            },
        )
        for i in range(1700):
            item(s, world, "map", f"Autre {i}", map_config("big"))
        s.commit()
        user = s.get(User, world["alice"])
        statements: list[str] = []

        def _count(conn, cursor, statement, *args):
            statements.append(statement)

        event.listen(s.get_bind(), "before_cursor_execute", _count)
        rep = dependencies.dependency_report(s, user, ("item", root))
        event.remove(s.get_bind(), "before_cursor_execute", _count)
    assert len([i for i in rep["issues"] if i["code"] == "unavailable_reference"]) == 300
    # Une durée mesure la machine (piège n°7) : on compte les requêtes.
    assert len(statements) < 25, f"analyse sur 2 000 items : {len(statements)} requêtes"


def test_never_descends_downstream_through_an_unreadable_dependent(world):
    """Spec § 5/§ 7 (suivi revue t2) : R <- X (illisible) <- Y (lisible). Y n'apparaît pas (on ne
    descend jamais à travers un illisible) et hiddenCount ne compte que X, voisin direct."""
    with world["Session"]() as s:
        r = item(s, world, "map", "Carte", map_config(), public=True)
        x = item(s, world, "app", "App de Carol", app_config(r), owner="carol")
        y = item(s, world, "site", "Site", {"kind": "site", "site": {"appId": x}})
        item(s, world, "app", "Autre de Carol", {"kind": "app", "x": {"appId": x}}, owner="carol")
        s.commit()
    rep = report(world, "alice", r)
    assert all(n["id"] != y for n in rep["nodes"])
    assert rep["hiddenCount"] == 1
