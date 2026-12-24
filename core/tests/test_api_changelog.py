# SPDX-License-Identifier: Apache-2.0
"""X07 (V2) : journal public des changements d'API, une section oasdiff par version publiée."""

import runpy
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
C = runpy.run_path(str(REPO / "scripts/release/api_changelog.py"))

DIFF = "# API Changelog 0.1.0 vs. 0.2.0\n\n\n## API Changes\n\n### GET /v1/x\n-  endpoint added\n"


def test_only_final_release_tags_in_semver_order():
    tags = ["v0.10.0", "v0.2.0-rc1", "archive/foo", "v0.2.0", "v0.1.0", "v1.0.0-rc"]
    assert C["release_tags"](tags) == ["v0.1.0", "v0.2.0", "v0.10.0"]


def test_section_replaces_oasdiff_title_and_nests_headings():
    out = C["section"]("v0.2.0", "v0.1.0", DIFF)
    assert out.startswith("## v0.2.0 (depuis v0.1.0)\n")
    assert "API Changelog" not in out
    assert "\n### API Changes\n" in out and "\n#### GET /v1/x\n" in out


def test_first_release_has_no_diff():
    assert "Première version publiée" in C["section"]("v0.1.0", None, "")


def test_page_lists_newest_first():
    page = C["render"]([C["section"]("v0.1.0", None, ""), C["section"]("v0.2.0", "v0.1.0", DIFF)])
    assert page.startswith("# Journal des changements de l'API\n")
    assert page.index("## v0.2.0") < page.index("## v0.1.0")


def test_prepared_next_version_is_read_from_the_page():
    page = "# J\n\n## v0.7.0 (depuis v0.6.0)\n\n## v0.6.0 (depuis v0.2.0)\n"
    assert C["pending_version"](page, ["v0.2.0", "v0.6.0"]) == "v0.7.0"
    assert C["pending_version"](page, ["v0.6.0", "v0.7.0"]) is None
    assert C["pending_version"]("# J\n\n## v0.5.0 (x)\n", ["v0.6.0"]) is None
