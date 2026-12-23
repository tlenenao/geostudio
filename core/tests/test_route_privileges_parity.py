# SPDX-License-Identifier: Apache-2.0
"""ADR 0044 § 3 bis : parité entre les contrôles impératifs figés avant la migration
(`fixtures/route_privileges.txt`, `scripts/codemod_require_privilege.py --freeze`) et le
`x-required-privilege` dérivé ; et, route par route, un appelant sans privilège reçoit 403."""

import re
from collections import defaultdict
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.auth.dependency import get_current_user
from app.db import get_session
from app.main import create_app
from app.roles import guards
from app.users.models import User
from scripts.export_openapi import contract_env

FIXTURE = Path(__file__).parent / "fixtures" / "route_privileges.txt"


def _expected() -> dict[tuple[str, str], object]:
    grouped: dict[tuple[str, str], list[object]] = defaultdict(list)
    for line in FIXTURE.read_text().splitlines():
        method, path, privilege = line.split(" ")
        value: object = privilege
        if privilege.startswith("anyOf:"):
            value = {"anyOf": privilege.removeprefix("anyOf:").split(",")}
        grouped[(method, path)].append(value)
    return {k: v[0] if len(v) == 1 else {"allOf": v} for k, v in grouped.items()}


EXPECTED = _expected()


@pytest.fixture(scope="module")
def contract_app(test_db_url):
    # Même règle que tout create_app() des tests (test_postgres_only) ; la session est
    # ensuite remplacée par un objet inerte : la garde lève avant tout accès base.
    with contract_env():
        yield create_app()


def test_fixture_is_not_empty():
    assert len(EXPECTED) >= 60


def test_every_frozen_check_is_declared(contract_app):
    paths = contract_app.openapi()["paths"]
    derived = {key: paths[key[1]][key[0].lower()].get("x-required-privilege") for key in EXPECTED}
    assert derived == EXPECTED


@pytest.mark.parametrize(("method", "path"), sorted(EXPECTED), ids=" ".join)
def test_caller_without_the_privilege_gets_403(contract_app, monkeypatch, method, path):
    """Falsification par route : le privilège retiré à l'utilisateur de test → 403, avant
    tout accès au handler (la dépendance passe en tête, avant corps et chargements)."""
    monkeypatch.setattr(guards, "has_privilege", lambda *_: False)
    contract_app.dependency_overrides[get_session] = object
    contract_app.dependency_overrides[get_current_user] = lambda: User(
        id="u", tenant_id="t", role_id=None
    )
    try:
        url = re.sub(r"\{[^}]+\}", "1", path)
        response = TestClient(contract_app).request(method, url)
    finally:
        contract_app.dependency_overrides.clear()
    assert response.status_code == 403, response.text
    assert response.json()["code"] == "privilege_required"
