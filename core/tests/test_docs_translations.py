# SPDX-License-Identifier: Apache-2.0
"""D2 / QDC-13 : README, démarrage, déploiement (et montée de version) existent en EN avec la
même structure que le FR — une commande changée d'un côté sans l'autre fait échouer."""

import pathlib
import re

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
PAIRS = [
    ("README.md", "README.en.md"),
    ("docs/guides/demarrage.md", "docs/guides/demarrage.en.md"),
    ("docs/guides/deploiement.md", "docs/guides/deploiement.en.md"),
    ("docs/guides/montee-de-version.md", "docs/guides/montee-de-version.en.md"),
]
# Liens de bascule de langue : par construction différents d'un côté à l'autre.
SWITCH = {"README.md", "README.en.md"}


def _shape(text: str) -> tuple:
    headings = [len(m) for m in re.findall(r"^(#+) ", text, flags=re.M)]
    blocks = re.findall(r"```(?:bash|sh|shell)\n(.*?)```", text, flags=re.S)
    # Les commentaires de fin de ligne se traduisent ; seules les commandes doivent être identiques.
    code = [re.sub(r"[ \t]+#.*$", "", b, flags=re.M) for b in blocks]
    links = sorted(set(re.findall(r"\]\((?!https?:)([^)#\s]+)", text)) - SWITCH)
    return headings, code, links


@pytest.mark.parametrize(("fr", "en"), PAIRS)
def test_translation_has_the_same_shape(fr, en):
    a, b = (REPO / fr).read_text(encoding="utf-8"), (REPO / en).read_text(encoding="utf-8")
    ha, ca, la = _shape(a)
    hb, cb, lb = _shape(b)
    assert ha == hb, "titres différents"
    assert ca == cb, "blocs de commandes différents"
    assert [x.replace(".en.md", ".md") for x in lb] == la, "liens relatifs différents"


def test_readme_links_both_languages():
    assert "README.en.md" in (REPO / "README.md").read_text(encoding="utf-8")
    assert "README.md" in (REPO / "README.en.md").read_text(encoding="utf-8")


# D03 / V12 : contributeur opérationnel en 30 min — une commande stack, une commande tests
# du module, dans les deux README ; toute cible `make` citée par la doc existe dans le Makefile.
CONTRIBUTOR_PATH = ["make setup", "make test-db", "make test-core MOD=items", "make stack"]
MAKE_DOCS = [
    "README.md",
    "README.en.md",
    "CONTRIBUTING.md",
    "docs/guides/demarrage.md",
    "docs/guides/demarrage.en.md",
    ".devcontainer/devcontainer.json",
]


@pytest.mark.parametrize("readme", ["README.md", "README.en.md"])
def test_readme_has_the_30_minute_contributor_path(readme):
    code = "\n".join(_shape((REPO / readme).read_text(encoding="utf-8"))[1])
    missing = [cmd for cmd in CONTRIBUTOR_PATH if cmd not in code]
    assert not missing, f"{readme} : parcours contributeur incomplet, manque {missing}"


def test_documented_make_targets_exist():
    makefile = (REPO / "Makefile").read_text(encoding="utf-8")
    targets = set(re.findall(r"^([a-z][a-z-]*):", makefile, re.M))
    used = r"(?:`|&& |^)make ([a-z][a-z-]*)"
    unknown = {
        f"{doc}: make {t}"
        for doc in MAKE_DOCS
        for t in re.findall(used, (REPO / doc).read_text(encoding="utf-8"), re.M)
        if t not in targets
    }
    assert not unknown, f"cibles make inexistantes : {sorted(unknown)}"
