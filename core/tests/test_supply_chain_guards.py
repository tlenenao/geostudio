# SPDX-License-Identifier: Apache-2.0
"""Gardes supply-chain du dépôt (audit 2026-12 : #296, #298, #301, #302).

Comme `test_deployability.py`, ces tests lisent le dépôt, pas `app/`. Chaque
règle est une fonction pure sur du texte/YAML, falsifiée par un test jumeau
qui lui injecte le défaut visé."""

import pathlib
import re

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
MIRROR = ROOT / ".github" / "actions" / "docker-mirror" / "action.yml"

# (workflow, job) dont le checkout GARDE le jeton : ils écrivent/lisent via git.
KEEP_CREDENTIALS = {
    # `mike deploy` pousse sur gh-pages.
    ("docs.yml", "publish"): "git push de la branche gh-pages par mike",
    # `git fetch origin main` authentifié (ancêtre de main).
    ("release.yml", "verify-tag"): "git fetch origin main",
    # gsllm : seul `git push origin automation/state` (gardé par gsllm_tick_violations).
    ("gsllm-tick.yml", "persist"): "git push de la branche orpheline automation/state",
}


def _load(path: pathlib.Path) -> dict:
    return yaml.safe_load(path.read_text())


def missing_toplevel_permissions(wf: dict) -> bool:
    """Pas de `permissions:` de haut niveau ET au moins un job sans permissions propres.

    Un workflow dont CHAQUE job déclare ses permissions n'a pas de défaut implicite à
    borner."""
    if "permissions" in wf:
        return False
    return not all("permissions" in j for j in wf.get("jobs", {}).values())


def checkouts_keeping_credentials(wf: dict) -> list[str]:
    """Jobs dont un `actions/checkout` n'a pas `persist-credentials: false`."""
    bad = []
    for job_id, job in wf.get("jobs", {}).items():
        for step in job.get("steps", []) or []:
            if str(step.get("uses", "")).startswith("actions/checkout@"):
                if (step.get("with") or {}).get("persist-credentials") is not False:
                    bad.append(job_id)
    return bad


def mirror_leaves_login_active(action_text: str) -> bool:
    """Vrai si `docker login` n'est pas isolé dans un DOCKER_CONFIG temporaire."""
    for line in action_text.splitlines():
        if "docker login" in line and 'DOCKER_CONFIG="$cfg"' not in line:
            return True
    return "mktemp -d" not in action_text or "GITHUB_ENV" not in action_text


def test_every_workflow_declares_toplevel_permissions():
    missing = [p.name for p in WORKFLOWS if missing_toplevel_permissions(_load(p))]
    assert missing == [], f"workflows sans `permissions:` de haut niveau (#296) : {missing}"


def test_toplevel_permissions_rule_detects_absence():
    assert missing_toplevel_permissions({"jobs": {"a": {}}})
    assert missing_toplevel_permissions({"jobs": {"a": {"permissions": {}}, "b": {}}})
    assert not missing_toplevel_permissions({"permissions": {}, "jobs": {}})
    assert not missing_toplevel_permissions({"jobs": {"a": {"permissions": {}}}})


def test_every_checkout_drops_credentials_except_justified_whitelist():
    offenders = []
    for p in WORKFLOWS:
        for job in checkouts_keeping_credentials(_load(p)):
            if (p.name, job) not in KEEP_CREDENTIALS:
                offenders.append(f"{p.name}:{job}")
    assert offenders == [], f"checkout sans `persist-credentials: false` (#296) : {offenders}"


def test_credentials_whitelist_has_no_stale_entry():
    for (name, job), why in KEEP_CREDENTIALS.items():
        wf = _load(ROOT / ".github" / "workflows" / name)
        assert job in checkouts_keeping_credentials(wf), f"{name}:{job} ({why}) n'en a plus besoin"


