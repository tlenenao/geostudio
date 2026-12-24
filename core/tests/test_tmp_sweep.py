# SPDX-License-Identifier: Apache-2.0
"""Suivi revue t24b : répertoires de travail orphelins balayés au démarrage de l'API, du
worker et de l'etl-worker, préfixes listés seulement."""

import ast
import asyncio
import os
import pathlib
import tempfile
import time

import pytest

from app import tmp_sweep

APP = pathlib.Path(__file__).resolve().parents[1] / "app"


def _dirs(root: pathlib.Path, ages: dict[str, float], now: float) -> None:
    for name, age in ages.items():
        (root / name).mkdir()
        (root / name / "f").write_bytes(b"x")
        os.utime(root / name, (now - age, now - age))


def test_listed_old_dirs_are_swept_recent_and_unknown_kept(tmp_path):
    now = 10**9
    old = tmp_sweep.orphan_age_s() + 60
    ages = {f"{p}old": old for p in tmp_sweep.ORPHAN_TMP_DIR_PREFIXES}
    ages |= {"inspect-new": 0, "sp15f-new": 0, "unknown-old": old, "tmpabc": old}
    _dirs(tmp_path, ages, now)
    (tmp_path / "ingest-file-old").write_bytes(b"x")  # un fichier, pas un répertoire
    os.utime(tmp_path / "ingest-file-old", (now - old, now - old))

    tmp_sweep.sweep_orphan_tmp_dirs(tmp_path, now=now)

    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "ingest-file-old",
        "inspect-new",
        "sp15f-new",
        "tmpabc",
        "unknown-old",
    ]


def test_threshold_covers_the_longest_pipeline_run(monkeypatch):
    assert tmp_sweep.orphan_age_s() == tmp_sweep.ORPHAN_TMP_DIR_AGE_S
    monkeypatch.setenv("CORE_PIPELINES_RUN_TIMEOUT_S", str(48 * 3600))
    from app.settings import get_settings

    get_settings.cache_clear()
    assert tmp_sweep.orphan_age_s() > 48 * 3600


def _prefix_head(node: ast.expr | None) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr) and node.values:
        first = node.values[0]
        if isinstance(first, ast.Constant) and isinstance(first.value, str):
            return first.value
    return None


def test_every_tmp_dir_of_app_has_a_listed_prefix():
    """Garde : tout `mkdtemp`/`TemporaryDirectory` de `app/` hors `dir=` porte un préfixe
    balayé. Un nouveau site sans préfixe listé échoue ici (l'ajouter à
    ORPHAN_TMP_DIR_PREFIXES)."""
    offenders = []
    for path in APP.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            # `tempfile.mkdtemp(...)` comme `from tempfile import mkdtemp` (REV-589 t24b).
            fn = node.func
            name = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", None)
            if name not in {"mkdtemp", "TemporaryDirectory"}:
                continue
            kw = {k.arg: k.value for k in node.keywords}
            if "dir" in kw:
                continue
            head = _prefix_head(kw.get("prefix"))
            if head is None or not head.startswith(tmp_sweep.ORPHAN_TMP_DIR_PREFIXES):
                offenders.append(f"{path.relative_to(APP.parent)}:{node.lineno} ({head!r})")
    assert offenders == []


def test_worker_entry_point_sweeps_before_opening(monkeypatch):
    """scripts.run_worker (worker et etl-worker, docker-compose.yml) balaie au démarrage."""
    from scripts import run_worker

    class Swept(Exception):
        pass

    def boom(*a, **k):
        raise Swept

    monkeypatch.setattr(tmp_sweep, "sweep_orphan_tmp_dirs", boom)
    with pytest.raises(Swept):
        asyncio.run(run_worker._main(run_worker.parse_args([])))


@pytest.mark.postgis
def test_api_startup_sweeps(core_db, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import create_app

    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    now = time.time()
    _dirs(tmp_path, {"inspect-old": tmp_sweep.orphan_age_s() + 60, "inspect-new": 0}, now)
    with TestClient(create_app()):
        pass
    assert [p.name for p in tmp_path.iterdir()] == ["inspect-new"]
