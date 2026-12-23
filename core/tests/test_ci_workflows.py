# SPDX-License-Identifier: Apache-2.0
"""Hygiène et chemins réels de la CI (V4, REV-400, gel desktop-etl)."""

import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
WF = REPO / ".github/workflows"


def _load(name: str) -> dict:
    return yaml.safe_load((REPO / ".github/workflows" / name).read_text())


def _on(wf: dict) -> dict:
    # PyYAML (YAML 1.1) lit la clé `on` comme le booléen True.
    return wf.get("on", wf.get(True))


def test_cold_install_script_enforces_the_v4_gate():
    script = (REPO / "scripts/ci/cold-install.sh").read_text()
    for needle in (
        "INSTALL_INGRESS=proxy",
        "COLD_INSTALL_BUDGET_S:-900",
        ":local",
        "@sha256:",
        "cold-install.spec.ts",
        "v1/provisioning/folder/cold-install/rule-groups/probe",
        "until curl -fsk -o /dev/null https://${HOST}/",
        "set-password",
    ):
        assert needle in script, needle
    # R07 : Grafana 13 n'accepte aucun POST d'alerte sur son Alertmanager interne (la route
    # /alertmanager/grafana/api/v2/alerts n'existe qu'en GET : 400 « bad request data »).
    assert "api/v2/alerts" not in script
    assert "docker compose build" not in script and " --build" not in script


def test_alert_sink_records_every_post(tmp_path):
    out = tmp_path / "alerts.jsonl"
    proc = subprocess.Popen(
        [sys.executable, str(REPO / "scripts/ci/alert-sink.py"), str(out), "18765"]
    )
    try:
        for _ in range(50):
            try:
                req = urllib.request.Request(
                    "http://127.0.0.1:18765/alert",
                    data=b'{"status":"firing"}',
                    headers={"Content-Type": "application/json"},
                )
                assert urllib.request.urlopen(req, timeout=1).status == 200
                break
            except OSError:
                time.sleep(0.1)
        assert '"status": "firing"' in out.read_text()
    finally:
        proc.terminate()


def test_cold_install_workflow_runs_weekly_after_releases_and_on_demand():
    wf = _load("cold-install.yml")
    on = _on(wf)
    assert "schedule" in on and "workflow_dispatch" in on
    assert on["release"]["types"] == ["published"]
    assert {"cold-install", "try-five-minutes"} <= set(wf["jobs"])
    runs = " ".join(s.get("run", "") for j in wf["jobs"].values() for s in j["steps"])
    assert "scripts/ci/cold-install.sh" in runs and "scripts/ci/try-five-minutes.sh" in runs
    # Un échec (planifié ou non) est rendu visible par une issue dédiée, comme le drill.
    for job in wf["jobs"].values():
        assert job["permissions"].get("issues") == "write"
        notify = [s for s in job["steps"] if "notify-drill-failure.sh" in s.get("run", "")]
        assert notify and notify[0]["if"] == "failure()"
        assert notify[0]["env"]["NOTIFY_LABEL"] == "cold-install"


def test_try_five_minutes_never_builds():
    script = (REPO / "scripts/ci/try-five-minutes.sh").read_text()
    assert "bootstrap-env.sh" in script and "up -d --wait" in script
    assert "build" not in script.replace("docker-compose.build.yml", "")


def test_try_five_minutes_refuses_a_missing_checkout(tmp_path):
    script = str(REPO / "scripts/ci/try-five-minutes.sh")
    r = subprocess.run(["bash", script], capture_output=True, text=True)
    assert r.returncode == 2 and "usage" in r.stderr
    r = subprocess.run(["bash", script, str(tmp_path / "absent")], capture_output=True, text=True)
    assert r.returncode != 0 and "bootstrap" not in r.stdout


def test_ci_checks_never_pipe_into_grep_q():
    # Sous pipefail, `cmd | grep -q` est faux si cmd prend SIGPIPE quand grep -q sort tôt :
    # le contrôle passerait à tort. Capturer la sortie avant de tester.
    for name in ("cold-install.sh", "try-five-minutes.sh"):
        script = (REPO / "scripts/ci" / name).read_text()
        assert "| grep -q" not in script and "| grep -vq" not in script, name


# Une PR de fork nommée « dev » n'est pas la PR dev → main : elle rejoue la CI complète.
DEV_PR = (
    "github.event_name == 'pull_request' && github.head_ref == 'dev'"
    " && github.event.pull_request.head.repo.full_name == github.repository"
)
SKIP_ON_DEV_PR = f"!({DEV_PR})"
LIGHT_JOBS = {"commitlint", "dev-push-verdict", "release-freeze"}


