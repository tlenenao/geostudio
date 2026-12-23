# SPDX-License-Identifier: Apache-2.0
"""T08 : les données de test viennent de `tests/factories.py`, pas de helpers recopiés.

Une fonction de niveau module (helper ou fixture) dont le corps est identique, à l'AST
près, dans deux fichiers de test est une fixture dupliquée : elle va dans l'usine. Les
doublons hérités (hors fabrication de données) sont listés dans
`duplicate_helpers_allowlist.txt`, qui ne peut que rétrécir.
"""

import ast
from collections import defaultdict
from pathlib import Path

from tests import factories

TESTS = Path(__file__).parent
ALLOWLIST = TESTS / "duplicate_helpers_allowlist.txt"
MIN_NODES = 12  # en dessous : `return x`, `pass`… ; au-dessus : déjà un helper.


def _body_key(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> str | None:
    body = fn.body
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
        body = body[1:]  # la docstring ne rend pas deux copies différentes
    mod = ast.Module(body=body, type_ignores=[])
    if sum(1 for _ in ast.walk(mod)) < MIN_NODES:
        return None
    return ast.dump(mod) + ast.dump(fn.args) + "".join(ast.dump(d) for d in fn.decorator_list)


def duplicated_functions(root: Path) -> set[str]:
    by_body: dict[str, set[str]] = defaultdict(set)
    for path in sorted(root.rglob("*.py")):
        rel = path.relative_to(root).as_posix()
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                key = _body_key(node)
                if key is not None:
                    by_body[key].add(f"{rel}::{node.name}")
    return {
        entry
        for entries in by_body.values()
        if len({e.split("::")[0] for e in entries}) > 1
        for entry in entries
    }


def _allowlist() -> set[str]:
    lines = ALLOWLIST.read_text(encoding="utf-8").splitlines()
    return {line.strip() for line in lines if line.strip() and not line.startswith("#")}


def test_no_new_duplicated_test_helper():
    new = sorted(duplicated_functions(TESTS) - _allowlist())
    assert not new, (
        f"helpers recopiés entre fichiers de test, à passer par tests/factories.py : {new}"
    )


def test_allowlist_only_shrinks():
    stale = sorted(_allowlist() - duplicated_functions(TESTS))
    assert not stale, f"doublons résorbés, à retirer de {ALLOWLIST.name} : {stale}"


def test_mock_identity_is_built_only_by_the_factory():
    offenders = []
    for path in sorted(TESTS.rglob("*.py")):
        if path.name == "factories.py":
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.keyword) and node.arg == "oidc_sub":
                if isinstance(node.value, ast.Constant) and node.value.value == factories.MOCK_SUB:
                    offenders.append(f"{path.relative_to(TESTS)}:{node.value.lineno}")
    assert not offenders, f"utiliser factories.mock_user() : {offenders}"


def test_detector_sees_a_copy_in_two_files(tmp_path):
    helper = "def h(db):\n    e = make(db)\n    init(e)\n    return factory(e, x=1)\n"
    (tmp_path / "a.py").write_text(helper)
    (tmp_path / "b.py").write_text(helper.replace("def h", "def other_name"))
    (tmp_path / "c.py").write_text(helper.replace("x=1", "x=2"))
    assert duplicated_functions(tmp_path) == {"a.py::h", "b.py::other_name"}