def test_checkout_rule_detects_default_and_explicit_true():
    step = {"uses": "actions/checkout@abc"}
    for with_ in (None, {}, {"persist-credentials": True}):
        s = {**step, "with": with_} if with_ is not None else step
        wf = {"jobs": {"j": {"steps": [s]}}}
        assert checkouts_keeping_credentials(wf) == ["j"]
    wf = {"jobs": {"j": {"steps": [{**step, "with": {"persist-credentials": False}}]}}}
    assert checkouts_keeping_credentials(wf) == []


def test_docker_mirror_never_leaves_a_login_in_the_default_config():
    assert not mirror_leaves_login_active(MIRROR.read_text())


def test_docker_mirror_rule_detects_plain_login():
    assert mirror_leaves_login_active('echo "$T" | docker login -u u --password-stdin')


def test_docker_mirror_logout_action_closes_the_session_and_ci_uses_it():
    logout = (MIRROR.parent / "logout" / "action.yml").read_text()
    assert "docker logout" in logout and "rm -rf" in logout
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text()
    # Chaque job de ci.yml qui ouvre une session la ferme avant le code tiers.
    for job_id, job in _load(ROOT / ".github" / "workflows" / "ci.yml")["jobs"].items():
        uses = [str(s.get("uses", "")) for s in job.get("steps", []) or []]
        if "./.github/actions/docker-mirror" in uses:
            assert "./.github/actions/docker-mirror/logout" in uses, job_id
    assert re.search(r"docker-mirror/logout", ci)


# --- #301 : installation Python avec hashes dans les images -------------------------------

DOCKERFILES = sorted(
    p
    for p in ROOT.rglob("Dockerfile*")
    if not {"node_modules", ".venv", "docs"} & set(p.relative_to(ROOT).parts)
)


def hash_violations(text: str) -> list[str]:
    """`--no-hashes`, `uv pip install` sans `--require-hashes`, `pip install uv` nu."""
    text = "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("#"))
    flat = re.sub(r"\\\n", " ", text)
    out = []
    if "--no-hashes" in flat:
        out.append("--no-hashes")
    for m in re.finditer(r"uv pip install[^\n&;|]*", flat):
        if "--require-hashes" not in m.group(0) and " -r " in m.group(0):
            out.append(m.group(0).strip())
    if re.search(r"(?<!uv )pip install\b[^\n]*\buv(==|\s|$)", flat):
        out.append("pip install uv")
    return out


def test_python_images_install_with_hashes():
    bad = {
        str(p.relative_to(ROOT)): v for p in DOCKERFILES if (v := hash_violations(p.read_text()))
    }
    assert bad == {}, f"installation Python sans hashes (#301) : {bad}"
    # La règle ne doit pas être vide de sens : les deux images du lock l'appliquent.
    for rel in ("core/Dockerfile", "deploy/export-worker/Dockerfile"):
        assert "--require-hashes" in (ROOT / rel).read_text(), rel


def test_hash_rule_detects_each_defect():
    assert hash_violations("RUN uv export --no-hashes -o r.txt")
    assert hash_violations("RUN uv pip install --system -r /tmp/r.txt")
    assert hash_violations("RUN pip install --no-cache-dir uv==0.11.21")
    assert not hash_violations("RUN uv pip install --system --require-hashes -r /tmp/r.txt")
    assert not hash_violations("COPY --from=uv /uv /usr/local/bin/uv")


# --- #302 : extensions DuckDB natives ----------------------------------------------------

LOCK = ROOT / "core" / "duckdb-extensions.lock.json"
EXT_DOCKERFILES = ("core/Dockerfile", "deploy/export-worker/Dockerfile")
INSTALL_RE = re.compile(r"INSTALL\s+(\w+)(\s+FROM\s+community)?")


def installed_in_dockerfile(text: str) -> set[str]:
    return {m.group(1) for m in INSTALL_RE.finditer(text) if "execute('" in text[: m.end() + 3]}


