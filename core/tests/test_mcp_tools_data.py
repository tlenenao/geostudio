# SPDX-License-Identifier: Apache-2.0
"""GEO-15 : boucle agent « données » — créer une collection, l'exporter, chercher en STAC."""

import pytest

from tests.test_mcp_tools_create import call_tool, call_tool_expecting_error  # noqa: F401
from tests.test_mcp_tools_query_features import (  # noqa: F401
    _register_incidents_collection,
    _register_incidents_collection_with_sensitive_salary,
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


def _no_defer(monkeypatch):
    from app.dataexport import routes as dataexport_routes

    monkeypatch.setattr(dataexport_routes, "defer_export", lambda job_id, tenant_id: None)


def _job(app_client, job_id):  # noqa: F811
    from app.dataexport.models import CollectionExportJob

    with app_client.session_factory() as s:
        job = s.get(CollectionExportJob, job_id)
        return job.masked, job.query


def test_export_by_a_non_owner_without_privilege_is_masked(app_client, monkeypatch):  # noqa: F811
    """Suivi revue t10 : collection d'un tiers, colonne sensible, appelant sans
    data.view_sensitive — le job d'export est masqué."""
    _no_defer(monkeypatch)
    _set_role(app_client, "creator")
    with app_client:
        cid = _register_incidents_collection_with_sensitive_salary(app_client)
        res = call_tool(app_client, "export_collection", {"collectionId": cid})
    assert _job(app_client, res["jobId"]) == (True, {})


def test_export_with_a_bbox_restricts_the_job(app_client, monkeypatch):  # noqa: F811
    _no_defer(monkeypatch)
    with app_client:
        cid = _register_incidents_collection(app_client)
        res = call_tool(
            app_client, "export_collection", {"collectionId": cid, "bbox": [2, 48, 3, 49]}
        )
        err = call_tool_expecting_error(
            app_client, "export_collection", {"collectionId": cid, "bbox": [2, 48, 3, 999]}
        )
    assert _job(app_client, res["jobId"])[1] == {"bbox": [2.0, 48.0, 3.0, 49.0]}
    assert "[400]" in err


@pytest.fixture()
def one_job_per_minute(monkeypatch):
    from app.ratelimit import limiter

    # Doit précéder `app_client` : le limiteur copie _BUDGETS à sa création (register).
    monkeypatch.setitem(limiter._BUDGETS, "jobs", 1)


def test_export_is_rate_limited_on_the_jobs_budget(one_job_per_minute, app_client, monkeypatch):  # noqa: F811
    _no_defer(monkeypatch)
    with app_client:
        cid = _register_incidents_collection(app_client)
        call_tool(app_client, "export_collection", {"collectionId": cid})
        err = call_tool_expecting_error(app_client, "export_collection", {"collectionId": cid})
    assert "[429]" in err


def test_jobs_budget_is_shared_with_rest_under_postgres(one_job_per_minute, monkeypatch, request):
    """P6 : backend Postgres — un export REST (même clé `user:<id>`, même groupe, même table)
    épuise le budget de l'outil MCP."""
    import os

    from sqlalchemy import text

    from app.ratelimit.limiter import PgRateLimiter, shared_engine

    monkeypatch.setenv("CORE_RATELIMIT_BACKEND", "postgres")
    monkeypatch.setenv("DATABASE_URL", os.environ["CORE_TEST_DATABASE_URL"])
    client = request.getfixturevalue("app_client")
    _no_defer(monkeypatch)
    engine = shared_engine()
    assert engine is not None
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM rate_limit_counters WHERE grp = 'jobs'"))
    assert PgRateLimiter(engine).allow(f"user:{client.mock_user.id}", "jobs")  # « REST »
    with client:
        cid = _register_incidents_collection(client)
        err = call_tool_expecting_error(client, "export_collection", {"collectionId": cid})
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM rate_limit_counters WHERE grp = 'jobs'"))
    assert "[429]" in err


@pytest.fixture()
def one_discovery_per_minute(monkeypatch):
    from app.ratelimit import limiter

    monkeypatch.setitem(
        limiter._BUDGETS, "discovery", 1
    )  # avant `app_client` (copie à la création)


def test_search_stac_is_rate_limited_on_the_discovery_budget(one_discovery_per_minute, app_client):  # noqa: F811
    """REV-571 : sans consume_budget l'outil MCP contournait le budget de GET /stac/search."""
    with app_client:
        call_tool(app_client, "search_stac", {"limit": 1})
        err = call_tool_expecting_error(app_client, "search_stac", {"limit": 1})
    assert "[429]" in err


def test_search_stac_includes_the_raster_collection_when_enabled(app_client, monkeypatch):  # noqa: F811
    """Suivi revue t10 : comme GET /stac/search, la source raster est interrogée si la
    capacité est active (aucun raster ici : la recherche aboutit, rien de plus)."""
    from app.raster import stac as raster_stac

    calls = []
    real = raster_stac.RasterStacCatalog.items

    def spy(self, *a, **kw):
        calls.append(kw.get("bbox"))
        return real(self, *a, **kw)

    monkeypatch.setenv("CORE_RASTER_ENABLED", "true")
    monkeypatch.setattr(raster_stac.RasterStacCatalog, "items", spy)
    with app_client:
        res = call_tool(app_client, "search_stac", {"limit": 5})
    assert res["type"] == "FeatureCollection" and calls == [None]


# --- REV-545 : get_export — statut + contenu borné inline, jamais d'URL présignée ---


class _FakeS3:
    def __init__(self, body: bytes):
        self.body = body

    def head_object(self, Bucket, Key):  # noqa: N803
        return {"ContentLength": len(self.body)}

    def get_object(self, Bucket, Key):  # noqa: N803
        import io

        return {"Body": io.BytesIO(self.body)}


def _finished_export(app_client, monkeypatch, fmt="geojson", cid=None):  # noqa: F811
    from app.dataexport.models import CollectionExportJob

    _no_defer(monkeypatch)
    cid = cid or _register_incidents_collection(app_client)
    res = call_tool(app_client, "export_collection", {"collectionId": cid, "format": fmt})
    with app_client.session_factory() as s:
        job = s.get(CollectionExportJob, res["jobId"])
        job.status, job.result_key, job.filename = "done", "k/x", f"x.{fmt}"
        s.commit()
    return cid, res["jobId"]


def test_get_export_returns_bounded_inline_content(app_client, monkeypatch):  # noqa: F811
    from app.mcp.tools import data_tools

    monkeypatch.setattr(data_tools, "s3_client_from_env", lambda: _FakeS3(b'{"a": 1}'))
    with app_client:
        cid, job_id = _finished_export(app_client, monkeypatch)
        res = call_tool(app_client, "get_export", {"collectionId": cid, "jobId": job_id})
    assert res["status"] == "done" and res["content"] == '{"a": 1}'
    assert "resultUrl" not in res and "http" not in str(res)


def test_get_export_does_not_inline_a_large_or_binary_file(app_client, monkeypatch):  # noqa: F811
    from app.mcp.tools import data_tools

    monkeypatch.setattr(data_tools, "s3_client_from_env", lambda: _FakeS3(b"x" * 10))
    monkeypatch.setattr(data_tools, "EXPORT_INLINE_MAX_BYTES", 5)
    with app_client:
        cid, job_id = _finished_export(app_client, monkeypatch)
        big = call_tool(app_client, "get_export", {"collectionId": cid, "jobId": job_id})
        monkeypatch.setattr(data_tools, "EXPORT_INLINE_MAX_BYTES", 1000)
        _, job2 = _finished_export(app_client, monkeypatch, fmt="gpkg", cid=cid)
        binary = call_tool(app_client, "get_export", {"collectionId": cid, "jobId": job2})
    assert big["content"] is None and "statusPath" in big["note"]
    assert binary["content"] is None and "binary" in binary["note"]


def test_get_export_unknown_job_is_not_found(app_client):  # noqa: F811
    with app_client:
        cid = _register_incidents_collection(app_client)
        err = call_tool_expecting_error(
            app_client, "get_export", {"collectionId": cid, "jobId": "nope"}
        )
    assert "not found" in err
