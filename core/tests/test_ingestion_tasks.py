# SPDX-License-Identifier: Apache-2.0
"""Bout en bout : run_ingestion_task, connecteur procrastinate remplacé par
InMemoryConnector (pattern documenté procrastinate.testing) pour ne dépendre
d'aucun vrai worker en CI ; PostGIS réel pour les écritures du pipeline."""

import pytest
from procrastinate import testing
from sqlalchemy import select, text

from app.db import Base, make_session_factory
from app.ingestion import repository as ingestion_repo
from app.ingestion import tasks as ingestion_tasks
from app.job_errors import INTERNAL_ERROR_MESSAGE
from app.notifications import repository as notifications_repo
from app.notifications.models import Notification
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user

pytestmark = pytest.mark.postgis


class _FakeS3Client:
    def __init__(self, objects: dict[str, bytes]):
        self._objects = objects

    def head_object(self, Bucket, Key):  # noqa: N803 - signature boto3
        return {"ContentLength": len(self._objects[Key])}

    def get_object(self, Bucket, Key):  # noqa: N803 - signature boto3
        class _Body:
            def __init__(self, data: bytes):
                self._data, self._pos = data, 0

            def read(self, n: int = -1) -> bytes:  # lu par blocs (DATA-17)
                end = len(self._data) if n < 0 else self._pos + n
                chunk, self._pos = self._data[self._pos : end], min(end, len(self._data))
                return chunk

        return {"Body": _Body(self._objects[Key])}


@pytest.fixture()
def env(pg_engine, monkeypatch):
    Base.metadata.create_all(pg_engine)
    Session = make_session_factory(pg_engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        user = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="a",
            username="alice",
            email=None,
            first_name="",
            last_name="",
        )
        s.commit()
    monkeypatch.setenv("DATABASE_URL", pg_engine.url.render_as_string(hide_password=False))
    in_memory = testing.InMemoryConnector()
    with ingestion_tasks.app.replace_connector(in_memory) as app:
        yield app, Session, tenant, user
    with pg_engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE ingestion_jobs, items, configs, config_revisions, "
                "collections, audit_log, users, tenants CASCADE"
            )
        )


def test_valid_geojson_marks_job_done_with_collection_and_item(env, monkeypatch):
    app, Session, tenant, user = env
    geojson = (
        b'{"type":"FeatureCollection","features":[{"type":"Feature",'
        b'"properties":{"nom":"A"},"geometry":{"type":"Point","coordinates":[1.0,45.0]}}]}'
    )
    monkeypatch.setattr(
        ingestion_tasks, "_make_s3_client_from_env", lambda: _FakeS3Client({"k1": geojson})
    )
    with Session() as s:
        job = ingestion_repo.create_job(
            s,
            tenant_id=tenant.id,
            created_by=user.id,
            source_key="k1",
            filename="villes.geojson",
            collection_title="Villes import",
            lat_field=None,
            lon_field=None,
        )
        s.commit()
        job_id = job.id

    ingestion_tasks.run_ingestion_task.defer(job_id=job_id, tenant_id=tenant.id)
    app.run_worker(wait=False, queues=["ingestion"])

    with Session() as s:
        fetched = ingestion_repo.get_job(s, tenant_id=tenant.id, job_id=job_id)
        assert fetched.status == "done"
        assert fetched.collection_id is not None
        assert fetched.item_id is not None


def test_corrupted_file_marks_job_error_not_zombie(env, monkeypatch, caplog):
    app, Session, tenant, user = env
    monkeypatch.setattr(
        ingestion_tasks, "_make_s3_client_from_env", lambda: _FakeS3Client({"k2": b"not json"})
    )
    with Session() as s:
        job = ingestion_repo.create_job(
            s,
            tenant_id=tenant.id,
            created_by=user.id,
            source_key="k2",
            filename="broken.geojson",
            collection_title="Casse",
            lat_field=None,
            lon_field=None,
        )
        s.commit()
        job_id = job.id

    ingestion_tasks.run_ingestion_task.defer(job_id=job_id, tenant_id=tenant.id)
    app.run_worker(wait=False, queues=["ingestion"])

    with Session() as s:
        fetched = ingestion_repo.get_job(s, tenant_id=tenant.id, job_id=job_id)
        assert fetched.status == "error"
        assert fetched.error_message is not None
    # P28.03 : le détail du refus reste diagnosticable côté serveur
    assert any(f"ingestion job {job_id} refusé" in r.getMessage() for r in caplog.records)