def runtime_install_sites(root: pathlib.Path) -> list[str]:
    """Tout `INSTALL <ext>` dans le code applicatif (app/)."""
    return [
        f"{p.relative_to(root)}:{n}"
        for p in sorted(root.rglob("*.py"))
        for n, line in enumerate(p.read_text().splitlines(), 1)
        if re.search(r"\bINSTALL\s+\w+", line) and not line.lstrip().startswith(("#", '"""'))
    ]


def test_app_never_installs_duckdb_extensions_at_runtime():
    sites = runtime_install_sites(ROOT / "core" / "app")
    assert sites == [], f"INSTALL DuckDB à l'exécution (#302) : {sites}"


def test_runtime_install_rule_detects_a_planted_install(tmp_path):
    (tmp_path / "x.py").write_text('conn.execute("INSTALL spatial; LOAD spatial;")\n')
    assert runtime_install_sites(tmp_path) == ["x.py:1"]


def test_dockerfiles_install_the_extensions_listed_in_the_manifest_and_verify_them():
    import json

    manifest = set(json.loads(LOCK.read_text())["extensions"])
    for rel in EXT_DOCKERFILES:
        text = (ROOT / rel).read_text()
        assert {n for n in manifest if re.search(rf"INSTALL {n}\b", text)} == manifest, rel
        assert "verify_duckdb_extensions.py" in text, rel
    # appexport-standalone : spatial seul, mais vérifié contre le même manifeste.
    standalone = (ROOT / "deploy/appexport-standalone/Dockerfile").read_text()
    assert "INSTALL spatial" in standalone and "verify_duckdb_extensions.py" in standalone
    assert "duckdb==" in standalone


def test_manifest_matches_the_locked_duckdb_version():
    import json

    lock = json.loads(LOCK.read_text())
    uv_lock = (ROOT / "core" / "uv.lock").read_text()
    m = re.search(r'name = "duckdb"\nversion = "([^"]+)"', uv_lock)
    assert m and m.group(1) == lock["duckdb"]
    standalone = (ROOT / "deploy/appexport-standalone/Dockerfile").read_text()
    assert f"duckdb=={lock['duckdb']}" in standalone
    for ext in lock["extensions"].values():
        assert set(ext["sha256"]) == {"linux_amd64", "linux_arm64"}


def test_pip_audit_exceptions_are_justified_and_not_expired():
    """Chaque `--ignore-vuln` de ci.yml est couvert par une date d'expiration future (d25 §9)."""
    import datetime

    ci = (ROOT / ".github/workflows/ci.yml").read_text()
    ignores = re.findall(r"--ignore-vuln\s+(\S+)", ci)
    assert ignores, "aucune exception pip-audit : retirer ce test et le commentaire de ci.yml"
    m = re.search(r"PIP_AUDIT_EXPIRES:\s*(\d{4}-\d{2}-\d{2})", ci)
    assert m, "exceptions pip-audit sans PIP_AUDIT_EXPIRES"
    assert datetime.date.fromisoformat(m.group(1)) > datetime.date.today(), (
        "exceptions pip-audit expirées : réexaminer chaque avis (correctif publié ?) ou prolonger"
    )


# --- gsllm : frontière d'écriture (tools/gsllm) -------------------------------------------
# Le job qui appelle un LLM n'a aucun jeton d'écriture ; ceux qui écrivent n'appellent aucun LLM
# et ne voient aucune clé de fournisseur. Les noms viennent des manifestes, jamais d'une liste.

