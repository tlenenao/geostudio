# SPDX-License-Identifier: Apache-2.0
"""GEO-01 : item-search conforme aux attentes de stac-api-validator (400, jamais 422/500)."""

import pytest

from tests.test_stac_search import env  # noqa: F401  (fixture)

BAD_DATETIMES = [
    "2020-01-01",  # date nue : pas un instant RFC 3339
    "2020-01-01T00:00:00",  # sans fuseau
    "2020-13-01T00:00:00Z",
    "../..",
    "2021-01-01T00:00:00Z/2020-01-01T00:00:00Z",  # début > fin
    "/",
]
GOOD_DATETIMES = [
    "2020-01-01T00:00:00Z",
    "2020-01-01t00:00:00z",
    "2020-01-01T00:00:00.123+02:00",
    "2020-01-01T00:00:00Z/..",
    "../2020-01-01T00:00:00Z",
    "2020-01-01T00:00:00Z/2020-12-31T23:59:59Z",
]


@pytest.mark.parametrize("value", BAD_DATETIMES)
def test_bad_datetime_is_400_get_and_post(env, value):  # noqa: F811
    _app, client = env
    assert client.get("/v1/stac/search", params={"datetime": value}).status_code == 400
    assert client.post("/v1/stac/search", json={"datetime": value}).status_code == 400


@pytest.mark.parametrize("value", GOOD_DATETIMES)
def test_good_datetime_is_200(env, value):  # noqa: F811
    _app, client = env
    assert client.get("/v1/stac/search", params={"datetime": value}).status_code == 200


@pytest.mark.parametrize("limit", ["0", "-1", "abc", "1.5"])
def test_bad_limit_is_400_not_422(env, limit):  # noqa: F811
    _app, client = env
    assert client.get("/v1/stac/search", params={"limit": limit}).status_code == 400
    assert (
        client.get("/v1/stac/collections/roads/items", params={"limit": limit}).status_code == 400
    )


def test_post_zero_or_negative_limit_is_400(env):  # noqa: F811
    _app, client = env
    assert client.post("/v1/stac/search", json={"limit": 0}).status_code == 400
    assert client.post("/v1/stac/search", json={"limit": -5}).status_code == 400


def test_limit_above_max_is_clamped_not_refused(env):  # noqa: F811
    _app, client = env
    assert client.get("/v1/stac/search", params={"limit": "100000"}).status_code == 200


def test_bbox_with_six_values_is_accepted_as_2d(env):  # noqa: F811
    _app, client = env
    assert client.get("/v1/stac/search", params={"bbox": "0,40,-10,2,46,10"}).status_code == 200
    assert client.post("/v1/stac/search", json={"bbox": [0, 40, -10, 2, 46, 10]}).status_code == 200


@pytest.mark.parametrize("bbox", [[0, 46, 2, 40], [0, -91, 2, 40], [0, 40, 2], [0, 40, 2, 46, 1]])
def test_bad_post_bbox_is_400(env, bbox):  # noqa: F811
    _app, client = env
    assert client.post("/v1/stac/search", json={"bbox": bbox}).status_code == 400


@pytest.mark.parametrize("limit", ["0", "-1", "abc"])
def test_collections_bad_limit_is_400(env, limit):  # noqa: F811
    _app, client = env
    assert client.get("/v1/stac/collections", params={"limit": limit}).status_code == 400


@pytest.mark.parametrize(
    "body", [{"limit": "abc"}, {"limit": 1.5}, {"bbox": ["a", 0, 1, 1]}, {"bbox": [0, 0, None, 1]}]
)
def test_post_non_numeric_limit_or_bbox_is_400(env, body):  # noqa: F811
    _app, client = env
    assert client.post("/v1/stac/search", json=body).status_code == 400


@pytest.mark.parametrize("offset", ["-1", "abc", "1.5"])
def test_bad_offset_is_400_not_422(env, offset):  # noqa: F811
    _app, client = env
    assert client.get("/v1/stac/collections", params={"offset": offset}).status_code == 400
    r = client.get("/v1/stac/collections/roads/items", params={"offset": offset})
    assert r.status_code == 400
