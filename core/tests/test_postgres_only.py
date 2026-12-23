# SPDX-License-Identifier: Apache-2.0
"""CORE-05 : le code de production ne connaît que PostgreSQL ; les tests aussi."""

import pathlib
import re

import pytest

from app.db import make_engine

CORE = pathlib.Path(__file__).resolve().parents[1]

# Mentions légitimes de « sqlite » dans app/ : le type MIME GeoPackage, l'en-tête binaire d'un
# fichier GeoPackage, et le refus explicite d'un DSN sqlite:// par les connecteurs (AUD-081).
_ALLOWED = re.compile(r"geopackage\+sqlite3|SQLite format 3|AUD-081 : sqlite://|# GPKG-RESERVED$")


def test_no_sqlite_in_production_code():
    offenders = [
        f"{path.relative_to(CORE)}:{n}"
        for path in (CORE / "app").rglob("*.py")
        for n, line in enumerate(path.read_text().splitlines(), 1)
        if "sqlite" in line.lower() and not _ALLOWED.search(line)
    ]
    assert not offenders, offenders


def test_no_dialect_branch_in_production_code():
    offenders = [
        f"{path.relative_to(CORE)}:{n}"
        for path in (CORE / "app").rglob("*.py")
        for n, line in enumerate(path.read_text().splitlines(), 1)
        if "dialect.name" in line or "_is_postgres(" in line
    ]
    assert not offenders, offenders


def test_make_engine_refuses_non_postgres_urls():
    with pytest.raises(ValueError, match="postgresql"):
        make_engine("sqlite+pysqlite:///:memory:")


def test_tests_never_build_a_sqlite_engine():
    offenders = [
        str(path.relative_to(CORE))
        for path in (CORE / "tests").rglob("*.py")
        if path.name != "test_postgres_only.py"
        and re.search(r"sqlite\+pysqlite|sqlite://", path.read_text())
    ]
    assert not offenders, offenders


def test_every_test_calling_create_app_has_a_database():
    markers = ("core_db", "pg_engine", "test_db_url", "DATABASE_URL")
    offenders = [
        str(path.relative_to(CORE))
        for path in (CORE / "tests").rglob("test_*.py")
        if "create_app(" in (text := path.read_text()) and not any(m in text for m in markers)
    ]
    assert not offenders, f"create_app() sans base PostGIS : {offenders}"
