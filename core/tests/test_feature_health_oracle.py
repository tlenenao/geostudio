# SPDX-License-Identifier: Apache-2.0
"""QDC-04 : le bilan distingue couverture et justesse (oracle indépendant déclaré)."""

import pathlib

from scripts.feature_health.model import load_inventory
from scripts.feature_health.oracle import check_oracle_required, oracle_features
from scripts.feature_health.scoring import load_thresholds

REPO = pathlib.Path(__file__).resolve().parents[2]


def test_oracle_declarations_are_read_by_ast(tmp_path):
    tests = tmp_path / "core" / "tests"
    tests.mkdir(parents=True)
    body = "def test_x():\n    assert 1 + 1 == 2\n"
    (tests / "test_a.py").write_text(
        'ORACLE_FEATURES = ("f1", "f2")\nimport nothing_at_all\n' + body
    )
    (tests / "test_b.py").write_text('ORACLE_FEATURES = ("f1",)\n' + body)
    (tests / "test_c.py").write_text("X = 1\n")
    assert oracle_features(tmp_path) == {"f1": ["test_a.py", "test_b.py"], "f2": ["test_a.py"]}


def test_declaration_without_a_real_test_is_not_an_oracle(tmp_path):
    """Revue T21 : la constante seule ne prouve rien — il faut au moins une fonction
    `test_*` non skippée inconditionnellement qui contient un `assert`."""
    tests = tmp_path / "core" / "tests"
    tests.mkdir(parents=True)
    decl = 'import pytest\nORACLE_FEATURES = ("f",)\n'
    cases = {
        "test_none.py": decl,
        "test_noassert.py": decl + "def test_x():\n    print(1)\n",
        "test_helper.py": decl + "def helper():\n    assert True\n",
        "test_skip.py": decl + "@pytest.mark.skip(reason='x')\ndef test_x():\n    assert True\n",
        "test_skipif.py": decl
        + "@pytest.mark.skipif(True, reason='x')\ndef test_x():\n    assert 1\n",
        "test_modskip.py": decl + "pytestmark = pytest.mark.skip\ndef test_x():\n    assert 1\n",
        # Revue finale m5 : seules les fonctions de module et méthodes de classes Test*
        # sont collectées par pytest — une `test_*` imbriquée (helper) ne compte pas.
        "test_nested.py": decl + "def helper():\n    def test_inner():\n        assert 1\n",
        "test_notcls.py": decl + "class Helper:\n    def test_y(self):\n        assert 1\n",
    }
    for name, src in cases.items():
        (tests / name).write_text(src)
    assert oracle_features(tmp_path) == {}
    (tests / "test_ok.py").write_text(
        decl
        + "@pytest.mark.skipif(not HAVE_DB, reason='x')\ndef test_x():\n    assert 1\n"
        + "class TestK:\n    def test_y(self):\n        assert 2\n"
    )
    (tests / "test_cls.py").write_text(
        decl + "class TestK:\n    def test_y(self):\n        assert 2\n"
    )
    assert oracle_features(tmp_path) == {"f": ["test_cls.py", "test_ok.py"]}


def test_check_fails_on_missing_or_unknown_ids():
    facts = {"a": ["test_x.py"], "typo": ["test_y.py"]}
    failures = check_oracle_required(["a", "b"], known={"a", "b"}, facts=facts)
    assert any("b" in f and "aucun oracle" in f for f in failures)
    assert any("typo" in f and "inconnu" in f for f in failures)


def test_the_repository_satisfies_its_own_oracle_floor():
    thresholds = load_thresholds(REPO / "core/scripts/feature_health_thresholds.json")
    known = {
        f.identifier for f in load_inventory(REPO / "docs/revue/inventaire-fonctionnalites.jsonl")
    }
    assert len(thresholds.oracle_required) == 4
    assert check_oracle_required(thresholds.oracle_required, known, oracle_features(REPO)) == []
