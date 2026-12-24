# SPDX-License-Identifier: Apache-2.0
from sqlalchemy import select

from app.appexport import repository as appexport_repo
from app.appexport.jobs import build_app_export_task
from app.collections.repository import create_collection
from app.configs import repository as configs_repo
from app.configs.schemas import BuilderConfig, DataSource, Layout, LayoutItem, Page
from app.db import init_db, make_engine, make_session_factory
from app.ingestion.importer import default_basemap_style
from app.items.repository import create_item
from app.job_errors import INTERNAL_ERROR_MESSAGE
from app.notifications import repository as notifications_repo
from app.notifications.models import Notification
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user


def _setup(
    core_db, monkeypatch, tmp_path, *, with_private_source=False, mode="static", widget="text"
):
    monkeypatch.setenv("CORE_APPEXPORT_ENABLED", "true")
    runtime_dir = tmp_path / "runtime"
    runtime_dir.mkdir()
    (runtime_dir / "index.export.html").write_text("<html></html>")
    monkeypatch.setenv("APPEXPORT_RUNTIME_DIR", str(runtime_dir))
    monkeypatch.setenv("S3_ENDPOINT_URL", "http://minio.test")
    monkeypatch.setenv("S3_ACCESS_KEY", "k")
    monkeypatch.setenv("S3_SECRET_KEY", "s")

    engine = make_engine(core_db)
    init_db(engine)
    Session = make_session_factory(engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        owner = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="a",
            username="alice",
            email=None,
            first_name="",
            last_name="",
            bootstrap_admin=False,
        )
        data_sources = []
        if with_private_source:
            col = create_collection(
                s,
                tenant_id=tenant.id,
                owner_id=owner.id,
                table_name="t_priv",
                title="Priv",
                description="",
                is_public=False,
                pk_column="id",
                geometry_column="geom",
                geometry_type="point",
                srid=4326,
            )
            data_sources = [
                DataSource(id="s1", type="features", service="core", layer=col.id, query={})
            ]
        item = create_item(
            s, tenant_id=tenant.id, owner_id=owner.id, resource_type="app", title="App"
        )
        config = BuilderConfig(
            kind="app",
            dataSources=data_sources,
            layout=Layout(type="grid", items=[]),
            pages=[
                Page(
                    id="p1",
                    name="P1",
                    layout=Layout(
                        type="grid",
                        items=[LayoutItem(id="w1", widget=widget, x=0, y=0, w=4, h=2)],
                    ),
                )
            ],
        )
        configs_repo.create_config(s, config, item.id, tenant_id=tenant.id)
        job = appexport_repo.create_job(
            s, tenant_id=tenant.id, item_id=item.id, user_id=owner.id, mode=mode
        )
        s.commit()
    return Session, tenant.id, job.id


def _zipf(data: bytes = b"zip"):
    import tempfile

    f = tempfile.SpooledTemporaryFile()
    f.write(data)
    f.seek(0)
    return f


def _fake_s3():
    class _Fake:
        def create_bucket(self, Bucket):  # noqa: N803
            pass

        def put_bucket_cors(self, Bucket, CORSConfiguration):  # noqa: N803
            pass

        def upload_fileobj(self, fileobj, bucket, key, ExtraArgs=None):  # noqa: N803
            fileobj.read()

    return _Fake()


def test_job_disabled_flag_marks_error(core_db, monkeypatch, tmp_path):
    Session, tenant_id, job_id = _setup(core_db, monkeypatch, tmp_path)
    monkeypatch.setenv("CORE_APPEXPORT_ENABLED", "false")
    monkeypatch.setattr("app.appexport.jobs._session_factory", lambda: Session)
    build_app_export_task(job_id=job_id, tenant_id=tenant_id)
    with Session() as s:
        job = appexport_repo.get_job(s, tenant_id=tenant_id, job_id=job_id)
    assert job.status == "error"
    assert "disabled" in job.error


