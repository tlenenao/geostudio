# SPDX-License-Identifier: Apache-2.0
import pytest
from fastapi import HTTPException

from app.configs.report_validation import validate_report_payload
from app.configs.schemas import BuilderConfig
from app.db import init_db, make_engine, make_session_factory
from app.items import repository as items_repo
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user


def _make_session(core_db):
    engine = make_engine(core_db)
    init_db(engine)
    return make_session_factory(engine)


def _report_config(bookmark_item_id: str) -> BuilderConfig:
    return BuilderConfig.model_validate(
        {
            "kind": "report",
            "report": {
                "bookmarkItemId": bookmark_item_id,
                "refreshPolicy": {"enabled": True, "cron": "0 8 * * MON"},
                "channels": [{"kind": "webhook", "url": "https://example.test/hook"}],
            },
        }
    )


def test_ignores_non_report_kind(core_db):
    Session = _make_session(core_db)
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
        config = BuilderConfig.model_validate(
            {
                "kind": "map",
                "map": {
                    "basemap": {"style": "mapbox://styles/mapbox/streets-v12"},
                    "view": {"center": [0, 0], "zoom": 1},
                },
            }
        )
        validate_report_payload(s, config, user=user)  # no raise


def test_rejects_unreadable_bookmark(core_db):
    Session = _make_session(core_db)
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
        config = _report_config("does-not-exist")
        with pytest.raises(HTTPException) as exc:
            validate_report_payload(s, config, user=user)
        assert exc.value.status_code == 422


def test_rejects_bookmark_item_id_pointing_at_non_bookmark(core_db):
    Session = _make_session(core_db)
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
        item = items_repo.create_item(
            s,
            tenant_id=tenant.id,
            owner_id=user.id,
            resource_type="dataset",
            title="Not a bookmark",
        )
        s.commit()
        config = _report_config(item.id)
        with pytest.raises(HTTPException) as exc:
            validate_report_payload(s, config, user=user)
        assert exc.value.status_code == 422


def test_accepts_readable_bookmark(core_db):
    Session = _make_session(core_db)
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
        item = items_repo.create_item(
            s,
            tenant_id=tenant.id,
            owner_id=user.id,
            resource_type="bookmark",
            title="A view",
        )
        s.commit()
        config = _report_config(item.id)
        validate_report_payload(s, config, user=user)  # no raise


def test_rejects_bookmark_whose_target_app_the_editor_cannot_read(core_db):
    # c01-014 : bookmark lisible (public), app cible privée d'un autre utilisateur.
    from app.configs import repository as configs_repo

    Session = _make_session(core_db)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        users = {
            name: get_or_create_user(
                s,
                tenant_id=tenant.id,
                oidc_sub=name,
                username=name,
                email=None,
                first_name="",
                last_name="",
            )
            for name in ("alice", "bob")
        }
        app_item = items_repo.create_item(
            s, tenant_id=tenant.id, owner_id=users["bob"].id, resource_type="app", title="Secret"
        )
        bookmark = items_repo.create_item(
            s, tenant_id=tenant.id, owner_id=users["bob"].id, resource_type="bookmark", title="V"
        )
        configs_repo.create_config(
            s,
            BuilderConfig.model_validate(
                {
                    "kind": "bookmark",
                    "bookmark": {
                        "appId": app_item.id,
                        "pageId": "p",
                        "timeRange": None,
                        "extent": None,
                        "crossFilter": {},
                    },
                }
            ),
            item_id=bookmark.id,
            tenant_id=tenant.id,
        )
        items_repo.set_is_public(s, tenant_id=tenant.id, item_id=bookmark.id, is_public=True)
        s.commit()
        config = _report_config(bookmark.id)
        validate_report_payload(s, config, user=users["bob"])  # le propriétaire passe
        with pytest.raises(HTTPException) as exc:
            validate_report_payload(s, config, user=users["alice"])
        assert exc.value.status_code == 422
        assert "target app not readable" in exc.value.detail


# --- Garde de capacité export sur POST/PUT /configs (revue finale SP-17b, I3) ---
# Sur une instance sans capacité export (défaut), un ReportSchedule pouvait
# être créé mais son rendu restait "pending" à jamais : rien ne dépile la file
# `export`, et export_repo.reclaim_stuck_jobs ne récupère que les "running".
# Jumeau de _require_etl_enabled_for_pipeline (kind="pipeline"/CORE_ETL_ENABLED).


