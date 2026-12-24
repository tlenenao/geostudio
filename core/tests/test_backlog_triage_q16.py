# SPDX-License-Identifier: Apache-2.0
"""Q16 : un sous-point « rattaché » à une tâche du plan n'est pas fait. Tant qu'il en reste,
l'entrée REV du backlog reste partiellement fermée et nomme chaque tâche cible (piège n° 12),
sinon le sous-point disparaît sans que la tâche cible le sache."""

import re
from pathlib import Path

REVUE = Path(__file__).resolve().parents[2] / "docs" / "revue"
TRIAGE = (REVUE / "2026-12-23-triage-mineurs-q16.md").read_text(encoding="utf-8")
BACKLOG = (REVUE / "2026-09-04-backlog.md").read_text(encoding="utf-8")


def _rattached_targets() -> dict[str, set[str]]:
    """REV -> ids de tâches du plan (lettre + 2 chiffres) cités par ses lignes « rattaché »."""
    out: dict[str, set[str]] = {}
    for sec in re.split(r"^## ", TRIAGE, flags=re.M)[1:]:
        rev = re.match(r"(REV-\d+)", sec)
        if not rev:
            continue
        for row in sec.splitlines():
            cells = row.split("|")
            if len(cells) > 2 and "rattaché" in cells[2]:
                verdict = cells[2].split("rattaché", 1)[1]
                out.setdefault(rev.group(1), set()).update(re.findall(r"\b[A-Z]\d{2}\b", verdict))
    return out


def _etat(rev: str) -> str:
    m = re.search(rf"^### {rev} .*?^- \*\*État :\*\* (.*)$", BACKLOG, flags=re.M | re.S)
    assert m, rev
    return m.group(1)


def test_rattached_subpoints_keep_their_rev_open_with_target_tasks():
    targets = _rattached_targets()
    assert len(targets) >= 10
    for rev, tasks in targets.items():
        etat = _etat(rev)
        if etat.startswith("fermé"):  # tous les sous-points rattachés ont été livrés depuis
            continue
        assert etat.startswith("partiellement fermé"), rev
        missing = {t for t in tasks if not re.search(rf"\b{t}\b", etat)}
        assert not missing, (rev, sorted(missing))
