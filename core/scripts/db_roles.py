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
- geostudio_cdc : réplication logique + lecture des seules sources du lac (tables de collection et
  registre `collections`, REV-461) ; BYPASSRLS parce que le lac matérialise tous les tenants
  (sinon la RLS des collections lui rendrait zéro ligne). Le registre est accordé par la migration
  0331 sur une installation neuve (db-init tourne avant les migrations), puis ici à chaque départ.
- geostudio_monitor : pg_monitor (postgres-exporter).
- keycloak : propriétaire de la base `keycloak`, aucun droit sur la base applicative
  (REVOKE CONNECT FROM PUBLIC sur les deux bases).

Sous-commandes : `bootstrap` (défaut), `check-keycloak`, `list-foreign [--sql]` (tâche 2)."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass

import psycopg
import psycopg.conninfo
from psycopg import sql

RLS_ROLES = ("gis_rls", "gis_rls_masked")
EXTENSIONS = ("postgis", "vector", "pg_trgm")
# Derrière une politique RLS, Postgres ne lit un index que pour un opérateur LEAKPROOF. `&&` de
# PostGIS ne l'est pas : toute lecture bbox/tuile balayait la table (393 ms au lieu de 0,1 ms à
# 10^6 points). La fonction ne compare que deux enveloppes et ne lève aucune erreur dépendant des
# données (gserialized_datum_predicate_2d) : rien ne fuit. Réaffirmé à chaque démarrage, car
# ALTER EXTENSION UPDATE et une restauration l'effacent. Ne PAS étendre à ST_Intersects & co, qui
# lèvent sur une géométrie invalide.
LEAKPROOF_OVERLAPS = "ALTER FUNCTION geometry_overlaps(geometry, geometry) LEAKPROOF"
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
# REV-405 : bornes par rôle (défauts de session ; un SET LOCAL du moteur de l'API les resserre).
# Le worker partage le runtime : plafond large pour les jobs longs. Migrateur et CDC sans
# statement_timeout (migrations longues, walsender). Valeurs figées, jamais une entrée.
# ponytail: valeurs en dur ; variable d'environnement le jour où un import légitime dépasse 1 h.
# jit=off : le coût déclaré des fonctions PostGIS déclenche la compilation à presque chaque lecture
# (≈ 200 ms par tuile dense, plus que la lecture elle-même).
ROLE_SETTINGS: dict[str, dict[str, str]] = {
    "app": {
        "statement_timeout": "1h",
        "idle_in_transaction_session_timeout": "15min",
        "jit": "off",
    },
    "migrator": {"statement_timeout": "0", "idle_in_transaction_session_timeout": "15min"},
    "cdc": {"statement_timeout": "0", "idle_in_transaction_session_timeout": "15min"},
    "monitor": {"statement_timeout": "30s", "idle_in_transaction_session_timeout": "1min"},
}
# Écrites par le migrateur seul (Alembic, schéma procrastinate) : SELECT au runtime (REV-460).
TRACKING_TABLES = frozenset({"alembic_version", "gs_procrastinate_migrations"})
# Seule table de plateforme lue par le cdc-worker (REV-461).
CDC_PLATFORM_TABLES = frozenset({"collections"})
# Rôle -> NOM de la variable d'environnement portant son mot de passe (jamais la valeur) : ces
# noms sont affichés quand une variable manque.
_ENV_VAR_BY_ROLE = {
    "app": "PG_APP_PASSWORD",
    "migrator": "PG_MIGRATOR_PASSWORD",
    "cdc": "PG_CDC_PASSWORD",
    "monitor": "PG_MONITOR_PASSWORD",
    "keycloak": "KC_DB_PASSWORD",
}


