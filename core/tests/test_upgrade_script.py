# SPDX-License-Identifier: Apache-2.0
# ruff: noqa: E501  (doubles shell en chaînes brutes)
"""scripts/upgrade.sh (OPS-07, D14) contre des doubles docker/curl/cosign sur le PATH :
ordre sauvegarde → épinglage → signatures → pull → up → migrations à la tête → fumée."""

import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

from tests.test_install_script import _FAKE_JQ

REPO = Path(__file__).resolve().parents[2]

_FAKE_DOCKER = r"""#!/bin/sh
echo "docker $*" >> "$FAKE_BIN_LOG"
# FAKE_KC_NO_AUTOMATION_CLIENT=1 : Keycloak d'avant S02, le client geostudio-automation n'existe
# qu'une fois créé (create/update clients sur master) ; la sauvegarde (client_credentials) échoue avant.
kc_client="$FAKE_BIN_LOG.kc-automation-client"
case "$*" in
  *"run --rm --no-deps"*"--entrypoint /usr/local/bin/backup.sh backup"*)
    if [ "${FAKE_KC_NO_AUTOMATION_CLIENT:-0}" = "1" ] && [ ! -f "$kc_client" ]; then
      echo "[backup] ERREUR: impossible d'obtenir un token admin Keycloak" >&2; exit 1
    fi
    echo "[backup] archive chiffrée: /archives/20261206T100000Z.tar.gz.age"
    exit "${FAKE_BACKUP_RC:-0}" ;;
  *"run --rm keycloak-db-check"*) exit "${FAKE_KC_CHECK_RC:-0}" ;;
  *"ps -a --services"*)
    echo "ps-profiles=${COMPOSE_PROFILES:-}" >> "$FAKE_BIN_LOG"
    for svc in ${FAKE_PS_SERVICES:-}; do echo "$svc"; done; exit "${FAKE_PS_RC:-0}" ;;
  *"ps --status running"*) [ "${FAKE_CORE_RUNNING:-0}" = "1" ] && echo core; exit 0 ;;
  *" up -d"*) exit "${FAKE_UP_RC:-0}" ;;
  *"exec -T core python"*) exit "${FAKE_HEALTH_RC:-0}" ;;
  *" pull"*) exit "${FAKE_PULL_RC:-0}" ;;
  *"exec -T keycloak"*)
    cat > /dev/null 2>&1 < /dev/null
    # Un corps sur stdin (`-f -`) est lu : sinon l'émetteur du tube prend SIGPIPE.
    case "$*" in *" -f -"*) cat > /dev/null ;; esac
    if [ "${FAKE_KC_NO_AUTOMATION_CLIENT:-0}" = "1" ]; then
      case "$*" in
        *"clients"*"-r master -f -"*) touch "$kc_client" ;;
        *KC_CLI_CLIENT_SECRET*) [ -f "$kc_client" ] || exit 1 ;;
      esac
    fi
    if [ -n "${FAKE_KC_FAIL_ON:-}" ]; then
      case "$*" in *"$FAKE_KC_FAIL_ON"*) echo "${FAKE_KC_FAIL_MSG:-boom}" >&2; exit 1 ;; esac
    fi
    case "$*" in
      *"get components"*"ClientRegistrationPolicy"*)
        [ "${FAKE_KC_DCR_POLICY_EXISTS:-0}" = "1" ] && echo '[{"id":"dcr-policy-id"}]' || echo '[]' ;;
      *"get components"*) echo '[]' ;;
      *"get users/master-admin-id/credentials"*) echo '[{"type":"password"}]' ;;
      *"get users/master-admin-id"*) echo '{"id":"master-admin-id"}' ;;
      *"get users -r master"*) echo '[{"id":"master-admin-id"}]' ;;
      *"protocol-mappers/models"*) echo '[{"protocolMapper":"oidc-acr-mapper"}]' ;;
      *"get client-scopes"*) echo '[{"id":"kc-admin-api-id","name":"kc-admin-api"},{"id":"acr-scope-id","name":"acr"}]' ;;
      *"get clients"*) echo '[{"id":"sync-client-id"}]' ;;
      *"/executions -r"*)
        cfg='"authenticationConfig":"cfg-id"'
        [ "${FAKE_KC_OTP_INCOMPLETE:-0}" = "1" ] && cfg='"authenticationConfig":null'
        echo "[{\"id\":\"exec-admin\",\"displayName\":\"geostudio admin OTP\",\"requirement\":\"CONDITIONAL\"},{\"id\":\"cond-exec-id\",\"displayName\":\"Condition - user role\",\"requirement\":\"REQUIRED\",${cfg}},{\"id\":\"otp-exec-id\",\"displayName\":\"OTP Form\",\"requirement\":\"REQUIRED\",\"authenticationConfig\":null}]" ;;
      *"get authentication/flows"*) echo '[{"alias":"geostudio browser"}]' ;;
    esac
    exit "${FAKE_KC_RC:-0}" ;;
  *"psql -U gis -d gis -Atc"*) echo "${FAKE_GIS_REALM:-0}"; exit 0 ;;
  *"alembic current"*)
    [ "${FAKE_ALEMBIC_CRASH:-0}" = "1" ] && { echo "KeyError: 'destination_rev'" >&2; exit 1; }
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
case "$*" in *http_code*) printf 200 ;; esac  # bundle M01 : curl -w '%{http_code}'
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
        "deploy/sizing/presets.env",
    ):
        (work / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / rel, work / rel)
    mover = work / "scripts/keycloak-move-db.sh"
    mover.write_text('#!/bin/sh\necho "keycloak-move-db $*" >> "$FAKE_BIN_LOG"\n')
    (work / ".env").write_text("GEOSTUDIO_VERSION=v0.2.0\nPG_PASSWORD=x\n")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, body in (
        ("docker", _FAKE_DOCKER),
        ("curl", _FAKE_CURL),
        ("cosign", _FAKE_COSIGN),
        ("sleep", "#!/bin/sh\nexit 0\n"),
        ("jq", _FAKE_JQ),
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


def test_upgrade_backup_gives_the_old_image_the_keycloak_admin_login(upgrade_workdir):
    # L'image N-1 (v0.2.x) exige KEYCLOAK_ADMIN(_PASSWORD), que le compose ne fournit plus (S02) ;
    # le mot de passe passe par l'environnement, jamais en clair dans la ligne de commande.
    result, log, env = _run(upgrade_workdir, "v0.4.0")
    assert result.returncode == 0, result.stderr
    run = next(line for line in log.splitlines() if "backup.sh backup" in line)
    assert "-e KEYCLOAK_ADMIN=admin" in run and "-e KEYCLOAK_ADMIN_PASSWORD " in run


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


def test_upgrade_shows_why_alembic_current_failed(upgrade_workdir):
    # L'échec de `alembic current` était masqué (2>/dev/null) : le log CI ne disait rien.
    result, _, _ = _run(upgrade_workdir, "v0.4.0", FAKE_ALEMBIC_CRASH="1")
    assert result.returncode == 1
    assert "KeyError: 'destination_rev'" in result.stderr


def _prev_files(work):
    (work / "docker-compose.digests.yml").write_text("# geostudio-version: v0.2.0\nprevious\n")
    (work / "docker-compose.pitr-digests.yml").write_text("previous-pitr\n")


def test_upgrade_failed_pull_restores_env_and_previous_digests(upgrade_workdir):
    work, _ = upgrade_workdir
    _prev_files(work)
    result, _, env = _run(upgrade_workdir, "v0.4.0", FAKE_PULL_RC="1")
    assert result.returncode == 1
    assert "GEOSTUDIO_VERSION=v0.2.0" in env
    assert (work / "docker-compose.digests.yml").read_text().endswith("previous\n")
    assert (work / "docker-compose.pitr-digests.yml").read_text() == "previous-pitr\n"
    assert not (work / ".upgrade-in-progress").exists()


def test_upgrade_keeps_previous_digests_until_the_new_stack_is_healthy(upgrade_workdir):
    work, _ = upgrade_workdir
    _prev_files(work)
    result, _, _ = _run(upgrade_workdir, "v0.4.0")
    assert result.returncode == 0, result.stderr
    assert not list(work.glob("*.prev"))
    assert not (work / ".upgrade-in-progress").exists()


def test_upgrade_rerun_after_a_failure_after_up_keeps_the_pre_upgrade_backup(upgrade_workdir):
    work, _ = upgrade_workdir
    result, log, _ = _run(upgrade_workdir, "v0.4.0", FAKE_HEALTH_RC="1")
    assert result.returncode == 1
    marker = (work / ".upgrade-in-progress").read_text()
    assert "from=v0.2.0" in marker and "target=v0.4.0" in marker
    assert "backup=20261206T100000Z.tar.gz.age" in marker
    # La relance ne refait pas de sauvegarde (rotation) et cite la bonne version d'origine.
    result, log, env = _run(upgrade_workdir, "v0.4.0", FAKE_HEALTH_RC="1")
    assert result.returncode == 1
    assert "backup.sh" not in log
    assert "Reprise de la montée v0.2.0 → v0.4.0" in result.stdout
    assert (
        "GEOSTUDIO_VERSION=v0.2.0" in result.stderr
        and "20261206T100000Z.tar.gz.age" in result.stderr
    )
    assert "git checkout v0.2.0" in result.stderr and "--abandon" in result.stderr
    assert "GEOSTUDIO_VERSION=v0.4.0" in env
    # Réussite de la relance : marqueur levé.
    result, log, _ = _run(upgrade_workdir, "v0.4.0")
    assert result.returncode == 0, result.stderr
    assert not (work / ".upgrade-in-progress").exists()


def test_upgrade_rerun_without_network_keeps_the_pinned_images(upgrade_workdir):
    # COMPOSE_FILE cite déjà le fichier épinglé : l'effacer casserait toute commande compose.
    work, _ = upgrade_workdir
    result, _, _ = _run(upgrade_workdir, "v0.4.0", FAKE_HEALTH_RC="1")
    assert result.returncode == 1
    pinned = (work / "docker-compose.digests.yml").read_text()
    result, _, env = _run(upgrade_workdir, "v0.4.0", FAKE_CURL_FAIL="1")
    assert result.returncode == 1
    assert any("docker-compose.digests.yml" in line for line in env if "COMPOSE_FILE" in line)
    assert (work / "docker-compose.digests.yml").read_text() == pinned
    result, _, _ = _run(upgrade_workdir, "v0.4.0")
    assert result.returncode == 0, result.stderr
    assert not list(work.glob("*.cur"))


def test_upgrade_refuses_another_target_while_an_upgrade_is_in_progress(upgrade_workdir):
    work, _ = upgrade_workdir
    (work / ".upgrade-in-progress").write_text("from=v0.2.0\ntarget=v0.4.0\nbackup=x\n")
    result, log, _ = _run(upgrade_workdir, "v0.5.0")
    assert result.returncode == 1 and "backup.sh" not in log
    assert "v0.4.0" in result.stderr


def test_upgrade_refuses_a_downgrade_unless_explicit(upgrade_workdir):
    work, _ = upgrade_workdir
    (work / ".env").write_text("GEOSTUDIO_VERSION=v0.4.0\n")
    result, log, _ = _run(upgrade_workdir, "v0.3.0")
    assert result.returncode == 1 and "Rétrogradation" in result.stderr and "backup.sh" not in log
    result, _, _ = _run(upgrade_workdir, "v0.3.0", GEOSTUDIO_ALLOW_DOWNGRADE="1")
    assert result.returncode == 0, result.stderr


def test_upgrade_distinguishes_a_core_still_starting_from_a_dead_one(upgrade_workdir):
    result, _, _ = _run(upgrade_workdir, "v0.4.0", FAKE_HEALTH_RC="1", FAKE_CORE_RUNNING="1")
    assert "encore en démarrage ou en migration" in result.stderr
    assert "GEOSTUDIO_WAIT_TRIES" in result.stderr
    (upgrade_workdir[0] / ".upgrade-in-progress").unlink()
    result, _, _ = _run(upgrade_workdir, "v0.4.0", FAKE_HEALTH_RC="1")
    assert "n'est pas démarré" in result.stderr


def test_upgrade_writes_compose_file_only_after_the_backup(upgrade_workdir):
    result, _, env = _run(upgrade_workdir, "v0.4.0", FAKE_BACKUP_RC="1")
    assert result.returncode == 1
    assert not any(line.startswith("COMPOSE_FILE=") for line in env)


def test_upgrade_usage_documents_the_unpinned_opt_in(upgrade_workdir):
    result, _, _ = _run(upgrade_workdir)
    assert "GEOSTUDIO_ALLOW_UNPINNED=1" in result.stderr


@pytest.mark.parametrize(
    ("current", "target", "ok"),
    [
        ("v0.6.0-rc1", "v0.6.0", True),
        ("v0.6.0", "v0.6.0-rc1", False),
        ("v0.6.0-rc1", "v0.6.0-rc2", True),
        ("v0.6.0-rc2", "v0.6.0-rc1", False),
        ("v0.5.0", "v0.6.0-rc1", True),
        ("v0.6.0-rc1", "v0.5.0", False),
    ],
)
def test_upgrade_downgrade_guard_follows_semver_prereleases(upgrade_workdir, current, target, ok):
    work, _ = upgrade_workdir
    (work / ".env").write_text(f"GEOSTUDIO_VERSION={current}\n")
    result, _, _ = _run(upgrade_workdir, target)
    assert ("Rétrogradation" not in result.stderr) is ok, result.stderr


def test_upgrade_abandon_lifts_the_marker_and_stale_prev_files(upgrade_workdir):
    work, _ = upgrade_workdir
    (work / ".upgrade-in-progress").write_text("from=v0.2.0\ntarget=v0.4.0\nbackup=x\n")
    (work / "docker-compose.digests.yml.prev").write_text("old")
    (work / "docker-compose.digests.yml.cur").write_text("old")
    refused, _, _ = _run(upgrade_workdir, "v0.5.0")
    assert refused.returncode == 1 and "--abandon" in refused.stderr
    result, _, _ = _run(upgrade_workdir, "--abandon")
    assert result.returncode == 0
    assert not (work / ".upgrade-in-progress").exists()
    assert not (work / "docker-compose.digests.yml.prev").exists()
    assert not (work / "docker-compose.digests.yml.cur").exists()
    # l'opérateur voit quelle sauvegarde restaurer et quels .prev ont disparu
    assert "backup=x" in result.stdout and "from=v0.2.0" in result.stdout
    assert "target=v0.4.0" in result.stdout
    assert "docker-compose.digests.yml.prev" in result.stdout


def test_upgrade_abandon_without_marker_says_so(upgrade_workdir):
    result, _, _ = _run(upgrade_workdir, "--abandon")
    assert result.returncode == 0
    assert "ucune montée en cours" in result.stdout


def test_a_fresh_upgrade_discards_a_stale_prev_file(upgrade_workdir):
    work, _ = upgrade_workdir
    (work / "docker-compose.digests.yml.prev").write_text("# stale\n")
    (work / "docker-compose.digests.yml").write_text("# current\n")
    result, _, _ = _run(upgrade_workdir, "v0.4.0", FAKE_PULL_RC="1")
    assert result.returncode == 1
    assert (work / "docker-compose.digests.yml").read_text() == "# current\n"


def test_upgrade_completes_the_missing_keys_of_the_current_preset(upgrade_workdir):
    """OPS I1 (revue T5) : une instance standard d'avant etl-worker reçoit ses clés ETL ;
    une valeur posée à la main reste, et sans GEOSTUDIO_SIZE rien n'est ajouté."""
    work, _ = upgrade_workdir
    (work / ".env").write_text(
        "GEOSTUDIO_VERSION=v0.2.0\nGEOSTUDIO_SIZE=standard\nPG_MEM_LIMIT=5g\n"
    )
    result, _, env = _run_upgrade_ok(upgrade_workdir)
    assert "ETL_WORKER_MEM_LIMIT=2560m" in env
    assert "CORE_ETL_DUCKDB_MEMORY_LIMIT=1GB" in env
    assert "PG_MEM_LIMIT=5g" in env and "PG_MEM_LIMIT=3g" not in env
    assert "GEOSTUDIO_SIZE=standard" in env


