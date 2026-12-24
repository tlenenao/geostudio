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


THIRD_PARTY_RUN = re.compile(r"\b(npm|npx|uv|pip)\b")
THIRD_PARTY_USES = ("actions/setup-node@", "astral-sh/setup-uv@")


def jobs_exposing_dockerhub_token(wf: dict) -> list[str]:
    """Jobs où le jeton Docker Hub reste sur disque pendant du code tiers (#298).

    Session ouverte = `docker-mirror` avec `dockerhub-token` ; code tiers = installation
    ou exécution de paquets (npm/npx/uv/pip, ou setup-node/setup-uv qui les précèdent).
    La session doit être fermée par `docker-mirror/logout` avant la première de ces
    étapes, et fermée tout court même sans code tiers."""
    bad = []
    for job_id, job in wf.get("jobs", {}).items():
        opened = False
        for step in job.get("steps", []) or []:
            uses = str(step.get("uses", ""))
            if uses == "./.github/actions/docker-mirror":
                opened = opened or bool((step.get("with") or {}).get("dockerhub-token"))
            elif uses == "./.github/actions/docker-mirror/logout":
                opened = False
            elif opened and (
                uses.startswith(THIRD_PARTY_USES)
                or THIRD_PARTY_RUN.search(str(step.get("run", "")))
            ):
                bad.append(job_id)
                break
        else:
            if opened:
                bad.append(job_id)
    return bad


def test_docker_mirror_logout_action_closes_the_session():
    logout = (MIRROR.parent / "logout" / "action.yml").read_text()
    assert "docker logout" in logout and "rm -rf" in logout


def test_no_workflow_keeps_the_dockerhub_token_during_third_party_code():
    offenders = [
        f"{p.name}:{j}" for p in WORKFLOWS for j in jobs_exposing_dockerhub_token(_load(p))
    ]
    assert offenders == [], f"jeton Docker Hub exposé au code tiers (#298) : {offenders}"


def test_dockerhub_token_rule_detects_missing_or_late_logout():
    mirror = {"uses": "./.github/actions/docker-mirror", "with": {"dockerhub-token": "${{ x }}"}}
    logout = {"uses": "./.github/actions/docker-mirror/logout"}
    pull = {"run": "docker build -t x ."}
    for steps in (
        [mirror, pull, {"run": "uv sync"}, logout],
        [mirror, {"uses": "actions/setup-node@abc"}, logout],
        [mirror, pull],
    ):
        assert jobs_exposing_dockerhub_token({"jobs": {"j": {"steps": steps}}}) == ["j"]
    for steps in (
        [mirror, pull, logout, {"run": "npm ci"}],
        [{"uses": "./.github/actions/docker-mirror"}, {"run": "npm ci"}],
    ):
        assert jobs_exposing_dockerhub_token({"jobs": {"j": {"steps": steps}}}) == []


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


# --- Node jamais exécuté sous émulation QEMU ---------------------------------------------
# Publish edge 50922979249 / 51316736326 : `RUN npm ci` de la leg linux/arm64 meurt en
# « qemu: uncaught target signal 4 (Illegal instruction) » (exit 132), avec le même binfmt,
# le même buildkit et la même image runner que les runs verts : node sous QEMU TCG est
# instable. Les étapes npm ne produisent que du JS/CSS statique (indépendant de l'arch) :
# elles tournent sur la plateforme du builder, seule la sortie est copiée dans l'image cible.


def npm_stages_under_emulation(text: str) -> list[str]:
    """Les `FROM` d'étapes qui lancent npm sans `--platform=$BUILDPLATFORM`."""
    lines = [ln for ln in text.splitlines() if not ln.lstrip().startswith("#")]
    out, stage_from, npm = [], None, False
    for ln in [*lines, "FROM <fin>"]:
        if re.match(r"\s*FROM\s", ln, re.I):
            if stage_from and npm and "--platform=$BUILDPLATFORM" not in stage_from:
                out.append(stage_from.strip())
            stage_from, npm = ln, False
        elif re.search(r"\bnpm\s+(ci|install|run)\b", ln):
            npm = True
    return out


