# v0.4 couloir D : sécurité et identité, plan d'implémentation

> **Pour les agents d'exécution :** sous-skill OBLIGATOIRE : utiliser superpowers:subagent-driven-development (recommandé) ou superpowers:executing-plans pour exécuter ce plan tâche par tâche. Les étapes utilisent des cases à cocher (`- [ ]`) pour le suivi.

**Objectif :** passer les portes V6 (moindre privilège et identité) et la partie « en CI » de V7 (sécurité attestée,
auto-évaluée) de la feuille de route v1.0. Concrètement : rôles Postgres séparés, Keycloak sur sa propre base, realm durci,
état « désactivé » d'un compte qui révoque tout ce qui agit en son nom, extensions sans SRI refusées, DAST en CI,
matrice ASVS L2 et modèle de menace publiés.

**Architecture :** un script idempotent `core/scripts/db_roles.py`, lancé en superutilisateur par un service one-shot
`db-init` à chaque démarrage, crée les rôles (`geostudio_migrator` propriétaire, `geostudio_app` runtime
`NOSUPERUSER NOBYPASSRLS`, `geostudio_cdc`, `geostudio_monitor`, `keycloak` + base `keycloak`) et transfère la propriété
des objets d'une instance v0.2 existante. Le realm livré devient le realm durci (prod), les comptes de démo passent dans
un fichier d'utilisateurs monté en dev seulement. Le cœur gagne `users.disabled_at` (migration 0230), un service
`app.compliance.accounts` qui désactive et révoque, et une tâche périodique d'une minute qui lit l'état des comptes dans
Keycloak via un client de service. Le DAST est un `schemathesis` bloquant ajouté au job `stack-smoke`.

**Tech Stack :** Python 3.12, FastAPI, SQLAlchemy, psycopg 3, Alembic, procrastinate 3.9, httpx 0.28, PostgreSQL 16,
Keycloak 26.8.2 (`kcadm.sh`), React/TypeScript (Vitest, msw), docker compose, GitHub Actions, schemathesis 4.x.

## Global Constraints