def test_upgrade_adds_no_preset_key_to_an_env_without_a_preset(upgrade_workdir):
    result, _, env = _run_upgrade_ok(upgrade_workdir)
    assert not any(ln.startswith("ETL_WORKER_MEM_LIMIT=") for ln in env)


def _run_upgrade_ok(upgrade_workdir):
    result, log, env = _run(upgrade_workdir, "v0.4.0")
    assert result.returncode == 0, result.stderr
    return result, log, env


def test_upgrade_keeps_the_profiles_of_a_pre_v0_4_instance(upgrade_workdir):
    """Revue finale OPS I1 : avant v0.4, les profils passaient en --profile sans être persistés, et
    titiler tournait toujours (profil raster depuis OPS-09). Sans COMPOSE_PROFILES dans .env, ils
    sont déduits des capacités de .env et des conteneurs présents, puis persistés avant le pull."""
    work, _ = upgrade_workdir
    (work / ".env").write_text(
        "GEOSTUDIO_VERSION=v0.2.0\nCORE_EXPORT_ENABLED=true\nCORE_APPEXPORT_ENABLED=false\n"
        "OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-lgtm:4318\n"
    )
    result, log, env = _run(upgrade_workdir, "v0.4.0", FAKE_PS_SERVICES="core titiler valhalla")
    assert result.returncode == 0, result.stderr
    assert "COMPOSE_PROFILES=export,observability,raster,routing" in env
    assert "ps-profiles=*" in log  # tous les profils actifs pour voir leurs conteneurs
    assert log.index("ps -a --services") < log.index(" pull")


