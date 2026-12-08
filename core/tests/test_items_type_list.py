# SPDX-License-Identifier: Apache-2.0
"""UX-09 : le type visible « App » couvre app, dashboard et site (filtre multi-type)."""

from fastapi.testclient import TestClient

from app import db
from app.auth.dependency import get_current_user
from app.db import make_engine, make_session_factory, request_scoped_session
from app.items import repository as items_repo
from app.main import create_app
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user


def test_type_accepts_a_comma_separated_list(core_db):
    factory = make_session_factory(make_engine(core_db))
    with factory() as s:
        tenant = get_or_create_default_tenant(s)
        alice = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="alice",
            username="alice",
            email=None,
            first_name="",
            last_name="",
            bootstrap_admin=True,
        )
        for kind in ("app", "dashboard", "site", "map"):
            items_repo.create_item(
                s,
                tenant_id=tenant.id,
                owner_id=alice.id,
                resource_type=kind,
                title=kind,
                **({"slug": "mon-site"} if kind == "site" else {}),
            )
        s.commit()
    app = create_app()

    def override_session():
        with request_scoped_session(factory) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    app.dependency_overrides[get_current_user] = lambda: alice
    client = TestClient(app)
    body = client.get("/v1/items", params={"type": "app,dashboard,site", "pageSize": 50}).json()
    assert sorted(i["resourceType"] for i in body["items"]) == ["app", "dashboard", "site"]
    single = client.get("/v1/items", params={"type": "map"}).json()
    assert [i["resourceType"] for i in single["items"]] == ["map"]
    facets = client.get("/v1/items/facets", params={"type": "app,dashboard,site"})
    assert facets.status_code == 200
