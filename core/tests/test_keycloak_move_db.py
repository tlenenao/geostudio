# SPDX-License-Identifier: Apache-2.0
"""scripts/keycloak-move-db.sh contre un faux COMPOSE : choix de `--override` à l'import."""

import os
import stat
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]

_FAKE_COMPOSE = r"""#!/bin/sh
echo "compose $*" >> "$FAKE_BIN_LOG"
case "$*" in
  *"psql"*)
    case "$*" in
      *"to_regclass"*) echo "${FAKE_KC_TABLE:-f}" ;;
      *"-d gis "*) echo 5 ;;
      *"user_entity"*) echo "${FAKE_KC_USERS:-0}" ;;
      *) echo "${FAKE_KC_REALM:-0}" ;;
    esac ;;
esac
exit 0
"""


@pytest.mark.parametrize(
    ("table", "realm", "kc_users", "override"),
    [
        ("f", "0", "5", "false"),  # base vide : import normal
        ("t", "0", "5", "false"),  # tables sans realm : import normal
        ("t", "1", "0", "true"),  # realm sans utilisateur : écraser
        ("t", "1", "5", "false"),  # realm complet : ne rien écraser
    ],
)
def test_move_imports_with_the_override_that_can_succeed(
    tmp_path, table, realm, kc_users, override
):
    (tmp_path / "scripts").mkdir()
    script = tmp_path / "scripts/keycloak-move-db.sh"
    script.write_text((REPO / "scripts/keycloak-move-db.sh").read_text())
    (tmp_path / ".env").write_text("PG_PASSWORD=x\n")
    compose = tmp_path / "fake-compose"
    compose.write_text(_FAKE_COMPOSE)
    docker = tmp_path / "docker"
    docker.write_text("#!/bin/sh\nexit 0\n")
    for f in (compose, docker):
        f.chmod(f.stat().st_mode | stat.S_IEXEC)
    log = tmp_path / "log"
    log.write_text("")
    env = {
        **os.environ,
        "PATH": f"{tmp_path}:{os.environ['PATH']}",
        "COMPOSE": str(compose),
        "FAKE_BIN_LOG": str(log),
        "FAKE_KC_TABLE": table,
        "FAKE_KC_REALM": realm,
        "FAKE_KC_USERS": kc_users,
    }
    subprocess.run(["bash", str(script), "--yes"], env=env, capture_output=True, text=True)
    assert f"import --dir /opt/keycloak/data/move --override {override}" in log.read_text()
    # Profil `nonserver` de Keycloak = `validate` : sans l'option, un schéma antérieur est refusé.
    kc_runs = [ln for ln in log.read_text().splitlines() if "--dir /opt/keycloak/data/move" in ln]
    assert len(kc_runs) == 2
    for run in kc_runs:
        assert "--spi-connections-jpa--quarkus--migration-strategy=update" in run