def test_upgrade_falls_back_on_env_flags_when_compose_ps_fails(upgrade_workdir):
    work, _ = upgrade_workdir
    (work / ".env").write_text("GEOSTUDIO_VERSION=v0.2.0\nCORE_TERRAIN3D_ENABLED=true\n")
    result, _, env = _run(upgrade_workdir, "v0.4.0", FAKE_PS_RC="1")
    assert result.returncode == 0, result.stderr
    assert "COMPOSE_PROFILES=raster" in env


def test_upgrade_does_not_touch_profiles_persisted_by_a_v0_4_install(upgrade_workdir):
    work, _ = upgrade_workdir
    (work / ".env").write_text(
        "GEOSTUDIO_VERSION=v0.4.0\nCOMPOSE_FILE=docker-compose.yml:docker-compose.prod.yml"
        ":deploy/ingress/acme.yml\nCOMPOSE_PROFILES=\nCORE_EXPORT_ENABLED=true\n"
    )
    result, log, env = _run(upgrade_workdir, "v0.5.0", FAKE_PS_SERVICES="titiler")
    assert result.returncode == 0, result.stderr
    assert "COMPOSE_PROFILES=" in env and "ps -a --services" not in log


def test_legacy_profile_map_covers_every_profiled_service():
    """La table service → profil de common.sh suit docker-compose.yml."""
    import yaml

    compose = yaml.safe_load((REPO / "docker-compose.yml").read_text())["services"]
    profiled = {n: s["profiles"][0] for n, s in compose.items() if s.get("profiles")}
    text = (REPO / "scripts/lib/common.sh").read_text()
    for name, profile in profiled.items():
        assert f"{name}) p={profile} ;;" in text or f'{name}) p="{profile}" ;;' in text, name