def test_npm_never_runs_under_qemu_emulation():
    bad = {
        str(p.relative_to(ROOT)): v
        for p in DOCKERFILES
        if (v := npm_stages_under_emulation(p.read_text()))
    }
    assert bad == {}, f"étape npm sous émulation QEMU (exit 132 en arm64) : {bad}"


def test_npm_emulation_rule_detects_a_target_platform_stage():
    assert npm_stages_under_emulation("FROM node:26 AS b\nRUN npm ci\nFROM nginx\n")
    assert npm_stages_under_emulation(
        "FROM --platform=$BUILDPLATFORM node AS b\nFROM node\nRUN npm run x"
    )
    assert not npm_stages_under_emulation(
        "FROM --platform=$BUILDPLATFORM node AS b\nRUN npm ci\nFROM nginx\nCOPY --from=b /a /a"
    )
    assert not npm_stages_under_emulation("FROM python\n# RUN npm ci\nRUN pip install x")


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


def test_dlt_never_uses_orjson():
    """R09 : orjson (GHSA-x24x-6cph-g679 critique, -8w9h-qcf8-jg86, -xx49-6mph-j9xm) n'a pas de
    correctif amont et reste installé (dlt l'importe en dur), mais dlt ne doit jamais s'en
    servir pour sérialiser/décoder les données des connecteurs : app.pipelines force
    DLT_USE_JSON=simplejson avant tout import de dlt, même contre l'environnement."""
    import os
    import subprocess
    import sys

    code = (
        "import app.pipelines.http_call_runtime\n"
        "from dlt.common.json import json\n"
        "print(json._impl_name)"
    )
    env = {**os.environ, "DLT_USE_JSON": "orjson", "PYTHONPATH": str(ROOT / "core")}
    out = subprocess.run(
        [sys.executable, "-c", code], env=env, cwd=ROOT / "core", capture_output=True, text=True
    )
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "simplejson"


# --- gsllm : frontière d'écriture (tools/gsllm) -------------------------------------------
# Le job qui appelle un LLM n'a aucun jeton d'écriture ; ceux qui écrivent n'appellent aucun LLM
# et ne voient aucune clé de fournisseur. Les noms viennent des manifestes, jamais d'une liste.

GSLLM_DIR = ROOT / "tools" / "gsllm"
GSLLM_WORKFLOWS = ("gsllm-tick.yml", "gsllm-challenge.yml", "gsllm-tests.yml")
# github-models : GITHUB_TOKEN est le jeton du workflow, jamais passé au job think.
GSLLM_WORKFLOW_TOKEN = {"GITHUB_TOKEN"}
# Auteur rapporté par `gh --json author` pour une issue créée avec GITHUB_TOKEN (is_bot vrai).
GSLLM_BOT = "app/github-actions"
GSLLM_MODE = "${{ vars.GSLLM_PUBLISH == 'true' && 'on' || 'dry-run' }}"
GSLLM_TICK_PERMS = {
    "collect": {"contents": "read", "issues": "read", "pull-requests": "read"},
    "think": {"contents": "read"},
    "publish": {"contents": "read", "issues": "write"},
    "persist": {"contents": "write"},
}
# Une seule version du code par tick : la ref de chaque checkout.
GSLLM_REFS = {
    "collect": "dev",
    "think": "${{ needs.collect.outputs.sha }}",
    "publish": "${{ needs.think.outputs.sha }}",
    "persist": "${{ needs.collect.outputs.sha }}",
}
# Marge minimale entre le délai de l'étape Tick et timeout-minutes du job (setup, tests, envoi).
GSLLM_MARGIN_S = 300
# Durée max d'un job (2 propositions + 6 contestations x 60 s) : --max-seconds n'est vérifié
# qu'entre deux jobs, l'étape Tick doit donc laisser au moins cette marge après --max-seconds.
GSLLM_JOB_MAX_S = 480
TICK_RE = re.compile(r"\s(tick|challenge)(\s|$)")
GH_RE = re.compile(r"(^|[\s;&|(])gh\s")
SECRETS_RE = re.compile(r"\bsecrets\b")  # secrets.X, toJSON(secrets), secrets[...]
ADD_ALL_RE = re.compile(r"git add\s+(-A|--all|\.)(\s|$)")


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


