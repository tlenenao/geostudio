# SPDX-License-Identifier: Apache-2.0
import duckdb
import pytest
from fastapi.testclient import TestClient

from app.features import routes as features_routes
from app.main import _EXPORT_PATH_RE, create_app
from app.ratelimit.limiter import (
    _SWEEP_INTERVAL,
    RateLimiter,
    caller_key,
    remember_verified_caller,
    route_group,
)

pytestmark = pytest.mark.usefixtures("core_db")


def _fake_duckdb_factory():
    return duckdb.connect(":memory:")


def _client(monkeypatch):
    monkeypatch.setenv("CORE_AUTH_MODE", "mock")
    monkeypatch.setenv("CORE_TRUSTED_PROXIES", "*")
    app = create_app()
    # /analytics/sql exécute réellement son endpoint pour les requêtes sous
    # le budget (seule la 11e est court-circuitée par le middleware) — sans
    # cet override, get_duckdb_connection_factory lève un KeyError sur
    # S3_ENDPOINT_URL (non défini hors stack docker), non lié à ce qu'on
    # teste ici. Même patron que tests/test_analytics_sql_routes.py. Le SQL
    # utilisé ("select 1") ne référence aucune table, donc aucune extension
    # DuckDB supplémentaire (spatial/httpfs) n'est nécessaire.
    app.dependency_overrides[features_routes.get_duckdb_connection_factory] = lambda: (
        _fake_duckdb_factory
    )
    return TestClient(app)


def test_sql_route_rate_limited_after_budget_exhausted(monkeypatch):
    client = _client(monkeypatch)
    headers = {"Authorization": "Bearer same-caller-token"}
    for _ in range(10):
        client.post("/v1/analytics/sql", json={"sql": "select 1"}, headers=headers)
    response = client.post("/v1/analytics/sql", json={"sql": "select 1"}, headers=headers)
    assert response.status_code == 429
    assert response.json()["code"] == "rate_limited"
    assert "retry-after" in {k.lower() for k in response.headers.keys()}
    assert response.headers["content-type"] == "application/problem+json"


def test_different_callers_have_independent_budgets(monkeypatch):
    app = _client(monkeypatch).app
    first = TestClient(app, client=("10.0.0.1", 50000))
    second = TestClient(app, client=("10.0.0.2", 50000))
    for _ in range(10):
        first.post(
            "/v1/analytics/sql",
            json={"sql": "select 1"},
            headers={"Authorization": "Bearer caller-a"},
        )
    response = second.post(
        "/v1/analytics/sql", json={"sql": "select 1"}, headers={"Authorization": "Bearer caller-b"}
    )
    assert response.status_code != 429


def test_rotating_unverified_tokens_does_not_bypass_the_budget(monkeypatch):
    """SEC-07 : avant, chaque jeton forgé avait son propre budget."""
    client = _client(monkeypatch)
    for i in range(10):
        client.post(
            "/v1/analytics/sql",
            json={"sql": "select 1"},
            headers={"Authorization": f"Bearer forged-{i}"},
        )
    response = client.post(
        "/v1/analytics/sql",
        json={"sql": "select 1"},
        headers={"Authorization": "Bearer forged-new"},
    )
    assert response.status_code == 429


def test_health_endpoint_not_rate_limited_by_sql_budget(monkeypatch):
    client = _client(monkeypatch)
    headers = {"Authorization": "Bearer same-caller-token"}
    for _ in range(10):
        client.post("/v1/analytics/sql", json={"sql": "select 1"}, headers=headers)
    response = client.get("/health", headers=headers)
    assert response.status_code != 429


# Revue finale SP-26 (I1) : le budget "harvest" (10/60s) couvrait TOUTES les
# routes /harvest/*, y compris GET /harvest/layers et
# GET /harvest/feature-layers — deux lectures pures (couches déjà
# enregistrées en base, aucun appel réseau externe) que
# shell/src/map/LayerPicker.tsx interroge à chaque frappe, sans debounce.
# Une recherche de 11 caractères épuisait le budget en quelques secondes ;
# Promise.allSettled côté shell avale le 429 en silence, les couches
# externes disparaissent du sélecteur sans erreur visible. Ces deux tests
# épinglent la distinction lecture/écriture désormais faite par méthode
# HTTP dans app.ratelimit.limiter.route_group.


def test_harvest_read_routes_are_not_rate_limited(monkeypatch):
    client = _client(monkeypatch)
    headers = {"Authorization": "Bearer same-caller-token"}
    for _ in range(15):
        response = client.get("/v1/harvest/layers", headers=headers)
        assert response.status_code != 429
    for _ in range(15):
        response = client.get("/v1/harvest/feature-layers", headers=headers)
        assert response.status_code != 429


