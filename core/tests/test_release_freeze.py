# SPDX-License-Identifier: Apache-2.0
"""Gel de release 1.0 : correctifs seulement, aucune migration, 0 rupture, 14 jours minimum."""

import datetime as dt
import json
import runpy
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
F = runpy.run_path(str(REPO / "scripts/release/check_freeze.py"))


def c(subject, body="", migrations=()):
    return {"sha": "f" * 40, "subject": subject, "body": body, "migrations": list(migrations)}


def test_fix_types_pass():
    ok = [
        c("fix(core): borne"),
        c("perf(shell): mémo"),
        c("test(e2e): x"),
        c("docs: y"),
        c("ci: z"),
        c("build(deps): a"),
        c("revert: b"),
        c("chore(deps): bump x"),
        c("chore(deps-dev): bump y"),
        c("chore(release): v1.0.0"),
        c('Revert "feat: x"'),
    ]
    assert F["violations"](ok, []) == []


def test_features_refactors_and_breaking_markers_fail():
    bad = [
        c("feat(core): nouveau"),
        c("refactor: x"),
        c("fix!: rupture"),
        c("chore: ménage"),
        c("style: x"),
    ]
    assert len(F["violations"](bad, [])) == 5


def test_exception_trailer_exempts_a_commit():
    assert (
        F["violations"]([c("feat: x", body="Gel-Exception: décision du propriétaire, REV-999")], [])
        == []
    )


def test_new_migration_fails_even_on_a_fix():
    errors = F["violations"](
        [c("fix(core): x", migrations=["core/alembic/versions/0300_x.py"])], []
    )
    assert errors and "0300_x.py" in errors[0]


def test_accepted_breaking_change_fails():
    assert F["violations"]([], ["GET /v1/items removed"])


def test_elapsed():
    freeze = {"rc": "v0.6.0", "since": "2027-02-01", "min_days": 14}
    assert F["elapsed_errors"](freeze, dt.date(2027, 2, 14))
    assert F["elapsed_errors"](freeze, dt.date(2027, 2, 15)) == []
    assert F["elapsed_errors"](None, dt.date(2027, 2, 15))


def _git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
    ).stdout.strip()


def test_commits_reads_range_and_added_migrations(tmp_path):
    _git(tmp_path, "init", "-q", "-b", "dev")
    _git(tmp_path, "config", "user.email", "t@example.invalid")
    _git(tmp_path, "config", "user.name", "t")
    (tmp_path / "a").write_text("1")
    _git(tmp_path, "add", "a")
    _git(tmp_path, "commit", "-qm", "chore: base")
    base = _git(tmp_path, "rev-parse", "HEAD")
    mig = tmp_path / "core/alembic/versions/0300_x.py"
    mig.parent.mkdir(parents=True)
    mig.write_text("x")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "fix(core): x", "-m", "Gel-Exception: test")
    got = F["commits"](tmp_path, base, "HEAD")
    assert [(g["subject"], g["migrations"]) for g in got] == [
        ("fix(core): x", ["core/alembic/versions/0300_x.py"])
    ]
    assert "Gel-Exception: test" in got[0]["body"]
    assert F["resolve_base"](tmp_path, "0" * 40, "HEAD") == "HEAD~1"
    assert F["resolve_base"](tmp_path, base, "HEAD") == base


def test_main_without_freeze_file_is_a_noop(tmp_path, monkeypatch):
    assert F["load_freeze"](tmp_path) is None
    (tmp_path / ".github").mkdir()
    (tmp_path / ".github/release-freeze.json").write_text(
        json.dumps({"rc": "v0.6.0", "since": "2027-02-01", "min_days": 14})
    )
    assert F["load_freeze"](tmp_path)["rc"] == "v0.6.0"
