# SPDX-License-Identifier: Apache-2.0
"""V7 / D10 : l'auto-évaluation 1.0 est cohérente, par construction, avec la matrice ASVS, le
modèle de menace et les défauts DAST connus ; ni pentest externe ni support promis (D11)."""

import re
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DOC = REPO / "docs/securite/auto-evaluation-1.0.md"
ASVS = REPO / "docs/securite/asvs-l2.md"
KNOWN_DAST = REPO / "scripts/ci/dast-known-failures.txt"
ROW = re.compile(
    r"^\|\s*(V\d+\.\d+\.\d+)\s*\|\s*(conforme|partiel|non conforme|non applicable)\s*\|"
    r"\s*(.+?)\s*\|\s*$"
)


def _rows():
    return [
        m.groups()
        for line in ASVS.read_text(encoding="utf-8").splitlines()
        if (m := ROW.match(line))
    ]


def _section(text: str, heading: str) -> str:
    start = text.index(heading)
    nxt = text.find("\n## ", start + len(heading))
    return text[start : nxt if nxt != -1 else len(text)]


def test_self_assessment_declares_its_nature():
    text = DOC.read_text(encoding="utf-8")
    for needle in (
        "auto-évaluée",
        "aucun test d'intrusion externe",
        "D10",
        "D11",
        "instance dédiée",
    ):
        assert needle in text, needle
    for heading in (
        "## Déclaration",
        "## Périmètre",
        "## Méthode",
        "## Résultats",
        "## Écarts connus",
        "## Risques résiduels",
        "## Signaler une vulnérabilité",
    ):
        assert heading in text, heading
    for link in ("modele-de-menace.md", "asvs-l2.md"):
        assert link in text and (REPO / "docs/securite" / link).exists(), link


def test_asvs_counts_match_the_matrix():
    counts = Counter(status for _, status, _ in _rows())
    expected = (
        f"<!-- asvs: conforme={counts['conforme']} partiel={counts['partiel']} "
        f"non-conforme={counts['non conforme']} non-applicable={counts['non applicable']} -->"
    )
    assert expected in DOC.read_text(encoding="utf-8"), f"ligne attendue : {expected}"


def test_every_asvs_gap_is_listed_with_its_owner():
    gaps = _section(DOC.read_text(encoding="utf-8"), "## Écarts connus")
    for req, status, _ in _rows():
        if status in ("non conforme", "partiel"):
            assert re.search(rf"\b{re.escape(req)}\b", gaps), f"{req} ({status}) absent des écarts"


def test_no_gap_is_still_pinned_to_a_past_milestone():
    stale = [
        req
        for req, status, ev in _rows()
        if status in ("non conforme", "partiel") and re.search(r"\bv0\.[3-6]\b", ev)
    ]
    assert not stale, f"écarts renvoyés à un jalon déjà passé (REV ou post-1.0) : {stale}"


def test_every_known_dast_failure_is_listed():
    gaps = _section(DOC.read_text(encoding="utf-8"), "## Écarts connus")
    for line in KNOWN_DAST.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            rev = re.search(r"REV-\d+", line)
            assert rev and rev.group(0) in gaps, line


def test_self_assessment_is_published_and_linked():
    assert "securite/auto-evaluation-1.0.md" in (REPO / "mkdocs.yml").read_text(encoding="utf-8")
    assert "docs/securite/auto-evaluation-1.0.md" in (REPO / "SECURITY.md").read_text(
        encoding="utf-8"
    )
