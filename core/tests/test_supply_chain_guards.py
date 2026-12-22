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
