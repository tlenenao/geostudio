# SPDX-License-Identifier: Apache-2.0
"""DEPS (v0.6-M, D13b) : analyse des dépendances d'un item — incohérences et confidentialité.
Base PostGIS de test (core_db) ; configs insérées brutes (l'analyse lit le JSON stocké)."""

import json
import uuid
from datetime import datetime

import pytest
from sqlalchemy import event, select
from sqlalchemy.exc import IntegrityError

from app.audit.models import AuditLog
from app.collections.models import Collection
from app.configs.models import Config, ConfigRevision
from app.configs.repository import get_config_by_item
from app.db import init_db, make_engine, make_session_factory
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.items.models import Item
from app.lineage import dependencies
from app.roles.repository import create_role, ensure_built_in_roles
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
    assert rep["issues"][0]["dependency"] is None
    assert rep["issues"][0]["fix"]["kind"] == "remove_reference"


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
        share_item(s, world, root)
        s.get(Item, root).is_published = True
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
    assert len(statements) < 30, f"analyse sur 2 000 items : {len(statements)} requêtes"


def access(rep):
    return [
        (i["dependency"]["id"], i["audience"]["type"], i["fix"]["allowed"], i["fix"]["reason"])
        for i in rep["issues"]
        if i["code"] == "missing_access"
    ]


def test_group_missing_access_on_map_and_collection_transitively(world):
    with world["Session"]() as s:
        collection(s, world, "parcelles")
        m = item(s, world, "map", "Carte", map_config("parcelles"))
        a = item(s, world, "app", "App", app_config(m))
        share_item(s, world, a)
        s.commit()
    rep = report(world, "alice", a)
    assert rep["sharingChecked"] is True
    assert access(rep) == [(m, "group", True, None), ("parcelles", "group", True, None)]
    issue = rep["issues"][0]
    assert issue["audience"] == {"type": "group", "id": world["group"], "name": "terrain"}
    assert issue["fix"]["id"] == f"grant:item:{m}:group:{world['group']}"
    assert issue["consumer"]["id"] == a and issue["ownerName"] == "alice"


def test_share_or_public_dependency_satisfies_the_group(world):
    with world["Session"]() as s:
        collection(s, world, "parcelles", public=True)
        m = item(s, world, "map", "Carte", map_config("parcelles"))
        share_item(s, world, m)
        a = item(s, world, "app", "App", app_config(m))
        share_item(s, world, a, role="editor")
        s.commit()
    assert access(report(world, "alice", a)) == []


def test_tenant_and_anonymous_audiences(world):
    with world["Session"]() as s:
        collection(s, world, "parcelles")
        m = item(s, world, "map", "Carte", map_config("parcelles"), public=True)
        a = item(s, world, "app", "App", app_config(m), public=True, published=True)
        s.commit()
    rep = report(world, "alice", a)
    assert access(rep) == [
        (m, "anonymous", True, None),  # publique pour le tenant, pas publiée
        ("parcelles", "tenant", True, None),
        ("parcelles", "anonymous", True, None),
    ]
    broader = {i["fix"]["id"]: i["fix"]["broader"] for i in rep["issues"]}
    # Racine publiée : la publication couvre le tenant, plus d'élargissement (suivi revue t3) ;
    # le cas `broader` (racine publique seulement) : test_broader_fix_is_skipped_….
    assert "grant:collection:parcelles:tenant" not in broader
    assert broader["grant:collection:parcelles:anonymous"] is False
    assert broader[f"grant:item:{m}:anonymous"] is False


