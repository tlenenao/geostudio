# SPDX-License-Identifier: Apache-2.0
"""QDC-21 : score de mutation par module, plancher qui ne peut que monter."""

from scripts.mutation_scores import check, parse_results

# Format réel de `mutmut results --all true` (mutmut 3.10.0) : `    <nom>: <statut>`.
RESULTS = """\
    app.egress_guard.x_check_url__mutmut_1: killed
    app.egress_guard.x_check_url__mutmut_2: survived
    app.net_pin.x_pin__mutmut_1: killed
    app.net_pin.xǁPinnedǁconnect__mutmut_1: survived
    app.quotas.service.x_enforce__mutmut_3: timeout
    app.quotas.service.x_enforce__mutmut_4: no tests
"""


def test_parse_results_groups_by_module_and_counts_timeouts_as_killed():
    assert parse_results(RESULTS) == {
        "app.egress_guard": (1, 2),
        "app.net_pin": (1, 2),
        "app.quotas.service": (1, 2),
    }


def test_check_flags_modules_under_their_floor_and_missing_ones():
    scores = {"app.egress_guard": (1, 2), "app.net_pin": (1, 1)}
    thresholds = {"app.egress_guard": 0.6, "app.net_pin": 0.9, "app.quotas.service": 0.5}
    assert check(scores, thresholds) == [
        "app.egress_guard: 50.0 % < 60.0 %",
        "app.quotas.service: aucun mutant (module non muté ?)",
    ]
