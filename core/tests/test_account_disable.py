# SPDX-License-Identifier: Apache-2.0
"""SEC-05 : désactivation d'un compte et révocation de tout ce qui agit en son nom (PostGIS)."""

from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import db
from app.apikeys import service as api_key_service
from app.apikeys.models import ApiKey
from app.audit.models import AuditLog
from app.auth.dependency import get_current_user
from app.compliance import service
from app.compliance.accounts import AccountLockoutError, disable_user, enable_user
from app.db import init_db, make_engine, make_session_factory, request_scoped_session
from app.main import create_app
from app.roles.repository import ensure_built_in_roles
from app.sharing.models import ShareLink
from app.tenants.models import Tenant
from app.tenants.repository import get_or_create_default_tenant
from app.users.models import User
from app.users.repository import get_or_create_user


@pytest.fixture()
def env(core_db):
    engine = make_engine(core_db)
    init_db(engine)
    Session = make_session_factory(engine)
    ids = {}
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        ensure_built_in_roles(s, tenant_id=tenant.id)
        for key, admin in (("admin", True), ("regular", False)):
            ids[key] = get_or_create_user(
                s, tenant_id=tenant.id, oidc_sub=key, username=key, email=None,
                first_name="", last_name="", bootstrap_admin=admin,
            ).id  # fmt: skip
        other = Tenant(id="tenant-b", slug="tenant-b", name="Tenant B")
        s.add(other)
        s.flush()
        ensure_built_in_roles(s, tenant_id=other.id)
        ids["outsider"] = get_or_create_user(
            s, tenant_id=other.id, oidc_sub="out", username="out", email=None,
            first_name="", last_name="", bootstrap_admin=True,
        ).id  # fmt: skip
        s.commit()
    app = create_app()

    def override_session():
        with request_scoped_session(Session) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    client = TestClient(app)
    client.session_factory = Session  # type: ignore[attr-defined]
    yield app, client, ids["admin"], ids["regular"], ids["outsider"]
    engine.dispose()


def _as(app, Session, user_id: str):
    def _get_current_user(session=None):
        with Session() as s:
            user = s.get(User, user_id)
            s.expunge(user)
            return user

    app.dependency_overrides[get_current_user] = _get_current_user


def test_disable_revokes_keys_and_links_and_is_audited(env):
    _, client, admin_id, regular_id, _ = env
    with client.session_factory() as s:
        user = s.get(User, regular_id)
        tenant_id = user.tenant_id
        api_key_service.create_api_key(s, user=user, name="k", expires_in_days=30)
        item_id = _item(s, tenant_id, regular_id)
        expires = datetime.now() + timedelta(days=1)
        s.add(ShareLink(id="sl1", tenant_id=tenant_id, item_id=item_id, created_by=regular_id,
                        expires_at=expires))  # fmt: skip
        s.commit()
        disable_user(s, tenant_id=tenant_id, user_id=regular_id, actor_id=admin_id, source="admin")
        s.commit()
        assert s.get(User, regular_id).disabled_at is not None
        keys = s.scalars(select(ApiKey).where(ApiKey.created_by == regular_id)).all()
        assert keys and all(k.revoked_at is not None for k in keys)
        assert s.get(ShareLink, "sl1").revoked_at is not None
        actions = s.scalars(select(AuditLog.action).where(AuditLog.object_id == regular_id)).all()
        assert "user.disable" in actions


def _item(s, tenant_id, owner_id):
    from app.items.models import Item

    item = Item(id="it1", tenant_id=tenant_id, resource_type="app", title="t", owner_id=owner_id)
    s.add(item)
    s.flush()
    return item.id


def test_disable_is_idempotent_and_enable_clears_the_state(env):
    _, client, admin_id, regular_id, _ = env
    with client.session_factory() as s:
        tenant_id = s.get(User, regular_id).tenant_id
        for _i in range(2):
            disable_user(
                s, tenant_id=tenant_id, user_id=regular_id, actor_id=admin_id, source="idp"
            )
        enable_user(s, tenant_id=tenant_id, user_id=regular_id, actor_id=admin_id, source="idp")
        user = s.get(User, regular_id)
        assert user.disabled_at is None and user.disabled_source is None


