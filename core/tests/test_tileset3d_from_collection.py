# SPDX-License-Identifier: Apache-2.0
"""I06 : route POST /tileset3d/from-collection + tâche de tuilage (base réelle, S3 factice)."""

import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import db
from app.audit.models import AuditLog
from app.auth.dependency import get_current_user, get_current_user_optional
from app.collections.introspection import ColumnInfo, TableInfo
from app.collections.models import Collection
from app.configs import repository as configs_repo
from app.db import init_db, make_engine, make_session_factory, request_scoped_session
from app.features import routes as features_routes
from app.features.repository import FeaturePage
from app.ingestion import routes as ingestion_routes
from app.main import create_app
from app.notifications.models import Notification
from app.tenants.repository import get_or_create_default_tenant
from app.tileset3d import jobs as t3_jobs
from app.tileset3d import repository as t3_repo
from app.tileset3d import routes as t3_routes
from app.users.repository import get_or_create_user
from tests.test_tileset3d_routes import _demote_alice_to_reader, _FakeS3Client

INFO = TableInfo(
    table_name="batiments",
    pk_column="id",
    geometry_column="geometry",
    geometry_type="Polygon",
    srid=4326,
    columns=[
        ColumnInfo(name="hauteur", type="number", required=False),
        ColumnInfo(name="nom", type="string", required=False),
    ],
)


def _feature(i: int, h) -> dict:
    lon, lat, d = 2.35 + i * 0.001, 48.85, 0.0001
    ring = [[lon, lat], [lon + d, lat], [lon + d, lat + d], [lon, lat + d], [lon, lat]]
    return {
        "type": "Feature",
        "id": i,
        "geometry": {"type": "Polygon", "coordinates": [ring]},
        "properties": {"hauteur": h, "nom": f"b{i}"},
    }


class _FakeFeatures:
    def __init__(self, features):
        self.features = features
        self.calls = 0

    def select_features(self, session, info, *, limit, after=None, **kw):
        self.calls += 1
        start = int(after) if after else 0
        page = self.features[start : start + 2]  # pages de 2 : le curseur est suivi
        nxt = start + 2
        return FeaturePage(
            features=page,
            number_matched=None,
            number_returned=len(page),
            next_cursor=str(nxt) if nxt < len(self.features) else None,
        )


class _S3(_FakeS3Client):
    def put_object(self, Bucket, Key, Body, ContentType):  # noqa: N803
        self.objects[Key] = Body

    def delete_object(self, Bucket, Key):  # noqa: N803
        self.objects.pop(Key, None)


@pytest.fixture()
def env(core_db, monkeypatch):
    monkeypatch.setenv("CORE_TILESET3D_ENABLED", "true")
    engine = make_engine(core_db)
    init_db(engine)
    Session = make_session_factory(engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        alice = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="a",
            username="alice",
            email=None,
            first_name="",
            last_name="",
        )
        s.add(
            Collection(
                id="batiments",
                tenant_id=tenant.id,
                owner_id=alice.id,
                table_name="batiments",
                title="Bâtiments",
                pk_column="id",
            )
        )
        s.commit()
    app = create_app()

    def override_session():
        with request_scoped_session(Session) as session:
            yield session

    s3 = _S3()
    deferred: list[dict] = []
    app.dependency_overrides[db.get_session] = override_session
    app.dependency_overrides[get_current_user] = lambda: alice
    app.dependency_overrides[get_current_user_optional] = lambda: alice
    app.dependency_overrides[ingestion_routes.get_s3_client] = lambda: s3
    app.dependency_overrides[t3_routes.get_collection_task_deferrer] = lambda: (
        lambda **kw: deferred.append(kw)
    )
    monkeypatch.setattr(t3_routes, "introspect_table", lambda session, name: INFO)
    monkeypatch.setattr(t3_jobs, "introspect_table", lambda session, name: INFO)
    monkeypatch.setattr(t3_jobs, "rls_scope", features_routes.null_rls_scope)
    monkeypatch.setattr(t3_jobs, "s3_client_from_env", lambda: s3)
    monkeypatch.setattr(t3_jobs, "_session_factory", lambda: Session)
    client = TestClient(app)
    return client, Session, tenant, alice, deferred, s3


