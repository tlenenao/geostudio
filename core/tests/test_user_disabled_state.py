# SPDX-License-Identifier: Apache-2.0
"""SEC-05 : un compte désactivé n'agit plus, par aucun canal (base PostGIS)."""

from datetime import UTC, datetime

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.alerts.notify import _owner_user
from app.apikeys import service as api_key_service
from app.auth.dependency import get_current_user
from app.auth.export_tokens import mint_export_token
from app.configs.guest_access import resolve_guest_scope
from app.db import init_db, make_engine, make_session_factory
from app.items.models import Item
from app.jobs.common import resolve_owner_user
from app.outbox.models import FileTrigger
from app.roles.repository import count_users_with_privileges, ensure_built_in_roles
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user
from app.webhooks import triggers
from app.webhooks.delivery import deliver_due
from tests.test_webhooks_outbox import KEY_B64, _event, _lister, _pipeline, _seed


@pytest.fixture()
def s(core_db):
    engine = make_engine(core_db)
    init_db(engine)
    with make_session_factory(engine)() as session:
        tenant = get_or_create_default_tenant(session)
        ensure_built_in_roles(session, tenant_id=tenant.id)
        session.tenant_id = tenant.id  # type: ignore[attr-defined]
        yield session
    engine.dispose()


def _user(s, sub: str, *, admin: bool = False):
    return get_or_create_user(
        s, tenant_id=s.tenant_id, oidc_sub=sub, username=sub, email=None,
        first_name="", last_name="", bootstrap_admin=admin,
    )  # fmt: skip


def _disable(user) -> None:
    user.disabled_at = datetime.now(UTC).replace(tzinfo=None)
    user.disabled_source = "admin"


def _get_request() -> Request:
    return Request({"type": "http", "method": "GET", "headers": []})


def test_is_active_reflects_both_erasure_and_disable(s):
    u = _user(s, "a")
    assert u.is_active
    _disable(u)
    assert not u.is_active


def test_oidc_and_mcp_login_of_a_disabled_account_is_refused(s):
    """REST (jeton OIDC) et MCP passent tous deux par get_or_create_user."""
    _disable(_user(s, "a"))
    s.flush()
    with pytest.raises(HTTPException) as exc:
        _user(s, "a")
    assert exc.value.status_code == 403 and "disabled" in exc.value.detail


def test_api_key_of_a_disabled_account_stops_authenticating(s):
    u = _user(s, "a")
    _, token = api_key_service.create_api_key(s, user=u, name="k", expires_in_days=30)
    assert api_key_service.authenticate(s, token=token, tenant_id=s.tenant_id) is not None
    _disable(u)
    s.flush()
    assert api_key_service.authenticate(s, token=token, tenant_id=s.tenant_id) is None


def test_api_key_of_a_disabled_creator_is_refused_by_get_current_user(s, monkeypatch):
    monkeypatch.delenv("CORE_AUTH_MODE", raising=False)
    u = _user(s, "a", admin=True)
    _, token = api_key_service.create_api_key(s, user=u, name="k", expires_in_days=30)
    s.commit()
    assert get_current_user(_get_request(), authorization=f"Bearer {token}", session=s).id == u.id
    _disable(u)
    s.commit()
    with pytest.raises(HTTPException) as exc:
        get_current_user(_get_request(), authorization=f"Bearer {token}", session=s)
    assert exc.value.status_code == 401


def test_export_token_of_a_disabled_account_is_refused(s, monkeypatch):
    monkeypatch.setenv("CORE_EXPORT_TOKEN_SECRET", "test-export-secret-padding-01234")
    monkeypatch.delenv("CORE_AUTH_MODE", raising=False)
    u = _user(s, "a")
    _disable(u)
    s.commit()
    token = mint_export_token(tenant_id=s.tenant_id, user_id=u.id, job_id="j", item_id="i1")
    with pytest.raises(HTTPException) as exc:
        get_current_user(_get_request(), authorization=f"Bearer {token}", session=s)
    assert exc.value.status_code == 401


