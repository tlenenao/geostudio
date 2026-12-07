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
    (tests / "test_a.py").write_text('ORACLE_FEATURES = ("f1", "f2")\nimport nothing_at_all\n')
    (tests / "test_b.py").write_text('ORACLE_FEATURES = ("f1",)\n')
    (tests / "test_c.py").write_text("X = 1\n")
    assert oracle_features(tmp_path) == {"f1": ["test_a.py", "test_b.py"], "f2": ["test_a.py"]}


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