def test_upgrade_moves_legacy_keycloak_data_before_the_stack_restarts(upgrade_workdir):
    result, log, _ = _run(upgrade_workdir, "v0.4.0", FAKE_KC_CHECK_RC="3")
    assert result.returncode == 0, result.stderr
    assert "keycloak-move-db --yes" in log
    assert log.index(" pull") < log.index("keycloak-move-db") < log.index("up -d --remove-orphans")


def test_upgrade_does_not_move_keycloak_data_on_a_v04_instance(upgrade_workdir):
    result, log, _ = _run(upgrade_workdir, "v0.4.0")
    assert result.returncode == 0, result.stderr
    assert "keycloak-move-db" not in log


def test_upgrade_generates_the_role_passwords_a_pre_v04_env_lacks(upgrade_workdir):
    work, _ = upgrade_workdir
    (work / ".env").write_text(
        "GEOSTUDIO_VERSION=v0.2.0\nPG_PASSWORD=x\nPG_APP_PASSWORD=ChangezMoiApp0\nKC_DB_PASSWORD=keep-me\n"
    )
    result, log, env = _run(upgrade_workdir, "v0.4.0")
    assert result.returncode == 0, result.stderr
    values = dict(line.split("=", 1) for line in env if "=" in line)
    for var in (
        "PG_APP_PASSWORD",
        "PG_MIGRATOR_PASSWORD",
        "PG_CDC_PASSWORD",
        "PG_MONITOR_PASSWORD",
    ):
        assert len(values[var]) >= 32 and values[var].isalnum(), var
    assert values["KC_DB_PASSWORD"] == "keep-me"


