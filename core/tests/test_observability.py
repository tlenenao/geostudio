# SPDX-License-Identifier: Apache-2.0
import json
import logging

from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider as SDKTracerProvider

from app import observability


def test_build_tracer_provider_without_endpoint_has_no_span_processor():
    provider = observability._build_tracer_provider(Resource.create({"service.name": "x"}), None)
    assert provider._active_span_processor._span_processors == ()


def test_build_tracer_provider_with_endpoint_attaches_a_span_processor():
    provider = observability._build_tracer_provider(
        Resource.create({"service.name": "x"}),
        "http://localhost:4318",
    )
    assert len(provider._active_span_processor._span_processors) == 1


def test_resource_carries_version_and_environment(monkeypatch):
    """AUD-040 : sans service.version, impossible de savoir quelle version a
    émis une trace après une montée de version."""
    monkeypatch.setenv("OTEL_SERVICE_NAME", "geostudio-worker")
    monkeypatch.setenv("GEOSTUDIO_VERSION", "v9.9.9")
    monkeypatch.setenv("CORE_ENV", "development")
    attrs = observability._build_resource().attributes
    assert attrs["service.name"] == "geostudio-worker"
    assert attrs["service.version"] == "v9.9.9"
    assert attrs["deployment.environment"] == "development"


def test_resource_defaults(monkeypatch):
    for name in ("OTEL_SERVICE_NAME", "GEOSTUDIO_VERSION", "CORE_ENV"):
        monkeypatch.delenv(name, raising=False)
    attrs = observability._build_resource().attributes
    assert attrs["service.name"] == "geostudio-core"
    assert attrs["service.version"] == "dev"
    assert attrs["deployment.environment"] == "production"


def test_logs_exported_over_otlp_only_with_endpoint():
    """AUD-036 : le pipeline logs du collecteur (→ Loki) ne recevait rien."""
    resource = Resource.create({"service.name": "x"})
    assert observability._build_logger_provider(resource, None) is None
    provider = observability._build_logger_provider(resource, "http://localhost:4318")
    assert provider is not None
    provider.shutdown()


def test_setup_only_builds_providers_once(monkeypatch):
    monkeypatch.setattr(observability, "_configured", False)
    calls = {"n": 0}
    original = observability._build_tracer_provider

    def counting_build(*args, **kwargs):
        calls["n"] += 1
        return original(*args, **kwargs)

    monkeypatch.setattr(observability, "_build_tracer_provider", counting_build)
    observability.setup()
    observability.setup()
    assert calls["n"] == 1


def test_json_formatter_includes_trace_and_span_id_when_a_span_is_active():
    # TracerProvider local, pas le global : ce test ne doit pas dépendre de
    # si observability.setup() a déjà tourné ailleurs dans la session pytest.
    observability.setup()
    tracer = SDKTracerProvider().get_tracer(__name__)
    record_holder: dict = {}

    class _Capture(logging.Handler):
        def emit(self, record):
            record_holder["record"] = record

    logger = logging.getLogger("test_observability_capture")
    logger.setLevel(logging.INFO)
    logger.addHandler(_Capture())
    logger.propagate = False

    with tracer.start_as_current_span("test-span") as span:
        logger.info("hello")
        expected_trace_id = format(span.get_span_context().trace_id, "032x")
        expected_span_id = format(span.get_span_context().span_id, "016x")

    formatted = observability.JSONFormatter().format(record_holder["record"])
    payload = json.loads(formatted)
    assert payload["message"] == "hello"
    assert payload["trace_id"] == expected_trace_id
    assert payload["span_id"] == expected_span_id


def test_json_formatter_has_null_ids_without_an_active_span():
    record = logging.LogRecord(
        name="x",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="no span",
        args=(),
        exc_info=None,
    )
    payload = json.loads(observability.JSONFormatter().format(record))
    assert payload["trace_id"] is None
    assert payload["span_id"] is None


def test_json_formatter_timestamp_is_utc_with_z():
    """REV-429 : horodatage ISO 8601 UTC suffixé Z, indépendant du fuseau du conteneur."""
    record = logging.LogRecord("x", logging.INFO, __file__, 1, "t", (), None)
    record.created = 0.25
    payload = json.loads(observability.JSONFormatter().format(record))
    assert payload["timestamp"] == "1970-01-01T00:00:00.250Z"


def _denying_app():
    from types import SimpleNamespace

    from fastapi import Depends, FastAPI, HTTPException
    from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

    app = FastAPI()

    def user():  # dépendance synchrone : tourne dans un fil, comme get_current_user
        observability.tag_current_span_with_user(SimpleNamespace(id="u-1", tenant_id="t-1"))

    @app.get("/forbidden", dependencies=[Depends(user)])
    def forbidden():
        raise HTTPException(403)

    @app.get("/anon")
    def anon():
        raise HTTPException(401)

    @app.get("/limited")
    def limited():
        raise HTTPException(429)

    @app.get("/ok", dependencies=[Depends(user)])
    def ok():
        return {}

    app.add_middleware(ProxyHeadersMiddleware, trusted_hosts="*")
    app.add_middleware(observability.RequestIdMiddleware)
    return app


