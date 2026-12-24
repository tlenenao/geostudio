# SPDX-License-Identifier: Apache-2.0
"""Look propre à chaque app publiée : `look` du document, liste fermée contrôlée à l'écriture
(relecture tolérante : un look retiré plus tard devient un avertissement, pas une config
illisible), alignée sur les looks générés par le shell."""

import json
from pathlib import Path

import pytest

from app.configs.document_validation import document_warnings
from app.configs.schemas import APP_LOOKS, BuilderConfig, app_config_json_schema

REPO = Path(__file__).resolve().parents[2]
_LAYOUT = {"type": "grid", "items": []}


def _app(**extra) -> BuilderConfig:
    return BuilderConfig.model_validate({"kind": "app", "layout": _LAYOUT, **extra})


@pytest.mark.parametrize("look", APP_LOOKS)
def test_known_looks_are_accepted(look):
    config = _app(look=look)
    assert config.look == look
    assert document_warnings(config) == []


def test_look_is_optional_and_round_trips():
    assert _app().look is None
    assert _app(look="nordique").model_dump(mode="json")["look"] == "nordique"


@pytest.mark.parametrize("look", ["aurore", "tenant-acme", "", "Bento"])
def test_unknown_look_is_rejected_at_write(look):
    assert document_warnings(_app(look=look)) == [f"look: unknown look '{look}'"]


def test_look_must_be_a_string():
    with pytest.raises(ValueError):
        _app(look=3)


def test_published_schema_lists_the_closed_set():
    prop = app_config_json_schema()["properties"]["look"]
    enum = next(s["enum"] for s in prop["anyOf"] if "enum" in s)
    assert enum == list(APP_LOOKS)


def test_looks_match_the_shell_generated_looks():
    # Mêmes looks que shell/src/lib/theme.ts (LOOKS = clés de resolved.json) + la marque du tenant.
    resolved = json.loads(
        (REPO / "shell/src/styles/tokens/build/resolved.json").read_text(encoding="utf-8")
    )
    assert set(APP_LOOKS) == set(resolved) | {"tenant"}


@pytest.fixture
def client(core_db, monkeypatch):
    from fastapi.testclient import TestClient

    from app.db import init_db, make_engine
    from app.main import create_app

    monkeypatch.setenv("CORE_AUTH_MODE", "mock")
    init_db(make_engine(core_db))
    c = TestClient(create_app())
    c.headers["Authorization"] = "Bearer mock:alice"
    return c


def test_look_round_trips_through_the_routes_and_unknown_is_422(client):
    body = {"kind": "app", "layout": _LAYOUT, "look": "terroir"}
    created = client.post("/v1/configs", json={"title": "t", "config": body})
    assert created.status_code == 201, created.text
    item_id = created.json()["itemId"]
    doc = client.get(f"/v1/configs/by-item/{item_id}").json()["config"]
    assert doc["look"] == "terroir"
    r = client.put(f"/v1/configs/by-item/{item_id}", json={**doc, "look": "aurore"})
    assert r.status_code == 422
    assert "unknown look 'aurore'" in r.text
    r = client.put(f"/v1/configs/by-item/{item_id}", json={**doc, "look": "tenant"})
    assert r.status_code == 200, r.text
    assert r.json()["config"]["look"] == "tenant"
