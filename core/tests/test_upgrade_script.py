# ruff: noqa: E501  (doubles shell en chaînes brutes)
"""scripts/upgrade.sh (OPS-07, D14) contre des doubles docker/curl/cosign sur le PATH :
ordre sauvegarde → épinglage → signatures → pull → up → migrations à la tête → fumée."""

import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]

_FAKE_DOCKER = r"""#!/bin/sh
echo "docker $*" >> "$FAKE_BIN_LOG"
case "$*" in
  *"run --rm --no-deps --entrypoint /usr/local/bin/backup.sh backup"*) exit "${FAKE_BACKUP_RC:-0}" ;;
  *" pull"*) exit "${FAKE_PULL_RC:-0}" ;;
  *"alembic current"*)
    if [ "${FAKE_ALEMBIC_BEHIND:-0}" = "1" ]; then echo "0210"; else echo "0219 (head)"; fi
    exit 0 ;;
esac
exit 0
"""

# Comme le vrai asset de release : la 1re ligne porte la version (garde de verify-images.sh).
_FAKE_CURL = r"""#!/bin/sh
echo "curl $*" >> "$FAKE_BIN_LOG"
[ "${FAKE_CURL_FAIL:-0}" = "1" ] && exit 22
out=""; prev=""; url=""
for a in "$@"; do [ "$prev" = "-o" ] && out="$a"; url="$a"; prev="$a"; done
v="$(printf '%s' "$url" | sed 's|.*/releases/download/\([^/]*\)/.*|\1|')"
if [ -n "$out" ]; then
  printf '# geostudio-version: %s\nservices:\n  core:\n    image: ghcr.io/tlenenao/geostudio-core@sha256:%064d\n  backup:\n    image: ghcr.io/tlenenao/geostudio-backup@sha256:%064d\n' "$v" 1 2 > "$out"
fi
exit 0
"""

_FAKE_COSIGN = r"""#!/bin/sh
echo "cosign $*" >> "$FAKE_BIN_LOG"
exit "${FAKE_COSIGN_RC:-0}"
"""


@pytest.fixture
def upgrade_workdir(tmp_path):
    work = tmp_path / "repo"
    (work / "scripts/lib").mkdir(parents=True)
    for rel in (
        "scripts/upgrade.sh",
        "scripts/lib/common.sh",
        "scripts/verify-images.sh",
        "docker-compose.yml",
        "docker-compose.prod.yml",
    ):
        shutil.copy(REPO / rel, work / rel)
    (work / ".env").write_text("GEOSTUDIO_VERSION=v0.2.0\nPG_PASSWORD=x\n")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, body in (
        ("docker", _FAKE_DOCKER),
        ("curl", _FAKE_CURL),
        ("cosign", _FAKE_COSIGN),
        ("sleep", "#!/bin/sh\nexit 0\n"),
    ):
        path = bin_dir / name
        path.write_text(body)
        path.chmod(path.stat().st_mode | stat.S_IEXEC)
    return work, bin_dir


def _run(upgrade_workdir, *args, **extra):
    work, bin_dir = upgrade_workdir
    log = work.parent / "bin.log"
    log.write_text("")
    env = {
        **os.environ,
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "FAKE_BIN_LOG": str(log),
        "GEOSTUDIO_WAIT_TRIES": "2",
        **extra,
    }
    result = subprocess.run(
        ["bash", "scripts/upgrade.sh", *args], cwd=work, env=env, capture_output=True, text=True
    )
    return result, log.read_text(), (work / ".env").read_text().splitlines()


def test_upgrade_backs_up_then_pins_verifies_pulls_and_starts(upgrade_workdir):
    result, log, env = _run(upgrade_workdir, "v0.4.0")
    assert result.returncode == 0, result.stderr
    order = [
        log.index(s)
        for s in (
            "backup.sh backup",
            "releases/download/v0.4.0",
            "cosign verify",
            " pull",
            "up -d --remove-orphans",
            "alembic current",
        )
    ]
    assert order == sorted(order)
    assert "GEOSTUDIO_VERSION=v0.4.0" in env
    # Instance v0.2 : pas de COMPOSE_FILE dans .env → Tailscale (seul mode avant v0.4), + digests.
    assert (
        "COMPOSE_FILE=docker-compose.yml:docker-compose.prod.yml:deploy/ingress/tailscale.yml"
        ":docker-compose.digests.yml"
    ) in env
    assert "Montée v0.2.0 → v0.4.0 vérifiée" in result.stdout