def test_missing_job_is_a_noop_not_a_crash(env, monkeypatch):
    app, Session, tenant, user = env
    monkeypatch.setattr(ingestion_tasks, "_make_s3_client_from_env", lambda: _FakeS3Client({}))
    ingestion_tasks.run_ingestion_task.defer(job_id="does-not-exist", tenant_id=tenant.id)
    app.run_worker(wait=False, queues=["ingestion"])  # ne doit pas lever


def test_success_writes_a_notification_for_the_creator(env, monkeypatch):
    app, Session, tenant, user = env
    geojson = (
        b'{"type":"FeatureCollection","features":[{"type":"Feature",'
        b'"properties":{"nom":"A"},"geometry":{"type":"Point","coordinates":[1.0,45.0]}}]}'
    )
    monkeypatch.setattr(
        ingestion_tasks, "_make_s3_client_from_env", lambda: _FakeS3Client({"k3": geojson})
    )
    with Session() as s:
        job = ingestion_repo.create_job(
            s,
            tenant_id=tenant.id,
            created_by=user.id,
            source_key="k3",
            filename="villes.geojson",
            collection_title="Villes notif",
            lat_field=None,
            lon_field=None,
        )
        s.commit()
        job_id = job.id

    ingestion_tasks.run_ingestion_task.defer(job_id=job_id, tenant_id=tenant.id)
    app.run_worker(wait=False, queues=["ingestion"])

    with Session() as s:
        notification = s.scalar(select(Notification).where(Notification.tenant_id == tenant.id))
        assert notification is not None
        assert notification.recipient_user_id == user.id
        assert notification.kind == "ingestion"
        assert notification.status == "success"
        assert notification.item_resource_type == "map"  # REV-282b : GeoJSON géo -> carte
        assert notification.item_title == "Villes notif"
        assert notification.item_id is not None


def test_failure_writes_a_notification_with_no_item(env, monkeypatch):
    app, Session, tenant, user = env
    monkeypatch.setattr(
        ingestion_tasks, "_make_s3_client_from_env", lambda: _FakeS3Client({"k4": b"not json"})
    )
    with Session() as s:
        job = ingestion_repo.create_job(
            s,
            tenant_id=tenant.id,
            created_by=user.id,
            source_key="k4",
            filename="broken.geojson",
            collection_title="Casse notif",
            lat_field=None,
            lon_field=None,
        )
        s.commit()
        job_id = job.id

    ingestion_tasks.run_ingestion_task.defer(job_id=job_id, tenant_id=tenant.id)
    app.run_worker(wait=False, queues=["ingestion"])

    with Session() as s:
        notification = s.scalar(select(Notification).where(Notification.tenant_id == tenant.id))
        assert notification is not None
        assert notification.status == "failure"
        assert notification.item_id is None
        assert notification.item_title == "Casse notif"
        assert notification.error_message is not None


def test_notification_write_failure_does_not_affect_job_status(env, monkeypatch):
    """I2 (revue finale SP-39) : une erreur dans l'écriture de la
    notification ne doit jamais affecter le statut du job lui-même. Boom
    réel (viole une contrainte NOT NULL, SAWarning-as-error sous pytest ou
    IntegrityError hors pytest) plutôt qu'une exception Python qui ne
    toucherait jamais la session — cf. test_report_jobs.py pour la même
    falsification."""
    app, Session, tenant, user = env
    geojson = (
        b'{"type":"FeatureCollection","features":[{"type":"Feature",'
        b'"properties":{"nom":"A"},"geometry":{"type":"Point","coordinates":[1.0,45.0]}}]}'
    )
    monkeypatch.setattr(
        ingestion_tasks, "_make_s3_client_from_env", lambda: _FakeS3Client({"k6": geojson})
    )

    def _boom(session, **kwargs):
        session.add(
            Notification(
                tenant_id=tenant.id,
                recipient_user_id=user.id,
                kind="x",
                status="failure",
                item_title="x",
            )
        )
        session.flush()

    monkeypatch.setattr(notifications_repo, "create_notification", _boom)

    with Session() as s:
        job = ingestion_repo.create_job(
            s,
            tenant_id=tenant.id,
            created_by=user.id,
            source_key="k6",
            filename="villes.geojson",
            collection_title="Villes best-effort",
            lat_field=None,
            lon_field=None,
        )
        s.commit()
        job_id = job.id

    ingestion_tasks.run_ingestion_task.defer(job_id=job_id, tenant_id=tenant.id)
    app.run_worker(wait=False, queues=["ingestion"])

    with Session() as s:
        fetched = ingestion_repo.get_job(s, tenant_id=tenant.id, job_id=job_id)
        assert fetched.status == "done"
        assert fetched.item_id is not None
        notification = s.scalar(select(Notification).where(Notification.tenant_id == tenant.id))
        assert notification is None


