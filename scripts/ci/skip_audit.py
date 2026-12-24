#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""R13 (#317 : 19 checks sur 58 ignorés) : rend les jobs « skipped » lisibles et gardés.

Lit sur l'entrée standard un ou plusieurs documents `gh run view --json event,workflowName,jobs`
(concaténés), compte les jobs terminés des runs push/pull_request, et échoue si un job ignoré
n'est pas dans la liste blanche BY_DESIGN (liée à l'événement). Résumé « N exécutés / M ignorés
par conception » sur la sortie standard, en annotation et dans $GITHUB_STEP_SUMMARY. Stdlib seule.
"""

import json
import os
import sys
from dataclasses import dataclass, field

# (workflow, job, événement) -> raison. Tout autre job ignoré sur push/pull_request est rouge :
# ajouter une entrée ici exige une raison de conception, jamais « ça passe ».
BY_DESIGN = {
    ("CI", "commitlint", "push"): (
        "la plage de commits n'existe que sur une PR (pull_request.base.sha..head.sha)"
    ),
    ("dco", "dco", "pull_request"): "PR du propriétaire ou d'un bot : DCO non exigé",
    ("docs", "publish", "pull_request"): "le site n'est publié que sur un tag v*",
    ("Helm chart", "lint-and-render", "pull_request"): (
        "PR dev -> main du même dépôt : le run push de dev a déjà jugé ce SHA (R04, 8f3855f03)"
    ),
    ("Helm chart", "kind-smoke", "pull_request"): (
        "PR dev -> main du même dépôt : le run push de dev a déjà jugé ce SHA (R04, 8f3855f03)"
    ),
    ("gsllm tests", "tests", "pull_request"): (
        "PR dev -> main du même dépôt : le run push de dev a déjà jugé ce SHA (R04, 8f3855f03)"
    ),
    ("gsllm challenge", "challenge", "pull_request"): (
        "PR de fork ou de Dependabot, ou GSLLM_ENABLED éteint : pas de revue adverse"
    ),
}
EVENTS = {"push", "pull_request"}


@dataclass
class Audit:
    executed: list[str] = field(default_factory=list)
    by_design: list[tuple[str, str]] = field(default_factory=list)
    unexplained: list[str] = field(default_factory=list)
    pending: int = 0


def audit(runs: list[dict]) -> Audit:
    out = Audit()
    for run in runs:
        wf, event = run.get("workflowName", ""), run.get("event", "")
        if event not in EVENTS:
            continue
        for job in run.get("jobs") or []:
            label = f"{wf}/{job.get('name', '')}"
            if job.get("status") != "completed":
                out.pending += 1
            elif job.get("conclusion") != "skipped":
                out.executed.append(label)
            elif (reason := BY_DESIGN.get((wf, job.get("name"), event))) is not None:
                out.by_design.append((label, reason))
            else:
                out.unexplained.append(f"{label} ({event})")
    return out


def summary(r: Audit) -> str:
    lines = [
        f"**skip-audit** : {len(r.executed)} exécutés / {len(r.by_design)} ignorés par conception"
    ]
    if r.pending:
        lines.append(f"({r.pending} en cours, non comptés)")
    lines += [
        f"- ignoré par conception : `{label}` — {reason}"
        for label, reason in r.by_design
    ]
    lines += [f"- **ignoré sans raison** : `{label}`" for label in r.unexplained]
    return "\n".join(lines)


def _documents(text: str) -> list[dict]:
    dec, docs, i = json.JSONDecoder(), [], 0
    while (i := len(text) - len(text[i:].lstrip())) < len(text):
        doc, i = dec.raw_decode(text, i)
        docs.extend(doc if isinstance(doc, list) else [doc])
    return docs


def main() -> int:
    runs = _documents(sys.stdin.read())
    if not runs:
        print("::error title=skip-audit::aucun run lu : rien n'est prouvé")
        return 1
    r = audit(runs)
    text = summary(r)
    print(text)
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(text + "\n")
    head = f"{len(r.executed)} exécutés / {len(r.by_design)} ignorés par conception"
    print(f"::notice title=skip-audit::{head}")
    for label in r.unexplained:
        print(
            f"::error title=skip-audit::{label} ignoré hors liste blanche (scripts/ci/skip_audit.py)"
        )
    return 1 if r.unexplained else 0


if __name__ == "__main__":
    sys.exit(main())
