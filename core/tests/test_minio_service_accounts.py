# SPDX-License-Identifier: Apache-2.0
"""REV-438 : le compte root MinIO n'est plus distribué aux services ; chacun reçoit un
compte dédié borné par une politique (deploy/minio/init-users.sh, service `minio-init`),
et le `.env` qui porte ces secrets n'est lisible que par son propriétaire."""

import os
import pathlib
import shutil
import stat
import subprocess

import pytest
import yaml

REPO = pathlib.Path(__file__).resolve().parents[2]
BASE = REPO / "docker-compose.yml"
INIT_USERS = REPO / "deploy/minio/init-users.sh"

# service -> (compte MinIO, variable du mot de passe)
ACCOUNTS = {
    "core": ("geostudio-app", "MINIO_APP_PASSWORD"),
    "worker": ("geostudio-app", "MINIO_APP_PASSWORD"),
    "etl-worker": ("geostudio-app", "MINIO_APP_PASSWORD"),
    "export-worker": ("geostudio-export", "MINIO_EXPORT_PASSWORD"),
    "cdc-worker": ("geostudio-cdc", "MINIO_CDC_PASSWORD"),
    "titiler": ("geostudio-titiler", "MINIO_TITILER_PASSWORD"),
}


def _services() -> dict:
    return yaml.safe_load(BASE.read_text())["services"]


def test_root_credentials_reach_only_minio_and_its_init():
    for name, svc in _services().items():
        if name in {"minio", "minio-init"}:
            continue
        text = yaml.safe_dump(svc)
        assert "MINIO_USER" not in text and "${MINIO_PASSWORD}" not in text, name


@pytest.mark.parametrize("name", sorted(ACCOUNTS))
def test_each_s3_consumer_uses_its_dedicated_account(name):
    user, var = ACCOUNTS[name]
    env = _services()[name]["environment"]
    key = "AWS_ACCESS_KEY_ID" if name == "titiler" else "S3_ACCESS_KEY"
    secret = "AWS_SECRET_ACCESS_KEY" if name == "titiler" else "S3_SECRET_KEY"
    assert env[key] == user
    assert env[secret].startswith(f"${{{var}:?"), env[secret]
    assert _services()[name]["depends_on"]["minio-init"]["condition"] == (
        "service_completed_successfully"
    )


def test_minio_init_receives_every_account_password_and_waits_for_minio():
    init = _services()["minio-init"]
    assert init["depends_on"]["minio"]["condition"] == "service_healthy"
    env = init["environment"]
    for _, var in ACCOUNTS.values():
        assert env[var].startswith(f"${{{var}:?"), var
    assert "./deploy/minio/init-users.sh:/init-users.sh:ro" in init["volumes"]


@pytest.fixture()
def fake_mc(tmp_path):
    log = tmp_path / "mc.log"
    mc = tmp_path / "bin/mc"
    mc.parent.mkdir()
    # Rejoue l'erreur MinIO d'une politique déjà attachée : le script doit la tolérer
    # seulement si `user info` confirme l'attachement.
    mc.write_text(
        "#!/bin/sh\n"
        'echo "$*" >> "$MC_LOG"\n'
        'case "$*" in "admin policy create"*) cat "$6" >> "$MC_LOG" ;; esac\n'
        'case "$*" in "admin policy attach"*) [ -n "$MC_ATTACH_FAILS" ] && exit 1 ;; esac\n'
        'case "$*" in "admin user info"*) echo "PolicyName: $MC_INFO_POLICY" ;; esac\n'
        "exit 0\n"
    )
    mc.chmod(mc.stat().st_mode | stat.S_IEXEC)
    return mc.parent, log


def _run_init(fake_mc, **extra):
    bin_dir, log = fake_mc
    env = {
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "MC_LOG": str(log),
        "MINIO_ROOT_USER": "root",
        "MINIO_ROOT_PASSWORD": "root-secret-123",
        **{var: f"pw-{var.lower()}" for _, var in ACCOUNTS.values()},
        **extra,
    }
    result = subprocess.run(
        ["sh", str(INIT_USERS)], env=env, capture_output=True, text=True, timeout=30
    )
    return result, log.read_text() if log.exists() else ""


def test_init_users_creates_one_bounded_account_per_service(fake_mc):
    result, log = _run_init(fake_mc)
    assert result.returncode == 0, result.stderr
    assert "root-secret-123" not in log  # alias par MC_HOST_*, jamais en argument
    for user, var in set(ACCOUNTS.values()):
        assert f"admin user add geostudio {user} pw-{var.lower()}" in log
        assert f"admin policy attach geostudio {user} --user {user}" in log
    # le compte applicatif n'atteint jamais le bucket des sauvegardes
    assert '"Effect": "Deny"' in log and "geostudio-backups" in log
    # titiler : lecture seule
    titiler = log.split("admin policy create geostudio geostudio-titiler")[1].split("admin ")[0]
    assert "s3:GetObject" in titiler and "s3:PutObject" not in titiler and "s3:*" not in titiler


def test_init_users_tolerates_an_already_attached_policy(fake_mc):
    attached = ",".join(sorted({user for user, _ in ACCOUNTS.values()}))
    result, _ = _run_init(fake_mc, MC_ATTACH_FAILS="1", MC_INFO_POLICY=attached)
    assert result.returncode == 0, result.stderr
    # échec réel (politique non attachée) : l'init échoue, les services ne démarrent pas
    result, _ = _run_init(fake_mc, MC_ATTACH_FAILS="1", MC_INFO_POLICY="")
    assert result.returncode != 0


def test_init_users_refuses_a_missing_password(fake_mc):
    result, log = _run_init(fake_mc, MINIO_CDC_PASSWORD="")
    assert result.returncode != 0
    assert "admin user add" not in log


def test_bootstrap_env_writes_a_private_env_with_minio_account_passwords(tmp_path):
    work = tmp_path / "repo"
    (work / "scripts").mkdir(parents=True)
    shutil.copy(REPO / "scripts/bootstrap-env.sh", work / "scripts/bootstrap-env.sh")
    shutil.copy(REPO / ".env.example", work / ".env.example")
    result = subprocess.run(
        ["bash", str(work / "scripts/bootstrap-env.sh")], capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 0, result.stderr
    env_file = work / ".env"
    assert stat.S_IMODE(env_file.stat().st_mode) == 0o600
    values = dict(line.split("=", 1) for line in env_file.read_text().splitlines() if "=" in line)
    for _, var in ACCOUNTS.values():
        assert len(values[var]) >= 16 and "changez" not in values[var].lower(), var