def gsllm_job_types() -> set[str]:
    text = (GSLLM_DIR / "gsllm" / "jobs.py").read_text()
    block = re.search(r"^JOB_TYPES = \{(.*?)^\}", text, re.M | re.S).group(1)
    return set(re.findall(r'^\s+"(\w+)": JobType', block, re.M))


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


def _checkouts(job: dict) -> list[dict]:
    steps = job.get("steps") or []
    return [s for s in steps if str(s.get("uses", "")).startswith("actions/checkout@")]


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
        for s in _checkouts(job):
            if (s.get("with") or {}).get("persist-credentials") is not False and jid != "persist":
                bad.append(f"{jid}: checkout garde le jeton")
    return bad


def gsllm_sensitive_steps(wf: dict, names: set[str]) -> set[tuple[str, int]]:
    """(job, étape ; -1 hors étapes) dont le texte nomme un secret, une porte ou `secrets`."""

    def hit(x) -> bool:
        dump = yaml.safe_dump(x)
        return bool(SECRETS_RE.search(dump)) or any(n in dump for n in names)

    out = set()
    if hit({k: v for k, v in wf.items() if k != "jobs"}):
        out.add(("<workflow>", -1))
    for jid, job in wf.get("jobs", {}).items():
        if hit({k: v for k, v in job.items() if k != "steps"}):
            out.add((jid, -1))
        for i, s in enumerate(job.get("steps") or []):
            if hit(s):
                out.add((jid, i))
    return out


def _tick_index(job: dict) -> int:
    return _step_index(job, r"\stick(\s|$)")


