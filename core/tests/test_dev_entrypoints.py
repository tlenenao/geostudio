# SPDX-License-Identifier: Apache-2.0
"""QDC-12 : points d'entrée uniques du contributeur, vérifiés sans rien lancer."""

import json
import pathlib
import subprocess

REPO = pathlib.Path(__file__).resolve().parents[2]


def _dry(target: str, *args: str) -> str:
    r = subprocess.run(["make", "-n", target, *args], cwd=REPO, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout


def _changed(files: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(REPO / "scripts/dev/test-changed.sh"), "--dry-run", "--files", files],
        cwd=REPO,
        capture_output=True,
        text=True,
    )


def test_make_targets_exist():
    for target in ("setup", "test-db", "test", "test-shell", "lint", "docs", "stack"):
        _dry(target)
    assert "tests/test_items" in _dry("test-core", "MOD=items")


def test_test_core_requires_a_real_database():
    # sans CORE_REQUIRE_DB les ~185 tests postgis sauteraient en silence
    out = _dry("test-core", "MOD=items")
    assert "CORE_REQUIRE_DB=1" in out and "CORE_TEST_DATABASE_URL=" in out


def test_changed_files_map_to_their_tests():
    out = _changed(
        "core/app/items/routes.py core/tests/test_sharing_routes.py shell/src/ui/kit/Button.tsx"
    )
    assert out.returncode == 0, out.stderr
    assert "tests/test_items" in out.stdout and "tests/test_sharing_routes.py" in out.stdout
    assert "vitest related --run src/ui/kit/Button.tsx" in out.stdout


def test_nothing_changed_is_a_noop():
    out = _changed("README.md")
    assert out.returncode == 0 and "Aucun test" in out.stdout


def test_devcontainer_runs_make_dev_and_pins_image():
    cfg = json.loads((REPO / ".devcontainer/devcontainer.json").read_text())
    assert "make dev" in cfg["postCreateCommand"]
    assert "@sha256:" in cfg["image"]
    # shell (publié "8300:8300" ; traefik ne sert que websecure + Host(DOMAIN)), cœur,
    # Keycloak, base de test
    assert {8300, 8200, 8180, 5433} <= set(cfg["forwardPorts"])
    assert 80 not in cfg["forwardPorts"]


def test_make_dev_is_one_command_for_deps_test_db_and_healthy_stack():
    # M06/V12 : une seule commande, de zéro à une stack saine + base de test prête
    out = _dry("dev")
    order = ["npm ci", "uv sync", "gs-test-db", "bootstrap-env.sh", "docker compose up -d --wait"]
    positions = [out.find(step) for step in order]
    assert -1 not in positions, out
    assert positions == sorted(positions), out
    assert "--wait-timeout" in out  # sinon --wait attend sans fin un service jamais sain
    assert "Shell : http://localhost:8300" in out  # port publié du shell, pas traefik:80


def test_stack_bootstraps_env_instead_of_failing_without_it():
    assert "bootstrap-env.sh" in _dry("stack")


def test_cold_start_job_runs_make_dev_within_30_minutes():
    wf = (REPO / ".github/workflows/contributor-cold-start.yml").read_text()
    assert "run: make dev" in wf and "make test-core MOD=items" in wf
    assert "1800" in wf  # budget total mesuré, pas seulement le timeout du job


def test_missing_base_fails_loudly():
    r = subprocess.run(
        ["bash", str(REPO / "scripts/dev/test-changed.sh"), "no-such-base-zzz"],
        cwd=REPO,
        capture_output=True,
        text=True,
    )
    assert r.returncode != 0 and "introuvable" in r.stderr


def test_test_core_unknown_module_fails_instead_of_running_everything():
    r = subprocess.run(["make", "test-core", "MOD=zzz"], cwd=REPO, capture_output=True, text=True)
    assert r.returncode != 0 and "aucun" in r.stderr and "pytest" not in r.stdout


def test_test_db_probes_tcp_not_unix_socket():
    mk = (REPO / "Makefile").read_text()
    assert "pg_isready -h 127.0.0.1" in mk and "docker container rm gs-test-db" in mk


def test_dco_exempt_bots_are_exactly_the_known_two():
    wf = (REPO / ".github/workflows/dco.yml").read_text()
    assert '["dependabot[bot]","github-actions[bot]"]' in wf


def test_lint_runs_mypy_ratchet():
    assert "mypy_ratchet.py" in _dry("lint")


def test_makefile_does_not_shadow_the_app_core_env_variable():
    # une variable Make homonyme serait réexportée aux recettes si CORE_ENV est dans l'environnement
    assert "CORE_ENV" not in (REPO / "Makefile").read_text()
