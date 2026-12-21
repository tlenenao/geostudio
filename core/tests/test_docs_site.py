# SPDX-License-Identifier: Apache-2.0
"""QDC-14 : le site de doc ne publie que des pages existantes, jamais le récit interne."""

import pathlib
import re

REPO = pathlib.Path(__file__).resolve().parents[2]
CONFIG = (REPO / "mkdocs.yml").read_text(encoding="utf-8")


def test_every_nav_entry_exists():
    pages = re.findall(r":\s*([\w./-]+\.md)\s*$", CONFIG, flags=re.M)
    assert pages, "nav vide"
    missing = [p for p in pages if not (REPO / "docs" / p).exists()]
    assert not missing, missing


def test_internal_narrative_is_excluded():
    for folder in (
        "superpowers/",
        "revue/",
        "archive/",
        "vision/",
        "design/",
        "ops/",
        "runbooks/",
        "securite/",
    ):
        assert folder in CONFIG, f"{folder} doit figurer dans exclude_docs"


def test_tool_versions_are_pinned_once():
    script = (REPO / "scripts/docs/build.sh").read_text(encoding="utf-8")
    assert re.search(r"mkdocs-material==\d", script) and re.search(r"mike==\d", script)
    assert re.search(r"mkdocs-static-i18n==\d", script)
    assert "==" not in (REPO / ".github/workflows/docs.yml").read_text(encoding="utf-8")


def test_published_links_point_to_the_published_branch():
    assert "edit/main/" in CONFIG and "edit/dev/" not in CONFIG
    for md in (REPO / "docs/guides").glob("*.md"):
        assert "blob/dev/" not in md.read_text(encoding="utf-8"), md.name


def test_prerelease_tags_do_not_move_the_latest_alias():
    script = (REPO / "scripts/docs/build.sh").read_text(encoding="utf-8")
    assert "set-default" in script
    # tout suffixe de pré-version (-rc, -beta, -alpha…) : motif *-*, avant la pose de l'alias
    assert script.index("*-*)") < script.index("--update-aliases")
    assert "*-*)" in (REPO / ".github/workflows/docs.yml").read_text(encoding="utf-8")