def _post(client, **body):
    return client.post(
        "/v1/tileset3d/from-collection",
        json={"collectionId": "batiments", "title": "Quartier", **body},
    )


def test_route_creates_a_pending_job_and_defers_the_tiling_task(env):
    client, Session, tenant, alice, deferred, _ = env
    r = _post(client, heightField="hauteur", defaultHeight=6)
    assert r.status_code == 201, r.text
    job_id = r.json()["jobId"]
    assert deferred == [
        {
            "job_id": job_id,
            "tenant_id": tenant.id,
            "collection_id": "batiments",
            "height_field": "hauteur",
            "default_height": 6.0,
        }
    ]
    with Session() as s:
        job = t3_repo.get_job(s, tenant_id=tenant.id, job_id=job_id)
        assert job.status == "pending" and job.created_by == alice.id
        audit = s.scalars(select(AuditLog).where(AuditLog.object_id == job_id)).one()
        assert audit.action == "tileset3d.job_create"
        assert audit.payload["collectionId"] == "batiments"
    assert client.get(f"/v1/tileset3d/uploads/{job_id}").json()["status"] == "pending"


def test_route_refuses_a_non_numeric_height_field(env):
    client, *_ = env
    r = _post(client, heightField="nom")
    assert r.status_code == 422
    assert r.json()["code"] == "height_field_must_be_numeric"
    assert _post(client, heightField="absent").status_code == 422


def test_route_404_for_an_unreadable_collection(env):
    client, *_ = env
    r = client.post("/v1/tileset3d/from-collection", json={"collectionId": "nope", "title": "x"})
    assert r.status_code == 404


def test_route_refuses_a_reader_with_no_privilege(env):
    client, *_, deferred, _ = env
    _demote_alice_to_reader(env)
    assert _post(client).status_code == 403
    assert deferred == []


def _run(env, features, **kw):
    client, Session, tenant, *_ = env
    r = _post(client, heightField="hauteur")
    job_id = r.json()["jobId"]
    fake = _FakeFeatures(features)
    t3_jobs.features_repo = fake  # type: ignore[assignment]
    try:
        t3_jobs.build_tileset3d_from_collection_task(
            job_id, tenant.id, "batiments", kw.get("height_field", "hauteur"), 5.0
        )
    finally:
        from app.features import repository as real

        t3_jobs.features_repo = real  # type: ignore[assignment]
    with Session() as s:
        return t3_repo.get_job(s, tenant_id=tenant.id, job_id=job_id), fake


def test_task_tiles_the_collection_and_creates_a_tileset3d_item(env):
    client, Session, tenant, alice, _, s3 = env
    job, fake = _run(env, [_feature(i, 10 + i) for i in range(5)])
    assert job.status == "done", job.error_message
    assert fake.calls == 3
    with Session() as s:
        config = configs_repo.get_config_by_item(s, job.item_id)
        notif = s.scalars(select(Notification)).one()
    assert config.config.kind == "tileset3d"
    assert config.config.tileset3d.sourceKey == job.source_key
    assert config.config.tileset3d.tilesetJsonPath == "tileset.json"
    assert (notif.kind, notif.status, notif.item_id) == ("tileset3d", "success", job.item_id)
    zf = zipfile.ZipFile(io.BytesIO(s3.objects[job.source_key]))
    tileset = json.loads(zf.read("tileset.json"))
    assert tileset["root"]["boundingVolume"]["region"][5] == pytest.approx(14.0)
    # Le tileset généré est servi par le même proxy que les tilesets téléversés.
    t3_routes.reset_proxy_caches()
    r = client.get(f"/v1/tileset3d/{job.item_id}/tileset.json")
    assert r.status_code == 200 and r.json()["asset"]["version"] == "1.0"