def test_job_succeeds_and_marks_done(core_db, monkeypatch, tmp_path):
    Session, tenant_id, job_id = _setup(core_db, monkeypatch, tmp_path)
    monkeypatch.setattr("app.appexport.jobs._session_factory", lambda: Session)
    monkeypatch.setattr("app.appexport.jobs.s3_client_from_env", _fake_s3)
    build_app_export_task(job_id=job_id, tenant_id=tenant_id)
    with Session() as s:
        job = appexport_repo.get_job(s, tenant_id=tenant_id, job_id=job_id)
    assert job.status == "done"
    assert job.result_key == f"appexports/{job_id}.zip"
    # SP-58 Tâche 2 (GAP-73) : la taille du bundle zip écrit sur S3 doit
    # être tracée (bucket geostudio-appexports non préfixé par tenant_id).
    assert job.byte_size is not None
    assert job.byte_size > 0


def test_job_guard_rejection_marks_error(core_db, monkeypatch, tmp_path):
    Session, tenant_id, job_id = _setup(core_db, monkeypatch, tmp_path, with_private_source=True)
    monkeypatch.setattr("app.appexport.jobs._session_factory", lambda: Session)
    monkeypatch.setattr("app.appexport.jobs.s3_client_from_env", _fake_s3)
    build_app_export_task(job_id=job_id, tenant_id=tenant_id)
    with Session() as s:
        job = appexport_repo.get_job(s, tenant_id=tenant_id, job_id=job_id)
    assert job.status == "error"
    assert "publique" in job.error


def test_truncation_warning_is_stored_on_a_done_job(core_db, monkeypatch, tmp_path):
    # j10b-005 : un job « done » porte l'avertissement de troncature dans `error`.
    Session, tenant_id, job_id = _setup(core_db, monkeypatch, tmp_path)
    monkeypatch.setattr("app.appexport.jobs._session_factory", lambda: Session)
    monkeypatch.setattr("app.appexport.jobs.s3_client_from_env", _fake_s3)
    monkeypatch.setattr(
        "app.appexport.jobs._build_zip", lambda *a, **k: (_zipf(), ["source 's1' tronquée"])
    )
    build_app_export_task(job_id=job_id, tenant_id=tenant_id)
    with Session() as s:
        job = appexport_repo.get_job(s, tenant_id=tenant_id, job_id=job_id)
        notif = s.execute(select(Notification)).scalars().one()
    assert job.status == "done"
    assert job.error == "source 's1' tronquée"
    assert notif.error_message == "source 's1' tronquée"


def test_connected_job_skips_freezing_and_embeds_core_base_url(core_db, monkeypatch, tmp_path):
    Session, tenant_id, job_id = _setup(core_db, monkeypatch, tmp_path, mode="connected")
    monkeypatch.setenv("CORE_BASE_URL", "https://core.example.org")
    monkeypatch.setattr("app.appexport.jobs._session_factory", lambda: Session)

    captured: dict = {}
    real_build_bundle_zip = __import__(
        "app.appexport.jobs", fromlist=["build_bundle_zip"]
    ).build_bundle_zip

    def spy_build_bundle_zip(config, **kwargs):
        captured["connection"] = kwargs.get("connection")
        captured["config"] = config
        return real_build_bundle_zip(config, **kwargs)

    monkeypatch.setattr("app.appexport.jobs.build_bundle_zip", spy_build_bundle_zip)
    monkeypatch.setattr("app.appexport.jobs.s3_client_from_env", _fake_s3)

    build_app_export_task(job_id=job_id, tenant_id=tenant_id)

    with Session() as s:
        job = appexport_repo.get_job(s, tenant_id=tenant_id, job_id=job_id)
    assert job.status == "done"
    assert captured["connection"] == {"coreUrl": "https://core.example.org"}