@pytest.mark.parametrize(
    ("afrom", "gis_realm", "dropped"),
    [
        ("v0.2.0", "1", True),
        ("v0.4.0", "1", False),
        ("v0.2.0", "0", False),
        ("v0.2.0", "", False),  # sortie vide : jamais de DROP
        ("v0.2.0", "ERROR: boom", False),  # sortie non numérique : jamais de DROP
    ],
)
def test_upgrade_abandon_drops_the_keycloak_db_only_when_gis_still_has_the_realm(
    upgrade_workdir, afrom, gis_realm, dropped
):
    work, _ = upgrade_workdir
    (work / ".upgrade-in-progress").write_text(f"from={afrom}\ntarget=v0.5.0\nbackup=x\n")
    result, log, _ = _run(upgrade_workdir, "--abandon", FAKE_GIS_REALM=gis_realm)
    assert result.returncode == 0, result.stderr
    assert ("DROP DATABASE IF EXISTS keycloak" in log) is dropped
    if afrom.startswith("v0.2") and not dropped:
        assert "base 'keycloak' conservée" in result.stderr


def test_upgrade_hardens_the_realm_after_the_stack_is_up(upgrade_workdir):
    result, log, _ = _run(upgrade_workdir, "v0.4.0")
    assert result.returncode == 0, result.stderr
    for step in (
        "update realms/geostudio -s sslRequired=external",
        "create roles -r geostudio -s name=geostudio-admin",
        "update realms/geostudio -s browserFlow=geostudio browser",
        "clients/sync-client-id/default-client-scopes/kc-admin-api-id",
    ):
        assert step in log, step
    assert log.index("alembic current") < log.index("sslRequired=external")