- Décisions actées (feuille de route § 6) : **D1** instance dédiée par organisation, pas de RLS sur les tables de plateforme
  (la posture s'écrit dans `SECURITY.md` et `README.md`) ; **D10** auto-évaluation : DAST + ASVS L2 + modèle de menace,
  pas de pentest externe, sécurité déclarée « auto-évaluée ».
- Migrations : plage réservée **0230-0239**. Ce plan n'utilise que **0230**. `down_revision` = la tête Alembic au moment
  de l'exécution (`cd core && uv run alembic heads`), jamais deviné.
- Base de test du couloir : **`gs_v1_sec`** sur le postgis-test (`localhost:5433`). Création unique si absente :
  `psql postgresql://gis:gis@localhost:5433/postgres -c 'CREATE DATABASE gs_v1_sec'`.
- `$SCRATCH` = le répertoire scratchpad de la session de l'implémenteur. Commandes de test cœur :
  `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_sec uv run pytest tests/<fichier>.py -q --basetemp=$SCRATCH/pt-sec`
- Shell : `cd shell && npx vitest run src/<chemin>.test.tsx`. Jamais la suite complète, jamais `docker compose up`,
  jamais de build d'image. Un job CI se teste par `actionlint` + exécution locale du script.
- Noms de rôles Postgres, figés partout (compose, Helm, scripts, tests de déployabilité) : `geostudio_migrator`,
  `geostudio_app`, `geostudio_cdc`, `geostudio_monitor`, `keycloak` (base `keycloak`). Le superutilisateur reste `gis`
  (`POSTGRES_USER`) et n'est plus utilisé que par `postgis`, `db-init`, `keycloak-db-check` et `backup`.
- Variables d'environnement nouvelles : `PG_APP_PASSWORD`, `PG_MIGRATOR_PASSWORD`, `PG_CDC_PASSWORD`,
  `PG_MONITOR_PASSWORD`, `KC_DB_PASSWORD` (générées par `scripts/bootstrap-env.sh` et `scripts/install.sh`),
  `CORE_IDENTITY_SYNC_CLIENT_SECRET` (générée par `install.sh`), `CORE_DB_SUPERUSER_URL` (interne au compose, pas
  dans `.env`). Chacune : `.env.example` + `environment:` du bon service + règle de `core/tests/test_deployability.py`.
- Toute route ou modèle modifié : régénérer l'OpenAPI et les types TS (incantation de `CLAUDE.md` § Commandes). Toute
  route nouvelle : une ligne dans `docs/revue/inventaire-fonctionnalites.jsonl`.
- Piège n°3 : les CLI tierces (Keycloak `kc.sh`/`kcadm.sh`, schemathesis, image `edoburu/pgbouncer`) se vérifient
  contre la source réelle (`--help`, image, conteneur jetable), jamais contre ce plan. Corriger sans redemander, en le
  consignant dans le message de commit.
- Piège n°14 : chaque garde posée sur une surface se reporte sur ses jumelles (listées dans chaque tâche).
- Commits conventionnels en français, `git add` ciblé, message terminé par
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Prose française, code et identifiants en anglais.

## Fichiers partagés avec d'autres couloirs (insertions petites et localisées)

`docker-compose.yml`, `docker-compose.prod.yml`, `.env.example`, `CHANGELOG.md`, `docs/revue/2026-09-04-backlog.md`,
`docs/revue/inventaire-fonctionnalites.jsonl`, `scripts/install.sh` (aussi touché par le couloir « Entrée réseau »
OPS-01), `scripts/bootstrap-env.sh`, `.github/workflows/ci.yml` (job `stack-smoke`), `SECURITY.md` et `README.md`
(touchés par v0.2.1 SEC-10), `core/app/users/repository.py` (v0.2.1 SEC-06 y change le rôle par défaut),
`core/app/auth/dependency.py` (v0.2.1 SEC-07), `deploy/helm/geostudio/*`, `shell/src/api/types.ts`.
`shell/src/api/itemClient.ts` n'est pas touché (les méthodes vont dans `src/api/domains/identity.ts`).

## Carte des fichiers

| Fichier | Rôle | Tâches |
|---|---|---|
| `core/scripts/db_roles.py` (créé) | rôles, base Keycloak, transfert de propriété, garde Keycloak | 1, 2 |
| `core/tests/test_db_roles.py` (créé) | bootstrap + instance v0.2 simulée | 1, 2 |
| `core/tests/test_db_roles_runtime.py` (créé) | preuve d'intégration : installation neuve en rôle migrateur, RLS et garde d'audit sous le rôle runtime | 3 |
| `core/scripts/ensure_procrastinate_schema.py` | schéma procrastinate appliqué en rôle migrateur | 3 |
| `docker-compose.yml`, `docker-compose.prod.yml`, `.env.example`, `scripts/bootstrap-env.sh`, `core/Dockerfile`, `scripts/ci/stack-smoke.sh` | câblage des rôles | 4 |
| `scripts/keycloak-move-db.sh` (créé), `deploy/backup/{backup,restore}.sh`, `docs/runbooks/2026-12-06-roles-postgres-et-base-keycloak.md` (créé) | migration des données Keycloak v0.2, sauvegarde des 2 bases | 5 |
| `deploy/helm/geostudio/{values.yaml,templates/worker.yaml}` | Helm : rôles requis, migrateur pour le worker | 6 |
| `deploy/keycloak/geostudio-realm.json`, `deploy/keycloak/geostudio-users-0.json` (créé) | realm durci + utilisateurs de dev | 7 |
| `scripts/install.sh` | resynchronisation du realm, OTP admin, client de synchro | 8 |
| `core/alembic/versions/0230_user_disabled_state.py` (créé), `core/app/users/models.py` + 8 points de contrôle | état désactivé | 9 |
| `core/app/compliance/accounts.py` (créé), `core/app/compliance/routes.py` | désactiver/réactiver + révocation | 10 |
| `core/app/compliance/identity_sync.py` (créé), `core/app/compliance/jobs.py` | synchro Keycloak toutes les minutes | 11 |
| `shell/src/pages/UsersAdminPage.tsx`, `shell/src/api/domains/identity*.ts` | bouton Désactiver/Réactiver | 12 |
| `core/app/extensions/{schemas,routes}.py`, `shell/src/pages/AdminExtensionsPage.tsx` | SRI obligatoire | 13 |
| `scripts/ci/dast.sh` (créé), `docs/securite/modele-de-menace.md` (créé), `SECURITY.md`, `README.md` | DAST, modèle de menace, posture D1/D10 | 14 |
| `docs/securite/asvs-l2.md` (créé), `docs/securite/asvs-5.0.0-l2-ids.txt` (créé), `core/tests/test_security_docs.py` (créé) | matrice ASVS L2 | 14, 15 |

## Dépendances vers d'autres couloirs

- **v0.2.1** doit être fusionné avant : Martin sorti du compose par défaut (GEO-23), rôle par défaut configurable
  (SEC-06, même fonction `get_or_create_user` que la tâche 9), limiteur par sujet vérifié (SEC-07), `SECURITY.md` à jour
  (SEC-10), et CORE-14 (`statement_timeout` au niveau du rôle) : la tâche 1 reporte ces réglages de rôle sur
  `geostudio_app`.
- **v0.3 « Config typée »** (CORE-06) : si l'objet de settings validé existe à l'exécution, y déclarer
  `CORE_IDENTITY_SYNC_CLIENT_SECRET` au lieu d'un `os.environ.get` (tâche 11).
- **v0.4 « Release vérifiable »** (OPS-05) : reprendre la mention « sécurité auto-évaluée » de `SECURITY.md` dans le
  gabarit des notes de version quand il existera.
- **v0.4 « Entrée réseau »** (OPS-01) : réécrit `install.sh` ; les fonctions ajoutées ici (tâches 4, 5, 8) sont des
  blocs autonomes à replacer tels quels.

---

### Task 1 : script `db_roles` — création des rôles, de la base Keycloak et des privilèges par défaut

**Files:**
- Create: `core/scripts/db_roles.py`
- Create: `core/tests/test_db_roles.py`
- Modify: `core/Dockerfile:72-74` (liste blanche des scripts copiés)

**Interfaces:**
- Produces : `RoleNames` (dataclass gelée : `app`, `migrator`, `cdc`, `monitor`, `keycloak`, `keycloak_db`),
  `ATTRIBUTES: dict[str, str]`, `bootstrap(conn: psycopg.Connection, names: RoleNames, passwords: dict[str, str]) -> None`
  (clés de `passwords` = clés d'`ATTRIBUTES`), `passwords_from_env() -> dict[str, str]`, `main(argv: list[str] | None = None) -> int`,
  constantes `RLS_ROLES`, `EXTENSIONS`, `PUBLICATION`, `EXIT_LEGACY_KEYCLOAK = 3`.
- Fixture produite (réutilisée par les tâches 2 et 3) : `role_sandbox` dans `core/tests/test_db_roles.py`, qui rend un
  objet `Sandbox(url_for: Callable[[str, str], str], names: RoleNames, passwords: dict[str, str], admin_url: str, db: str)`.
- Constats : SEC-02 (partie création des rôles), OPS-15 (base Keycloak dédiée).

- [ ] **Step 1 : écrire le test rouge**

```python
# core/tests/test_db_roles.py
# SPDX-License-Identifier: Apache-2.0
"""SEC-02 : rôles Postgres à moindre privilège (core/scripts/db_roles.py).

Les rôles sont globaux au cluster : chaque test suffixe leurs noms (sessions concurrentes sur le
même postgis-test, piège SP-49) et les supprime en sortie."""

import re
import uuid
from dataclasses import dataclass
from typing import Callable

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
                conn.execute(
                    sa.text(
                        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                        "WHERE datname = :d AND pid <> pg_backend_pid()"
                    ),
                    {"d": database},
                )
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
        assert _scalar(
            role_sandbox.admin_url, "SELECT pg_has_role(%s, %s, 'MEMBER')", (n.app, rls)
        )
        assert _scalar(
            role_sandbox.admin_url, "SELECT pg_has_role(%s, %s, 'USAGE WITH ADMIN OPTION')", (n.migrator, rls)
        )


def test_keycloak_has_its_own_database_and_no_access_to_the_app_database(role_sandbox):
    _bootstrap(role_sandbox)
    n = role_sandbox.names
    assert _scalar(
        role_sandbox.url_for(n.keycloak, n.keycloak_db), "SELECT current_database()"
    ) == n.keycloak_db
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
    for var in ("PG_APP_PASSWORD", "PG_MIGRATOR_PASSWORD", "PG_CDC_PASSWORD", "PG_MONITOR_PASSWORD", "KC_DB_PASSWORD"):
        monkeypatch.delenv(var, raising=False)
    assert db_roles.main(["bootstrap"]) == 2
    err = capsys.readouterr().err
    assert "PG_APP_PASSWORD" in err


def test_attribute_fragments_never_grant_superuser_powers_to_the_runtime():
    assert "NOSUPERUSER" in db_roles.ATTRIBUTES["app"] and "NOBYPASSRLS" in db_roles.ATTRIBUTES["app"]
    assert "NOSUPERUSER" in db_roles.ATTRIBUTES["migrator"] and "NOBYPASSRLS" in db_roles.ATTRIBUTES["migrator"]
    assert not re.search(r"(?<!NO)SUPERUSER", " ".join(db_roles.ATTRIBUTES.values()))
```

Note : `main` sur `bootstrap` sans mots de passe doit sortir 2 **avant** d'ouvrir une connexion ; `monkeypatch.setenv`
de l'URL sert seulement à ne pas lever `KeyError`.

- [ ] **Step 2 : lancer le test, constater l'échec**

Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_sec uv run pytest tests/test_db_roles.py -q --basetemp=$SCRATCH/pt-sec`
Attendu : ÉCHEC à la collecte, `ModuleNotFoundError: No module named 'scripts.db_roles'`.

- [ ] **Step 3 : écrire l'implémentation minimale**

```python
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
        _exec(cur, "GRANT CONNECT, CREATE, TEMPORARY ON DATABASE {} TO {}, {}", db, names.migrator, names.app)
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
                + privileges + " ON " + kind + " TO {}",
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
    print("usage : python -m scripts.db_roles [bootstrap|check-keycloak|list-foreign [--sql]]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
```

Si v0.2.1 (CORE-14) a posé des réglages au niveau du rôle `gis` (`grep -rn "ALTER ROLE" core deploy scripts`), les
reporter sur `names.app` dans `bootstrap` par `_exec(cur, "ALTER ROLE {} SET statement_timeout = '…'", names.app)`
avec les **mêmes valeurs**, et ajouter l'assertion correspondante dans `test_bootstrap_is_idempotent_and_resyncs_passwords`
(`SELECT setconfig FROM pg_db_role_setting …`).

`core/Dockerfile` : ajouter `scripts/db_roles.py` à la liste blanche (ligne `COPY scripts/__init__.py …`) :

```dockerfile
COPY scripts/__init__.py scripts/ensure_procrastinate_schema.py scripts/healthcheck_worker_stalled.py \
     scripts/healthcheck_cdc.py scripts/rotate_secrets_master_key.py scripts/seed_demo.py \
     scripts/backfill_item_bbox.py scripts/db_roles.py ./scripts/
```

- [ ] **Step 4 : falsification**

Remplacer temporairement `_LEAST` par `"NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION BYPASSRLS"` : 
`test_runtime_and_migrator_are_least_privilege` doit échouer (`(f,t,f,f,f)`). Retirer la ligne
`REVOKE ALL ON DATABASE {} FROM PUBLIC` sur la base applicative : `test_keycloak_has_its_own_database…` doit échouer.
Remettre les deux.

- [ ] **Step 5 : lancer les tests, constater le vert**

Run : même commande qu'au Step 2. Attendu : `8 passed`.

- [ ] **Step 6 : commit**

```bash
git add core/scripts/db_roles.py core/tests/test_db_roles.py core/Dockerfile
git commit -m "feat(core): rôles Postgres à moindre privilège et base Keycloak dédiée (db_roles)

SEC-02, OPS-15 : runtime NOSUPERUSER NOBYPASSRLS, migrateur propriétaire, CDC en
réplication, moniteur pg_monitor, Keycloak sur sa base sans accès à gis.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2 : transfert de propriété d'une instance v0.2 et garde des données Keycloak

**Files:**
- Modify: `core/scripts/db_roles.py` (ajouts)
- Modify: `core/tests/test_db_roles.py` (ajouts)

**Interfaces:**
- Consumes : `RoleNames`, `bootstrap`, fixture `role_sandbox` (tâche 1) ; `app.db.core_table_names()` ;
  `tests.test_migrations_p09._cfg`, `_seed_base`.
- Produces : `classify_tables(cur, names) -> tuple[dict[str, str], set[str], set[str], list[str]]`
  (propriétaires, tables de plateforme, tables de collection, tables étrangères),
  `transfer_ownership(conn, names) -> list[str]` (tables déplacées),
  `list_foreign_tables(conn, names) -> list[str]`,
  `check_keycloak(conn, superuser_url: str, names) -> int` (0 ou `EXIT_LEGACY_KEYCLOAK`),
  sous-commandes `check-keycloak` et `list-foreign [--sql]` ; `bootstrap` enchaîne `transfer_ownership`.
- Constats : SEC-02 (montée de version d'une instance en place).

Une instance v0.2 a toutes ses tables (plateforme, collections, procrastinate, **et Keycloak**) dans `gis.public`,
propriété de `gis`. Le transfert ne touche que ce qu'il sait classer : tables de plateforme (`core_table_names()` +
`alembic_version` + `procrastinate_*`) vers le migrateur, tables de collection (`collections.table_name` et leur
`__rejected`) vers le runtime, fonctions/types `procrastinate*` et `audit_log_guard` vers le migrateur. Tout le reste est
« étranger » (tables Keycloak héritées, tables de démo `sql/init.sql`) : jamais transféré, jamais granté, seulement listé.
Les privilèges sont posés **table par table**, jamais `ON ALL TABLES` : les tables Keycloak héritées restent inaccessibles
au runtime.

- [ ] **Step 1 : écrire le test rouge**

Ajouter à `core/tests/test_db_roles.py` :

```python
import os

from alembic import command
from scripts.ensure_procrastinate_schema import ensure_schema
from tests.test_migrations_p09 import _cfg, _seed_base


@pytest.fixture()
def legacy_v02_instance(role_sandbox, monkeypatch):
    """Instance v0.2 simulée : tout appartient au superutilisateur, Keycloak dans la même base."""
    superuser = role_sandbox.url_for(make_url(role_sandbox.admin_url).username)
    monkeypatch.setenv("CORE_MIGRATION_DATABASE_URL", superuser)
    monkeypatch.setenv("DATABASE_URL", superuser)
    with psycopg.connect(role_sandbox.admin_url, autocommit=True) as conn:
        for ext in db_roles.EXTENSIONS:
            conn.execute(f"CREATE EXTENSION IF NOT EXISTS {ext}")
    command.upgrade(_cfg(), "head")
    ensure_schema(role_sandbox.admin_url)
    eng = sa.create_engine(superuser)
    with eng.begin() as conn:
        _seed_base(conn)
        conn.execute(sa.text("CREATE TABLE legacy_coll (id serial PRIMARY KEY, tenant_id text NOT NULL)"))
        conn.execute(
            sa.text(
                "INSERT INTO collections (id, tenant_id, owner_id, table_name, title, pk_column) "
                "VALUES ('legacy_coll', 't1', 'u1', 'legacy_coll', 'L', 'id')"
            )
        )
        conn.execute(sa.text("CREATE TABLE realm (id varchar(36) PRIMARY KEY, name varchar(255))"))
        conn.execute(sa.text("CREATE TABLE databasechangelog (id varchar(255))"))
    eng.dispose()
    return role_sandbox


def _owner(url: str, table: str) -> str:
    return _scalar(url, "SELECT tableowner FROM pg_tables WHERE schemaname='public' AND tablename=%s", (table,))


def test_transfer_moves_platform_to_migrator_and_collections_to_runtime(legacy_v02_instance):
    sb = legacy_v02_instance
    _bootstrap(sb)
    with psycopg.connect(sb.admin_url, autocommit=True) as conn:
        moved = db_roles.transfer_ownership(conn, sb.names)
    assert {"items", "audit_log", "procrastinate_jobs", "alembic_version", "legacy_coll"} <= set(moved)
    assert _owner(sb.admin_url, "items") == sb.names.migrator
    assert _owner(sb.admin_url, "procrastinate_jobs") == sb.names.migrator
    assert _owner(sb.admin_url, "legacy_coll") == sb.names.app
    assert _scalar(
        sb.admin_url,
        "SELECT pg_get_userbyid(proowner) FROM pg_proc WHERE proname = 'audit_log_guard'",
    ) == sb.names.migrator
    assert _scalar(
        sb.admin_url,
        "SELECT pg_get_userbyid(typowner) FROM pg_type WHERE typname = 'procrastinate_job_status'",
    ) == sb.names.migrator


def test_transfer_never_grants_the_runtime_on_foreign_tables(legacy_v02_instance):
    sb = legacy_v02_instance
    _bootstrap(sb)
    with psycopg.connect(sb.admin_url, autocommit=True) as conn:
        db_roles.transfer_ownership(conn, sb.names)
        assert db_roles.list_foreign_tables(conn, sb.names) == ["databasechangelog", "realm"]
    assert _owner(sb.admin_url, "realm") != sb.names.migrator
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        _scalar(sb.url_for(sb.names.app), "SELECT count(*) FROM realm")


def test_runtime_can_write_platform_tables_after_transfer(legacy_v02_instance):
    sb = legacy_v02_instance
    _bootstrap(sb)
    with psycopg.connect(sb.admin_url, autocommit=True) as conn:
        db_roles.transfer_ownership(conn, sb.names)
    with psycopg.connect(_plain(sb.url_for(sb.names.app))) as conn:
        conn.execute("UPDATE users SET first_name = 'x' WHERE id = 'u1'")
        conn.execute(
            "INSERT INTO procrastinate_jobs (queue_name, task_name) VALUES ('etl', 'sec.test')"
        )
        assert conn.execute("SELECT count(*) FROM legacy_coll").fetchone()[0] == 0


def test_transfer_is_idempotent(legacy_v02_instance):
    sb = legacy_v02_instance
    _bootstrap(sb)
    with psycopg.connect(sb.admin_url, autocommit=True) as conn:
        db_roles.transfer_ownership(conn, sb.names)
        assert db_roles.transfer_ownership(conn, sb.names) == []


def test_check_keycloak_blocks_when_legacy_tables_exist_and_target_is_empty(legacy_v02_instance):
    sb = legacy_v02_instance
    _bootstrap(sb)
    with psycopg.connect(sb.admin_url, autocommit=True) as conn:
        assert db_roles.check_keycloak(conn, sb.admin_url, sb.names) == db_roles.EXIT_LEGACY_KEYCLOAK
    kc_url = _plain(sb.url_for(sb.names.keycloak, sb.names.keycloak_db))
    with psycopg.connect(kc_url, autocommit=True) as kc:
        kc.execute("CREATE TABLE realm (id varchar(36) PRIMARY KEY)")
    with psycopg.connect(sb.admin_url, autocommit=True) as conn:
        assert db_roles.check_keycloak(conn, sb.admin_url, sb.names) == 0


def test_check_keycloak_passes_on_a_fresh_install(role_sandbox):
    _bootstrap(role_sandbox)
    with psycopg.connect(role_sandbox.admin_url, autocommit=True) as conn:
        assert db_roles.check_keycloak(conn, role_sandbox.admin_url, role_sandbox.names) == 0
```

Si l'INSERT de `collections` échoue sur une colonne `NOT NULL` sans défaut serveur, ajouter la colonne et sa valeur
dans la requête (lire `core/app/collections/models.py` et la migration qui l'a créée), jamais modifier le modèle.

- [ ] **Step 2 : lancer le test, constater l'échec**

Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_sec uv run pytest tests/test_db_roles.py -q --basetemp=$SCRATCH/pt-sec -k "transfer or check_keycloak or runtime_can_write"`
Attendu : ÉCHEC, `AttributeError: module 'scripts.db_roles' has no attribute 'transfer_ownership'`.

- [ ] **Step 3 : implémentation**

Ajouter à `core/scripts/db_roles.py` (avant `main`) :

```python
_EXTENSION_MEMBER = (
    "EXISTS (SELECT 1 FROM pg_depend d WHERE d.objid = {oid} AND d.deptype = 'e')"
)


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
    known = set(core_table_names()) | {"alembic_version"}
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
            _exec(cur, "GRANT SELECT, INSERT, UPDATE, DELETE ON public.{} TO {}", table, names.app)
            _exec(cur, "GRANT SELECT ON public.{} TO {}", table, names.cdc)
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


def check_keycloak(conn: psycopg.Connection, superuser_url: str, names: RoleNames) -> int:
    """EXIT_LEGACY_KEYCLOAK si les données Keycloak v0.2 sont encore dans la base applicative et
    que la base `keycloak` est vide : démarrer Keycloak réimporterait le realm à neuf avec de
    NOUVEAUX identifiants d'utilisateurs (= nouveaux `sub` OIDC, comptes du cœur orphelins)."""
    with conn.cursor() as cur:
        cur.execute("SELECT to_regclass('public.realm') IS NOT NULL")
        legacy = cur.fetchone()[0]
    if not legacy:
        return 0
    kc_url = psycopg.conninfo.make_conninfo(superuser_url, dbname=names.keycloak_db)
    with psycopg.connect(kc_url) as kc:
        migrated = kc.execute("SELECT to_regclass('public.realm') IS NOT NULL").fetchone()[0]
    if migrated:
        return 0
    print(
        "Données Keycloak v0.2 trouvées dans la base applicative et base `keycloak` vide : "
        "lancer scripts/keycloak-move-db.sh avant de démarrer Keycloak "
        "(docs/runbooks/2026-12-06-roles-postgres-et-base-keycloak.md).",
        file=sys.stderr,
    )
    return EXIT_LEGACY_KEYCLOAK
```

Ajouter `import psycopg.conninfo` en tête. Dans `main`, remplacer le bloc `with psycopg.connect(...)` par :

```python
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
                print(f'DROP TABLE IF EXISTS public."{table}" CASCADE;' if "--sql" in argv else table)
            return 0
```

- [ ] **Step 4 : falsification**

Remplacer temporairement la boucle `for table in sorted(platform)` par un `GRANT … ON ALL TABLES IN SCHEMA public TO app` :
`test_transfer_never_grants_the_runtime_on_foreign_tables` doit échouer (lecture de `realm` réussie). Remettre.

- [ ] **Step 5 : vert**

Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_sec uv run pytest tests/test_db_roles.py -q --basetemp=$SCRATCH/pt-sec`
Attendu : `14 passed`.

- [ ] **Step 6 : commit**

```bash
git add core/scripts/db_roles.py core/tests/test_db_roles.py
git commit -m "feat(core): transfert de propriété d'une instance v0.2 et garde des données Keycloak

SEC-02 : tables de plateforme au migrateur, collections au runtime, tables
étrangères jamais grantées ; check-keycloak refuse un réimport à neuf.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3 : preuve d'intégration — installation neuve en rôle migrateur, RLS et garde d'audit sous le rôle runtime

**Files:**
- Create: `core/tests/test_db_roles_runtime.py`
- Modify: `core/scripts/ensure_procrastinate_schema.py:97-100` (`main`)
- Modify (seulement si le test le révèle) : toute migration ou tout code qui exige un superutilisateur ; chaque
  correctif est consigné dans le message de commit.

**Interfaces:**
- Consumes : fixture `role_sandbox`, `bootstrap`, `RoleNames` (tâche 1) ; `app.collections.ddl.apply_collection_ddl` ;
  `app.features.rls.rls_scope(session, tenant_id, *, masked=False, geo_limits=None)` ; `app.audit.writer.write_audit` ;
  `scripts.ensure_procrastinate_schema.ensure_schema(conninfo: str) -> list[str]`.
- Produces : `ensure_procrastinate_schema.main()` lit `CORE_MIGRATION_DATABASE_URL` puis `DATABASE_URL`.
- Constats : SEC-02 (« la RLS et le trigger append-only sont contournables par le rôle de l'application »).

Ce que ce test prouve, et ce qu'il ne prouve pas (à recopier dans la docstring) : aujourd'hui `rls_scope` fait
`SET LOCAL ROLE gis_rls` depuis le superutilisateur, ce qui applique déjà la RLS **dans** le scope ; ce qui était
contournable, c'est tout le reste (le superutilisateur ignore la RLS, peut désactiver le trigger d'`audit_log`, lire
la base Keycloak). Le test prouve : (1) une installation neuve s'applique entièrement en rôle migrateur non
superutilisateur ; (2) `SET ROLE gis_rls` fonctionne depuis le runtime non superutilisateur (régression réelle possible :
l'appartenance au rôle est désormais requise) et isole les tenants ; (3) le runtime ne peut ni désactiver la garde
d'`audit_log`, ni supprimer la table, ni créer de rôle, ni ouvrir la base Keycloak ; (4) le CDC lit toutes les lignes.
Limite assumée (D1) : hors `rls_scope`, le runtime reste propriétaire des tables de collection qu'il crée, donc non
soumis à leur RLS (pas de `FORCE ROW LEVEL SECURITY` : le code système lit ces tables en entier) ; la RLS des tables de
plateforme est post-1.0.

- [ ] **Step 1 : écrire le test rouge**

```python
# core/tests/test_db_roles_runtime.py
# SPDX-License-Identifier: Apache-2.0
"""SEC-02 : preuve d'intégration du moindre privilège (voir la docstring de la tâche 3 du plan
docs/superpowers/plans/2026-12-06-v04-d-securite-identite.md : ce qui est prouvé, et la limite
assumée sur les tables de collection hors rls_scope)."""

import uuid

import psycopg
import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session

from alembic import command
from app.audit.writer import write_audit
from app.collections.ddl import apply_collection_ddl
from app.features.rls import rls_scope
from scripts import db_roles
from scripts.ensure_procrastinate_schema import ensure_schema
from tests.test_db_roles import _plain, role_sandbox  # noqa: F401  (fixture)
from tests.test_migrations_p09 import _cfg, _seed_base

pytestmark = pytest.mark.postgis


@pytest.fixture()
def fresh_install(role_sandbox, monkeypatch):  # noqa: F811
    sb = role_sandbox
    with psycopg.connect(sb.admin_url, autocommit=True) as conn:
        db_roles.bootstrap(conn, sb.names, sb.passwords)
    migrator = sb.url_for(sb.names.migrator)
    monkeypatch.setenv("CORE_MIGRATION_DATABASE_URL", migrator)
    monkeypatch.setenv("DATABASE_URL", migrator)
    command.upgrade(_cfg(), "head")  # installation neuve entière, en rôle NON superutilisateur
    ensure_schema(_plain(migrator))
    with sa.create_engine(migrator).begin() as conn:
        _seed_base(conn)
    with psycopg.connect(sb.admin_url, autocommit=True) as conn:
        db_roles.transfer_ownership(conn, sb.names)
    return sb


def _app_session(sb) -> Session:
    return Session(sa.create_engine(sb.url_for(sb.names.app)))


def test_runtime_is_neither_superuser_nor_bypassrls(fresh_install):
    with _app_session(fresh_install) as s:
        row = s.execute(
            sa.text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")
        ).one()
    assert tuple(row) == (False, False)


def test_rls_scope_isolates_tenants_from_the_non_superuser_runtime(fresh_install):
    with _app_session(fresh_install) as s:
        s.execute(sa.text("CREATE TABLE public.sec_coll (id serial PRIMARY KEY, tenant_id text NOT NULL, name text)"))
        apply_collection_ddl(s, "sec_coll", tenant_id="t1")
        s.execute(sa.text("INSERT INTO sec_coll (tenant_id, name) VALUES ('t1', 'a'), ('t2', 'b')"))
        s.commit()
        with rls_scope(s, "t1", geo_limits=None):
            assert s.execute(sa.text("SELECT count(*) FROM sec_coll")).scalar_one() == 1
        s.commit()
        with pytest.raises(sa.exc.DBAPIError, match="row-level security"):
            with rls_scope(s, "t1", geo_limits=None):
                s.execute(sa.text("INSERT INTO sec_coll (tenant_id, name) VALUES ('t2', 'x')"))
        s.rollback()


def test_runtime_cannot_disable_or_drop_the_audit_guard(fresh_install):
    with _app_session(fresh_install) as s:
        write_audit(
            s, tenant_id="t1", actor_id="u1", actor_kind="user", action="sec.test",
            object_type="test", object_id="1", payload={},
        )
        s.commit()
        with pytest.raises(sa.exc.DBAPIError, match="append-only"):
            s.execute(sa.text("UPDATE audit_log SET action = 'tampered'"))
        s.rollback()
        for statement in (
            "ALTER TABLE audit_log DISABLE TRIGGER audit_log_guard",
            "DROP TABLE audit_log",
            "TRUNCATE audit_log",
            "CREATE ROLE sec_intruder",
        ):
            with pytest.raises(sa.exc.ProgrammingError, match="permission denied|must be owner"):
                s.execute(sa.text(statement))
            s.rollback()


def test_runtime_cannot_open_the_keycloak_database(fresh_install):
    sb = fresh_install
    with pytest.raises(psycopg.OperationalError, match="permission denied"):
        psycopg.connect(_plain(sb.url_for(sb.names.app, sb.names.keycloak_db))).close()


def test_cdc_role_reads_every_tenant(fresh_install):
    sb = fresh_install
    with _app_session(sb) as s:
        s.execute(sa.text("CREATE TABLE public.sec_cdc (id serial PRIMARY KEY, tenant_id text NOT NULL)"))
        apply_collection_ddl(s, "sec_cdc", tenant_id="t1")
        s.execute(sa.text("INSERT INTO sec_cdc (tenant_id) VALUES ('t1'), ('t2')"))
        s.commit()
    with psycopg.connect(_plain(sb.url_for(sb.names.cdc))) as conn:
        assert conn.execute("SELECT count(*) FROM sec_cdc").fetchone()[0] == 2
        assert conn.execute("SELECT count(*) FROM collections").fetchone()[0] >= 0


def test_cdc_role_can_create_a_logical_slot(fresh_install):
    sb = fresh_install
    with psycopg.connect(_plain(sb.url_for(sb.names.cdc)), autocommit=True) as conn:
        if conn.execute("SHOW wal_level").fetchone()[0] != "logical":
            pytest.skip("postgis-test sans wal_level=logical")
        slot = f"sec_{uuid.uuid4().hex[:8]}"
        conn.execute("SELECT pg_create_logical_replication_slot(%s, 'wal2json')", (slot,))
        conn.execute("SELECT pg_drop_replication_slot(%s)", (slot,))


def test_procrastinate_schema_uses_the_migration_url(monkeypatch, fresh_install):
    from scripts import ensure_procrastinate_schema

    seen = {}
    monkeypatch.setattr(ensure_procrastinate_schema, "ensure_schema", lambda url: seen.setdefault("url", url) and [])
    monkeypatch.setenv("CORE_MIGRATION_DATABASE_URL", "postgresql+psycopg://m:p@h/db")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://a:p@h/db")
    ensure_procrastinate_schema.main()
    assert seen["url"] == "postgresql://m:p@h/db"
```

- [ ] **Step 2 : lancer le test, constater l'échec**

Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_sec uv run pytest tests/test_db_roles_runtime.py -q --basetemp=$SCRATCH/pt-sec`
Attendu : au moins `test_procrastinate_schema_uses_the_migration_url` en ÉCHEC (`seen["url"]` vaut l'URL de
`DATABASE_URL`). Noter tout autre échec : c'est une migration ou un chemin de code qui exige un superutilisateur.

- [ ] **Step 3 : implémentation**

`core/scripts/ensure_procrastinate_schema.py` :

```python
def main() -> None:
    # SEC-02 : le schéma procrastinate appartient au migrateur (le runtime n'a que le DML).
    raw = os.environ.get("CORE_MIGRATION_DATABASE_URL") or os.environ["DATABASE_URL"]
    database_url = raw.replace("postgresql+psycopg://", "postgresql://")
    applied = ensure_schema(database_url)
    print(f"procrastinate: schéma à jour ({len(applied)} migration(s) appliquée(s)).")
```

Pour chaque autre échec du Step 2 : lire l'erreur, corriger à la racine (jamais en accordant un attribut
superutilisateur au rôle). Cas attendus et correctif :
- `permission denied to create extension` : l'extension manque à `db_roles.EXTENSIONS` ; l'y ajouter.
- `must have admin option on role "gis_rls"` : vérifier que `bootstrap` a bien tourné avant Alembic dans la fixture.
- `must be owner of publication` : `add_table_to_publication` appelé avant le transfert de propriété ; la publication
  doit appartenir au runtime (tâche 1).

- [ ] **Step 4 : falsification**

Commenter dans `bootstrap` la boucle qui fait `GRANT gis_rls TO app` : `test_rls_scope_isolates_tenants…` doit échouer
(`permission denied to set role "gis_rls"`). Remettre. Passer temporairement l'URL `CORE_MIGRATION_DATABASE_URL` de la
fixture au superutilisateur : `test_runtime_cannot_disable_or_drop_the_audit_guard` reste vert (le runtime n'est pas
propriétaire) ; c'est attendu, la falsification utile est la première.

- [ ] **Step 5 : vert**

Run : même commande qu'au Step 2, puis `uv run pytest tests/test_ensure_procrastinate_schema.py -q --basetemp=$SCRATCH/pt-sec` (même préfixe d'environnement).
Attendu : tout vert (le test de slot peut être `skipped`).

- [ ] **Step 6 : commit**

```bash
git add core/tests/test_db_roles_runtime.py core/scripts/ensure_procrastinate_schema.py
git commit -m "test(core): preuve d'intégration du moindre privilège en base

SEC-02 : installation neuve en rôle migrateur, RLS par rls_scope depuis le
runtime non superutilisateur, garde d'audit_log indésactivable, base Keycloak
fermée, CDC en lecture globale ; schéma procrastinate en rôle migrateur.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4 : câblage compose des rôles, service `db-init` et règles de déployabilité

**Files:**
- Modify: `docker-compose.yml` (services `postgis`, `pgbouncer`, `core`, `worker`, `export-worker`, `cdc-worker`,
  `postgres-exporter`, `keycloak`, `martin` s'il existe encore après v0.2.1 ; nouveaux services `db-init`,
  `keycloak-db-check`)
- Modify: `docker-compose.prod.yml` (images de `db-init`/`keycloak-db-check`)
- Modify: `.env.example`, `scripts/bootstrap-env.sh`, `scripts/install.sh` (`ensure_hmac_secrets`),
  `.github/workflows/ci.yml` (`.env` de `stack-smoke`), `scripts/ci/stack-smoke.sh`
- Test: `core/tests/test_deployability.py` (règles ajoutées), `core/tests/test_install_script.py` (un test)

**Interfaces:**
- Consumes : `python -m scripts.db_roles bootstrap|check-keycloak` (tâches 1-2).
- Produces : services `db-init` et `keycloak-db-check` (one-shot), que les tâches 5 et 8 référencent.
- Constats : SEC-02 (« Règle `test_deployability` qui l'asserte »), § 5 du rapport 02 (`start-dev` interdit en prod).

- [ ] **Step 1 : écrire les tests rouges**

Ajouter en fin de `core/tests/test_deployability.py` :

```python
# ─── SEC-02 : moindre privilège en base (v0.4, couloir D) ───────────────────────

SUPERUSER_CLIENTS = {"postgis", "db-init", "keycloak-db-check", "backup"}
DB_CONSUMERS = ("core", "worker", "export-worker", "cdc-worker", "pgbouncer", "keycloak")
ROLE_PASSWORD_VARS = (
    "PG_APP_PASSWORD",
    "PG_MIGRATOR_PASSWORD",
    "PG_CDC_PASSWORD",
    "PG_MONITOR_PASSWORD",
    "KC_DB_PASSWORD",
)


def _merged_services() -> dict:
    merged = {name: dict(svc) for name, svc in services(BASE).items()}
    for name, svc in services(PROD).items():
        env = dict((merged.get(name) or {}).get("environment") or {})
        env.update(svc.get("environment") or {})
        merged.setdefault(name, {}).update(svc)
        merged[name]["environment"] = env
    return merged


def _env(service: dict) -> dict:
    env = service.get("environment") or {}
    if isinstance(env, list):
        env = dict(item.split("=", 1) for item in env)
    return {k: str(v) for k, v in env.items()}


def test_only_bootstrap_services_connect_as_the_postgres_superuser():
    """SEC-02 : le superutilisateur `gis` (POSTGRES_USER) ne sert plus qu'à l'initialisation."""
    offenders = []
    for path in (BASE, PROD):
        for name, svc in services(path).items():
            if name in SUPERUSER_CLIENTS:
                continue
            for key, value in _env(svc).items():
                if "://gis:" in value or (key in ("KC_DB_USERNAME", "DB_USER") and value == "gis"):
                    offenders.append(f"{path.name}:{name}.{key}")
    assert offenders == [], offenders


def test_runtime_services_use_the_least_privilege_roles():
    s = services(BASE)
    for name in ("core", "worker", "export-worker"):
        assert "://geostudio_app:${PG_APP_PASSWORD}@pgbouncer:6432/gis" in _env(s[name])["DATABASE_URL"], name
    for name in ("core", "worker"):
        assert "://geostudio_migrator:${PG_MIGRATOR_PASSWORD}@postgis:5432/gis" in _env(s[name])[
            "CORE_MIGRATION_DATABASE_URL"
        ], name
    assert _env(s["cdc-worker"])["CDC_DATABASE_URL"].startswith(
        "postgresql://geostudio_cdc:${PG_CDC_PASSWORD}@postgis:5432/gis"
    )
    assert _env(s["pgbouncer"])["DB_USER"] == "geostudio_app"
    assert "geostudio_monitor" in _env(s["postgres-exporter"])["DATA_SOURCE_NAME"]


def test_keycloak_has_its_own_database_and_role():
    env = _env(services(BASE)["keycloak"])
    assert env["KC_DB_URL"] == "jdbc:postgresql://postgis:5432/keycloak"
    assert env["KC_DB_USERNAME"] == "keycloak"
    assert env["KC_DB_PASSWORD"] == "${KC_DB_PASSWORD}"


def test_db_consumers_wait_for_db_init():
    s = services(BASE)
    for name in DB_CONSUMERS:
        deps = s[name].get("depends_on") or {}
        assert isinstance(deps, dict), f"{name}: depends_on doit être un mapping"
        target = "keycloak-db-check" if name == "keycloak" else "db-init"
        assert deps.get(target, {}).get("condition") == "service_completed_successfully", name
    assert (s["keycloak-db-check"].get("depends_on") or {}).get("db-init", {}).get(
        "condition"
    ) == "service_completed_successfully"


def test_db_init_services_are_one_shot_and_run_the_roles_script():
    s = services(BASE)
    for name, sub in (("db-init", "bootstrap"), ("keycloak-db-check", "check-keycloak")):
        assert s[name].get("restart") in (None, "no"), name
        assert s[name]["command"] == ["python", "-m", "scripts.db_roles", sub], name
        assert _env(s[name])["CORE_DB_SUPERUSER_URL"] == "postgresql://gis:${PG_PASSWORD}@postgis:5432/gis"
    for var in ROLE_PASSWORD_VARS:
        assert _env(s["db-init"])[var] == "${" + var + "}", var
    assert "scripts/db_roles.py" in (REPO / "core/Dockerfile").read_text()


def test_role_passwords_are_generated_by_both_installers():
    bootstrap_sh = BOOTSTRAP_ENV_SH.read_text()
    install_sh = INSTALL_SH.read_text()
    for var in ROLE_PASSWORD_VARS:
        assert var in bootstrap_sh, f"bootstrap-env.sh ne génère pas {var}"
        assert var in install_sh, f"install.sh ne génère pas {var}"


def test_prod_keycloak_never_runs_start_dev():
    """§ 5 du rapport 02 : `start-dev` reste dans le compose de dev, jamais en production."""
    command = " ".join(services(PROD)["keycloak"]["command"])
    assert "kc.sh start " in command and "start-dev" not in command


def test_stack_smoke_env_defines_the_role_passwords():
    ci = (REPO / ".github/workflows/ci.yml").read_text()
    for var in ROLE_PASSWORD_VARS:
        assert f"{var}=" in ci, var
```

Ajouter à `core/tests/test_install_script.py` :

```python
def test_install_generates_the_database_role_passwords(install_workdir, fake_bin_path):
    """SEC-02 : un .env antérieur à la v0.4 n'a pas les mots de passe des rôles séparés."""
    result, _ = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    values = dict(
        line.split("=", 1) for line in (install_workdir / ".env").read_text().splitlines() if "=" in line
    )
    for var in ("PG_APP_PASSWORD", "PG_MIGRATOR_PASSWORD", "PG_CDC_PASSWORD", "PG_MONITOR_PASSWORD", "KC_DB_PASSWORD"):
        assert len(values[var]) >= 32 and values[var].isalnum(), var
```

- [ ] **Step 2 : lancer les tests, constater l'échec**

Run : `cd core && uv run pytest tests/test_deployability.py tests/test_install_script.py -q --basetemp=$SCRATCH/pt-sec -k "superuser or least_privilege or own_database or db_init or role_passwords or start_dev or stack_smoke_env or database_role"`
Attendu : 9 ÉCHECS (`KeyError: 'db-init'`, offenders non vides…).

- [ ] **Step 3 : implémentation**

`docker-compose.yml` — ajouter, juste après le service `pgbouncer` :

```yaml
  # SEC-02 : rôles Postgres à moindre privilège (core/scripts/db_roles.py). One-shot, rejoué à
  # chaque `up` (idempotent) : crée les rôles, la base `keycloak`, et transfère la propriété des
  # objets d'une instance v0.2. Seul client applicatif du superutilisateur avec keycloak-db-check
  # et backup (test_only_bootstrap_services_connect_as_the_postgres_superuser).
  db-init:
    build: ./core
    command: ["python", "-m", "scripts.db_roles", "bootstrap"]
    environment:
      CORE_DB_SUPERUSER_URL: postgresql://gis:${PG_PASSWORD}@postgis:5432/gis
      PG_APP_PASSWORD: ${PG_APP_PASSWORD}
      PG_MIGRATOR_PASSWORD: ${PG_MIGRATOR_PASSWORD}
      PG_CDC_PASSWORD: ${PG_CDC_PASSWORD}
      PG_MONITOR_PASSWORD: ${PG_MONITOR_PASSWORD}
      KC_DB_PASSWORD: ${KC_DB_PASSWORD}
    networks: [gis-net]
    depends_on:
      postgis:
        condition: service_healthy

  # Refuse de laisser Keycloak démarrer sur une base `keycloak` vide tant que les données v0.2
  # sont dans `gis` (sinon : realm réimporté à neuf, nouveaux `sub` OIDC). Sortie 3 = lancer
  # scripts/keycloak-move-db.sh.
  keycloak-db-check:
    build: ./core
    command: ["python", "-m", "scripts.db_roles", "check-keycloak"]
    environment:
      CORE_DB_SUPERUSER_URL: postgresql://gis:${PG_PASSWORD}@postgis:5432/gis
    networks: [gis-net]
    depends_on:
      db-init:
        condition: service_completed_successfully
```

Modifications de services (valeurs exactes) :

```yaml
  pgbouncer:
    environment:
      DB_HOST: postgis
      DB_NAME: gis
      DB_USER: geostudio_app            # SEC-02 : seul le runtime passe par pgbouncer
      DB_PASSWORD: ${PG_APP_PASSWORD}
      # … (LISTEN_PORT, AUTH_TYPE, POOL_MODE, MAX_CLIENT_CONN, DEFAULT_POOL_SIZE inchangés)
    depends_on:
      postgis:
        condition: service_healthy
      db-init:
        condition: service_completed_successfully
    healthcheck:
      test:
        [
          "CMD-SHELL",
          "PGPASSWORD=$$DB_PASSWORD psql -h 127.0.0.1 -p 6432 -U geostudio_app -d gis -c 'select 1'",
        ]
```

- `core` : `DATABASE_URL: postgresql+psycopg://geostudio_app:${PG_APP_PASSWORD}@pgbouncer:6432/gis`,
  `CORE_MIGRATION_DATABASE_URL: postgresql+psycopg://geostudio_migrator:${PG_MIGRATOR_PASSWORD}@postgis:5432/gis` ;
  `depends_on` passe de liste à mapping : `pgbouncer: {condition: service_healthy}` si la sonde le permet sinon
  `service_started` (garder la sémantique actuelle : `service_started` pour pgbouncer/minio/titiler), plus
  `db-init: {condition: service_completed_successfully}`.
- `worker` : même `DATABASE_URL` ; ajouter `CORE_MIGRATION_DATABASE_URL` (même valeur que `core`, commentaire :
  « schéma procrastinate appliqué en rôle migrateur, SEC-02 ») ; `depends_on.db-init`.
- `export-worker` : même `DATABASE_URL` ; `depends_on.db-init`.
- `cdc-worker` : `CDC_DATABASE_URL: postgresql://geostudio_cdc:${PG_CDC_PASSWORD}@postgis:5432/gis` ; `depends_on.db-init`.
- `postgres-exporter` : `DATA_SOURCE_NAME: postgresql://geostudio_monitor:${PG_MONITOR_PASSWORD}@postgis:5432/gis?sslmode=disable`,
  `depends_on` : `postgis: {condition: service_healthy}`, `db-init: {condition: service_completed_successfully}`.
- `martin` (si v0.2.1 l'a gardé dans un profil) : `DATABASE_URL: postgresql://geostudio_app:${PG_APP_PASSWORD}@pgbouncer:6432/gis`.
- `keycloak` : `KC_DB_URL: jdbc:postgresql://postgis:5432/keycloak`, `KC_DB_USERNAME: keycloak`,
  `KC_DB_PASSWORD: ${KC_DB_PASSWORD}` ; `depends_on` : `keycloak-db-check: {condition: service_completed_successfully}`
  (remplace `postgis`).

`docker-compose.prod.yml` — ajouter (même patron que les autres services maison) :

```yaml
  db-init:
    image: ghcr.io/tlenenao/geostudio-core:${GEOSTUDIO_VERSION:?GEOSTUDIO_VERSION requis (tag de release, cf. .env.example)}
    build: !reset null

  keycloak-db-check:
    image: ghcr.io/tlenenao/geostudio-core:${GEOSTUDIO_VERSION:?GEOSTUDIO_VERSION requis (tag de release, cf. .env.example)}
    build: !reset null
```

et, dans le service `worker` de l'overlay s'il redéclare `environment`, rien à ajouter (hérité). Vérifier par
`docker compose -f docker-compose.yml -f docker-compose.prod.yml config | grep -n "DATABASE_URL\|KC_DB\|DB_USER"`
(lecture seule, aucun conteneur démarré) que chaque valeur est la bonne **par service** (piège n°2).

`.env.example` — sous `PG_PASSWORD` :

```bash
# SEC-02 : rôles séparés (core/scripts/db_roles.py). PG_PASSWORD reste celui du superutilisateur
# `gis`, réservé à l'initialisation (db-init) et à la sauvegarde. Alphanumériques (insérés dans
# des URL) ; générés par scripts/bootstrap-env.sh et scripts/install.sh.
PG_APP_PASSWORD=ChangezMoiApp0
PG_MIGRATOR_PASSWORD=ChangezMoiMigrator0
PG_CDC_PASSWORD=ChangezMoiCdc0
PG_MONITOR_PASSWORD=ChangezMoiMonitor0
# Base dédiée de Keycloak (rôle `keycloak`, base `keycloak`).
KC_DB_PASSWORD=ChangezMoiKeycloakDb0
```

`scripts/bootstrap-env.sh` : ajouter les 5 noms à la boucle `for var in PG_PASSWORD … ; do`.

`scripts/install.sh`, fonction `ensure_hmac_secrets` : ajouter les 5 noms à la liste
`for var in CORE_EXPORT_TOKEN_SECRET … ; do` et renommer la fonction `ensure_generated_secrets` (mettre à jour son
appel) ; son commentaire mentionne SEC-02.

`.github/workflows/ci.yml`, étape « Écrit le .env de la stack de fumée » : ajouter

```
          PG_APP_PASSWORD=ciapppassword
          PG_MIGRATOR_PASSWORD=cimigratorpassword
          PG_CDC_PASSWORD=cicdcpassword
          PG_MONITOR_PASSWORD=cimonitorpassword
          KC_DB_PASSWORD=cikeycloakdbpassword
```

`scripts/ci/stack-smoke.sh` — ajouter une étape, juste avant la fin (après les imports, qui prouvent que le runtime
fonctionne) :

```bash
step "SEC-02 : aucun client applicatif connecté en superutilisateur"
n_super="$(docker compose exec -T postgis psql -U gis -d gis -Atc \
  "SELECT count(*) FROM pg_stat_activity WHERE usename = 'gis' AND backend_type = 'client backend' AND pid <> pg_backend_pid()")"
[ "$n_super" = "0" ] || fail "$n_super connexion(s) applicative(s) en superutilisateur gis"
n_app="$(docker compose exec -T postgis psql -U gis -d gis -Atc \
  "SELECT count(*) FROM pg_stat_activity WHERE usename = 'geostudio_app'")"
[ "$n_app" -gt 0 ] || fail "aucune connexion du rôle runtime geostudio_app"
```

- [ ] **Step 4 : falsification**

Remettre temporairement `DB_USER: gis` dans `pgbouncer` : `test_only_bootstrap_services_connect_as_the_postgres_superuser`
et `test_runtime_services_use_the_least_privilege_roles` doivent échouer. Remettre.

- [ ] **Step 5 : vert**

Run : `cd core && uv run pytest tests/test_deployability.py tests/test_install_script.py tests/test_helm_chart.py -q --basetemp=$SCRATCH/pt-sec`
Attendu : tout vert. Si une règle existante casse (par ex. `depends_on` lu comme liste, ou
`test_every_compose_substitution_is_documented`), l'adapter au nouveau format sans affaiblir ce qu'elle vérifie.
Puis `bash -n scripts/ci/stack-smoke.sh scripts/install.sh scripts/bootstrap-env.sh` et `actionlint .github/workflows/ci.yml`.

- [ ] **Step 6 : commit**

```bash
git add docker-compose.yml docker-compose.prod.yml .env.example scripts/bootstrap-env.sh scripts/install.sh \
  .github/workflows/ci.yml scripts/ci/stack-smoke.sh core/tests/test_deployability.py core/tests/test_install_script.py
git commit -m "feat(deploy): rôles Postgres séparés câblés dans le compose (db-init)

SEC-02 : runtime via pgbouncer en geostudio_app, migrations et schéma
procrastinate en geostudio_migrator, CDC en geostudio_cdc, exporter en
geostudio_monitor, Keycloak sur sa base ; règles de déployabilité et étape
de fumée qui refusent tout client applicatif en superutilisateur.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5 : migration des données Keycloak d'une instance v0.2, sauvegarde et restauration des deux bases

**Files:**
- Create: `scripts/keycloak-move-db.sh`
- Create: `docs/runbooks/2026-12-06-roles-postgres-et-base-keycloak.md`
- Modify: `scripts/install.sh` (appel avant `$COMPOSE up -d postgis pgbouncer minio keycloak`)
- Modify: `deploy/backup/backup.sh:56-59,94-97`, `deploy/backup/restore.sh:35-45`
- Test: `core/tests/test_deployability.py`, `core/tests/test_install_script.py`, `core/tests/test_restore_script.py`

**Interfaces:**
- Consumes : service `keycloak-db-check` (sortie 3 = données héritées) et `python -m scripts.db_roles list-foreign --sql` (tâches 2, 4).
- Produces : `scripts/keycloak-move-db.sh [--yes]` (code 0 = migré et vérifié) ; `keycloak.dump` dans l'archive de sauvegarde.
- Constats : SEC-02 (« migration de données Keycloak existante : procédure + script »), OPS-15 (restauration par composant).

Jumelles à traiter dans la même tâche (piège n°14) : la sauvegarde (`backup.sh`) et la restauration (`restore.sh`)
supposaient Keycloak dans `gis` ; le drill (`scripts/replay/drill.sh`) passe par `restore.sh`.

- [ ] **Step 1 : écrire les tests rouges**

`core/tests/test_deployability.py` :

```python
def test_backup_dumps_both_databases():
    text = BACKUP_SH.read_text()
    assert re.search(r"pg_dump [^\n]*-d gis", text)
    assert re.search(r"pg_dump [^\n]*-d keycloak", text) and "keycloak.dump" in text


def test_restore_restores_keycloak_into_its_own_database_as_its_role():
    text = RESTORE_SH.read_text()
    assert re.search(r"pg_restore [^\n]*-d keycloak", text)
    assert "--role=keycloak" in text


def test_keycloak_move_script_exports_with_users_and_never_passes_a_password_as_an_argument():
    text = (REPO / "scripts/keycloak-move-db.sh").read_text()
    assert "export --dir" in text and "--users realm_file" in text
    assert "import --dir" in text
    assert "-e KC_DB_PASSWORD " in text or "-e KC_DB_PASSWORD\n" in text or "-e KC_DB_PASSWORD \\" in text
    assert "KC_DB_PASSWORD=$" not in text.replace("KC_DB_PASSWORD=\"$PG_PASSWORD\" $COMPOSE", "")
```

`core/tests/test_install_script.py` — étendre le faux `docker` : dans `_FAKE_DOCKER`, avant `*)` du `case "$1"` de
`compose`, ajouter

```sh
    run)
      if printf '%s' "$*" | grep -q "keycloak-db-check"; then
        [ "${FAKE_KC_LEGACY:-0}" = "1" ] && exit 3
      fi
      exit 0
      ;;
```

et dans la fixture `install_workdir`, copier aussi `scripts/keycloak-move-db.sh` (remplacé par un faux qui journalise) :

```python
    (work / "scripts/keycloak-move-db.sh").write_text('#!/bin/sh\necho "keycloak-move-db $*" >> "$FAKE_BIN_LOG"\n')
```

puis les tests :

```python
def test_install_moves_legacy_keycloak_data_before_starting_keycloak(install_workdir, fake_bin_path):
    result, log = _run_install(install_workdir, fake_bin_path, extra_env={"FAKE_KC_LEGACY": "1"})
    assert result.returncode == 0, result.stderr
    assert "keycloak-move-db --yes" in log
    assert log.index("keycloak-move-db") < log.index("up -d postgis pgbouncer minio keycloak")


def test_install_skips_the_move_on_a_fresh_instance(install_workdir, fake_bin_path):
    result, log = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    assert "keycloak-move-db" not in log
```

`core/tests/test_restore_script.py` : lire le fichier, repérer comment il simule `pg_restore`/`psql`, et ajouter un
test qui fournit `keycloak.dump` dans `RESTORE_DIR` et vérifie l'appel `pg_restore … -d keycloak … --role=keycloak`,
puis un test sans `keycloak.dump` (archive v0.2) qui vérifie que la restauration réussit sans cet appel.

- [ ] **Step 2 : rouge**

Run : `cd core && uv run pytest tests/test_deployability.py tests/test_install_script.py tests/test_restore_script.py -q --basetemp=$SCRATCH/pt-sec -k "keycloak or both_databases"`
Attendu : ÉCHECS (`FileNotFoundError: scripts/keycloak-move-db.sh`, regex absentes).

- [ ] **Step 3 : implémentation**

`scripts/keycloak-move-db.sh` :

```bash
#!/usr/bin/env bash
# SEC-02/OPS-15 : déplace les données Keycloak d'une instance v0.2 (tables dans la base `gis`)
# vers la base dédiée `keycloak`, en conservant les identifiants d'utilisateurs (= `sub` OIDC).
# Export/import officiels de Keycloak (kc.sh), jamais une copie de tables.
# Usage : scripts/keycloak-move-db.sh [--yes]   (COMPOSE surchargeable, comme install.sh)
set -euo pipefail
cd "$(dirname "$0")/.."
COMPOSE="${COMPOSE:-docker compose}"
VOLUME="geostudio-keycloak-move"
KC="/opt/keycloak/bin/kc.sh"
DIR="/opt/keycloak/data/move"
if [ "${1:-}" != "--yes" ]; then
  read -r -p "Arrêter Keycloak et déplacer ses données vers la base 'keycloak' ? [o/N] " answer
  [ "$answer" = "o" ] || exit 1
fi
# Lu ligne exacte, jamais `source .env` (même précaution qu'install.sh).
PG_PASSWORD="$(grep '^PG_PASSWORD=' .env | cut -d= -f2-)"
export PG_PASSWORD

count_users() { # count_users <base> -> nombre d'utilisateurs du realm geostudio
  $COMPOSE exec -T postgis psql -U gis -d "$1" -Atc \
    "SELECT count(*) FROM user_entity WHERE realm_id = (SELECT id FROM realm WHERE name = 'geostudio')"
}

$COMPOSE stop keycloak >/dev/null 2>&1 || true
$COMPOSE up -d postgis
$COMPOSE run --rm db-init
before="$(count_users gis)"
echo "[keycloak-move] ${before} utilisateur(s) dans l'ancienne base."

# 1. Export depuis l'ancienne base `gis` (mot de passe passé par l'environnement, jamais en argument).
KC_DB_PASSWORD="$PG_PASSWORD" $COMPOSE run --rm --no-deps -u 0 --entrypoint "$KC" \
  -e KC_DB_URL=jdbc:postgresql://postgis:5432/gis -e KC_DB_USERNAME=gis -e KC_DB_PASSWORD \
  -v "$VOLUME:$DIR" keycloak export --dir "$DIR" --realm geostudio --users realm_file

# 2. Import dans la base dédiée (variables KC_DB_* du service = base `keycloak`).
$COMPOSE run --rm --no-deps -u 0 --entrypoint "$KC" -v "$VOLUME:$DIR" keycloak \
  import --dir "$DIR" --override false

after="$(count_users keycloak)"
if [ "$before" != "$after" ]; then
  echo "[keycloak-move] ÉCHEC : ${after} utilisateur(s) importé(s) sur ${before}. Rien n'est supprimé." >&2
  exit 1
fi
# Le volume d'export contient les condensats de mots de passe : supprimé dès la vérification.
docker volume rm "$VOLUME" >/dev/null
echo "[keycloak-move] ${after} utilisateur(s) migré(s). Tables héritées laissées dans 'gis' (jamais grantées)."
echo "[keycloak-move] Pour les supprimer après vérification d'une connexion :"
echo "  $COMPOSE run --rm db-init python -m scripts.db_roles list-foreign --sql"
```

`chmod +x scripts/keycloak-move-db.sh`. Le `run --rm db-init python -m …` remplace la commande du service : vérifier
que `docker compose run SERVICE CMD…` remplace bien `command:` (c'est le comportement documenté de compose).

`scripts/install.sh`, dans `prompt_admin`, juste avant `$COMPOSE up -d postgis pgbouncer minio keycloak` :

```bash
  # SEC-02/OPS-15 : une instance v0.2 a ses données Keycloak dans la base `gis`. Les déplacer
  # AVANT le premier démarrage de Keycloak sur sa base dédiée (sinon réimport à neuf du realm :
  # nouveaux `sub`, comptes du cœur orphelins). Sortie 3 = données héritées à déplacer.
  local kc_check=0
  $COMPOSE run --rm keycloak-db-check || kc_check=$?
  if [ "$kc_check" = "3" ]; then
    bash scripts/keycloak-move-db.sh --yes
  elif [ "$kc_check" != "0" ]; then
    echo "✗ Vérification de la base Keycloak en échec (code ${kc_check})." >&2
    exit 1
  fi
```

`deploy/backup/backup.sh` — après le `pg_dump` de `gis` :

```bash
# SEC-02/OPS-15 : Keycloak a sa propre base depuis la v0.4 ; dump séparé (restauration par composant).
PGPASSWORD="$PG_PASSWORD" pg_dump -h "$PG_HOST" -p "$PG_PORT" -U gis -d keycloak \
  --format=custom --file="${WORKDIR}/keycloak.dump"
echo "[backup] keycloak.dump: $(du -h "${WORKDIR}/keycloak.dump" | cut -f1)"
```

et corriger le commentaire des lignes 94-97 (« Keycloak persiste déjà dans `gis` » devient « Keycloak est couvert par
`keycloak.dump` ; ce JSON reste un secours lisible »). Vérifier que l'archive inclut tout `WORKDIR` (sinon ajouter
`keycloak.dump` à la liste archivée).

`deploy/backup/restore.sh` — remplacer le commentaire `# --- Postgres (restaure aussi Keycloak, même base gis) ---`
par `# --- Postgres : base applicative ---` et ajouter après la restauration de `postgres.dump` :

```bash
# Objets restaurés propriété de `gis` (--no-owner) : le service db-init (core/scripts/db_roles.py)
# rend leur propriété au migrateur et au runtime au prochain `docker compose up`.
# --- Keycloak : base dédiée depuis la v0.4 (absente d'une archive v0.2 : Keycloak était dans postgres.dump) ---
if [ -f "${RESTORE_DIR}/keycloak.dump" ]; then
  PGPASSWORD="$PG_PASSWORD" psql -h "$PG_HOST" -p "$PG_PORT" -U gis -d postgres -v ON_ERROR_STOP=1 -Atc \
    "SELECT 1 FROM pg_database WHERE datname = 'keycloak'" | grep -q 1 \
    || { echo "[restore] base 'keycloak' absente : lancer d'abord 'docker compose run --rm db-init'." >&2; exit 1; }
  PGPASSWORD="$PG_PASSWORD" pg_restore -h "$PG_HOST" -p "$PG_PORT" -U gis -d keycloak \
    --clean --if-exists --no-owner --role=keycloak "${RESTORE_DIR}/keycloak.dump"
  echo "[restore] keycloak.dump restauré."
fi
```

`docs/runbooks/2026-12-06-roles-postgres-et-base-keycloak.md` — runbook complet, sections : « Ce qui change en v0.4 »
(tableau des 5 rôles et de leurs droits, recopié de la docstring de `db_roles.py`) ; « Montée de version depuis v0.2 »
(1. sauvegarde ; 2. `scripts/install.sh` qui génère les mots de passe, lance `db-init`, détecte et déplace Keycloak ;
3. vérifier une connexion ; 4. optionnel : `list-foreign --sql` puis exécution manuelle des `DROP` en superutilisateur
via `docker compose exec postgis psql -U gis -d gis`) ; « Montée de version sans install.sh » (les mêmes commandes à
la main : `docker compose run --rm keycloak-db-check`, `scripts/keycloak-move-db.sh`) ; « Restauration » (`db-init`
avant `restore.sh`, puis `up`) ; « Enregistrer une table préexistante comme collection » (elle doit appartenir à
`geostudio_app` : `ALTER TABLE public.<t> OWNER TO geostudio_app;` en superutilisateur) ; « Retour arrière »
(restauration de la sauvegarde pré-montée, cf. `docs/runbooks/2026-10-17-montee-de-version.md`).

- [ ] **Step 4 : falsification**

Retirer temporairement `--role=keycloak` de `restore.sh` : `test_restore_restores_keycloak_into_its_own_database_as_its_role`
échoue. Inverser l'ordre (appel du script après le `up`) dans `install.sh` : le test d'ordre échoue. Remettre.

- [ ] **Step 5 : vert**

Run : même commande qu'au Step 2 sans `-k`, puis `shellcheck scripts/keycloak-move-db.sh deploy/backup/backup.sh deploy/backup/restore.sh scripts/install.sh`.
Attendu : vert, shellcheck sans erreur.

- [ ] **Step 6 : vérification manuelle des sous-commandes Keycloak (piège n°3), sans stack**

`docker run --rm quay.io/keycloak/keycloak:26.8.2 export --help | grep -A3 -- "--users"` et
`docker run --rm quay.io/keycloak/keycloak:26.8.2 import --help | grep -- "--override"` : corriger le script si un nom
d'option diffère, et le consigner dans le commit.

- [ ] **Step 7 : commit**

```bash
git add scripts/keycloak-move-db.sh scripts/install.sh deploy/backup/backup.sh deploy/backup/restore.sh \
  docs/runbooks/2026-12-06-roles-postgres-et-base-keycloak.md core/tests/test_deployability.py \
  core/tests/test_install_script.py core/tests/test_restore_script.py
git commit -m "feat(deploy): migration des données Keycloak v0.2 vers leur base dédiée

SEC-02/OPS-15 : export/import kc.sh à identifiants conservés, déclenché par
install.sh avant le premier démarrage ; sauvegarde et restauration des deux
bases, Keycloak restauré sous son rôle ; runbook.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6 : Helm — rôles requis documentés, migrateur pour le schéma procrastinate du worker

**Files:**
- Modify: `deploy/helm/geostudio/values.yaml:12-19` (commentaire `secrets`)
- Modify: `deploy/helm/geostudio/templates/worker.yaml` (secret optionnel `CORE_MIGRATION_DATABASE_URL`)
- Modify: `docs/runbooks/2026-12-06-roles-postgres-et-base-keycloak.md` (section Helm)
- Test: `core/tests/test_helm_chart.py`

**Interfaces:**
- Consumes : `ensure_procrastinate_schema.main()` lit `CORE_MIGRATION_DATABASE_URL` (tâche 3).
- Constats : SEC-02 (Helm).

Le chart suppose un Postgres externe : il ne crée pas de rôles (pas de superutilisateur garanti chez un fournisseur
géré). Il documente les rôles attendus et transmet la connexion migrateur au worker.

- [ ] **Step 1 : test rouge** — ajouter à `core/tests/test_helm_chart.py` :

```python
def test_worker_gets_the_optional_migration_url_for_the_procrastinate_schema(docs):
    """SEC-02 : le schéma procrastinate appartient au migrateur ; le runtime n'a que le DML."""
    env = {e["name"]: e for e in _container(docs, "worker")["env"]}
    ref = env["CORE_MIGRATION_DATABASE_URL"]["valueFrom"]["secretKeyRef"]
    assert ref["name"] == "gs-secrets" and ref.get("optional") is True


def test_values_document_the_least_privilege_database_roles():
    text = (REPO / "deploy/helm/geostudio/values.yaml").read_text()
    for role in ("geostudio_app", "geostudio_migrator", "geostudio_cdc", "NOBYPASSRLS"):
        assert role in text, role
```

(adapter `REPO`/`_container` aux noms réels du fichier).

- [ ] **Step 2 : rouge** — Run : `cd core && uv run pytest tests/test_helm_chart.py -q --basetemp=$SCRATCH/pt-sec` ; attendu : 2 ÉCHECS.

- [ ] **Step 3 : implémentation**

`templates/worker.yaml`, après la ligne `optional true … CORE_EMBEDDING_API_KEY` :

```yaml
            {{- include "geostudio.secretEnv" (dict "root" . "optional" true "names" (list "CORE_MIGRATION_DATABASE_URL")) | nindent 12 }}
```

(ou ajouter `"CORE_MIGRATION_DATABASE_URL"` à la liste optionnelle existante, une seule ligne `include`).

`values.yaml`, compléter le commentaire de `secrets:` :

```yaml
  # SEC-02 (v0.4) : rôles Postgres à moindre privilège attendus sur le Postgres externe (le chart
  # n'en crée aucun ; recette : core/scripts/db_roles.py, exécutable en superutilisateur par
  # `python -m scripts.db_roles bootstrap` avec CORE_DB_SUPERUSER_URL et PG_*_PASSWORD) :
  #   DATABASE_URL                -> geostudio_app (NOSUPERUSER NOBYPASSRLS, DML seul, membre de
  #                                  gis_rls et gis_rls_masked) ;
  #   CORE_MIGRATION_DATABASE_URL -> geostudio_migrator (propriétaire des tables), lu par le Job de
  #                                  migrations ET par le worker (schéma procrastinate) ;
  #   CDC_DATABASE_URL            -> geostudio_cdc (REPLICATION BYPASSRLS, lecture seule).
  # Keycloak, s'il partage le serveur, utilise sa propre base et son propre rôle.
```

Runbook : section « Helm et Postgres géré » reprenant ce commentaire et la commande `kubectl run` ponctuelle avec
l'image `geostudio-core` pour lancer `python -m scripts.db_roles bootstrap` quand un superutilisateur est disponible.

- [ ] **Step 4 : falsification** — retirer la ligne `include` ajoutée : le premier test échoue. Remettre.

- [ ] **Step 5 : vert** — Run : même commande ; attendu : tout `test_helm_chart.py` vert. Puis `helm lint deploy/helm/geostudio` si `helm` est installé.

- [ ] **Step 6 : commit**

```bash
git add deploy/helm/geostudio/values.yaml deploy/helm/geostudio/templates/worker.yaml \
  docs/runbooks/2026-12-06-roles-postgres-et-base-keycloak.md core/tests/test_helm_chart.py
git commit -m "feat(helm): rôles Postgres à moindre privilège documentés, migrateur pour le worker

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7 : realm durci livré, utilisateurs de démonstration en dev seulement

**Files:**
- Modify: `deploy/keycloak/geostudio-realm.json`
- Create: `deploy/keycloak/geostudio-users-0.json`
- Modify: `docker-compose.yml:1079-1081` (volumes de `keycloak`), `scripts/replay/drill.sh:38,59`,
  `deploy/drill/docker-compose.drill.yml:16`, `deploy/keycloak/README.md`
- Test: `core/tests/test_deployability.py`

**Interfaces:**
- Produces : rôle realm `geostudio-admin` ; flux `geostudio browser` (lié en `browserFlow`) dont le sous-flux
  `geostudio admin OTP` exige l'OTP à tout porteur de `geostudio-admin`. La tâche 8 cherche ces noms exacts.
- Constats : SEC-08 (realm), § 5 du rapport 02 (comptes `alice`/`bob` et ROPC hors realm livré).

Le realm livré (prod **et** dev) devient le realm durci ; seul le fichier d'utilisateurs `geostudio-users-0.json`
(`alice`/`bob`, `Demo1234!`, comptes Créateur sans `geostudio-admin`) est monté en dev et par le drill. Keycloak
importe tous les `*.json` du répertoire d'import et rattache `<realm>-users-<n>.json` au realm `<realm>` (vérifier
contre la doc de 26.8.2, piège n°3). `sslRequired: external` accepte HTTP depuis localhost et les réseaux privés : le
dev en `http://localhost:8180` et l'e2e-oidc ne changent pas.