def gsllm_think_violations(wf: dict, jid: str, secrets: set[str], gates: set[str]) -> list[str]:
    """Le job LLM : lecture seule, secrets dans sa seule étape Tick, tests avant, ni gh ni jeton."""
    job, bad = wf["jobs"][jid], []
    perms = job.get("permissions", wf.get("permissions", {}))
    if not set(perms.items()) <= {("contents", "read")}:
        bad.append(f"{jid}: permissions {perms} (au plus contents: read)")
    tick = _tick_index(job)
    if gsllm_sensitive_steps(wf, secrets | gates) != {(jid, tick)}:
        bad.append(f"{jid}: secrets/portes hors de l'étape Tick")
    step = job["steps"][tick] if tick >= 0 else {}
    env = step.get("env") or {}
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
    m = re.search(r"--max-seconds\s+(\d+)", str(step.get("run", "")))
    step_s = (
        step.get("timeout-minutes", 0) * 60 if isinstance(step.get("timeout-minutes"), int) else 0
    )
    if not m or int(m.group(1)) + GSLLM_JOB_MAX_S > step_s:
        bad.append(f"{jid}: --max-seconds absent ou au-delà du délai de l'étape Tick")
    if step_s + GSLLM_MARGIN_S > job.get("timeout-minutes", 0) * 60:
        bad.append(f"{jid}: délai de l'étape Tick trop proche de timeout-minutes")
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
        refs = [(s.get("with") or {}).get("ref") for s in _checkouts(job)]
        if refs != [GSLLM_REFS[jid]]:
            bad.append(f"{jid}: checkout ref {refs}, attendu {GSLLM_REFS[jid]} (une seule version)")
    if (jobs["collect"].get("outputs") or {}).get("sha") != "${{ steps.sha.outputs.sha }}" or (
        jobs["think"].get("outputs") or {}
    ).get("sha") != "${{ needs.collect.outputs.sha }}":
        bad.append("collect/think : output sha attendu (version figée par collect)")
    bad += gsllm_think_violations(wf, "think", secrets, gates)
    publish, persist = jobs["publish"], jobs["persist"]
    if publish.get("needs") not in ("think", ["think"]):
        bad.append(f"publish : needs {publish.get('needs')} (think seulement)")
    if re.search(r"always|failure|cancelled", str(publish.get("if", ""))):
        bad.append("publish : ne tourne que sur un think réussi (ni always/failure/cancelled)")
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
    if pub >= 0 and (
        '--sha "$SHA"' not in _runs(publish)[pub]
        or (publish["steps"][pub].get("env") or {}).get("SHA") != GSLLM_REFS["publish"]
    ):
        bad.append('publish : --sha "$SHA" attendu, SHA venu de needs.think.outputs.sha')
    loop = "for f in " + " ".join(state_files) + ";"
    for jid in ("collect", "persist"):
        text = "\n".join(_runs(jobs[jid]))
        if loop not in text:
            bad.append(f"{jid}: doit copier exactement les STATE_FILES")
        if "grep -v '^100644 blob '" not in text:
            bad.append(f"{jid}: entrées non régulières de automation/state non refusées")
    cond = str(persist.get("if", ""))
    if "needs.think.result == 'success'" not in cond or "needs.think.outputs" in yaml.safe_dump(
        persist
    ):
        bad.append("persist : condition sur needs.think.result, jamais sur ses outputs")
    script = "\n".join(_runs(persist))
    pushes = re.findall(r"^\s*git push.*$", script, re.M)
    if [p.strip() for p in pushes] != ["git push origin automation/state"]:
        bad.append(f"persist : un seul `git push origin automation/state` attendu, vu {pushes}")
    if ADD_ALL_RE.search(script) or 'git add -- "$f"' not in script:
        bad.append("persist : git add par nom des seuls STATE_FILES (jamais -A/--all/.)")
    if not 0 <= script.find("validate-tree") < script.find("git add"):
        bad.append("persist : validate-tree doit précéder git add")
    if not 0 <= script.find('rm -f -- "$f"') < script.find("cp -- "):
        bad.append("persist : rm -f avant cp (un lien planté n'est jamais écrit à travers)")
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
    job_input = ((_on(wf).get("workflow_dispatch") or {}).get("inputs") or {}).get("job") or {}
    if (
        job_input.get("type") != "choice"
        or set(job_input.get("options") or []) - {"aucun"} != gsllm_job_types()
    ):
        bad.append("workflow_dispatch : input job = choice des JOB_TYPES de jobs.py")
    enq = _step_index(jobs["think"], r"\senqueue\s")
    env = (jobs["think"]["steps"][enq].get("env") or {}) if enq >= 0 else {}
    if (
        enq < 0
        or '-- "$JOB_TYPE"' not in _runs(jobs["think"])[enq]
        or env.get("JOB_TYPE") != "${{ inputs.job }}"
    ):
        bad.append('think : enqueue -- "$JOB_TYPE" avec JOB_TYPE venu de inputs.job par env')
    return bad


def gsllm_challenge_violations(wf: dict, secrets: set[str], gates: set[str]) -> list[str]:
    bad = gsllm_common_violations(wf)
    if set(_on(wf)) != {"pull_request"}:
        bad.append(f"déclencheurs {set(_on(wf))}")
    if "docs/**" not in ((_on(wf).get("pull_request") or {}).get("paths-ignore") or []):
        bad.append("challenge : paths-ignore docs/** absent")
    if wf.get("permissions") != {}:
        bad.append("permissions de haut niveau != {}")
    if set(wf.get("jobs", {})) != {"challenge"}:
        return bad + [f"jobs {set(wf.get('jobs', {}))}"]
    job = wf["jobs"]["challenge"]
    cond = str(job.get("if", ""))
    for need in (
        "github.event.pull_request.head.repo.full_name == github.repository",
        "github.actor != 'dependabot[bot]'",
        "vars.GSLLM_ENABLED == 'true'",
    ):
        if need not in cond:
            bad.append(f"challenge : condition {need} absente")
    bad += gsllm_think_violations(wf, "challenge", secrets, gates)
    i = _step_index(job, r'--range "\$mb\.\.\$HEAD_SHA"')
    env = (job["steps"][i].get("env") or {}) if i >= 0 else {}
    if (
        env.get("BASE_SHA") != "${{ github.event.pull_request.base.sha }}"
        or env.get("HEAD_SHA") != "${{ github.event.pull_request.head.sha }}"
    ):
        bad.append("challenge : --range doit venir des SHA base/head via env")
    if i < 0 or 'mb=$(git merge-base "$BASE_SHA" "$HEAD_SHA")' not in _runs(job)[i]:
        bad.append("challenge : --range part du merge-base (base.sha est la pointe de la base)")
    tick = _tick_index(job)
    if tick < 0 or not re.search(r"\s--no-rotation(\s|$)", _runs(job)[tick]):
        bad.append("challenge : tick --no-rotation attendu (jamais d'audit de rotation sur une PR)")
    if _step_index(job, r"GITHUB_STEP_SUMMARY") < 0:
        bad.append("challenge : pas de résumé de job")
    return bad


