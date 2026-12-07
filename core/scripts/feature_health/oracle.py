# SPDX-License-Identifier: Apache-2.0
"""QDC-04 : fonctionnalités dont la JUSTESSE est prouvée par un oracle indépendant
(Python pur, zoneinfo, pyproj, PostGIS geography, formule XYZ…), pas seulement couvertes.

Déclaration : constante de module `ORACLE_FEATURES = ("<id inventaire>", ...)` dans un
fichier `core/tests/test_*.py`. Lue par AST : aucun module de test n'est importé."""

from __future__ import annotations

import ast
import pathlib
from collections.abc import Iterable

from scripts.feature_health.model import Feature, SubScore


def oracle_features(repo: pathlib.Path) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for path in sorted((repo / "core" / "tests").glob("test_*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "ORACLE_FEATURES" for t in node.targets
            ):
                for identifier in ast.literal_eval(node.value):
                    out.setdefault(identifier, []).append(path.name)
    return out


def score_oracle(feature: Feature, facts: dict[str, list[str]]) -> SubScore:
    files = facts.get(feature.identifier)
    if not files:
        return SubScore(None, {"raison": "aucun oracle déclaré"})
    return SubScore(100.0, {"fichiers": files})


def check_oracle_required(
    required: Iterable[str], known: set[str], facts: dict[str, list[str]]
) -> list[str]:
    failures = [
        f"{identifier} : aucun oracle de justesse (ORACLE_FEATURES) alors qu'il est requis"
        for identifier in required
        if identifier not in facts
    ]
    failures += [
        f"{identifier} : identifiant ORACLE_FEATURES inconnu de l'inventaire ({', '.join(files)})"
        for identifier, files in sorted(facts.items())
        if identifier not in known
    ]
    return failures