def test_harvest_write_routes_stay_rate_limited(monkeypatch):
    client = _client(monkeypatch)
    headers = {"Authorization": "Bearer same-caller-token"}
    body = {
        "type": "stac",
        "url": "https://stac.example.com/collections",
        "mode": "reference",
        "enabled": True,
        "intervalMinutes": 60,
    }
    statuses = [
        client.post("/v1/harvest/sources", json=body, headers=headers).status_code
        for _ in range(11)
    ]
    assert statuses.count(429) >= 1


def test_route_group_ignores_get_on_harvest_paths():
    assert route_group("/v1/harvest/layers", "GET", _EXPORT_PATH_RE) is None
    assert route_group("/v1/harvest/feature-layers", "GET", _EXPORT_PATH_RE) is None
    assert route_group("/v1/harvest/sources", "GET", _EXPORT_PATH_RE) is None
    assert route_group("/v1/harvest/sources/abc", "GET", _EXPORT_PATH_RE) is None


def test_route_group_covers_harvest_writes():
    assert route_group("/v1/harvest/sources", "POST", _EXPORT_PATH_RE) == "harvest"
    assert route_group("/v1/harvest/sources/abc", "PATCH", _EXPORT_PATH_RE) == "harvest"
    assert route_group("/v1/harvest/sources/abc", "DELETE", _EXPORT_PATH_RE) == "harvest"
    assert route_group("/v1/harvest/sources/abc/run", "POST", _EXPORT_PATH_RE) == "harvest"


def test_route_group_budgets_pipeline_ddl_and_previews():
    """Revue L5 I6."""
    rg = route_group
    assert rg("/v1/pipelines/target-collection", "POST", _EXPORT_PATH_RE) == "collections_empty"
    assert rg("/v1/pipelines/preview", "POST", _EXPORT_PATH_RE) == "analytics"
    assert rg("/v1/pipelines/p1/preview", "POST", _EXPORT_PATH_RE) == "analytics"
    assert rg("/v1/collections/c1/analysis", "POST", _EXPORT_PATH_RE) == "analytics"
    assert rg("/v1/pipelines/p1/runs", "POST", _EXPORT_PATH_RE) is None


def test_caller_key_uses_the_verified_subject_once_the_token_was_validated():
    remember_verified_caller("Bearer good-token", "user-1")
    assert caller_key("Bearer good-token", "1.2.3.4") == "user:user-1"
    assert caller_key("Bearer good-token", "5.6.7.8") == "user:user-1"


def test_caller_key_counts_an_unverified_token_on_the_ip():
    assert caller_key("Bearer never-validated", "1.2.3.4") == "anon:1.2.3.4"


def test_caller_key_falls_back_to_client_host_when_anonymous():
    assert caller_key(None, "1.2.3.4") != caller_key(None, "5.6.7.8")


def test_caller_key_anonymous_never_collides_with_a_real_token():
    # La chaîne vide ne doit plus être une clé partagée par tout le monde.
    assert caller_key(None, "1.2.3.4") != ""


def test_anonymous_callers_have_independent_budgets_by_ip(monkeypatch):
    client = _client(monkeypatch)
    for _ in range(10):
        client.post(
            "/v1/analytics/sql",
            json={"sql": "select 1"},
            headers={"X-Forwarded-For": "1.2.3.4"},
        )
    # 1.2.3.4 est épuisé, mais 5.6.7.8 démarre avec un budget frais — sans
    # le fix, les deux partagent la même clé (chaîne vide) et le 2e appel
    # échoue aussi en 429.
    response = client.post(
        "/v1/analytics/sql",
        json={"sql": "select 1"},
        headers={"X-Forwarded-For": "5.6.7.8"},
    )
    assert response.status_code != 429


def test_route_group_covers_arcgis_live_query_regardless_of_method():
    assert route_group("/v1/datasets/abc/arcgis/items", "GET", _EXPORT_PATH_RE) == "harvest"
    assert route_group("/v1/datasets/abc/arcgis/aggregate", "POST", _EXPORT_PATH_RE) == "harvest"


def test_route_group_arcgis_export_routes_still_map_to_jobs():
    # Non-régression : ces 2 routes étaient DÉJÀ couvertes (via
    # _EXPORT_PATH_RE, groupe "jobs") avant ce correctif — l'analyse
    # GAP-61 les comptait à tort parmi les 4 échappées (spec SP-45 §4).
    assert route_group("/v1/datasets/abc/arcgis/export", "POST", _EXPORT_PATH_RE) == "jobs"
    assert route_group("/v1/datasets/abc/arcgis/export/items", "GET", _EXPORT_PATH_RE) == "jobs"


