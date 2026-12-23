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


def test_links_and_anchors_are_verified_by_the_strict_build():
    # M08 : en --strict, chaque avertissement fait échouer le build.
    block = CONFIG.split("validation:", 1)[1].split("\nmarkdown_extensions:", 1)[0]
    for key in ("not_found", "anchors", "absolute_links", "unrecognized_links"):
        assert re.search(rf"^\s+{key}: warn$", block, flags=re.M), key
    assert re.search(r"^strict: true$", CONFIG, flags=re.M)


def test_anchors_are_unicode_like_github():
    # une ancre accentuée (#fournisseur-llm-auto-hébergé-vllm) marche sur GitHub et sur le site
    assert "pymdownx.slugs.slugify" in CONFIG and "case: lower" in CONFIG


def test_links_to_excluded_pages_fail_the_build():
    script = (REPO / "scripts/docs/build.sh").read_text(encoding="utf-8")
    assert 'grep -q "excluded from the built site"' in script
    assert "set -euo pipefail" in script  # le build en échec n'est pas masqué par tee


def test_nav_never_points_to_an_excluded_folder():
    block = CONFIG.split("exclude_docs:", 1)[1].split("\ntheme:")[0]
    excluded = re.findall(r"^  ([\w-]+)/$", block, flags=re.M)
    pages = re.findall(r":\s*([\w./-]+\.md)\s*$", CONFIG, flags=re.M)
    bad = [p for p in pages if p.split("/", 1)[0] in excluded]
    assert not bad, bad


def test_site_is_versioned_and_searchable():
    assert re.search(r"^  - search$", CONFIG, flags=re.M)
    assert "provider: mike" in CONFIG