def test_scheduled_work_of_a_disabled_owner_is_refused(s):
    u = _user(s, "a")
    s.add(Item(id="i1", tenant_id=s.tenant_id, owner_id=u.id, resource_type="report", title="R"))
    s.flush()
    assert resolve_owner_user(s, tenant_id=s.tenant_id, item_id="i1").id == u.id
    _disable(u)
    s.flush()
    with pytest.raises(LookupError):
        resolve_owner_user(s, tenant_id=s.tenant_id, item_id="i1")


def test_alert_notification_owner_of_a_disabled_account_is_none(s):
    u = _user(s, "a")
    s.add(Item(id="i1", tenant_id=s.tenant_id, owner_id=u.id, resource_type="alert", title="A"))
    s.flush()
    assert _owner_user(s, tenant_id=s.tenant_id, item_id="i1") is not None
    _disable(u)
    s.flush()
    assert _owner_user(s, tenant_id=s.tenant_id, item_id="i1") is None


def test_disabled_admins_do_not_count_for_anti_lockout(s):
    a = _user(s, "a", admin=True)
    _user(s, "b", admin=True)
    needed = ["admin.users.manage"]
    assert count_users_with_privileges(s, tenant_id=s.tenant_id, privileges=needed) == 2
    _disable(a)
    s.flush()
    assert count_users_with_privileges(s, tenant_id=s.tenant_id, privileges=needed) == 1


def test_share_link_dies_with_its_disabled_creator(s):
    from app.configs import repository as configs_repo
    from app.configs.schemas import BuilderConfig
    from app.items import repository as items_repo
    from app.sharing.share_links import ShareLinkTokenClaims

    u = _user(s, "a", admin=True)
    item = items_repo.create_item(
        s, tenant_id=s.tenant_id, owner_id=u.id, resource_type="app", title="A"
    )
    config = BuilderConfig.model_validate(
        {"kind": "app", "dataSources": [], "layout": {"type": "grid", "items": []}}
    )
    configs_repo.create_config(s, config, item.id, tenant_id=s.tenant_id)
    s.flush()
    claims = ShareLinkTokenClaims(tenant_id=s.tenant_id, item_id=item.id, share_link_id="l1")
    assert resolve_guest_scope(s, claims, created_by=u.id) is not None  # contrôle positif
    _disable(u)
    s.flush()
    assert resolve_guest_scope(s, claims, created_by=u.id) is None


def test_scheduled_harvest_skips_a_disabled_owner(s):
    from app.harvest import repository as harvest_repo

    u = _user(s, "a")
    harvest_repo.create_source(
        s, tenant_id=s.tenant_id, owner_id=u.id, type="stac", url="https://x.test/stac",
        mode="reference", enabled=True, interval_minutes=30,
    )  # fmt: skip
    s.flush()
    assert len(harvest_repo.list_due_sources(s)) == 1
    _disable(u)
    s.flush()
    assert harvest_repo.list_due_sources(s) == []


def test_disabled_flag_and_source_must_agree(s):
    from sqlalchemy.exc import IntegrityError

    u = _user(s, "a")
    u.disabled_source = "admin"  # sans disabled_at
    with pytest.raises(IntegrityError):
        s.flush()
    s.rollback()


def test_mcp_tools_without_their_own_actor_refuse_a_disabled_account(core_db, monkeypatch):
    """geocode n'appelle pas resolve_actor : la résolution unique du wrapper les couvre."""
    import asyncio
    from types import SimpleNamespace

    from mcp.server.fastmcp import FastMCP

    from app.mcp.tools import harness

    engine = make_engine(core_db)
    init_db(engine)
    factory = make_session_factory(engine)
    with factory() as session:
        tenant = get_or_create_default_tenant(session)
        ensure_built_in_roles(session, tenant_id=tenant.id)
        user = get_or_create_user(
            session, tenant_id=tenant.id, oidc_sub="mcp-a", username="mcp-a", email=None,
            first_name="", last_name="",
        )  # fmt: skip
        session.commit()
        user_id = user.id
    token = SimpleNamespace(subject="mcp-a", claims={}, scopes=[])
    monkeypatch.setattr(harness, "get_access_token", lambda: token)
    server = FastMCP("t")
    tools = harness.instrument(server, factory)

    @tools.tool()
    async def ping() -> str:
        return "pong"

    async def call():
        return await server.call_tool("ping", {})

    asyncio.run(call())  # contrôle positif : un compte actif passe
    with factory() as session:
        from app.users.models import User

        u = session.get(User, user_id)
        _disable(u)
        session.commit()
    with pytest.raises(Exception, match="disabled"):
        asyncio.run(call())
    engine.dispose()


