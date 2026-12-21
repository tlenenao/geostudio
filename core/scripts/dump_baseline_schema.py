# SPDX-License-Identifier: Apache-2.0
"""CORE-24 : instantané du schéma de v0.2.0 (révision Alembic 0163), prouvé identique à la chaîne
par tests/test_baseline_schema.py. Non branché dans la chaîne (D-L1 : rebasage reporté, REV-532).

La tête de v0.2.0 est 0163, pas 0180 : la numérotation n'est pas chronologique
(`… 0172 → 0180 → 0160 → 0161 → 0162 → 0163 → 0200`).

Fichiers sous core/alembic/baseline/ (embarqués dans l'image par `COPY alembic`) :
- prelude.sql (écrit à la main) : extensions et rôles de cluster, absents de `pg_dump`.
- v0_2_0_schema.sql / v0_2_0_data.sql (générés) : dump `public` dont seuls les réglages de
  session (`SET …`, `set_config`, `\\restrict`) et le `CREATE SCHEMA public` sont retirés ; ces
  réglages ne doivent pas fuir vers les migrations suivantes. `check_function_bodies = false`
  est remis par `snapshot_sql()`, en `SET LOCAL`.
`normalize()` ne sert qu'à la comparaison, jamais au SQL exécuté.

Régénérer (pg_dump de même version majeure que le serveur, d'où le conteneur) :
  cd core && PG_DUMP="docker exec -i gs-v1-test pg_dump" \\
    CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_debt \\
    PYTHONPATH=. uv run python scripts/dump_baseline_schema.py --write
"""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import sys
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import sqlalchemy as sa
from alembic.config import Config

CORE_DIR = Path(__file__).resolve().parents[1]
BASELINE = CORE_DIR / "alembic" / "baseline"
PRELUDE_SQL = BASELINE / "prelude.sql"
SCHEMA_SQL = BASELINE / "v0_2_0_schema.sql"
DATA_SQL = BASELINE / "v0_2_0_data.sql"
HEAD = "0163"

# Réglages de session + le schéma public, qui préexiste dans toute base (CREATE échouerait).
_SESSION = re.compile(
    r"^(\\(un)?restrict |SET \w+ = .*;$|SELECT pg_catalog\.set_config\("
    r"|CREATE SCHEMA public;$|COMMENT ON SCHEMA public )"
)
_NOISE = re.compile(
    r"^(\\|--|SET |SELECT pg_catalog\.set_config|CREATE SCHEMA public|COMMENT ON SCHEMA public)"
    r"|OWNER TO "
)


def _keep(sql: str, drop: re.Pattern[str]) -> str:
    kept = [line for line in sql.splitlines() if not drop.search(line)]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip("\n") + "\n"


def normalize(sql: str) -> str:
    """Forme comparable d'un dump : sans commentaires, réglages de session ni propriétaires."""
    return _keep(sql, _NOISE)


def strip_session(sql: str) -> str:
    """Dump exécutable sans réglages de session de premier niveau (corps de fonction intacts)."""
    return _keep(sql, _SESSION)


# Le deparse d'un `col IN ('a', 'b')` sur varchar n'est pas stable au rechargement (relu,
# Postgres le réécrit en `ARRAY[('a'::character varying)::text, …]`) : on rend la forme source.
_VARCHAR_IN = re.compile(r"\(\((\w+)\)::text = ANY \(\(ARRAY\[([^\]]*)\]\)::text\[\]\)\)")


def restorable(schema: str) -> str:
    """Schéma exécutable dont le rechargement redonne exactement le dump de la chaîne."""
    return _VARCHAR_IN.sub(
        lambda m: f"({m[1]} IN ({m[2].replace('::character varying', '')}))", strip_session(schema)
    )


def libpq_url(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://")


def _pg_dump() -> list[str]:
    return shlex.split(os.environ.get("PG_DUMP", "pg_dump"))


def dump_url(url: str) -> str:
    """URL vue par pg_dump ; dans un conteneur (`docker exec`), le serveur est en localhost:5432."""
    url = libpq_url(url)
    if _pg_dump()[:2] == ["docker", "exec"]:
        url = re.sub(r"@[^/@]+/", "@localhost:5432/", url)
    return url


def dump(url: str, *, data: bool) -> str:
    if shutil.which(_pg_dump()[0]) is None:
        raise RuntimeError(
            f"`{_pg_dump()[0]}` introuvable : poser PG_DUMP, p. ex. "
            "PG_DUMP='docker exec -i gs-test-db pg_dump' (même version majeure que le serveur)."
        )
    cmd = [
        *_pg_dump(),
        *(["--data-only", "--inserts"] if data else ["--schema-only"]),
        "--no-owner",
        "--schema=public",
        "--exclude-table=public.alembic_version",
        dump_url(url),
    ]
    return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout


def snapshot_sql() -> str:
    """Script complet à exécuter en UNE transaction sur une base vide."""
    return (
        "SET LOCAL check_function_bodies = false;\n"
        + PRELUDE_SQL.read_text(encoding="utf-8")
        + SCHEMA_SQL.read_text(encoding="utf-8")
        + DATA_SQL.read_text(encoding="utf-8")
    )


def alembic_config() -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(CORE_DIR / "alembic"))
    return cfg


@contextmanager
def scratch_database(base_url: str, *, extensions: tuple[str, ...] = ()) -> Iterator[str]:
    """Base jetable sur le serveur de `base_url`, exposée aussi en DATABASE_URL (alembic/env.py)."""
    name = f"baseline_{uuid.uuid4().hex[:8]}"
    url = re.sub(r"/[^/?]+(\?.*)?$", rf"/{name}\1", base_url)
    admin = sa.create_engine(base_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(sa.text(f'CREATE DATABASE "{name}"'))
    previous = os.environ.get("DATABASE_URL")
    try:
        eng = sa.create_engine(url, isolation_level="AUTOCOMMIT")
        with eng.connect() as conn:
            for ext in extensions:
                conn.execute(sa.text(f"CREATE EXTENSION IF NOT EXISTS {ext}"))
        eng.dispose()
        os.environ["DATABASE_URL"] = url
        yield url
    finally:
        if previous is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = previous
        with admin.connect() as conn:
            conn.execute(sa.text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


def main(argv: list[str]) -> int:
    if "--write" not in argv:
        print(__doc__)
        return 2
    from alembic import command

    # postgis vient de l'image / db-init, comme en production ; vector et pg_trgm de 0012.
    with scratch_database(os.environ["CORE_TEST_DATABASE_URL"], extensions=("postgis",)) as url:
        command.upgrade(alembic_config(), HEAD)
        SCHEMA_SQL.write_text(restorable(dump(url, data=False)), encoding="utf-8")
        DATA_SQL.write_text(strip_session(dump(url, data=True)), encoding="utf-8")
    print(f"écrit : {SCHEMA_SQL.name} ({SCHEMA_SQL.stat().st_size} o), {DATA_SQL.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
