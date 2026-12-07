# SPDX-License-Identifier: Apache-2.0
"""QDC-04 : fonctionnalités dont la JUSTESSE est prouvée par un oracle indépendant
(Python pur, zoneinfo, pyproj, PostGIS geography, formule XYZ…), pas seulement couvertes.

Déclaration : constante de module `ORACLE_FEATURES = ("<id inventaire>", ...)` dans un
fichier `core/tests/test_*.py`, qui doit aussi porter au moins une fonction `test_*` non
skippée inconditionnellement et contenant un `assert` (revue T21 : la constante seule ne
prouve rien). Lue par AST : aucun module de test n'est importé."""

from __future__ import annotations

import ast
import pathlib
from collections.abc import Iterable

from scripts.feature_health.model import Feature, SubScore


def _is_unconditional_skip(node: ast.expr) -> bool:
    """`pytest.mark.skip`, `pytest.mark.skip(...)`, `pytest.mark.skipif(<constante vraie>, ...)`."""
    call = node if isinstance(node, ast.Call) else None
    target = call.func if call else node
    name = target.attr if isinstance(target, ast.Attribute) else getattr(target, "id", "")
    if name == "skip":
        return True
    if name == "skipif" and call and call.args and isinstance(call.args[0], ast.Constant):
        return bool(call.args[0].value)
    return False


def _has_real_test(tree: ast.Module) -> bool:
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "pytestmark" for t in node.targets
        ):
            marks = (
                node.value.elts if isinstance(node.value, ast.List | ast.Tuple) else [node.value]
            )
            if any(_is_unconditional_skip(m) for m in marks):
                return False
    # Revue finale m5 : uniquement ce que pytest collecte — fonctions de module et méthodes
    # de classes `Test*` ; une `test_*` imbriquée (helper) n'est jamais exécutée.
    collected = [*tree.body]
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            collected.extend(node.body)
    return any(
        isinstance(fn, ast.FunctionDef | ast.AsyncFunctionDef)
        and fn.name.startswith("test_")
        and not any(_is_unconditional_skip(d) for d in fn.decorator_list)
        and any(isinstance(n, ast.Assert) for n in ast.walk(fn))
        for fn in collected
    )


def oracle_features(repo: pathlib.Path) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for path in sorted((repo / "core" / "tests").glob("test_*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        if not _has_real_test(tree):
            continue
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