GSLLM_DIR = ROOT / "tools" / "gsllm"
GSLLM_WORKFLOWS = ("gsllm-tick.yml", "gsllm-challenge.yml", "gsllm-tests.yml")
# github-models : GITHUB_TOKEN est le jeton du workflow, jamais passé au job think.
GSLLM_WORKFLOW_TOKEN = {"GITHUB_TOKEN"}
GSLLM_BOT = "'github-actions[bot]'"
GSLLM_MODE = "${{ vars.GSLLM_PUBLISH == 'true' && 'on' || 'dry-run' }}"
GSLLM_TICK_PERMS = {
    "collect": {"contents": "read", "issues": "read", "pull-requests": "read"},
    "think": {"contents": "read"},
    "publish": {"contents": "read", "issues": "write"},
    "persist": {"contents": "write"},
}
# Marge minimale entre --max-seconds et timeout-minutes (setup, tests unitaires, dernier job).
GSLLM_MARGIN_S = 300
TICK_RE = re.compile(r"\s(tick|challenge)(\s|$)")
GH_RE = re.compile(r"(^|[\s;&|(])gh\s")


def gsllm_env_names() -> tuple[set[str], set[str]]:
    """(secrets, variables) : `*_env` des manifestes ; portes `requires_env_true` + consentement."""
    import tomllib

    secrets, gates = set(), {"GSLLM_DATA_USE_ACCEPTED"}
    for p in sorted((GSLLM_DIR / "providers").glob("*.toml")):
        for key, val in tomllib.loads(p.read_text()).items():
            if key != "requires_env_true" and not key.endswith("_env"):
                continue
            names = {val} if isinstance(val, str) else set(val)
            if key == "requires_env_true":
                gates |= names
            elif key.endswith("_env"):
                secrets |= names
    return secrets - GSLLM_WORKFLOW_TOKEN, gates


def gsllm_state_files() -> tuple[str, ...]:
    import ast

    text = (GSLLM_DIR / "gsllm" / "state.py").read_text()
    return ast.literal_eval(re.search(r"^STATE_FILES = (\(.*\))$", text, re.M).group(1))


def _gwf(name: str) -> dict:
    return _load(ROOT / ".github" / "workflows" / name)


def _on(wf: dict) -> dict:
    return wf.get(True, wf.get("on")) or {}  # PyYAML lit `on:` comme True


def _runs(job: dict) -> list[str]:
    return [str(s.get("run", "")) for s in job.get("steps") or []]


def _step_index(job: dict, pattern: re.Pattern | str) -> int:
    for i, run in enumerate(_runs(job)):
        if re.search(pattern, run):
            return i
    return -1


def gsllm_common_violations(wf: dict) -> list[str]:
    """Règles valables pour les trois workflows gsllm."""
    bad = []
    if "pull_request_target" in _on(wf):
        bad.append("pull_request_target")
    for jid, job in wf.get("jobs", {}).items():
        if not isinstance(job.get("timeout-minutes"), int):
            bad.append(f"{jid}: timeout-minutes absent")
        for s in job.get("steps") or []:
            use = s.get("uses")
            if use and not use.startswith("./") and not re.fullmatch(r"[^@\s]+@[0-9a-f]{40}", use):
                bad.append(f"{jid}: action non épinglée {use}")
            if "${{" in str(s.get("run", "")):
                bad.append(f"{jid}: expression interpolée dans run (passer par env:)")
            if str(use).startswith("actions/upload-artifact@"):
                days = (s.get("with") or {}).get("retention-days")
                if not isinstance(days, int) or days > 3:
                    bad.append(f"{jid}: retention-days > 3")
            if str(use).startswith("actions/checkout@"):
                if (s.get("with") or {}).get(
                    "persist-credentials"
                ) is not False and jid != "persist":
                    bad.append(f"{jid}: checkout garde le jeton")
    return bad


def gsllm_sensitive_steps(wf: dict, names: set[str]) -> set[tuple[str, int]]:
    """(job, index d'étape ; -1 hors étapes) dont le texte nomme un secret ou une porte."""
    out = set()
    if any(n in yaml.safe_dump({k: v for k, v in wf.items() if k != "jobs"}) for n in names):
        out.add(("<workflow>", -1))
    for jid, job in wf.get("jobs", {}).items():
        if any(n in yaml.safe_dump({k: v for k, v in job.items() if k != "steps"}) for n in names):
            out.add((jid, -1))
        for i, s in enumerate(job.get("steps") or []):
            if any(n in yaml.safe_dump(s) for n in names):
                out.add((jid, i))
    return out


