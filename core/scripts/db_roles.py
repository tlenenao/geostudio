# core/scripts/db_roles.py
# SPDX-License-Identifier: Apache-2.0
"""Rôles Postgres à moindre privilège (SEC-02, OPS-15, v0.4).

Lancé en superutilisateur (`CORE_DB_SUPERUSER_URL` = POSTGRES_USER de l'image) par le service
one-shot `db-init` à chaque démarrage, AVANT `core` et ses migrations. Idempotent : rejouer
resynchronise mots de passe, appartenances et privilèges.

- geostudio_migrator : propriétaire des tables de plateforme (Alembic, schéma procrastinate) ;
  membre de geostudio_app (une migration peut toucher une table de collection) et administrateur
  de gis_rls/gis_rls_masked (les migrations 0008/0042 font `GRANT … TO current_user`).
- geostudio_app : runtime de core/worker/export-worker. NOSUPERUSER NOBYPASSRLS, DML seul sur les
  tables de plateforme (privilèges par défaut du migrateur), propriétaire des tables de collection
  qu'il crée et de la publication CDC (ALTER PUBLICATION exige d'en être propriétaire).
- geostudio_cdc : réplication logique + lecture ; BYPASSRLS parce que le lac matérialise tous
  les tenants (sinon la RLS des collections lui rendrait zéro ligne).
- geostudio_monitor : pg_monitor (postgres-exporter).
- keycloak : propriétaire de la base `keycloak`, aucun droit sur la base applicative
  (REVOKE CONNECT FROM PUBLIC sur les deux bases).

Sous-commandes : `bootstrap` (défaut), `check-keycloak`, `list-foreign [--sql]` (tâche 2)."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass

import psycopg
from psycopg import sql

RLS_ROLES = ("gis_rls", "gis_rls_masked")
EXTENSIONS = ("postgis", "vector", "pg_trgm")
PUBLICATION = "geostudio_cdc"
EXIT_LEGACY_KEYCLOAK = 3
# Fragments figés : aucune entrée utilisateur n'est interpolée dans ces attributs.
_LEAST = "NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS"
_CDC = "NOSUPERUSER NOCREATEDB NOCREATEROLE REPLICATION BYPASSRLS"
ATTRIBUTES: dict[str, str] = {
    "app": _LEAST,
    "migrator": _LEAST,
    "cdc": _CDC,
    "monitor": _LEAST,
    "keycloak": _LEAST,
}
_PASSWORD_ENV = {
    "app": "PG_APP_PASSWORD",
    "migrator": "PG_MIGRATOR_PASSWORD",
    "cdc": "PG_CDC_PASSWORD",
    "monitor": "PG_MONITOR_PASSWORD",
    "keycloak": "KC_DB_PASSWORD",
}


@dataclass(frozen=True)
class RoleNames:
    app: str = "geostudio_app"
    migrator: str = "geostudio_migrator"
    cdc: str = "geostudio_cdc"
    monitor: str = "geostudio_monitor"
    keycloak: str = "keycloak"
    keycloak_db: str = "keycloak"


def _id(name: str) -> sql.Identifier:
    return sql.Identifier(name)


def _exec(cur: psycopg.Cursor, template: str, *names: str) -> None:
    cur.execute(sql.SQL(template).format(*(_id(n) for n in names)))


def _ensure_login_role(cur: psycopg.Cursor, name: str, password: str, attributes: str) -> None:
    cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (name,))
    verb = "ALTER" if cur.fetchone() else "CREATE"
    cur.execute(
        sql.SQL(verb + " ROLE {} WITH LOGIN " + attributes + " PASSWORD {}").format(
            _id(name), sql.Literal(password)
        )
    )


def _ensure_nologin_role(cur: psycopg.Cursor, name: str) -> None:
    cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (name,))
    if cur.fetchone() is None:
        _exec(cur, "CREATE ROLE {} NOLOGIN", name)


def passwords_from_env() -> dict[str, str]:
    return {key: os.environ.get(env, "") for key, env in _PASSWORD_ENV.items()}


def bootstrap(conn: psycopg.Connection, names: RoleNames, passwords: dict[str, str]) -> None:
    """`conn` : superutilisateur, autocommit (CREATE DATABASE), connecté à la base applicative."""
    missing = [_PASSWORD_ENV[k] + f" ({k})" for k in ATTRIBUTES if not passwords.get(k)]
    if missing:
        raise ValueError("mot(s) de passe vide(s) : " + ", ".join(missing))
    db = conn.info.dbname
    with conn.cursor() as cur:
        for key, attributes in ATTRIBUTES.items():
            _ensure_login_role(cur, getattr(names, key), passwords[key], attributes)
        for rls in RLS_ROLES:
            _ensure_nologin_role(cur, rls)
            _exec(cur, "GRANT {} TO {}", rls, names.app)
            _exec(cur, "GRANT {} TO {} WITH ADMIN OPTION", rls, names.migrator)
        _exec(cur, "GRANT {} TO {}", names.app, names.migrator)
        _exec(cur, "GRANT pg_monitor TO {}", names.monitor)
        _exec(cur, "REVOKE ALL ON DATABASE {} FROM PUBLIC", db)
        _exec(
            cur,
            "GRANT CONNECT, CREATE, TEMPORARY ON DATABASE {} TO {}, {}",
            db,
            names.migrator,
            names.app,
        )
        _exec(cur, "GRANT CONNECT ON DATABASE {} TO {}, {}", db, names.cdc, names.monitor)
        _exec(cur, "GRANT USAGE, CREATE ON SCHEMA public TO {}, {}", names.migrator, names.app)
        _exec(cur, "GRANT USAGE ON SCHEMA public TO {}, {}", names.cdc, names.monitor)
        for ext in EXTENSIONS:  # avant Alembic : 0012 fait CREATE EXTENSION IF NOT EXISTS
            _exec(cur, "CREATE EXTENSION IF NOT EXISTS {}", ext)
        defaults = (
            (names.migrator, "SELECT, INSERT, UPDATE, DELETE", "TABLES", names.app),
            (names.migrator, "USAGE, SELECT", "SEQUENCES", names.app),
            (names.migrator, "SELECT", "TABLES", names.cdc),
            (names.app, "SELECT", "TABLES", names.cdc),
        )
        for owner, privileges, kind, grantee in defaults:
            _exec(
                cur,
                "ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA public GRANT "
                + privileges
                + " ON "
                + kind
                + " TO {}",
                owner,
                grantee,
            )
        cur.execute("SELECT 1 FROM pg_publication WHERE pubname = %s", (PUBLICATION,))
        if cur.fetchone() is None:
            _exec(cur, "CREATE PUBLICATION {}", PUBLICATION)
        _exec(cur, "ALTER PUBLICATION {} OWNER TO {}", PUBLICATION, names.app)
        cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (names.keycloak_db,))
        if cur.fetchone() is None:
            _exec(cur, "CREATE DATABASE {} OWNER {}", names.keycloak_db, names.keycloak)
        _exec(cur, "REVOKE ALL ON DATABASE {} FROM PUBLIC", names.keycloak_db)
        _exec(cur, "GRANT ALL ON DATABASE {} TO {}", names.keycloak_db, names.keycloak)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    command = argv[0] if argv else "bootstrap"
    names = RoleNames()
    if command == "bootstrap":
        passwords = passwords_from_env()
        missing = [env for key, env in _PASSWORD_ENV.items() if not passwords[key]]
        if missing:
            print("db-init : variable(s) vide(s) : " + ", ".join(missing), file=sys.stderr)
            return 2
    url = os.environ["CORE_DB_SUPERUSER_URL"].replace("postgresql+psycopg://", "postgresql://")
    with psycopg.connect(url, autocommit=True) as conn:
        if command == "bootstrap":
            bootstrap(conn, names, passwords)
            print("db-init : rôles à jour.")
            return 0
    print(
        "usage : python -m scripts.db_roles [bootstrap|check-keycloak|list-foreign [--sql]]",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