def test_sovereign_export_freezes_the_blank_basemap_on_map_widgets(core_db, monkeypatch, tmp_path):
    """REV-369 : instance souveraine, widget carte sans fond -> le bundle porte le fond vierge
    (le shell exporté ne lit pas /instance et retomberait sinon sur le fond IGN)."""
    Session, tenant_id, job_id = _setup(core_db, monkeypatch, tmp_path, widget="map")
    monkeypatch.setenv("CORE_EXTERNAL_BASEMAPS_ENABLED", "false")
    monkeypatch.setattr("app.appexport.jobs._session_factory", lambda: Session)
    monkeypatch.setattr("app.appexport.jobs.s3_client_from_env", _fake_s3)
    captured: dict = {}
    jobs_mod = __import__("app.appexport.jobs", fromlist=["build_bundle_zip"])
    real_build_bundle_zip = jobs_mod.build_bundle_zip

    def spy_build_bundle_zip(config, **kwargs):
        captured["config"] = config
        return real_build_bundle_zip(config, **kwargs)

    monkeypatch.setattr("app.appexport.jobs.build_bundle_zip", spy_build_bundle_zip)
    build_app_export_task(job_id=job_id, tenant_id=tenant_id)
    with Session() as s:
        assert appexport_repo.get_job(s, tenant_id=tenant_id, job_id=job_id).status == "done"
    widget = captured["config"].pages[0].layout.items[0]
    assert widget.props["basemapStyle"] == "/basemaps/blank.json"


def test_connected_job_with_private_source_marks_error(core_db, monkeypatch, tmp_path):
    Session, tenant_id, job_id = _setup(
        core_db, monkeypatch, tmp_path, with_private_source=True, mode="connected"
    )
    monkeypatch.setattr("app.appexport.jobs._session_factory", lambda: Session)
    monkeypatch.setattr("app.appexport.jobs.s3_client_from_env", _fake_s3)
    build_app_export_task(job_id=job_id, tenant_id=tenant_id)
    with Session() as s:
        job = appexport_repo.get_job(s, tenant_id=tenant_id, job_id=job_id)
    assert job.status == "error"
    assert "publique" in job.error


def test_standalone_job_with_no_data_sources_succeeds(core_db, monkeypatch, tmp_path):
    Session, tenant_id, job_id = _setup(core_db, monkeypatch, tmp_path, mode="standalone")
    monkeypatch.setattr("app.appexport.jobs._session_factory", lambda: Session)
    monkeypatch.setattr("app.appexport.jobs.s3_client_from_env", _fake_s3)
    build_app_export_task(job_id=job_id, tenant_id=tenant_id)
    with Session() as s:
        job = appexport_repo.get_job(s, tenant_id=tenant_id, job_id=job_id)
    assert job.status == "done"
    assert job.result_key == f"appexports/{job_id}.zip"


def test_standalone_job_with_private_source_marks_error(core_db, monkeypatch, tmp_path):
    Session, tenant_id, job_id = _setup(
        core_db, monkeypatch, tmp_path, with_private_source=True, mode="standalone"
    )
    monkeypatch.setattr("app.appexport.jobs._session_factory", lambda: Session)
    monkeypatch.setattr("app.appexport.jobs.s3_client_from_env", _fake_s3)
    build_app_export_task(job_id=job_id, tenant_id=tenant_id)
    with Session() as s:
        job = appexport_repo.get_job(s, tenant_id=tenant_id, job_id=job_id)
    assert job.status == "error"
    assert "publique" in job.error


def test_success_writes_a_notification_for_the_requester(core_db, monkeypatch, tmp_path):
    Session, tenant_id, job_id = _setup(core_db, monkeypatch, tmp_path)
    monkeypatch.setattr("app.appexport.jobs._session_factory", lambda: Session)
    monkeypatch.setattr("app.appexport.jobs.s3_client_from_env", _fake_s3)

    build_app_export_task(job_id=job_id, tenant_id=tenant_id)

    with Session() as s:
        job = appexport_repo.get_job(s, tenant_id=tenant_id, job_id=job_id)
        notification = s.scalar(select(Notification).where(Notification.tenant_id == tenant_id))
    assert job.status == "done"
    assert notification is not None
    assert notification.recipient_user_id == job.user_id
    assert notification.kind == "appexport"
    assert notification.status == "success"
    assert notification.item_resource_type == "app"
    assert notification.item_title == "App"