def gsllm_think_violations(wf: dict, jid: str, secrets: set[str], gates: set[str]) -> list[str]:
    """Le job LLM : lecture seule, secrets dans sa seule étape Tick, tests avant, ni gh ni jeton."""
    job, bad = wf["jobs"][jid], []
    perms = job.get("permissions", wf.get("permissions", {}))
    if not set(perms.items()) <= {("contents", "read")}:
        bad.append(f"{jid}: permissions {perms} (au plus contents: read)")
    tick = _step_index(job, TICK_RE.pattern.replace("|challenge", ""))
    if gsllm_sensitive_steps({"jobs": {jid: job}}, secrets | gates) != {(jid, tick)}:
        bad.append(f"{jid}: secrets/portes hors de l'étape Tick")
    env = (job["steps"][tick].get("env") or {}) if tick >= 0 else {}
    for n in secrets:
        if env.get(n) != f"${{{{ secrets.{n} }}}}":
            bad.append(f"{jid}: {n} doit venir de secrets.{n}")
    for n in gates:
        if env.get(n) != f"${{{{ vars.{n} }}}}":
            bad.append(f"{jid}: {n} doit venir de vars.{n}")
    dump = yaml.safe_dump(job)
    for tok in ("GITHUB_TOKEN", "GH_TOKEN", "github.token"):
        if tok in dump:
            bad.append(f"{jid}: {tok} visible du job LLM")
    if any(GH_RE.search(r) for r in _runs(job)):
        bad.append(f"{jid}: appelle gh")
    tests = _step_index(job, r"unittest discover -s tools/gsllm")
    if not 0 <= tests < tick or {"if", "continue-on-error"} & set(job["steps"][tests]):
        bad.append(f"{jid}: tests unitaires absents, après Tick ou non bloquants")
    if "continue-on-error" in job:
        bad.append(f"{jid}: continue-on-error")
    m = re.search(r"--max-seconds\s+(\d+)", _runs(job)[tick] if tick >= 0 else "")
    if not m or int(m.group(1)) + GSLLM_MARGIN_S > job.get("timeout-minutes", 0) * 60:
        bad.append(f"{jid}: --max-seconds absent ou trop proche de timeout-minutes")
    return bad


def _bot_login(job: dict) -> list[str]:
    return [m for r in _runs(job) for m in re.findall(r"--bot-login\s+(\S+)", r)]