def test_fix_not_allowed_without_share_right_on_the_dependency(world):
    with world["Session"]() as s:
        m = item(s, world, "map", "Carte de Carol", map_config(), owner="carol")
        s.add(
            ItemShare(item_id=m, group_id=world["group"], tenant_id=world["tenant"], role="viewer")
        )
        # alice lit la carte via un 2e groupe, sans pouvoir la partager
        g2 = sharing_repo.create_group(
            s, tenant_id=world["tenant"], name="lecteurs", created_by=world["carol"]
        )
        sharing_repo.add_member(
            s,
            tenant_id=world["tenant"],
            group_id=g2.id,
            user_id=world["alice"],
            caller_id=world["carol"],
        )
        s.add(ItemShare(item_id=m, group_id=g2.id, tenant_id=world["tenant"], role="viewer"))
        a = item(s, world, "app", "App", app_config(m), public=True)
        s.commit()
    rep = report(world, "alice", a)
    assert access(rep) == [(m, "tenant", False, "share_required")]
    assert rep["issues"][0]["ownerName"] == "carol"


def custom_role(w, who, *privileges):
    """Rôle sur mesure : isole un privilège (le Lecteur n'a ni apps.manage ni maps.manage, ce qui
    masquerait le privilège testé derrière le contrôle de kind)."""
    with w["Session"]() as s:
        role = create_role(
            s, tenant_id=w["tenant"], name=f"r-{uuid.uuid4().hex[:6]}", privileges=list(privileges)
        )
        set_user_role(
            s, tenant_id=w["tenant"], user_id=w[who], role_id=role.id, role_slug=role.slug
        )
        s.commit()


def test_publish_fix_requires_items_publish(world):
    with world["Session"]() as s:
        m = item(s, world, "map", "Carte", map_config(), owner="bob")
        a = item(s, world, "app", "App de Bob", app_config(m), owner="bob", published=True)
        s.commit()
    # bob possède les deux et détient les privilèges de kind, mais pas items.publish
    custom_role(world, "bob", "maps.manage", "apps.manage")
    assert access(report(world, "bob", a)) == [(m, "anonymous", False, "publish_rights_required")]


def test_grant_requires_the_kind_privilege_of_the_dependency(world):
    """Comme set_sharing_service (require_kind_privilege) : partager une carte exige maps.manage,
    sinon le correctif serait `allowed` puis finirait `rejected` (403 avalé)."""
    with world["Session"]() as s:
        m = item(s, world, "map", "Carte", map_config(), owner="bob")
        a = item(s, world, "app", "App de Bob", app_config(m), owner="bob")
        share_item(s, world, a)
        s.commit()
    custom_role(world, "bob", "apps.manage", "items.publish")
    assert access(report(world, "bob", a)) == [(m, "group", False, "share_required")]


def test_audiences_hidden_without_the_kind_privilege_on_root(world):
    """GET /sharing exige le privilège de kind de la racine : sans lui, pas d'audiences."""
    with world["Session"]() as s:
        m = item(s, world, "map", "Carte", map_config(), owner="bob")
        a = item(s, world, "app", "App de Bob", app_config(m), owner="bob")
        share_item(s, world, a)
        s.commit()
    rep = report(world, "bob", a)  # bob Lecteur : propriétaire mais sans apps.manage
    assert rep["sharingChecked"] is False and access(rep) == []
    assert "terrain" not in json.dumps(rep)


def test_audiences_hidden_without_share_right_on_root(world):
    with world["Session"]() as s:
        m = item(s, world, "map", "Carte", map_config())
        a = item(s, world, "app", "App", app_config(m))
        share_item(s, world, a)  # bob lit l'app (viewer) sans pouvoir la partager
        share_item(s, world, m)
        # Nom distinctif : jamais un mot qui est aussi une clé du schéma (« direction » l'est,
        # sur chaque nœud du lignage).
        g_secret = sharing_repo.create_group(
            s, tenant_id=world["tenant"], name="Comité secret Zéphyr", created_by=world["alice"]
        )
        s.add(ItemShare(item_id=a, group_id=g_secret.id, tenant_id=world["tenant"], role="viewer"))
        s.commit()
    rep = report(world, "bob", a)
    assert rep["sharingChecked"] is False and access(rep) == []
    dumped = json.dumps(rep, ensure_ascii=False)
    assert "Comité secret Zéphyr" not in dumped and g_secret.id not in dumped