def test_task_without_polygons_ends_in_error_and_notifies(env):
    _, Session, *_, s3 = env
    point = {"type": "Feature", "id": 1, "geometry": {"type": "Point", "coordinates": [0, 0]}}
    job, _ = _run(env, [point])
    assert job.status == "error"
    assert "aucune emprise" in job.error_message
    assert s3.objects == {}
    with Session() as s:
        notif = s.scalars(select(Notification)).one()
    assert (notif.kind, notif.status) == ("tileset3d", "failure")


def test_task_rechecks_read_access_at_execution(env, monkeypatch):
    def deny(*a, **k):
        raise LookupError("collection not found")

    monkeypatch.setattr(t3_jobs, "get_collection_for_read", deny)
    job, fake = _run(env, [_feature(0, 10)])
    assert job.status == "error" and fake.calls == 0


def test_task_applies_the_storage_quota_like_an_upload(env, monkeypatch):
    from app.quotas.service import QuotaExceededError

    def over(session, s3, *, tenant_id, bucket, key):
        s3.delete_object(Bucket=bucket, Key=key)
        raise QuotaExceededError(
            "storage", 2, 1, "quota de stockage du tenant dépassé : 2/1 octets"
        )

    monkeypatch.setattr(t3_jobs, "enforce_storage_quota", over)
    job, _ = _run(env, [_feature(0, 10)])
    assert job.status == "error" and "quota" in job.error_message
    assert job.item_id is None


def test_task_abandons_a_job_reclaimed_while_queued(env):
    """Revue I06 : un job resté `pending` > RECLAIM_MINUTES en file est passé en erreur par
    le balayage ; la tâche qui démarre ensuite ne doit ni tuiler, ni déposer de zip
    orphelin (compté dans le quota), ni créer d'item."""
    client, Session, tenant, *_, s3 = env
    job_id = _post(client, heightField="hauteur").json()["jobId"]
    with Session() as s:
        reclaimed = t3_repo.reclaim_stuck_jobs(s, older_than_minutes=-1)
        assert [j.id for j in reclaimed] == [job_id]
        s.commit()
    fake = _FakeFeatures([_feature(0, 10)])
    t3_jobs.features_repo = fake  # type: ignore[assignment]
    try:
        t3_jobs.build_tileset3d_from_collection_task(job_id, tenant.id, "batiments", "hauteur", 5.0)
    finally:
        from app.features import repository as real

        t3_jobs.features_repo = real  # type: ignore[assignment]
    assert fake.calls == 0 and s3.objects == {}
    with Session() as s:
        job = t3_repo.get_job(s, tenant_id=tenant.id, job_id=job_id)
    assert job.status == "error" and job.item_id is None


def test_task_claims_the_job_before_tiling(env):
    """Le job passe `finalizing` dès le début : le balayage (seuil sur updated_at) ne le
    confond plus avec un job jamais pris pendant le tuilage."""
    _, Session, tenant, *_ = env
    seen: list[str] = []

    class _Spy(_FakeFeatures):
        def select_features(self, session, info, **kw):
            seen.append(session.execute(select(t3_repo.Tileset3DJob.status)).scalar_one())
            return super().select_features(session, info, **kw)

    client = env[0]
    job_id = _post(client, heightField="hauteur").json()["jobId"]
    t3_jobs.features_repo = _Spy([_feature(0, 10)])  # type: ignore[assignment]
    try:
        t3_jobs.build_tileset3d_from_collection_task(job_id, tenant.id, "batiments", "hauteur", 5.0)
    finally:
        from app.features import repository as real

        t3_jobs.features_repo = real  # type: ignore[assignment]
    assert seen == ["finalizing"]
    with Session() as s:
        assert t3_repo.get_job(s, tenant_id=tenant.id, job_id=job_id).status == "done"