def test_ci_keeps_push_on_dev_and_skips_the_duplicate_dev_pr_run():
    """REV-400 : push sur dev conservé (seul CI automatique de dev) ; la PR dev → main ne
    rejoue pas les jobs lourds, elle reprend le verdict du run push du même SHA."""
    wf = _load("ci.yml")
    assert _on(wf)["push"]["branches"] == ["main", "dev"]
    for name, job in wf["jobs"].items():
        if name in LIGHT_JOBS:
            continue
        assert SKIP_ON_DEV_PR in str(job.get("if", "")), name
    verdict = wf["jobs"]["dev-push-verdict"]
    assert verdict["if"] == DEV_PR
    assert verdict["permissions"] == {"actions": "read"}
    run = " ".join(s.get("run", "") for s in verdict["steps"])
    assert "|| line=" in run  # gh transitoire : nouvel essai au lieu d'un échec sous -e
    assert "--event push" in run and "github.event.pull_request.head.sha" in str(verdict)


# Gardes de sécurité : leur verdict doit rester visible sur la PR dev → main (rien ne
# reprend celui du run push) et CodeQL y compare ses alertes à la base main.
SECURITY_GATES = ("gitleaks.yml", "codeql.yml")


def test_no_workflow_reruns_on_the_dev_pr_what_push_on_dev_already_ran():
    """R04 (REV-400) : tout workflow déclenché à la fois par `push` sur dev et par
    `pull_request` saute ses jobs sur la PR dev → main (même SHA, déjà jugé au push)."""
    for path in sorted(WF.glob("*.yml")):
        if path.name == "ci.yml" or path.name in SECURITY_GATES:
            continue  # ci.yml : verdict repris par dev-push-verdict ; gardes : test suivant
        wf = _load(path.name)
        on = _on(wf)
        if "pull_request" not in on or "dev" not in ((on.get("push") or {}).get("branches") or []):
            continue
        for name, job in wf["jobs"].items():
            assert SKIP_ON_DEV_PR in str(job.get("if", "")), f"{path.name}:{name}"


def test_security_gates_still_run_on_the_dev_pr():
    """Revue R04 : gitleaks et CodeQL ne sont pas dédoublonnés sur la PR dev → main."""
    for name in SECURITY_GATES:
        wf = _load(name)
        assert "pull_request" in _on(wf), name
        for job_name, job in wf["jobs"].items():
            assert "head_ref" not in str(job.get("if", "")), f"{name}:{job_name}"


def test_desktop_etl_is_frozen_to_manual_runs():
    assert not (WF / "desktop-etl-spike.yml").exists()
    assert not (REPO / "core/scripts/pipeline_sidecar_spike.py").exists()
    for name in ("desktop-etl-sidecar-freeze.yml", "desktop-etl-webdriver.yml"):
        assert set(_on(_load(name))) == {"workflow_dispatch"}, name
    for rel in (
        "core/scripts/pipeline_sidecar.py",
        "core/scripts/pipeline_sidecar.pyinstaller-args.txt",
    ):
        assert "pipeline_sidecar_spike" not in (REPO / rel).read_text(), rel


def test_release_dispatches_cold_install_explicitly():
    """Une Release créée avec GITHUB_TOKEN ne déclenche aucun workflow (`release: published`
    reste muet) : release.yml lance cold-install.yml par workflow_dispatch (revue T17, I1)."""
    rel = _load("release.yml")["jobs"]["github-release"]
    assert rel["permissions"]["actions"] == "write"
    assert rel["permissions"]["contents"] == "write"
    names = [s.get("name", "") for s in rel["steps"]]
    runs = [s.get("run", "") for s in rel["steps"]]
    i = next(k for k, r in enumerate(runs) if "gh workflow run cold-install.yml" in r)
    assert i > next(k for k, r in enumerate(runs) if "gh release create" in r), names
    assert '-f tag="$GITHUB_REF_NAME"' in runs[i]
    assert "tag" in _on(_load("cold-install.yml"))["workflow_dispatch"]["inputs"]


def test_cold_install_jobs_have_distinct_issue_titles_and_bounded_wait():
    jobs = _load("cold-install.yml")["jobs"]
    titles = {
        s["env"]["NOTIFY_TITLE"]
        for j in jobs.values()
        for s in j["steps"]
        if "notify-drill-failure.sh" in s.get("run", "")
    }
    assert len(titles) == len(jobs) == 2
    script = (REPO / "scripts/ci/try-five-minutes.sh").read_text()
    assert "--wait-timeout" in script