def gsllm_tick_violations(wf: dict, secrets: set[str], gates: set[str], state_files) -> list[str]:
    bad = gsllm_common_violations(wf)
    jobs = wf.get("jobs", {})
    if set(_on(wf)) != {"schedule", "workflow_dispatch"}:
        bad.append(f"déclencheurs {set(_on(wf))}")
    if wf.get("permissions") != {}:
        bad.append("permissions de haut niveau != {}")
    if wf.get("concurrency") != {"group": "gsllm-state", "cancel-in-progress": False}:
        bad.append("concurrency doit être gsllm-state sans annulation (un seul écrivain)")
    if set(jobs) != set(GSLLM_TICK_PERMS):
        return bad + [f"jobs {set(jobs)}"]
    for jid, job in jobs.items():
        if job.get("permissions") != GSLLM_TICK_PERMS[jid]:
            bad.append(f"{jid}: permissions {job.get('permissions')}")
        if "vars.GSLLM_ENABLED == 'true'" not in str(job.get("if", "")):
            bad.append(f"{jid}: pas fermé par vars.GSLLM_ENABLED")
        if jid != "think" and any(TICK_RE.search(r) for r in _runs(job)):
            bad.append(f"{jid}: lance un tick (LLM)")
    if {j for j, _ in gsllm_sensitive_steps(wf, secrets | gates)} - {"think"}:
        bad.append("secret fournisseur ou porte hors du job think")
    bad += gsllm_think_violations(wf, "think", secrets, gates)
    publish, persist = jobs["publish"], jobs["persist"]
    if not (_bot_login(jobs["think"]) == _bot_login(publish) == [GSLLM_BOT]):
        bad.append(f"--bot-login {GSLLM_BOT} attendu à l'identique sur tick et publish")
    pub = _step_index(publish, r"gsllm publish")
    if (
        pub < 0
        or '--mode "$MODE"' not in _runs(publish)[pub]
        or not re.search(r"--limit\s+\d+", _runs(publish)[pub])
    ):
        bad.append('publish : --mode "$MODE" et --limit attendus')
    elif (publish["steps"][pub].get("env") or {}).get("MODE") != GSLLM_MODE:
        bad.append("publish : MODE doit venir de la seule vars.GSLLM_PUBLISH (dry-run sinon)")
    loop = "for f in " + " ".join(state_files) + ";"
    for jid in ("collect", "persist"):
        if loop not in "\n".join(_runs(jobs[jid])):
            bad.append(f"{jid}: doit copier exactement les STATE_FILES")
    script = "\n".join(_runs(persist))
    pushes = re.findall(r"^\s*git push.*$", script, re.M)
    if [p.strip() for p in pushes] != ["git push origin automation/state"]:
        bad.append(f"persist : un seul `git push origin automation/state` attendu, vu {pushes}")
    if not 0 <= script.find("validate-tree") < script.find("git add"):
        bad.append("persist : validate-tree doit précéder git add")
    for need in (
        "--orphan automation/state",
        "41898282+github-actions[bot]@users.noreply.github.com",
    ):
        if need not in script:
            bad.append(f"persist : {need} absent")
    if not any(
        str(s.get("uses", "")).startswith("actions/upload-artifact@")
        for s in jobs["collect"]["steps"]
    ):
        bad.append("collect : n'envoie pas inputs en artefact")
    return bad


def gsllm_challenge_violations(wf: dict, secrets: set[str], gates: set[str]) -> list[str]:
    bad = gsllm_common_violations(wf)
    if set(_on(wf)) != {"pull_request"}:
        bad.append(f"déclencheurs {set(_on(wf))}")
    if wf.get("permissions") != {}:
        bad.append("permissions de haut niveau != {}")
    if set(wf.get("jobs", {})) != {"challenge"}:
        return bad + [f"jobs {set(wf.get('jobs', {}))}"]
    job = wf["jobs"]["challenge"]
    cond = str(job.get("if", ""))
    for need in (
        "github.event.pull_request.head.repo.full_name == github.repository",
        "vars.GSLLM_ENABLED == 'true'",
    ):
        if need not in cond:
            bad.append(f"challenge : condition {need} absente (forks)")
    bad += gsllm_think_violations(wf, "challenge", secrets, gates)
    i = _step_index(job, r'--range "\$BASE_SHA\.\.\$HEAD_SHA"')
    env = (job["steps"][i].get("env") or {}) if i >= 0 else {}
    if (
        env.get("BASE_SHA") != "${{ github.event.pull_request.base.sha }}"
        or env.get("HEAD_SHA") != "${{ github.event.pull_request.head.sha }}"
    ):
        bad.append("challenge : --range doit venir des SHA base/head via env")
    if _step_index(job, r"GITHUB_STEP_SUMMARY") < 0:
        bad.append("challenge : pas de résumé de job")
    return bad


def gsllm_tests_violations(wf: dict) -> list[str]:
    bad = gsllm_common_violations(wf)
    if "secrets." in yaml.safe_dump(wf) or "vars." in yaml.safe_dump(wf):
        bad.append("tests : aucun secret ni variable")
    if wf.get("permissions") != {"contents": "read"}:
        bad.append("tests : permissions != contents: read")
    return bad