@pytest.fixture()
def hooks_db(core_db, monkeypatch):
    monkeypatch.setenv("CORE_SECRETS_MASTER_KEY", KEY_B64)
    engine = make_engine(core_db)
    init_db(engine)
    yield make_session_factory(engine)
    engine.dispose()


def test_disabled_creator_neither_signs_nor_triggers(hooks_db):
    """Jumelle de test_an_erased_creator_neither_signs_nor_triggers (revue SP-L2 I3)."""
    from sqlalchemy import select

    from app.pipelines.models import PipelineRun
    from app.users.models import User

    tenant_id, user_id = _seed(hooks_db)
    _pipeline(hooks_db, tenant_id, user_id)
    with hooks_db() as s:
        _disable(s.get(User, user_id))
        s.commit()
        ev = _event(s, tenant_id)
        sent = []
        deliver_due(s, post=lambda url, body, headers: sent.append(url))
        assert sent == [] and ev.status != "delivered"
        t = s.get(FileTrigger, "t1")
        files = [("in/a.csv", "e1", datetime.now(UTC).replace(tzinfo=None))]
        assert (
            triggers.poll_trigger(s, t, defer_task=lambda r, tn: None, lister=_lister(files)) == 0
        )
        assert s.scalars(select(PipelineRun)).all() == []


def test_admin_gateway_session_dies_with_its_disabled_admin(s, monkeypatch):
    """Revue finale sec (I3) : le forwardAuth de Grafana/TiTiler relit le compte à chaque
    sous-requête ; un cookie encore valide d'un admin désactivé est refusé."""
    from app.admin_tools.routes import verify_admin_tool_session
    from app.admin_tools.tokens import mint_session_token
    from app.settings import get_settings

    monkeypatch.setenv("CORE_ADMIN_TOOLS_TOKEN_SECRET", "s" * 32)
    get_settings.cache_clear()
    u = _user(s, "a", admin=True)
    s.flush()
    cookie = mint_session_token(sub=u.id)
    resp = verify_admin_tool_session(gs_admin_session=cookie, session=s)
    assert resp.status_code == 200  # contrôle positif
    _disable(u)
    s.flush()
    with pytest.raises(HTTPException) as exc:
        verify_admin_tool_session(gs_admin_session=cookie, session=s)
    assert exc.value.status_code == 403
    assert "revoked" in exc.value.detail


def test_queued_data_export_of_a_disabled_requester_is_refused(s, core_db, tmp_path):
    """Revue finale sec (I3) : un export déjà en file ne lit plus rien une fois son
    demandeur désactivé (la collection absente sert de contrôle positif : l'actif passe
    la garde et échoue plus loin)."""
    from types import SimpleNamespace

    from app.dataexport.jobs import _build_file

    # Sub dédié : ce test COMMITTE un compte désactivé (core_db ne vide qu'en début de test,
    # un « a » désactivé casserait les fichiers suivants sur pg_engine).
    u = _user(s, "export-requester-disabled", admin=True)
    s.commit()
    engine = make_engine(core_db)
    factory = make_session_factory(engine)
    job = SimpleNamespace(
        requested_by=u.id, tenant_id=s.tenant_id, collection_id="absente", format="csv",
        query={}, masked=False,
    )  # fmt: skip
    with pytest.raises(LookupError, match="collection not found"):  # contrôle positif
        _build_file(factory, job, tmp_path)
    _disable(u)
    s.commit()
    with pytest.raises(LookupError, match="requesting user not found"):
        _build_file(factory, job, tmp_path)
    engine.dispose()


def test_directory_no_longer_offers_a_disabled_account(s):
    """Revue finale sec (Minor 10) : l'annuaire d'ajout de membre ne propose que des comptes
    actifs (docstring de search_directory), désactivés compris."""
    from app.users.repository import search_directory

    u = _user(s, "annuaire-a")
    s.flush()
    assert [x.id for x in search_directory(s, tenant_id=s.tenant_id, q="annuaire")] == [u.id]
    _disable(u)
    s.flush()
    assert search_directory(s, tenant_id=s.tenant_id, q="annuaire") == []
