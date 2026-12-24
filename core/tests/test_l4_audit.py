# SPDX-License-Identifier: Apache-2.0
"""L4 : audit_log scellé/vérifiable/retenu (AUD-092), export RGPD (AUD-120), rattrapage S3 de
purge et rejeu des effacements (AUD-121)."""

import json
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app import db
from app.audit import chain
from app.audit.models import AuditLog
from app.audit.retention import apply_retention
from app.audit.writer import write_audit
from app.auth.dependency import get_current_user
from app.compliance.export import export_user_data
from app.compliance.models import PurgeReceipt
from app.compliance.purge import S3_PENDING, retry_pending_s3_purges
from app.compliance.service import anonymize_user
from app.db import init_db, make_engine, make_session_factory, request_scoped_session
from app.main import create_app
from app.tenants.repository import get_or_create_default_tenant
from app.users.models import User
from app.users.repository import get_or_create_user


@pytest.fixture()
def env(core_db):
    engine = make_engine(core_db)
    init_db(engine)
    Session = make_session_factory(engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        admin = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="admin",
            username="admin",
            email=None,
            first_name="",
            last_name="",
            bootstrap_admin=True,
        )
        alice = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="alice",
            username="alice",
            email="alice@example.org",
            first_name="Alice",
            last_name="Martin",
        )
        s.commit()
        ids = (tenant.id, admin.id, alice.id)
    yield Session, ids
    engine.dispose()


def _audit(session, tenant_id, n, **kw):
    for i in range(n):
        write_audit(
            session,
            tenant_id=tenant_id,
            actor_id=kw.get("actor_id"),
            actor_kind="user",
            action="x.y",
            object_type="o",
            object_id=str(i),
            payload=kw.get("payload"),
        )
    session.commit()


def test_seal_chains_rows_and_verify_detects_tampering_and_gaps(env):
    Session, (tenant_id, *_rest) = env
    with Session() as s:
        _audit(s, tenant_id, 5)
        assert chain.verify(s, tenant_id)["unsealed"] == 5
        assert chain.seal_all(s, tenant_id) == 5
        ok = chain.verify(s, tenant_id)
        assert ok["ok"] and ok["checked"] == 5 and ok["lastSeq"] == 5 and ok["unsealed"] == 0
        # le scellement est incrémental : de nouvelles lignes prolongent la même chaîne
        _audit(s, tenant_id, 2)
        chain.seal_all(s, tenant_id)
        assert chain.verify(s, tenant_id)["checked"] == 7
        # falsification d'une ligne : détectée
        s.execute(update(AuditLog).where(AuditLog.chain_seq == 3).values(action="forged"))
        s.commit()
        assert chain.verify(s, tenant_id)["brokenAtSeq"] == 3
        s.execute(update(AuditLog).where(AuditLog.chain_seq == 3).values(action="x.y"))
        s.commit()
        assert chain.verify(s, tenant_id)["ok"]
        # suppression au milieu : détectée (trou de séquence)
        s.execute(AuditLog.__table__.delete().where(AuditLog.chain_seq == 4))
        s.commit()
        assert chain.verify(s, tenant_id)["brokenAtSeq"] == 5


def test_payload_is_not_part_of_the_hash_so_it_can_be_erased(env):
    Session, (tenant_id, *_rest) = env
    with Session() as s:
        _audit(s, tenant_id, 1, payload={"filename": "dupont.csv"})
        chain.seal_all(s, tenant_id)
        s.execute(update(AuditLog).values(payload={}))
        s.commit()
        assert chain.verify(s, tenant_id)["ok"]


def test_anonymize_scrubs_pii_payload_keys_but_keeps_action_and_chain(env):
    Session, (tenant_id, _admin, alice) = env
    with Session() as s:
        _audit(s, tenant_id, 1, actor_id=alice, payload={"filename": "dupont.csv", "rows": 3})
        chain.seal_all(s, tenant_id)
        anonymize_user(s, tenant_id=tenant_id, user_id=alice)
        s.commit()
        row = s.scalars(select(AuditLog).where(AuditLog.object_id == "0")).one()
        assert row.payload == {"rows": 3} and row.action == "x.y"
        chain.seal_all(s, tenant_id)
        assert chain.verify(s, tenant_id)["ok"]


def test_retention_archives_then_deletes_old_rows_only(env):
    Session, (tenant_id, *_rest) = env

    class _S3:
        def __init__(self):
            self.objects = {}

        def create_bucket(self, **kw):
            pass

        def put_object(self, *, Bucket, Key, Body, **kw):
            self.objects[Key] = Body

    s3 = _S3()
    with Session() as s:
        _audit(s, tenant_id, 4)
        old = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=400)
        s.execute(update(AuditLog).where(AuditLog.object_id.in_(["0", "1"])).values(created_at=old))
        s.commit()
        assert apply_retention(s, s3, days=0) == 0  # 0 = conservation illimitée
        assert apply_retention(s, s3, days=365) == 2
        s.commit()
        assert [r.object_id for r in s.scalars(select(AuditLog).order_by(AuditLog.id))] == [
            "2",
            "3",
        ]
        (body,) = s3.objects.values()
        archived = [json.loads(line) for line in body.decode().splitlines()]
        assert [a["objectId"] for a in archived] == ["0", "1"] and all(a["hash"] for a in archived)
        # les lignes conservées restent vérifiables (la 1re sert d'ancre)
        assert chain.verify(s, tenant_id)["ok"]