def gsllm_tests_violations(wf: dict) -> list[str]:
    bad = gsllm_common_violations(wf)
    if SECRETS_RE.search(yaml.safe_dump(wf)) or "vars." in yaml.safe_dump(wf):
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
    assert gsllm_job_types() == {"challenge_change", "audit_module", "triage_issue"}


def test_gsllm_workflows_keep_the_write_boundary():
    assert _gsllm_all(*(_gwf(n) for n in GSLLM_WORKFLOWS)) == []


def _step(wf, jid, pattern):
    job = wf["jobs"][jid]
    return job["steps"][_step_index(job, pattern)]


def _tick_step(wf):
    return _step(wf, "think", r"\stick(\s|$)")


def _sub(step, old, new):
    assert old in step["run"], old  # un défaut qui ne s'applique pas ne prouve rien
    step["run"] = step["run"].replace(old, new)


def _persist(wf):
    return _step(wf, "persist", r"git push")


def _publish(wf):
    return _step(wf, "publish", r"gsllm publish")


# nom -> (injection, fragment du message attendu)
GSLLM_TICK_DEFECTS = {
    "think_issues_write": (
        lambda wf: wf["jobs"]["think"]["permissions"].update({"issues": "write"}),
        "au plus contents: read",
    ),
    "think_contents_write": (
        lambda wf: wf["jobs"]["think"]["permissions"].update({"contents": "write"}),
        "au plus contents: read",
    ),
    "publish_sees_secret": (
        lambda wf: _publish(wf)["env"].update({"GROQ_API_KEY": "${{ secrets.GROQ_API_KEY }}"}),
        "hors de l'étape Tick",
    ),
    "publish_sees_all_secrets": (
        lambda wf: _publish(wf)["env"].update({"ALL": "${{ toJSON(secrets) }}"}),
        "hors de l'étape Tick",
    ),
    "persist_other_secret": (
        lambda wf: _persist(wf).update({"env": {"T": "${{ secrets.PAT }}"}}),
        "hors de l'étape Tick",
    ),
    "think_job_level_secret": (
        lambda wf: wf["jobs"]["think"].update({"env": {"X": "${{ secrets.KILO_API_KEY }}"}}),
        "hors de l'étape Tick",
    ),
    "think_missing_secret": (
        lambda wf: _tick_step(wf)["env"].pop("KILO_API_KEY"),
        "KILO_API_KEY doit venir de secrets.KILO_API_KEY",
    ),
    "gate_from_secrets": (
        lambda wf: _tick_step(wf)["env"].update(
            {"GROQ_FREE_PLAN_CONFIRMED": "${{ secrets.GROQ_FREE_PLAN_CONFIRMED }}"}
        ),
        "GROQ_FREE_PLAN_CONFIRMED doit venir de vars.",
    ),
    "think_github_token": (
        lambda wf: _tick_step(wf)["env"].update({"GH_TOKEN": "${{ github.token }}"}),
        "GH_TOKEN visible du job LLM",
    ),
    "think_runs_gh": (
        lambda wf: _tick_step(wf).update({"run": _tick_step(wf)["run"] + "\ngh issue list"}),
        "appelle gh",
    ),
    "tests_after_tick": (
        lambda wf: wf["jobs"]["think"]["steps"].append(wf["jobs"]["think"]["steps"].pop(2)),
        "tests unitaires absents, après Tick",
    ),
    "tests_non_blocking": (
        lambda wf: wf["jobs"]["think"]["steps"][2].update({"continue-on-error": True}),
        "non bloquants",
    ),
    "max_seconds_too_high": (
        lambda wf: _sub(_tick_step(wf), "--max-seconds 840", "--max-seconds 900"),
        "au-delà du délai de l'étape Tick",
    ),
    "no_step_timeout": (
        lambda wf: _tick_step(wf).pop("timeout-minutes"),
        "au-delà du délai de l'étape Tick",
    ),
    "step_timeout_too_long": (
        lambda wf: _tick_step(wf).update({"timeout-minutes": 28}),
        "trop proche de timeout-minutes",
    ),
    "publish_without_sha": (
        lambda wf: _sub(_publish(wf), '--sha "$SHA"', ""),
        '--sha "$SHA" attendu',
    ),
    "publish_sha_from_moving_ref": (
        lambda wf: _publish(wf)["env"].update({"SHA": "${{ github.sha }}"}),
        '--sha "$SHA" attendu',
    ),
    "think_checkout_keeps_token": (
        lambda wf: wf["jobs"]["think"]["steps"][0]["with"].pop("persist-credentials"),
        "think: checkout garde le jeton",
    ),
    "publish_mode_from_input": (
        lambda wf: _publish(wf)["env"].update({"MODE": "${{ inputs.mode }}"}),
        "MODE doit venir de la seule vars.GSLLM_PUBLISH",
    ),
    "publish_runs_tick": (
        lambda wf: _publish(wf).update({"run": "python3 -m gsllm tick\n" + _publish(wf)["run"]}),
        "publish: lance un tick",
    ),
    "publish_needs_collect": (
        lambda wf: wf["jobs"]["publish"].update({"needs": ["collect", "think"]}),
        "think seulement",
    ),
    "publish_always": (
        lambda wf: wf["jobs"]["publish"].update(
            {"if": "always() && " + wf["jobs"]["publish"]["if"]}
        ),
        "ni always/failure/cancelled",
    ),
    "bot_login_mismatch": (
        lambda wf: _sub(_publish(wf), "app/github-actions", "github-actions[bot]"),
        "attendu à l'identique sur tick et publish",
    ),
    "collect_issues_write": (
        lambda wf: wf["jobs"]["collect"]["permissions"].update({"issues": "write"}),
        "collect: permissions",
    ),
    "publish_contents_write": (
        lambda wf: wf["jobs"]["publish"]["permissions"].update({"contents": "write"}),
        "publish: permissions",
    ),
    "persist_force_push": (
        lambda wf: _sub(_persist(wf), "git push origin", "git push --force origin"),
        "un seul `git push origin automation/state`",
    ),
    "persist_other_branch": (
        lambda wf: _sub(_persist(wf), "push origin automation/state", "push origin main"),
        "un seul `git push origin automation/state`",
    ),
    "persist_add_all": (
        lambda wf: _sub(_persist(wf), 'git add -- "$f"', "git add -A"),
        "jamais -A/--all/.",
    ),
    "persist_add_dot": (
        lambda wf: _sub(_persist(wf), "if git diff --cached", "git add .\nif git diff --cached"),
        "jamais -A/--all/.",
    ),
    "persist_add_before_validate": (
        lambda wf: _sub(_persist(wf), "| xargs -0 python3 -m gsllm.state validate-tree", "| true"),
        "validate-tree doit précéder git add",
    ),
    "persist_no_rm_before_cp": (
        lambda wf: _sub(_persist(wf), 'rm -f -- "$f"', "true"),
        "rm -f avant cp",
    ),
    "persist_copies_verdicts": (
        lambda wf: _sub(_persist(wf), "findings.json;", "findings.json verdicts;"),
        "persist: doit copier exactement les STATE_FILES",
    ),
    "persist_accepts_symlinks": (
        lambda wf: _sub(_persist(wf), "grep -v '^100644 blob '", "grep -v '^1' "),
        "persist: entrées non régulières",
    ),
    "persist_no_orphan": (
        lambda wf: _sub(_persist(wf), "--orphan automation/state", "automation/state"),
        "--orphan automation/state absent",
    ),
    "persist_on_failed_outputs": (
        lambda wf: wf["jobs"]["persist"].update(
            {"if": "${{ vars.GSLLM_ENABLED == 'true' && needs.think.outputs.ticked != '' }}"}
        ),
        "jamais sur ses outputs",
    ),
    "checkout_moving_ref": (
        lambda wf: wf["jobs"]["publish"]["steps"][0]["with"].update({"ref": "dev"}),
        "une seule version",
    ),
    "no_frozen_sha": (
        lambda wf: wf["jobs"]["think"]["outputs"].pop("sha"),
        "output sha attendu",
    ),
    "dispatch_free_text": (
        lambda wf: _on(wf)["workflow_dispatch"]["inputs"]["job"].pop("type"),
        "choice des JOB_TYPES",
    ),
    "dispatch_unknown_type": (
        lambda wf: _on(wf)["workflow_dispatch"]["inputs"]["job"]["options"].append("shell"),
        "choice des JOB_TYPES",
    ),
    "enqueue_without_dashdash": (
        lambda wf: _sub(_step(wf, "think", r"\senqueue\s"), '-- "$JOB_TYPE"', '"$JOB_TYPE"'),
        'enqueue -- "$JOB_TYPE"',
    ),
    "concurrency_cancels": (
        lambda wf: wf["concurrency"].update({"cancel-in-progress": True}),
        "sans annulation",
    ),
    "job_not_gated": (
        lambda wf: wf["jobs"]["persist"].update({"if": "always()"}),
        "persist: pas fermé par vars.GSLLM_ENABLED",
    ),
    "missing_timeout": (
        lambda wf: wf["jobs"]["collect"].pop("timeout-minutes"),
        "collect: timeout-minutes absent",
    ),
    "long_retention": (
        lambda wf: wf["jobs"]["collect"]["steps"][-1]["with"].update({"retention-days": 7}),
        "retention-days > 3",
    ),
    "event_in_run": (
        lambda wf: _step(wf, "collect", r"gsllm collect").update(
            {"run": "echo ${{ github.event.issue.title }}"}
        ),
        "expression interpolée dans run",
    ),
    "unpinned_action": (
        lambda wf: wf["jobs"]["collect"]["steps"][0].update({"uses": "actions/checkout@v7"}),
        "action non épinglée",
    ),
    "pull_request_target": (
        lambda wf: _on(wf).update({"pull_request_target": None}),
        "pull_request_target",
    ),
}


