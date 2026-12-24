# SPDX-License-Identifier: Apache-2.0
"""Évaluation d'un lot de règles CEL (`constraint` + `batch`) sur toutes les entités d'une
collection (ARC-14). Lecture par pages keyset sous `rls_scope` : mémoire O(page), masquage GAP-22 du
demandeur jamais contourné."""

import dataclasses
from collections.abc import Callable

from sqlalchemy.orm import Session

from app.collections.introspection import TableInfo
from app.features import repository as features_repo
from app.features.cel_rules import RuleNotApplicable, evaluate
from app.features.rls import rls_scope

PAGE_SIZE = 1000
SAMPLE_MAX = 1000
CHECKED_KINDS = ("constraint", "batch")


# Écart (en points) sous lequel deux scores successifs sont tenus pour égaux.
TREND_TOLERANCE = 0.1


class Cancelled(Exception):
    pass


def quality_score(*, checked: int, failing: int) -> float | None:
    """Part (en %) des entités qui ne violent aucune règle ; None sans entité contrôlée.
    Une règle non applicable (erreur d'évaluation) n'est pas une violation."""
    if checked == 0:
        return None
    return round(100 * (checked - failing) / checked, 1)


def quality_trend(scores: list[float]) -> str | None:
    """ "up" | "down" | "stable" entre les deux derniers scores (ordre chronologique)."""
    if len(scores) < 2:
        return None
    delta = scores[-1] - scores[-2]
    if abs(delta) <= TREND_TOLERANCE:
        return "stable"
    return "up" if delta > 0 else "down"


def run_batch(
    session: Session,
    info: TableInfo,
    *,
    tenant_id: str,
    masked: bool,
    should_cancel: Callable[[], bool] | None = None,
) -> tuple[int, dict, list, int]:
    """(entités contrôlées, résumé par règle, échantillon de violations, entités en
    violation d'au moins une règle). `info` porte les
    règles (`with_attribute_rules`) ; les entités ne sont jamais modifiées."""
    rules = [r for r in info.rules if r["kind"] in CHECKED_KINDS]
    summary = {
        r["id"]: {"message": r["message"], "kind": r["kind"], "violations": 0, "errors": 0}
        for r in rules
    }
    sample: list[dict] = []
    checked = 0
    failing = 0
    if not rules:
        return 0, summary, sample, 0
    # Les règles ne lisent que les attributs : pas de géométrie à décoder (la route refuse
    # d'ailleurs les lecteurs sous limite géographique, GAP-27).
    read_info = dataclasses.replace(info, geometry_column=None, geometry_type=None)
    cursor = None
    while True:
        with rls_scope(session, tenant_id, masked=masked, geo_limits={}):
            page = features_repo.select_features(
                session, read_info, limit=PAGE_SIZE, offset=0, after=cursor, count_mode="none"
            )
        for feature in page.features:
            props = feature["properties"]
            violated = False
            for rule in rules:
                try:
                    ok = evaluate(info, rule["expression"], props)
                except RuleNotApplicable:
                    summary[rule["id"]]["errors"] += 1
                    continue
                if ok is False:
                    violated = True
                    summary[rule["id"]]["violations"] += 1
                    if len(sample) < SAMPLE_MAX:
                        sample.append(
                            {
                                "fid": feature["id"],
                                "ruleId": rule["id"],
                                "field": rule.get("field") or "",
                                "message": rule["message"],
                            }
                        )
            failing += violated
        checked += len(page.features)
        cursor = page.next_cursor
        if cursor is None:
            return checked, summary, sample, failing
        if should_cancel is not None and should_cancel():
            raise Cancelled