def test_user_export_contains_the_subject_data_and_is_scoped(env):
    Session, (tenant_id, _admin, alice) = env
    with Session() as s:
        _audit(s, tenant_id, 2, actor_id=alice)
        dossier = export_user_data(s, tenant_id=tenant_id, user_id=alice)
        assert dossier["profile"]["email"] == "alice@example.org"
        assert len(dossier["auditLog"]) == 2 and dossier["truncated"] == []
        with pytest.raises(LookupError):
            export_user_data(s, tenant_id="autre", user_id=alice)


def test_export_route_self_vs_other_and_audited(core_db, env):
    Session, (tenant_id, admin, alice) = env
    app = create_app()

    def override_session():
        with request_scoped_session(Session) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    api = TestClient(app)
    with Session() as s:
        alice_user = s.get(User, alice)
        s.expunge(alice_user)
        admin_user = s.get(User, admin)
        s.expunge(admin_user)
    app.dependency_overrides[get_current_user] = lambda: alice_user
    me = api.get("/v1/compliance/users/me/export")
    assert me.status_code == 200 and me.json()["profile"]["id"] == alice
    # un utilisateur sans compliance.manage ne lit pas le dossier d'un autre
    assert api.get(f"/v1/compliance/users/{admin}/export").status_code == 403
    assert api.get("/v1/compliance/audit/verify").status_code == 403
    with Session() as s:
        actions = [r.action for r in s.scalars(select(AuditLog))]
        assert "user.export" in actions


def test_retry_pending_s3_purges_settles_the_receipt(env, monkeypatch):
    Session, _ids = env
    purged = []
    monkeypatch.setattr(
        "app.compliance.purge._purge_tenant_s3",
        lambda s3, tenant_id, export_keys, appexport_keys: (
            purged.append((tenant_id, tuple(export_keys))) or 7
        ),
    )
    with Session() as s:
        s.add(
            PurgeReceipt(
                id="p1",
                tenant_slug="acme",
                purged_tenant_id="t-acme",
                requested_by_user_id="u",
                requested_at=datetime.now(UTC),
                counts={"s3_cleanup_failed": 1, "s3_pending_export_keys": ["renders/a.pdf"]},
                status=S3_PENDING,
            )
        )
        s.commit()
        assert retry_pending_s3_purges(s, object()) == 1
        s.commit()
        receipt = s.get(PurgeReceipt, "p1")
        assert receipt.status == "done" and "s3_cleanup_failed" not in receipt.counts
        assert receipt.counts["s3_objects_deleted"] == 7
    assert purged == [("t-acme", ("renders/a.pdf",))]


def _archive_rows(s3):
    return [json.loads(line) for body in s3.objects.values() for line in body.decode().splitlines()]


class _MemS3:
    def __init__(self):
        self.objects = {}

    def create_bucket(self, **kw):
        pass

    def put_object(self, *, Bucket, Key, Body, **kw):
        self.objects[Key] = Body


def _retain_two_of_four(Session, tenant_id):
    s3 = _MemS3()
    with Session() as s:
        _audit(s, tenant_id, 4)
        old = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=400)
        s.execute(update(AuditLog).where(AuditLog.object_id.in_(["0", "1"])).values(created_at=old))
        s.commit()
        assert apply_retention(s, s3, days=365) == 2
        s.commit()
    return _archive_rows(s3)


def test_verify_walks_archive_then_database_as_one_chain(env):
    """Z03 : l'archive de rétention + la base forment une seule chaîne vérifiable depuis seq 1."""
    Session, (tenant_id, *_rest) = env
    archived = _retain_two_of_four(Session, tenant_id)
    with Session() as s:
        res = chain.verify(s, tenant_id, archived=chain.rows_from_archive(archived))
        assert res["ok"] and res["checked"] == 4 and res["lastSeq"] == 4
        forged = [dict(a) for a in archived]
        forged[1]["action"] = "forged"
        res = chain.verify(s, tenant_id, archived=chain.rows_from_archive(forged))
        assert not res["ok"] and res["brokenAtSeq"] == 2
        # archive amputée de sa 1re ligne : la chaîne ne part plus de seq 1
        res = chain.verify(s, tenant_id, archived=chain.rows_from_archive(archived[1:]))
        assert not res["ok"] and res["brokenAtSeq"] == 2
        # archive amputée de sa dernière ligne : trou à la jonction archive/base
        res = chain.verify(s, tenant_id, archived=chain.rows_from_archive(archived[:1]))
        assert not res["ok"] and res["brokenAtSeq"] == 3


