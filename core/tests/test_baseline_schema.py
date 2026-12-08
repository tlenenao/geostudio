# SPDX-License-Identifier: Apache-2.0
"""CORE-24 : l'instantané v0.2.0 recrée exactement le schéma et les données semées de la chaîne
0001→0163 (tête de v0.2.0 : `… 0172 → 0180 → 0160 → … → 0163`, numérotation non chronologique)."""

import re

import psycopg
import pytest

from alembic import command
from scripts import dump_baseline_schema as dbs


def test_normalize_drops_noise_and_keeps_ddl():
    raw = (
        "\\restrict abc\n-- comment\nSET statement_timeout = 0;\n"
        "SELECT pg_catalog.set_config('search_path', '', false);\n"
        "CREATE TABLE public.t (id integer);\nALTER TABLE public.t OWNER TO gis;\n\n\n"
        "GRANT SELECT ON TABLE public.t TO gis_rls;\n\\unrestrict abc\n"
    )
    assert dbs.normalize(raw) == (
        "CREATE TABLE public.t (id integer);\n\nGRANT SELECT ON TABLE public.t TO gis_rls;\n"
    )


def test_strip_session_keeps_function_bodies_and_drops_session_settings():
    raw = (
        "\\restrict abc\nSET check_function_bodies = false;\n"
        "SELECT pg_catalog.set_config('search_path', '', false);\n"
        "CREATE FUNCTION public.f() RETURNS void\n    LANGUAGE sql\n"
        "    SET search_path TO 'public'\n    AS $$\n-- corps\nSELECT 1\n$$;\n\\unrestrict abc\n"
    )
    assert dbs.strip_session(raw) == (
        "CREATE FUNCTION public.f() RETURNS void\n    LANGUAGE sql\n"
        "    SET search_path TO 'public'\n    AS $$\n-- corps\nSELECT 1\n$$;\n"
    )


def test_restorable_gives_back_the_source_form_of_varchar_in_lists():
    raw = (
        "    CONSTRAINT ck CHECK (((role)::text = ANY ((ARRAY['viewer'::character varying, "
        "'editor'::character varying])::text[])))\n"
    )
    assert dbs.restorable(raw) == "    CONSTRAINT ck CHECK ((role IN ('viewer', 'editor')))\n"


def test_dump_url_targets_the_container_port_only_through_docker(monkeypatch):
    url = "postgresql+psycopg://gis:gis@localhost:5433/base_x"
    monkeypatch.setenv("PG_DUMP", "pg_dump")
    assert dbs.dump_url(url) == "postgresql://gis:gis@localhost:5433/base_x"
    monkeypatch.setenv("PG_DUMP", "docker exec -i gs-v1-test pg_dump")
    assert dbs.dump_url(url) == "postgresql://gis:gis@localhost:5432/base_x"


def test_dump_fails_loudly_when_pg_dump_is_missing(monkeypatch):
    monkeypatch.setenv("PG_DUMP", "pg_dump-introuvable-xyz")
    with pytest.raises(RuntimeError, match="poser PG_DUMP"):
        dbs.dump("postgresql+psycopg://gis:gis@localhost:5433/x", data=False)


def _seeded(data: str) -> str:
    """Les lignes semées par les migrations portent des uuid4 et des now() : masqués."""
    data = re.sub(r"'[0-9a-f]{32}'", "'<uuid>'", data)
    return re.sub(r"'\d{4}-\d\d-\d\d \d\d:\d\d:\d\d(\.\d+)?'", "'<ts>'", data)


@pytest.mark.postgis
def test_snapshot_equals_the_chain(test_db_url):
    """À 0163, `public` ne contient ni politique RLS ni GRANT : ils sont créés à l'exécution sur
    les tables de collection, donc absents de l'instantané comme de la chaîne."""
    with dbs.scratch_database(test_db_url, extensions=("postgis",)) as chain:
        command.upgrade(dbs.alembic_config(), dbs.HEAD)
        schema = dbs.normalize(dbs.dump(chain, data=False))
        data = _seeded(dbs.normalize(dbs.dump(chain, data=True)))
    assert "CREATE TRIGGER" in schema and "INSERT INTO public.roles" in data

    # Base vierge, SANS extension : le prélude doit tout créer lui-même.
    with dbs.scratch_database(test_db_url) as fresh:
        with psycopg.connect(dbs.libpq_url(fresh)) as conn:
            conn.execute(dbs.snapshot_sql())
            # Aucun réglage de session du dump ne fuit vers la suite de la transaction.
            assert conn.execute("SHOW search_path").fetchone()[0] == '"$user", public'
            assert conn.execute("SHOW check_function_bodies").fetchone()[0] == "off"
        with psycopg.connect(dbs.libpq_url(fresh)) as conn:
            assert conn.execute("SHOW check_function_bodies").fetchone()[0] == "on"
        assert dbs.normalize(dbs.dump(fresh, data=False)) == schema
        assert _seeded(dbs.normalize(dbs.dump(fresh, data=True))) == data
