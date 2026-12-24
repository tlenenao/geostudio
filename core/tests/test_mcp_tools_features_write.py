# SPDX-License-Identifier: Apache-2.0
"""GEO-15 : un agent crée et modifie des entités avec les mêmes gardes que l'API Part 4."""

import uuid

import pytest
from sqlalchemy import select, text

from app.outbox.models import OutboundWebhook, OutboxEvent
from app.sharing.models import CollectionShare, Group, GroupMember
from tests.test_mcp_tools_create import call_tool, call_tool_expecting_error  # noqa: F401
from tests.test_mcp_tools_query_features import (  # noqa: F401
    _register_incidents_collection,
    _register_incidents_collection_with_sensitive_salary,
    app_client,
)

pytestmark = pytest.mark.postgis

POINT = {"type": "Point", "coordinates": [2.35, 48.85]}


def _feature(props: dict) -> dict:
    return {"type": "Feature", "properties": props, "geometry": POINT}


def test_create_then_update_feature(app_client):  # noqa: F811
    with app_client:
        cid = _register_incidents_collection(app_client)
        created = call_tool(
            app_client,
            "create_feature",
            {"collectionId": cid, "feature": _feature({"titre": "Arbre tombé"})},
        )
        fid = str(created["id"])
        updated = call_tool(
            app_client,
            "update_feature",
            {
                "collectionId": cid,
                "fid": fid,
                "feature": _feature({"titre": "Arbre dégagé"}),
                "expectedEtag": created["etag"],
            },
        )
    assert updated["id"] == fid and updated["etag"] != created["etag"]
    with app_client.session_factory() as s:
        titre = s.execute(
            text("SELECT titre FROM incidents WHERE id = :i"), {"i": int(fid)}
        ).scalar_one()
        assert titre == "Arbre dégagé"
        ops = s.execute(text("SELECT op FROM entity_history ORDER BY id")).scalars().all()
        assert ops[-2:] == ["create", "update"]
        audit = s.execute(
            text("SELECT action FROM audit_log WHERE action LIKE 'feature.%' ORDER BY id")
        ).scalars()
        assert list(audit)[-2:] == ["feature.create", "feature.update"]


def test_update_with_stale_etag_is_refused(app_client):  # noqa: F811
    with app_client:
        cid = _register_incidents_collection(app_client)
        created = call_tool(
            app_client, "create_feature", {"collectionId": cid, "feature": _feature({"titre": "a"})}
        )
        args = {"collectionId": cid, "fid": str(created["id"]), "feature": _feature({"titre": "b"})}
        err = call_tool_expecting_error(
            app_client, "update_feature", {**args, "expectedEtag": '"x"'}
        )
        assert "precondition failed" in err
        # P13 : expectedEtag obligatoire (« * » = écrasement explicite).
        assert call_tool_expecting_error(app_client, "update_feature", args)
        call_tool(app_client, "update_feature", {**args, "expectedEtag": "*"})


def test_unknown_property_is_rejected_like_rest(app_client):  # noqa: F811
    with app_client:
        cid = _register_incidents_collection(app_client)
        err = call_tool_expecting_error(
            app_client, "create_feature", {"collectionId": cid, "feature": _feature({"inconnu": 1})}
        )
    assert "inconnu" in err


def test_write_tools_refused_in_read_only_mode(app_client, monkeypatch):  # noqa: F811
    monkeypatch.setenv("CORE_READ_ONLY_MODE", "true")
    with app_client:
        cid = _register_incidents_collection(app_client)
        err = call_tool_expecting_error(
            app_client,
            "create_feature",
            {"collectionId": cid, "feature": {"type": "Feature", "properties": {}}},
        )
    assert "lecture seule" in err


def test_mcp_write_emits_feature_changed_webhook(app_client):  # noqa: F811
    with app_client:
        cid = _register_incidents_collection(app_client)
        with app_client.session_factory() as s:
            s.add(
                OutboundWebhook(
                    id="h-mcp",
                    tenant_id=app_client.tenant.id,
                    url="https://example.invalid/h",
                    event_types=["feature.changed"],
                    secret_name="x",
                    created_by=app_client.mock_user.id,
                )
            )
            s.commit()
        created = call_tool(
            app_client, "create_feature", {"collectionId": cid, "feature": _feature({"titre": "a"})}
        )
    with app_client.session_factory() as s:
        payloads = [e.payload for e in s.scalars(select(OutboxEvent)).all()]
        s.execute(text("DELETE FROM outbound_webhooks WHERE id = 'h-mcp'"))
        s.commit()
    assert [(p["event"], p["fid"], p["op"]) for p in payloads] == [
        ("feature.changed", str(created["id"]), "create")
    ]