def test_pipeline_alert_report_edges_never_raise_access_issues(world):
    with world["Session"]() as s:
        collection(s, world, "parcelles")
        ds = item(
            s,
            world,
            "dataset",
            "Jeu",
            {"kind": "dataset", "dataset": {"source": "collection", "collectionId": "parcelles"}},
        )
        al = item(s, world, "alert", "Alerte", {"kind": "alert", "alert": {"datasetItemId": ds}})
        share_item(s, world, al)
        s.commit()
    assert access(report(world, "alice", al)) == []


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


BASE = {"basemap": {"style": "/styles/vierge.json"}, "view": {"center": [2.0, 46.0], "zoom": 5}}


def valid_map(*layers):
    return {
        "kind": "map",
        "map": {
            **BASE,
            "layers": [
                {"id": f"l{i}", "title": f"Couche {i}", "kind": "vector", "collectionId": c}
                for i, c in enumerate(layers)
            ],
        },
    }


def apply(w, who, root, fix_ids):
    with w["Session"]() as s:
        res = dependencies.apply_fixes(s, s.get(User, w[who]), root, fix_ids)
        s.commit()
    return res


def group_ids(w, item_id):
    with w["Session"]() as s:
        return {(sh.group_id, sh.role) for sh in sharing_repo.list_shares(s, item_id=item_id)}


def last_audit(w, action):
    with w["Session"]() as s:
        return s.scalars(
            select(AuditLog).where(AuditLog.action == action).order_by(AuditLog.id.desc())
        ).first()


def test_grant_group_adds_viewer_and_never_retracts(world):
    with world["Session"]() as s:
        m = item(s, world, "map", "Carte", map_config())
        g2 = sharing_repo.create_group(
            s, tenant_id=world["tenant"], name="éditeurs", created_by=world["alice"]
        )
        s.add(ItemShare(item_id=m, group_id=g2.id, tenant_id=world["tenant"], role="editor"))
        a = item(s, world, "app", "App", app_config(m))
        share_item(s, world, a)
        s.commit()
    fix = f"grant:item:{m}:group:{world['group']}"
    assert apply(world, "alice", a, [fix]) == {"applied": [fix], "skipped": []}
    assert group_ids(world, m) == {(g2.id, "editor"), (world["group"], "viewer")}
    assert last_audit(world, "item.share").payload["fixedFrom"] == a
    assert access(report(world, "alice", a)) == []


def test_grant_tenant_on_collection_makes_it_public(world):
    with world["Session"]() as s:
        collection(s, world, "parcelles")
        m = item(s, world, "map", "Carte", map_config("parcelles"), public=True)
        a = item(s, world, "app", "App", app_config(m), public=True)
        s.commit()
    res = apply(world, "alice", a, ["grant:collection:parcelles:tenant"])
    assert res["applied"] == ["grant:collection:parcelles:tenant"]
    with world["Session"]() as s:
        assert s.get(Collection, "parcelles").is_public is True
    assert last_audit(world, "collection.share").payload["fixedFrom"] == a


def test_grant_anonymous_publishes_the_item(world):
    with world["Session"]() as s:
        m = item(s, world, "map", "Carte", map_config())
        a = item(s, world, "app", "App", app_config(m), published=True)
        s.commit()
    apply(world, "alice", a, [f"grant:item:{m}:anonymous"])
    with world["Session"]() as s:
        assert s.get(Item, m).is_published is True
    assert last_audit(world, "item.publish").payload == {"fixedFrom": a}