- [ ] **Step 1 : tests rouges** — ajouter à `core/tests/test_deployability.py` :

```python
KEYCLOAK_USERS_JSON = REPO / "deploy/keycloak/geostudio-users-0.json"


def _realm() -> dict:
    return json.loads(KEYCLOAK_REALM_JSON.read_text())


def test_shipped_realm_is_hardened():
    realm = _realm()
    assert realm["sslRequired"] == "external"
    policy = realm.get("passwordPolicy", "")
    for rule in ("length(12)", "notUsername", "notEmail", "passwordHistory"):
        assert rule in policy, rule
    assert "users" not in realm, "comptes de démonstration dans le realm livré"
    shell = next(c for c in realm["clients"] if c["clientId"] == "geostudio-shell")
    assert shell["directAccessGrantsEnabled"] is False


def test_admins_must_pass_an_otp():
    realm = _realm()
    flows = {f["alias"]: f for f in realm["authenticationFlows"]}
    assert realm["browserFlow"] == "geostudio browser"
    assert any(r["name"] == "geostudio-admin" for r in realm["roles"]["realm"])
    admin_otp = flows["geostudio admin OTP"]
    by_auth = {e.get("authenticator"): e for e in admin_otp["authenticationExecutions"]}
    assert by_auth["conditional-user-role"]["requirement"] == "REQUIRED"
    assert by_auth["auth-otp-form"]["requirement"] == "REQUIRED"
    configs = {c["alias"]: c["config"] for c in realm["authenticatorConfig"]}
    assert configs[by_auth["conditional-user-role"]["authenticatorConfig"]] == {
        "condUserRole": "geostudio-admin",
        "negate": "false",
    }
    reachable = {
        e.get("flowAlias")
        for alias in ("geostudio browser", "geostudio browser forms")
        for e in flows[alias]["authenticationExecutions"]
    }
    assert {"geostudio browser forms", "geostudio admin OTP"} <= reachable
    assert len({f.get("id") for f in realm["authenticationFlows"] if f.get("id")}) == len(
        [f for f in realm["authenticationFlows"] if f.get("id")]
    ), "identifiants de flux dupliqués"


def test_demo_users_are_mounted_in_dev_only():
    users = json.loads(KEYCLOAK_USERS_JSON.read_text())
    assert users["realm"] == "geostudio"
    assert {u["username"] for u in users["users"]} == {"alice", "bob"}
    assert all("geostudio-admin" not in (u.get("realmRoles") or []) for u in users["users"])
    base_volumes = " ".join(services(BASE)["keycloak"]["volumes"])
    prod_volumes = " ".join(services(PROD)["keycloak"]["volumes"])
    assert "geostudio-users-0.json" in base_volumes
    assert "geostudio-users-0.json" not in prod_volumes
```