def _masked_editor_collection(app_client):  # noqa: F811
    """`salary` sensible, collection d'un tiers partagée en éditeur à mock_user (masqué)."""
    cid = _register_incidents_collection_with_sensitive_salary(app_client)
    with app_client.session_factory() as s:
        tid, uid = app_client.tenant.id, app_client.mock_user.id
        group = Group(id=uuid.uuid4().hex, tenant_id=tid, name="g", created_by=uid)
        s.add(group)
        s.flush()
        s.add(GroupMember(group_id=group.id, user_id=uid, tenant_id=tid))
        s.add(CollectionShare(collection_id=cid, group_id=group.id, tenant_id=tid, role="editor"))
        s.commit()
    return cid


def test_masked_editor_create_then_update_with_the_returned_etag(app_client):  # noqa: F811
    """Suivi revue t9 : l'ETag de création est calculé sur la vue masquée, celle que compare
    If-Match — sinon un éditeur masqué prend toujours un 412."""
    with app_client:
        cid = _masked_editor_collection(app_client)
        created = call_tool(
            app_client, "create_feature", {"collectionId": cid, "feature": _feature({"titre": "a"})}
        )
        call_tool(
            app_client,
            "update_feature",
            {
                "collectionId": cid,
                "fid": str(created["id"]),
                "feature": _feature({"titre": "b"}),
                "expectedEtag": created["etag"],
            },
        )
    with app_client.session_factory() as s:
        s.execute(text("DELETE FROM groups"))
        s.commit()


def test_masked_editor_create_keeps_the_full_history_snapshot(app_client):  # noqa: F811
    """Suivi revue t11 : l'instantané ARC-15 d'une création par un éditeur masqué garde les
    colonnes sensibles (masquées à la lecture de l'historique, pas à l'écriture)."""
    with app_client:
        cid = _masked_editor_collection(app_client)
        created = call_tool(
            app_client, "create_feature", {"collectionId": cid, "feature": _feature({"titre": "a"})}
        )
    with app_client.session_factory() as s:
        after = s.execute(
            text("SELECT after FROM entity_history WHERE fid = :fid AND op = 'create'"),
            {"fid": str(created["id"])},
        ).scalar_one()
        s.execute(text("DELETE FROM groups"))
        s.commit()
    assert "salary" in after["properties"]


def test_masked_editor_cannot_create_with_a_sensitive_column(app_client):  # noqa: F811
    with app_client:
        cid = _masked_editor_collection(app_client)
        err = call_tool_expecting_error(
            app_client,
            "create_feature",
            {"collectionId": cid, "feature": _feature({"titre": "x", "salary": 1})},
        )
        # REST : l'utilisateur mock HTTP est administrateur (bootstrap) — on rejoue avec
        # l'éditeur masqué.
        from app.auth.dependency import get_current_user

        app_client.app.dependency_overrides[get_current_user] = lambda: app_client.mock_user
        try:
            rest = app_client.post(
                f"/v1/collections/{cid}/items",
                json=_feature({"titre": "x", "salary": 1}),
                headers={"Authorization": "Bearer anything"},
            )
        finally:
            app_client.app.dependency_overrides.pop(get_current_user)
    with app_client.session_factory() as s:
        count = s.execute(text("SELECT count(*) FROM incidents")).scalar_one()
        s.execute(text("DELETE FROM groups"))
        s.commit()
    assert "salary" in err
    assert rest.status_code == 400 and "salary" in rest.text, rest.text
    assert count == 1  # seule la ligne d'origine


