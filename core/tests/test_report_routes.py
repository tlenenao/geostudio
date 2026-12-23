# SPDX-License-Identifier: Apache-2.0
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.auth.dependency import get_current_user
from app.configs import repository as configs_repo
from app.configs.schemas import BuilderConfig
from app.db import get_session, init_db, make_engine, make_session_factory
from app.export import repository as export_repo
from app.ingestion.routes import get_s3_client
from app.items import repository as items_repo
from app.reports import repository as reports_repo
from app.reports.routes import get_exports_bucket, router
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user


class _FakeS3:
    def generate_presigned_url(self, *a, **kw):
        return "https://s3.test/presigned"


def _make_app_and_session(core_db):
    engine = make_engine(core_db)
    init_db(engine)
    Session = make_session_factory(engine)
    app = FastAPI()
    app.include_router(router)

    def _get_session():
        with Session() as s:
            yield s

    app.dependency_overrides[get_session] = _get_session
    app.dependency_overrides[get_s3_client] = lambda: _FakeS3()
    app.dependency_overrides[get_exports_bucket] = lambda: "geostudio-exports"
    return app, Session


def _seed(session):
    tenant = get_or_create_default_tenant(session)
    user = get_or_create_user(
        session,
        tenant_id=tenant.id,
        oidc_sub="a",
        username="alice",
        email=None,
        first_name="",
        last_name="",
    )
    app_item = items_repo.create_item(
        session,
        tenant_id=tenant.id,
        owner_id=user.id,
        resource_type="app",
        title="Dashboard",
    )
    report_item = items_repo.create_item(
        session,
        tenant_id=tenant.id,
        owner_id=user.id,
        resource_type="report",
        title="Weekly report",
    )
    config = BuilderConfig.model_validate(
        {
            "kind": "report",
            "report": {
                "bookmarkItemId": "bookmark-x",
                "refreshPolicy": {"enabled": True, "cron": "*/5 * * * *"},
                "channels": [{"kind": "webhook", "url": "https://example.test/hook"}],
            },
        }
    )
    configs_repo.create_config(session, config, item_id=report_item.id, tenant_id=tenant.id)
    job = export_repo.create_job(
        session, tenant_id=tenant.id, item_id=app_item.id, user_id=user.id, format="pdf"
    )
    export_repo.mark_done(session, job_id=job.id, result_key="renders/job-1.pdf")
    run = reports_repo.create_run(
        session, tenant_id=tenant.id, report_item_id=report_item.id, export_job_id=job.id
    )
    session.commit()
    return tenant, user, report_item.id, run.id


def test_get_report_runs_returns_run_with_resolved_status_and_url(core_db):
    app, Session = _make_app_and_session(core_db)
    with Session() as s:
        tenant, user, report_id, run_id = _seed(s)
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)

    response = client.get(f"/reports/{report_id}/runs")

    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    assert body[0]["id"] == run_id
    assert body[0]["status"] == "done"
    assert body[0]["resultUrl"] == "https://s3.test/presigned"


def test_get_report_runs_accepts_limit_and_offset(core_db):
    app, Session = _make_app_and_session(core_db)
    with Session() as s:
        tenant, user, report_id, _run_id = _seed(s)
        for _ in range(4):
            reports_repo.create_run(
                s, tenant_id=tenant.id, report_item_id=report_id, export_job_id=None
            )
        s.commit()
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)

    resp = client.get(f"/reports/{report_id}/runs?limit=2&offset=0")
    assert resp.status_code == 200
    assert len(resp.json()) == 2

    resp2 = client.get(f"/reports/{report_id}/runs?limit=2&offset=4")
    assert len(resp2.json()) == 1


def test_get_report_runs_404s_for_unreadable_report(core_db):
    app, Session = _make_app_and_session(core_db)
    with Session() as s:
        tenant, user, report_id, run_id = _seed(s)
        other = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="b",
            username="bob",
            email=None,
            first_name="",
            last_name="",
        )
    app.dependency_overrides[get_current_user] = lambda: other
    client = TestClient(app)

    response = client.get(f"/reports/{report_id}/runs")

    assert response.status_code == 404