def test_upgrade_requires_otp_by_role_and_puts_amr_in_tokens(upgrade_workdir):
    """S05/REV-419 : une instance existante reçoit le rôle geostudio-mfa-required, la condition
    OTP basculée dessus, la référence `otp` et le mappeur `amr` lus par le cœur."""
    result, log, _ = _run(upgrade_workdir, "v0.4.0")
    assert result.returncode == 0, result.stderr
    for step in (
        "-s otpPolicyLookAheadWindow=0",
        "create roles -r geostudio -s name=geostudio-mfa-required",
        "add-roles -r geostudio --rname geostudio-admin --rolename geostudio-mfa-required",
        "update authentication/config/cfg-id -r geostudio -f -",
        "create authentication/executions/otp-exec-id/config -r geostudio -f -",
        "create client-scopes/acr-scope-id/protocol-mappers/models -r geostudio -s name=amr",
    ):
        assert step in log, step


def test_upgrade_hardens_realm_clients_and_tokens(upgrade_workdir):
    """REV-421 : une instance existante reçoit rotation des refresh, sessions hors ligne bornées,
    ROPC coupé sur admin-cli et redirections exactes du shell (hôte lu dans .env)."""
    work, _ = upgrade_workdir
    with (work / ".env").open("a") as env:
        env.write("GEOSTUDIO_PUBLIC_HOST=geo.example\n")
    result, log, _ = _run(upgrade_workdir, "v0.4.0")
    assert result.returncode == 0, result.stderr
    for step in (
        "-s revokeRefreshToken=true -s refreshTokenMaxReuse=0",
        "-s offlineSessionMaxLifespanEnabled=true",
        "-s eventsEnabled=true -s eventsExpiration=7776000 -s adminEventsEnabled=true",
        "get clients -r geostudio -q clientId=admin-cli",
        '-s redirectUris=["https://geo.example/"]',
        "-s fullScopeAllowed=false",
    ):
        assert step in log, step
    # admin-cli : mise à jour dédiée, distincte de celle du shell (qui touche aussi fullScopeAllowed).
    assert any(
        line.endswith("-r geostudio -s directAccessGrantsEnabled=false")
        for line in log.splitlines()
    )


