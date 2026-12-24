# SPDX-License-Identifier: Apache-2.0
"""REV-449 (ASVS V2.2.1) : tout corps de requête JSON refuse les champs inconnus et borne ses
chaînes. Porte sur le contrat publié (tous flags allumés) : un nouveau modèle d'entrée qui
hérite de pydantic.BaseModel au lieu d'app.input_model.InputModel la fait échouer."""

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.input_model import DEFAULT_STR_MAX_LENGTH, InputModel
from app.main import create_app
from scripts.export_openapi import contract_env

# Documents de config : base propre (app.configs.schemas.BaseModel), clés inconnues refusées
# à l'écriture par validateur, tolérées à la relecture ; chaînes bornées à l'écriture par
# app.configs.document_validation. Les sous-modèles partagés avec une route (AggregateRequestBody)
# restent soumis à la porte.
CONFIG_DOCUMENT_ROOT = "BuilderConfig"
SHARED_WITH_ROUTES = {"AggregateRequestBody", "AggregateMeasure"}


def _refs(node: object) -> set[str]:
    if isinstance(node, dict):
        if "$ref" in node:
            return {node["$ref"].rsplit("/", 1)[-1]}
        return set().union(*(_refs(v) for v in node.values())) if node else set()
    if isinstance(node, list):
        return set().union(*(_refs(v) for v in node)) if node else set()
    return set()


def _closure(roots: set[str], comps: dict) -> set[str]:
    seen: set[str] = set()
    todo = list(roots)
    while todo:
        name = todo.pop()
        if name not in seen:
            seen.add(name)
            todo.extend(_refs(comps[name]))
    return seen


def _unbounded_strings(node: object, path: str) -> list[str]:
    if isinstance(node, list):
        return [p for i, v in enumerate(node) for p in _unbounded_strings(v, f"{path}[{i}]")]
    if not isinstance(node, dict) or "$ref" in node:
        return []
    out = []
    if (
        node.get("type") == "string"
        and not {"maxLength", "enum", "const"} & node.keys()
        and node.get("format") not in {"date", "date-time", "uuid", "binary"}
    ):
        out.append(path)
    for key, sub in node.items():
        if key == "properties":
            out += [p for k, v in sub.items() for p in _unbounded_strings(v, f"{path}.{k}")]
        elif key in ("additionalProperties", "items", "prefixItems", "anyOf", "oneOf"):
            out += _unbounded_strings(sub, path)
    return out


@pytest.fixture()
def request_models(core_db) -> tuple[dict, set[str]]:
    with contract_env():
        schema = TestClient(create_app()).get("/openapi.json").json()
    comps = schema["components"]["schemas"]
    roots = {
        ref
        for ops in schema["paths"].values()
        for op in ops.values()
        if isinstance(op, dict)
        for ref in _refs(op.get("requestBody", {}).get("content", {}).get("application/json", {}))
    }
    config_tree = _closure({CONFIG_DOCUMENT_ROOT}, comps) - SHARED_WITH_ROUTES
    return comps, _closure(roots, comps) - config_tree


def test_request_bodies_forbid_unknown_fields(request_models):
    comps, names = request_models
    assert len(names) > 100  # la porte voit bien les corps de requête
    lax = sorted(
        n
        for n in names
        if comps[n].get("type") == "object" and comps[n].get("additionalProperties") is not False
    )
    assert lax == []


def test_request_bodies_bound_their_strings(request_models):
    comps, names = request_models
    unbounded = sorted(p for n in names for p in _unbounded_strings(comps[n], n))
    assert unbounded == []


def test_input_model_rejects_unknown_and_overlong():
    class Body(InputModel):
        title: str

    with pytest.raises(ValidationError, match="extra_forbidden"):
        Body.model_validate({"title": "x", "ownerId": "intrus"})
    with pytest.raises(ValidationError, match="string_too_long"):
        Body(title="x" * (DEFAULT_STR_MAX_LENGTH + 1))
    assert Body.model_json_schema()["properties"]["title"]["maxLength"] == DEFAULT_STR_MAX_LENGTH


def test_published_bound_follows_the_model_bound():
    """Une base qui élargit `str_max_length` (secrets) publie la même borne qu'elle applique."""
    from pydantic import ConfigDict

    class Wide(InputModel):
        model_config = ConfigDict(str_max_length=16_384)
        token: str

    assert Wide(token="x" * 10_000).token
    assert Wide.model_json_schema()["properties"]["token"]["maxLength"] == 16_384
