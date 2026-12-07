# SPDX-License-Identifier: Apache-2.0
"""SEC-12 (D10) : les pièces de l'auto-évaluation de sécurité existent et restent cohérentes."""

import pathlib
import re
import subprocess

import yaml

REPO = pathlib.Path(__file__).resolve().parents[2]
THREAT_MODEL = REPO / "docs/securite/modele-de-menace.md"
DAST_SH = REPO / "scripts/ci/dast.sh"
KNOWN = REPO / "scripts/ci/dast-known-failures.txt"
SURFACES = (
    "/v1 authentifiée",
    "/mcp",
    "/public",
    "/stac",
    "/dcat",
    "OWS",
    "/records",
    "/embed",
    "/collect",
    "webhooks entrants",
    "extensions",
    "Keycloak",
    "base de données",
)


def test_threat_model_covers_every_exposed_surface():
    text = THREAT_MODEL.read_text()
    for heading in (
        "## Périmètre et hypothèses",
        "## Frontières de confiance",
        "## Menaces par surface",
        "## Risques résiduels",
    ):
        assert heading in text, heading
    for surface in SURFACES:
        assert surface in text, surface
    assert "STRIDE" in text


def test_threat_model_cites_only_existing_files():
    text = THREAT_MODEL.read_text()
    cited = set(
        re.findall(r"`((?:core|shell|deploy|scripts|docs)/[^`:\s]+?)(?::\d+(?:-\d+)?)?`", text)
    )
    assert cited
    missing = sorted(p for p in cited if not (REPO / p).exists())
    assert not missing, missing


def test_dast_runs_blocking_in_stack_smoke():
    ci = yaml.safe_load((REPO / ".github/workflows/ci.yml").read_text())
    steps = ci["jobs"]["stack-smoke"]["steps"]
    dast = [s for s in steps if "scripts/ci/dast.sh" in str(s.get("run", ""))]
    assert len(dast) == 1 and not dast[0].get("continue-on-error")


def test_schemathesis_version_is_pinned_exactly():
    assert re.search(r"SCHEMATHESIS_VERSION:-\d+\.\d+\.\d+\}", DAST_SH.read_text())


def test_every_known_dast_failure_is_tracked_in_the_backlog():
    backlog = (REPO / "docs/revue/2026-09-04-backlog.md").read_text()
    for line in KNOWN.read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        op, _, comment = line.partition("#")
        rev = re.search(r"REV-\d+", comment)
        assert op.strip() and rev, line
        assert rev.group(0) in backlog, rev.group(0)


def test_dast_dry_run_excludes_known_failures_and_destructive_paths(tmp_path):
    known = tmp_path / "known.txt"
    known.write_text("# commentaire\n\nop_a  # REV-1 : x\nop_b # REV-2 : y\n")
    out = subprocess.run(
        [str(DAST_SH), "--dry-run"],
        env={
            "PATH": "/usr/bin:/bin",
            "DAST_KNOWN_FAILURES": str(known),
            "DAST_BASE_URL": "http://h:1",
        },
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    args = out.split("\n")
    assert "--exclude-operation-id" in args and "op_a" in args and "op_b" in args
    assert args.count("--exclude-operation-id") == 2
    assert "http://h:1/openapi.json" in args
    assert "not_a_server_error" in args


def test_security_posture_is_written_for_buyers():
    security = (REPO / "SECURITY.md").read_text()
    readme = (REPO / "README.md").read_text()
    assert "instance dédiée" in security and "instance dédiée" in readme
    assert "auto-évaluée" in security
    assert (
        "docs/securite/modele-de-menace.md" in security and "docs/securite/asvs-l2.md" in security
    )


ASVS = REPO / "docs/securite/asvs-l2.md"
ASVS_IDS = REPO / "docs/securite/asvs-5.0.0-l2-ids.txt"
ROW = re.compile(
    r"^\|\s*(V\d+\.\d+\.\d+)\s*\|"
    r"\s*(conforme|partiel|non conforme|non applicable)\s*\|\s*(.+?)\s*\|\s*$"
)


def _asvs_rows() -> list[tuple[str, str, str]]:
    rows = []
    for line in ASVS.read_text().splitlines():
        if line.startswith("| V"):
            match = ROW.match(line)
            assert match, f"ligne mal formée : {line}"
            rows.append(match.groups())
    return rows


def test_asvs_matrix_covers_every_l2_requirement_exactly_once():
    expected = [
        line.strip()
        for line in ASVS_IDS.read_text().splitlines()
        if line.strip() and not line.startswith("#")
    ]
    ids = [r[0] for r in _asvs_rows()]
    assert len(ids) == len(set(ids)), "exigence en double"
    assert set(ids) == set(expected)


def test_asvs_evidence_points_to_existing_files():
    for req, status, evidence in _asvs_rows():
        if status in ("conforme", "partiel"):
            paths = re.findall(r"`([\w./-]+\.[\w]+)(?::\d+(?:-\d+)?)?`", evidence)
            assert paths, f"{req} : aucune preuve `chemin`"
            for path in paths:
                assert (REPO / path).exists(), f"{req} : {path} introuvable"


def test_asvs_gaps_are_planned():
    backlog = (REPO / "docs/revue/2026-09-04-backlog.md").read_text()
    for req, status, evidence in _asvs_rows():
        if status in ("non conforme", "partiel"):
            ref = re.search(r"REV-\d+|v0\.[5-9]|post-1\.0", evidence)
            assert ref, f"{req} : écart sans REV ni jalon"
            if ref.group(0).startswith("REV-"):
                assert ref.group(0) in backlog, f"{req} : {ref.group(0)} absent du backlog"
        if status == "non applicable":
            assert len(evidence) > 15, f"{req} : justification de non-applicabilité trop courte"