def test_early_failure_before_created_by_bound_does_not_crash(env, monkeypatch):
    """Régression : si get_job/mark_running lève avant que created_by/
    collection_title ne soient affectés, le handler générique `except
    Exception` de run_ingestion_task appelait _notify(created_by=...,
    collection_title=...) sur ces deux locales jamais liées ->
    UnboundLocalError levée AVANT même d'entrer dans le try/except de
    _notify, donc jamais avalée par lui — elle s'échappait de
    run_ingestion_task en entier (trouvé en revue de la Task 4, SP-39).
    Appel direct de la fonction (pas de passage par le worker
    procrastinate) : c'est cette levée qu'on veut voir absente ici."""
    app, Session, tenant, user = env
    monkeypatch.setattr(ingestion_tasks, "_make_s3_client_from_env", lambda: _FakeS3Client({}))

    def _boom(session, *, job_id):
        raise RuntimeError("connectivité DB perdue")

    monkeypatch.setattr(ingestion_repo, "mark_running", _boom)

    with Session() as s:
        job = ingestion_repo.create_job(
            s,
            tenant_id=tenant.id,
            created_by=user.id,
            source_key="k5",
            filename="peu-importe.geojson",
            collection_title="Titre peu importe",
            lat_field=None,
            lon_field=None,
        )
        s.commit()
        job_id = job.id

    ingestion_tasks.run_ingestion_task(job_id=job_id, tenant_id=tenant.id)

    with Session() as s:
        fetched = ingestion_repo.get_job(s, tenant_id=tenant.id, job_id=job_id)
        assert fetched.status == "error"
        assert fetched.error_message is not None
        assert fetched.error_message == INTERNAL_ERROR_MESSAGE
        assert "connectivité" not in fetched.error_message

        # Pas de destinataire connu (created_by jamais lié) : aucune
        # notification de repli n'est écrite — le job est déjà marqué
        # "error" ci-dessus, la garantie best-effort porte sur la
        # notification, pas sur le statut du job.
        notification = s.scalar(select(Notification).where(Notification.tenant_id == tenant.id))
        assert notification is None


def test_redelivery_on_a_done_job_executes_nothing(env, monkeypatch):
    """REV-295 : une redélivrance procrastinate sur un job déjà `done` ne le
    repasse pas `running` et ne ré-exécute ni téléchargement ni import."""
    app, Session, tenant, user = env
    touched: list[str] = []

    def _no_s3():
        touched.append("s3")
        raise AssertionError("aucun accès S3 attendu")

    monkeypatch.setattr(ingestion_tasks, "_make_s3_client_from_env", _no_s3)
    monkeypatch.setattr(ingestion_tasks, "run_import", lambda *a, **k: touched.append("import"))

    with Session() as s:
        job = ingestion_repo.create_job(
            s,
            tenant_id=tenant.id,
            created_by=user.id,
            source_key="k-done",
            filename="x.geojson",
            collection_title="T",
            lat_field=None,
            lon_field=None,
        )
        job.status = "done"
        s.commit()
        job_id = job.id

    ingestion_tasks.run_ingestion_task(job_id=job_id, tenant_id=tenant.id)

    assert touched == []
    with Session() as s:
        assert ingestion_repo.get_job(s, tenant_id=tenant.id, job_id=job_id).status == "done"


def test_cancel_requested_during_download_stops_before_the_import(env, monkeypatch, tmp_path):
    """D6 : l'annulation demandée pendant le téléchargement évite l'import (aucune
    collection créée), le job finit `cancelled`, la source est supprimée, aucune
    notification d'échec ; la copie locale disparaît aussi (suivi revue t3)."""
    import tempfile

    app, Session, tenant, user = env
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    touched, deleted = [], []

    class _S3(_FakeS3Client):
        def get_object(self, Bucket, Key):  # noqa: N803
            with Session() as s:  # le demandeur annule pendant le téléchargement
                ingestion_repo.request_cancel(s, job_id=job_id)
                s.commit()
            return super().get_object(Bucket, Key)

        def delete_object(self, Bucket, Key):  # noqa: N803
            deleted.append(Key)

    monkeypatch.setattr(
        ingestion_tasks,
        "_make_s3_client_from_env",
        lambda: _S3({"k-c": b'{"type":"FeatureCollection","features":[]}'}),
    )
    monkeypatch.setattr(ingestion_tasks, "run_import", lambda *a, **k: touched.append("import"))
    with Session() as s:
        job = ingestion_repo.create_job(
            s, tenant_id=tenant.id, created_by=user.id, source_key="k-c", filename="x.geojson",
            collection_title="T", lat_field=None, lon_field=None,
        )  # fmt: skip
        s.commit()
        job_id = job.id

    ingestion_tasks.run_ingestion_task(job_id=job_id, tenant_id=tenant.id)

    assert touched == [] and deleted == ["k-c"]
    assert list(tmp_path.glob("ingest-*")) == []
    with Session() as s:
        assert ingestion_repo.get_job(s, tenant_id=tenant.id, job_id=job_id).status == "cancelled"
        assert s.scalars(select(Notification)).all() == []


