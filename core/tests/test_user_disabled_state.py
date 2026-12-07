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
    from app.sharing.share_links import ShareLinkTokenClaims

    u = _user(s, "a", admin=True)
    s.add(Item(id="i1", tenant_id=s.tenant_id, owner_id=u.id, resource_type="app", title="A"))
    s.flush()
    claims = ShareLinkTokenClaims(tenant_id=s.tenant_id, item_id="i1", share_link_id="l1")
    _disable(u)
    s.flush()
    assert resolve_guest_scope(s, claims, created_by=u.id) is None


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
