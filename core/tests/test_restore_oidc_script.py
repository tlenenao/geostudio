# SPDX-License-Identifier: Apache-2.0
"""O03 / REV-164 : scripts/replay/restore-oidc.sh ne détruit plus la stack par `down -v`.

Le sinistre simulé se limite aux volumes que la sauvegarde restaure (pg-data,
minio-data) et à keycloak-data (preuve que le realm revient de keycloak.dump) ;
les autres volumes (etl-scratch, valhalla-data, otel-lgtm-data…) survivent.
Double de test : `docker` et `npx` factices sur le PATH, qui journalisent leurs
arguments (même patron que test_restore_script.py)."""

import os
import shutil
import stat
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts/replay/restore-oidc.sh"

_FAKE_DOCKER = r"""#!/usr/bin/env bash
echo "docker $*" >> "$FAKE_LOG"
case "$*" in
  *" config"*) echo "name: gsreplay"; echo "services:" ;;
  *"ps -q"*) echo cid ;;
  inspect*) echo healthy ;;
  *age-keygen*) echo "# public key: age1fake" ;;
  "volume ls"*)
    for a in "$@"; do
      case "$a" in label=com.docker.compose.volume=*) echo "gsreplay_${a##*=}" ;; esac
    done ;;
  *"/out"*)  # déchiffrement : le dossier hôte reçoit une archive horodatée
    for a in "$@"; do
      case "$a" in
        *:/out) d="${a%:/out}/20261223T000000Z"; mkdir -p "$d"; echo x > "$d/postgres.dump" ;;
      esac
    done ;;
esac
exit 0
"""


def _run(tmp_path: Path) -> list[str]:
    root = tmp_path / "repo"
    (root / "scripts/replay").mkdir(parents=True)
    (root / "shell").mkdir()
    shutil.copy(SCRIPT, root / "scripts/replay/restore-oidc.sh")
    (root / ".env").write_text("CORE_AUTH_MODE=oidc\nDOMAIN=localhost\n")
    fakebin = tmp_path / "bin"
    fakebin.mkdir()
    for name, body in (("docker", _FAKE_DOCKER), ("npx", 'echo "npx $*" >> "$FAKE_LOG"\n')):
        exe = fakebin / name
        exe.write_text(body if body.startswith("#!") else "#!/bin/sh\n" + body)
        exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    log = tmp_path / "log"
    log.write_text("")
    env = {**os.environ, "PATH": f"{fakebin}:{os.environ['PATH']}", "FAKE_LOG": str(log)}
    subprocess.run(
        ["bash", str(root / "scripts/replay/restore-oidc.sh")],
        env=env,
        check=True,
        capture_output=True,
    )
    return log.read_text().splitlines()


def _index(lines: list[str], needle: str) -> int:
    return next(i for i, line in enumerate(lines) if needle in line)


def test_no_down_volumes(tmp_path: Path) -> None:
    lines = _run(tmp_path)
    downs = [line for line in lines if line.startswith("docker compose") and " down" in line]
    assert downs, "la stack doit être arrêtée avant la restauration"
    for line in downs:
        assert " -v" not in line and "--volumes" not in line, line


def test_only_backed_up_volumes_are_removed(tmp_path: Path) -> None:
    removed = {
        tok
        for line in _run(tmp_path)
        if line.startswith("docker volume rm")
        for tok in line.split()[3:]
        if not tok.startswith("-")
    }
    assert removed == {"gsreplay_pg-data", "gsreplay_minio-data", "gsreplay_keycloak-data"}


def test_order_backup_down_rm_restore_up(tmp_path: Path) -> None:
    lines = _run(tmp_path)
    backup = _index(lines, "backup.sh")
    down = _index(lines, " down")
    rm = _index(lines, "volume rm")
    restore = _index(lines, "restore.sh")
    reconnect = max(i for i, line in enumerate(lines) if line.startswith("npx"))
    assert backup < down < rm < restore < reconnect