def test_upgrade_pins_the_pitr_overlay_when_present(upgrade_workdir):
    work, _ = upgrade_workdir
    (work / ".env").write_text(
        "GEOSTUDIO_VERSION=v0.4.0\nCOMPOSE_FILE=docker-compose.yml:docker-compose.prod.yml"
        ":deploy/ingress/acme.yml:docker-compose.digests.yml:deploy/pitr/docker-compose.pitr.yml"
        ":docker-compose.pitr-digests.yml\n"
    )
    result, _, env = _run(upgrade_workdir, "v0.5.0")
    assert result.returncode == 0, result.stderr
    compose = next(line for line in env if line.startswith("COMPOSE_FILE="))
    assert compose.count("docker-compose.digests.yml") == 1
    assert compose.count("docker-compose.pitr-digests.yml") == 1
    assert (
        (work / "docker-compose.pitr-digests.yml")
        .read_text()
        .startswith("# geostudio-version: v0.5.0")
    )


def test_upgrade_requires_a_target(upgrade_workdir):
    result, log, _ = _run(upgrade_workdir)
    assert result.returncode == 2
    assert log == ""


def test_upgrade_refuses_versions_older_than_v0_2(upgrade_workdir):
    work, _ = upgrade_workdir
    (work / ".env").write_text("GEOSTUDIO_VERSION=v0.1.0\n")
    result, log, _ = _run(upgrade_workdir, "v0.4.0")
    assert result.returncode == 1
    assert "depuis v0.2.0" in result.stderr and "backup.sh" not in log


def test_upgrade_stops_when_the_backup_fails(upgrade_workdir):
    result, log, env = _run(upgrade_workdir, "v0.4.0", FAKE_BACKUP_RC="1")
    assert result.returncode == 1
    assert " pull" not in log and "GEOSTUDIO_VERSION=v0.2.0" in env


def test_upgrade_accepts_a_backup_whose_offsite_copy_is_deferred(upgrade_workdir):
    result, _, _ = _run(upgrade_workdir, "v0.4.0", FAKE_BACKUP_RC="75")
    assert result.returncode == 0, result.stderr


def test_upgrade_restores_the_previous_version_when_signatures_fail(upgrade_workdir):
    work, _ = upgrade_workdir
    (work / "docker-compose.digests.yml").write_text("previous\n")
    result, log, env = _run(upgrade_workdir, "v0.4.0", FAKE_COSIGN_RC="1")
    assert result.returncode == 1
    assert " pull" not in log
    assert "GEOSTUDIO_VERSION=v0.2.0" in env
    assert not any("digests" in line for line in env if line.startswith("COMPOSE_FILE="))
    assert (work / "docker-compose.digests.yml").read_text() == "previous\n"


def test_upgrade_restores_the_previous_version_when_the_release_is_missing(upgrade_workdir):
    work, _ = upgrade_workdir
    (work / "docker-compose.digests.yml").write_text("previous\n")
    result, log, env = _run(upgrade_workdir, "v0.4.0", FAKE_CURL_FAIL="1")
    assert result.returncode == 1
    assert " pull" not in log and "GEOSTUDIO_VERSION=v0.2.0" in env
    assert (work / "docker-compose.digests.yml").read_text() == "previous\n"


def test_upgrade_fails_when_migrations_are_not_at_head(upgrade_workdir):
    result, _, _ = _run(upgrade_workdir, "v0.4.0", FAKE_ALEMBIC_BEHIND="1")
    assert result.returncode == 1
    assert "migrations ne sont pas à la tête" in result.stderr
    assert "2026-07-24-restauration-sauvegardes.md" in result.stderr
