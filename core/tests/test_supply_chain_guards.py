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
}


def _load(path: pathlib.Path) -> dict:
    return yaml.safe_load(path.read_text())


def missing_toplevel_permissions(wf: dict) -> bool:
    """Pas de `permissions:` de haut niveau ET au moins un job sans permissions propres.

    Un workflow dont CHAQUE job déclare ses permissions n'a pas de défaut implicite à
    borner (repo-reviewer.yml : fichier que actionlint rejette déjà, non retouché ici)."""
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
