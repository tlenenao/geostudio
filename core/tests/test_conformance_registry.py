# SPDX-License-Identifier: Apache-2.0
"""GEO-01 / ADR 0032 : une classe de conformité n'est annoncée que si une preuve la couvre."""

from pathlib import Path

from app.features.conformance import REGISTRY, REMOVED_CLASSES, announced

CORE = Path(__file__).resolve().parents[1]


def test_every_class_names_a_known_kind_of_evidence():
    for c in REGISTRY:
        kind, _, target = c.evidence.partition(":")
        assert kind in {"ets", "stac", "pytest"} and target, c


def test_pytest_evidence_exists_and_names_the_class():
    """Sans ETS officielle, le module de test cité doit nommer l'URI : un renommage de test ou un
    module supprimé fait tomber l'annonce, jamais l'inverse."""
    for c in REGISTRY:
        kind, _, target = c.evidence.partition(":")
        if kind != "pytest":
            continue
        path = CORE / target
        assert path.is_file(), f"{c.uri} : preuve absente ({target})"
        assert c.uri in path.read_text(), f"{target} ne nomme pas {c.uri}"


def test_removed_classes_are_never_announced():
    every = {uri for s in ("features", "tiles", "stac", "records") for uri in announced(s)}
    assert not (every & REMOVED_CLASSES)


def test_no_class_is_announced_twice_on_the_same_surface():
    for s in ("features", "tiles", "stac", "records"):
        assert len(announced(s)) == len(set(announced(s))), s