- [ ] **Step 2 : rouge** — Run : `cd core && uv run pytest tests/test_deployability.py -q --basetemp=$SCRATCH/pt-sec -k "hardened or otp or demo_users"` ; attendu : 3 ÉCHECS.

- [ ] **Step 3 : transformation du realm (script jetable, non commité)**

Exécuter depuis la racine du dépôt :

```python
# $SCRATCH/harden_realm.py  — exécution unique : python3 $SCRATCH/harden_realm.py
import copy
import json
import pathlib

path = pathlib.Path("deploy/keycloak/geostudio-realm.json")
realm = json.loads(path.read_text())
users = realm.pop("users")
realm["sslRequired"] = "external"
realm["passwordPolicy"] = (
    "length(12) and upperCase(1) and lowerCase(1) and digits(1) and notUsername(undefined) "
    "and notEmail(undefined) and passwordHistory(3)"
)
for client in realm["clients"]:
    if client["clientId"] == "geostudio-shell":
        client["directAccessGrantsEnabled"] = False
realm["roles"]["realm"].append(
    {
        "name": "geostudio-admin",
        "description": "Administrateur GeoStudio : second facteur (OTP) obligatoire",
        "composite": False,
        "clientRole": False,
        "attributes": {},
    }
)
realm["authenticatorConfig"] += [
    {"alias": "geostudio-admin-role", "config": {"condUserRole": "geostudio-admin", "negate": "false"}},
    {"alias": "geostudio-not-admin-role", "config": {"condUserRole": "geostudio-admin", "negate": "true"}},
]
flows = {f["alias"]: f for f in realm["authenticationFlows"]}


def clone(alias: str, new_alias: str, top_level: bool) -> dict:
    flow = copy.deepcopy(flows[alias])
    flow.pop("id", None)
    flow.update(alias=new_alias, builtIn=False, topLevel=top_level)
    return flow


browser = clone("browser", "geostudio browser", True)
browser["description"] = "Navigateur GeoStudio : OTP obligatoire pour geostudio-admin (SEC-08)"
for e in browser["authenticationExecutions"]:
    if e.get("flowAlias") == "forms":
        e["flowAlias"] = "geostudio browser forms"
forms = clone("forms", "geostudio browser forms", False)
user_otp = clone("Browser - Conditional OTP", "geostudio browser Browser - Conditional OTP", False)
user_otp["authenticationExecutions"].insert(
    1,
    {
        "authenticator": "conditional-user-role",
        "authenticatorConfig": "geostudio-not-admin-role",
        "authenticatorFlow": False,
        "requirement": "REQUIRED",
        "priority": 15,
        "autheticatorFlow": False,
        "userSetupAllowed": False,
    },
)
admin_otp = clone("Browser - Conditional OTP", "geostudio admin OTP", False)
for e in admin_otp["authenticationExecutions"]:
    if e.get("authenticator") == "conditional-user-configured":
        e["authenticator"] = "conditional-user-role"
        e["authenticatorConfig"] = "geostudio-admin-role"
for e in forms["authenticationExecutions"]:
    if e.get("flowAlias") == "Browser - Conditional OTP":
        e["flowAlias"] = "geostudio browser Browser - Conditional OTP"
forms["authenticationExecutions"].append(
    {
        "authenticatorFlow": True,
        "requirement": "CONDITIONAL",
        "priority": 30,
        "autheticatorFlow": True,
        "flowAlias": "geostudio admin OTP",
        "userSetupAllowed": False,
    }
)
realm["authenticationFlows"] += [browser, forms, user_otp, admin_otp]
realm["browserFlow"] = "geostudio browser"
path.write_text(json.dumps(realm, indent=2, ensure_ascii=False) + "\n")
pathlib.Path("deploy/keycloak/geostudio-users-0.json").write_text(
    json.dumps({"realm": "geostudio", "users": users}, indent=2, ensure_ascii=False) + "\n"
)
```

Les noms de sous-flux (`geostudio browser forms`, `geostudio browser Browser - Conditional OTP`) sont ceux que produit
une copie du flux `browser` nommée `geostudio browser` par l'API d'administration (chemin de la tâche 8) : une instance
neuve et une instance mise à jour portent ainsi les mêmes noms. À confirmer en tâche 8, Step 6.

`docker-compose.yml`, volumes de `keycloak` :

```yaml
    volumes:
      - keycloak-data:/opt/keycloak/data
      - ./deploy/keycloak/geostudio-realm.json:/opt/keycloak/data/import/geostudio-realm.json:ro
      # Dev seulement (SEC-08) : comptes de démonstration alice/bob (Demo1234!), jamais montés en prod.
      - ./deploy/keycloak/geostudio-users-0.json:/opt/keycloak/data/import/geostudio-users-0.json:ro
```

`deploy/drill/docker-compose.drill.yml` : ajouter le montage du même fichier d'utilisateurs à côté de
`${DRILL_REALM_FILE}` (le drill se reconnecte en `alice`) ; `scripts/replay/drill.sh` n'a rien d'autre à changer si le
realm reste transformé par `sed` (vérifier la ligne 38).

`deploy/keycloak/README.md` : paragraphe « Realm livré et utilisateurs de dev (v0.4) » : réglages durcis, OTP pour
`geostudio-admin`, fichier d'utilisateurs monté en dev, aucune adaptation de l'e2e-oidc.

- [ ] **Step 4 : falsification** — repasser `sslRequired` à `none` dans le JSON : `test_shipped_realm_is_hardened` échoue ; remettre.

- [ ] **Step 5 : vert** — Run : `cd core && uv run pytest tests/test_deployability.py -q --basetemp=$SCRATCH/pt-sec` ; attendu : tout vert (dont `test_keycloak_realm_enables_brute_force_protection`).

- [ ] **Step 6 : vérification d'import réelle (piège n°3), un seul conteneur jetable**

```bash
docker run --rm --memory 1g -v "$PWD/deploy/keycloak:/opt/keycloak/data/import:ro" \
  quay.io/keycloak/keycloak:26.8.2 start-dev --import-realm 2>&1 | tee $SCRATCH/kc-import.log &
sleep 90; grep -E "Realm 'geostudio' imported|ERROR" $SCRATCH/kc-import.log; docker stop $(docker ps -q --filter ancestor=quay.io/keycloak/keycloak:26.8.2)
```

Attendu : « Realm 'geostudio' imported », aucun `ERROR`. En cas d'erreur de format de flux ou de politique, corriger
le JSON et le consigner dans le commit.

- [ ] **Step 7 : commit**

```bash
git add deploy/keycloak/geostudio-realm.json deploy/keycloak/geostudio-users-0.json deploy/keycloak/README.md \
  docker-compose.yml deploy/drill/docker-compose.drill.yml scripts/replay/drill.sh core/tests/test_deployability.py
git commit -m "feat(deploy): realm Keycloak durci, comptes de démonstration en dev seulement

SEC-08 : sslRequired external, politique de mot de passe, OTP obligatoire
pour geostudio-admin, ROPC coupé ; alice/bob dans un fichier monté en dev.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8 : `install.sh` resynchronise le realm existant, OTP de l'admin et client de synchronisation

**Files:**
- Modify: `scripts/install.sh` (fonction `prompt_admin` et nouvelles fonctions `sync_realm_hardening`,
  `ensure_admin_mfa_flow`, `ensure_identity_sync_client`)
- Modify: `.env.example` (`CORE_IDENTITY_SYNC_CLIENT_SECRET`)
- Test: `core/tests/test_install_script.py`

**Interfaces:**
- Consumes : noms de la tâche 7 (`geostudio-admin`, `geostudio browser`, `geostudio admin OTP`,
  `geostudio-admin-role`).
- Produces : client Keycloak confidentiel `geostudio-identity-sync` (compte de service, rôle `realm-management/view-users`),
  secret dans `.env` sous `CORE_IDENTITY_SYNC_CLIENT_SECRET` (consommé par la tâche 11).
- Constats : SEC-08 (« `install.sh` resynchronise le realm »), SEC-05 (accès en lecture à l'état des comptes).

`--import-realm` n'écrase jamais un realm existant : une instance installée avant la v0.4 garde `sslRequired: none` et
le flux `browser` sans OTP admin. `install.sh` réapplique donc le durcissement à chaque lancement, comme il le fait déjà
pour les URI de redirection.

- [ ] **Step 1 : tests rouges**

Étendre `_FAKE_DOCKER` : dans la branche `get)`, avant `elif printf '%s' "$*" | grep -q "username=alice"`, ajouter

```sh
            elif [ "$resource" = "authentication/flows" ]; then
              if [ "${FAKE_KC_FLOW_EXISTS:-0}" = "1" ]; then
                echo '[{"alias":"geostudio admin OTP"}]'
              else
                echo '[{"alias":"browser"}]'
              fi
            elif printf '%s' "$resource" | grep -q "^authentication/flows/.*/executions$"; then
              echo '[{"id":"exec-forms","displayName":"geostudio browser forms","level":0,"authenticationFlow":true},{"id":"exec-user-otp","displayName":"geostudio browser Browser - Conditional OTP","level":1,"authenticationFlow":true}]'
            elif printf '%s' "$*" | grep -q "clientId=geostudio-identity-sync"; then
              [ "${FAKE_KC_SYNC_CLIENT_EXISTS:-0}" = "1" ] && echo '[{"id":"sync-client-id"}]' || echo "[]"
```

et rendre `create)` journalisant le corps reçu sur stdin quand `-f -` est passé (même boucle que `update)`). Étendre
`_FAKE_JQ` pour les filtres utilisés par les nouvelles fonctions (liste dans le Step 3 : `[.[].alias] | index("geostudio admin OTP") != null`,
`.[] | select(.level == 0 and .authenticationFlow) | .displayName`, `.[] | select(.displayName == $n) | .id` avec `--arg`) :
le faux `jq` reçoit `--arg n <valeur>` avant le filtre ; l'implémenter en Python dans `_FAKE_JQ`.

```python
def test_install_resyncs_realm_hardening_every_run(install_workdir, fake_bin_path):
    result, log = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    assert "update realms/geostudio -s sslRequired=external" in log
    assert "passwordPolicy=length(12)" in log
    assert "create roles -r geostudio -s name=geostudio-admin" in log
    assert "add-roles -r geostudio --uid created-fake-id --rolename geostudio-admin" in log


def test_install_creates_the_admin_otp_flow_once(install_workdir, fake_bin_path):
    result, log = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    assert 'create authentication/flows/browser/copy -r geostudio -s "newName=geostudio browser"' in log
    assert "provider=conditional-user-role" in log and "condUserRole" in log
    assert '-s "browserFlow=geostudio browser"' in log
    _, log2 = _run_install(install_workdir, fake_bin_path, extra_env={"FAKE_KC_FLOW_EXISTS": "1"})
    assert "flows/browser/copy" not in log2.split("up GEOSTUDIO_PUBLIC_HOST")[-1]


def test_install_provisions_the_identity_sync_client_without_leaking_its_secret(install_workdir, fake_bin_path):
    result, log = _run_install(install_workdir, fake_bin_path)
    assert result.returncode == 0, result.stderr
    values = dict(
        line.split("=", 1) for line in (install_workdir / ".env").read_text().splitlines() if "=" in line
    )
    secret = values["CORE_IDENTITY_SYNC_CLIENT_SECRET"]
    assert len(secret) >= 32
    assert "create clients -r geostudio -f -" in log
    assert f"STDIN_BODY:" in log and secret in log.split("STDIN_BODY:", 1)[1]
    assert not any(secret in line for line in log.splitlines() if line.startswith("docker "))
    assert "--cclientid realm-management --rolename view-users" in log


def test_install_temporary_admin_password_satisfies_the_policy(install_workdir, fake_bin_path):
    result, _ = _run_install(install_workdir, fake_bin_path)
    password = result.stdout.split("mot de passe temporaire : ", 1)[1].split()[0]
    assert len(password) >= 12
    assert any(c.isupper() for c in password) and any(c.islower() for c in password)
    assert any(c.isdigit() for c in password)
```

Le second appel de `test_install_creates_the_admin_otp_flow_once` réutilise le même journal ; si c'est le cas, vider
`log_file` entre les deux appels (`fake_bin_path[1].write_text("")`) et asserter `"flows/browser/copy" not in log2`.

- [ ] **Step 2 : rouge** — Run : `cd core && uv run pytest tests/test_install_script.py -q --basetemp=$SCRATCH/pt-sec -k "hardening or otp_flow or identity_sync or temporary_admin"` ; attendu : 4 ÉCHECS.

- [ ] **Step 3 : implémentation**

Dans `scripts/install.sh`, définir (avant `prompt_admin`) :

```bash
REALM_PASSWORD_POLICY="length(12) and upperCase(1) and lowerCase(1) and digits(1) and notUsername(undefined) and notEmail(undefined) and passwordHistory(3)"

sync_realm_hardening() { # SEC-08 : --import-realm n'écrase jamais un realm existant.
  local kc="$1"
  $COMPOSE exec -T keycloak "$kc" update realms/geostudio -s sslRequired=external \
    -s "passwordPolicy=${REALM_PASSWORD_POLICY}" >/dev/null
  $COMPOSE exec -T keycloak "$kc" create roles -r geostudio -s name=geostudio-admin \
    -s "description=Administrateur GeoStudio : second facteur (OTP) obligatoire" >/dev/null 2>&1 || true
}

kc_execution_id() { # kc_execution_id <kc> <flux> <nom affiché> -> id d'exécution
  $COMPOSE exec -T keycloak "$1" get "authentication/flows/$(printf '%s' "$2" | sed 's/ /%20/g')/executions" \
    -r geostudio | jq -r --arg n "$3" '.[] | select(.displayName == $n) | .id'
}

ensure_admin_mfa_flow() { # SEC-08 : OTP obligatoire pour geostudio-admin (mêmes noms que le realm livré).
  local kc="$1" exists forms admin_exec cond_exec otp_exec user_otp neg_exec
  exists="$($COMPOSE exec -T keycloak "$kc" get authentication/flows -r geostudio \
    | jq -r '[.[].alias] | index("geostudio admin OTP") != null')"
  if [ "$exists" != "true" ]; then
    $COMPOSE exec -T keycloak "$kc" create authentication/flows/browser/copy -r geostudio \
      -s "newName=geostudio browser" >/dev/null
    forms="$($COMPOSE exec -T keycloak "$kc" get "authentication/flows/geostudio%20browser/executions" -r geostudio \
      | jq -r '.[] | select(.level == 0 and .authenticationFlow) | .displayName')"
    $COMPOSE exec -T keycloak "$kc" create "authentication/flows/$(printf '%s' "$forms" | sed 's/ /%20/g')/executions/flow" \
      -r geostudio -s "alias=geostudio admin OTP" -s type=basic-flow -s provider=basic-flow >/dev/null
    admin_exec="$(kc_execution_id "$kc" "$forms" "geostudio admin OTP")"
    echo "{\"id\":\"${admin_exec}\",\"requirement\":\"CONDITIONAL\"}" | $COMPOSE exec -T keycloak "$kc" \
      update "authentication/flows/$(printf '%s' "$forms" | sed 's/ /%20/g')/executions" -r geostudio -f - >/dev/null
    $COMPOSE exec -T keycloak "$kc" create "authentication/flows/geostudio%20admin%20OTP/executions/execution" \
      -r geostudio -s provider=conditional-user-role >/dev/null
    $COMPOSE exec -T keycloak "$kc" create "authentication/flows/geostudio%20admin%20OTP/executions/execution" \
      -r geostudio -s provider=auth-otp-form >/dev/null
    cond_exec="$(kc_execution_id "$kc" "geostudio admin OTP" "Condition - user role")"
    otp_exec="$(kc_execution_id "$kc" "geostudio admin OTP" "OTP Form")"
    echo '{"alias":"geostudio-admin-role","config":{"condUserRole":"geostudio-admin","negate":"false"}}' \
      | $COMPOSE exec -T keycloak "$kc" create "authentication/executions/${cond_exec}/config" -r geostudio -f - >/dev/null
    for id in "$cond_exec" "$otp_exec"; do
      echo "{\"id\":\"${id}\",\"requirement\":\"REQUIRED\"}" | $COMPOSE exec -T keycloak "$kc" \
        update "authentication/flows/geostudio%20admin%20OTP/executions" -r geostudio -f - >/dev/null
    done
    # Un admin qui a déjà configuré l'OTP ne doit pas le saisir deux fois : le sous-flux OTP
    # « utilisateur » est réservé aux non-admins.
    user_otp="$($COMPOSE exec -T keycloak "$kc" get "authentication/flows/geostudio%20browser/executions" -r geostudio \
      | jq -r '.[] | select(.level == 1 and .authenticationFlow) | .displayName')"
    $COMPOSE exec -T keycloak "$kc" create "authentication/flows/$(printf '%s' "$user_otp" | sed 's/ /%20/g')/executions/execution" \
      -r geostudio -s provider=conditional-user-role >/dev/null
    neg_exec="$(kc_execution_id "$kc" "$user_otp" "Condition - user role")"
    echo '{"alias":"geostudio-not-admin-role","config":{"condUserRole":"geostudio-admin","negate":"true"}}' \
      | $COMPOSE exec -T keycloak "$kc" create "authentication/executions/${neg_exec}/config" -r geostudio -f - >/dev/null
    echo "{\"id\":\"${neg_exec}\",\"requirement\":\"REQUIRED\"}" | $COMPOSE exec -T keycloak "$kc" \
      update "authentication/flows/$(printf '%s' "$user_otp" | sed 's/ /%20/g')/executions" -r geostudio -f - >/dev/null
  fi
  $COMPOSE exec -T keycloak "$kc" update realms/geostudio -s "browserFlow=geostudio browser" >/dev/null
}

ensure_identity_sync_client() { # SEC-05 : lecture de l'état des comptes par le cœur (view-users seul).
  local kc="$1" secret client_id
  secret="$(grep '^CORE_IDENTITY_SYNC_CLIENT_SECRET=' .env | cut -d= -f2-)"
  client_id="$($COMPOSE exec -T keycloak "$kc" get clients -r geostudio -q clientId=geostudio-identity-sync \
    --fields id 2>/dev/null | jq -r '.[0].id // empty')"
  if [ -z "$client_id" ]; then
    # Secret dans le corps (stdin), jamais en argument (P08.04).
    printf '{"clientId":"geostudio-identity-sync","enabled":true,"publicClient":false,"serviceAccountsEnabled":true,"standardFlowEnabled":false,"directAccessGrantsEnabled":false,"secret":"%s"}' "$secret" \
      | $COMPOSE exec -T keycloak "$kc" create clients -r geostudio -f - >/dev/null
  else
    printf '{"secret":"%s"}' "$secret" \
      | $COMPOSE exec -T keycloak "$kc" update "clients/${client_id}" -r geostudio -f - >/dev/null
  fi
  $COMPOSE exec -T keycloak "$kc" add-roles -r geostudio --uusername service-account-geostudio-identity-sync \
    --cclientid realm-management --rolename view-users >/dev/null 2>&1 || true
}
```

Dans `prompt_admin` : appeler `sync_realm_hardening "$kc"`, `ensure_admin_mfa_flow "$kc"` et
`ensure_identity_sync_client "$kc"` juste après la mise à jour des `post.logout.redirect.uris` ; après le calcul de
`ADMIN_SUB` (deux branches), ajouter

```bash
  $COMPOSE exec -T keycloak "$kc" add-roles -r geostudio --uid "$ADMIN_SUB" --rolename geostudio-admin >/dev/null
