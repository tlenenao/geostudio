# SPDX-License-Identifier: Apache-2.0
"""K08 : score de qualité et tendance (fonctions pures)."""

from app.quality.runner import quality_score, quality_trend


def test_score_is_share_of_clean_entities():
    assert quality_score(checked=4, failing=2) == 50.0
    assert quality_score(checked=3, failing=1) == 66.7
    assert quality_score(checked=0, failing=0) is None


def test_trend_compares_last_two_scores_with_tolerance():
    assert quality_trend([]) is None
    assert quality_trend([80.0]) is None
    assert quality_trend([50.0, 75.0]) == "up"
    assert quality_trend([75.0, 50.0]) == "down"
    assert quality_trend([75.0, 75.05]) == "stable"
