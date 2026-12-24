# SPDX-License-Identifier: Apache-2.0
"""AUD-111 : la garde de licences refuse GPL/AGPL et LGPL non déclarée."""

from scripts.check_licenses import violations


def test_gpl_and_undeclared_lgpl_are_refused_but_permissive_pass():
    dists = [
        ("a", "MIT"),
        ("b", "AGPL-3.0-or-later"),
        ("c", "LGPL-3.0-only"),
        ("d", "GNU General Public License v2 (GPLv2)"),
        ("e", "Apache-2.0"),
    ]
    out = violations(dists, {})
    assert [v.split(":")[0] for v in out] == ["b", "c", "d"]
    assert violations(dists, {"c": "lien dynamique"}) == [v for v in out if not v.startswith("c")]


def test_non_open_source_licenses_are_refused_and_permissive_or_branch_passes():
    dists = [
        ("sspl", "SSPL-1.0"),
        ("busl", "BUSL-1.1"),
        ("elastic", "Elastic-2.0"),
        ("cc", "Apache-2.0 WITH Commons-Clause"),
        ("dual", "MIT OR GPL-3.0-or-later"),
        ("both", "GPL-2.0-only AND MIT"),
    ]
    out = [v.split(":")[0] for v in violations(dists, {})]
    assert out == ["both", "busl", "cc", "elastic", "sspl"]


def test_report_counts_licenses_and_lists_undeclared():
    from scripts.check_licenses import report

    text = report([("a", "MIT"), ("b", "MIT"), ("c", ""), ("d", "Apache-2.0")])
    assert text.splitlines()[:3] == ["2  MIT", "1  Apache-2.0", "1  inconnue"]
    assert "sans licence déclarée : c" in text