def test_shared_anonymous_fix_id_never_depends_on_issue_order(world, monkeypatch):
    """Racine publique ET publiée : les issues tenant et anonyme partagent l'id `…:anonymous` ;
    l'audience appliquée est celle de l'id, quel que soit l'ordre des issues (suivi revue t5)."""
    with world["Session"]() as s:
        m = item(s, world, "map", "Carte", map_config())
        a = item(s, world, "app", "App", app_config(m), public=True, published=True)
        s.commit()
    real = dependencies.dependency_report

    def reversed_report(*args, **kwargs):
        rep = real(*args, **kwargs)
        rep["issues"] = rep["issues"][::-1]
        return rep

    monkeypatch.setattr(dependencies, "dependency_report", reversed_report)
    res = apply(world, "alice", a, [f"grant:item:{m}:anonymous"])
    assert res["skipped"] == [] and len(res["applied"]) == 1
    with world["Session"]() as s:
        assert s.get(Item, m).is_published is True


def test_forged_and_not_allowed_fix_ids_are_skipped(world):
    with world["Session"]() as s:
        theirs = item(s, world, "map", "Carte de Carol", map_config(), owner="carol")
        a = item(s, world, "app", "App", app_config(theirs), public=True)
        s.commit()
    forged = f"grant:item:{theirs}:group:{world['group']}"  # jamais proposé
    res = apply(world, "alice", a, [forged, forged])
    assert res == {"applied": [], "skipped": [{"fixId": forged, "reason": "not_offered"}]}
    assert group_ids(world, theirs) == set()


def test_each_fix_runs_in_its_own_savepoint(world, monkeypatch):
    with world["Session"]() as s:
        m1 = item(s, world, "map", "Carte 1", map_config())
        m2 = item(s, world, "map", "Carte 2", map_config())
        a = item(
            s,
            world,
            "app",
            "App",
            {
                "kind": "app",
                "layout": {
                    "type": "grid",
                    "items": [
                        {
                            "id": "w1",
                            "widget": "map",
                            "x": 0,
                            "y": 0,
                            "w": 1,
                            "h": 1,
                            "props": {"mapItemId": m1},
                        },
                        {
                            "id": "w2",
                            "widget": "map",
                            "x": 1,
                            "y": 0,
                            "w": 1,
                            "h": 1,
                            "props": {"mapItemId": m2},
                        },
                    ],
                },
            },
        )
        share_item(s, world, a)
        s.commit()
    real = dependencies.set_sharing_service

    def flaky(session, *, item_id, **kw):
        real(session, item_id=item_id, **kw)
        if item_id == m2:  # échec APRÈS écriture : le savepoint doit l'annuler
            raise ApiError(409, ErrorCode.NOT_FOUND, "boom")

    monkeypatch.setattr(dependencies, "set_sharing_service", flaky)
    f1, f2 = (f"grant:item:{m}:group:{world['group']}" for m in (m1, m2))
    assert apply(world, "alice", a, [f1, f2]) == {
        "applied": [f1],
        "skipped": [{"fixId": f2, "reason": "rejected"}],
    }
    assert group_ids(world, m1) == {(world["group"], "viewer")}
    assert group_ids(world, m2) == set()


def test_remove_unavailable_layer_from_a_map(world):
    with world["Session"]() as s:
        collection(s, world, "parcelles")
        m = item(s, world, "map", "Carte", valid_map("disparue", "parcelles"))
        s.commit()
    issue = report(world, "alice", m)["issues"][0]
    assert issue["fix"] == {
        "id": f"unref:{m}:disparue",
        "kind": "remove_reference",
        "broader": False,
        "allowed": True,
        "reason": None,
    }
    assert apply(world, "alice", m, [f"unref:{m}:disparue"])["applied"] == [f"unref:{m}:disparue"]
    with world["Session"]() as s:
        cfg = get_config_by_item(s, m)
    assert cfg.version == 2 and [ly.collectionId for ly in cfg.config.map.layers] == ["parcelles"]
    assert last_audit(world, "config.update").payload == {"fixedFrom": m, "removedRef": "disparue"}
    assert report(world, "alice", m)["issues"] == []