def test_gsllm_tick_guard_detects_each_defect():
    import copy

    real = _gwf("gsllm-tick.yml")
    secrets, gates = gsllm_env_names()
    missed = {}
    for name, (inject, expected) in GSLLM_TICK_DEFECTS.items():
        wf = copy.deepcopy(real)
        inject(wf)
        got = gsllm_tick_violations(wf, secrets, gates, gsllm_state_files())
        if not any(expected in v for v in got):
            missed[name] = got
    assert missed == {}, f"défauts non détectés pour la raison attendue : {missed}"


def test_gsllm_challenge_and_tests_guards_detect_each_defect():
    import copy

    secrets, gates = gsllm_env_names()
    real_ch, real_t = _gwf("gsllm-challenge.yml"), _gwf("gsllm-tests.yml")

    def ch(f, expected):
        wf = copy.deepcopy(real_ch)
        f(wf["jobs"]["challenge"], wf)
        got = gsllm_challenge_violations(wf, secrets, gates)
        assert any(expected in v for v in got), (expected, got)

    ch(lambda j, wf: j.update({"if": "vars.GSLLM_ENABLED == 'true'"}), "head.repo.full_name")
    ch(lambda j, wf: j.update({"if": j["if"].replace("dependabot", "x")}), "dependabot")
    ch(lambda j, wf: j["permissions"].update({"pull-requests": "write"}), "au plus contents")
    ch(lambda j, wf: _on(wf).update({"pull_request_target": None}), "pull_request_target")
    ch(lambda j, wf: _on(wf)["pull_request"].pop("paths-ignore"), "paths-ignore")
    ch(
        lambda j, wf: j["steps"][2]["env"].update({"HEAD_SHA": "${{ github.head_ref }}"}),
        "--range doit venir",
    )
    ch(
        lambda j, wf: j["steps"][1].update({"env": {"K": "${{ secrets.GROQ_API_KEY }}"}}),
        "hors de l'étape Tick",
    )
    ch(
        lambda j, wf: j["steps"][3]["env"].update({"GITHUB_TOKEN": "${{ github.token }}"}),
        "GITHUB_TOKEN visible",
    )
    ch(lambda j, wf: j["steps"][3].pop("timeout-minutes"), "délai de l'étape Tick")
    ch(
        lambda j, wf: _sub(j["steps"][3], "--max-seconds 240", "--max-seconds 300"),
        "au-delà du délai de l'étape Tick",
    )
    ch(lambda j, wf: _sub(j["steps"][2], '"$mb..$HEAD_SHA"', '"$BASE_SHA..$HEAD_SHA"'), "--range")
    ch(lambda j, wf: _sub(j["steps"][2], "git merge-base", "echo"), "merge-base")
    ch(lambda j, wf: _sub(j["steps"][3], " --no-rotation", ""), "--no-rotation")
    t = copy.deepcopy(real_t)
    t["jobs"]["tests"]["steps"][1]["env"] = {"K": "${{ toJSON(secrets) }}"}
    assert "tests : aucun secret ni variable" in gsllm_tests_violations(t)


