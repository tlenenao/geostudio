# SPDX-License-Identifier: Apache-2.0
"""UX-05 : jeux d'exemple chargés depuis l'UI, idempotents par tenant, gardés et audités."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import db
from app.audit.models import AuditLog
from app.auth.dependency import get_current_user
from app.collections.models import Collection
from app.db import make_engine, make_session_factory, request_scoped_session
from app.main import create_app
from app.roles.repository import ensure_built_in_roles
from app.starter.models import SampleDataset
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user
from scripts.build_samples import OUT, render

pytestmark = pytest.mark.postgis


def test_versioned_files_are_the_generator_output():
    for name, text in render().items():
        assert (OUT / f"{name}.geojson").read_text(encoding="utf-8") == text


@pytest.fixture()
def env(core_db):
    factory = make_session_factory(make_engine(core_db))
    with factory() as s:
        tenant = get_or_create_default_tenant(s)
        users = {
            name: get_or_create_user(
                s,
                tenant_id=tenant.id,
                oidc_sub=name,
                username=name,
                email=None,
                first_name="",
                last_name="",
                **kw,
            )
            for name, kw in (
                ("creator", {"bootstrap_admin": True}),
                ("creator2", {}),
                ("reader", {}),
            )
        }
        # conftest pose CORE_DEFAULT_ROLE=creator : le Lecteur est assigné explicitement.
        users["reader"].role_id = ensure_built_in_roles(s, tenant_id=tenant.id)["reader"].id
        s.commit()
    app = create_app()

    def override_session():
        with request_scoped_session(factory) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    client = TestClient(app)

    def as_user(name):
        app.dependency_overrides[get_current_user] = lambda: users[name]

    return client, as_user, factory


def test_list_then_load_is_idempotent_and_audited(env):
    client, as_user, factory = env
    as_user("creator")
    listed = client.get("/v1/samples").json()
    assert {s["id"] for s in listed} == {"communes", "incidents", "chantiers"}
    assert all(s["loaded"] is False for s in listed)

    first = client.post("/v1/samples/incidents/load")
    assert first.status_code == 200, first.text
    again = client.post("/v1/samples/incidents/load")
    assert again.json() == first.json()
    body = first.json()
    assert body["sampleId"] == "incidents" and body["mapItemId"]

    with factory() as s:
        col = s.get(Collection, body["collectionId"])
        assert col.feature_count == 240
        assert s.scalar(select(func.count()).select_from(SampleDataset)) == 1
        actions = s.scalars(select(AuditLog.action).where(AuditLog.object_type == "sample")).all()
        assert actions == ["sample.load"]
    assert {s["id"]: s["loaded"] for s in client.get("/v1/samples").json()}["incidents"] is True


def test_unknown_sample_is_404_and_reader_is_403(env):
    client, as_user, _ = env
    as_user("creator")
    assert client.post("/v1/samples/nope/load").status_code == 404
    as_user("reader")
    assert client.post("/v1/samples/incidents/load").status_code == 403


def test_each_creator_loads_their_own_readable_copy(env):
    client, as_user, factory = env
    as_user("creator")
    first = client.post("/v1/samples/communes/load").json()
    as_user("creator2")
    assert {s["id"]: s["loaded"] for s in client.get("/v1/samples").json()}["communes"] is False
    second = client.post("/v1/samples/communes/load").json()
    assert second["collectionId"] != first["collectionId"]
    assert client.post("/v1/samples/communes/load").json() == second
    # les ids rendus sont lisibles par leur propriétaire (item carte privé au 1er créateur)
    assert client.get(f"/v1/items/{second['mapItemId']}").status_code == 200
    assert client.get(f"/v1/items/{first['mapItemId']}").status_code in (403, 404)
    with factory() as s:
        assert s.scalar(select(func.count()).select_from(SampleDataset)) == 2