def test_route_group_covers_collections_empty():
    assert route_group("/v1/collections/empty", "POST", _EXPORT_PATH_RE) == "collections_empty"


def test_route_group_ignores_get_on_collections_empty_path():
    # Défensif : la route elle-même n'expose que POST, mais route_group()
    # ne doit pas non plus limiter un verbe qui n'existe pas sur ce chemin.
    assert route_group("/v1/collections/empty", "GET", _EXPORT_PATH_RE) is None


def test_route_group_covers_pipeline_webhook_trigger():
    # GAP-24, SP-53 : seule route sans Depends(get_current_user) — son
    # propre groupe de budget, distinct de "jobs"/"harvest".
    assert route_group("/v1/pipelines/abc/trigger", "POST", _EXPORT_PATH_RE) == "webhook-trigger"


def test_route_group_ignores_get_on_pipeline_webhook_trigger():
    assert route_group("/v1/pipelines/abc/trigger", "GET", _EXPORT_PATH_RE) is None


# Revue finale SP-26 (I4) : `_hits` grossissait sans borne sous une vraie
# rotation de jeton OIDC (nouvelle clé d'appelant à chaque refresh, jamais
# réclamée). Ce test prouve qu'une entrée dont la fenêtre expire
# complètement est bien RETIRÉE de `_hits` (pas seulement laissée vide
# dedans) après le balayage périodique — comparaison de taille du dict
# avant/après, pas juste un comportement observable équivalent.
def test_expired_bucket_is_pruned_from_hits(monkeypatch):
    limiter = RateLimiter()
    now = [1000.0]
    monkeypatch.setattr("app.ratelimit.limiter.time.monotonic", lambda: now[0])

    # Une clé qui n'est plus jamais réutilisée après sa fenêtre.
    assert limiter.allow("stale-caller", "harvest") is True
    assert ("stale-caller", "harvest") in limiter._hits

    # La fenêtre de "stale-caller" expire complètement...
    now[0] += 61.0
    # ...puis on déclenche le balayage périodique avec assez d'appels d'un
    # AUTRE appelant (le balayage tourne toutes les _SWEEP_INTERVAL requêtes,
    # peu importe la clé qui les émet).
    for _ in range(_SWEEP_INTERVAL):
        limiter.allow("fresh-caller", "harvest")

    assert ("stale-caller", "harvest") not in limiter._hits


def test_webhook_trigger_key_ignores_presented_token():
    # j06b-011 : varier le jeton ne doit pas changer le seau.
    path = "/v1/pipelines/p1/trigger"
    a = caller_key("Bearer a", "1.2.3.4", "webhook-trigger", path)
    assert a == caller_key("Bearer b", "1.2.3.4", "webhook-trigger", path)
    assert a != caller_key("Bearer a", "1.2.3.4", "webhook-trigger", "/v1/pipelines/p2/trigger")
    assert a != caller_key("Bearer a", "5.6.7.8", "webhook-trigger", path)


def test_route_group_covers_share_link_resolution():
    # REV-275 (e) : route publique à jeton dans le chemin, jusque-là hors limiteur.
    assert route_group("/v1/share-links/abc.def", "GET", _EXPORT_PATH_RE) == "share-link"
    assert route_group("/v1/items/i1/share-links", "GET", _EXPORT_PATH_RE) is None
    assert route_group("/v1/share-links/abc.def", "POST", _EXPORT_PATH_RE) is None


def test_share_link_key_ignores_token_and_authorization():
    a = caller_key("Bearer a", "1.2.3.4", "share-link", "/v1/share-links/tok1")
    assert a == caller_key(None, "1.2.3.4", "share-link", "/v1/share-links/tok2")
    assert a == "share:1.2.3.4"
    assert a != caller_key(None, "5.6.7.8", "share-link", "/v1/share-links/tok1")


def test_share_link_budget_is_per_ip_and_not_bypassed_by_varying_tokens(core_db, monkeypatch):
    monkeypatch.setenv("CORE_AUTH_MODE", "mock")
    monkeypatch.setenv("CORE_TRUSTED_PROXIES", "*")
    client = TestClient(create_app(), raise_server_exceptions=False)
    headers = {"X-Forwarded-For": "9.9.9.9"}
    # Jetons invalides tous différents (401 attendu, jamais 429, sur les 60 premiers).
    for i in range(60):
        r = client.get(f"/v1/share-links/bad-token-{i}", headers=headers)
        assert r.status_code != 429
    assert client.get("/v1/share-links/bad-token-60", headers=headers).status_code == 429
    # Une autre IP garde un budget frais.
    other = client.get("/v1/share-links/bad-token-0", headers={"X-Forwarded-For": "8.8.8.8"})
    assert other.status_code != 429