def test_remove_unreadable_map_reference_from_an_app_widget(world):
    with world["Session"]() as s:
        theirs = item(s, world, "map", "Carte de Carol", valid_map(), owner="carol")
        a = item(s, world, "app", "App", app_config(theirs))
        s.commit()
    fix = f"unref:{a}:{theirs}"
    assert apply(world, "alice", a, [fix])["applied"] == [fix]
    with world["Session"]() as s:
        layout = get_config_by_item(s, a).config.layout
    assert "mapItemId" not in layout.items[0].props


def test_remove_fix_needs_write_and_is_absent_for_data_sources(world):
    with world["Session"]() as s:
        m = item(s, world, "map", "Carte", valid_map("disparue"), public=True)
        a = item(
            s,
            world,
            "app",
            "App",
            {
                "kind": "app",
                "layout": {"type": "grid", "items": []},
                "dataSources": [
                    {
                        "id": "d",
                        "type": "features",
                        "service": "core",
                        "layer": "x",
                        "datasetId": "gone",
                    }
                ],
            },
        )
        s.commit()
    assert report(world, "bob", m)["issues"][0]["fix"]["reason"] == "write_required"
    assert [i["fix"] for i in report(world, "alice", a)["issues"]] == [None]
    # propriétaire mais sans maps.manage (Lecteur) : save_config_by_item le refuserait
    with world["Session"]() as s:
        own = item(s, world, "map", "Carte de Bob", valid_map("disparue"), owner="bob")
        s.commit()
    assert report(world, "bob", own)["issues"][0]["fix"]["reason"] == "write_required"


@pytest.mark.parametrize("breakage", ["validation", "integrity"])
def test_non_api_errors_reject_one_fix_and_keep_the_others(world, monkeypatch, breakage):
    """Une config stockée antérieure au schéma strict (ValidationError) ou une course d'écriture
    (IntegrityError) rejette CE correctif, sans 500 ni perte des correctifs déjà appliqués."""
    with world["Session"]() as s:
        m = item(s, world, "map", "Carte", map_config())
        a = item(
            s,
            world,
            "app",
            "App",
            {
                "kind": "app",
                "layout": {
                    "type": "grid",
                    "items": [
                        {
                            "id": "w1",
                            "widget": "map",
                            "x": 0,
                            "y": 0,
                            "w": 1,
                            "h": 1,
                            "props": {"mapItemId": m},
                        },
                        {
                            "id": "w2",
                            "widget": "map",
                            "x": 1,
                            "y": 0,
                            "w": 1,
                            "h": 1,
                            "props": {"mapItemId": "disparue"},
                        },
                    ],
                },
            },
        )
        share_item(s, world, a)
        s.commit()
    if breakage == "validation":
        monkeypatch.setattr(
            dependencies, "_strip", lambda kind, data, ref: {"kind": "app", "layout": "x"}
        )
    else:

        def boom(*args, **kwargs):
            raise IntegrityError("UPDATE configs", {}, Exception("course"))

        monkeypatch.setattr(dependencies, "save_config_by_item", boom)
    grant, unref = f"grant:item:{m}:group:{world['group']}", f"unref:{a}:disparue"
    assert apply(world, "alice", a, [grant, unref]) == {
        "applied": [grant],
        "skipped": [{"fixId": unref, "reason": "rejected"}],
    }
    assert group_ids(world, m) == {(world["group"], "viewer")}


def test_broader_fix_is_skipped_unless_explicitly_allowed(world):
    with world["Session"]() as s:
        collection(s, world, "parcelles")
        m = item(s, world, "map", "Carte", map_config("parcelles"), public=True)
        s.commit()
    fix = "grant:collection:parcelles:tenant"
    with world["Session"]() as s:
        res = dependencies.apply_fixes(
            s, s.get(User, world["alice"]), m, [fix], allow_broader=False
        )
        s.commit()
    assert res == {"applied": [], "skipped": [{"fixId": fix, "reason": "broader_not_allowed"}]}
    with world["Session"]() as s:
        assert s.get(Collection, "parcelles").is_public is False


