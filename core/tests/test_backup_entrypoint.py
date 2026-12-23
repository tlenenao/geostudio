# SPDX-License-Identifier: Apache-2.0
"""REV-281c : un jour de sauvegarde abandonné déclenche une alerte webhook
(aucune règle Grafana possible : l'état Docker n'est pas scrapé)."""

import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path

ENTRYPOINT = Path(__file__).resolve().parents[2] / "deploy/backup/entrypoint.sh"


def _run(tmp_path, webhook):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    stubs = {
        "sleep": "exit 1",  # sort de la boucle infinie après le premier passage
        "curl": f'echo "$@" >> "{tmp_path}/curl.log"',
    }
    for name, body in stubs.items():
        (bindir / name).write_text(f"#!/bin/sh\n{body}\n")
        (bindir / name).chmod(0o755)
    failing = tmp_path / "backup.sh"
    failing.write_text("#!/bin/sh\nexit 1\n")
    failing.chmod(0o755)
    # Instance déjà sauvegardée : le cycle de démarrage (O02) est sauté, seule la
    # boucle quotidienne tourne — c'est elle que ces tests exercent.
    archives = tmp_path / "archives"
    archives.mkdir()
    (archives / ".last_success").touch()
    env = {
        **os.environ,
        "PATH": f"{bindir}:{os.environ['PATH']}",
        # str(int(...)) : « 08 » ferait échouer printf %02d (lu en octal)
        "BACKUP_HOUR": str(int(datetime.now(UTC).strftime("%H"))),
        "BACKUP_MAX_ATTEMPTS": "1",
        "BACKUP_SCRIPT": str(failing),
        "BACKUP_ARCHIVES_DIR": str(archives),
    }
    if webhook:
        env["BACKUP_ALERT_WEBHOOK_URL"] = webhook
    r = subprocess.run(["bash", str(ENTRYPOINT)], env=env, capture_output=True, text=True)
    log = tmp_path / "curl.log"
    return r, (log.read_text() if log.exists() else "")


def test_abandoned_day_posts_to_alert_webhook(tmp_path):
    r, calls = _run(tmp_path, "https://hooks.example.test/backup")
    assert "tentative 1/1" in r.stderr  # run_day a bien tourné dans la boucle
    assert "abandon pour" in r.stderr  # abandon du cycle quotidien, pas du démarrage
    assert "https://hooks.example.test/backup" in calls
    assert "sauvegarde abandonnée" in calls


def test_no_webhook_configured_sends_nothing(tmp_path):
    r, calls = _run(tmp_path, None)
    assert "abandon" in r.stderr
    assert calls == ""


# O02 (#273, V5) : sauvegarde active dès l'installation — une instance sans aucune
# sauvegarde réussie (.last_success absent) en fait une au démarrage, sans attendre
# BACKUP_HOUR (jusqu'à 24 h sans sauvegarde, et un échec découvert le lendemain).
def _run_off_hour(tmp_path, *, rc, last_success, webhook=None, offset=12):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    for name, body in {"sleep": "exit 1", "curl": f'echo "$@" >> "{tmp_path}/curl.log"'}.items():
        (bindir / name).write_text(f"#!/bin/sh\n{body}\n")
        (bindir / name).chmod(0o755)
    script = tmp_path / "backup.sh"
    script.write_text(f'#!/bin/sh\necho run >> "{tmp_path}/runs.log"\nexit {rc}\n')
    script.chmod(0o755)
    archives = tmp_path / "archives"
    archives.mkdir()
    if last_success:
        (archives / ".last_success").touch()
    env = {
        **os.environ,
        "PATH": f"{bindir}:{os.environ['PATH']}",
        "BACKUP_HOUR": str((int(datetime.now(UTC).strftime("%H")) + offset) % 24),
        "BACKUP_MAX_ATTEMPTS": "1",
        "BACKUP_SCRIPT": str(script),
        "BACKUP_ARCHIVES_DIR": str(archives),
    }
    if webhook:
        env["BACKUP_ALERT_WEBHOOK_URL"] = webhook
    r = subprocess.run(["bash", str(ENTRYPOINT)], env=env, capture_output=True, text=True)
    runs = tmp_path / "runs.log"
    calls = tmp_path / "curl.log"
    return (
        r,
        runs.read_text().count("run") if runs.exists() else 0,
        calls.read_text() if calls.exists() else "",
    )


def test_fresh_install_backs_up_at_startup_outside_backup_hour(tmp_path):
    _, runs, _ = _run_off_hour(tmp_path, rc=0, last_success=False)
    assert runs == 1


def test_existing_backup_waits_for_backup_hour(tmp_path):
    _, runs, _ = _run_off_hour(tmp_path, rc=0, last_success=True)
    assert runs == 0


def test_failed_first_backup_alerts_immediately(tmp_path):
    r, runs, calls = _run_off_hour(
        tmp_path, rc=1, last_success=False, webhook="https://hooks.example.test/backup"
    )
    assert runs == 1
    assert "sauvegarde abandonnée" in calls


def test_fresh_install_during_backup_hour_runs_once(tmp_path):
    _, runs, _ = _run_off_hour(tmp_path, rc=0, last_success=False, offset=0)
    assert runs == 1
