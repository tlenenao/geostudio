# SPDX-License-Identifier: Apache-2.0
"""DATA-13 : un dataset porte un filtre de présentation, appliqué avec ses métriques."""

import pytest
from pydantic import ValidationError

from app.analytics.aggregate import AggregateMeasure, AggregateRequestBody, apply_dataset
from app.configs.schemas import DATASET_FILTER_RESERVED_KEYS, DatasetPayload
from app.features.routes import RESERVED_QUERY_PARAMS


def _ds(**kw):
    return DatasetPayload.model_validate({"source": "collection", "collectionId": "c1", **kw})


def test_dataset_filter_is_merged_and_wins():
    ds = _ds(filters={"statut": "ouvert"}, metrics={"n": {"agg": "count"}})
    req = AggregateRequestBody(
        measures=[AggregateMeasure(metric="n")], filters={"statut": "clos", "zone": "A"}
    )
    out = apply_dataset(req, ds)
    assert out.filters == {"statut": "ouvert", "zone": "A"}
    assert out.measures[0].agg == "count" and out.measures[0].label == "n"


def test_too_many_filters_are_refused():
    with pytest.raises(ValidationError):
        _ds(filters={f"c{i}": "x" for i in range(21)})


@pytest.mark.parametrize(
    "key", ["limit", "bbox", "groupBy", "nom__contains", "nom__ne", "a b", "sortby"]
)
def test_reserved_or_unsupported_keys_are_refused(key):
    with pytest.raises(ValidationError):
        _ds(filters={key: "x"})


@pytest.mark.parametrize("key", ["statut", "code__in", "annee__gte", "annee__lte"])
def test_supported_keys_are_accepted(key):
    assert _ds(filters={key: "1"}).filters == {key: "1"}


def test_reserved_list_covers_the_ogc_query_params():
    assert RESERVED_QUERY_PARAMS <= DATASET_FILTER_RESERVED_KEYS


def test_no_filter_keeps_the_request():
    req = AggregateRequestBody(filters={"zone": "A"})
    assert apply_dataset(req, _ds()).filters == {"zone": "A"}