```

Remplacer la génération du mot de passe temporaire pour qu'il respecte la politique :

```bash
  admin_temp_password="$(openssl rand -base64 24 | tr -dc 'A-Za-z0-9' | head -c 21)Aa1"
```

Ajouter `CORE_IDENTITY_SYNC_CLIENT_SECRET` à la liste de `ensure_generated_secrets` (tâche 4) et à `.env.example` :

```bash
# SEC-05 : secret du client Keycloak `geostudio-identity-sync` (compte de service, view-users)
# avec lequel le worker lit l'état des comptes chaque minute. Vide = synchronisation coupée
# (mode mock, IdP autre que Keycloak : désactiver depuis /admin/users). Généré par install.sh.
CORE_IDENTITY_SYNC_CLIENT_SECRET=
```

Les noms affichés `Condition - user role` et `OTP Form` sont les `displayName` attendus des fournisseurs
`conditional-user-role` et `auth-otp-form` : à confirmer au Step 6.

- [ ] **Step 4 : falsification** — supprimer l'appel `ensure_admin_mfa_flow` : `test_install_creates_the_admin_otp_flow_once` échoue ; remettre.

- [ ] **Step 5 : vert** — Run : `cd core && uv run pytest tests/test_install_script.py -q --basetemp=$SCRATCH/pt-sec` puis `shellcheck scripts/install.sh` ; attendu : vert.

- [ ] **Step 6 : vérification réelle des appels `kcadm` (piège n°3), un conteneur jetable**

Démarrer Keycloak 26.8.2 en `start-dev` avec l'**ancien** realm (`git show HEAD~N:deploy/keycloak/geostudio-realm.json`,
avant la tâche 7) pour simuler une instance v0.2, s'authentifier comme `install.sh`, puis exécuter
`sync_realm_hardening`, `ensure_admin_mfa_flow` et `ensure_identity_sync_client` (les extraire dans un script jetable
de `$SCRATCH` qui `source` les fonctions avec `COMPOSE="docker"` adapté à `docker exec`). Vérifier :
`get authentication/flows/geostudio%20browser/executions` montre `geostudio admin OTP` CONDITIONAL avec ses deux
exécutions REQUIRED ; `get realms/geostudio --fields sslRequired,passwordPolicy,browserFlow` ; un jeton
`client_credentials` du client de synchro lit `GET /admin/realms/geostudio/users?enabled=false`. Corriger toute
divergence (noms affichés, chemin `executions/flow`, champs) dans le script **et** dans le faux `docker` des tests ;
la consigner dans le commit. Arrêter le conteneur.

- [ ] **Step 7 : commit**

```bash
git add scripts/install.sh .env.example core/tests/test_install_script.py
git commit -m "feat(deploy): install.sh resynchronise le durcissement du realm et l'OTP admin

SEC-08 : sslRequired, politique de mot de passe, flux OTP obligatoire pour
geostudio-admin réappliqués à chaque lancement ; SEC-05 : client de service
geostudio-identity-sync (view-users), secret transmis par stdin.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9 : état « désactivé » d'un compte (migration 0230) et refus à tous les points d'entrée

**Files:**
- Create: `core/alembic/versions/0230_user_disabled_state.py`
- Modify: `core/app/users/models.py:43-46` (colonnes + `is_active`)
- Modify: `core/app/migration_guard.py` (`DROPPED_COLUMNS["0230"]`)
- Modify (points de contrôle) : `core/app/users/repository.py:96` (`get_or_create_user`),
  `core/app/apikeys/service.py:158`, `core/app/auth/dependency.py:291`, `core/app/jobs/common.py:62`,
  `core/app/webhooks/triggers.py:132`, `core/app/webhooks/delivery.py:88`, `core/app/alerts/notify.py:43`,
  `core/app/pipelines/repository.py:524-531`, `core/app/roles/repository.py:170,190`
- Test: `core/tests/test_user_disabled_state.py` (créé), `core/tests/test_migration_0230_user_disabled.py` (créé)

**Interfaces:**
- Produces : `User.disabled_at: datetime | None`, `User.disabled_source: str | None` (`"admin" | "idp" | "idp_deleted"`),
  propriété `User.is_active -> bool` (= `erased_at is None and disabled_at is None`). `get_or_create_user` lève
  `HTTPException(403, "this account is disabled")` pour un compte désactivé existant.
- Constats : SEC-05 (« le cœur n'a pas d'état désactivé »).