def test_append_job_reports_rejected_rows(env, monkeypatch):
    """ARC-13 : un job avec target_collection_id ajoute à la collection et porte le rapport."""
    from app.collections import repository as collections_repo
    from app.ingestion.importer import run_import

    app, Session, tenant, user = env
    with Session() as s:
        res = run_import(
            s,
            tenant_id=tenant.id,
            created_by=user.id,
            filename="seed.csv",
            content=b"nom,etat,lat,lon\nPont,bon,48.8,2.3\n",
            collection_title="Ponts",
            lat_field=None,
            lon_field=None,
        )
        col = collections_repo.get_collection(
            s, tenant_id=tenant.id, collection_id=res.collection_id
        )
        col.field_domains = {"etat": {"type": "list", "values": ["bon", "mauvais"]}}
        job = ingestion_repo.create_job(
            s,
            tenant_id=tenant.id,
            created_by=user.id,
            source_key="k9",
            filename="more.csv",
            collection_title="Ponts",
            lat_field=None,
            lon_field=None,
            target_collection_id=res.collection_id,
        )
        s.commit()
        job_id, cid = job.id, res.collection_id
    monkeypatch.setattr(
        ingestion_tasks,
        "_make_s3_client_from_env",
        lambda: _FakeS3Client({"k9": b"nom,etat,lat,lon\nA,bon,48.1,2.1\nB,ruine,48.2,2.2\n"}),
    )
    ingestion_tasks.run_ingestion_task.defer(job_id=job_id, tenant_id=tenant.id)
    app.run_worker(wait=False, queues=["ingestion"])
    with Session() as s:
        fetched = ingestion_repo.get_job(s, tenant_id=tenant.id, job_id=job_id)
        assert fetched.status == "done" and fetched.collection_id == cid
        assert fetched.report["inserted"] == 1 and fetched.report["rejectedCount"] == 1


def test_append_job_of_a_disabled_author_is_refused(env, monkeypatch):
    """SEC-05 (revue finale sec, I3) : un ajout déjà en file n'écrit plus rien une fois
    son auteur désactivé. Même run : auteur actif (contrôle positif) et auteur désactivé."""
    from datetime import UTC, datetime

    from app.ingestion.importer import run_import

    app, Session, tenant, user = env
    with Session() as s:
        res = run_import(
            s, tenant_id=tenant.id, created_by=user.id, filename="seed.csv",
            content=b"nom,lat,lon\nPont,48.8,2.3\n", collection_title="Ponts",
            lat_field=None, lon_field=None,
        )  # fmt: skip
        bob = get_or_create_user(
            s, tenant_id=tenant.id, oidc_sub="b", username="bob", email=None,
            first_name="", last_name="",
        )  # fmt: skip
        bob.disabled_at = datetime.now(UTC).replace(tzinfo=None)
        bob.disabled_source = "admin"
        jobs = {
            author.id: ingestion_repo.create_job(
                s, tenant_id=tenant.id, created_by=author.id, source_key="k",
                filename="more.csv", collection_title="Ponts", lat_field=None,
                lon_field=None, target_collection_id=res.collection_id,
            ).id
            for author in (user, bob)
        }  # fmt: skip
        s.commit()
    appended: list[str] = []

    def _append(session, *, user, **kw):
        appended.append(user.id)
        return {"inserted": 0, "rejectedCount": 0}

    monkeypatch.setattr(ingestion_tasks, "run_append", _append)
    monkeypatch.setattr(
        ingestion_tasks, "_make_s3_client_from_env", lambda: _FakeS3Client({"k": b"nom\nA\n"})
    )
    for job_id in jobs.values():
        ingestion_tasks.run_ingestion_task.defer(job_id=job_id, tenant_id=tenant.id)
    app.run_worker(wait=False, queues=["ingestion"])
    with Session() as s:
        status = {a: ingestion_repo.get_job(s, tenant_id=tenant.id, job_id=j).status
                  for a, j in jobs.items()}  # fmt: skip
    assert status == {user.id: "done", bob.id: "error"}
    assert appended == [user.id]