def test_anchor_detects_tail_truncation_and_rewrite(env):
    """Z03 : sans ancre externe, supprimer la queue de la chaîne passe inaperçu."""
    Session, (tenant_id, *_rest) = env
    with Session() as s:
        _audit(s, tenant_id, 5)
        chain.seal_all(s, tenant_id)
        s.commit()
        head = chain.head(s, tenant_id)
        assert chain.verify(s, tenant_id, anchor=head)["anchorOk"] is True
        assert chain.verify(s, tenant_id)["anchorOk"] is None
        assert chain.verify(s, tenant_id, anchor=(head[0], "0" * 64))["anchorOk"] is False
        with chain.audit_maintenance(s):
            s.execute(AuditLog.__table__.delete().where(AuditLog.chain_seq >= 4))
        s.commit()
        res = chain.verify(s, tenant_id, anchor=head)
        assert res["ok"] and res["anchorOk"] is False  # la chaîne restante est cohérente...
        # ...une ancre antérieure à la 1re ligne conservée n'est pas vérifiable sans archive
        with chain.audit_maintenance(s):
            s.execute(AuditLog.__table__.delete().where(AuditLog.chain_seq == 1))
        s.commit()
        assert chain.verify(s, tenant_id, anchor=(1, "x"))["anchorOk"] is None


def test_verify_command_exit_code_archive_dir_and_anchors(env, tmp_path, capsys, monkeypatch):
    from scripts import verify_audit_chain as cli

    Session, (tenant_id, *_rest) = env
    archived = _retain_two_of_four(Session, tenant_id)
    adir = tmp_path / "audit" / tenant_id
    adir.mkdir(parents=True)
    (adir / "000000000001-000000000002.jsonl").write_text(
        "\n".join(json.dumps(a) for a in archived)
    )
    assert cli.main(["--archive-dir", str(tmp_path / "audit")]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out[tenant_id]["ok"] and out[tenant_id]["checked"] == 4
    # la sortie d'un passage sert d'ancres au suivant
    anchors = tmp_path / "anchors.json"
    anchors.write_text(json.dumps(out))
    assert cli.main(["--anchors", str(anchors)]) == 0
    capsys.readouterr()
    with Session() as s, chain.audit_maintenance(s):
        s.execute(AuditLog.__table__.delete().where(AuditLog.chain_seq == 4))
        s.commit()
    assert cli.main(["--anchors", str(anchors), "--tenant", tenant_id]) == 1
    assert json.loads(capsys.readouterr().out)[tenant_id]["anchorOk"] is False
    # une ancre pour un tenant disparu de la base est un échec, pas un oubli
    anchors.write_text(json.dumps({"ghost": {"lastSeq": 3, "headHash": "h"}}))
    assert cli.main(["--anchors", str(anchors)]) == 1


def test_archive_overlapping_database_is_not_double_counted(env):
    """Rétention archivée mais suppression échouée : archive et base se chevauchent."""
    from app.audit.retention import row_to_dict

    Session, (tenant_id, *_rest) = env
    with Session() as s:
        _audit(s, tenant_id, 4)
        chain.seal_all(s, tenant_id)
        s.commit()
        rows = s.scalars(select(AuditLog).order_by(AuditLog.chain_seq).limit(2)).all()
        archived = chain.rows_from_archive([row_to_dict(r) for r in rows])
        res = chain.verify(s, tenant_id, archived=archived)
        assert res["ok"] and res["checked"] == 4


def test_overlapping_archives_are_deduplicated_by_seq(env):
    """Passe de rétention annulée après put_object puis rejouée plus tard : deux archives se
    chevauchent (1-2 puis 1-3). Ce n'est pas une rupture ; un doublon divergent en est une."""
    from app.audit.retention import row_to_dict

    Session, (tenant_id, *_rest) = env
    with Session() as s:
        _audit(s, tenant_id, 5)
        chain.seal_all(s, tenant_id)
        s.commit()
        rows = s.scalars(select(AuditLog).order_by(AuditLog.chain_seq).limit(3)).all()
        dicts = [row_to_dict(r) for r in rows]
        with chain.audit_maintenance(s):
            s.execute(AuditLog.__table__.delete().where(AuditLog.chain_seq <= 3))
        s.commit()
        res = chain.verify(s, tenant_id, archived=chain.rows_from_archive(dicts[:2] + dicts))
        assert res["ok"] and res["checked"] == 5 and res["lastSeq"] == 5
        forged = dict(dicts[1], hash="0" * 64)
        res = chain.verify(s, tenant_id, archived=chain.rows_from_archive([forged] + dicts))
        assert not res["ok"] and res["brokenAtSeq"] == 2