def test_route_group_covers_geocode_with_its_own_budget():
    from app.ratelimit.limiter import _BUDGETS

    assert route_group("/v1/geocode", "GET", _EXPORT_PATH_RE) == "geocode"
    assert _BUDGETS["geocode"] == 60


def test_forwarded_for_is_honoured_from_a_trusted_proxy(core_db, monkeypatch):
    monkeypatch.setenv("CORE_AUTH_MODE", "mock")
    monkeypatch.delenv("CORE_TRUSTED_PROXIES", raising=False)
    # 10.1.2.3 : dans 10.0.0.0/8 (défaut), donc proxy de confiance.
    client = TestClient(create_app(), client=("10.1.2.3", 50000), raise_server_exceptions=False)
    for i in range(60):
        client.get(f"/v1/share-links/bad-{i}", headers={"X-Forwarded-For": "9.9.9.9"})
    assert (
        client.get("/v1/share-links/bad-x", headers={"X-Forwarded-For": "9.9.9.9"}).status_code
        == 429
    )
    other = client.get("/v1/share-links/bad-y", headers={"X-Forwarded-For": "8.8.8.8"})
    assert other.status_code != 429  # IP client distincte → budget frais


def test_forwarded_for_is_ignored_from_an_untrusted_peer(core_db, monkeypatch):
    monkeypatch.setenv("CORE_AUTH_MODE", "mock")
    monkeypatch.delenv("CORE_TRUSTED_PROXIES", raising=False)
    # Pair public : l'en-tête forgé ne doit PAS renouveler le budget.
    client = TestClient(create_app(), client=("93.184.216.34", 5), raise_server_exceptions=False)
    for i in range(60):
        client.get(f"/v1/share-links/bad-{i}", headers={"X-Forwarded-For": f"7.7.7.{i}"})
    forged = client.get("/v1/share-links/bad-z", headers={"X-Forwarded-For": "6.6.6.6"})
    assert forged.status_code == 429


def test_public_submit_has_its_own_budget_and_ipv6_is_bucketed():
    # AUD-154
    from app.ratelimit.limiter import _BUDGETS, ip_bucket

    assert route_group("/v1/public/submit/gss_x", "POST", _EXPORT_PATH_RE) == "public-submit"
    assert route_group("/v1/public/submit/gss_x", "GET", _EXPORT_PATH_RE) is None
    assert _BUDGETS["public-submit"] == 20
    assert ip_bucket("2001:db8:1:2:aaaa::1") == ip_bucket("2001:db8:1:2:bbbb::9")
    assert ip_bucket("2001:db8:1:2:aaaa::1") == "2001:db8:1:2::/64"
    assert ip_bucket("::ffff:203.0.113.7") == ip_bucket("203.0.113.7") == "203.0.113.7"
    assert ip_bucket(None) == "unknown"
    # L'en-tête Authorization ne change pas la clé d'une soumission anonyme.
    assert caller_key("Bearer x", "2001:db8:1:2::5", "public-submit") == "submit:2001:db8:1:2::/64"


def test_costly_reads_and_jobs_have_budgets():
    # AUD-155/156/157
    from app.ratelimit.limiter import _BUDGETS

    assert route_group("/v1/ows/wms", "GET", _EXPORT_PATH_RE) == "ogc-read"
    assert route_group("/v1/ows/wfs", "GET", _EXPORT_PATH_RE) == "ogc-read"
    assert route_group("/v1/raster/i/tiles/1/2/3", "GET", _EXPORT_PATH_RE) == "ogc-read"
    assert route_group("/v1/terrain3d/i/tiles/1/2/3.png", "GET", _EXPORT_PATH_RE) == "ogc-read"
    # getTile OGC API Tiles : même budget que les tuiles MVT du cœur (suivi revue t7)
    assert (
        route_group("/v1/collections/c/tiles/WebMercatorQuad/1/2/3", "GET", _EXPORT_PATH_RE)
        == "tiles"
    )
    # AUD-056 : tuiles MVT du cœur, groupe propre au budget large
    assert route_group("/v1/collections/c/tiles/9/1/2.mvt", "GET", _EXPORT_PATH_RE) == "tiles"
    assert _BUDGETS["tiles"] == 3000
    assert route_group("/v1/raster/i/zonal-stats", "POST", _EXPORT_PATH_RE) == "zonal"
    assert route_group("/v1/geocode/jobs", "POST", _EXPORT_PATH_RE) == "geocode"
    assert route_group("/v1/geocode/jobs/abc", "GET", _EXPORT_PATH_RE) is None
    assert _BUDGETS["ogc-read"] == 600 and _BUDGETS["zonal"] == 10