def scorecard_violations(wf: dict) -> list[str]:
    """#276 : le workflow Scorecard reste informatif, sans tiers et à droits minimaux."""
    bad = []
    triggers = _on(wf)
    if "schedule" not in triggers or "main" not in (triggers.get("push") or {}).get("branches", []):
        bad.append("doit être planifié et déclenché par push sur main")
    if "pull_request" in triggers or "pull_request_target" in triggers:
        bad.append("ne doit pas tourner sur pull_request")
    if wf.get("permissions") != {"contents": "read"}:
        bad.append("permissions de haut niveau != contents: read")
    for jid, job in wf.get("jobs", {}).items():
        if job.get("permissions", {}) not in ({"contents": "read", "security-events": "write"},):
            bad.append(f"{jid}: permissions de job hors contents:read + security-events:write")
        for s in job.get("steps") or []:
            use = s.get("uses", "")
            if use and not re.fullmatch(r"[^@\s]+@[0-9a-f]{40}", use):
                bad.append(f"{jid}: action non épinglée {use}")
            if (
                use.startswith("ossf/scorecard-action@")
                and (s.get("with") or {}).get("publish_results") is not False
            ):
                bad.append(f"{jid}: publish_results doit être false (aucun envoi à un tiers)")
    return bad


def test_scorecard_workflow_is_informative_pinned_and_minimal():
    wf = _load(ROOT / ".github" / "workflows" / "scorecard.yml")
    assert scorecard_violations(wf) == []


def test_scorecard_rule_detects_each_defect():
    wf = _load(ROOT / ".github" / "workflows" / "scorecard.yml")
    step = wf["jobs"]["analysis"]["steps"][1]
    step["with"]["publish_results"] = True
    assert any("publish_results" in v for v in scorecard_violations(wf))
    step["with"]["publish_results"] = False
    wf["jobs"]["analysis"]["permissions"]["id-token"] = "write"
    assert any("permissions de job" in v for v in scorecard_violations(wf))
    step["uses"] = "ossf/scorecard-action@v2.6.0"
    assert any("non épinglée" in v for v in scorecard_violations(wf))