# `pg_stat_file`/`pg_ls_dir` sont réservées aux superutilisateurs (PG 16) et `pg_monitor` ne les
# couvre pas : le monitor (postgres-exporter) lit la fraîcheur de l'archive PITR par cette fonction,
# propriété du superutilisateur qui lance db-init. Sans /wal-archive (pas de PITR) : âge de `now()`
# lui-même, soit 0 — jamais NULL, pour que la série existe (cf. postgres-exporter-queries.yaml).
_PITR_AGES_FUNCTION = r"""
CREATE OR REPLACE FUNCTION public.geostudio_pitr_ages(OUT ship_age double precision,
                                                      OUT base_age double precision)
LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $f$
  SELECT extract(epoch FROM now() - coalesce(
           (pg_stat_file('/wal-archive/enc/.ship_ok', true)).modification,
           (pg_stat_file('/wal-archive/enc/.since', true)).modification, now()))::float8,
         extract(epoch FROM now() - coalesce(
           (SELECT max((pg_stat_file('/wal-archive/enc/' || f)).modification)
              FROM pg_ls_dir('/wal-archive/enc', true, false) AS f
             WHERE f ~ '^base-.*\.tar\.gz\.age$'),
           (pg_stat_file('/wal-archive/enc/.since', true)).modification, now()))::float8
$f$
"""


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
    # Verifier SCRAM calculé côté client : le clair ne transite jamais dans le SQL (journaux
    # d'erreur, log_statement, pg_stat_activity lisible par geostudio_monitor).
    password = cur.connection.pgconn.encrypt_password(
        password.encode(), name.encode(), b"scram-sha-256"
    ).decode()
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
    return {key: os.environ.get(env, "") for key, env in _ENV_VAR_BY_ROLE.items()}