def test_masked_editor_cannot_write_a_sensitive_column(app_client):  # noqa: F811
    """GAP-22 : un éditeur qui ne voit pas `salary` ne peut ni l'écrire ni l'effacer."""
    with app_client:
        cid = _masked_editor_collection(app_client)
        with app_client.session_factory() as s:
            fid = str(s.execute(text("SELECT id FROM incidents")).scalar_one())
        base = {"collectionId": cid, "fid": fid, "expectedEtag": "*"}
        call_tool_expecting_error(
            app_client, "update_feature", {**base, "feature": _feature({"titre": "x", "salary": 1})}
        )
        call_tool(app_client, "update_feature", {**base, "feature": _feature({"titre": "y"})})
    with app_client.session_factory() as s:
        row = s.execute(text("SELECT titre, salary FROM incidents")).one()
        s.execute(text("DELETE FROM groups"))
        s.commit()
    assert tuple(row) == ("y", 5000)


def test_query_features_etag_is_accepted_by_update_feature(app_client):  # noqa: F811
    """Suivi revue t9 : l'etag par entité de query_features = celui de GET /items/{fid}."""
    with app_client:
        cid = _masked_editor_collection(app_client)
        feats = call_tool(app_client, "query_features", {"collectionId": cid})["features"]
        call_tool(
            app_client,
            "update_feature",
            {
                "collectionId": cid,
                "fid": str(feats[0]["id"]),
                "feature": _feature({"titre": "relu"}),
                "expectedEtag": feats[0]["etag"],
            },
        )
    with app_client.session_factory() as s:
        titre = s.execute(text("SELECT titre FROM incidents")).scalar_one()
        s.execute(text("DELETE FROM groups"))
        s.commit()
    assert titre == "relu"


# --- REV-544 : delete_feature en deux temps (proposition signée, puis confirmation) ---


def _incident_row(app_client):  # noqa: F811
    with app_client.session_factory() as s:
        return [str(i) for i in s.execute(text("SELECT id FROM incidents")).scalars()]


def test_delete_feature_needs_the_signed_confirmation(app_client):  # noqa: F811
    with app_client:
        cid = _register_incidents_collection(app_client)
        feat = call_tool(app_client, "query_features", {"collectionId": cid})["features"][0]
        args = {"collectionId": cid, "fid": str(feat["id"]), "expectedEtag": feat["etag"]}
        proposal = call_tool(app_client, "delete_feature", args)
        assert proposal["confirmationRequired"] is True and proposal["confirmToken"]
        assert _incident_row(app_client) == [str(feat["id"])]  # rien supprimé
        done = call_tool(
            app_client, "delete_feature", {**args, "confirmToken": proposal["confirmToken"]}
        )
    assert done == {"id": str(feat["id"]), "deleted": True}
    assert _incident_row(app_client) == []
    with app_client.session_factory() as s:
        ops = s.execute(text("SELECT op FROM entity_history ORDER BY id")).scalars().all()
        audit = s.execute(
            text("SELECT object_id FROM audit_log WHERE action = 'feature.delete'")
        ).scalars()
    assert ops[-1] == "delete" and list(audit) == [str(feat["id"])]


def test_delete_feature_token_is_bound_to_its_arguments(app_client):  # noqa: F811
    with app_client:
        cid = _register_incidents_collection(app_client)
        feat = call_tool(app_client, "query_features", {"collectionId": cid})["features"][0]
        args = {"collectionId": cid, "fid": str(feat["id"]), "expectedEtag": "*"}
        token = call_tool(app_client, "delete_feature", args)["confirmToken"]
        err = call_tool_expecting_error(
            app_client,
            "delete_feature",
            {**args, "expectedEtag": feat["etag"], "confirmToken": token},
        )
        assert "confirmation" in err
        assert call_tool_expecting_error(
            app_client, "delete_feature", {**args, "confirmToken": "1.x"}
        )
    assert _incident_row(app_client) == [str(feat["id"])]


def test_delete_feature_refuses_a_stale_etag_before_proposing(app_client):  # noqa: F811
    with app_client:
        cid = _register_incidents_collection(app_client)
        fid = _incident_row(app_client)[0]
        err = call_tool_expecting_error(
            app_client, "delete_feature", {"collectionId": cid, "fid": fid, "expectedEtag": '"x"'}
        )
    assert "precondition failed" in err


def test_delete_feature_refused_in_read_only_mode(app_client, monkeypatch):  # noqa: F811
    monkeypatch.setenv("CORE_READ_ONLY_MODE", "true")
    with app_client:
        cid = _register_incidents_collection(app_client)
        err = call_tool_expecting_error(
            app_client, "delete_feature", {"collectionId": cid, "fid": "1", "expectedEtag": "*"}
        )
    assert "lecture seule" in err
