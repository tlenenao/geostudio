# SPDX-License-Identifier: Apache-2.0
"""SEC-05 : synchronisation de l'état des comptes depuis Keycloak (désactivation ≤ 1 tick)."""

import httpx
import pytest
from sqlalchemy import select

from app.apikeys import service as api_key_service
from app.apikeys.models import ApiKey
from app.compliance import identity_sync
from app.db import init_db, make_engine, make_session_factory
from app.roles.repository import ensure_built_in_roles
from app.tenants.repository import get_or_create_default_tenant
from app.users.models import User
from app.users.repository import get_or_create_user

sync = identity_sync.sync_identity_states

BASE = "http://keycloak:8080/auth/realms/geostudio"


@pytest.fixture()
def env(core_db):
    engine = make_engine(core_db)
    init_db(engine)
    Session = make_session_factory(engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        ensure_built_in_roles(s, tenant_id=tenant.id)
        ids = [
            get_or_create_user(
                s,
                tenant_id=tenant.id,
                oidc_sub=f"{key}-sub",
                username=key,
                email=None,
                first_name="",
                last_name="",
                bootstrap_admin=key == "admin",
            ).id  # fmt: skip
            for key in ("admin", "regular")
        ]
        s.commit()
    yield Session, *ids
    engine.dispose()


def test_realm_base_is_derived_from_the_jwks_url():
    assert identity_sync.realm_base_from_jwks(BASE + "/protocol/openid-connect/certs") == BASE
    assert identity_sync.realm_base_from_jwks("http://other/jwks.json") is None


def _transport(
    disabled: list[dict], missing: set[str], known: list[dict] | None = None
) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/protocol/openid-connect/token"):
            assert b"client_id=geostudio-identity-sync" in request.content
            return httpx.Response(200, json={"access_token": "tok"})
        assert request.headers["Authorization"] == "Bearer tok"
        if request.url.path.endswith("/admin/realms/geostudio/users"):
            users = disabled if request.url.params.get("enabled") == "false" else known or []
            first = int(request.url.params["first"])
            last = first + int(request.url.params["max"])
            return httpx.Response(200, json=users[first:last])
        sub = request.url.path.rsplit("/", 1)[1]
        return httpx.Response(404 if sub in missing else 200, json={"id": sub, "enabled": True})

    return httpx.MockTransport(handler)


def test_fetchers_page_through_disabled_users_and_detect_deleted_ones(monkeypatch):
    monkeypatch.setattr(identity_sync, "PAGE", 2)
    disabled = [{"id": f"s{i}", "username": f"u{i}", "enabled": False} for i in range(3)]
    disabled += [
        {"id": "on", "username": "on", "enabled": True},
        {"id": "svc", "username": "service-account-geostudio-x", "enabled": False},
    ]
    with httpx.Client(transport=_transport(disabled, {"gone"})) as client:
        token = identity_sync.fetch_admin_token(client, BASE, "secret")
        assert identity_sync.fetch_disabled_subs(client, BASE, token) == {"s0", "s1", "s2"}
        assert identity_sync.fetch_deleted_subs(client, BASE, token, {"gone", "here"}) == {"gone"}


def test_sync_disables_revokes_and_reenables_only_idp_disabled_accounts(env):
    Session, admin_id, regular_id = env
    with Session() as s:
        regular = s.get(User, regular_id)
        api_key_service.create_api_key(s, user=regular, name="k", expires_in_days=30)
        s.commit()
        assert identity_sync.credential_holder_subs(s) == {"regular-sub"}
        assert sync(s, disabled_subs={"regular-sub"}, deleted_subs=set()) == (1, 0)
        s.commit()
        assert s.get(User, regular_id).disabled_source == "idp"
        keys = s.scalars(select(ApiKey).where(ApiKey.created_by == regular_id)).all()
        assert keys and all(k.revoked_at for k in keys)
        assert identity_sync.credential_holder_subs(s) == set()
        assert identity_sync.idp_disabled_subs(s) == {"regular-sub"}
        # Supprimé de Keycloak après y avoir été désactivé : jamais réactivé.
        assert sync(s, disabled_subs=set(), deleted_subs={"regular-sub"}) == (0, 0)
        assert sync(s, disabled_subs=set(), deleted_subs=set()) == (0, 1)
        s.commit()
        assert s.get(User, regular_id).disabled_at is None


def test_sync_never_reenables_an_admin_disabled_or_deleted_account(env):
    Session, admin_id, regular_id = env
    with Session() as s:
        sync(s, disabled_subs=set(), deleted_subs={"regular-sub"})
        s.commit()
        assert s.get(User, regular_id).disabled_source == "idp_deleted"
        assert sync(s, disabled_subs=set(), deleted_subs=set()) == (0, 0)
        assert identity_sync.idp_disabled_subs(s) == set()


def test_sync_skips_the_last_admin_instead_of_failing(env):
    Session, admin_id, _ = env
    with Session() as s:
        assert sync(s, disabled_subs={"admin-sub"}, deleted_subs=set()) == (0, 0)
        assert s.get(User, admin_id).disabled_at is None


def test_task_is_a_noop_without_secret(monkeypatch):
    from app.compliance.jobs import sync_identity_states_task

    monkeypatch.delenv("CORE_IDENTITY_SYNC_CLIENT_SECRET", raising=False)
    # Base de realm présente : seule l'absence de secret peut faire sortir la tâche (revue T11 m4).
    monkeypatch.setenv("CORE_OIDC_JWKS_URL", BASE + "/protocol/openid-connect/certs")
    called = []
    monkeypatch.setattr(identity_sync, "fetch_admin_token", lambda *a: called.append(1))
    sync_identity_states_task(0)
    assert called == []


def test_task_runs_the_full_tick_against_keycloak(env, monkeypatch):
    Session, _, regular_id = env
    monkeypatch.setenv("CORE_IDENTITY_SYNC_CLIENT_SECRET", "secret")
    monkeypatch.setenv("CORE_OIDC_JWKS_URL", BASE + "/protocol/openid-connect/certs")
    monkeypatch.setattr("app.compliance.jobs._session_factory", lambda: Session)
    transport = _transport([{"id": "regular-sub", "username": "regular", "enabled": False}], set())
    real_client = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kw: real_client(transport=transport, **kw))
    from app.compliance.jobs import sync_identity_states_task

    sync_identity_states_task(0)
    with Session() as s:
        assert s.get(User, regular_id).disabled_source == "idp"