def test_denied_responses_are_logged_as_security_events(caplog):
    """REV-430 (ASVS V16.3.1-3) : 401/403/429 journalisés avec acteur, IP réelle et request_id."""
    from fastapi.testclient import TestClient

    client = TestClient(_denying_app())
    with caplog.at_level(logging.INFO, logger="geostudio.security"):
        client.get("/ok")
        client.get(
            "/forbidden?token=secret",
            headers={"X-Request-ID": "rid-403", "X-Forwarded-For": "203.0.113.7"},
        )
        client.get("/anon", headers={"X-Request-ID": "rid-401"})
        client.get("/limited")
    events = [r for r in caplog.records if r.name == "geostudio.security"]
    assert [r.security["event"] for r in events] == [
        "authz.forbidden",
        "auth.unauthenticated",
        "rate_limited",
    ]
    forbidden, anon, _ = (r.security for r in events)
    assert forbidden == {
        "event": "authz.forbidden",
        "user_id": "u-1",
        "tenant_id": "t-1",
        "status": 403,
        "method": "GET",
        "path": "/forbidden",
        "ip": "203.0.113.7",
    }
    assert events[0].request_id == "rid-403"
    assert "user_id" not in anon and events[1].request_id == "rid-401"
    line = json.loads(observability.JSONFormatter().format(events[0]))
    assert line["security"]["user_id"] == "u-1" and line["request_id"] == "rid-403"


def test_egress_refusal_is_logged_without_the_url(caplog):
    import pytest

    from app.egress_guard import check_url

    class Blocked(Exception):
        pass

    with caplog.at_level(logging.INFO, logger="geostudio.security"):
        with pytest.raises(Blocked):
            check_url(
                "http://user:pw@127.0.0.1/x",
                allowlist_env="CORE_HARVEST_EGRESS_ALLOWLIST",
                error=Blocked,
            )
    (event,) = [r.security for r in caplog.records if r.name == "geostudio.security"]
    assert event == {
        "event": "egress.denied",
        "host": "127.0.0.1",
        "allowlist": "CORE_HARVEST_EGRESS_ALLOWLIST",
        "reason": "cible réseau interne bloquée",
    }


def test_egress_twins_log_their_refusals(caplog, monkeypatch):
    """Piège 14 : les gardes d'egress hors check_url (routage, DSN) journalisent aussi."""
    import pytest

    from app.pipelines.egress import EgressBlockedError, assert_dsn_egress_allowed
    from app.routing import client as routing

    monkeypatch.setattr(routing, "_configured_url", lambda: "http://valhalla:8002")
    with caplog.at_level(logging.INFO, logger="geostudio.security"):
        with pytest.raises(routing._EgressBlocked):
            routing.assert_egress_allowed("http://evil.example/route")
        with pytest.raises(EgressBlockedError):
            assert_dsn_egress_allowed("mssql+pymssql://u:p@h/db?server=evil")
    reasons = [r.security["reason"] for r in caplog.records if r.name == "geostudio.security"]
    assert reasons == [
        "hôte hors CORE_ROUTING_URL",
        "DSN : hôte porté par un paramètre de pilote, refusé",
    ]


def test_security_event_logs_the_route_template_not_the_token(caplog):
    """Revue S07 : un jeton capacitaire dans le chemin (/public/submit/{token}) ne fuit pas
    dans l'événement, que le refus vienne de la route (routeur inclus avec préfixe) ou d'un
    middleware avant routage (path inconnu -> None)."""
    from fastapi import APIRouter, FastAPI, HTTPException
    from fastapi.responses import JSONResponse
    from fastapi.testclient import TestClient

    app = FastAPI()
    router = APIRouter(prefix="/v1/x")

    @router.post("/{token}/kit")
    def submit(token: str):
        raise HTTPException(429)

    @router.get("/open/{n}")
    def open_(n: int):
        raise HTTPException(403)

    app.include_router(router)

    @app.get("/y/{token}/kit")
    def kit(token: str):
        return {}

    @app.middleware("http")
    async def limiter(request, call_next):  # comme rate_limit_guard : 429 avant routage
        if request.url.path.startswith("/y/"):
            return JSONResponse({}, status_code=429)
        return await call_next(request)

    app.add_middleware(observability.RequestIdMiddleware)
    client = TestClient(app)
    with caplog.at_level(logging.INFO, logger="geostudio.security"):
        client.post("/v1/x/sekret-token-1/kit")
        client.get("/v1/x/open/1")
        client.get("/y/sekret-token-2/kit")
    events = [r.security for r in caplog.records if r.name == "geostudio.security"]
    assert [e["path"] for e in events] == ["/v1/x/{token}/kit", "/v1/x/open/{n}", None]
    assert "sekret" not in json.dumps(events)