def test_disabled_flag_writes_no_notification(core_db, monkeypatch, tmp_path):
    """L'export est marqué "error" AVANT le chargement du job (item_id/user_id
    jamais lus) — cf. spec §4, même limite documentée que sur export/jobs.py."""
    Session, tenant_id, job_id = _setup(core_db, monkeypatch, tmp_path)
    monkeypatch.setenv("CORE_APPEXPORT_ENABLED", "false")
    monkeypatch.setattr("app.appexport.jobs._session_factory", lambda: Session)

    build_app_export_task(job_id=job_id, tenant_id=tenant_id)

    with Session() as s:
        notification = s.scalar(select(Notification).where(Notification.tenant_id == tenant_id))
    assert notification is None


def test_notification_write_failure_does_not_affect_job_status(core_db, monkeypatch, tmp_path):
    """I2 (revue finale SP-39) : une erreur dans l'écriture de la
    notification ne doit jamais affecter le statut du job lui-même. Boom
    réel (viole une contrainte NOT NULL, SAWarning-as-error sous pytest ou
    IntegrityError hors pytest) plutôt qu'une exception Python qui ne
    toucherait jamais la session — cf. test_report_jobs.py pour la même
    falsification."""
    Session, tenant_id, job_id = _setup(core_db, monkeypatch, tmp_path)
    monkeypatch.setattr("app.appexport.jobs._session_factory", lambda: Session)
    monkeypatch.setattr("app.appexport.jobs.s3_client_from_env", _fake_s3)

    with Session() as s:
        user_id = appexport_repo.get_job(s, tenant_id=tenant_id, job_id=job_id).user_id

    def _boom(session, **kwargs):
        session.add(
            Notification(
                tenant_id=tenant_id,
                recipient_user_id=user_id,
                kind="x",
                status="failure",
                item_title="x",
            )
        )
        session.flush()

    monkeypatch.setattr(notifications_repo, "create_notification", _boom)

    build_app_export_task(job_id=job_id, tenant_id=tenant_id)

    with Session() as s:
        job = appexport_repo.get_job(s, tenant_id=tenant_id, job_id=job_id)
        notification = s.scalar(select(Notification).where(Notification.tenant_id == tenant_id))
    assert job.status == "done"
    assert notification is None