def test_ogc_conformance_job_runs_the_script_with_ows_on():
    wf = _load("ci.yml")
    job = wf["jobs"]["ogc-conformance"]
    assert "stac-conformance" not in wf["jobs"]
    assert job["env"]["CORE_OWS_ENABLED"] == "true" and job["env"]["CORE_OWS_WMS_ENABLED"] == "true"
    runs = " ".join(s.get("run", "") for s in job["steps"])
    assert "scripts/ci/ogc-conformance.sh" in runs
    assert not any(s.get("continue-on-error") for s in job["steps"])


def test_tiles_bench_runs_weekly_with_the_p4_gate():
    wf = _load("tiles-bench.yml")
    on = _on(wf)
    assert "schedule" in on and "workflow_dispatch" in on
    assert "pull_request_target" not in on
    job = wf["jobs"]["bench"]
    assert job["timeout-minutes"] and wf["permissions"] == {}
    runs = " ".join(s.get("run", "") for s in job["steps"])
    assert "scripts/measure_tiles.py" in runs and "--gate" in runs
    assert "${{" not in runs  # entrées libres jamais réinjectées dans un run:


def test_contributor_cold_start_pulls_through_the_mirror_without_token():
    """R08 : `make test-db` construit deploy/postgis (base Docker Hub) ; un pull anonyme
    depuis un runner partagé finit en 429. Miroir sans jeton : `make` enveloppe npm/uv,
    invisibles pour la garde #298 (test_supply_chain_guards), donc aucune session à fermer."""
    steps = _load("contributor-cold-start.yml")["jobs"]["cold-start"]["steps"]
    uses = [str(s.get("uses", "")) for s in steps]
    mirror = uses.index("./.github/actions/docker-mirror")
    test_db = next(i for i, s in enumerate(steps) if "make test-db" in s.get("run", ""))
    assert mirror < test_db
    assert not (steps[mirror].get("with") or {}).get("dockerhub-token")


def test_try_five_minutes_pulls_like_a_blank_machine():
    """O01 (#272) : une machine vierge n'a pas de compte Docker Hub ; « Essayer » mesuré avec
    un login authentifié cacherait un quota anonyme insuffisant. Miroir public seul."""
    steps = _load("cold-install.yml")["jobs"]["try-five-minutes"]["steps"]
    mirror = next(s for s in steps if s.get("uses") == "./.github/actions/docker-mirror")
    assert not (mirror.get("with") or {}).get("dockerhub-token")
    assert "secrets." not in str(steps)


def test_release_freeze_job_checks_the_floor_range():
    job = _load("ci.yml")["jobs"]["release-freeze"]
    steps = job["steps"]
    checkout = next(s for s in steps if str(s.get("uses", "")).startswith("actions/checkout@"))
    assert checkout["with"]["fetch-depth"] == 0
    run = " ".join(s.get("run", "") for s in steps)
    assert "scripts/release/check_freeze.py" in run
    assert "if" not in job  # la PR dev -> main est jugée comme les pushs
    assert "event.before" not in str(job)  # plage = plancher..HEAD, jamais event.before


def _resolve_tag(tmp_path, tags, published, arg=None):
    """#313 : install-tag.sh dans un dépôt jetable, `docker manifest inspect` simulé."""
    repo = tmp_path / "repo"
    repo.mkdir()
    git = ["git", "-C", str(repo), "-c", "user.email=t@t", "-c", "user.name=t"]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "x"], check=True)
    for t in tags:
        subprocess.run([*git, "tag", t], check=True)
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    fake = bin_ / "docker"
    ok = " ".join(f"ghcr.io/tlenenao/geostudio-core:{t}" for t in published)
    fake.write_text(f'#!/bin/sh\nfor i in {ok}; do [ "$3" = "$i" ] && exit 0; done\nexit 1\n')
    fake.chmod(0o755)
    env = {"PATH": f"{bin_}:/usr/bin:/bin", "HOME": str(tmp_path)}
    cmd = ["bash", str(REPO / "scripts/ci/install-tag.sh"), *([arg] if arg is not None else [])]
    return subprocess.run(cmd, cwd=repo, env=env, capture_output=True, text=True)


def test_install_tag_skips_unpublished_latest_tag_on_schedule(tmp_path):
    # Run planifié : v0.6.0 tagué mais jamais publié (#313) → dernière stable publiée.
    r = _resolve_tag(tmp_path, ["v0.5.0", "v0.6.0", "v0.7.0-rc1"], ["v0.5.0"])
    assert r.returncode == 0 and r.stdout.strip() == "v0.5.0", r
    assert "v0.6.0" in r.stderr  # le saut est dit, pas silencieux


