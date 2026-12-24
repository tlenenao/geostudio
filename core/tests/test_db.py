# SPDX-License-Identifier: Apache-2.0
from sqlalchemy import inspect
from sqlalchemy import text as _text

import app.db as db_module
from app.db import init_db, make_engine, make_session_factory
from app.tenants.models import Tenant
from app.tenants.repository import get_or_create_default_tenant


def test_make_engine_disables_psycopg_autoprepare_on_postgres(monkeypatch):
    """PgBouncer runs in transaction pooling mode (docker-compose.yml): a
    client's logical connection can be handed a different physical backend
    connection between statements. Without prepare_threshold=None, psycopg3
    autoprepares frequently-run queries (e.g. get_or_create_default_tenant,
    called on every authenticated request) as named server-side statements
    that collide across backends — psycopg.errors.DuplicatePreparedStatement
    in production. Reproduced live on the Proxmox deployment 2026-09-20."""
    captured = {}

    class _StubDialect:
        name = "postgresql"

    class _StubEngine:
        dialect = _StubDialect()

    def fake_create_engine(url, **kwargs):
        captured["connect_args"] = kwargs.get("connect_args")
        return _StubEngine()

    monkeypatch.setattr(db_module, "create_engine", fake_create_engine)
    # the stub is not a real Engine: neutralise the UTC "connect" listener (REV-280g)
    monkeypatch.setattr(db_module.event, "listens_for", lambda *a, **k: lambda fn: fn)

    make_engine("postgresql+psycopg://user:pass@unreachable-host:1/db")

    assert captured["connect_args"] == {"prepare_threshold": None}


def test_psycopg_url_pins_psycopg3_driver():
    """Pilote unique : `postgresql://` (psycopg2 par défaut sous SQLAlchemy) n'expose pas
    `sqlstate` et faisait masquer l'erreur SQL d'origine dans rls_scope."""
    import pytest

    from app.db import psycopg_url

    assert psycopg_url("postgresql://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
    assert psycopg_url("postgresql+psycopg://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
    with pytest.raises(ValueError, match="psycopg 3"):
        psycopg_url("postgresql+psycopg2://u:p@h/db")


def test_core_db_schema_is_present_and_usable(core_db):
    """Le schéma du cœur est posé par `_core_schema` (init_db n'écrit jamais de schéma)."""
    engine = make_engine(core_db)
    try:
        init_db(engine)

        inspector = inspect(engine)
        table_names = set(inspector.get_table_names())
        assert {"tenants", "users", "audit_log", "configs", "config_revisions"} <= table_names

        # And the schema is actually usable, not just present.
        Session = make_session_factory(engine)
        with Session() as session:
            session.add(Tenant(id="t1", name="Tenant 1", slug="tenant-1"))
            session.commit()
    finally:
        engine.dispose()


def test_init_db_never_touches_the_database():
    """init_db() ne fait qu'enregistrer les modèles : le schéma vient d'Alembic (un
    create_all() ferait échouer `alembic upgrade head` sur « relation already exists »).
    Un hôte injoignable lèverait à la première connexion."""
    engine = make_engine("postgresql+psycopg://user:pass@unreachable-host:1/db")
    try:
        init_db(engine)
    finally:
        engine.dispose()


def test_core_db_starts_empty_each_time_first(core_db):
    engine = make_engine(core_db)
    with make_session_factory(engine)() as s:
        assert s.execute(_text("SELECT count(*) FROM tenants")).scalar_one() == 0
        get_or_create_default_tenant(s)
        s.commit()


def test_core_db_starts_empty_each_time_second(core_db):
    engine = make_engine(core_db)
    with make_session_factory(engine)() as s:
        assert s.execute(_text("SELECT count(*) FROM tenants")).scalar_one() == 0