Points de contrôle = tous les sites qui testent aujourd'hui `erased_at` pour décider si un compte **agit** (grep
`erased_at` de `core/app`) : jeton OIDC (via `get_or_create_user`, aussi utilisé par l'identité MCP), clé d'API, jeton
d'export, propriétaire d'un run planifié (rapports, alertes, pipelines via `resolve_owner_user`), webhooks sortants et
déclencheurs fichier, notification d'alerte, balayage des pipelines planifiés, comptage anti-lockout. Les sites de
listing (annuaire, quotas) ne changent pas : un compte désactivé existe et occupe sa place.

- [ ] **Step 1 : tests rouges**

```python
# core/tests/test_user_disabled_state.py
# SPDX-License-Identifier: Apache-2.0
"""SEC-05 : un compte désactivé n'agit plus, par aucun canal."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi import HTTPException

from app.apikeys import service as api_key_service
from app.db import init_db, make_engine, make_session_factory
from app.items.models import Item
from app.jobs.common import resolve_owner_user
from app.roles.repository import count_users_with_privileges, ensure_built_in_roles
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user


@pytest.fixture()
def s():
    engine = make_engine("sqlite+pysqlite:///:memory:")
    init_db(engine)
    with make_session_factory(engine)() as session:
        tenant = get_or_create_default_tenant(session)
        ensure_built_in_roles(session, tenant_id=tenant.id)
        session.tenant_id = tenant.id  # type: ignore[attr-defined]
        yield session


def _user(s, sub: str, *, admin: bool = False):
    return get_or_create_user(
        s, tenant_id=s.tenant_id, oidc_sub=sub, username=sub, email=None,
        first_name="", last_name="", bootstrap_admin=admin,
    )


def _disable(user) -> None:
    user.disabled_at = datetime.now(UTC)
    user.disabled_source = "admin"


def test_is_active_reflects_both_erasure_and_disable(s):
    u = _user(s, "a")
    assert u.is_active
    _disable(u)
    assert not u.is_active


def test_oidc_login_of_a_disabled_account_is_refused(s):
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


def test_scheduled_work_of_a_disabled_owner_is_refused(s):
    u = _user(s, "a")
    s.add(Item(id="i1", tenant_id=s.tenant_id, owner_id=u.id, resource_type="report", title="R", keywords=[]))
    s.flush()
    assert resolve_owner_user(s, tenant_id=s.tenant_id, item_id="i1").id == u.id
    _disable(u)
    s.flush()
    with pytest.raises(LookupError):
        resolve_owner_user(s, tenant_id=s.tenant_id, item_id="i1")


def test_disabled_admins_do_not_count_for_anti_lockout(s):
    a = _user(s, "a", admin=True)
    _user(s, "b", admin=True)
    needed = ["admin.users.manage"]
    assert count_users_with_privileges(s, tenant_id=s.tenant_id, privileges=needed) == 2
    _disable(a)
    s.flush()
    assert count_users_with_privileges(s, tenant_id=s.tenant_id, privileges=needed) == 1
```

(Si `Item(...)` exige d'autres colonnes, les ajouter d'après `core/app/items/models.py`. Si v0.3 a retiré SQLite des
tests, remplacer la fixture par `pg_session_factory` de `conftest.py`.)

Ajouter dans ce même fichier un test par point de contrôle webhook, en s'appuyant sur les tests existants de ces
modules (`grep -ln "SP-L2 I3" core/tests`) : copier le test « propriétaire effacé » et remplacer l'effacement par
`_disable(owner)`, pour `webhooks/triggers.py`, `webhooks/delivery.py` et `alerts/notify.py`.

```python
# core/tests/test_migration_0230_user_disabled.py
# SPDX-License-Identifier: Apache-2.0
"""Migration 0230 (état désactivé, SEC-05) sur base NON vide, aller-retour (piège n°8)."""

import pytest
import sqlalchemy as sa

from alembic import command
from tests.test_migrations_p09 import _cfg, _scalar, _seed_base
from tests.test_migrations_p09 import throwaway_database_url as _throwaway

pytestmark = pytest.mark.postgis
throwaway_database_url = _throwaway
PREVIOUS = "<TÊTE_AVANT_0230>"  # remplacer par la sortie de `uv run alembic heads` avant 0230


def test_0230_round_trips_on_a_populated_base(throwaway_database_url, monkeypatch):
    url = throwaway_database_url
    command.upgrade(_cfg(), PREVIOUS)
    eng = sa.create_engine(url)
    with eng.begin() as conn:
        _seed_base(conn)
    eng.dispose()
    command.upgrade(_cfg(), "0230")
    assert _scalar(url, "SELECT disabled_at IS NULL FROM users WHERE id='u1'") is True
    with sa.create_engine(url).begin() as conn:
        conn.execute(sa.text("UPDATE users SET disabled_at = now(), disabled_source = 'admin' WHERE id='u1'"))
    with pytest.raises(RuntimeError, match="comptes désactivés"):
        command.downgrade(_cfg(), PREVIOUS)
    monkeypatch.setenv("GEOSTUDIO_ALLOW_DESTRUCTIVE_DOWNGRADE", "1")
    command.downgrade(_cfg(), PREVIOUS)
    assert _scalar(url, "SELECT count(*) FROM users") == 1
    command.upgrade(_cfg(), "0230")
    assert _scalar(url, "SELECT disabled_at IS NULL FROM users WHERE id='u1'") is True
```

`PREVIOUS` n'est pas un placeholder à laisser : l'implémenteur y écrit la révision réelle lue au Step 3 (même valeur
que `down_revision` de 0230).

- [ ] **Step 2 : rouge** — Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_sec uv run pytest tests/test_user_disabled_state.py tests/test_migration_0230_user_disabled.py -q --basetemp=$SCRATCH/pt-sec` ; attendu : ÉCHECS (`AttributeError: 'User' object has no attribute 'is_active'`, révision 0230 inconnue).

- [ ] **Step 3 : implémentation**

`cd core && uv run alembic heads` → noter la tête (ex. `0229`).

```python
# core/alembic/versions/0230_user_disabled_state.py
# SPDX-License-Identifier: Apache-2.0
"""État « désactivé » d'un compte (SEC-05)

`disabled_at` posé par app.compliance.accounts.disable_user (route admin ou synchro Keycloak) ;
`disabled_source` : admin | idp | idp_deleted (seul `idp` est réactivé automatiquement).

Revision ID: 0230
Revises: <tête lue par alembic heads>
Create Date: 2026-12-06
"""

import sqlalchemy as sa

from alembic import op

revision = "0230"
down_revision = "<tête lue par alembic heads>"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("disabled_at", sa.DateTime(), nullable=True))
    op.add_column("users", sa.Column("disabled_source", sa.String(length=16), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "disabled_source")
    op.drop_column("users", "disabled_at")
```

(Les deux `<tête lue par alembic heads>` sont remplacés par la même valeur réelle, puis `PREVIOUS` du test aussi.)

`core/app/migration_guard.py`, dans `DROPPED_COLUMNS` :

```python
    "0230": (
        (
            "comptes désactivés (le downgrade les réactiverait)",
            "SELECT count(*) FROM users WHERE disabled_at IS NOT NULL",
        ),
    ),
```

et ajuster le `match` du test (`"comptes désactivés"`) si le message assemblé diffère.

`core/app/users/models.py`, après `erased_at` :

```python
    # SEC-05 (migration 0230) : compte désactivé (route admin ou synchro Keycloak). Un compte
    # désactivé n'agit plus par aucun canal (jeton, clé d'API, planification, webhook) ;
    # `disabled_source` : admin | idp | idp_deleted.
    disabled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    disabled_source: Mapped[str | None] = mapped_column(String(16), nullable=True)
```

et dans la classe :

```python
    @property
    def is_active(self) -> bool:
        """Faux pour un compte effacé (RGPD) ou désactivé (SEC-05) : seule source pour décider
        si un compte peut encore agir."""
        return self.erased_at is None and self.disabled_at is None
```

Points de contrôle (remplacements exacts) :
- `apikeys/service.py:158` : `if user is None or not user.is_active:`
- `auth/dependency.py:291` : `if user is None or not user.is_active:  # AUD-094, SEC-05`
- `jobs/common.py:62` : `if user is None or not user.is_active:` et message `"… is unavailable (owner anonymized, disabled or missing)"`
- `webhooks/triggers.py:132` et `webhooks/delivery.py:88` : `if owner is not None and owner.is_active  # revue SP-L2 I3, SEC-05`
- `alerts/notify.py:43` : `return user if user is not None and user.is_active else None  # AUD-094, SEC-05`
- `pipelines/repository.py:529` : `.where(Item.id.in_([c[0] for c in candidates]), or_(User.erased_at.is_not(None), User.disabled_at.is_not(None)))`
  (importer `or_` depuis `sqlalchemy`) et commentaire « AUD-084, SEC-05 : propriétaire anonymisé ou désactivé ».
- `roles/repository.py:170` et `:190` : `.where(User.tenant_id == tenant_id, User.erased_at.is_(None), User.disabled_at.is_(None))`
- `users/repository.py`, au début du bloc `if not just_created:` :

```python
        if user.disabled_at is not None:  # SEC-05 : aussi l'identité MCP (même fonction)
            raise HTTPException(status_code=403, detail="this account is disabled")
```

Vérifier ensuite par `grep -rn "erased_at" core/app --include=*.py` qu'aucun autre site ne décide d'une **action**
sans `is_active` (les sites d'affichage et de comptage de quota restent tels quels).

- [ ] **Step 4 : falsification** — remettre `user.erased_at is not None` dans `apikeys/service.py` : le test de clé échoue ; remettre `is_active`.

- [ ] **Step 5 : vert** — Run : même commande qu'au Step 2, plus `tests/test_model_alembic_parity.py tests/test_apikeys_admin.py tests/test_compliance_routes.py` ; attendu : vert.

- [ ] **Step 6 : régénérer OpenAPI + types** (modèle `User` exposé ? sinon diff vide, légitime) :

```bash
cd core && PYTHONPATH=. CORE_SECRETS_MASTER_KEY="AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=" \
  uv run python scripts/export_openapi.py openapi.json
cd ../shell && npm run gen:api-types
```

- [ ] **Step 7 : commit**

```bash
git add core/alembic/versions/0230_user_disabled_state.py core/app/users/models.py core/app/migration_guard.py \
  core/app/users/repository.py core/app/apikeys/service.py core/app/auth/dependency.py core/app/jobs/common.py \
  core/app/webhooks/triggers.py core/app/webhooks/delivery.py core/app/alerts/notify.py \
  core/app/pipelines/repository.py core/app/roles/repository.py core/tests/test_user_disabled_state.py \
  core/tests/test_migration_0230_user_disabled.py
git commit -m "feat(core): état désactivé d'un compte refusé à tous les points d'entrée

SEC-05 : users.disabled_at (migration 0230, downgrade gardé), User.is_active
consulté par jeton OIDC et MCP, clé d'API, jeton d'export, planifications,
webhooks, alertes et anti-lockout.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10 : désactiver et réactiver un compte, révocation de tout ce qui agit en son nom

**Files:**
- Create: `core/app/compliance/accounts.py`
- Modify: `core/app/compliance/service.py:82-147` (`anonymize_user` appelle `revoke_user_credentials`)
- Modify: `core/app/compliance/routes.py` (2 routes)
- Modify: `core/app/auth/routes.py:162-172` (`_user_json` expose `disabledAt`)
- Modify: `docs/revue/inventaire-fonctionnalites.jsonl` (1 ligne), `core/openapi.json`, `shell/src/api/generated/core-schema.d.ts`
- Test: `core/tests/test_account_disable.py` (créé)

**Interfaces:**
- Consumes : `User.is_active`, `User.disabled_at`, `User.disabled_source` (tâche 9) ;
  `app.apikeys.service.revoke_all_for_user(session, *, tenant_id, user_id)`.
- Produces :
  - `revoke_user_credentials(session: Session, *, tenant_id: str, user_id: str, reason: str) -> None`
  - `disable_user(session: Session, *, tenant_id: str, user_id: str, actor_id: str | None, source: str) -> User`
  - `enable_user(session: Session, *, tenant_id: str, user_id: str, actor_id: str | None, source: str) -> User`
  - exceptions `AccountLockoutError`, `AccountErasedError`
  - `POST /v1/compliance/users/{user_id}/disable` et `POST /v1/compliance/users/{user_id}/enable` →
    `{"id": str, "disabledAt": str | None}` ; privilège `admin.users.manage` ; session interactive seulement ;
    409 sur soi-même, dernier admin, compte effacé ; 404 hors tenant.
- Constats : SEC-05 (révocation des clés, liens, webhooks et planifications).

La révocation reprend exactement celle de l'effacement RGPD (clés d'API, jetons de webhook entrant, liens de partage,
webhooks sortants, déclencheurs fichier), extraite dans une fonction commune, plus les jetons de soumission publique
(`SubmissionToken.created_by`, absents de l'effacement jusqu'ici). Les planifications (pipelines, rapports, alertes) ne
sont pas réécrites : elles cessent d'agir parce que `resolve_owner_user` et le balayage des pipelines refusent un
propriétaire inactif (tâche 9), et reprennent si le compte est réactivé. Une réactivation ne restaure aucun
identifiant révoqué.

- [ ] **Step 1 : tests rouges**

```python
# core/tests/test_account_disable.py
# SPDX-License-Identifier: Apache-2.0
"""SEC-05 : désactivation d'un compte et révocation de tout ce qui agit en son nom."""

import pytest
from sqlalchemy import select

from app.apikeys import service as api_key_service
from app.apikeys.models import ApiKey
from app.audit.models import AuditLog
from app.compliance.accounts import AccountLockoutError, disable_user, enable_user
from app.sharing.models import ShareLink
from tests.test_compliance_routes import _as_user_id, env  # noqa: F401  (fixture)


def _session(client):
    return client.session_factory()


def test_disable_revokes_keys_and_links_and_is_audited(env):  # noqa: F811
    app, client, admin_id, regular_id, _ = env
    with _session(client) as s:
        from app.users.models import User

        user = s.get(User, regular_id)
        api_key_service.create_api_key(s, user=user, name="k", expires_in_days=30)
        s.commit()
        disable_user(s, tenant_id=user.tenant_id, user_id=regular_id, actor_id=admin_id, source="admin")
        s.commit()
        assert s.get(User, regular_id).disabled_at is not None
        keys = s.scalars(select(ApiKey).where(ApiKey.created_by == regular_id)).all()
        assert keys and all(k.revoked_at is not None for k in keys)
        assert s.scalars(
            select(ShareLink).where(ShareLink.created_by == regular_id, ShareLink.revoked_at.is_(None))
        ).all() == []
        actions = s.scalars(select(AuditLog.action).where(AuditLog.object_id == regular_id)).all()
        assert "user.disable" in actions


def test_disable_is_idempotent_and_enable_clears_the_state(env):  # noqa: F811
    _, client, admin_id, regular_id, _ = env
    with _session(client) as s:
        from app.users.models import User

        tenant_id = s.get(User, regular_id).tenant_id
        disable_user(s, tenant_id=tenant_id, user_id=regular_id, actor_id=admin_id, source="idp")
        disable_user(s, tenant_id=tenant_id, user_id=regular_id, actor_id=admin_id, source="idp")
        enable_user(s, tenant_id=tenant_id, user_id=regular_id, actor_id=admin_id, source="idp")
        user = s.get(User, regular_id)
        assert user.disabled_at is None and user.disabled_source is None


def test_cannot_disable_the_last_admin(env):  # noqa: F811
    _, client, admin_id, _, _ = env
    with _session(client) as s:
        from app.users.models import User

        with pytest.raises(AccountLockoutError):
            disable_user(s, tenant_id=s.get(User, admin_id).tenant_id, user_id=admin_id, actor_id=None, source="idp")


def test_disable_route_requires_the_privilege_and_refuses_self(env):  # noqa: F811
    app, client, admin_id, regular_id, outsider_id = env
    _as_user_id(app, client.session_factory, regular_id)
    assert client.post(f"/v1/compliance/users/{admin_id}/disable").status_code == 403
    _as_user_id(app, client.session_factory, admin_id)
    assert client.post(f"/v1/compliance/users/{admin_id}/disable").status_code == 409
    assert client.post(f"/v1/compliance/users/{outsider_id}/disable").status_code == 404
    response = client.post(f"/v1/compliance/users/{regular_id}/disable")
    assert response.status_code == 200 and response.json()["disabledAt"]
    listed = {u["id"]: u for u in client.get("/v1/users?page=1&pageSize=50").json()["users"]}
    assert listed[regular_id]["disabledAt"]
    response = client.post(f"/v1/compliance/users/{regular_id}/enable")
    assert response.status_code == 200 and response.json()["disabledAt"] is None


def test_erasure_still_revokes_everything_through_the_shared_helper(env):  # noqa: F811
    from app.compliance import service

    assert "revoke_user_credentials" in service.anonymize_user.__code__.co_names
```

(Créer un `ShareLink` du compte dans le premier test avec la fabrique des tests existants de liens de partage, `grep -ln "ShareLink(" core/tests`, pour que l'assertion de révocation porte sur une ligne réelle.)

- [ ] **Step 2 : rouge** — Run : `cd core && uv run pytest tests/test_account_disable.py -q --basetemp=$SCRATCH/pt-sec` ; attendu : `ModuleNotFoundError: app.compliance.accounts`.

- [ ] **Step 3 : implémentation**

```python
# core/app/compliance/accounts.py
# SPDX-License-Identifier: Apache-2.0
"""Cycle de vie d'un compte (SEC-05) : désactivation, réactivation, révocation commune avec
l'effacement RGPD. Placé dans app.compliance : seule couche qui peut importer à la fois clés
d'API, partage, webhooks, pipelines et soumissions publiques (contrat de couches)."""

from datetime import UTC, datetime

from sqlalchemy import delete, update
from sqlalchemy.orm import Session

from app.apikeys.service import revoke_all_for_user
from app.audit.writer import write_audit
from app.outbox.models import OutboundWebhook
from app.pipelines.models import PipelineWebhookToken
from app.public_submit.models import SubmissionToken
from app.roles.repository import count_users_with_privileges, get_role
from app.sharing.models import ShareLink
from app.users.models import User
from app.webhooks.models import FileTrigger

ANTI_LOCKOUT_PRIVILEGES = ("admin.users.manage", "admin.roles.manage")


class AccountLockoutError(Exception):
    """La cible est le dernier titulaire d'un privilège anti-lockout du tenant."""


class AccountErasedError(Exception):
    """Un compte effacé (RGPD) n'a plus d'état à changer."""


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def last_anti_lockout_privilege(session: Session, *, tenant_id: str, user: User) -> str | None:
    role = get_role(session, tenant_id=tenant_id, role_id=user.role_id)
    if role is None:
        return None
    for privilege in ANTI_LOCKOUT_PRIVILEGES:
        if privilege in role.privileges and (
            count_users_with_privileges(session, tenant_id=tenant_id, privileges=[privilege]) == 1
        ):
            return privilege
    return None


def revoke_user_credentials(session: Session, *, tenant_id: str, user_id: str, reason: str) -> None:
    """Plus rien n'agit au nom du compte : clés d'API, jetons de webhook entrant, liens de
    partage, jetons de soumission publique, webhooks sortants, déclencheurs fichier."""
    now = _now()
    revoke_all_for_user(session, tenant_id=tenant_id, user_id=user_id)
    session.execute(
        delete(PipelineWebhookToken).where(
            PipelineWebhookToken.tenant_id == tenant_id, PipelineWebhookToken.created_by == user_id
        )
    )
    session.execute(
        update(ShareLink)
        .where(ShareLink.tenant_id == tenant_id, ShareLink.created_by == user_id, ShareLink.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    session.execute(
        update(SubmissionToken)
        .where(
            SubmissionToken.tenant_id == tenant_id,
            SubmissionToken.created_by == user_id,
            SubmissionToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    session.execute(
        update(OutboundWebhook)
        .where(OutboundWebhook.tenant_id == tenant_id, OutboundWebhook.created_by == user_id)
        .values(enabled=False, disabled_reason=reason)
    )
    session.execute(
        update(FileTrigger)
        .where(FileTrigger.tenant_id == tenant_id, FileTrigger.created_by == user_id)
        .values(enabled=False, last_error=reason)
    )


def _target(session: Session, tenant_id: str, user_id: str) -> User:
    user = session.get(User, user_id)
    if user is None or user.tenant_id != tenant_id:
        raise LookupError(f"user '{user_id}' not found in tenant '{tenant_id}'")
    if user.erased_at is not None:
        raise AccountErasedError(user_id)
    return user


def disable_user(
    session: Session, *, tenant_id: str, user_id: str, actor_id: str | None, source: str
) -> User:
    user = _target(session, tenant_id, user_id)
    if user.disabled_at is not None:
        return user
    privilege = last_anti_lockout_privilege(session, tenant_id=tenant_id, user=user)
    if privilege is not None:
        raise AccountLockoutError(f"cannot disable the last holder of '{privilege}' in this tenant")
    user.disabled_at = _now()
    user.disabled_source = source
    revoke_user_credentials(session, tenant_id=tenant_id, user_id=user_id, reason="compte désactivé")
    session.flush()
    write_audit(
        session, tenant_id=tenant_id, actor_id=actor_id, actor_kind="user" if actor_id else "system",
        action="user.disable", object_type="user", object_id=user_id, payload={"source": source},
    )
    return user


def enable_user(
    session: Session, *, tenant_id: str, user_id: str, actor_id: str | None, source: str
) -> User:
    user = _target(session, tenant_id, user_id)
    if user.disabled_at is None:
        return user
    user.disabled_at = None
    user.disabled_source = None
    session.flush()
    write_audit(
        session, tenant_id=tenant_id, actor_id=actor_id, actor_kind="user" if actor_id else "system",
        action="user.enable", object_type="user", object_id=user_id, payload={"source": source},
    )
    return user
```

Vérifier les chemins d'import réels des modèles (`grep -rn "class OutboundWebhook\|class FileTrigger\|class PipelineWebhookToken\|class ShareLink" core/app`)
et les reprendre de `core/app/compliance/service.py` qui les importe déjà ; vérifier aussi la valeur `actor_kind`
acceptée pour un acteur système (`grep -rn "actor_kind=" core/app | sort | uniq -c`), et utiliser celle de la synchro
existante la plus proche (ex. `"schedule"`/`"system"`).

`core/app/compliance/service.py` : remplacer dans `anonymize_user` les blocs de révocation (de `revoke_all_for_user(…)`
inclus jusqu'à la mise à jour de `FileTrigger` incluse, en gardant les suppressions `Notification`, `GroupMember`,
`SavedQuery`) par :

```python
    revoke_user_credentials(session, tenant_id=tenant_id, user_id=user_id, reason="compte créateur effacé")
```

et remplacer la boucle anti-lockout par `last_anti_lockout_privilege` (même message d'exception
`AnonymizationLockoutError`). Retirer les imports devenus inutiles (ruff le signale).

`core/app/compliance/routes.py` :

```python
@router.post("/users/{user_id}/disable", dependencies=[Depends(forbid_api_key)])
def disable_account(
    user_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> dict[str, str | None]:
    """SEC-05 : désactive un compte et révoque clés d'API, liens, jetons et webhooks."""
    require_privilege(session, user, Privilege.ADMIN_USERS_MANAGE.value)
    if user_id == user.id:
        raise HTTPException(status_code=409, detail="cannot disable your own account")
    try:
        target = disable_user(session, tenant_id=user.tenant_id, user_id=user_id, actor_id=user.id, source="admin")
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="user not found") from exc
    except (AccountLockoutError, AccountErasedError) as exc:
        raise HTTPException(status_code=409, detail=str(exc) or "user already erased") from exc
    session.commit()
    return {"id": target.id, "disabledAt": target.disabled_at.isoformat() if target.disabled_at else None}


@router.post("/users/{user_id}/enable", dependencies=[Depends(forbid_api_key)])
def enable_account(
    user_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
) -> dict[str, str | None]:
    require_privilege(session, user, Privilege.ADMIN_USERS_MANAGE.value)
    try:
        target = enable_user(session, tenant_id=user.tenant_id, user_id=user_id, actor_id=user.id, source="admin")
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="user not found") from exc
    except AccountErasedError as exc:
        raise HTTPException(status_code=409, detail="user already erased") from exc
    session.commit()
    return {"id": target.id, "disabledAt": None}
```

(Reprendre les imports `get_current_user`, `get_session`, `require_privilege`, `Privilege`, `forbid_api_key` tels que
la route d'effacement du même fichier les utilise ; suivre son patron de commit de session.)

`core/app/auth/routes.py`, `_user_json` : ajouter `"disabledAt": user.disabled_at.isoformat() if user.disabled_at else None,`.

`docs/revue/inventaire-fonctionnalites.jsonl` — ajouter une ligne :

```json
{"id": "users-desactiver-et-reactiver-un-compte-revocation-des-acces", "domaine": "users", "fonctionnalite": "Désactiver et réactiver un compte (révocation des accès)", "description": "POST /compliance/users/{id}/disable (admin.users.manage, session interactive) pose users.disabled_at, révoque clés d'API, liens de partage, jetons de webhook et de soumission, coupe webhooks sortants et déclencheurs ; planifications suspendues tant que le compte est inactif. /enable lève l'état sans restaurer les accès. Audité (user.disable/user.enable). SEC-05.", "preuve": ["core/app/compliance/accounts.py", "core/app/compliance/routes.py"], "surfaces": {"rest": ["POST /v1/compliance/users/{user_id}/disable", "POST /v1/compliance/users/{user_id}/enable"], "mcp": [], "shell": [], "autre": []}, "publiques": [], "priorite": "haute", "priorite_source": "v04-securite-identite", "note_sp42": "", "note_sp42_date": "2026-12-06"}
```

- [ ] **Step 4 : falsification** — retirer l'appel `revoke_user_credentials` de `disable_user` : le premier test échoue ; remettre.

- [ ] **Step 5 : vert** — Run : `cd core && uv run pytest tests/test_account_disable.py tests/test_compliance_routes.py tests/test_feature_inventory.py -q --basetemp=$SCRATCH/pt-sec` ; attendu : vert.

- [ ] **Step 6 : OpenAPI + types**

```bash
cd core && PYTHONPATH=. CORE_SECRETS_MASTER_KEY="AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=" \
  uv run python scripts/export_openapi.py openapi.json
cd ../shell && npm run gen:api-types && git diff --stat src/api/generated/core-schema.d.ts
```

Attendu : diff non vide (deux routes nouvelles).

- [ ] **Step 7 : commit**

```bash
git add core/app/compliance/accounts.py core/app/compliance/service.py core/app/compliance/routes.py \
  core/app/auth/routes.py core/tests/test_account_disable.py core/openapi.json \
  shell/src/api/generated/core-schema.d.ts docs/revue/inventaire-fonctionnalites.jsonl
git commit -m "feat(core): désactiver et réactiver un compte, révocation commune avec l'effacement

SEC-05 : clés d'API, liens de partage, jetons de webhook et de soumission
révoqués, webhooks et déclencheurs coupés ; anti-lockout ; audit.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 11 : synchronisation de l'état des comptes depuis Keycloak, chaque minute

**Files:**
- Create: `core/app/compliance/identity_sync.py`
- Modify: `core/app/compliance/jobs.py` (tâche périodique)
- Modify: `docker-compose.yml` (service `worker` : `CORE_OIDC_JWKS_URL`, `CORE_IDENTITY_SYNC_CLIENT_SECRET`),
  `docker-compose.prod.yml` (service `worker` : `CORE_OIDC_JWKS_URL` en `/auth`), `deploy/helm/geostudio/templates/worker.yaml`
  (secret optionnel)
- Test: `core/tests/test_identity_sync.py` (créé), `core/tests/test_deployability.py`

**Interfaces:**
- Consumes : `disable_user`, `enable_user`, `AccountLockoutError` (tâche 10) ; client `geostudio-identity-sync` et
  `CORE_IDENTITY_SYNC_CLIENT_SECRET` (tâche 8) ; `CORE_OIDC_JWKS_URL` existant.
- Produces :
  - `realm_base_from_jwks(jwks_url: str) -> str | None`
  - `fetch_admin_token(client: httpx.Client, realm_base: str, secret: str) -> str`
  - `fetch_disabled_subs(client, realm_base, token) -> set[str]`
  - `fetch_deleted_subs(client, realm_base, token, subs: set[str]) -> set[str]`
  - `credential_holder_subs(session) -> set[str]`
  - `sync_identity_states(session, *, disabled_subs: set[str], deleted_subs: set[str]) -> tuple[int, int]` (désactivés, réactivés)
  - tâche `sync_identity_states_task(timestamp: int)` (procrastinate, file `etl`, cron `* * * * *`)
- Constats : SEC-05 (« synchronisé depuis Keycloak … ≤ 1 min »).

Choix : une lecture périodique de l'API d'administration Keycloak (pas d'événement admin : Keycloak n'a pas
d'écouteur HTTP natif, il faudrait une extension SPI). Le cron d'une minute de procrastinate est la granularité
minimale : délai maximal ≈ 60 s + durée du tick. Dès que le cœur a posé `disabled_at`, tout jeton encore valide
(durée de vie 300 s) est refusé par `get_or_create_user` (tâche 9). Un compte **supprimé** de Keycloak est détecté
seulement s'il détient encore un accès actif (clé, lien, jeton, webhook) : borne le nombre d'appels. Aucune URL
nouvelle : la base du realm se déduit de `CORE_OIDC_JWKS_URL` (déjà interne au réseau Docker).

- [ ] **Step 1 : tests rouges**

```python
# core/tests/test_identity_sync.py
# SPDX-License-Identifier: Apache-2.0
"""SEC-05 : synchronisation de l'état des comptes depuis Keycloak (désactivation ≤ 1 tick)."""

import httpx
from sqlalchemy import select

from app.apikeys import service as api_key_service
from app.apikeys.models import ApiKey
from app.compliance import identity_sync
from app.users.models import User
from tests.test_compliance_routes import env  # noqa: F401  (fixture)

BASE = "http://keycloak:8080/auth/realms/geostudio"


def test_realm_base_is_derived_from_the_jwks_url():
    assert identity_sync.realm_base_from_jwks(BASE + "/protocol/openid-connect/certs") == BASE
    assert identity_sync.realm_base_from_jwks("http://other/jwks.json") is None


def _transport(disabled: list[dict], missing: set[str]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/protocol/openid-connect/token"):
            assert b"client_id=geostudio-identity-sync" in request.content
            return httpx.Response(200, json={"access_token": "tok"})
        assert request.headers["Authorization"] == "Bearer tok"
        if request.url.path.endswith("/admin/realms/geostudio/users"):
            first = int(request.url.params["first"])
            return httpx.Response(200, json=disabled[first : first + int(request.url.params["max"])])
        sub = request.url.path.rsplit("/", 1)[1]
        return httpx.Response(404 if sub in missing else 200, json={"id": sub, "enabled": True})

    return httpx.MockTransport(handler)


def test_fetchers_page_through_disabled_users_and_detect_deleted_ones(monkeypatch):
    monkeypatch.setattr(identity_sync, "PAGE", 2)
    disabled = [{"id": f"s{i}", "enabled": False} for i in range(3)] + [{"id": "on", "enabled": True}]
    with httpx.Client(transport=_transport(disabled, {"gone"})) as client:
        token = identity_sync.fetch_admin_token(client, BASE, "secret")
        assert identity_sync.fetch_disabled_subs(client, BASE, token) == {"s0", "s1", "s2"}
        assert identity_sync.fetch_deleted_subs(client, BASE, token, {"gone", "here"}) == {"gone"}


def test_sync_disables_revokes_and_reenables_only_idp_disabled_accounts(env):  # noqa: F811
    _, client, admin_id, regular_id, _ = env
    with client.session_factory() as s:
        regular = s.get(User, regular_id)
        api_key_service.create_api_key(s, user=regular, name="k", expires_in_days=30)
        s.commit()
        assert identity_sync.credential_holder_subs(s) == {"regular-sub"}
        assert identity_sync.sync_identity_states(s, disabled_subs={"regular-sub"}, deleted_subs=set()) == (1, 0)
        s.commit()
        assert s.get(User, regular_id).disabled_source == "idp"
        assert all(k.revoked_at for k in s.scalars(select(ApiKey).where(ApiKey.created_by == regular_id)))
        assert identity_sync.sync_identity_states(s, disabled_subs=set(), deleted_subs=set()) == (0, 1)
        s.commit()
        assert s.get(User, regular_id).disabled_at is None


def test_sync_never_reenables_an_admin_disabled_or_deleted_account(env):  # noqa: F811
    _, client, admin_id, regular_id, _ = env
    with client.session_factory() as s:
        identity_sync.sync_identity_states(s, disabled_subs=set(), deleted_subs={"regular-sub"})
        s.commit()
        assert s.get(User, regular_id).disabled_source == "idp_deleted"
        assert identity_sync.sync_identity_states(s, disabled_subs=set(), deleted_subs=set()) == (0, 0)


def test_sync_skips_the_last_admin_instead_of_failing(env):  # noqa: F811
    _, client, admin_id, _, _ = env
    with client.session_factory() as s:
        assert identity_sync.sync_identity_states(s, disabled_subs={"admin-sub"}, deleted_subs=set()) == (0, 0)
        assert s.get(User, admin_id).disabled_at is None


def test_task_is_a_noop_without_secret(monkeypatch):
    from app.compliance.jobs import sync_identity_states_task

    monkeypatch.delenv("CORE_IDENTITY_SYNC_CLIENT_SECRET", raising=False)
    called = []
    monkeypatch.setattr(identity_sync, "fetch_admin_token", lambda *a: called.append(1))
    sync_identity_states_task(0)
    assert called == []
```

Dans `core/tests/test_deployability.py` :

```python
def test_identity_sync_is_wired_to_the_worker():
    env = _env(services(BASE)["worker"])
    assert env["CORE_IDENTITY_SYNC_CLIENT_SECRET"] == "${CORE_IDENTITY_SYNC_CLIENT_SECRET:-}"
    assert "/protocol/openid-connect/certs" in env["CORE_OIDC_JWKS_URL"]
    prod = _env(services(PROD)["worker"])
    assert prod["CORE_OIDC_JWKS_URL"] == "http://keycloak:8080/auth/realms/geostudio/protocol/openid-connect/certs"
```

- [ ] **Step 2 : rouge** — Run : `cd core && uv run pytest tests/test_identity_sync.py tests/test_deployability.py -q --basetemp=$SCRATCH/pt-sec -k "identity"` ; attendu : ÉCHECS d'import.

- [ ] **Step 3 : implémentation**

```python
# core/app/compliance/identity_sync.py
# SPDX-License-Identifier: Apache-2.0
"""Synchronisation de l'état des comptes depuis Keycloak (SEC-05).

Lecture seule de l'API d'administration avec le client de service `geostudio-identity-sync`
(rôle realm-management/view-users, créé par scripts/install.sh). Appel interne au réseau
Docker (même hôte que le JWKS, déjà sans garde d'egress)."""

import logging

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.apikeys.models import ApiKey
from app.compliance.accounts import AccountLockoutError, disable_user, enable_user
from app.outbox.models import OutboundWebhook
from app.sharing.models import ShareLink
from app.users.models import User

logger = logging.getLogger(__name__)
CLIENT_ID = "geostudio-identity-sync"
PAGE = 500
_CERTS = "/protocol/openid-connect/certs"


def realm_base_from_jwks(jwks_url: str) -> str | None:
    if not jwks_url.endswith(_CERTS) or "/realms/" not in jwks_url:
        return None
    return jwks_url[: -len(_CERTS)]


def _admin_base(realm_base: str) -> str:
    return realm_base.replace("/realms/", "/admin/realms/", 1)


def fetch_admin_token(client: httpx.Client, realm_base: str, secret: str) -> str:
    response = client.post(
        f"{realm_base}/protocol/openid-connect/token",
        data={"grant_type": "client_credentials", "client_id": CLIENT_ID, "client_secret": secret},
    )
    response.raise_for_status()
    return str(response.json()["access_token"])


def fetch_disabled_subs(client: httpx.Client, realm_base: str, token: str) -> set[str]:
    headers = {"Authorization": f"Bearer {token}"}
    disabled: set[str] = set()
    first = 0
    while True:
        response = client.get(
            f"{_admin_base(realm_base)}/users",
            params={"enabled": "false", "briefRepresentation": "true", "first": first, "max": PAGE},
            headers=headers,
        )
        response.raise_for_status()
        page = response.json()
        # Filtre aussi côté client : le paramètre `enabled` n'est pas garanti sur toutes les versions.
        disabled |= {u["id"] for u in page if not u.get("enabled", True)}
        if len(page) < PAGE:
            return disabled
        first += PAGE


def fetch_deleted_subs(client: httpx.Client, realm_base: str, token: str, subs: set[str]) -> set[str]:
    headers = {"Authorization": f"Bearer {token}"}
    deleted = set()
    for sub in sorted(subs):
        response = client.get(f"{_admin_base(realm_base)}/users/{sub}", headers=headers)
        if response.status_code == 404:
            deleted.add(sub)
        else:
            response.raise_for_status()
    return deleted


def credential_holder_subs(session: Session) -> set[str]:
    """Comptes actifs qui détiennent encore un accès agissant en leur nom (borne les appels)."""
    holders = (
        select(ApiKey.created_by).where(ApiKey.revoked_at.is_(None))
        .union(select(ShareLink.created_by).where(ShareLink.revoked_at.is_(None)))
        .union(select(OutboundWebhook.created_by).where(OutboundWebhook.enabled.is_(True)))
    )
    return set(
        session.scalars(
            select(User.oidc_sub).where(
                User.id.in_(holders), User.disabled_at.is_(None), User.erased_at.is_(None)
            )
        )
    )


def sync_identity_states(
    session: Session, *, disabled_subs: set[str], deleted_subs: set[str]
) -> tuple[int, int]:
    gone = disabled_subs | deleted_subs
    disabled = enabled = 0
    for user in session.scalars(
        select(User).where(User.oidc_sub.in_(gone), User.disabled_at.is_(None), User.erased_at.is_(None))
    ).all():
        source = "idp" if user.oidc_sub in disabled_subs else "idp_deleted"
        try:
            disable_user(session, tenant_id=user.tenant_id, user_id=user.id, actor_id=None, source=source)
            disabled += 1
        except AccountLockoutError:
            logger.warning("synchro identité : %s est le dernier administrateur, non désactivé", user.id)
    for user in session.scalars(select(User).where(User.disabled_source == "idp")).all():
        if user.oidc_sub not in gone:
            enable_user(session, tenant_id=user.tenant_id, user_id=user.id, actor_id=None, source="idp")
            enabled += 1
    return disabled, enabled
```

`core/app/compliance/jobs.py` :

```python
@app.periodic(cron="* * * * *")
@app.task(queue="etl", queueing_lock="sync_identity_states_task")
def sync_identity_states_task(timestamp: int) -> None:
    """SEC-05 : un compte désactivé ou supprimé dans Keycloak est désactivé ici en ≤ 1 tick."""
    import httpx

    from app.compliance import identity_sync

    secret = os.environ.get("CORE_IDENTITY_SYNC_CLIENT_SECRET", "")
    base = identity_sync.realm_base_from_jwks(os.environ.get("CORE_OIDC_JWKS_URL", ""))
    if not secret or base is None:
        return
    with httpx.Client(timeout=10) as client:
        token = identity_sync.fetch_admin_token(client, base, secret)
        disabled = identity_sync.fetch_disabled_subs(client, base, token)
        with request_scoped_session(_session_factory()) as session:
            holders = identity_sync.credential_holder_subs(session) - disabled
            deleted = identity_sync.fetch_deleted_subs(client, base, token, holders)
            counts = identity_sync.sync_identity_states(session, disabled_subs=disabled, deleted_subs=deleted)
            session.commit()
    if any(counts):
        logging.getLogger(__name__).info("synchro identité : %d désactivé(s), %d réactivé(s)", *counts)
```

(Le test `test_task_is_a_noop_without_secret` patche `identity_sync.fetch_admin_token` : l'appel doit passer par le
module `identity_sync`, comme ci-dessus.)

Câblage : `docker-compose.yml`, service `worker` :

```yaml
      # SEC-05 : synchro de l'état des comptes (app.compliance.identity_sync) ; vide = coupée.
      CORE_IDENTITY_SYNC_CLIENT_SECRET: ${CORE_IDENTITY_SYNC_CLIENT_SECRET:-}
      CORE_OIDC_JWKS_URL: ${CORE_OIDC_JWKS_URL:-http://keycloak:8080/realms/geostudio/protocol/openid-connect/certs}
```

`docker-compose.prod.yml`, service `worker` (bloc `environment`, créé s'il n'existe pas) :
`CORE_OIDC_JWKS_URL: http://keycloak:8080/auth/realms/geostudio/protocol/openid-connect/certs`.
Helm `templates/worker.yaml` : ajouter `"CORE_IDENTITY_SYNC_CLIENT_SECRET"` à la liste optionnelle de `secretEnv`
(le ConfigMap porte déjà `CORE_OIDC_JWKS_URL`) et un test miroir dans `test_helm_chart.py`.

- [ ] **Step 4 : falsification** — retirer `if user.oidc_sub not in gone` (réactiver tout) : le test « réactive seulement idp » échoue ; remettre.

- [ ] **Step 5 : vert** — Run : `cd core && uv run pytest tests/test_identity_sync.py tests/test_deployability.py tests/test_helm_chart.py -q --basetemp=$SCRATCH/pt-sec` ; attendu : vert (dont `test_every_core_env_var_is_wired_to_a_service`).

- [ ] **Step 6 : commit**

```bash
git add core/app/compliance/identity_sync.py core/app/compliance/jobs.py core/tests/test_identity_sync.py \
  core/tests/test_deployability.py core/tests/test_helm_chart.py docker-compose.yml docker-compose.prod.yml \
  deploy/helm/geostudio/templates/worker.yaml
git commit -m "feat(core): synchronisation de l'état des comptes depuis Keycloak chaque minute

SEC-05 : désactivé ou supprimé dans Keycloak = désactivé et révoqué dans le
cœur en un tick ; réactivation automatique des seules désactivations IdP.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 12 : shell — désactiver et réactiver un compte depuis la page Utilisateurs

**Files:**
- Modify: `shell/src/api/types.ts:156-166` (`UserSummary.disabledAt`), `:898-899` (interface `ItemClient`)
- Modify: `shell/src/api/domains/identity.ts` (2 méthodes), `shell/src/api/domains/identity.hooks.ts` (2 hooks),
  `shell/src/api/hooks.ts` (réexport, si les hooks y sont réexportés)
- Modify: `shell/src/pages/UsersAdminPage.tsx` (colonne Actions)
- Modify: `shell/src/i18n/domains/admin.ts`, `shell/src/i18n/en/admin.ts`
- Test: `shell/src/pages/UsersAdminPage.test.tsx`

**Interfaces:**
- Consumes : `POST /v1/compliance/users/{id}/disable|enable` → `{id, disabledAt}` ; `GET /v1/users` expose `disabledAt` (tâche 10).
- Produces : `ItemClient.disableUser(userId: string): Promise<void>`, `ItemClient.enableUser(userId: string): Promise<void>`,
  `useDisableUser()`, `useEnableUser()` (mutations qui invalident `["users"]`).
- Constats : SEC-05 (état visible et actionnable côté admin).

- [ ] **Step 1 : tests rouges** — ajouter à `shell/src/pages/UsersAdminPage.test.tsx` :

```tsx
test("désactiver un compte demande confirmation puis appelle le cœur (SEC-05)", async () => {
  let called = "";
  server.use(
    http.get("https://core.test/v1/roles", () => HttpResponse.json(ROLES)),
    http.get("https://core.test/v1/users", () =>
      HttpResponse.json({ users: [{ id: "u2", username: "bob", roleSlug: "creator" }], total: 1 }),
    ),
    http.post("https://core.test/v1/compliance/users/u2/disable", () => {
      called = "disable";
      return HttpResponse.json({ id: "u2", disabledAt: "2026-12-06T10:00:00" });
    }),
  );
  render(<Harness />);
  await userEvent.click(await screen.findByRole("button", { name: "Désactiver bob" }));
  const dialog = await screen.findByRole("alertdialog");
  await userEvent.click(within(dialog).getByRole("button", { name: "Désactiver" }));
  await waitFor(() => expect(called).toBe("disable"));
});

test("un compte désactivé est signalé et peut être réactivé (SEC-05)", async () => {
  let called = "";
  server.use(
    http.get("https://core.test/v1/roles", () => HttpResponse.json(ROLES)),
    http.get("https://core.test/v1/users", () =>
      HttpResponse.json({
        users: [{ id: "u2", username: "bob", roleSlug: "creator", disabledAt: "2026-12-06T10:00:00" }],
        total: 1,
      }),
    ),
    http.post("https://core.test/v1/compliance/users/u2/enable", () => {
      called = "enable";
      return HttpResponse.json({ id: "u2", disabledAt: null });
    }),
  );
  render(<Harness />);
  expect(await screen.findByText("Compte désactivé")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Réactiver bob" }));
  await waitFor(() => expect(called).toBe("enable"));
});
```

- [ ] **Step 2 : rouge** — Run : `cd shell && npx vitest run src/pages/UsersAdminPage.test.tsx` ; attendu : 2 ÉCHECS (bouton introuvable).

- [ ] **Step 3 : implémentation**

`types.ts` : dans `UserSummary`, après `erasedAt` :

```ts
  /** SEC-05 : horodatage ISO de la désactivation ; absent/null = compte actif. */
  disabledAt?: string | null;
```

et dans l'interface `ItemClient`, après `eraseUser` :

```ts
  disableUser(userId: string): Promise<void>;
  enableUser(userId: string): Promise<void>;
```

`domains/identity.ts` : ajouter `| "disableUser" | "enableUser"` au `Pick`, et après `eraseUser` :

```ts
    async disableUser(userId: string): Promise<void> {
      await request<void>("POST", `/compliance/users/${userId}/disable`);
    },

    async enableUser(userId: string): Promise<void> {
      await request<void>("POST", `/compliance/users/${userId}/enable`);
    },
```

`domains/identity.hooks.ts`, après `useEraseUser` :

```ts
export function useDisableUser() {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (userId: string) => client.disableUser(userId),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["users"] }),
  });
}

export function useEnableUser() {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (userId: string) => client.enableUser(userId),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["users"] }),
  });
}
```

(et les réexporter depuis `src/api/hooks.ts` si `useEraseUser` l'est.)

`UsersAdminPage.tsx` : importer `useDisableUser, useEnableUser` ; état `const [disabling, setDisabling] = useState<UserSummary | null>(null);` ;

```tsx
  const disableUser = useDisableUser();
  const enableUser = useEnableUser();

  async function confirmDisable() {
    if (!disabling) return;
    const target = disabling;
    setRowError((prev) => (prev?.userId === target.id ? null : prev));
    try {
      await disableUser.mutateAsync(target.id);
    } catch (error) {
      setRowError({ userId: target.id, message: apiErrorMessage(error) });
    } finally {
      setDisabling(null);
    }
  }

  async function handleEnable(user: UserSummary) {
    setRowError((prev) => (prev?.userId === user.id ? null : prev));
    try {
      await enableUser.mutateAsync(user.id);
    } catch (error) {
      setRowError({ userId: user.id, message: apiErrorMessage(error) });
    }
  }