def test_install_tag_prints_nothing_when_no_tag_is_published(tmp_path):
    r = _resolve_tag(tmp_path, ["v0.6.0"], [])
    assert r.returncode == 0 and r.stdout == "" and "rien à mesurer" in r.stderr, r


def test_install_tag_keeps_an_explicit_tag_even_unpublished(tmp_path):
    # Tag explicite (release publiée, dispatch) : l'absence d'images doit échouer plus loin.
    r = _resolve_tag(tmp_path, ["v0.6.0"], [], arg="v0.6.0")
    assert r.returncode == 0 and r.stdout.strip() == "v0.6.0", r


def test_cold_install_jobs_resolve_the_tag_through_install_tag():
    for name, job in _load("cold-install.yml")["jobs"].items():
        runs = " ".join(s.get("run", "") for s in job["steps"])
        assert "scripts/ci/install-tag.sh" in runs, name
        assert "git tag --list" not in runs, name


def test_upgrade_test_from_edge_resolves_n_minus_1_through_install_tag():
    # #273 : après chaque `edge`, N-1 = dernier tag stable ; v0.6.0 tagué sans images
    # faisait échouer `docker run …-backup:v0.6.0` (exit 125) avant toute montée.
    steps = _load("upgrade-test.yml")["jobs"]["upgrade"]["steps"]
    params = next(s for s in steps if s.get("id") == "p")["run"]
    assert "scripts/ci/install-tag.sh" in params
    assert "git tag --list" not in params
    upgrade = next(s for s in steps if "upgrade-test.sh" in s.get("run", ""))
    assert upgrade.get("if") == "steps.p.outputs.from != ''"


def test_upgrade_test_matrix_legs_do_not_share_a_concurrency_group():
    # REV-407/409 (R07) : sous workflow_call, github.run_id est celui de release.yml, commun
    # aux jambes de la matrice `from` ; sans inputs.from, elles se sérialisaient.
    group = _load("upgrade-test.yml")["concurrency"]["group"]
    assert "inputs.from" in group


def test_hidden_upload_roots_include_hidden_files():
    # #271 : upload-artifact (@actions/glob) écarte toute racine dont le nom commence par « . »
    # si include-hidden-files est faux — « No files were found » sur runner (ci.yml
    # ogc-conformance, run 51114852354), artefact jamais publié.
    offenders = []
    for path in sorted(WF.glob("*.yml")):
        for job in (yaml.safe_load(path.read_text()).get("jobs") or {}).values():
            for step in job.get("steps") or []:
                if "actions/upload-artifact" not in str(step.get("uses", "")):
                    continue
                w = step.get("with") or {}
                roots = [p.strip().rstrip("/") for p in str(w.get("path", "")).splitlines()]
                hidden = any(r.rsplit("/", 1)[-1].startswith(".") for r in roots if r)
                if hidden and w.get("include-hidden-files") is not True:
                    offenders.append(f"{path.name}:{w.get('name')}")
    assert not offenders, offenders


def test_workflow_audit_job_runs_actionlint_and_zizmor():
    """#276 : actionlint n'était qu'un hook pre-commit (contournable : CI muette sur un
    workflow cassé) ; zizmor ajoute l'audit sécurité (injection, cache, déclencheurs)."""
    import re

    job = _load("ci.yml")["jobs"]["workflow-audit"]
    assert SKIP_ON_DEV_PR in str(job.get("if", ""))
    run = " ".join(s.get("run", "") for s in job["steps"])
    hooks = yaml.safe_load((REPO / ".pre-commit-config.yaml").read_text())["repos"]
    image = next(h["entry"] for r in hooks for h in r["hooks"] if h["id"] == "actionlint")
    assert f"{image} " in run, "même image actionlint qu'en pre-commit"
    assert re.search(r"uvx zizmor==\d+\.\d+\.\d+ --offline --min-severity medium \.github/", run)
    assert (REPO / ".github/zizmor.yml").is_file()