DCR_CLOSED = (
    '-s config."host-sending-registration-request-must-match"=["true"] '
    '-s config."client-uris-must-match"=["true"] -s config."trusted-hosts"=[]'
)


def test_upgrade_closes_anonymous_dcr_by_default(upgrade_workdir):
    """REV-415 : le DCR anonyme d'une instance existante est fermé (politique Trusted Hosts sans
    hôte, hôte émetteur exigé), et la politique est recréée si elle a été supprimée."""
    result, log, _ = _run(upgrade_workdir, "v0.4.0", FAKE_KC_DCR_POLICY_EXISTS="1")
    assert result.returncode == 0, result.stderr
    assert f"update components/dcr-policy-id -r geostudio {DCR_CLOSED}" in log
    result, log, _ = _run(upgrade_workdir, "v0.4.0")
    assert result.returncode == 0, result.stderr
    assert "create components -r geostudio -s name=Trusted Hosts -s providerId=trusted-hosts" in log
    assert f"-s subType=anonymous {DCR_CLOSED}" in log


def test_upgrade_opens_dcr_only_for_the_hosts_the_operator_lists(upgrade_workdir):
    work, _ = upgrade_workdir
    with (work / ".env").open("a") as env:
        env.write("KEYCLOAK_MCP_DCR_TRUSTED_HOSTS=claude.ai,localhost\n")
    result, log, _ = _run(upgrade_workdir, "v0.4.0", FAKE_KC_DCR_POLICY_EXISTS="1")
    assert result.returncode == 0, result.stderr
    assert (
        "update components/dcr-policy-id -r geostudio "
        '-s config."host-sending-registration-request-must-match"=["false"] '
        '-s config."client-uris-must-match"=["true"] '
        '-s config."trusted-hosts"=["claude.ai","localhost"]'
    ) in log


def test_upgrade_rejects_an_invalid_dcr_host(upgrade_workdir):
    work, _ = upgrade_workdir
    with (work / ".env").open("a") as env:
        env.write('KEYCLOAK_MCP_DCR_TRUSTED_HOSTS=claude.ai,"]evil\n')
    result, log, _ = _run(upgrade_workdir, "v0.4.0", FAKE_KC_DCR_POLICY_EXISTS="1")
    assert result.returncode == 1
    assert "hôte invalide" in result.stderr
    assert "components/dcr-policy-id" not in log


def test_upgrade_without_public_host_keeps_redirects_but_hardens_scopes(upgrade_workdir):
    result, log, _ = _run(upgrade_workdir, "v0.4.0")
    assert result.returncode == 0, result.stderr
    assert "redirectUris" not in log
    assert "-s fullScopeAllowed=false" in log
    assert "GEOSTUDIO_PUBLIC_HOST" in result.stderr


def test_upgrade_fails_and_keeps_the_marker_when_the_realm_hardening_fails(upgrade_workdir):
    work, _ = upgrade_workdir
    # Keycloak joignable avant la sauvegarde (kc_login), refus au durcissement du realm geostudio.
    result, _, _ = _run(upgrade_workdir, "v0.4.0", FAKE_KC_FAIL_ON="realms/geostudio")
    assert result.returncode == 1
    assert "Durcissement du realm Keycloak en échec" in result.stderr
    assert (work / ".upgrade-in-progress").exists()


@pytest.mark.parametrize(
    "failing_step",
    [
        "update realms/geostudio -s sslRequired",  # 1re étape de sync_realm_hardening
        "get authentication/flows -r",  # étape intermédiaire d'ensure_admin_mfa_flow
        "update clients/sync-client-id -r",  # rotation du secret du client de synchro
    ],
)
def test_upgrade_fails_when_an_intermediate_realm_step_fails(upgrade_workdir, failing_step):
    """Revue T10 I1 : dans un `if !`/`&&`, bash ignore `set -e` dans les fonctions ; une étape
    intermédiaire en échec doit quand même faire échouer la montée."""
    work, _ = upgrade_workdir
    result, _, _ = _run(upgrade_workdir, "v0.4.0", FAKE_KC_FAIL_ON=failing_step)
    assert result.returncode == 1, result.stdout
    assert "Realm Keycloak durci" not in result.stdout
    assert (work / ".upgrade-in-progress").exists()