```

(importer `apiErrorMessage` depuis `../api/apiErrorMessage`.) Colonne `actions` :

```tsx
                      render: (u: UserSummary) =>
                        u.erasedAt ? (
                          <span className="text-xs text-ink-2">{t("usersAdmin.erasedBadge")}</span>
                        ) : (
                          <div className="flex flex-wrap items-center gap-2">
                            {u.disabledAt ? (
                              <>
                                <span className="text-xs text-ink-2">{t("usersAdmin.disabledBadge")}</span>
                                <Button
                                  size="sm"
                                  variant="outline"
                                  aria-label={t("usersAdmin.enableAria", { username: u.username })}
                                  disabled={enableUser.isPending}
                                  onClick={() => void handleEnable(u)}
                                >
                                  {t("usersAdmin.enableButton")}
                                </Button>
                              </>
                            ) : (
                              <Button
                                size="sm"
                                variant="outline"
                                aria-label={t("usersAdmin.disableAria", { username: u.username })}
                                onClick={() => setDisabling(u)}
                              >
                                {t("usersAdmin.disableButton")}
                              </Button>
                            )}
                            <Button
                              size="sm"
                              variant="outline"
                              aria-label={t("usersAdmin.eraseAria", { username: u.username })}
                              onClick={() => setErasing(u)}
                            >
                              {t("usersAdmin.eraseButton")}
                            </Button>
                          </div>
                        ),
```

Second `ConfirmDialog` à côté de celui d'effacement :

```tsx
      <ConfirmDialog
        open={!!disabling}
        title={t("usersAdmin.disableConfirmTitle")}
        message={disabling ? t("usersAdmin.disableConfirmMessage", { username: disabling.username }) : ""}
        confirmLabel={t("usersAdmin.disableButton")}
        pending={disableUser.isPending}
        onCancel={() => setDisabling(null)}
        onConfirm={() => void confirmDisable()}
      />
```

i18n — `src/i18n/domains/admin.ts` :

```ts
  "usersAdmin.disableButton": "Désactiver",
  "usersAdmin.disableAria": "Désactiver {username}",
  "usersAdmin.disabledBadge": "Compte désactivé",
  "usersAdmin.enableButton": "Réactiver",
  "usersAdmin.enableAria": "Réactiver {username}",
  "usersAdmin.disableConfirmTitle": "Désactiver le compte",
  "usersAdmin.disableConfirmMessage":
    "{username} ne pourra plus se connecter. Ses clés d'API, liens de partage, jetons et webhooks sont révoqués définitivement ; ses planifications sont suspendues jusqu'à réactivation.",
```

`src/i18n/en/admin.ts` :

```ts
  "usersAdmin.disableButton": "Disable",
  "usersAdmin.disableAria": "Disable {username}",
  "usersAdmin.disabledBadge": "Disabled account",
  "usersAdmin.enableButton": "Re-enable",
  "usersAdmin.enableAria": "Re-enable {username}",
  "usersAdmin.disableConfirmTitle": "Disable account",
  "usersAdmin.disableConfirmMessage":
    "{username} will no longer be able to sign in. Their API keys, share links, tokens and webhooks are permanently revoked; their schedules are suspended until re-enabled.",
```

- [ ] **Step 4 : falsification** — afficher le bouton « Désactiver » même quand `disabledAt` est posé : le second test échoue (« Réactiver bob » absent) ; remettre.

- [ ] **Step 5 : vert** — Run : `cd shell && npx vitest run src/pages/UsersAdminPage.test.tsx src/i18n/domains.test.ts src/api/itemClient.test.ts` puis `npx tsc --noEmit -p .` ; attendu : vert.

- [ ] **Step 6 : commit**

```bash
git add shell/src/api/types.ts shell/src/api/domains/identity.ts shell/src/api/domains/identity.hooks.ts \
  shell/src/api/hooks.ts shell/src/pages/UsersAdminPage.tsx shell/src/pages/UsersAdminPage.test.tsx \
  shell/src/i18n/domains/admin.ts shell/src/i18n/en/admin.ts
git commit -m "feat(shell): désactiver et réactiver un compte depuis la page Utilisateurs

SEC-05 : badge « Compte désactivé », confirmation avant révocation.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 13 : extensions — enregistrement sans `integrity` refusé

**Files:**
- Modify: `core/app/extensions/schemas.py:49,63` (`integrity` obligatoire à la création, non annulable)
- Modify: `core/app/extensions/routes.py:76-115` (activation d'une extension héritée sans SRI refusée)
- Modify: `shell/src/pages/AdminExtensionsPage.tsx:27-60` (champ SRI dans le formulaire rapide)
- Modify: `shell/src/i18n/domains/admin.ts`, `shell/src/i18n/en/admin.ts`, `CHANGELOG.md` (rupture), `core/openapi.json`, types TS
- Test: `core/tests/test_extensions_routes.py`, `shell/src/pages/AdminExtensionsPage.test.tsx`

**Interfaces:**
- Produces : `ExtensionCreate.integrity: Integrity` (obligatoire) ; `ExtensionPatch.integrity: Integrity | None`
  sans `null` explicite accepté ; `PATCH {enabled: true}` sur une extension sans `integrity` → 422.
- Constats : SEC-09 partiel (SRI obligatoire ; la sandbox iframe est en v0.6).

Les extensions déjà enregistrées sans SRI (avant v0.4) continuent de se charger (pas de coupure silencieuse d'un
tableau de bord en production) ; on ne peut plus les **réactiver** ni en créer de nouvelles sans SRI. Le badge
« intégrité manquante » existe déjà dans la page d'admin.

- [ ] **Step 1 : tests rouges** — ajouter à `core/tests/test_extensions_routes.py` (reprendre `_VALID`/le corps de base du fichier sous son nom réel) :

```python
GOOD_SRI = "sha384-" + "A" * 64


def test_register_without_integrity_is_refused_sec_09(env):
    app, client, *_ = env  # adapter au tuple réel de la fixture
    body = {k: v for k, v in BASE_BODY.items() if k != "integrity"}
    response = client.post("/v1/extensions", json=body)
    assert response.status_code == 422
    assert "integrity" in response.text


def test_patch_cannot_clear_integrity_sec_09(env):
    app, client, *_ = env
    client.post("/v1/extensions", json={**BASE_BODY, "integrity": GOOD_SRI})
    response = client.patch(f"/v1/extensions/{BASE_BODY['id']}", json={"integrity": None})
    assert response.status_code == 422


def test_legacy_extension_without_integrity_cannot_be_reenabled_sec_09(env):
    app, client, *_ = env
    client.post("/v1/extensions", json={**BASE_BODY, "integrity": GOOD_SRI})
    with client.session_factory() as s:  # simuler une extension héritée de la v0.3
        from app.extensions.models import Extension

        ext = s.get(Extension, BASE_BODY["id"])
        ext.integrity = None
        ext.enabled = False
        s.commit()
    response = client.patch(f"/v1/extensions/{BASE_BODY['id']}", json={"enabled": True})
    assert response.status_code == 422
```

(Adapter : nom réel du corps de base, accès à la session de la fixture, clé primaire du modèle `Extension` — lire
`core/tests/test_extensions_routes.py:1-70` et `core/app/extensions/models.py`. Ajouter `"integrity": GOOD_SRI` au
corps de base pour que les tests existants restent verts.)

`shell/src/pages/AdminExtensionsPage.test.tsx` :

```tsx
test("le formulaire rapide exige l'empreinte SRI (SEC-09)", async () => {
  // reprendre le harnais du fichier
  render(<Harness />);
  for (const [label, value] of [
    ["Identifiant", "gauge"],
    ["Balise", "x-gauge"],
    ["Libellé", "Jauge"],
    ["URL du module", "https://cdn.example.com/g.js"],
  ] as const) {
    await userEvent.type(await screen.findByLabelText(label), value);
  }
  const submit = screen.getByRole("button", { name: "Enregistrer" });
  expect(submit).toBeDisabled();
  await userEvent.type(screen.getByLabelText("Empreinte SRI (integrity)"), "sha384-abc");
  expect(submit).toBeEnabled();
});
```

(Libellés réels : lire `extensions.field*` et `extensions.registerButton` dans `src/i18n/domains/admin.ts`.)

- [ ] **Step 2 : rouge** — Run : `cd core && uv run pytest tests/test_extensions_routes.py -q --basetemp=$SCRATCH/pt-sec -k sec_09` et `cd shell && npx vitest run src/pages/AdminExtensionsPage.test.tsx` ; attendu : ÉCHECS.

- [ ] **Step 3 : implémentation**

`schemas.py` : `ExtensionCreate.integrity: Integrity` (sans défaut) avec le commentaire
`# SEC-09 (v0.4) : SRI obligatoire tant que les widgets tiers ne sont pas isolés (sandbox iframe, v0.6).` ;
dans `ExtensionPatch`, garder `integrity: Integrity | None = None` et ajouter un validateur :

```python
    @field_validator("integrity", mode="before")
    @classmethod
    def _integrity_cannot_be_cleared(cls, value: object) -> object:
        # SEC-09 : `null` explicite retirerait le SRI d'une extension enregistrée.
        if value is None:
            raise ValueError("integrity cannot be removed (SEC-09)")
        return value
```

(`field_validator` ne s'exécute pas quand la clé est absente : `exclude_unset` des routes reste correct. Importer
`field_validator` depuis `pydantic`.)

`routes.py`, `patch_extension`, après le `if not ext:` :

```python
    if body.enabled is True and not (body.integrity or ext.integrity):
        # SEC-09 : une extension héritée sans SRI ne peut pas être réactivée.
        raise HTTPException(status_code=422, detail="integrity is required to enable an extension (SEC-09)")
```

`AdminExtensionsPage.tsx`, `RegisterForm` : ajouter `integrity` à l'état initial et aux réinitialisations
(`{ id: "", tag: "", label: "", moduleUrl: "", integrity: "" }`), au tableau des champs rendus
(`["id", "tag", "label", "moduleUrl", "integrity"] as const`), la clé i18n `extensions.fieldIntegrity`
(`"Empreinte SRI (integrity)"` / `"SRI hash (integrity)"`). `valid` couvre déjà tous les champs. Vérifier que
`ExtensionCreateInput` (types.ts) a `integrity?: string | null` ; le rendre `integrity: string`.

`CHANGELOG.md`, section `[Unreleased]`, sous-section « Ruptures » (créer si absente) :
`- Extensions : `integrity` (SRI) obligatoire à l'enregistrement ; une extension sans SRI ne peut plus être réactivée ni perdre son SRI par PATCH (SEC-09).`

- [ ] **Step 4 : falsification** — remettre `integrity: Integrity | None = None` dans `ExtensionCreate` : le premier test échoue ; remettre.

- [ ] **Step 5 : vert** — Run : les deux commandes du Step 2 sans `-k`, puis `grep -rln "extensions" core/tests | xargs grep -ln '"moduleUrl"'` et lancer chaque fichier listé (ex. `tests/test_read_only_mode.py`) : ajouter `integrity` aux corps qui en manquent.

- [ ] **Step 6 : OpenAPI + types** (incantation habituelle, diff non vide attendu sur `ExtensionCreate`) puis commit :

```bash
git add core/app/extensions/schemas.py core/app/extensions/routes.py core/tests/test_extensions_routes.py \
  core/tests/test_read_only_mode.py core/openapi.json shell/src/api/generated/core-schema.d.ts shell/src/api/types.ts \
  shell/src/pages/AdminExtensionsPage.tsx shell/src/pages/AdminExtensionsPage.test.tsx \
  shell/src/i18n/domains/admin.ts shell/src/i18n/en/admin.ts CHANGELOG.md
git commit -m "feat(core): extensions sans empreinte SRI refusées à l'enregistrement

SEC-09 partiel : integrity obligatoire, non effaçable, réactivation d'une
extension héritée sans SRI refusée ; sandbox iframe en v0.6.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 14 : DAST en CI, modèle de menace, posture « instance dédiée » et « auto-évaluée »

**Files:**
- Create: `scripts/ci/dast.sh`, `scripts/ci/dast-known-failures.txt`
- Create: `docs/securite/modele-de-menace.md`
- Create: `core/tests/test_security_docs.py`
- Modify: `.github/workflows/ci.yml` (job `stack-smoke` : `setup-uv` + étape DAST)
- Modify: `SECURITY.md`, `README.md` (une section chacun), `docs/revue/2026-09-04-backlog.md` (un `REV-nnn` par
  défaut connu laissé dans `dast-known-failures.txt`)

**Interfaces:**
- Produces : `scripts/ci/dast.sh` (variables `DAST_BASE_URL` défaut `http://localhost:8200`, `DAST_MAX_EXAMPLES`
  défaut `5`, `SCHEMATHESIS_VERSION` épinglée) ; sortie non nulle = 5xx trouvé hors liste connue.
- Constats : SEC-12 (DAST, modèle de menace, mention auto-évaluée — D10), SEC-03/SEC-04 (posture D1 écrite : P5),
  porte V7 « en CI ».

Choix : schemathesis seul (contrat OpenAPI → requêtes générées, vérification `not_a_server_error`), **bloquant**.
Pas de ZAP baseline : le job `stack-smoke` ne démarre pas Traefik, qui porte les en-têtes de sécurité ; un scan passif
du shell nu ne produirait que des avertissements faux (le brief autorise « et/ou »). Le job tourne en
`CORE_AUTH_MODE=mock` : il couvre les routes, pas la validation des jetons OIDC (limite écrite dans le modèle de menace).

- [ ] **Step 1 : tests rouges**

```python
# core/tests/test_security_docs.py
# SPDX-License-Identifier: Apache-2.0
"""SEC-12 (D10) : les pièces de l'auto-évaluation de sécurité existent et restent cohérentes."""

import pathlib
import re

import yaml

REPO = pathlib.Path(__file__).resolve().parents[2]
THREAT_MODEL = REPO / "docs/securite/modele-de-menace.md"
DAST_SH = REPO / "scripts/ci/dast.sh"
KNOWN = REPO / "scripts/ci/dast-known-failures.txt"
SURFACES = (
    "/v1 authentifiée",
    "/mcp",
    "/public",
    "/stac",
    "/dcat",
    "OWS",
    "/records",
    "/embed",
    "/collect",
    "webhooks entrants",
    "extensions",
    "Keycloak",
    "base de données",
)


def test_threat_model_covers_every_exposed_surface():
    text = THREAT_MODEL.read_text()
    for heading in ("## Périmètre et hypothèses", "## Frontières de confiance", "## Menaces par surface", "## Risques résiduels"):
        assert heading in text, heading
    for surface in SURFACES:
        assert surface in text, surface
    assert "STRIDE" in text


def test_dast_runs_blocking_in_stack_smoke():
    ci = yaml.safe_load((REPO / ".github/workflows/ci.yml").read_text())
    steps = ci["jobs"]["stack-smoke"]["steps"]
    dast = [s for s in steps if "scripts/ci/dast.sh" in str(s.get("run", ""))]
    assert len(dast) == 1 and not dast[0].get("continue-on-error")


def test_schemathesis_version_is_pinned_exactly():
    assert re.search(r'SCHEMATHESIS_VERSION:-\d+\.\d+\.\d+\}', DAST_SH.read_text())


def test_every_known_dast_failure_is_tracked_in_the_backlog():
    backlog = (REPO / "docs/revue/2026-09-04-backlog.md").read_text()
    for line in KNOWN.read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        op, _, comment = line.partition("#")
        rev = re.search(r"REV-\d+", comment)
        assert op.strip() and rev, line
        assert rev.group(0) in backlog, rev.group(0)


def test_security_posture_is_written_for_buyers():
    security = (REPO / "SECURITY.md").read_text()
    readme = (REPO / "README.md").read_text()
    assert "instance dédiée" in security and "instance dédiée" in readme
    assert "auto-évaluée" in security
    assert "docs/securite/modele-de-menace.md" in security and "docs/securite/asvs-l2.md" in security
```

- [ ] **Step 2 : rouge** — Run : `cd core && uv run pytest tests/test_security_docs.py -q --basetemp=$SCRATCH/pt-sec` ; attendu : 5 ÉCHECS (`FileNotFoundError`).

- [ ] **Step 3 : vérifier la CLI réelle (piège n°3)**