@pytest.mark.parametrize(
    ("content", "status"),
    [
        (
            b'{"type":"FeatureCollection","features":[{"type":"Feature","properties":{},'
            b'"geometry":{"type":"Point","coordinates":[1.0,45.0]}}]}',
            "done",
        ),
        (b"not json", "error"),
    ],
)
def test_source_is_read_from_disk_and_removed_afterwards(
    env, monkeypatch, tmp_path, content, status
):
    """DATA-17 : le parseur reçoit un chemin (pas des octets) ; le dossier temporaire
    disparaît après le succès comme après l'échec."""
    import tempfile

    from app.ingestion import importer

    app, Session, tenant, user = env
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    seen = []
    real_open_rows = importer._open_rows

    def spy(filename, content, **kw):
        seen.append(type(content).__name__)
        return real_open_rows(filename, content, **kw)

    monkeypatch.setattr(importer, "_open_rows", spy)
    monkeypatch.setattr(
        ingestion_tasks, "_make_s3_client_from_env", lambda: _FakeS3Client({"k-d": content})
    )
    with Session() as s:
        job = ingestion_repo.create_job(
            s, tenant_id=tenant.id, created_by=user.id, source_key="k-d", filename="x.geojson",
            collection_title="D", lat_field=None, lon_field=None,
        )  # fmt: skip
        s.commit()
        job_id = job.id

    ingestion_tasks.run_ingestion_task(job_id=job_id, tenant_id=tenant.id)

    assert seen == ["PosixPath"]
    assert list(tmp_path.glob("ingest-*")) == []
    with Session() as s:
        assert ingestion_repo.get_job(s, tenant_id=tenant.id, job_id=job_id).status == status


def test_object_growing_past_the_cap_during_the_copy_leaves_no_local_file(
    env, monkeypatch, tmp_path
):
    """Suivi revue t3 : l'objet grossit entre HEAD et GET (ObjectTooLarge pendant la
    copie) : job en erreur, copie partielle supprimée."""
    import tempfile

    app, Session, tenant, user = env
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setenv("CORE_UPLOAD_MAX_BYTES", "10")

    class _S3(_FakeS3Client):
        def head_object(self, Bucket, Key):  # noqa: N803
            return {"ContentLength": 5}  # taille annoncée avant le remplacement de l'objet

    monkeypatch.setattr(
        ingestion_tasks, "_make_s3_client_from_env", lambda: _S3({"k-g": b"x" * 50})
    )
    with Session() as s:
        job = ingestion_repo.create_job(
            s, tenant_id=tenant.id, created_by=user.id, source_key="k-g", filename="x.geojson",
            collection_title="G", lat_field=None, lon_field=None,
        )  # fmt: skip
        s.commit()
        job_id = job.id

    ingestion_tasks.run_ingestion_task(job_id=job_id, tenant_id=tenant.id)

    assert list(tmp_path.glob("ingest-*")) == []
    with Session() as s:
        assert ingestion_repo.get_job(s, tenant_id=tenant.id, job_id=job_id).status == "error"


def test_an_infected_source_marks_the_job_error_and_is_deleted(env, monkeypatch, fake_clamd):
    """REV-451 : le worker analyse la source avant tout parseur ; positif = job en erreur,
    source supprimée, rien d'importé."""
    from tests.conftest import EICAR

    app, Session, tenant, user = env
    objects = {"k9": b'{"type":"FeatureCollection","features":[]}' + EICAR}
    s3 = _FakeS3Client(objects)
    s3.delete_object = lambda Bucket, Key: objects.pop(Key)  # noqa: N803
    monkeypatch.setattr(ingestion_tasks, "_make_s3_client_from_env", lambda: s3)
    monkeypatch.setattr(
        ingestion_tasks, "run_import", lambda *a, **k: pytest.fail("import d'un fichier infecté")
    )
    with Session() as s:
        job = ingestion_repo.create_job(
            s,
            tenant_id=tenant.id,
            created_by=user.id,
            source_key="k9",
            filename="villes.geojson",
            collection_title="Villes",
            lat_field=None,
            lon_field=None,
        )
        s.commit()
        job_id = job.id

    ingestion_tasks.run_ingestion_task.defer(job_id=job_id, tenant_id=tenant.id)
    app.run_worker(wait=False, queues=["ingestion"])

    with Session() as s:
        fetched = ingestion_repo.get_job(s, tenant_id=tenant.id, job_id=job_id)
        assert fetched.status == "error"
        assert "antivirus" in fetched.error_message
    assert "k9" not in objects
