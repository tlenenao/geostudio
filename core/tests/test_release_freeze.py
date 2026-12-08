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
    got = F["commits"](tmp_path, [base], "HEAD")
    assert [(g["subject"], g["migrations"]) for g in got] == [
        ("fix(core): x", ["core/alembic/versions/0300_x.py"])
    ]
    assert "Gel-Exception: test" in got[0]["body"]


def _repo(tmp_path):
    _git(tmp_path, "init", "-q", "-b", "dev")
    _git(tmp_path, "config", "user.email", "t@example.invalid")
    _git(tmp_path, "config", "user.name", "t")
    (tmp_path / "core").mkdir()
    (tmp_path / "core/api-breaking-accepted.txt").write_text("# vide\n")
    _git(tmp_path, "add", "core/api-breaking-accepted.txt")
    _git(tmp_path, "commit", "-qm", "chore: base")


def _commit(repo, subject, name, body=None):
    (repo / name).write_text(subject)
    _git(repo, "add", name)
    _git(repo, "commit", "-qm", subject, *(["-m", body] if body else []))


def _freeze(repo):
    (repo / ".github").mkdir(exist_ok=True)
    (repo / ".github/release-freeze.json").write_text(
        json.dumps({"rc": "v0.6.0", "since": "2027-02-01", "min_days": 14})
    )
    _git(repo, "add", ".github/release-freeze.json")
    _git(repo, "commit", "-qm", "ci(release): déclare le gel")


def test_floor_ignores_pre_freeze_commits_and_a_later_fix_does_not_hide_a_feat(tmp_path):
    _repo(tmp_path)
    _commit(tmp_path, "feat: avant le gel", "a")
    _freeze(tmp_path)
    assert F["main"](["--root", str(tmp_path)]) == 0  # le feat d'avant le gel n'est pas jugé
    _commit(tmp_path, "feat: après le gel", "b")
    _commit(tmp_path, "fix: correctif", "c")
    assert F["main"](["--root", str(tmp_path)]) == 1  # le fix suivant ne l'absout pas


def test_floor_is_the_commit_adding_the_freeze_file(tmp_path):
    _repo(tmp_path)
    _commit(tmp_path, "feat: avant", "a")
    _freeze(tmp_path)
    assert F["floor"](tmp_path) == [_git(tmp_path, "rev-parse", "HEAD")]


def test_breaking_change_footer_fails_on_an_allowed_type():
    errors = F["violations"]([c("fix(core): x", body="BREAKING CHANGE: api cassée")], [])
    assert errors and "BREAKING" in errors[0]


def test_main_without_freeze_file_is_a_noop(tmp_path, monkeypatch):
    assert F["load_freeze"](tmp_path) is None
    assert F["main"](["--root", str(tmp_path)]) == 0
    (tmp_path / ".github").mkdir()
    (tmp_path / ".github/release-freeze.json").write_text(
        json.dumps({"rc": "v0.6.0", "since": "2027-02-01", "min_days": 14})
    )
    assert F["load_freeze"](tmp_path)["rc"] == "v0.6.0"


def test_freeze_file_present_but_not_in_history_fails_closed(tmp_path, capsys):
    _repo(tmp_path)
    _commit(tmp_path, "feat: x", "a")
    (tmp_path / ".github").mkdir()  # fichier présent mais jamais commité : floor() vide
    (tmp_path / ".github/release-freeze.json").write_text(
        json.dumps({"rc": "v0.6.0", "since": "2027-02-01", "min_days": 14})
    )
    assert F["floor"](tmp_path) is None
    assert F["main"](["--root", str(tmp_path)]) == 1
    assert "introuvable" in capsys.readouterr().out


def test_floor_survives_the_freeze_file_arriving_through_a_merge(tmp_path):
    _repo(tmp_path)
    _commit(tmp_path, "feat: avant", "a")
    _git(tmp_path, "checkout", "-qb", "side")
    _freeze(tmp_path)
    _git(tmp_path, "checkout", "-q", "dev")
    _commit(tmp_path, "feat: sur dev, avant la fusion", "b")
    _git(tmp_path, "merge", "--no-ff", "-qm", "Merge side", "side")
    added = _git(tmp_path, "rev-parse", "side")
    assert F["floor"](tmp_path) == [_git(tmp_path, "rev-parse", "HEAD^1"), added]
    assert F["main"](["--root", str(tmp_path)]) == 0
    _commit(tmp_path, "feat: après", "c")
    assert F["main"](["--root", str(tmp_path)]) == 1


