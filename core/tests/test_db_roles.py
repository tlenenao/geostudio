# core/tests/test_db_roles.py
# SPDX-License-Identifier: Apache-2.0
"""SEC-02 : rôles Postgres à moindre privilège (core/scripts/db_roles.py).

Les rôles sont globaux au cluster : chaque test suffixe leurs noms (sessions concurrentes sur le
même postgis-test, piège SP-49) et les supprime en sortie."""

import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass

import psycopg
import pytest
import sqlalchemy as sa
from sqlalchemy.engine import make_url

from scripts import db_roles
from scripts.db_roles import RoleNames

pytestmark = pytest.mark.postgis


def _plain(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://")


@dataclass
class Sandbox:
    url_for: Callable[[str, str], str]
    names: RoleNames
    passwords: dict[str, str]
    admin_url: str
    db: str


@pytest.fixture()
def role_sandbox(test_db_url):
    suffix = uuid.uuid4().hex[:8]
    names = RoleNames(
        app=f"gsapp_{suffix}",
        migrator=f"gsmig_{suffix}",
        cdc=f"gscdc_{suffix}",
        monitor=f"gsmon_{suffix}",
        keycloak=f"gskc_{suffix}",
        keycloak_db=f"gskcdb_{suffix}",
    )
    passwords = {key: f"pw{key}{suffix}" for key in db_roles.ATTRIBUTES}
    db = f"gs_sec_{suffix}"
    base = make_url(test_db_url)
    admin = sa.create_engine(test_db_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(sa.text(f'CREATE DATABASE "{db}"'))

    def url_for(user: str, database: str = db) -> str:
        password = base.password if user == base.username else passwords[_key_of(names, user)]
        return base.set(username=user, password=password, database=database).render_as_string(
            hide_password=False
        )

    try:
        yield Sandbox(url_for, names, passwords, _plain(url_for(base.username)), db)
    finally:
        with admin.connect() as conn:
            for database in (db, names.keycloak_db):
                conn.execute(sa.text(f'DROP DATABASE IF EXISTS "{database}"'))
            for role in (names.app, names.migrator, names.cdc, names.monitor, names.keycloak):
                conn.execute(sa.text(f'DROP ROLE IF EXISTS "{role}"'))
        admin.dispose()


def _key_of(names: RoleNames, user: str) -> str:
    return next(k for k in db_roles.ATTRIBUTES if getattr(names, k) == user)


def _bootstrap(sandbox: Sandbox) -> None:
    with psycopg.connect(sandbox.admin_url, autocommit=True) as conn:
        db_roles.bootstrap(conn, sandbox.names, sandbox.passwords)


def _scalar(url: str, query: str, params: tuple = ()):
    with psycopg.connect(_plain(url)) as conn:
        return conn.execute(query, params).fetchone()[0]


def test_runtime_and_migrator_are_least_privilege(role_sandbox):
    _bootstrap(role_sandbox)
    n = role_sandbox.names
    for role in (n.app, n.migrator, n.monitor, n.keycloak):
        row = _scalar(
            role_sandbox.admin_url,
            "SELECT (rolsuper, rolbypassrls, rolcreaterole, rolcreatedb, rolreplication)::text "
            "FROM pg_roles WHERE rolname = %s",
            (role,),
        )
        assert row == "(f,f,f,f,f)", (role, row)
    cdc = _scalar(
        role_sandbox.admin_url,
        "SELECT (rolsuper, rolbypassrls, rolreplication)::text FROM pg_roles WHERE rolname = %s",
        (n.cdc,),
    )
    assert cdc == "(f,t,t)"


def test_bootstrap_is_idempotent_and_resyncs_passwords(role_sandbox):
    _bootstrap(role_sandbox)
    role_sandbox.passwords["app"] = "rotated-password"
    _bootstrap(role_sandbox)
    assert _scalar(role_sandbox.url_for(role_sandbox.names.app), "SELECT current_user") == (
        role_sandbox.names.app
    )


def test_runtime_is_member_of_the_rls_roles_and_migrator_can_grant_them(role_sandbox):
    _bootstrap(role_sandbox)
    n = role_sandbox.names
    for rls in db_roles.RLS_ROLES:
        assert _scalar(role_sandbox.admin_url, "SELECT pg_has_role(%s, %s, 'MEMBER')", (n.app, rls))
        assert _scalar(
            role_sandbox.admin_url,
            "SELECT pg_has_role(%s, %s, 'USAGE WITH ADMIN OPTION')",
            (n.migrator, rls),
        )


def test_keycloak_has_its_own_database_and_no_access_to_the_app_database(role_sandbox):
    _bootstrap(role_sandbox)
    n = role_sandbox.names
    assert (
        _scalar(role_sandbox.url_for(n.keycloak, n.keycloak_db), "SELECT current_database()")
        == n.keycloak_db
    )
    with pytest.raises(psycopg.OperationalError, match="permission denied"):
        psycopg.connect(_plain(role_sandbox.url_for(n.keycloak))).close()
    with pytest.raises(psycopg.OperationalError, match="permission denied"):
        psycopg.connect(_plain(role_sandbox.url_for(n.app, n.keycloak_db))).close()


def test_publication_is_owned_by_the_runtime(role_sandbox):
    _bootstrap(role_sandbox)
    owner = _scalar(
        role_sandbox.admin_url,
        "SELECT pg_get_userbyid(pubowner) FROM pg_publication WHERE pubname = %s",
        (db_roles.PUBLICATION,),
    )
    assert owner == role_sandbox.names.app


def test_empty_password_is_refused_before_any_change(role_sandbox):
    role_sandbox.passwords["cdc"] = ""
    with psycopg.connect(role_sandbox.admin_url, autocommit=True) as conn:
        with pytest.raises(ValueError, match="cdc"):
            db_roles.bootstrap(conn, role_sandbox.names, role_sandbox.passwords)
    assert (
        _scalar(
            role_sandbox.admin_url,
            "SELECT count(*) FROM pg_roles WHERE rolname = %s",
            (role_sandbox.names.app,),
        )
        == 0
    )


def test_main_reports_a_missing_password_without_a_traceback(monkeypatch, capsys, role_sandbox):
    monkeypatch.setenv("CORE_DB_SUPERUSER_URL", role_sandbox.admin_url)
    for var in (
        "PG_APP_PASSWORD",
        "PG_MIGRATOR_PASSWORD",
        "PG_CDC_PASSWORD",
        "PG_MONITOR_PASSWORD",
        "KC_DB_PASSWORD",
    ):
        monkeypatch.delenv(var, raising=False)
    assert db_roles.main(["bootstrap"]) == 2
    err = capsys.readouterr().err
    assert "PG_APP_PASSWORD" in err


def test_attribute_fragments_never_grant_superuser_powers_to_the_runtime():
    assert (
        "NOSUPERUSER" in db_roles.ATTRIBUTES["app"] and "NOBYPASSRLS" in db_roles.ATTRIBUTES["app"]
    )
    assert (
        "NOSUPERUSER" in db_roles.ATTRIBUTES["migrator"]
        and "NOBYPASSRLS" in db_roles.ATTRIBUTES["migrator"]
    )
    assert not re.search(r"(?<!NO)SUPERUSER", " ".join(db_roles.ATTRIBUTES.values()))