def test_job_handles_get_job_failure_gracefully(core_db, monkeypatch, tmp_path):
    # GAP-56.1 (SP-49) : get_job/mark_running étaient hors du bloc try — une
    # exception ici remontait non gérée (pas de mark_error, pas de
    # notification). Falsifié en session (avant correction, ce test échouait
    # avec la RuntimeError non capturée plutôt que de constater
    # job.status == "error").
    Session, tenant_id, job_id = _setup(core_db, monkeypatch, tmp_path)
    monkeypatch.setattr("app.appexport.jobs._session_factory", lambda: Session)
    monkeypatch.setattr("app.appexport.jobs.s3_client_from_env", _fake_s3)

    original_get_job = appexport_repo.get_job
    calls = {"n": 0}

    def _boom(session, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("db down")
        return original_get_job(session, **kwargs)

    monkeypatch.setattr(appexport_repo, "get_job", _boom)

    build_app_export_task(job_id=job_id, tenant_id=tenant_id)

    with Session() as s:
        job = appexport_repo.get_job(s, tenant_id=tenant_id, job_id=job_id)
    assert job.status == "error"
    assert job.error == INTERNAL_ERROR_MESSAGE


def test_sweep_reclaims_a_stuck_job(core_db, monkeypatch, tmp_path):
    # GAP-56.2 (SP-49) : appexport_repo.reclaim_stuck_jobs existait déjà
    # (testée directement dans test_appexport_repository.py) mais n'était
    # appelée par aucune tâche périodique — un job "running" restait bloqué
    # pour toujours (export-worker/process tué en cours de zip). Symétrique
    # au reclaim d'export (câblé via le sweep de rapports) : pas de
    # notification prévue par le contrat existant de reclaim_stuck_jobs,
    # donc rester symétrique par défaut est le choix le moins risqué.
    from datetime import UTC, datetime, timedelta

    from app.appexport.jobs import sweep_appexport_jobs_task
    from app.appexport.models import AppExportJob

    Session, tenant_id, job_id = _setup(core_db, monkeypatch, tmp_path)
    monkeypatch.setattr("app.appexport.jobs._session_factory", lambda: Session)

    with Session() as s:
        appexport_repo.mark_running(s, job_id=job_id)
        row = s.get(AppExportJob, job_id)
        row.started_at = datetime.now(UTC) - timedelta(minutes=90)
        s.commit()

    sweep_appexport_jobs_task(timestamp=0)

    with Session() as s:
        job = appexport_repo.get_job(s, tenant_id=tenant_id, job_id=job_id)
    assert job.status == "error"


def _backdate_running(Session, job_id, *, minutes):
    from datetime import UTC, datetime, timedelta

    from app.appexport.models import AppExportJob

    with Session() as s:
        appexport_repo.mark_running(s, job_id=job_id)
        s.get(AppExportJob, job_id).started_at = datetime.now(UTC) - timedelta(minutes=minutes)
        s.commit()


def test_sweep_notifies_the_owner_of_a_reclaimed_job(core_db, monkeypatch, tmp_path):
    """REV-323 B : un export abandonné (worker tué) est notifié, pas silencieux."""
    from app.appexport.jobs import sweep_appexport_jobs_task

    Session, tenant_id, job_id = _setup(core_db, monkeypatch, tmp_path)
    monkeypatch.setattr("app.appexport.jobs._session_factory", lambda: Session)
    _backdate_running(Session, job_id, minutes=90)
    sweep_appexport_jobs_task(timestamp=0)
    with Session() as s:
        notif = s.scalar(select(Notification).where(Notification.tenant_id == tenant_id))
    assert notif is not None and notif.status == "failure"
    assert "timed out" in (notif.error_message or "")


def test_reclaim_threshold_is_configurable(core_db, monkeypatch, tmp_path):
    """REV-323 B : plus de 60 min en dur."""
    from app.appexport.jobs import sweep_appexport_jobs_task

    Session, tenant_id, job_id = _setup(core_db, monkeypatch, tmp_path)
    monkeypatch.setattr("app.appexport.jobs._session_factory", lambda: Session)
    _backdate_running(Session, job_id, minutes=30)
    sweep_appexport_jobs_task(timestamp=0)
    with Session() as s:
        assert appexport_repo.get_job(s, tenant_id=tenant_id, job_id=job_id).status == "running"
    monkeypatch.setenv("CORE_EXPORT_RUNNING_TIMEOUT_MINUTES", "10")
    sweep_appexport_jobs_task(timestamp=0)
    with Session() as s:
        assert appexport_repo.get_job(s, tenant_id=tenant_id, job_id=job_id).status == "error"


def test_job_reclaimed_during_upload_deletes_the_object_and_does_not_notify_success(
    core_db, monkeypatch, tmp_path
):
    """REV-323 B : mark_done refusé (job déjà repris en erreur) => pas d'objet
    orphelin, pas de notification de succès mensongère."""
    from app.appexport.models import AppExportJob

    Session, tenant_id, job_id = _setup(core_db, monkeypatch, tmp_path)
    monkeypatch.setattr("app.appexport.jobs._session_factory", lambda: Session)
    deleted = []

    class _Racing(_fake_s3().__class__):
        def upload_fileobj(self, *args, **kwargs):
            with Session() as s:  # le balayage reprend le job pendant l'envoi
                s.get(AppExportJob, job_id).status = "error"
                s.commit()

        def delete_object(self, **kwargs):
            deleted.append(kwargs["Key"])

    monkeypatch.setattr("app.appexport.jobs.s3_client_from_env", lambda: _Racing())
    build_app_export_task(job_id=job_id, tenant_id=tenant_id)
    assert deleted == [f"appexports/{job_id}.zip"]
    with Session() as s:
        assert appexport_repo.get_job(s, tenant_id=tenant_id, job_id=job_id).status == "error"
        assert s.scalar(select(Notification)) is None


def test_sweep_leaves_recent_running_jobs_alone(core_db, monkeypatch, tmp_path):
    from app.appexport.jobs import sweep_appexport_jobs_task

    Session, tenant_id, job_id = _setup(core_db, monkeypatch, tmp_path)
    monkeypatch.setattr("app.appexport.jobs._session_factory", lambda: Session)

    with Session() as s:
        appexport_repo.mark_running(s, job_id=job_id)  # started_at = maintenant
        s.commit()

    sweep_appexport_jobs_task(timestamp=0)

    with Session() as s:
        job = appexport_repo.get_job(s, tenant_id=tenant_id, job_id=job_id)
    assert job.status == "running"


def test_dataset_bound_source_is_resolved_before_building_the_zip(core_db, monkeypatch, tmp_path):
    # AUD-003 : le gel/snapshot/bundle reçoivent la config résolue (layer = collection).
    Session, tenant_id, job_id = _setup(core_db, monkeypatch, tmp_path)
    monkeypatch.setattr("app.appexport.jobs._session_factory", lambda: Session)
    monkeypatch.setattr("app.appexport.jobs.s3_client_from_env", _fake_s3)
    seen = {}

    def _fake_build(session, *, tenant_id, mode, config):
        seen["sources"] = config.dataSources
        return _zipf(), []

    monkeypatch.setattr("app.appexport.jobs._build_zip", _fake_build)
    with Session() as s:
        job = appexport_repo.get_job(s, tenant_id=tenant_id, job_id=job_id)
        item_id, owner_id = job.item_id, job.user_id
        col = create_collection(
            s,
            tenant_id=tenant_id,
            owner_id=owner_id,
            table_name="t_pub",
            title="Pub",
            description="",
            is_public=True,
            pk_column="id",
            geometry_column="geom",
            geometry_type="point",
            srid=4326,
        )
        ds_item = create_item(
            s, tenant_id=tenant_id, owner_id=owner_id, resource_type="dataset", title="D"
        )
        configs_repo.create_config(
            s,
            BuilderConfig.model_validate(
                {"kind": "dataset", "dataset": {"source": "collection", "collectionId": col.id}}
            ),
            ds_item.id,
            tenant_id=tenant_id,
        )
        current = configs_repo.get_config_by_item(s, item_id)
        new_cfg = current.config.model_copy(
            update={
                "dataSources": [
                    DataSource(
                        id="s1",
                        type="features",
                        service="core",
                        layer="",
                        datasetId=ds_item.id,
                        query={},
                    )
                ]
            }
        )
        configs_repo.update_config(s, current.id, new_cfg, tenant_id=tenant_id)
        s.commit()
        col_id = col.id
    build_app_export_task(job_id=job_id, tenant_id=tenant_id)
    with Session() as s:
        job = appexport_repo.get_job(s, tenant_id=tenant_id, job_id=job_id)
    assert job.status == "done", job.error
    assert seen["sources"][0].layer == col_id
    assert seen["sources"][0].datasetId is None


def test_map_item_references_are_inlined_for_every_export_mode(core_db, monkeypatch, tmp_path):
    # D13 : le bundle ne dépend d'aucun item carte ; une carte que le demandeur ne peut pas
    # lire n'est jamais embarquée (la référence est retirée, rien n'est inliné).
    Session, tenant_id, job_id = _setup(core_db, monkeypatch, tmp_path, mode="standalone")
    monkeypatch.setattr("app.appexport.jobs._session_factory", lambda: Session)
    monkeypatch.setattr("app.appexport.jobs.s3_client_from_env", _fake_s3)
    seen = {}

    def _fake_build(session, *, tenant_id, mode, config):
        seen["props"] = [i.props for i in config.pages[0].layout.items]
        return _zipf(), []

    monkeypatch.setattr("app.appexport.jobs._build_zip", _fake_build)
    map_body = {
        "kind": "map",
        "map": {
            "basemap": {"style": "s.json"},
            "view": {"center": [1.0, 2.0], "zoom": 7},
            "layers": [{"id": "l", "title": "t", "kind": "vector", "collectionId": "c"}],
        },
    }
    with Session() as s:
        job = appexport_repo.get_job(s, tenant_id=tenant_id, job_id=job_id)
        item_id, owner_id = job.item_id, job.user_id
        stranger = get_or_create_user(
            s,
            tenant_id=tenant_id,
            oidc_sub="z",
            username="zoe",
            email=None,
            first_name="",
            last_name="",
        )
        maps = {}
        for name, map_owner in (("own", owner_id), ("hidden", stranger.id)):
            m = create_item(
                s, tenant_id=tenant_id, owner_id=map_owner, resource_type="map", title=name
            )
            configs_repo.create_config(
                s, BuilderConfig.model_validate(map_body), m.id, tenant_id=tenant_id
            )
            maps[name] = m.id
        current = configs_repo.get_config_by_item(s, item_id)
        page = current.config.pages[0]
        items = [
            LayoutItem(id=f"m-{n}", widget="map", x=0, y=0, w=4, h=4, props={"mapItemId": i})
            for n, i in maps.items()
        ]
        new_cfg = current.config.model_copy(
            update={"pages": [page.model_copy(update={"layout": Layout(type="grid", items=items)})]}
        )
        configs_repo.update_config(s, current.id, new_cfg, tenant_id=tenant_id)
        s.commit()
    build_app_export_task(job_id=job_id, tenant_id=tenant_id)
    with Session() as s:
        job = appexport_repo.get_job(s, tenant_id=tenant_id, job_id=job_id)
    assert job.status == "done", job.error
    own, hidden = seen["props"]
    assert "mapItemId" not in own and own["basemapStyle"] == "s.json"
    assert own["layers"][0]["collectionId"] == "c"
    # Carte illisible : rien n'est embarqué ; seul le fond par défaut de l'instance est figé
    # (REV-369), jamais celui de la carte cachée.
    assert hidden == {"basemapStyle": default_basemap_style()}


def test_oversized_zip_marks_error_and_closes_temp_file(core_db, monkeypatch, tmp_path):
    Session, tenant_id, job_id = _setup(core_db, monkeypatch, tmp_path)
    monkeypatch.setattr("app.appexport.jobs._session_factory", lambda: Session)
    monkeypatch.setenv("CORE_APPEXPORT_MAX_BYTES", "2")
    from app.settings import get_settings

    get_settings.cache_clear()
    uploaded = []
    made = []

    class _S3(_fake_s3().__class__):
        def upload_fileobj(self, *a, **k):
            uploaded.append(1)

    def _build(*a, **k):
        made.append(_zipf(b"abc"))
        return made[0], []

    monkeypatch.setattr("app.appexport.jobs.s3_client_from_env", lambda: _S3())
    monkeypatch.setattr("app.appexport.jobs._build_zip", _build)
    try:
        build_app_export_task(job_id=job_id, tenant_id=tenant_id)
    finally:
        get_settings.cache_clear()
    with Session() as s:
        job = appexport_repo.get_job(s, tenant_id=tenant_id, job_id=job_id)
    assert job.status == "error"
    assert "CORE_APPEXPORT_MAX_BYTES" in job.error
    assert not uploaded
    assert made[0].closed


def test_temp_file_closed_after_successful_upload(core_db, monkeypatch, tmp_path):
    Session, tenant_id, job_id = _setup(core_db, monkeypatch, tmp_path)
    monkeypatch.setattr("app.appexport.jobs._session_factory", lambda: Session)
    monkeypatch.setattr("app.appexport.jobs.s3_client_from_env", _fake_s3)
    made = []

    def _build(*a, **k):
        made.append(_zipf())
        return made[0], []

    monkeypatch.setattr("app.appexport.jobs._build_zip", _build)
    build_app_export_task(job_id=job_id, tenant_id=tenant_id)
    with Session() as s:
        job = appexport_repo.get_job(s, tenant_id=tenant_id, job_id=job_id)
    assert job.status == "done" and job.byte_size == 3
    assert made[0].closed
