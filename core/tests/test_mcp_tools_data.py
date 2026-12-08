# SPDX-License-Identifier: Apache-2.0
"""GEO-15 : boucle agent « données » — créer une collection, l'exporter, chercher en STAC."""

import pytest

from tests.test_mcp_tools_create import call_tool, call_tool_expecting_error  # noqa: F401
from tests.test_mcp_tools_query_features import (  # noqa: F401
    _register_incidents_collection,
    app_client,
)

pytestmark = pytest.mark.postgis


def _set_role(app_client, key):  # noqa: F811
    from app.roles.repository import ensure_built_in_roles

    with app_client.session_factory() as s:
        user = s.merge(app_client.mock_user)
        user.role_id, user.is_admin = (
            ensure_built_in_roles(s, tenant_id=user.tenant_id)[key].id,
            False,
        )
        s.commit()


def test_create_collection_then_write_into_it(app_client):  # noqa: F811
    _set_role(app_client, "creator")
    with app_client:
        col = call_tool(
            app_client,
            "create_collection",
            {
                "title": "Signalements",
                "columns": [{"name": "titre", "sqlType": "text"}],
                "geometryType": "Point",
            },
        )
        created = call_tool(
            app_client,
            "create_feature",
            {
                "collectionId": col["id"],
                "feature": {
                    "type": "Feature",
                    "properties": {"titre": "x"},
                    "geometry": {"type": "Point", "coordinates": [2, 48]},
                },
            },
        )
    assert col["title"] == "Signalements" and created["id"]


def test_reader_cannot_create_a_collection(app_client):  # noqa: F811
    _set_role(app_client, "reader")
    with app_client:
        err = call_tool_expecting_error(app_client, "create_collection", {"title": "X"})
    assert "data.manage" in err


def test_export_collection_returns_a_job(app_client, monkeypatch):  # noqa: F811
    from app.dataexport import routes as dataexport_routes

    monkeypatch.setattr(dataexport_routes, "defer_export", lambda job_id, tenant_id: None)
    with app_client:
        cid = _register_incidents_collection(app_client)
        res = call_tool(app_client, "export_collection", {"collectionId": cid, "format": "geojson"})
    assert res["jobId"] and res["statusPath"].endswith(res["jobId"])


def test_export_collection_refuses_above_the_ceiling(app_client, monkeypatch):  # noqa: F811
    from app.mcp.tools import data_tools

    monkeypatch.setattr(data_tools, "export_job_max", lambda fmt=None: 0)
    with app_client:
        cid = _register_incidents_collection(app_client)
        err = call_tool_expecting_error(
            app_client, "export_collection", {"collectionId": cid, "format": "geojson"}
        )
    assert "413" in err or "too many" in err


def test_search_stac_finds_the_public_collection_items(app_client):  # noqa: F811
    with app_client:
        cid = _register_incidents_collection(app_client)
        res = call_tool(app_client, "search_stac", {"collections": [cid], "limit": 5})
    assert res["type"] == "FeatureCollection" and len(res["features"]) == 1