def test_e2e_flaky_replays_nightly_and_proposes_quarantine():
    # T05 (V10) : rejeu nocturne de l'E2E mock en --repeat-each, instables proposés en
    # quarantaine (jamais écrits dans e2e/quarantine.json), échec notifié par issue.
    wf = _load("e2e-flaky.yml")
    on = _on(wf)
    assert "schedule" in on and "workflow_dispatch" in on
    assert wf["permissions"] == {}
    steps = wf["jobs"]["replay"]["steps"]
    runs = " ".join(s.get("run", "") for s in steps)
    assert "--repeat-each=" in runs and "--reporter=json" in runs
    assert "scripts/detect-flaky-e2e.mjs" in runs
    assert "${{" not in runs
    # Le code de sortie du script (1 = instables, exception = rapport cassé) doit survivre au
    # `| tee` : sans `shell: bash` (-eo pipefail), le défaut `bash -e` garde celui de tee.
    detect = next(s for s in steps if "detect-flaky-e2e.mjs" in s.get("run", ""))
    assert detect.get("shell") == "bash" or "pipefail" in detect["run"]
    notify = wf["jobs"]["notify"]
    assert "schedule" in notify["if"] and notify["permissions"]["issues"] == "write"
    assert "notify-drill-failure.sh" in " ".join(s.get("run", "") for s in notify["steps"])


def test_chaos_runs_weekly_on_published_images_and_reports_failures():
    """T07 : les tests de chaos (scripts/replay/chaos.sh) tournent chaque semaine et sur
    demande, sans entrée libre réinjectée dans un run:, et un échec ouvre/commente une issue."""
    wf = _load("chaos.yml")
    on = _on(wf)
    assert "schedule" in on and "workflow_dispatch" in on
    assert "pull_request_target" not in on and wf["permissions"] == {}
    job = wf["jobs"]["chaos"]
    assert job["timeout-minutes"] <= 60
    runs = " ".join(s.get("run", "") for s in job["steps"])
    assert "scripts/replay/chaos.sh" in runs and "notify-drill-failure.sh" in runs
    assert "${{" not in runs
    notify = next(s for s in job["steps"] if "notify-drill-failure.sh" in s.get("run", ""))
    assert notify["if"] == "failure()" and notify["env"]["NOTIFY_LABEL"] == "chaos"


def test_ci_caches_npm_and_uv():
    """M07 (#276) : setup-node ne met npm en cache que si on le lui demande (pas de
    `packageManager` dans shell/package.json) ; setup-uv le fait seul (`enable-cache: auto`)
    tant qu'on ne l'éteint pas."""
    for name, job in _load("ci.yml")["jobs"].items():
        for step in job.get("steps", []):
            uses = step.get("uses", "")
            if uses.startswith("actions/setup-node@"):
                assert step["with"].get("cache") == "npm", name
                assert step["with"].get("cache-dependency-path") == "shell/package-lock.json"
            if uses.startswith("astral-sh/setup-uv@"):
                assert (step.get("with") or {}).get("enable-cache") in (None, "auto", True), name


def test_shell_check_aggregates_unit_and_e2e_jobs():
    """M07 (#276) : unitaires et E2E en parallèle ; `shell` (check requis) reste le verdict et
    ne passe que si les deux sont verts, jamais « skipped »."""
    jobs = _load("ci.yml")["jobs"]
    shell = jobs["shell"]
    assert shell["needs"] == ["shell-unit", "shell-e2e"]
    assert shell["if"].startswith("${{ always() && ")
    run = " ".join(s.get("run", "") for s in shell["steps"])
    for dep in shell["needs"]:
        assert f'[ "${{{{ needs.{dep}.result }}}}" = "success" ]' in run
    unit = " ".join(s.get("run", "") for s in jobs["shell-unit"]["steps"])
    e2e = " ".join(s.get("run", "") for s in jobs["shell-e2e"]["steps"])
    assert "npm run test -- --coverage" in unit and "check-bundle-size" in unit
    assert "npm run e2e" in e2e and "npm run e2e" not in unit


def test_main_protection_enforces_admins_and_only_requires_produced_checks():
    """R03 (REV-406/408) : la protection versionnée de `main` s'applique aussi
    au propriétaire, exige une PR, accepte le commit de fusion, et chaque
    check requis est un job de `ci.yml` (un check jamais produit bloquerait
    toute fusion, administrateur compris)."""
    import json

    spec = json.loads((REPO / ".github/branch-protection/main.json").read_text())
    assert spec["enforce_admins"] is True
    assert spec["required_pull_request_reviews"] is not None
    assert spec.get("required_linear_history", False) is False
    assert spec["allow_force_pushes"] is False and spec["allow_deletions"] is False
    contexts = spec["required_status_checks"]["contexts"]
    jobs = _load("ci.yml")["jobs"]
    assert set(contexts) <= set(jobs), set(contexts) - set(jobs)
    # Jobs lourds sautés sur la PR dev → main : le verdict y passe par ce job.
    assert "dev-push-verdict" in contexts