def test_collection_grant_keeps_existing_shares_and_their_expiry(world):
    """set_collection_sharing_service remplace la liste entière : le correctif repasse les
    partages existants (échéance comprise) plus l'ajout, jamais de retrait (suivi revue t4)."""
    expiry = datetime(2099, 1, 1)
    with world["Session"]() as s:
        collection(s, world, "parcelles")
        g2 = sharing_repo.create_group(
            s, tenant_id=world["tenant"], name="autres", created_by=world["alice"]
        )
        s.add(
            CollectionShare(
                collection_id="parcelles",
                group_id=g2.id,
                tenant_id=world["tenant"],
                role="editor",
                expires_at=expiry,
            )
        )
        m = item(s, world, "map", "Carte", map_config("parcelles"))
        share_item(s, world, m)
        s.commit()
    fix = f"grant:collection:parcelles:group:{world['group']}"
    assert apply(world, "alice", m, [fix]) == {"applied": [fix], "skipped": []}
    with world["Session"]() as s:
        rows = s.scalars(
            select(CollectionShare).where(CollectionShare.collection_id == "parcelles")
        ).all()
        assert {(r.group_id, r.role, r.expires_at) for r in rows} == {
            (g2.id, "editor", expiry),
            (world["group"], "viewer", None),
        }
        assert s.get(Collection, "parcelles").is_public is False


def test_item_grant_keeps_existing_shares_and_their_expiry(world):
    """Revue finale DEPS I1 : un correctif de groupe sur un item qui a déjà un partage à
    échéance repasse cette échéance (datetime) à set_sharing_service ; l'audit doit la
    sérialiser en JSON, sinon TypeError → 500 et lot annulé."""
    expiry = datetime(2099, 1, 1)
    with world["Session"]() as s:
        m = item(s, world, "map", "Carte", map_config())
        g2 = sharing_repo.create_group(
            s, tenant_id=world["tenant"], name="autres", created_by=world["alice"]
        )
        s.add(
            ItemShare(
                item_id=m,
                group_id=g2.id,
                tenant_id=world["tenant"],
                role="viewer",
                expires_at=expiry,
            )
        )
        a = item(s, world, "app", "App", app_config(m))
        share_item(s, world, a)
        s.commit()
    fix = f"grant:item:{m}:group:{world['group']}"
    assert apply(world, "alice", a, [fix]) == {"applied": [fix], "skipped": []}
    with world["Session"]() as s:
        rows = s.scalars(select(ItemShare).where(ItemShare.item_id == m)).all()
        assert {(r.group_id, r.role, r.expires_at) for r in rows} == {
            (g2.id, "viewer", expiry),
            (world["group"], "viewer", None),
        }
    payload = last_audit(world, "item.share").payload
    assert payload["fixedFrom"] == a
    assert {g["groupId"]: g["expiresAt"] for g in payload["groups"]}[g2.id].startswith("2099")


def test_tenant_and_anonymous_gaps_share_the_single_publish_fix(world):
    """Racine publique ET publiée : la publication de la dépendance couvre les deux audiences ;
    un seul correctif (non `broader` pour une collection), jamais deux écritures (suivi revue t3).
    Chaque issue a sa propre copie de l'audience."""
    with world["Session"]() as s:
        collection(s, world, "parcelles")
        m = item(s, world, "map", "Carte", map_config("parcelles"))
        a = item(s, world, "app", "App", app_config(m), public=True, published=True)
        s.commit()
    rep = report(world, "alice", a)
    fixes = {
        (i["dependency"]["id"], i["audience"]["type"]): i["fix"]["id"]
        for i in rep["issues"]
        if i["code"] == "missing_access"
    }
    assert fixes == {
        (m, "tenant"): f"grant:item:{m}:anonymous",
        (m, "anonymous"): f"grant:item:{m}:anonymous",
        ("parcelles", "tenant"): "grant:collection:parcelles:anonymous",
        ("parcelles", "anonymous"): "grant:collection:parcelles:anonymous",
    }
    assert not any(i["fix"]["broader"] for i in rep["issues"])
    audiences = [i["audience"] for i in rep["issues"] if i["code"] == "missing_access"]
    assert len({id(x) for x in audiences}) == len(audiences)
    res = apply(world, "alice", a, sorted(set(fixes.values())))
    assert res["skipped"] == [] and len(res["applied"]) == 2
    assert access(report(world, "alice", a)) == []