def test_upgrade_tolerates_only_an_existing_admin_role(upgrade_workdir):
    ok, _, _ = _run(
        upgrade_workdir,
        "v0.4.0",
        FAKE_KC_FAIL_ON="create roles",
        FAKE_KC_FAIL_MSG="Role with name geostudio-admin already exists [Conflict]",
    )
    assert ok.returncode == 0, ok.stderr
    ko, _, _ = _run(upgrade_workdir, "v0.4.0", FAKE_KC_FAIL_ON="create roles")
    assert ko.returncode == 1


def test_upgrade_rerun_fails_on_a_half_created_admin_otp_flow(upgrade_workdir):
    """Re-revue T10-12 I1 : relance après un passage interrompu (sous-flux créé, condition non
    configurée) : rc 1, marqueur conservé, jamais « durci »."""
    work, _ = upgrade_workdir
    result, log, _ = _run(upgrade_workdir, "v0.4.0", FAKE_KC_OTP_INCOMPLETE="1")
    assert result.returncode == 1, result.stdout
    assert "Sous-flux OTP admin incomplet" in result.stderr
    assert "Realm Keycloak durci" not in result.stdout
    assert "browserFlow=geostudio browser" not in log
    assert (work / ".upgrade-in-progress").exists()


def test_upgrade_tolerates_only_an_already_granted_view_users_role(upgrade_workdir):
    ok, _, _ = _run(
        upgrade_workdir,
        "v0.4.0",
        FAKE_KC_FAIL_ON="--rolename view-users",
        FAKE_KC_FAIL_MSG="already exists [Conflict]",
    )
    assert ok.returncode == 0, ok.stderr
    ko, _, _ = _run(upgrade_workdir, "v0.4.0", FAKE_KC_FAIL_ON="--rolename view-users")
    assert ko.returncode == 1


def test_upgrade_does_not_tolerate_a_mere_conflict_on_the_admin_role(upgrade_workdir):
    """Re-revue T10-12 m1 : seul « already exists » est toléré."""
    ko, _, _ = _run(
        upgrade_workdir, "v0.4.0", FAKE_KC_FAIL_ON="create roles", FAKE_KC_FAIL_MSG="Duplicate key"
    )
    assert ko.returncode == 1


def test_upgrade_grants_the_admin_otp_role_to_core_admin_subs(upgrade_workdir):
    """Revue T10 m4 : sans le rôle, l'OTP admin reste inerte sur une instance montée."""
    work, _ = upgrade_workdir
    with (work / ".env").open("a") as env:
        env.write("CORE_ADMIN_SUBS=sub-a, sub-b\n")
    result, log, _ = _run(upgrade_workdir, "v0.4.0", FAKE_KC_FAIL_ON="--uid sub-b")
    assert result.returncode == 0, result.stderr
    assert "add-roles -r geostudio --uid sub-a --rolename geostudio-admin" in log
    assert "Rôle geostudio-admin non attribué à sub-b" in result.stderr


def test_upgrade_creates_the_automation_client_before_the_backup(upgrade_workdir):
    """S02 : instance d'avant S02, le client geostudio-automation n'existe pas encore. La sauvegarde
    passe par lui (client_credentials) : il doit être créé avant elle, sinon toute montée échoue."""
    work, _ = upgrade_workdir
    (work.parent / "bin.log.kc-automation-client").unlink(missing_ok=True)
    result, log, _ = _run(upgrade_workdir, "v0.4.0", FAKE_KC_NO_AUTOMATION_CLIENT="1")
    assert result.returncode == 0, result.stderr
    assert log.index("clients/sync-client-id -r master -f -") < log.index("backup.sh backup")


def test_upgrade_stops_before_the_backup_when_keycloak_login_fails(upgrade_workdir):
    work, _ = upgrade_workdir
    result, log, env = _run(upgrade_workdir, "v0.4.0", FAKE_KC_RC="1")
    assert result.returncode == 1 and "Connexion Keycloak" in result.stderr
    assert "backup.sh" not in log and "GEOSTUDIO_VERSION=v0.2.0" in env
    assert not (work / ".upgrade-in-progress").exists()