def test_get_report_runs_reports_failed_trigger_run_as_error(core_db):
    # Revue finale SP-17b (I2) : un run sans export_job_id est un
    # déclenchement échoué (aucun rendu n'a jamais été mis en file). Il doit
    # remonter en "error" avec un message, pas provoquer une recherche de job
    # sur un id nul.
    app, Session = _make_app_and_session(core_db)
    with Session() as s:
        tenant, user, report_id, _ = _seed(s)
        reports_repo.create_run(
            s,
            tenant_id=tenant.id,
            report_item_id=report_id,
            export_job_id=None,
        )
        s.commit()
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)

    response = client.get(f"/reports/{report_id}/runs")

    assert response.status_code == 200
    body = response.json()
    failed = [row for row in body if row["resultUrl"] is None]
    assert len(failed) == 1
    assert failed[0]["status"] == "error"
    assert failed[0]["error"] == "déclenchement échoué (voir le journal d'audit)"


def _seed_xlsx_run(session, *, status: str, is_public: bool = False):
    """K04 : run d'un rapport XLSX adossé à un export de collection appartenant à bob."""
    from app.collections import repository as collections_repo
    from app.dataexport import repository as dataexport_repo

    tenant, alice, report_id, _run_id = _seed(session)
    bob = get_or_create_user(
        session,
        tenant_id=tenant.id,
        oidc_sub="b",
        username="bob",
        email=None,
        first_name="",
        last_name="",
    )
    col = collections_repo.create_collection(
        session,
        tenant_id=tenant.id,
        owner_id=bob.id,
        table_name="k04_private",
        title="Privée",
        description="",
        is_public=is_public,
        pk_column="id",
        geometry_column=None,
        geometry_type=None,
        srid=None,
    )
    job = dataexport_repo.create_job(
        session,
        tenant_id=tenant.id,
        collection_id=col.id,
        requested_by=bob.id,
        fmt="xlsx",
        masked=True,
    )
    dataexport_repo.mark_running(session, job.id)
    if status == "done":
        dataexport_repo.mark_done(session, job.id, result_key="k.xlsx", filename="Privée.xlsx")
    else:
        dataexport_repo.mark_failed(session, job.id, "boom")
    reports_repo.create_run(
        session,
        tenant_id=tenant.id,
        report_item_id=report_id,
        export_job_id=None,
        data_export_job_id=job.id,
    )
    session.commit()
    return alice, bob, report_id


@pytest.mark.parametrize("is_public", [False, True])
def test_xlsx_run_link_is_only_given_to_readers_of_the_collection(core_db, is_public):
    app, Session = _make_app_and_session(core_db)
    with Session() as s:
        alice, bob, report_id = _seed_xlsx_run(s, status="done", is_public=is_public)
    client = TestClient(app)

    app.dependency_overrides[get_current_user] = lambda: bob
    # bob ne lit pas le rapport (item privé d'alice) : 404 inchangé.
    assert client.get(f"/reports/{report_id}/runs").status_code == 404

    app.dependency_overrides[get_current_user] = lambda: alice
    runs = client.get(f"/reports/{report_id}/runs").json()
    assert sorted(r["status"] for r in runs) == ["done", "done"]
    links = [r["resultUrl"] for r in runs]
    # Collection de bob illisible par alice : pas de lien vers les données brutes du classeur.
    assert links.count(None) == (0 if is_public else 1)


def test_failed_xlsx_run_is_reported_as_error(core_db):
    app, Session = _make_app_and_session(core_db)
    with Session() as s:
        alice, _bob, report_id = _seed_xlsx_run(s, status="failed")
    app.dependency_overrides[get_current_user] = lambda: alice
    runs = TestClient(app).get(f"/reports/{report_id}/runs").json()
    assert sorted(r["status"] for r in runs) == ["done", "error"]
    assert next(r for r in runs if r["status"] == "error")["error"] == "boom"