def _client_and_tenant(core_db, monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    from app.main import create_app

    db_url = core_db
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("CORE_AUTH_MODE", "mock")
    app = create_app()
    engine = make_engine(db_url)
    init_db(engine)
    Session = make_session_factory(engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        user = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="mock-sub",
            username="mockuser",
            email=None,
            first_name="Mock",
            last_name="User",
        )
        bookmark = items_repo.create_item(
            s,
            tenant_id=tenant.id,
            owner_id=user.id,
            resource_type="bookmark",
            title="A view",
        )
        app_item = items_repo.create_item(
            s,
            tenant_id=tenant.id,
            owner_id=user.id,
            resource_type="app",
            title="Dashboard",
        )
        from app.configs import repository as configs_repo

        configs_repo.create_config(
            s,
            BuilderConfig.model_validate(
                {
                    "kind": "bookmark",
                    "bookmark": {
                        "appId": app_item.id,
                        "pageId": "page-1",
                        "timeRange": None,
                        "extent": None,
                        "crossFilter": {},
                    },
                }
            ),
            item_id=bookmark.id,
            tenant_id=tenant.id,
        )
        s.commit()
        bookmark_id = bookmark.id
    client = TestClient(app)
    client.headers["Authorization"] = "Bearer mock:alice"
    return client, bookmark_id


def _report_body(bookmark_item_id: str) -> dict:
    return {
        "title": "Weekly report",
        "config": {
            "kind": "report",
            "report": {
                "bookmarkItemId": bookmark_item_id,
                "refreshPolicy": {"enabled": True, "cron": "0 8 * * MON"},
                "channels": [{"kind": "webhook", "url": "https://example.test/hook"}],
            },
        },
    }


def test_create_report_is_rejected_when_export_capability_is_disabled(
    core_db, monkeypatch, tmp_path
):
    monkeypatch.setenv("CORE_EXPORT_ENABLED", "false")
    client, bookmark_id = _client_and_tenant(core_db, monkeypatch, tmp_path)

    resp = client.post("/v1/configs", json=_report_body(bookmark_id))

    assert resp.status_code == 403
    assert resp.json()["detail"] == "Export capability disabled on this instance"


def test_create_report_is_accepted_when_export_capability_is_enabled(
    core_db, monkeypatch, tmp_path
):
    monkeypatch.setenv("CORE_EXPORT_ENABLED", "true")
    client, bookmark_id = _client_and_tenant(core_db, monkeypatch, tmp_path)

    resp = client.post("/v1/configs", json=_report_body(bookmark_id))

    assert resp.status_code == 201


def test_update_report_is_rejected_when_export_capability_is_disabled(
    core_db, monkeypatch, tmp_path
):
    monkeypatch.setenv("CORE_EXPORT_ENABLED", "true")
    client, bookmark_id = _client_and_tenant(core_db, monkeypatch, tmp_path)
    created = client.post("/v1/configs", json=_report_body(bookmark_id))
    assert created.status_code == 201
    config_id = created.json()["id"]

    monkeypatch.setenv("CORE_EXPORT_ENABLED", "false")
    resp = client.put(f"/v1/configs/{config_id}", json=_report_body(bookmark_id)["config"])

    assert resp.status_code == 403
    assert resp.json()["detail"] == "Export capability disabled on this instance"


def test_rejects_a_six_field_cron_on_write_only():
    # REV-275 : jumelle de P18.08 (écriture seulement, le modèle relu reste valide)
    config = _report_config("b1")
    config.report.refreshPolicy.cron = "0 0 8 * * MON"
    with pytest.raises(HTTPException) as exc:
        validate_report_payload(None, config, user=None)  # type: ignore[arg-type]
    assert exc.value.status_code == 422 and "5 fields" in str(exc.value.detail)


def test_xlsx_report_requires_an_editor_who_can_read_the_collection(core_db):
    # K04 : le classeur part chez les destinataires choisis par qui édite le rapport ; il doit
    # lui-même lire la collection (jumelle de c01-014 pour l'app cible d'un rendu).
    import app.collections.dataset_validation  # noqa: F401  (enregistre la vérification)
    from app.collections import repository as collections_repo

    Session = _make_session(core_db)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        alice, bob = (
            get_or_create_user(
                s,
                tenant_id=tenant.id,
                oidc_sub=name,
                username=name,
                email=None,
                first_name="",
                last_name="",
            )
            for name in ("alice", "bob")
        )
        col = collections_repo.create_collection(
            s,
            tenant_id=tenant.id,
            owner_id=bob.id,
            table_name="k04_secret",
            title="Secret",
            description="",
            is_public=False,
            pk_column="id",
            geometry_column=None,
            geometry_type=None,
            srid=None,
        )
        s.commit()
        config = BuilderConfig.model_validate(
            {
                "kind": "report",
                "report": {
                    "format": "xlsx",
                    "collectionId": col.id,
                    "refreshPolicy": {"enabled": True, "cron": "0 8 * * MON"},
                    "channels": [{"kind": "webhook", "url": "https://example.test/hook"}],
                },
            }
        )
        validate_report_payload(s, config, user=bob)  # le propriétaire de la collection passe
        with pytest.raises(HTTPException) as exc:
            validate_report_payload(s, config, user=alice)
        assert exc.value.status_code == 422
        assert "collection not found" in exc.value.detail


def test_a_collection_exported_by_an_xlsx_report_is_reported_as_referenced(core_db):
    # K04 : supprimer la collection orphelinerait le rapport (même garde 409 que pour un dataset).
    from app.configs import repository as configs_repo

    Session = _make_session(core_db)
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
        report = items_repo.create_item(
            s, tenant_id=tenant.id, owner_id=user.id, resource_type="report", title="R"
        )
        config = BuilderConfig.model_validate(
            {
                "kind": "report",
                "report": {
                    "format": "xlsx",
                    "collectionId": "parcels",
                    "refreshPolicy": {"enabled": True, "cron": "0 8 * * MON"},
                    "channels": [{"kind": "webhook", "url": "https://example.test/hook"}],
                },
            }
        )
        configs_repo.create_config(s, config, item_id=report.id, tenant_id=tenant.id)
        s.commit()
        assert configs_repo.find_referencing_config_kinds(
            s, tenant_id=tenant.id, collection_id="parcels"
        ) == ["report"]
        assert (
            configs_repo.find_referencing_config_kinds(s, tenant_id=tenant.id, collection_id="x")
            == []
        )
