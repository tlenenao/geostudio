# SPDX-License-Identifier: Apache-2.0
"""QDC-10/11, D11, D12 : gouvernance et support écrits ; DCO outillé et prouvé."""

import pathlib
import subprocess

REPO = pathlib.Path(__file__).resolve().parents[2]
DCO = REPO / "scripts/ci/check-dco.sh"


def test_governance_and_support_state_the_decisions():
    gov = (REPO / "GOVERNANCE.md").read_text(encoding="utf-8")
    support = (REPO / "SUPPORT.md").read_text(encoding="utf-8")
    assert "DCO" in gov and "Signed-off-by" in gov
    assert "docs/PROCESSUS.md" in gov
    assert (
        "pas d'engagement de support" in support.lower()
        or "sans engagement de support" in support.lower()
    )
    assert "no support commitment" in support.lower()
    assert "SUPPORT.md" in (REPO / "SECURITY.md").read_text(encoding="utf-8")
    assert "git commit -s" in (REPO / "CONTRIBUTING.md").read_text(encoding="utf-8")


def test_codeowners_is_the_repository_owner_only():
    owners = (REPO / ".github/CODEOWNERS").read_text(encoding="utf-8")
    logins = {w for w in owners.split() if w.startswith("@")}
    assert logins == {"@tlenenao"}


def test_dco_workflow_skips_owner_and_avoids_expression_injection():
    wf = (REPO / ".github/workflows/dco.yml").read_text(encoding="utf-8")
    assert "github.repository_owner" in wf  # flux interne dev -> main exclu (D12)
    assert "pull_request_target" not in wf
    run_lines = [ln for ln in wf.splitlines() if ln.strip().startswith("run:")]
    assert run_lines and all("${{" not in ln for ln in run_lines)


def _repo(tmp_path, signoff: bool, extra: str = ""):
    g = ["git", "-C", str(tmp_path)]
    subprocess.run([*g, "init", "-q", "-b", "main"], check=True)
    subprocess.run([*g, "config", "user.name", "Ada"], check=True)
    subprocess.run([*g, "config", "user.email", "ada@example.org"], check=True)
    subprocess.run([*g, "commit", "-q", "--allow-empty", "-m", "base"], check=True)
    base = subprocess.run([*g, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    args = ["-s"] if signoff else []
    subprocess.run(
        [*g, "commit", "-q", "--allow-empty", *args, "-m", "feat: x" + extra], check=True
    )
    return base


def test_dco_script_rejects_an_unsigned_commit(tmp_path):
    base = _repo(tmp_path, signoff=False)
    r = subprocess.run([str(DCO), base, "HEAD"], cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 1 and "Signed-off-by" in r.stdout + r.stderr


def test_dco_script_accepts_a_signed_commit(tmp_path):
    base = _repo(tmp_path, signoff=True)
    r = subprocess.run([str(DCO), base, "HEAD"], cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_dco_script_gives_no_trailer_exemption(tmp_path):
    """Un commit d'agent n'est exempté que par la portée du workflow, jamais ici."""
    extra = "\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
    base = _repo(tmp_path, signoff=False, extra=extra)
    r = subprocess.run([str(DCO), base, "HEAD"], cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 1