def test_daily_sweep_disables_a_deleted_account_without_credentials_rev456(env, monkeypatch):
    Session, admin_id, regular_id = env
    monkeypatch.setenv("CORE_IDENTITY_SYNC_CLIENT_SECRET", "secret")
    monkeypatch.setenv("CORE_OIDC_JWKS_URL", BASE + "/protocol/openid-connect/certs")
    monkeypatch.setattr("app.compliance.jobs._session_factory", lambda: Session)
    with Session() as s:
        tenant_id = s.get(User, admin_id).tenant_id
        common = {"tenant_id": tenant_id, "email": None, "first_name": "", "last_name": ""}
        unlisted_id, mock_id = (
            get_or_create_user(s, oidc_sub=sub, username=sub, bootstrap_admin=False, **common).id
            for sub in ("unlisted-sub", "mock-sub")
        )
        s.commit()
    # `unlisted-sub` manque à la liste mais répond 200 : une liste incomplète ne désactive personne.
    transport = _transport([], {"regular-sub", "mock-sub"}, known=[{"id": "admin-sub"}])
    real_client = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kw: real_client(transport=transport, **kw))
    from app.compliance.jobs import sweep_deleted_identities_task, sync_identity_states_task

    # Jamais en même temps : l'instantané du balayage réactiverait un compte tout juste désactivé.
    assert sync_identity_states_task.lock == sweep_deleted_identities_task.lock == "identity_sync"
    sync_identity_states_task(0)
    with Session() as s:
        assert s.get(User, regular_id).disabled_at is None  # aucun accès : hors du tick minute
    sweep_deleted_identities_task(0)
    with Session() as s:
        assert s.get(User, regular_id).disabled_source == "idp_deleted"
        assert all(s.get(User, i).disabled_at is None for i in (admin_id, unlisted_id, mock_id))