def _gsllm_all(tick: dict, challenge: dict, tests: dict) -> list[str]:
    secrets, gates = gsllm_env_names()
    return (
        gsllm_tick_violations(tick, secrets, gates, gsllm_state_files())
        + gsllm_challenge_violations(challenge, secrets, gates)
        + gsllm_tests_violations(tests)
    )


def test_gsllm_env_names_come_from_the_manifests():
    secrets, gates = gsllm_env_names()
    assert {"GROQ_API_KEY", "CLOUDFLARE_ACCOUNT_ID", "OPENROUTER_API_KEY"} <= secrets
    assert {
        "GROQ_FREE_PLAN_CONFIRMED",
        "NVIDIA_NIM_ENDPOINT_ENABLED",
        "GSLLM_DATA_USE_ACCEPTED",
    } <= gates
    assert "GITHUB_TOKEN" not in secrets
    assert gsllm_state_files() == (
        "ledger.json",
        "queue.json",
        "perf.json",
        "coverage.json",
        "findings.json",
    )


def test_gsllm_workflows_keep_the_write_boundary():
    assert _gsllm_all(*(_gwf(n) for n in GSLLM_WORKFLOWS)) == []


def _mut_think_step(wf, f):
    job = wf["jobs"]["think"]
    f(job["steps"][_step_index(job, r"\stick(\s|$)")])


def _mut_persist_run(wf, old, new):
    for s in wf["jobs"]["persist"]["steps"]:
        if "run" in s:
            s["run"] = s["run"].replace(old, new)


GSLLM_TICK_DEFECTS = {
    "think_issues_write": lambda wf: wf["jobs"]["think"]["permissions"].update({"issues": "write"}),
    "think_contents_write": lambda wf: wf["jobs"]["think"]["permissions"].update(
        {"contents": "write"}
    ),
    "publish_sees_secret": lambda wf: wf["jobs"]["publish"]["steps"][-1]["env"].update(
        {"GROQ_API_KEY": "${{ secrets.GROQ_API_KEY }}"}
    ),
    "think_job_level_secret": lambda wf: wf["jobs"]["think"].update(
        {"env": {"X": "${{ secrets.KILO_API_KEY }}"}}
    ),
    "think_missing_secret": lambda wf: _mut_think_step(wf, lambda s: s["env"].pop("KILO_API_KEY")),
    "gate_from_secrets": lambda wf: _mut_think_step(
        wf,
        lambda s: s["env"].update(
            {"GROQ_FREE_PLAN_CONFIRMED": "${{ secrets.GROQ_FREE_PLAN_CONFIRMED }}"}
        ),
    ),
    "think_github_token": lambda wf: _mut_think_step(
        wf, lambda s: s["env"].update({"GH_TOKEN": "${{ github.token }}"})
    ),
    "think_runs_gh": lambda wf: _mut_think_step(
        wf, lambda s: s.update({"run": s["run"] + "\ngh issue list"})
    ),
    "tests_after_tick": lambda wf: wf["jobs"]["think"]["steps"].append(
        wf["jobs"]["think"]["steps"].pop(2)
    ),
    "tests_non_blocking": lambda wf: wf["jobs"]["think"]["steps"][2].update(
        {"continue-on-error": True}
    ),
    "max_seconds_too_high": lambda wf: _mut_think_step(
        wf,
        lambda s: s.update({"run": s["run"].replace("--max-seconds 1200", "--max-seconds 1700")}),
    ),
    "think_checkout_keeps_token": lambda wf: wf["jobs"]["think"]["steps"][0]["with"].pop(
        "persist-credentials"
    ),
    "publish_mode_from_input": lambda wf: wf["jobs"]["publish"]["steps"][-1]["env"].update(
        {"MODE": "${{ inputs.mode }}"}
    ),
    "publish_runs_tick": lambda wf: wf["jobs"]["publish"]["steps"][-1].update(
        {"run": "python3 -m gsllm tick --out o\n" + wf["jobs"]["publish"]["steps"][-1]["run"]}
    ),
    "bot_login_mismatch": lambda wf: wf["jobs"]["publish"]["steps"][-1].update(
        {"run": wf["jobs"]["publish"]["steps"][-1]["run"].replace("github-actions[bot]", "someone")}
    ),
    "collect_issues_write": lambda wf: wf["jobs"]["collect"]["permissions"].update(
        {"issues": "write"}
    ),
    "publish_contents_write": lambda wf: wf["jobs"]["publish"]["permissions"].update(
        {"contents": "write"}
    ),
    "persist_force_push": lambda wf: _mut_persist_run(
        wf, "git push origin", "git push --force origin"
    ),
    "persist_other_branch": lambda wf: _mut_persist_run(
        wf, "git push origin automation/state", "git push origin automation/state dev"
    ),
    "persist_add_before_validate": lambda wf: _mut_persist_run(
        wf, "| xargs -0 python3 -m gsllm.state validate-tree", "| true"
    ),
    "persist_copies_verdicts": lambda wf: _mut_persist_run(
        wf, "findings.json;", "findings.json verdicts;"
    ),
    "persist_no_orphan": lambda wf: _mut_persist_run(
        wf, "--orphan automation/state", "automation/state"
    ),
    "concurrency_cancels": lambda wf: wf["concurrency"].update({"cancel-in-progress": True}),
    "job_not_gated": lambda wf: wf["jobs"]["persist"].update({"if": "always()"}),
    "missing_timeout": lambda wf: wf["jobs"]["collect"].pop("timeout-minutes"),
    "long_retention": lambda wf: wf["jobs"]["collect"]["steps"][-1]["with"].update(
        {"retention-days": 7}
    ),
    "event_in_run": lambda wf: wf["jobs"]["collect"]["steps"][1].update(
        {"run": "echo ${{ github.event.issue.title }}"}
    ),
    "unpinned_action": lambda wf: wf["jobs"]["collect"]["steps"][0].update(
        {"uses": "actions/checkout@v7"}
    ),
    "pull_request_target": lambda wf: _on(wf).update({"pull_request_target": None}),
}


