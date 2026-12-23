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
    assert "permissions:\n  contents: read" in wf
    assert "user.type" not in wf  # seuls les bots exacts listés sont exemptés
    assert "dependabot[bot]" in wf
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


def test_dco_script_does_not_exempt_a_bot_looking_author(tmp_path):
    _repo(tmp_path, signoff=True)
    base = subprocess.run(
        ["git", "-C", str(tmp_path), "rev-parse", "HEAD"], capture_output=True, text=True
    ).stdout.strip()
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.name", "evil[bot]"], check=True)
    subprocess.run(
        ["git", "-C", str(tmp_path), "commit", "-q", "--allow-empty", "-m", "feat: y"], check=True
    )
    r = subprocess.run([str(DCO), base, "HEAD"], cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 1


def test_dco_script_accepts_crlf_signoff(tmp_path):
    base = _repo(tmp_path, signoff=False)
    g = ["git", "-C", str(tmp_path)]
    msg = tmp_path / "m.txt"
    msg.write_bytes(b"feat: z\r\n\r\nSigned-off-by: Ada <ada@example.org>\r\n")
    subprocess.run(
        [*g, "commit", "-q", "--allow-empty", "--cleanup=verbatim", "-F", str(msg)], check=True
    )
    r = subprocess.run([str(DCO), base, "HEAD"], cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 1, "le premier commit non signé reste refusé"
    r = subprocess.run([str(DCO), "HEAD~1", "HEAD"], cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


OWNER_ACTIONS = REPO / "docs/runbooks/actions-proprietaire.md"


def _owner_rows() -> dict[str, list[str]]:
    rows = {}
    for ln in OWNER_ACTIONS.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if ln.startswith("| OA-"):
            rows[cells[0]] = cells
    return rows


def test_owner_actions_are_tracked_in_one_table():
    """D08 : les réglages GitHub hors code (signalement privé #280, Pages, `dco` requis,
    paquets GHCR publics) sont suivis dans un seul tableau, chacun avec son état
    vérifié daté et la commande ou l'écran exact."""
    rows = _owner_rows()
    text = " ".join(" ".join(c) for c in rows.values())
    for needle in ("#280", "Pages", "`dco`", "GHCR", "REV-486"):
        assert needle in text, needle
    for oid, cells in rows.items():
        assert len(cells) == 6, oid
        _id, _action, _source, state, _verified, how = cells
        assert state in {"à faire", "fait", "non vérifiable"}, (oid, state)
        assert how, oid


def test_security_policy_points_to_the_owner_actions_table():
    sec = (REPO / "SECURITY.md").read_text(encoding="utf-8")
    assert "docs/runbooks/actions-proprietaire.md" in sec
    assert "v0.2.1" not in sec  # jalon périmé cité par #280


def test_ghcr_visibility_check_is_anonymous():
    """Revue D08 : un jeton propriétaire fait passer un paquet resté privé pour
    présent ; seul un contrôle anonyme prouve qu'un `docker compose pull` passe."""
    how = _owner_rows()["OA-04"][5]
    assert "env -u GITHUB_TOKEN" in how, how
    assert "gh auth token" not in OWNER_ACTIONS.read_text(encoding="utf-8")


TRIAGE = REPO / "docs/revue/2026-12-23-triage-issues-pr.md"


def test_stale_triage_closes_only_what_it_justifies():
    """D10 : chaque issue/PR ouverte a une décision motivée ; seules les lignes
    `fermer` figurent dans les commandes, qui restent une action propriétaire (OA-11)."""
    import re

    text = TRIAGE.read_text(encoding="utf-8")
    rows = [
        [c.strip() for c in ln.strip().strip("|").split("|")]
        for ln in text.splitlines()
        if re.match(r"\| #\d+ ", ln)
    ]
    assert len(rows) >= 40
    commands = text.split("## Commandes", 1)[1]
    closed = {int(n) for blk in re.findall(r"for \w+ in ([\d ]+);", commands) for n in blk.split()}
    for ref, _obj, decision, motif in rows:
        n = int(ref[1:])
        assert decision in {"fermer", "fermer après #317", "garder"}, (ref, decision)
        assert motif, ref
        assert (n in closed) == decision.startswith("fermer"), ref
    assert "2026-12-23-triage-issues-pr.md" in " ".join(_owner_rows()["OA-11"])
