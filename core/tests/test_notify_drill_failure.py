# SPDX-License-Identifier: Apache-2.0
"""OPS-03 : un échec du drill ouvre (ou commente) une issue GitHub visible."""

import os
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/ci/notify-drill-failure.sh"


def _run(tmp_path: Path, open_issue: str) -> str:
    bindir = tmp_path / "bin"
    bindir.mkdir()
    log = tmp_path / "gh.log"
    (bindir / "gh").write_text(
        "#!/bin/sh\n"
        'echo "gh $*" >> "$GH_LOG"\n'
        'if [ "$1 $2" = "issue list" ]; then echo "$OPEN_ISSUE"; fi\n'
    )
    (bindir / "gh").chmod(0o755)
    env = {
        **os.environ,
        "PATH": f"{bindir}:{os.environ['PATH']}",
        "GH_LOG": str(log),
        "OPEN_ISSUE": open_issue,
        "RUN_URL": "https://github.com/x/y/actions/runs/1",
    }
    r = subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return log.read_text()


def test_opens_an_issue_when_none_is_open(tmp_path):
    log = _run(tmp_path, "")
    assert "gh label create restore-drill" in log
    assert "gh issue create --title Drill de restauration en échec --label restore-drill" in log


def test_comments_the_open_issue_instead_of_duplicating(tmp_path):
    log = _run(tmp_path, "42")
    assert "gh issue comment 42" in log
    assert "issue create" not in log


def test_label_and_title_are_overridable_for_other_scheduled_workflows(tmp_path, monkeypatch):
    monkeypatch.setenv("NOTIFY_LABEL", "cold-install")
    monkeypatch.setenv("NOTIFY_TITLE", "Installation à froid en échec")
    log = _run(tmp_path, "")
    assert "gh label create cold-install" in log
    assert "gh issue list --label cold-install" in log
    assert "gh issue create --title Installation à froid en échec --label cold-install" in log