def bootstrap(conn: psycopg.Connection, names: RoleNames, passwords: dict[str, str]) -> None:
    """`conn` : superutilisateur, autocommit (CREATE DATABASE), connecté à la base applicative."""
    missing = [_ENV_VAR_BY_ROLE[k] + f" ({k})" for k in ATTRIBUTES if not passwords.get(k)]
    if missing:
        raise ValueError("mot(s) de passe vide(s) : " + ", ".join(missing))
    db = conn.info.dbname
    with conn.cursor() as cur:
        for key, attributes in ATTRIBUTES.items():
            _ensure_login_role(cur, getattr(names, key), passwords[key], attributes)
        for key, settings in ROLE_SETTINGS.items():
            for guc, value in settings.items():
                cur.execute(
                    sql.SQL("ALTER ROLE {} SET {} = {}").format(
                        _id(getattr(names, key)), _id(guc), sql.Literal(value)
                    )
                )
        for rls in RLS_ROLES:
            _ensure_nologin_role(cur, rls)
            _exec(cur, "GRANT {} TO {}", rls, names.app)
            _exec(cur, "GRANT {} TO {} WITH ADMIN OPTION", rls, names.migrator)
        _exec(cur, "GRANT {} TO {}", names.app, names.migrator)
        _exec(cur, "GRANT pg_monitor TO {}", names.monitor)
        _exec(cur, "REVOKE ALL ON DATABASE {} FROM PUBLIC", db)
        # `postgres` : CONNECT de PUBLIC retiré (runtime et Keycloak n'en ont pas besoin) ; le
        # superutilisateur garde l'accès (propriétaire), le monitor (postgres-exporter se connecte
        # à `postgres` par défaut) est regranté explicitement.
        _exec(cur, "REVOKE CONNECT ON DATABASE postgres FROM PUBLIC")
        _exec(cur, "GRANT CONNECT ON DATABASE postgres TO {}", names.monitor)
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
        cur.execute(_PITR_AGES_FUNCTION)
        _exec(cur, "REVOKE ALL ON FUNCTION public.geostudio_pitr_ages() FROM PUBLIC")
        _exec(cur, "GRANT EXECUTE ON FUNCTION public.geostudio_pitr_ages() TO {}", names.monitor)
        for ext in EXTENSIONS:  # avant Alembic : 0012 fait CREATE EXTENSION IF NOT EXISTS
            _exec(cur, "CREATE EXTENSION IF NOT EXISTS {}", ext)
        cur.execute(LEAKPROOF_OVERLAPS)
        defaults = (
            (names.migrator, "SELECT, INSERT, UPDATE, DELETE", "TABLES", names.app),
            (names.migrator, "USAGE, SELECT", "SEQUENCES", names.app),
            (names.app, "SELECT", "TABLES", names.cdc),  # tables de collection créées au runtime
        )
        # REV-461 : retiré des versions antérieures (toute table de plateforme lisible par le CDC).
        _exec(
            cur,
            "ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA public REVOKE SELECT ON TABLES FROM {}",
            names.migrator,
            names.cdc,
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


_EXTENSION_MEMBER = "EXISTS (SELECT 1 FROM pg_depend d WHERE d.objid = {oid} AND d.deptype = 'e')"


def classify_tables(
    cur: psycopg.Cursor, names: RoleNames
) -> tuple[dict[str, str], set[str], set[str], list[str]]:
    from app.db import core_table_names  # import tardif : le script se lance sans DATABASE_URL

    cur.execute(
        "SELECT c.relname, pg_get_userbyid(c.relowner) FROM pg_class c "
        "JOIN pg_namespace n ON n.oid = c.relnamespace "
        "WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p') AND NOT "
        + _EXTENSION_MEMBER.format(oid="c.oid")
    )
    owners = dict(cur.fetchall())
    known = set(core_table_names()) | {"alembic_version", "gs_procrastinate_migrations"}
    platform = {t for t in owners if t in known or t.startswith("procrastinate_")}
    collections: set[str] = set()
    if "collections" in owners:
        cur.execute("SELECT table_name FROM collections")
        for (table,) in cur.fetchall():
            collections |= {table, f"{table}__rejected"[:63]}
    collections = (collections & set(owners)) - platform
    foreign = sorted(set(owners) - platform - collections)
    return owners, platform, collections, foreign


def transfer_ownership(conn: psycopg.Connection, names: RoleNames) -> list[str]:
    """Idempotent. Privilèges posés table par table : une table étrangère (Keycloak hérité)
    n'est jamais grantée au runtime."""
    moved: list[str] = []
    with conn.cursor() as cur:
        owners, platform, collections, _ = classify_tables(cur, names)
        for table in sorted(platform):
            if owners[table] != names.migrator:
                _exec(cur, "ALTER TABLE public.{} OWNER TO {}", table, names.migrator)
                moved.append(table)
            if table in TRACKING_TABLES:
                _exec(cur, "REVOKE INSERT, UPDATE, DELETE ON public.{} FROM {}", table, names.app)
                _exec(cur, "GRANT SELECT ON public.{} TO {}", table, names.app)
            else:
                _exec(
                    cur, "GRANT SELECT, INSERT, UPDATE, DELETE ON public.{} TO {}", table, names.app
                )
            verb = "GRANT SELECT ON public.{} TO {}"
            if table not in CDC_PLATFORM_TABLES:
                verb = "REVOKE ALL ON public.{} FROM {}"
            _exec(cur, verb, table, names.cdc)
        for table in sorted(collections):
            if owners[table] != names.app:
                _exec(cur, "ALTER TABLE public.{} OWNER TO {}", table, names.app)
                moved.append(table)
            _exec(cur, "GRANT SELECT ON public.{} TO {}", table, names.cdc)
        cur.execute(
            "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public' AND c.relkind = 'S' AND pg_get_userbyid(c.relowner) = %s",
            (names.migrator,),
        )
        for (sequence,) in cur.fetchall():
            _exec(cur, "GRANT USAGE, SELECT ON SEQUENCE public.{} TO {}", sequence, names.app)
        cur.execute(
            "SELECT p.oid::regprocedure::text FROM pg_proc p "
            "JOIN pg_namespace n ON n.oid = p.pronamespace WHERE n.nspname = 'public' "
            "AND (p.proname LIKE 'procrastinate%%' OR p.proname = 'audit_log_guard') "
            "AND pg_get_userbyid(p.proowner) <> %s AND NOT "
            + _EXTENSION_MEMBER.format(oid="p.oid"),
            (names.migrator,),
        )
        for (signature,) in cur.fetchall():
            # `regprocedure::text` est déjà quoté par Postgres (catalogue, jamais une entrée).
            cur.execute(
                sql.SQL("ALTER FUNCTION " + signature + " OWNER TO {}").format(_id(names.migrator))
            )
        # `app_geo_limit(text)` est posée à l'exécution par le runtime (ensure_geo_limit_policy,
        # CREATE OR REPLACE) comme les tables de collections : sur une instance montée depuis
        # v0.2 (un seul rôle) elle appartient à l'ancien superutilisateur et tout import de
        # collection géométrique échoue en « must be owner of function ».
        cur.execute(
            "SELECT p.oid::regprocedure::text FROM pg_proc p "
            "JOIN pg_namespace n ON n.oid = p.pronamespace WHERE n.nspname = 'public' "
            "AND p.proname = 'app_geo_limit' AND pg_get_userbyid(p.proowner) <> %s AND NOT "
            + _EXTENSION_MEMBER.format(oid="p.oid"),
            (names.app,),
        )
        for (signature,) in cur.fetchall():
            cur.execute(
                sql.SQL("ALTER FUNCTION " + signature + " OWNER TO {}").format(_id(names.app))
            )
        cur.execute(
            "SELECT t.typname FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace "
            "LEFT JOIN pg_class c ON c.oid = t.typrelid WHERE n.nspname = 'public' "
            "AND t.typname LIKE 'procrastinate%%' AND (t.typtype = 'e' OR c.relkind = 'c') "
            "AND pg_get_userbyid(t.typowner) <> %s",
            (names.migrator,),
        )
        for (type_name,) in cur.fetchall():
            _exec(cur, "ALTER TYPE public.{} OWNER TO {}", type_name, names.migrator)
    return moved


def list_foreign_tables(conn: psycopg.Connection, names: RoleNames) -> list[str]:
    with conn.cursor() as cur:
        return classify_tables(cur, names)[3]


def _realm_state(conn: psycopg.Connection) -> tuple[bool, int]:
    """(realm `geostudio` présent, nombre de ses utilisateurs). L'import d'un realm étant
    transactionnel, la LIGNE du realm prouve que l'import est allé au bout (la table seule,
    créée par Liquibase avant l'import, ne le prouve pas)."""
    row = conn.execute(
        "SELECT to_regclass('public.realm'), to_regclass('public.user_entity')"
    ).fetchone()
    if row[0] is None:
        return False, 0
    realm = conn.execute("SELECT id FROM realm WHERE name = 'geostudio'").fetchone()
    if realm is None:
        return False, 0
    users = 0
    if row[1] is not None:
        users = conn.execute(
            "SELECT count(*) FROM user_entity "
            "WHERE service_account_client_link IS NULL AND realm_id = %s",
            (realm[0],),
        ).fetchone()[0]
    return True, users


def check_keycloak(conn: psycopg.Connection, superuser_url: str, names: RoleNames) -> int:
    """EXIT_LEGACY_KEYCLOAK si le realm `geostudio` v0.2 est dans la base applicative et qu'il
    n'est pas (complètement) dans la base `keycloak` : démarrer Keycloak réimporterait le realm
    à neuf avec de NOUVEAUX identifiants d'utilisateurs (= nouveaux `sub` OIDC, comptes du cœur
    orphelins). Une base `keycloak` non vide mais sans le realm (import interrompu, retour
    arrière) est signalée explicitement ; le déplacement reste rejouable (`--override false`
    n'ignore rien tant que le realm est absent)."""
    legacy, legacy_users = _realm_state(conn)
    if not legacy:
        return 0
    kc_url = psycopg.conninfo.make_conninfo(superuser_url, dbname=names.keycloak_db)
    with psycopg.connect(kc_url) as kc:
        migrated, kc_users = _realm_state(kc)
        partial = kc.execute("SELECT to_regclass('public.realm') IS NOT NULL").fetchone()[0]
    if migrated and (kc_users > 0 or legacy_users == 0):
        return 0
    if migrated:
        reason = "realm présent mais sans utilisateur alors que l'ancienne base en avait"
    elif partial:
        reason = "base `keycloak` non vide mais sans le realm `geostudio` (import interrompu ?)"
    else:
        reason = "base `keycloak` vide"
    print(
        f"Données Keycloak v0.2 trouvées dans la base applicative et {reason} : "
        "lancer scripts/keycloak-move-db.sh avant de démarrer Keycloak "
        "(docs/runbooks/2026-12-06-roles-postgres-et-base-keycloak.md).",
        file=sys.stderr,
    )
    return EXIT_LEGACY_KEYCLOAK


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    command = argv[0] if argv else "bootstrap"
    names = RoleNames()
    if command == "bootstrap":
        passwords = passwords_from_env()
        missing = [env for key, env in _ENV_VAR_BY_ROLE.items() if not passwords[key]]
        if missing:
            print("db-init : variable(s) vide(s) : " + ", ".join(missing), file=sys.stderr)
            return 2
    url = os.environ["CORE_DB_SUPERUSER_URL"].replace("postgresql+psycopg://", "postgresql://")
    with psycopg.connect(url, autocommit=True) as conn:
        if command == "bootstrap":
            bootstrap(conn, names, passwords)
            moved = transfer_ownership(conn, names)
            foreign = list_foreign_tables(conn, names)
            print(f"db-init : rôles à jour, {len(moved)} table(s) transférée(s).")
            if foreign:
                print("db-init : tables non classées (jamais grantées) : " + ", ".join(foreign))
            return 0
        if command == "check-keycloak":
            return check_keycloak(conn, url, names)
        if command == "list-foreign":
            for table in list_foreign_tables(conn, names):
                print(
                    f'DROP TABLE IF EXISTS public."{table}" CASCADE;' if "--sql" in argv else table
                )
            return 0
    print(
        "usage : python -m scripts.db_roles [bootstrap|check-keycloak|list-foreign [--sql]]",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