def test_task_holds_no_database_connection_during_keycloak_calls_rev459(env, monkeypatch):
    """REV-459 : aucune connexion (donc aucun backend PgBouncer épinglé) pendant un appel
    HTTP ; la synchronisation se fait dans une session rouverte après les appels."""
    Session, _, regular_id = env
    engine = Session.kw["bind"]
    monkeypatch.setenv("CORE_IDENTITY_SYNC_CLIENT_SECRET", "secret")
    monkeypatch.setenv("CORE_OIDC_JWKS_URL", BASE + "/protocol/openid-connect/certs")
    monkeypatch.setattr("app.compliance.jobs._session_factory", lambda: Session)
    inner = _transport([], {"regular-sub"})
    held = []

    def handler(request: httpx.Request) -> httpx.Response:
        held.append(engine.pool.checkedout())
        return inner.handle_request(request)

    with Session() as s:  # candidat à la vérification d'existence (appel par utilisateur)
        user = s.get(User, regular_id)
        user.disabled_source, user.disabled_at = "idp", user.created_at
        s.commit()
    real_client = httpx.Client
    monkeypatch.setattr(
        httpx, "Client", lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw)
    )
    from app.compliance.jobs import sync_identity_states_task

    sync_identity_states_task(0)
    assert len(held) >= 3 and set(held) == {0}, held
    with Session() as s:
        assert s.get(User, regular_id).disabled_source == "idp"


def test_disabled_users_pagination_is_bounded_rev459(monkeypatch):
    """Un serveur qui renvoie toujours une page pleine ne fait pas boucler la tâche."""
    monkeypatch.setattr(identity_sync, "PAGE", 1)
    monkeypatch.setattr(identity_sync, "MAX_PAGES", 3)
    pages = []

    def handler(request: httpx.Request) -> httpx.Response:
        pages.append(request.url.params["first"])
        return httpx.Response(200, json=[{"id": "x", "username": "x", "enabled": False}])

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(identity_sync.IdentitySyncError):
            identity_sync.fetch_disabled_subs(client, BASE, "tok")
    assert len(pages) == 3


def test_admin_disable_of_an_idp_disabled_account_survives_a_keycloak_reenable(env):
    """Revue T11 I1 : désactivé par l'IdP, puis par l'admin, puis réactivé dans Keycloak :
    le compte reste désactivé."""
    from app.compliance.accounts import disable_user

    Session, admin_id, regular_id = env
    with Session() as s:
        assert sync(s, disabled_subs={"regular-sub"}, deleted_subs=set()) == (1, 0)
        s.commit()
        tenant_id = s.get(User, regular_id).tenant_id
        disable_user(s, tenant_id=tenant_id, user_id=regular_id, actor_id=admin_id, source="admin")
        s.commit()
        assert sync(s, disabled_subs=set(), deleted_subs=set()) == (0, 0)
        s.commit()
        user = s.get(User, regular_id)
        assert user.disabled_at is not None and user.disabled_source == "admin"


def test_last_admin_warning_is_logged_once_per_process(env, caplog):
    Session, _, _ = env
    identity_sync._warned_last_admins.clear()
    with Session() as s, caplog.at_level("WARNING", logger=identity_sync.logger.name):
        for _i in range(3):
            sync(s, disabled_subs={"admin-sub"}, deleted_subs=set())
    assert sum("dernier administrateur" in r.message for r in caplog.records) == 1
