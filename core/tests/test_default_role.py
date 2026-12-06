# SPDX-License-Identifier: Apache-2.0
"""SEC-06 / UX-02 / D3 : rôle d'un compte créé à sa première connexion."""

import pytest

from app.db import init_db, make_engine, make_session_factory
from app.main import create_app
from app.roles.repository import get_role
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import default_role_slug, get_or_create_user


@pytest.fixture()
def session():
    engine = make_engine("sqlite+pysqlite:///:memory:")
    init_db(engine)
    with make_session_factory(engine)() as s:
        yield s
    engine.dispose()


def _new(session, sub: str, **kwargs):
    tenant = get_or_create_default_tenant(session)
    return get_or_create_user(
        session,
        tenant_id=tenant.id,
        oidc_sub=sub,
        username=sub,
        email=None,
        first_name="",
        last_name="",
        **kwargs,
    )


def _slug(session, user) -> str:
    return get_role(session, tenant_id=user.tenant_id, role_id=user.role_id).slug


def test_a_new_account_is_reader_by_default(monkeypatch, session):
    monkeypatch.delenv("CORE_DEFAULT_ROLE", raising=False)
    user = _new(session, "s1")
    assert _slug(session, user) == "reader"
    assert user.is_admin is False


def test_the_default_role_is_configurable(monkeypatch, session):
    monkeypatch.setenv("CORE_DEFAULT_ROLE", "creator")
    assert _slug(session, _new(session, "s2")) == "creator"


def test_bootstrap_admin_and_analyst_are_unchanged(monkeypatch, session):
    monkeypatch.delenv("CORE_DEFAULT_ROLE", raising=False)
    admin = _new(session, "a", bootstrap_admin=True)
    analyst = _new(session, "b", bootstrap_analyst=True)
    assert (_slug(session, admin), admin.is_admin) == ("admin", True)
    assert _slug(session, analyst) == "analyst"


def test_an_existing_account_keeps_its_role(monkeypatch, session):
    monkeypatch.setenv("CORE_DEFAULT_ROLE", "creator")
    first = _new(session, "s3")
    monkeypatch.setenv("CORE_DEFAULT_ROLE", "reader")
    again = _new(session, "s3")
    assert again.id == first.id and _slug(session, again) == "creator"


@pytest.mark.parametrize("value", ["admin", "superuser"])
def test_admin_or_unknown_default_role_is_refused(monkeypatch, value):
    monkeypatch.setenv("CORE_DEFAULT_ROLE", value)
    with pytest.raises(RuntimeError, match="CORE_DEFAULT_ROLE"):
        default_role_slug()


def test_create_app_fails_fast_on_an_invalid_default_role(monkeypatch):
    monkeypatch.setenv("CORE_DEFAULT_ROLE", "admin")
    with pytest.raises(RuntimeError, match="CORE_DEFAULT_ROLE"):
        create_app()