def test_head_argument_judges_the_given_ref_not_head(tmp_path):
    _repo(tmp_path)
    _freeze(tmp_path)
    _commit(tmp_path, "fix: ok", "a")
    good = _git(tmp_path, "rev-parse", "HEAD")
    _commit(tmp_path, "feat: hors gel", "b")
    assert F["main"](["--root", str(tmp_path), good]) == 0
    assert F["main"](["--root", str(tmp_path), "HEAD"]) == 1


def _main_and_frozen_dev(tmp_path):
    """main sans fichier de gel ; dev : gel puis un feat interdit (I1, revue finale REL)."""
    _repo(tmp_path)
    _git(tmp_path, "branch", "main")
    _freeze(tmp_path)
    _commit(tmp_path, "feat: interdit pendant le gel", "b")
    _commit(tmp_path, "fix: correctif", "c")
    return _git(tmp_path, "rev-parse", "dev")


def test_pr_merge_ref_on_main_without_the_freeze_file_still_judges_dev(tmp_path):
    dev_tip = _main_and_frozen_dev(tmp_path)
    _git(tmp_path, "checkout", "-q", "main")
    _commit(tmp_path, "ci: commit propre à main", "m")
    _git(tmp_path, "merge", "--no-ff", "-qm", "Merge dev (ref de fusion éphémère)", "dev")
    # ci.yml sur pull_request : checkout = ref de fusion, tête jugée = sha de la PR (dev)
    assert F["floor"](tmp_path, dev_tip) == [_git(tmp_path, "rev-parse", "dev~2")]
    assert F["main"](["--root", str(tmp_path), dev_tip]) == 1
    # la ref de fusion elle-même n'est pas non plus son propre plancher
    assert F["main"](["--root", str(tmp_path), "HEAD"]) == 1


def test_first_promotion_push_on_main_is_judged(tmp_path, capsys):
    _main_and_frozen_dev(tmp_path)
    _git(tmp_path, "checkout", "-q", "main")
    _git(tmp_path, "merge", "--no-ff", "-qm", "Merge dev (1re promotion)", "dev")
    assert F["main"](["--root", str(tmp_path)]) == 1
    assert "interdit pendant le gel" in capsys.readouterr().out
    # 2e promotion d'un seul correctif : le feat de la 1re reste jugé (pas d'absolution)
    _git(tmp_path, "checkout", "-q", "dev")
    _commit(tmp_path, "fix: autre", "d")
    _git(tmp_path, "checkout", "-q", "main")
    _git(tmp_path, "merge", "--no-ff", "-qm", "Merge dev (2e promotion)", "dev")
    assert F["main"](["--root", str(tmp_path)]) == 1


def test_clean_promotion_on_main_passes(tmp_path):
    _repo(tmp_path)
    _commit(tmp_path, "feat: avant le gel", "a")
    _git(tmp_path, "branch", "main")
    _freeze(tmp_path)
    _commit(tmp_path, "fix: correctif", "c")
    _git(tmp_path, "checkout", "-q", "main")
    _git(tmp_path, "merge", "--no-ff", "-qm", "Merge dev", "dev")
    assert F["main"](["--root", str(tmp_path)]) == 0


def test_exception_trailer_does_not_exempt_a_migration():
    commit = c(
        "fix(core): x", body="Gel-Exception: urgence", migrations=["core/alembic/versions/x.py"]
    )
    errors = F["violations"]([commit], [])
    assert len(errors) == 1 and "migration" in errors[0]


def test_deleting_the_accepted_breaking_file_during_the_freeze_fails(tmp_path):
    _repo(tmp_path)
    _freeze(tmp_path)
    assert F["main"](["--root", str(tmp_path)]) == 0
    _git(tmp_path, "rm", "-q", "core/api-breaking-accepted.txt")
    _git(tmp_path, "commit", "-qm", "fix: supprime le fichier")
    assert F["main"](["--root", str(tmp_path)]) == 1