@pytest.mark.parametrize("dep_kind", ["item", "collection"])
def test_group_grant_inherits_the_expiry_of_the_root_share(world, dep_kind):
    """REV-502 : le partage accordé à la dépendance expire avec celui de la racine (jamais
    au-delà) ; la dépendance n'est pas ouverte plus longtemps que l'item qui la rend."""
    expiry = datetime(2099, 6, 1)
    with world["Session"]() as s:
        collection(s, world, "parcelles")
        m = item(s, world, "map", "Carte", map_config("parcelles"))
        root = m if dep_kind == "collection" else item(s, world, "app", "App", app_config(m))
        s.add(
            ItemShare(
                item_id=root,
                group_id=world["group"],
                tenant_id=world["tenant"],
                role="viewer",
                expires_at=expiry,
            )
        )
        s.commit()
    dep = "parcelles" if dep_kind == "collection" else m
    fix = f"grant:{dep_kind}:{dep}:group:{world['group']}"
    assert apply(world, "alice", root, [fix])["applied"] == [fix]
    model, col = (
        (CollectionShare, CollectionShare.collection_id)
        if dep_kind == "collection"
        else (ItemShare, ItemShare.item_id)
    )
    with world["Session"]() as s:
        rows = s.scalars(select(model).where(col == dep)).all()
        assert {(r.group_id, r.expires_at) for r in rows} == {(world["group"], expiry)}


def test_rendered_dependencies_exclude_non_render_upstream(world):
    """Revue P12 : l'audience n'est contrôlée que sur les dépendances de rendu. Le pipeline qui
    alimente un dataset (et sa collection d'entrée) est en amont mais jamais contrôlé : il ne
    figure pas dans `renderedDependencies`, que le panneau de partage seul badge."""
    with world["Session"]() as s:
        collection(s, world, "brute")
        p = item(
            s,
            world,
            "pipeline",
            "Pipeline",
            {
                "kind": "pipeline",
                "pipeline": {
                    "nodes": [
                        {"id": "r", "op": "reader.collection", "params": {"collectionId": "brute"}}
                    ]
                },
            },
        )
        ds = item(
            s, world, "dataset", "Jeu", {"kind": "dataset", "dataset": {"sourcePipelineId": p}}
        )
        d = item(
            s, world, "dashboard", "Tableau", {"kind": "dashboard", "x": {"datasetItemId": ds}}
        )
        share_item(s, world, d)
        s.commit()
    rep = report(world, "alice", d)
    upstream = {n["id"] for n in rep["nodes"] if n["direction"] == "upstream"}
    assert {p, "brute", ds} <= upstream
    assert [r["id"] for r in rep["renderedDependencies"]] == [ds]


def test_removals_of_one_consumer_are_a_single_config_write(world):
    """REV-507 : deux références mortes d'une carte = une révision, un audit."""
    with world["Session"]() as s:
        collection(s, world, "parcelles")
        m = item(s, world, "map", "Carte", valid_map("morte1", "parcelles", "morte2"))
        s.commit()
    fixes = [f"unref:{m}:morte1", f"unref:{m}:morte2"]
    assert apply(world, "alice", m, fixes) == {"applied": fixes, "skipped": []}
    with world["Session"]() as s:
        cfg = get_config_by_item(s, m)
    assert cfg.version == 2 and [ly.collectionId for ly in cfg.config.map.layers] == ["parcelles"]
    assert last_audit(world, "config.update").payload == {
        "fixedFrom": m,
        "removedRefs": ["morte1", "morte2"],
    }