def test_gsllm_tick_guard_detects_each_defect():
    import copy

    real = _gwf("gsllm-tick.yml")
    secrets, gates = gsllm_env_names()
    missed = []
    for name, inject in GSLLM_TICK_DEFECTS.items():
        wf = copy.deepcopy(real)
        inject(wf)
        if not gsllm_tick_violations(wf, secrets, gates, gsllm_state_files()):
            missed.append(name)
    assert missed == [], f"défauts non détectés : {missed}"


def test_gsllm_challenge_and_tests_guards_detect_each_defect():
    import copy

    secrets, gates = gsllm_env_names()
    real_ch, real_t = _gwf("gsllm-challenge.yml"), _gwf("gsllm-tests.yml")

    def ch(f):
        wf = copy.deepcopy(real_ch)
        f(wf["jobs"]["challenge"], wf)
        return gsllm_challenge_violations(wf, secrets, gates)

    assert ch(lambda j, wf: j.update({"if": "vars.GSLLM_ENABLED == 'true'"}))  # forks admis
    assert ch(lambda j, wf: j["permissions"].update({"pull-requests": "write"}))
    assert ch(lambda j, wf: _on(wf).update({"pull_request_target": None}))
    assert ch(lambda j, wf: j["steps"][2]["env"].update({"HEAD_SHA": "${{ github.head_ref }}"}))
    assert ch(lambda j, wf: j["steps"][1].update({"env": {"K": "${{ secrets.GROQ_API_KEY }}"}}))
    assert ch(lambda j, wf: j["steps"][3]["env"].update({"GITHUB_TOKEN": "${{ github.token }}"}))
    t = copy.deepcopy(real_t)
    t["jobs"]["tests"]["steps"][1]["env"] = {"K": "${{ secrets.GROQ_API_KEY }}"}
    assert gsllm_tests_violations(t)
