# SPDX-License-Identifier: Apache-2.0
"""GEO-01 / ADR 0032 : une classe de conformité n'est annoncée que si une preuve la couvre."""

import json
import re
from pathlib import Path

from app.features.conformance import REGISTRY, REMOVED_CLASSES, announced

CORE = Path(__file__).resolve().parents[1]
REPO = CORE.parent
CI_SCRIPT = REPO / "scripts/ci/ogc-conformance.sh"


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
    every = {
        uri for s in ("features", "tiles", "stac", "records", "processes") for uri in announced(s)
    }
    assert not (every & REMOVED_CLASSES)


def test_no_class_is_announced_twice_on_the_same_surface():
    for s in ("features", "tiles", "stac", "records", "processes"):
        assert len(announced(s)) == len(set(announced(s))), s


def test_ets_and_stac_evidence_is_run_by_the_ci_script():
    script = CI_SCRIPT.read_text()
    for c in REGISTRY:
        kind, _, target = c.evidence.partition(":")
        if kind == "ets":
            assert f"run_ets {target} " in script, f"{c.uri} : ETS {target} jamais lancée en CI"
        if kind == "stac":
            assert f"--conformance {target}" in script, f"{c.uri} : stac {target} absent"


def test_ets_images_are_pinned_by_digest():
    for image in re.findall(r"ogccite/[a-z0-9-]+[^\s\"]*", CI_SCRIPT.read_text()):
        assert "@sha256:" in image, image


def test_wfs_t_is_out_of_scope_and_said_so():
    """I05 / ADR 0046 : WFS-T hors périmètre. La capacité WFS le déclare (contrainte FALSE, aucune
    opération Transaction) et la description de /conformance renvoie à OGC API Features Part 4."""
    from app.ows import wfs

    caps = wfs.capabilities("http://h/v1/ows/wfs", "t", [])
    assert '<ows:Operation name="Transaction">' not in caps
    assert (
        '<ows:Constraint name="ImplementsTransactionalWFS"><ows:NoValues/>'
        "<ows:DefaultValue>FALSE</ows:DefaultValue>"
    ) in caps
    # Spec committée (gardée fraîche par api-types-drift) : pas d'application montée sans base.
    spec = json.loads((CORE / "openapi.json").read_text())
    doc = spec["paths"]["/v1/conformance"]["get"]["description"]
    assert "WFS-T" in doc and "ADR 0046" in doc
    assert "ogcapi-features-4/1.0/conf/create-replace-delete" in doc