`uvx schemathesis@latest --version` puis `uvx schemathesis==<version> run --help` : relever la dernière 4.x
publiée et le nom exact des options de filtre (`--exclude-path-regex`, `--exclude-operation-id`), `--checks`,
`--max-examples`, `--header`, `--request-timeout`, `--url` (base des requêtes quand le schéma n'a pas de `servers`).
Adapter le script ci-dessous et noter la version dans le commit.

- [ ] **Step 4 : implémentation**

`scripts/ci/dast.sh` :

```bash
#!/usr/bin/env bash
# SEC-12 (D10) : DAST de l'API du cœur — schemathesis génère des requêtes depuis l'OpenAPI servie
# et échoue sur toute réponse 5xx. Bloquant dans le job CI `stack-smoke` (stack en mode mock :
# couvre les routes, pas la validation OIDC). Défauts connus : dast-known-failures.txt, chacun
# suivi par un REV-nnn du backlog (test_every_known_dast_failure_is_tracked_in_the_backlog).
# Usage : scripts/ci/dast.sh   (DAST_BASE_URL, DAST_MAX_EXAMPLES, SCHEMATHESIS_VERSION surchargeables)
set -euo pipefail
BASE_URL="${DAST_BASE_URL:-http://localhost:8200}"
VERSION="${SCHEMATHESIS_VERSION:-4.0.0}"
KNOWN="$(dirname "$0")/dast-known-failures.txt"
excludes=()
while IFS= read -r line; do
  op="$(printf '%s' "${line%%#*}" | xargs)"
  [ -n "$op" ] && excludes+=(--exclude-operation-id "$op")
done < "$KNOWN"
# /v1/compliance : purge de tenant et effacement, destructifs pour le reste du run.
uvx "schemathesis==${VERSION}" run "${BASE_URL}/openapi.json" \
  --url "$BASE_URL" \
  --checks not_a_server_error \
  --max-examples "${DAST_MAX_EXAMPLES:-5}" \
  --header "Authorization: Bearer dast" \
  --exclude-path-regex '^/v1/compliance/' \
  --request-timeout 30 \
  "${excludes[@]}"
```

(`4.0.0` est remplacé par la version relevée au Step 3.) `chmod +x scripts/ci/dast.sh`.

`scripts/ci/dast-known-failures.txt` :

```
# operationId exclus du DAST, un par ligne, suivi de « # REV-nnn : raison ».
# Toute ligne ajoutée exige l'entrée REV correspondante dans docs/revue/2026-09-04-backlog.md.
```

Exécution locale (sans stack) pour amorcer la liste : base `gs_v1_sec_dast` migrée, cœur lancé en mock.

```bash
psql postgresql://gis:gis@localhost:5433/postgres -c 'CREATE DATABASE gs_v1_sec_dast'
cd core && export DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_sec_dast \
  CORE_AUTH_MODE=mock CORE_ENV=development \
  CORE_SECRETS_MASTER_KEY="AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8="
uv run alembic upgrade head && (uv run uvicorn app.main:app --port 8299 > $SCRATCH/dast-core.log 2>&1 &)
sleep 10 && DAST_BASE_URL=http://localhost:8299 ../scripts/ci/dast.sh | tee $SCRATCH/dast.log
```

Trier chaque 5xx : (a) défaut réel et simple (validation manquante → 422) : le corriger dans cette tâche avec un test
de régression dans le fichier de test du module ; (b) dépendance absente en local (MinIO, Keycloak, TiTiler) : non
imputable, ne rien exclure, la CI a MinIO ; (c) défaut réel non trivial : ligne dans `dast-known-failures.txt` +
entrée `REV-nnn` dans le backlog (constat, `operationId`, reproduction schemathesis). Arrêter uvicorn, supprimer la
base `gs_v1_sec_dast`.

`.github/workflows/ci.yml`, job `stack-smoke` : avant « Fumée de bout en bout », ajouter le `setup-uv` épinglé déjà
utilisé par le job `core` (`uses: astral-sh/setup-uv@1c37ad07a6a961277cf70c0d37d6f313000f5884 # v10.3.0`) ; après
« Fumée de bout en bout » :

```yaml
      - name: DAST de l'API (schemathesis, SEC-12)
        run: scripts/ci/dast.sh
```

et ajouter `core` à la commande des journaux en cas d'échec si absent.

`docs/securite/modele-de-menace.md` — contenu (écrire chaque cellule depuis le code ; les preuves `chemin:ligne`
listées ici sont celles du rapport 02 et de ce plan, à revérifier) :

```markdown
# Modèle de menace GeoStudio (v0.4)

Sécurité **auto-évaluée** (décision D10, feuille de route v1.0) : modèle STRIDE + DAST en CI +
matrice OWASP ASVS niveau 2 (`docs/securite/asvs-l2.md`). Aucun audit externe.

## Périmètre et hypothèses
- Déploiement cible : **une instance dédiée par organisation** (D1). Les tables de plateforme
  n'ont pas de RLS ; l'isolation entre tenants d'une même instance n'est pas une frontière de
  sécurité promise.
- L'opérateur contrôle l'hôte, Docker, `.env` et le réseau ; Keycloak est l'unique IdP livré.
- Hors périmètre : hébergement (SecNumCloud/RGS relève de l'hébergeur), postes clients, services tiers.

## Frontières de confiance
Tableau : Internet → Traefik (TLS, en-têtes, débit) → shell (statique) / cœur `/v1` / `/mcp` /
Keycloak `/auth` ; cœur → PostGIS (rôle `geostudio_app`, NOSUPERUSER NOBYPASSRLS) ; worker →
PostGIS, MinIO, egress (garde `egress_guard`) ; cdc-worker → PostGIS (réplication) ; Keycloak →
sa base `keycloak` ; navigateur ↔ extensions tierces (même origine, SRI obligatoire, pas de sandbox
avant v0.6).

## Menaces par surface
Une sous-section par surface, chacune avec un tableau STRIDE (Usurpation, Altération, Répudiation,
Divulgation, Déni de service, Élévation) : menace, mitigation en place (preuve `chemin:ligne`),
risque résiduel. Surfaces : /v1 authentifiée ; /mcp ; /public ; /stac ; /dcat ; OWS (WFS/WMS/WMTS/
Tiles) ; /records ; /embed (liens de partage) ; /collect (soumission publique, preuve de travail) ;
webhooks entrants (jetons de pipeline) ; extensions (SDK) ; Keycloak (realm, OTP admin, désactivation
synchronisée) ; base de données (rôles séparés, RLS par rls_scope, garde append-only d'audit_log).

## Risques résiduels
Liste numérotée, chacun relié à un REV ou à un jalon : multi-tenant non isolé en base (D1, post-1.0) ;
runtime propriétaire des tables de collection hors rls_scope ; extensions sans sandbox (v0.6) ;
jeton OIDC valable jusqu'au tick suivant après désactivation (≤ ~60 s) ; DAST en mode mock (OIDC non
couvert) ; admin du realm `master` sans OTP imposé ; enregistrement dynamique de clients (DCR) ouvert
pour les clients MCP ; `app.audit_maintenance` positionnable par le runtime (SEC-15).
```

Écrire le document complet (tableaux remplis), pas ce gabarit. Chaque mitigation cite un fichier qui existe.

`SECURITY.md` — ajouter une section (après « Scope ») :

```markdown
## Modèle de déploiement et posture de sécurité

- **Une instance dédiée par organisation.** GeoStudio 1.0 ne promet pas d'isolation entre
  organisations hébergées sur la même instance : les tables de plateforme n'ont pas de sécurité
  au niveau ligne (RLS). Un hébergement mutualisé est hors du périmètre 1.0.
- **Sécurité auto-évaluée** (pas d'audit externe) : modèle de menace
  (`docs/securite/modele-de-menace.md`), DAST bloquant en CI (`scripts/ci/dast.sh`), matrice OWASP
  ASVS niveau 2 (`docs/securite/asvs-l2.md`). Les notes de version reprennent cette mention.
- En base, le cœur tourne sous un rôle sans superutilisateur ni contournement de RLS ; Keycloak a
  sa propre base ; le realm livré impose TLS hors réseau local, une politique de mot de passe et
  l'OTP pour les administrateurs ; un compte désactivé dans Keycloak perd en une minute ses clés
  d'API, liens de partage, jetons et webhooks.
```

`README.md` — sous la section de déploiement, un paragraphe « Modèle de déploiement » : « une instance dédiée par
organisation (pas d'hébergement mutualisé en 1.0), voir `SECURITY.md` ».

- [ ] **Step 5 : falsification** — ajouter `continue-on-error: true` à l'étape DAST : `test_dast_runs_blocking_in_stack_smoke` échoue ; retirer.

- [ ] **Step 6 : vert** — Run : `cd core && uv run pytest tests/test_security_docs.py -q --basetemp=$SCRATCH/pt-sec -k "not asvs"` puis `actionlint .github/workflows/ci.yml` et `shellcheck scripts/ci/dast.sh`. Le test `test_security_posture_is_written_for_buyers` exige `docs/securite/asvs-l2.md` dans `SECURITY.md` : la référence est posée ici, le fichier arrive en tâche 15 (le test vérifie le texte, pas l'existence).

- [ ] **Step 7 : commit**

```bash
git add scripts/ci/dast.sh scripts/ci/dast-known-failures.txt docs/securite/modele-de-menace.md \
  core/tests/test_security_docs.py .github/workflows/ci.yml SECURITY.md README.md docs/revue/2026-09-04-backlog.md
git commit -m "feat(ci): DAST bloquant de l'API, modèle de menace et posture de sécurité écrite

SEC-12 (D10) : schemathesis sur la stack de fumée, défauts connus suivis au
backlog ; modèle STRIDE par surface ; SEC-03/04 (D1) : instance dédiée par
organisation et sécurité auto-évaluée déclarées dans SECURITY.md et README.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 15 : matrice OWASP ASVS niveau 2 publiée, vérifiée par test

**Files:**
- Create: `docs/securite/asvs-5.0.0-l2-ids.txt`, `docs/securite/asvs-l2.md`
- Modify: `core/tests/test_security_docs.py` (3 tests)
- Modify: `docs/revue/2026-09-04-backlog.md` (un `REV-nnn` par exigence « non conforme » non planifiée ailleurs)

**Interfaces:**
- Consumes : modèle de menace (tâche 14), preuves de toutes les tâches de ce plan.
- Produces : matrice au format `| Vx.y.z | statut | preuve |`, statut ∈ {`conforme`, `partiel`, `non conforme`, `non applicable`}.
- Constats : SEC-12 (« matrice ASVS L2 publiée, statut par exigence avec preuve »).

- [ ] **Step 1 : tests rouges** — ajouter à `core/tests/test_security_docs.py` :

```python
ASVS = REPO / "docs/securite/asvs-l2.md"
ASVS_IDS = REPO / "docs/securite/asvs-5.0.0-l2-ids.txt"
ROW = re.compile(r"^\|\s*(V\d+\.\d+\.\d+)\s*\|\s*(conforme|partiel|non conforme|non applicable)\s*\|\s*(.+?)\s*\|\s*$")
STATUSES = ("conforme", "partiel", "non conforme", "non applicable")


def _asvs_rows() -> list[tuple[str, str, str]]:
    rows = []
    for line in ASVS.read_text().splitlines():
        if line.startswith("| V"):
            match = ROW.match(line)
            assert match, f"ligne mal formée : {line}"
            rows.append(match.groups())
    return rows


def test_asvs_matrix_covers_every_l2_requirement_exactly_once():
    expected = [l.strip() for l in ASVS_IDS.read_text().splitlines() if l.strip() and not l.startswith("#")]
    ids = [r[0] for r in _asvs_rows()]
    assert len(ids) == len(set(ids)), "exigence en double"
    assert set(ids) == set(expected)


def test_asvs_evidence_points_to_existing_files():
    for req, status, evidence in _asvs_rows():
        if status in ("conforme", "partiel"):
            paths = re.findall(r"`([\w./-]+\.[\w]+)(?::\d+(?:-\d+)?)?`", evidence)
            assert paths, f"{req} : aucune preuve `chemin`"
            for path in paths:
                assert (REPO / path).exists(), f"{req} : {path} introuvable"


def test_asvs_gaps_are_planned():
    backlog = (REPO / "docs/revue/2026-09-04-backlog.md").read_text()
    for req, status, evidence in _asvs_rows():
        if status in ("non conforme", "partiel"):
            ref = re.search(r"REV-\d+|v0\.[5-9]|post-1\.0", evidence)
            assert ref, f"{req} : écart sans REV ni jalon"
            if ref.group(0).startswith("REV-"):
                assert ref.group(0) in backlog, f"{req} : {ref.group(0)} absent du backlog"
        if status == "non applicable":
            assert len(evidence) > 15, f"{req} : justification de non-applicabilité trop courte"
```

- [ ] **Step 2 : rouge** — Run : `cd core && uv run pytest tests/test_security_docs.py -q --basetemp=$SCRATCH/pt-sec -k asvs` ; attendu : 3 ÉCHECS.

- [ ] **Step 3 : liste officielle des exigences (piège n°3)**

```bash
gh release view v5.0.0 -R OWASP/ASVS --json assets --jq '.assets[].name'
gh release download v5.0.0 -R OWASP/ASVS -p '*flat*.json' -D $SCRATCH/asvs   # nom réel relevé ci-dessus
```

Lire la structure du JSON (champ d'identifiant, champ de niveau) puis générer la liste des exigences de niveau ≤ 2 :

```python
# $SCRATCH/asvs_ids.py — python3 -I $SCRATCH/asvs_ids.py $SCRATCH/asvs/<fichier>.json > docs/securite/asvs-5.0.0-l2-ids.txt
import hashlib, json, pathlib, sys

path = pathlib.Path(sys.argv[1])
data = json.loads(path.read_text())
rows = data["requirements"] if isinstance(data, dict) else data  # adapter à la structure réelle
ids = sorted(
    {r["req_id"] for r in rows if int(r["L"]) <= 2},  # noms de champs à adapter
    key=lambda s: [int(p) for p in s.lstrip("V").split(".")],
)
print(f"# OWASP ASVS 5.0.0, exigences de niveau 1 et 2 ({len(ids)}).")
print(f"# Source : release v5.0.0 de OWASP/ASVS, {path.name}, sha256 {hashlib.sha256(path.read_bytes()).hexdigest()}")
for i in ids:
    print(i if i.startswith("V") else "V" + i)
```

- [ ] **Step 4 : rédiger la matrice**

`docs/securite/asvs-l2.md` : en-tête (version ASVS, date, « auto-évaluée », méthode : lecture du code + tests +
DAST, lien vers le modèle de menace), une section par chapitre ASVS, une ligne par exigence de
`asvs-5.0.0-l2-ids.txt`, au format exact `| V6.2.1 | conforme | \`core/app/…\` — explication courte |`. Règles :
- `conforme` / `partiel` : au moins une preuve `chemin` (ou `chemin:ligne`) existante ; `partiel` ajoute le REV ou
  le jalon qui comble l'écart.
- `non conforme` : REV du backlog (en créer un par écart réel non planifié) ou jalon (`v0.5`, `v0.6`, `post-1.0`).
- `non applicable` : justification (ex. « pas de mot de passe dans le cœur : authentification déléguée à Keycloak »,
  avec la preuve de la délégation).
- Les preuves de ce plan à réutiliser : `core/scripts/db_roles.py`, `core/tests/test_db_roles_runtime.py`,
  `deploy/keycloak/geostudio-realm.json`, `core/app/compliance/accounts.py`, `core/app/compliance/identity_sync.py`,
  `core/app/extensions/schemas.py`, `scripts/ci/dast.sh`, `docs/securite/modele-de-menace.md`.
- Pied de page : décompte par statut (calculé, recopié dans `SECURITY.md` en une ligne).

- [ ] **Step 5 : falsification** — remplacer une preuve par un chemin inexistant : `test_asvs_evidence_points_to_existing_files` échoue ; supprimer une ligne : le test de couverture échoue. Remettre.

- [ ] **Step 6 : vert** — Run : `cd core && uv run pytest tests/test_security_docs.py -q --basetemp=$SCRATCH/pt-sec` ; attendu : `8 passed`.

- [ ] **Step 7 : commit**

```bash
git add docs/securite/asvs-5.0.0-l2-ids.txt docs/securite/asvs-l2.md core/tests/test_security_docs.py \
  docs/revue/2026-09-04-backlog.md SECURITY.md
git commit -m "docs(securite): matrice OWASP ASVS 5.0 niveau 2, preuves vérifiées par test

SEC-12 (D10) : chaque exigence L1/L2 a un statut et une preuve existante ;
chaque écart a un REV ou un jalon.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 16 : revue de clôture du couloir D

**Files:**
- Modify: `CHANGELOG.md` (section `[Unreleased]`), `docs/revue/2026-09-04-backlog.md`, `docs/revue/inventaire-fonctionnalites.jsonl`
  (contrôle), `docs/revue/bilan-fonctionnalites.{md,html}` + `historique-sante.jsonl` (régénérés),
  `docs/superpowers/2026-08-27-historique-execution-continu.md` (entrée détaillée)

**Interfaces:** aucune nouvelle. Constats : tous ceux du plan, statut final consigné.

- [ ] **Step 1 : portes de qualité (fichiers touchés seulement)**

```bash
cd core && uv run ruff check . && uv run ruff format --check .
uv run mypy --strict app/auth app/secrets app/analytics app/copilot app/admin_tools app/roles app/net_pin.py
uv run lint-imports
CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_sec uv run pytest \
  tests/test_db_roles.py tests/test_db_roles_runtime.py tests/test_deployability.py tests/test_install_script.py \
  tests/test_restore_script.py tests/test_helm_chart.py tests/test_user_disabled_state.py \
  tests/test_migration_0230_user_disabled.py tests/test_account_disable.py tests/test_identity_sync.py \
  tests/test_extensions_routes.py tests/test_compliance_routes.py tests/test_apikeys_admin.py \
  tests/test_security_docs.py tests/test_model_alembic_parity.py tests/test_feature_inventory.py \
  tests/test_ensure_procrastinate_schema.py -q --basetemp=$SCRATCH/pt-sec
cd ../shell && npm run lint && npm run format:check && npx tsc --noEmit -p . && \
  npx vitest run src/pages/UsersAdminPage.test.tsx src/pages/AdminExtensionsPage.test.tsx src/api/itemClient.test.ts src/i18n
npx playwright test e2e/extension-public.spec.ts --project=chromium
cd .. && actionlint .github/workflows/ci.yml && shellcheck scripts/install.sh scripts/keycloak-move-db.sh \
  scripts/ci/dast.sh scripts/ci/stack-smoke.sh deploy/backup/backup.sh deploy/backup/restore.sh
docker compose -f docker-compose.yml -f docker-compose.prod.yml config >/dev/null
```

Attendu : tout vert. La couverture des modules nouveaux (`app/compliance/accounts.py`, `identity_sync.py`) doit être
≥ seuil (`core/.coverage-threshold`) ; mesurer sur ces fichiers avec `--cov=app/compliance`.

- [ ] **Step 2 : revue de branche (piège n°4)** — relire le diff complet du couloir (`git diff <base>..HEAD`) en
cherchant les défauts de croisement : un service qui consomme la base sans `depends_on.db-init` ; une variable
nouvelle absente de `.env.example`, du compose prod ou de Helm ; un point de contrôle `erased_at` sans `is_active` ;
une jumelle de `backup.sh` (drill, runbook de restauration) qui suppose encore Keycloak dans `gis` ; un test qui
appelle `/v1/extensions` sans `integrity`. Corriger, commit `fix(...)` par défaut.

- [ ] **Step 3 : bilan de fonctionnalités**

```bash
cd core && PYTHONPATH=. uv run python scripts/feature_health_cli.py --repo .. --write
```

- [ ] **Step 4 : CHANGELOG** — section `[Unreleased]`, sous-sections existantes :
  - Sécurité : rôles Postgres séparés (SEC-02) ; Keycloak sur sa base (OPS-15) ; realm durci et OTP admin (SEC-08) ;
    désactivation de compte et synchro Keycloak (SEC-05) ; DAST en CI, modèle de menace, ASVS L2 (SEC-12, sécurité
    auto-évaluée).
  - Ruptures / Montée de version : 5 mots de passe nouveaux dans `.env` (générés par `install.sh`) ; données Keycloak
    déplacées par `scripts/keycloak-move-db.sh` (lancé par `install.sh`) ; `geostudio-realm.json` sans `alice`/`bob`
    (dev : `geostudio-users-0.json`) ; ROPC coupé sur `geostudio-shell` ; enregistrer une table préexistante exige
    qu'elle appartienne à `geostudio_app` ; un downgrade de 0230 avec des comptes désactivés est refusé.

- [ ] **Step 5 : backlog et historique**
  - `docs/revue/2026-09-04-backlog.md` : nouvelles entrées `REV-nnn` (numéros suivants, sommaire recalculé) pour les
    reliquats de la section « Écarts » ci-dessous (OTP du realm `master`, DCR, RLS des tables de plateforme D1/post-1.0,
    `app.audit_maintenance`, détection de suppression Keycloak bornée aux détenteurs d'accès, DAST hors OIDC) ; mettre à
    jour REV-392/393 si touchés ; aucune entrée « fermée » sans preuve dans le code.
  - `docs/superpowers/2026-08-27-historique-execution-continu.md` : entrée détaillée du couloir (défauts trouvés,
    déviations, hypothèses tierces corrigées).
  - `CLAUDE.md` : **rien** (le contrôleur pose la ligne de `### Livré`).

- [ ] **Step 6 : commit**

```bash
git add CHANGELOG.md docs/revue/2026-09-04-backlog.md docs/revue/bilan-fonctionnalites.md \
  docs/revue/bilan-fonctionnalites.html docs/revue/historique-sante.jsonl \
  docs/superpowers/2026-08-27-historique-execution-continu.md
git commit -m "docs: clôture du couloir v0.4 D sécurité et identité

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## Écarts

### Constats du périmètre déjà corrigés dans le code (pas de tâche)

- **Révocation à l'effacement RGPD** : `anonymize_user` révoque déjà clés d'API, jetons de webhook, liens de partage,
  webhooks sortants et déclencheurs (`core/app/compliance/service.py:114-144`) ; le plan la factorise au lieu de la
  réécrire (tâche 10).
- **Planifications d'un compte effacé** : déjà refusées par `resolve_owner_user` (`core/app/jobs/common.py:62`) et par le
  balayage des pipelines (`core/app/pipelines/repository.py:524-531`, AUD-084) ; la tâche 9 n'y ajoute que l'état
  désactivé.
- **RLS dans le scope** : `rls_scope` applique déjà la RLS par `SET LOCAL ROLE gis_rls` (`core/app/features/rls.py:47-50`),
  y compris depuis le superutilisateur ; le constat SEC-02 porte sur tout ce qui est hors scope (tâche 3).
- **Brute force Keycloak** : `bruteForceProtected: true` déjà livré et testé (`test_keycloak_realm_enables_brute_force_protection`).

### Constats reportés

- **SEC-01, SEC-06, SEC-07, SEC-10, SEC-11** : couverts par v0.2.1 (hors de ce plan).
- **SEC-03 / SEC-04 (multi-tenant réel, RLS des tables de plateforme)** : post-1.0 par D1 ; ce plan écrit la posture
  (tâche 14) et c'est tout ce que la porte P5 exige pour une instance dédiée.
- **SEC-09 sandbox iframe** : v0.6 (D6). Ce plan ne livre que le SRI obligatoire.
- **SEC-13 (journal des événements de sécurité 401/403/429), SEC-14 (AAD du coffre), SEC-15 (ancrage externe de la
  chaîne d'audit), SEC-16 à SEC-27** : « souhaitable » ou post-1.0 dans le rapport 02, hors du chantier v0.4.
  Remarque SEC-15 : le runtime peut toujours poser `app.audit_maintenance = on` (le trigger le permet pour la
  rétention et l'effacement, faits par le runtime) ; il ne peut plus désactiver ni supprimer le trigger.
- **§ 5 « valeurs `ChangezMoi…` refusées au démarrage »** : chantier v0.3 « Config typée » (CORE-06). `db_roles` refuse
  seulement un mot de passe vide.
- **OTP du compte d'administration du realm `master`** (console Keycloak) et exposition de `/auth/admin` : non traités ;
  à décider avec le couloir « Entrée réseau ». Entrée REV en clôture.
- **Enregistrement dynamique de clients (DCR, j11-016)** : laissé ouvert, c'est la voie d'inscription des clients MCP ;
  les scopes MCP sont exigés par v0.2.1 (GEO-05). Entrée REV en clôture.
- **FORCE ROW LEVEL SECURITY sur les tables de collection** : non posé. Le code système (import, export, lac,
  `writer.collection`) lit ces tables hors `rls_scope` en tant que propriétaire ; le forcer demanderait de passer tout
  ce code sous un rôle dédié (chantier de l'ordre de SEC-04).
- **Downgrade des migrations 0008/0042 en rôle migrateur** : leur `DROP ROLE` exige `CREATEROLE` ; un downgrade jusqu'à
  ces révisions se fait en superutilisateur (le chemin normal reste la restauration de sauvegarde).
- **Helm** : le chart ne crée pas les rôles (Postgres externe) ; il les documente (tâche 6).
- **Détection d'un compte supprimé dans Keycloak** : bornée aux comptes qui détiennent encore un accès actif (tâche 11).
  Un compte supprimé sans accès n'agit de toute façon plus (jeton impossible à obtenir).

### Hypothèses à vérifier en premier (piège n°3)

1. **`CREATE EXTENSION IF NOT EXISTS` par un non-superutilisateur quand l'extension existe** : attendu « NOTICE,
   pas d'erreur » (migration 0012) ; la tâche 3 le prouve en appliquant toutes les migrations en rôle migrateur.
2. **`GRANT gis_rls TO current_user`** (migrations 0008/0042) par un rôle qui détient `ADMIN OPTION` sous PG 16 :
   prouvé par la même tâche 3.
3. **pg_hba du postgis-test et de l'image `deploy/postgis`** : l'authentification par mot de passe des rôles créés
   doit passer (`host all all all scram-sha-256` de l'image officielle) ; et les connexions de réplication logique
   (`replication=database`) du rôle CDC sont couvertes par l'entrée de la base (pas par le mot-clé `replication`).
4. **`edoburu/pgbouncer`** : `DB_USER`/`DB_PASSWORD` génèrent une seule entrée de `userlist.txt` ; seul le runtime passe
   par pgbouncer, aucun `auth_query` n'est nécessaire.
5. **Keycloak 26.8.2** : options `export --users realm_file` et `import --override false` ; rattachement du fichier
   `geostudio-users-0.json` au realm à l'import ; noms des sous-flux produits par `flows/browser/copy` ; `displayName`
   des exécutions `conditional-user-role` (« Condition - user role ») et `auth-otp-form` (« OTP Form ») ; paramètre
   `enabled` de `GET /admin/realms/{realm}/users` (le code filtre aussi côté client) ; une politique de mot de passe
   est appliquée aux mots de passe posés par l'API d'administration. Tâches 5, 7 et 8 : vérification sur un conteneur
   jetable.
6. **schemathesis 4.x** : noms des options de filtre et de `--url` ; version exacte épinglée (tâche 14).
7. **`docker compose run SERVICE CMD`** remplace bien le `command:` du service (`list-foreign --sql`, tâche 5).
8. **Collisions de rôles sur le postgis-test partagé** : les tests suffixent tous les noms de rôles et de bases ;
   `gis_rls`/`gis_rls_masked` restent partagés (membre ajouté puis rôle de test supprimé : sans effet sur les autres
   sessions).
9. **SQLite dans les tests** : si v0.3 (CORE-05) a retiré SQLite des fixtures, passer les tests des tâches 9-11 sur
   `pg_session_factory` (`core/tests/conftest.py`).