def test_cannot_disable_the_last_admin(env):
    _, client, admin_id, _, _ = env
    with client.session_factory() as s:
        with pytest.raises(AccountLockoutError):
            disable_user(
                s, tenant_id=s.get(User, admin_id).tenant_id, user_id=admin_id,
                actor_id=None, source="idp",
            )  # fmt: skip


def test_disable_route_requires_the_privilege_and_refuses_self(env):
    app, client, admin_id, regular_id, outsider_id = env
    _as(app, client.session_factory, regular_id)
    assert client.post(f"/v1/compliance/users/{admin_id}/disable").status_code == 403
    _as(app, client.session_factory, admin_id)
    _second_admin(client.session_factory)  # pas le dernier admin : seule la garde « soi-même » joue
    response = client.post(f"/v1/compliance/users/{admin_id}/disable")
    assert response.status_code == 409
    assert response.json()["code"] == "cannot_disable_your_own_account"
    assert client.post(f"/v1/compliance/users/{outsider_id}/disable").status_code == 404
    response = client.post(f"/v1/compliance/users/{regular_id}/disable")
    assert response.status_code == 200 and response.json()["disabledAt"]
    listed = {u["id"]: u for u in client.get("/v1/users?page=1&pageSize=50").json()["users"]}
    assert listed[regular_id]["disabledAt"]
    response = client.post(f"/v1/compliance/users/{regular_id}/enable")
    assert response.status_code == 200 and response.json()["disabledAt"] is None


def test_erasure_still_revokes_everything_through_the_shared_helper():
    assert "revoke_user_credentials" in service.anonymize_user.__code__.co_names


def _second_admin(Session) -> str:
    with Session() as s:
        tenant_id = s.scalar(select(User.tenant_id).where(User.oidc_sub == "admin"))
        user_id = get_or_create_user(
            s, tenant_id=tenant_id, oidc_sub="admin2", username="admin2", email=None,
            first_name="", last_name="", bootstrap_admin=True,
        ).id  # fmt: skip
        s.commit()
        return user_id


def test_a_disabled_admin_can_be_erased_while_another_admin_is_active(env):
    """Revue T10 m1 : effacer un admin déjà désactivé ne retire aucun admin actif."""
    _, client, admin_id, _, _ = env
    other_id = _second_admin(client.session_factory)
    with client.session_factory() as s:
        tenant_id = s.get(User, admin_id).tenant_id
        disable_user(s, tenant_id=tenant_id, user_id=other_id, actor_id=admin_id, source="admin")
        s.commit()
        service.anonymize_user(s, tenant_id=tenant_id, user_id=other_id, actor_id=admin_id)
        s.commit()
        assert s.get(User, other_id).erased_at is not None


def test_a_disabled_admin_can_be_demoted_while_another_admin_is_active(env):
    """Revue T10 m1, jumelle PATCH /users : rétrograder un admin inactif ne retire rien."""
    from app.roles.models import Role

    app, client, admin_id, _, _ = env
    other_id = _second_admin(client.session_factory)
    with client.session_factory() as s:
        tenant_id = s.get(User, admin_id).tenant_id
        disable_user(s, tenant_id=tenant_id, user_id=other_id, actor_id=admin_id, source="admin")
        s.commit()
        reader_id = s.scalar(
            select(Role.id).where(Role.tenant_id == tenant_id, Role.slug == "reader")
        )
    # Le seul admin actif est l'appelant ; l'autre, désactivé, ne compte pas.
    _as(app, client.session_factory, admin_id)
    response = client.patch(f"/v1/users/{other_id}", json={"roleId": reader_id})
    assert response.status_code == 200, response.json()


def test_anti_lockout_count_serializes_concurrent_removals(env):
    """Revue T10 m2 : deux retraits croisés ne lisent pas tous deux « 2 admins » ; le second
    comptage attend la fin de la transaction du premier (verrou consultatif par tenant)."""
    from sqlalchemy import text
    from sqlalchemy.exc import OperationalError

    from app.roles.repository import count_users_with_privileges

    _, client, admin_id, _, _ = env
    with client.session_factory() as first, client.session_factory() as second:
        tenant_id = first.get(User, admin_id).tenant_id
        count_users_with_privileges(first, tenant_id=tenant_id, privileges=["admin.users.manage"])
        second.execute(text("SET LOCAL lock_timeout = '200ms'"))
        with pytest.raises(OperationalError):
            count_users_with_privileges(
                second, tenant_id=tenant_id, privileges=["admin.users.manage"]
            )
