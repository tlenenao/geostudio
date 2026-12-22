# SPDX-License-Identifier: Apache-2.0
"""ADR 0044 § 3 bis : privilège déclaratif (`RequirePrivilege`) et `x-required-privilege`."""

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.auth.dependency import get_current_user
from app.bootstrap.errors import register_exception_handlers
from app.bootstrap.openapi import install_openapi
from app.db import get_session
from app.roles import guards
from app.roles.guards import PrivilegeCheckedInHandler, RequireAnyPrivilege, RequirePrivilege
from app.users.models import User


def _app() -> FastAPI:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/one", dependencies=[Depends(RequirePrivilege("data.manage"))])
    def one() -> dict:
        return {}

    @app.get("/any", dependencies=[Depends(RequireAnyPrivilege("a.x", "b.y"))])
    def any_() -> dict:
        return {}

    @app.get("/dyn", dependencies=[Depends(PrivilegeCheckedInHandler())])
    def dyn(user: User = Depends(get_current_user)) -> dict:
        return {}

    @app.get("/none")
    def none() -> dict:
        return {}

    install_openapi(app, "0.0.0")
    app.dependency_overrides[get_session] = lambda: None
    app.dependency_overrides[get_current_user] = lambda: User(tenant_id=1, role_id=None)
    return app


def test_x_required_privilege_is_derived_from_dependencies():
    paths = _app().openapi()["paths"]
    assert paths["/one"]["get"]["x-required-privilege"] == "data.manage"
    assert paths["/any"]["get"]["x-required-privilege"] == {"anyOf": ["a.x", "b.y"]}
    assert paths["/dyn"]["get"]["x-required-privilege"] == "dynamic"
    assert "x-required-privilege" not in paths["/none"]["get"]
    # Le privilège implique l'authentification ; il n'entre pas dans `security`.
    assert paths["/one"]["get"]["security"] == [{"bearerAuth": []}]


def test_require_privilege_enforces_the_same_403(monkeypatch):
    held: set[str] = set()
    monkeypatch.setattr(guards, "has_privilege", lambda _s, _u, p: p in held)
    client = TestClient(_app())

    denied = client.get("/one")
    assert denied.status_code == 403
    assert denied.json()["code"] == "privilege_required"
    assert client.get("/any").status_code == 403

    held.update({"data.manage", "b.y"})
    assert client.get("/one").status_code == 200
    assert client.get("/any").status_code == 200


def test_guard_shares_the_handler_session(monkeypatch):
    """Même clé de cache que `Depends(get_session, scope="function")` des handlers : la garde
    ne doit pas ouvrir une seconde session (connexion) par requête."""
    seen: list[object] = []
    monkeypatch.setattr(guards, "has_privilege", lambda s, _u, _p: seen.append(s) or True)
    app = FastAPI()

    @app.get("/x", dependencies=[Depends(RequirePrivilege("data.manage"))])
    def x(session: object = Depends(get_session, scope="function")) -> dict:
        seen.append(session)
        return {}

    app.dependency_overrides[get_session] = object
    app.dependency_overrides[get_current_user] = lambda: User(tenant_id=1, role_id=None)
    assert TestClient(app).get("/x").status_code == 200
    assert len(seen) == 2 and seen[0] is seen[1]
