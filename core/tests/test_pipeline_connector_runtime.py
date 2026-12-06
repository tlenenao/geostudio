# SPDX-License-Identifier: Apache-2.0
import os

import duckdb
import pytest

from app.db import init_db, make_engine, make_session_factory
from app.pipelines import connector_runtime
from app.pipelines import egress as pipelines_egress
from app.pipelines.ops.schemas import ReaderConnectorRestParams
from app.secrets import repository as secrets_repo
from app.secrets.crypto import encrypt
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user

TEST_MASTER_KEY = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8="

# Capturée à l'import du module, AVANT que l'autouse fixture `_no_ssrf_guard`
# ne monkeypatch `pipelines_egress.assert_egress_allowed` — permet à un test
# isolé de réactiver la VRAIE garde (cf.
# test_materialize_rest_connector_oauth2_token_exchange_goes_through_ssrf_guard).
_REAL_ASSERT_EGRESS_ALLOWED = pipelines_egress.assert_egress_allowed


@pytest.fixture()
def session(monkeypatch):
    monkeypatch.setenv("CORE_SECRETS_MASTER_KEY", TEST_MASTER_KEY)
    engine = make_engine("sqlite+pysqlite:///:memory:")
    init_db(engine)
    Session = make_session_factory(engine)
    with Session() as s:
        yield s
    engine.dispose()


@pytest.fixture()
def tenant(session):
    return get_or_create_default_tenant(session)


@pytest.fixture()
def user(session, tenant):
    # `created_by` sur `connector_secrets` est une vraie FK vers `users.id`
    # (cf. app/secrets/models.py) — contrairement au brief initial qui
    # passait une chaîne littérale "u1", il faut un utilisateur réel pour ne
    # pas violer la contrainte sous SQLite (PRAGMA foreign_keys=ON).
    return get_or_create_user(
        session,
        tenant_id=tenant.id,
        oidc_sub="u1",
        username="u1",
        email=None,
        first_name="",
        last_name="",
    )


@pytest.fixture()
def conn():
    c = duckdb.connect(":memory:")
    yield c
    c.close()


@pytest.fixture(autouse=True)
def _no_ssrf_guard(monkeypatch):
    # Ces tests exercent le CONNECTEUR (dlt, pagination, injection d'auth),
    # pas la garde SSRF elle-même (déjà couverte isolément par
    # test_pipeline_egress.py) — le serveur pytest-httpserver écoute sur
    # 127.0.0.1, que la vraie garde bloquerait légitimement en tant que cible
    # loopback. Neutralisée ici pour isoler ce que ce fichier teste.
    monkeypatch.setattr(pipelines_egress, "assert_egress_allowed", lambda url: None)


def _create_secret(session, tenant, user, *, name, kind, payload):
    ciphertext, nonce = encrypt(payload)
    return secrets_repo.create_secret(
        session,
        tenant_id=tenant.id,
        created_by=user.id,
        name=name,
        kind=kind,
        ciphertext=ciphertext,
        nonce=nonce,
    )


def test_materialize_rest_connector_unauthenticated_no_pagination(
    conn, session, tenant, httpserver
):
    httpserver.expect_request("/items").respond_with_json(
        [{"id": 1, "name": "a"}, {"id": 2, "name": "b"}]
    )
    params = ReaderConnectorRestParams(baseUrl=httpserver.url_for("/"), path="items")
    connector_runtime.materialize_rest_connector(
        conn,
        secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
        node_id="r1",
        params=params,
        view_name="node_r1",
    )
    rows = conn.execute("SELECT id, name FROM node_r1 ORDER BY id").fetchall()
    assert rows == [(1, "a"), (2, "b")]


def test_materialize_rest_connector_extracts_records_path(conn, session, tenant, httpserver):
    httpserver.expect_request("/items").respond_with_json(
        {"data": {"items": [{"id": 1, "name": "a"}]}}
    )
    params = ReaderConnectorRestParams(
        baseUrl=httpserver.url_for("/"),
        path="items",
        recordsPath="data.items",
    )
    connector_runtime.materialize_rest_connector(
        conn,
        secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
        node_id="r2",
        params=params,
        view_name="node_r2",
    )
    rows = conn.execute("SELECT id, name FROM node_r2").fetchall()
    assert rows == [(1, "a")]


def test_materialize_rest_connector_injects_bearer_token(conn, session, tenant, user, httpserver):
    _create_secret(
        session,
        tenant,
        user,
        name="my-bearer",
        kind="bearer_token",
        payload={
            "kind": "bearer_token",
            "token": "s3cr3t-tok",
            "baseUrl": httpserver.url_for("/"),
        },
    )
    httpserver.expect_request(
        "/items",
        headers={"Authorization": "Bearer s3cr3t-tok"},
    ).respond_with_json([{"id": 1, "name": "a"}])
    params = ReaderConnectorRestParams(
        baseUrl=httpserver.url_for("/"),
        path="items",
        secretName="my-bearer",
    )
    connector_runtime.materialize_rest_connector(
        conn,
        secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
        node_id="r3",
        params=params,
        view_name="node_r3",
    )
    assert conn.execute("SELECT id FROM node_r3").fetchall() == [(1,)]


def test_materialize_rest_connector_injects_api_key_query_param(
    conn, session, tenant, user, httpserver
):
    _create_secret(
        session,
        tenant,
        user,
        name="my-key",
        kind="api_key",
        payload={
            "kind": "api_key",
            "location": "query",
            "key": "token",
            "value": "abc123",
            "baseUrl": httpserver.url_for("/"),
        },
    )
    httpserver.expect_request("/items", query_string="token=abc123").respond_with_json(
        [{"id": 1, "name": "a"}]
    )
    params = ReaderConnectorRestParams(
        baseUrl=httpserver.url_for("/"),
        path="items",
        secretName="my-key",
    )
    connector_runtime.materialize_rest_connector(
        conn,
        secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
        node_id="r4",
        params=params,
        view_name="node_r4",
    )
    assert conn.execute("SELECT id FROM node_r4").fetchall() == [(1,)]


def test_materialize_rest_connector_injects_basic_auth(conn, session, tenant, user, httpserver):
    _create_secret(
        session,
        tenant,
        user,
        name="my-basic",
        kind="basic_auth",
        payload={
            "kind": "basic_auth",
            "username": "u",
            "password": "p",
            "baseUrl": httpserver.url_for("/"),
        },
    )
    httpserver.expect_request("/items").respond_with_json([{"id": 1, "name": "a"}])
    params = ReaderConnectorRestParams(
        baseUrl=httpserver.url_for("/"),
        path="items",
        secretName="my-basic",
    )
    connector_runtime.materialize_rest_connector(
        conn,
        secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
        node_id="r5",
        params=params,
        view_name="node_r5",
    )
    request = httpserver.log[0][0]
    assert request.headers["Authorization"].startswith("Basic ")


def _rest_secret(session, tenant, user, **extra):
    _create_secret(
        session,
        tenant,
        user,
        name="scoped",
        kind="bearer_token",
        payload={"kind": "bearer_token", "token": "tok", **extra},
    )


def _run_rest(conn, session, tenant, user, **params):
    connector_runtime.materialize_rest_connector(
        conn,
        secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
        node_id="rs",
        params=ReaderConnectorRestParams(secretName="scoped", **params),
        view_name="node_rs",
    )


@pytest.mark.parametrize(
    ("base", "path"),
    [
        ("http://evil.example/", "items"),  # hôte différent
        ("http://localhost.evil.example/", "items"),  # préfixe d'hôte
        ("http://localhost:1/api-evil/", "items"),  # frontière de segment
        ("http://localhost:1/api/", "http://evil.example/x"),  # URL absolue dans path
        ("http://localhost:1/api/", "//evil.example/x"),
        ("http://localhost:1/api/", "../other"),
        ("http://localhost:1/api/", "%2e%2e/admin"),
    ],
)
def test_rest_secret_refuses_url_outside_secret_scope(
    conn, session, tenant, user, httpserver, base, path
):
    """REV-294 : un secret REST est lié à son `baseUrl` ; l'URL effective du nœud
    doit rester dessous, sinon le secret partirait vers un hôte de l'auteur."""
    _rest_secret(session, tenant, user, baseUrl="http://localhost:1/api")
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="outside the base URL scope"):
        _run_rest(conn, session, tenant, user, baseUrl=base, path=path)
    assert httpserver.log == []


def test_rest_secret_without_base_url_fails_clearly(conn, session, tenant, user, httpserver):
    _rest_secret(session, tenant, user)
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="no 'baseUrl'"):
        _run_rest(conn, session, tenant, user, baseUrl=httpserver.url_for("/"), path="items")
    assert httpserver.log == []


def test_rest_secret_accepts_sub_path_of_scope(conn, session, tenant, user, httpserver):
    httpserver.expect_request("/api/v1/items").respond_with_json([{"id": 1}])
    _rest_secret(session, tenant, user, baseUrl=httpserver.url_for("/api"))
    _run_rest(conn, session, tenant, user, baseUrl=httpserver.url_for("/api/v1/"), path="items")
    assert conn.execute("SELECT id FROM node_rs").fetchall() == [(1,)]


def test_materialize_rest_connector_paginates_page_number(conn, session, tenant, httpserver):
    httpserver.expect_request("/items", query_string="page=1").respond_with_json([{"id": 1}])
    httpserver.expect_request("/items", query_string="page=2").respond_with_json([{"id": 2}])
    httpserver.expect_request("/items", query_string="page=3").respond_with_json([])
    params = ReaderConnectorRestParams(
        baseUrl=httpserver.url_for("/"),
        path="items",
        paginator="page_number",
        paginatorConfig={"pageParam": "page", "basePage": 1},
    )
    connector_runtime.materialize_rest_connector(
        conn,
        secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
        node_id="r6",
        params=params,
        view_name="node_r6",
    )
    rows = conn.execute("SELECT id FROM node_r6 ORDER BY id").fetchall()
    assert rows == [(1,), (2,)]


def test_materialize_rest_connector_wrong_secret_kind_raises(
    conn, session, tenant, user, httpserver
):
    _create_secret(
        session,
        tenant,
        user,
        name="pg-secret",
        kind="postgres_dsn",
        payload={"kind": "postgres_dsn", "dsn": "postgresql://u:p@host/db"},
    )
    params = ReaderConnectorRestParams(
        baseUrl=httpserver.url_for("/"),
        path="items",
        secretName="pg-secret",
    )
    with pytest.raises(
        connector_runtime.ConnectorRuntimeError, match="not usable by reader.connector.rest"
    ):
        connector_runtime.materialize_rest_connector(
            conn,
            secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
            node_id="r7",
            params=params,
            view_name="node_r7",
        )


def test_materialize_rest_connector_missing_secret_raises(conn, session, tenant, httpserver):
    params = ReaderConnectorRestParams(
        baseUrl=httpserver.url_for("/"),
        path="items",
        secretName="does-not-exist",
    )
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="not found"):
        connector_runtime.materialize_rest_connector(
            conn,
            secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
            node_id="r8",
            params=params,
            view_name="node_r8",
        )


def test_materialize_rest_connector_oauth2_token_exchange_goes_through_ssrf_guard(
    monkeypatch,
    conn,
    session,
    tenant,
    user,
    httpserver,
):
    # Cette table réactive la VRAIE garde pour ce seul test : l'autouse
    # fixture `_no_ssrf_guard` neutralise `assert_egress_allowed` pour tout
    # ce fichier (les autres tests exercent le connecteur, pas la garde), ce
    # qui masquerait justement le trou SSRF qu'on veut couvrir ici.
    monkeypatch.setattr(pipelines_egress, "assert_egress_allowed", _REAL_ASSERT_EGRESS_ALLOWED)
    _create_secret(
        session,
        tenant,
        user,
        name="my-oauth2",
        kind="oauth2_client_credentials",
        payload={
            "kind": "oauth2_client_credentials",
            # Cible loopback interdite par la vraie garde — aucune connexion
            # réelle n'est censée être tentée, la garde doit bloquer avant.
            "tokenUrl": "http://127.0.0.1:1/oauth/token",
            "clientId": "cid",
            "clientSecret": "csecret",
            "baseUrl": httpserver.url_for("/"),
        },
    )
    httpserver.expect_request("/items").respond_with_json([{"id": 1, "name": "a"}])
    params = ReaderConnectorRestParams(
        baseUrl=httpserver.url_for("/"),
        path="items",
        secretName="my-oauth2",
    )
    # dlt exécute le générateur `_records` (donc le premier appel à
    # `auth.__call__` → `obtain_token()`) à l'intérieur de son propre pipeline
    # d'extraction, et enveloppe toute exception levée là dans
    # `ResourceExtractionError` puis `PipelineStepFailed` (chaîné via
    # `__cause__`) plutôt que de la laisser remonter telle quelle — vérifié
    # empiriquement, pas dans la doc dlt. Le test doit donc chercher
    # `EgressBlockedError` dans la chaîne de causes, pas au premier niveau.
    with pytest.raises(Exception) as excinfo:
        connector_runtime.materialize_rest_connector(
            conn,
            secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
            node_id="r10",
            params=params,
            view_name="node_r10",
        )
    exc = excinfo.value
    while exc is not None and not isinstance(exc, pipelines_egress.EgressBlockedError):
        exc = exc.__cause__
    assert isinstance(exc, pipelines_egress.EgressBlockedError), (
        f"expected EgressBlockedError somewhere in the cause chain of {excinfo.value!r}"
    )
    assert "127.0.0.1" in str(exc)


def test_materialize_rest_connector_data_url_egress_block_raises_connector_runtime_error(
    monkeypatch,
    conn,
    session,
    tenant,
):
    # Contrepartie du test OAuth2 ci-dessus, mais pour l'URL de DONNÉES (pas
    # l'URL de jeton) : réactive la VRAIE garde pour ce seul test, cible un
    # hôte loopback interdit comme baseUrl. Avant Finding #1, cette
    # EgressBlockedError (enveloppée par dlt en ResourceExtractionError/
    # PipelineStepFailed) fuyait telle quelle hors de
    # materialize_rest_connector — ici on vérifie qu'elle ressort traduite en
    # ConnectorRuntimeError, avec un message qui rend le blocage SSRF aussi
    # lisible qu'un rejet pré-flight (secret manquant, mauvais type...).
    monkeypatch.setattr(pipelines_egress, "assert_egress_allowed", _REAL_ASSERT_EGRESS_ALLOWED)
    params = ReaderConnectorRestParams(baseUrl="http://127.0.0.1:1/", path="items")
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="egress blocked"):
        connector_runtime.materialize_rest_connector(
            conn,
            secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
            node_id="r11",
            params=params,
            view_name="node_r11",
        )


def test_materialize_rest_connector_drops_dlt_plumbing_columns(conn, session, tenant, httpserver):
    httpserver.expect_request("/items").respond_with_json([{"id": 1, "name": "a"}])
    params = ReaderConnectorRestParams(baseUrl=httpserver.url_for("/"), path="items")
    connector_runtime.materialize_rest_connector(
        conn,
        secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
        node_id="r9",
        params=params,
        view_name="node_r9",
    )
    cols = {d[0] for d in conn.execute("SELECT * FROM node_r9 LIMIT 0").description}
    assert "_dlt_id" not in cols
    assert "_dlt_load_id" not in cols
    assert cols == {"id", "name"}


from app.pipelines.ops.schemas import (  # noqa: E402
    ReaderConnectorPostgresParams,
    ReaderConnectorSnowflakeParams,
)


def _pg_dsn(pg_engine) -> str:
    # Même conversion que conftest.py::pg_engine_with_procrastinate_schema :
    # CORE_TEST_DATABASE_URL est au format SQLAlchemy "postgresql+psycopg://",
    # le DSN d'un secret postgres_dsn est un DSN "postgresql://" ordinaire
    # (format vérifié par SP-15e's test_secrets_repository.py). Lu depuis la
    # variable d'environnement (comme conftest.py) plutôt que via
    # `str(pg_engine.url)` : `URL.__str__` masque le mot de passe
    # (`gis:***@...`) et casserait l'authentification — vérifié
    # empiriquement (échec `password authentication failed`), pas dans la
    # doc SQLAlchemy.
    return os.environ["CORE_TEST_DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")


@pytest.fixture()
def pg_secret(session, tenant, user, pg_engine):
    # `_create_secret` (défini plus haut dans ce fichier) exige un `user`
    # réel (FK `created_by` sur `connector_secrets`) — absent de la
    # signature donnée par le brief SP-15f, adapté ici pour matcher l'état
    # réel de ce module (cf. autres tests de ce fichier, ex. `my-bearer`).
    return _create_secret(
        session,
        tenant,
        user,
        name="warehouse-pg",
        kind="postgres_dsn",
        payload={"kind": "postgres_dsn", "dsn": _pg_dsn(pg_engine)},
    )


def test_materialize_postgres_connector_round_trips_query(
    conn, session, tenant, user, pg_engine, pg_secret
):
    from sqlalchemy import text

    with pg_engine.begin() as db_conn:
        db_conn.execute(text("CREATE TABLE IF NOT EXISTS sp15f_towns (id int, name text)"))
        db_conn.execute(text("DELETE FROM sp15f_towns"))
        db_conn.execute(text("INSERT INTO sp15f_towns (id, name) VALUES (1, 'Nord'), (2, 'Sud')"))

    params = ReaderConnectorPostgresParams(
        secretName="warehouse-pg", query="SELECT id, name FROM sp15f_towns ORDER BY id"
    )
    connector_runtime.materialize_postgres_connector(
        conn,
        secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
        node_id="p1",
        params=params,
        view_name="node_p1",
    )
    rows = conn.execute("SELECT id, name FROM node_p1 ORDER BY id").fetchall()
    assert rows == [(1, "Nord"), (2, "Sud")]


def test_materialize_postgres_connector_rejects_non_select(conn, session, tenant, pg_secret):
    params = ReaderConnectorPostgresParams(
        secretName="warehouse-pg", query="DELETE FROM sp15f_towns"
    )
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="query rejected"):
        connector_runtime.materialize_postgres_connector(
            conn,
            secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
            node_id="p2",
            params=params,
            view_name="node_p2",
        )


def test_materialize_postgres_connector_wrong_secret_kind_raises(conn, session, tenant, user):
    _create_secret(
        session,
        tenant,
        user,
        name="bearer-secret",
        kind="bearer_token",
        payload={"kind": "bearer_token", "token": "tok"},
    )
    params = ReaderConnectorPostgresParams(secretName="bearer-secret", query="SELECT 1")
    with pytest.raises(
        connector_runtime.ConnectorRuntimeError, match="not usable by reader.connector.postgres"
    ):
        connector_runtime.materialize_postgres_connector(
            conn,
            secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
            node_id="p3",
            params=params,
            view_name="node_p3",
        )


def test_materialize_postgres_connector_missing_secret_raises(conn, session, tenant):
    params = ReaderConnectorPostgresParams(secretName="does-not-exist", query="SELECT 1")
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="not found"):
        connector_runtime.materialize_postgres_connector(
            conn,
            secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
            node_id="p4",
            params=params,
            view_name="node_p4",
        )


def test_materialize_snowflake_connector_rejects_non_select(conn, session, tenant):
    params = ReaderConnectorSnowflakeParams(secretName="does-not-matter", query="DELETE FROM towns")
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="query rejected"):
        connector_runtime.materialize_snowflake_connector(
            conn,
            secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
            node_id="sf1",
            params=params,
            view_name="node_sf1",
        )


def test_materialize_snowflake_connector_wrong_secret_kind_raises(conn, session, tenant, user):
    _create_secret(
        session,
        tenant,
        user,
        name="bearer-secret",
        kind="bearer_token",
        payload={"kind": "bearer_token", "token": "tok"},
    )
    params = ReaderConnectorSnowflakeParams(secretName="bearer-secret", query="SELECT 1")
    with pytest.raises(
        connector_runtime.ConnectorRuntimeError, match="not usable by reader.connector.snowflake"
    ):
        connector_runtime.materialize_snowflake_connector(
            conn,
            secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
            node_id="sf2",
            params=params,
            view_name="node_sf2",
        )


def test_materialize_snowflake_connector_missing_secret_raises(conn, session, tenant):
    params = ReaderConnectorSnowflakeParams(secretName="does-not-exist", query="SELECT 1")
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="not found"):
        connector_runtime.materialize_snowflake_connector(
            conn,
            secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
            node_id="sf3",
            params=params,
            view_name="node_sf3",
        )


def test_snowflake_dialect_resolves_lazily_without_network():
    # Vérifie la forme du DSN (design §2.2/§3.3) sans se connecter à un
    # compte réel : sa.create_engine() est paresseux (aucun appel réseau
    # avant .connect()) — ce test échouerait si snowflake-sqlalchemy
    # n'était pas installé, ou si le DSN n'était pas de la forme attendue.
    # Aucune fixture DB nécessaire (pas de session, pas de connexion) —
    # import local de sqlalchemy, même convention que le `from sqlalchemy
    # import text` local de test_materialize_postgres_connector_round_trips_query
    # dans ce même fichier (aucun import sqlalchemy au niveau module ici).
    import sqlalchemy as sa

    engine = sa.create_engine(
        "snowflake://u:s3cr3t-pass@myaccount/mydb/myschema?warehouse=wh1&role=role1"
    )
    try:
        assert engine.dialect.name == "snowflake"
        assert "s3cr3t-pass" not in str(engine.url)  # le mot de passe est masqué par défaut
    finally:
        engine.dispose()


@pytest.mark.snowflake
def test_materialize_snowflake_connector_round_trips_query(
    conn, session, tenant, user, snowflake_test_dsn
):
    # MANUEL UNIQUEMENT (design §12/§3.3, Global Constraints) : requiert un
    # compte Snowflake réel, jamais câblé en CI. La table `sp_gap16_towns`
    # doit exister dans le schéma/warehouse référencé par
    # CORE_TEST_SNOWFLAKE_DSN avec au moins les colonnes (id int, name
    # varchar) — à créer manuellement une fois avant de lancer ce test :
    #   CREATE OR REPLACE TABLE sp_gap16_towns (id INT, name VARCHAR);
    #   INSERT INTO sp_gap16_towns VALUES (1, 'Nord'), (2, 'Sud');
    _create_secret(
        session,
        tenant,
        user,
        name="warehouse-sf",
        kind="snowflake_dsn",
        payload={"kind": "snowflake_dsn", "dsn": snowflake_test_dsn},
    )
    params = ReaderConnectorSnowflakeParams(
        secretName="warehouse-sf", query="SELECT id, name FROM sp_gap16_towns ORDER BY id"
    )
    connector_runtime.materialize_snowflake_connector(
        conn,
        secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
        node_id="sf4",
        params=params,
        view_name="node_sf4",
    )
    rows = conn.execute("SELECT id, name FROM node_sf4 ORDER BY id").fetchall()
    assert rows == [(1, "Nord"), (2, "Sud")]


from app.pipelines.ops.schemas import ReaderConnectorBigQueryParams  # noqa: E402

# Clé RSA jetable générée localement pour ce fichier de test uniquement
# (jamais associée à un vrai compte de service Google) — nécessaire car
# sa.create_engine() pour le dialecte "bigquery" n'est PAS totalement
# paresseux comme pour postgres/snowflake : il construit localement un objet
# google.auth.service_account.Credentials à partir du JSON embarqué dans
# `credentials_base64`, ce qui exige une clé syntaxiquement valide (vérifié
# empiriquement : un JSON avec une clé absente/mal formée échoue ici, avant
# tout appel réseau, cf. BigQueryDsnPayload).
_FAKE_SERVICE_ACCOUNT_RSA_PEM = """-----BEGIN PRIVATE KEY-----
MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQCzr+PZqf6u837c
j+igCwaoMBhlnWDEuHMSmOLH/cDkZdV6R+p2RZSQ00ZSBCMpLL/EyDqcE2wjilUr
ySpLTjbw27xXnBoFw9MZH2iuIF366EnBAKg50foQSZPMZZFso1jFvYvSrsbYMNOp
NdrLtQ25YpXAj/mogwUX1ToJTaDBvel7QrXAcdhRA0CURgD91DtU+l6VRh3CrvP6
GyT7KtExILLMlE5eq3TVHSy48E8/BuVdLNBdSOEqOjJXYP/m3/m7jeqG07tfA3wB
ps9BtP9CqGq/urd2oz1mhz10I9PhM7my5bgiOLHZBvg1ptXnAH33kAh7wN8zcVnk
JHl8UWoHAgMBAAECggEAPp82EU2lbON/eu7Ma7pr/4GDfyZx6x09PWX64ygUaYTz
+UHG/KETPcXj5AF9H4Rw8Ou3QV2jel9jf3cEPmpry1VJNl840nmEwGSp3sV4+1Cp
I5JPDpeXRsXdtIZRQENNVNzSNgKjWgTqPzZ9ojDfL5SkDBAhOhEvXTb6mvNq6xnm
Y64hcTwTDxyoG5Qos6sss53Vv5J+igyjtD1yG3CJXyuTKPGDjdudSQYVYvzQBeVr
OJzri0B1va1KaFEhmusv7y4NT+XFmpJcbFcNM0RifbbAZEpLeQ1br7B6IMzxvOIw
DZdfHiEdccRBd7QkHBKvDbkJuCDxOGm0gG2BoCP6wQKBgQDsvX4TwfZpljD3CKYN
z1QMgIxE71EY8yc8bKpfpCoaCfGE7DB01DC+LGFKrQEdoZsaoZdkItUQDru3QPqw
qIzN7UC+VZxDUcvRXcl0CEtk9nhHtyKTFVX4ZI2jUD0/jCoF6OABIHXddgZNN5b2
oqBp43GiFKI5himdBYBmwilwWwKBgQDCTivfPnFXeGGVlKIkxQIyQC6CxHD1yQnZ
b9Zh45JH+A21C0nLvT2GdLBsZCRsIyTDT/s8+MVnJD9ap571LBGXpicxanq/VU9w
jN7z/cQaI7vzBwozlgRRJVjO8J8WD2mAUpeM+x+BaYd9wXlHMGSdzYyybXTNYmAS
el7Tt6wcxQKBgD5xRL3lXR9AdC3UZCgkVWDuzxCnptZT3Dd92fpcDJbNpJyQx78o
8KpYflj6BN9R7t05XfsVjOktWaneQ8Ew0+LE/1y0rAC9pGrWt/oY7fn1YIhZ746o
BAL+UrWOxnjqeXMRl3P0oeIF7WeUkAcBohoL2b8MfjV6A6Pc/Z8c+10dAoGAKqSb
TkhW+Zpq2Dghia5O+BZL3tkb7WUsqzK3Ow6FuRPAdl4+2N70VMDhQziLIcxoshCo
k84JDMTQvqWQ5j/AsKZ/bYHv5HPllk7kU2n7Er2K7yA5Ze7jjaeDoQ7/6wiA3+/A
YOlwFafCW6ANbMk7G8LTwQjynGydpxCCJTbnJ/0CgYEAkBsMsYzGFA3dax2SjEuu
kzSMd5CNRnSUIEvkEtwtuFWwVSBp+EmEuL/j67+XdJ1V9/hVh8QsriWVlr3gbS5F
ObcY9WWAl9CwLRlBjp2QKQRzbg1P1608gcqA3ePi7/psTO332q3YBR1nYe7s7VRV
orLyAE2SpSrRYUkemuAJaoA=
-----END PRIVATE KEY-----
"""


def _bigquery_dsn() -> str:
    import base64
    import json

    info = {
        "type": "service_account",
        "project_id": "sp15f-test-project",
        "private_key_id": "abc123",
        "private_key": _FAKE_SERVICE_ACCOUNT_RSA_PEM,
        "client_email": "sp15f-test@sp15f-test-project.iam.gserviceaccount.com",
        "client_id": "123456789",
        "token_uri": "https://oauth2.googleapis.com/token",
    }
    encoded = base64.b64encode(json.dumps(info).encode()).decode()
    return f"bigquery://sp15f-test-project/sp15f_dataset?credentials_base64={encoded}"


def test_materialize_bigquery_connector_rejects_non_select(conn, session, tenant):
    params = ReaderConnectorBigQueryParams(secretName="does-not-matter", query="DELETE FROM towns")
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="query rejected"):
        connector_runtime.materialize_bigquery_connector(
            conn,
            secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
            node_id="bq1",
            params=params,
            view_name="node_bq1",
        )


def test_materialize_bigquery_connector_wrong_secret_kind_raises(conn, session, tenant, user):
    _create_secret(
        session,
        tenant,
        user,
        name="bearer-secret",
        kind="bearer_token",
        payload={"kind": "bearer_token", "token": "tok"},
    )
    params = ReaderConnectorBigQueryParams(secretName="bearer-secret", query="SELECT 1")
    with pytest.raises(
        connector_runtime.ConnectorRuntimeError, match="not usable by reader.connector.bigquery"
    ):
        connector_runtime.materialize_bigquery_connector(
            conn,
            secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
            node_id="bq2",
            params=params,
            view_name="node_bq2",
        )


def test_materialize_bigquery_connector_missing_secret_raises(conn, session, tenant):
    params = ReaderConnectorBigQueryParams(secretName="does-not-exist", query="SELECT 1")
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="not found"):
        connector_runtime.materialize_bigquery_connector(
            conn,
            secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
            node_id="bq3",
            params=params,
            view_name="node_bq3",
        )


def test_bigquery_dialect_resolves_without_network_given_well_formed_credentials():
    # Vérifie la forme du DSN (BigQueryDsnPayload) sans se connecter à un
    # vrai projet BigQuery. Contrairement à
    # test_snowflake_dialect_resolves_lazily_without_network, sa.create_engine()
    # n'est PAS totalement paresseux pour ce dialecte : il construit
    # localement des Credentials à partir du JSON de compte de service
    # embarqué dans `credentials_base64` — d'où l'usage d'une clé RSA
    # syntaxiquement valide (bien que jetable) plutôt que d'un texte
    # arbitraire, sans quoi cet appel échouerait localement avant même
    # d'atteindre ce test. Aucun appel réseau n'a lieu ici (pas de
    # .connect()) — vérifié empiriquement (design Vague 2 §6.1).
    import sqlalchemy as sa

    engine = sa.create_engine(_bigquery_dsn())
    try:
        assert engine.dialect.name == "bigquery"
    finally:
        engine.dispose()


from app.pipelines.ops.schemas import ReaderConnectorMssqlParams  # noqa: E402


def test_materialize_mssql_connector_rejects_non_select(conn, session, tenant):
    params = ReaderConnectorMssqlParams(secretName="does-not-matter", query="DELETE FROM towns")
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="query rejected"):
        connector_runtime.materialize_mssql_connector(
            conn,
            secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
            node_id="ms1",
            params=params,
            view_name="node_ms1",
        )


def test_materialize_mssql_connector_wrong_secret_kind_raises(conn, session, tenant, user):
    _create_secret(
        session,
        tenant,
        user,
        name="bearer-secret",
        kind="bearer_token",
        payload={"kind": "bearer_token", "token": "tok"},
    )
    params = ReaderConnectorMssqlParams(secretName="bearer-secret", query="SELECT 1")
    with pytest.raises(
        connector_runtime.ConnectorRuntimeError, match="not usable by reader.connector.mssql"
    ):
        connector_runtime.materialize_mssql_connector(
            conn,
            secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
            node_id="ms2",
            params=params,
            view_name="node_ms2",
        )


def test_materialize_mssql_connector_missing_secret_raises(conn, session, tenant):
    params = ReaderConnectorMssqlParams(secretName="does-not-exist", query="SELECT 1")
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="not found"):
        connector_runtime.materialize_mssql_connector(
            conn,
            secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
            node_id="ms3",
            params=params,
            view_name="node_ms3",
        )


def test_mssql_dialect_resolves_lazily_without_network():
    # Vérifie la forme du DSN (Vague 2 §6.1) sans se connecter à un vrai
    # serveur : comme pour postgres/snowflake (et contrairement à bigquery,
    # cf. ci-dessus), sa.create_engine() pour le dialecte "mssql+pymssql"
    # est paresseux — aucun appel réseau avant .connect(). Ce test
    # échouerait si pymssql n'était pas installé, ou si le DSN n'était pas
    # de la forme attendue (mssql+pymssql://user:pass@host:port/dbname,
    # cf. ReaderConnectorMssqlParams).
    import sqlalchemy as sa

    engine = sa.create_engine("mssql+pymssql://u:s3cr3t-pass@myhost:1433/mydb")
    try:
        assert engine.dialect.name == "mssql"
        assert engine.dialect.driver == "pymssql"
        assert "s3cr3t-pass" not in str(engine.url)  # le mot de passe est masqué par défaut
    finally:
        engine.dispose()


from app.pipelines.ops.schemas import ReaderConnectorOracleParams  # noqa: E402


def test_materialize_oracle_connector_rejects_non_select(conn, session, tenant):
    params = ReaderConnectorOracleParams(secretName="does-not-matter", query="DELETE FROM towns")
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="query rejected"):
        connector_runtime.materialize_oracle_connector(
            conn,
            secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
            node_id="ora1",
            params=params,
            view_name="node_ora1",
        )


def test_materialize_oracle_connector_wrong_secret_kind_raises(conn, session, tenant, user):
    _create_secret(
        session,
        tenant,
        user,
        name="bearer-secret",
        kind="bearer_token",
        payload={"kind": "bearer_token", "token": "tok"},
    )
    params = ReaderConnectorOracleParams(secretName="bearer-secret", query="SELECT 1")
    with pytest.raises(
        connector_runtime.ConnectorRuntimeError, match="not usable by reader.connector.oracle"
    ):
        connector_runtime.materialize_oracle_connector(
            conn,
            secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
            node_id="ora2",
            params=params,
            view_name="node_ora2",
        )


def test_materialize_oracle_connector_missing_secret_raises(conn, session, tenant):
    params = ReaderConnectorOracleParams(secretName="does-not-exist", query="SELECT 1")
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="not found"):
        connector_runtime.materialize_oracle_connector(
            conn,
            secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
            node_id="ora3",
            params=params,
            view_name="node_ora3",
        )


def test_oracle_dialect_resolves_lazily_in_thin_mode_without_network():
    # Vérifie la forme du DSN (Vague 2 §6.1) sans se connecter à un vrai
    # serveur : comme pour postgres/snowflake/mssql (et contrairement à
    # bigquery, cf. ci-dessus), sa.create_engine() pour le dialecte
    # "oracle+oracledb" est paresseux — aucun appel réseau avant .connect()
    # (vérifié empiriquement : retour immédiat, aucune exception). Vérifie
    # aussi que le mode thin (pur Python, sans client Oracle natif) est bien
    # celui utilisé par défaut, sans appel explicite à
    # oracledb.init_oracle_client() ni thick_mode=True — vérifié
    # empiriquement contre oracledb.is_thin_mode() (True par défaut avant
    # toute connexion, cf. ReaderConnectorOracleParams/OracleDsnPayload pour
    # la vérification contre le code source réel du dialecte SQLAlchemy).
    import oracledb
    import sqlalchemy as sa

    engine = sa.create_engine(
        "oracle+oracledb://scott:s3cr3t-pass@myhost:1521/?service_name=orclpdb1"
    )
    try:
        assert engine.dialect.name == "oracle"
        assert engine.dialect.driver == "oracledb"
        assert "s3cr3t-pass" not in str(engine.url)  # le mot de passe est masqué par défaut
        assert oracledb.is_thin_mode() is True
    finally:
        engine.dispose()


def test_postgres_secret_resolver_get_returns_payload(session, tenant, user):
    _create_secret(
        session,
        tenant,
        user,
        name="my-bearer",
        kind="bearer_token",
        payload={
            "kind": "bearer_token",
            "token": "s3cr3t-tok",
        },
    )
    resolver = connector_runtime.PostgresSecretResolver(session, tenant.id, user)
    payload = resolver.get("my-bearer")
    assert payload.kind == "bearer_token"
    assert payload.token == "s3cr3t-tok"


def test_postgres_secret_resolver_get_raises_keyerror_when_missing(session, tenant):
    resolver = connector_runtime.PostgresSecretResolver(session, tenant.id, user)
    with pytest.raises(KeyError):
        resolver.get("does-not-exist")


def test_postgres_secret_resolver_get_does_not_mask_backend_failure_as_not_found(
    session, tenant, user, monkeypatch
):
    # Un secret RÉEL existe (donc le "not found" serait faux), mais le
    # backend de chiffrement ne peut pas déchiffrer sans
    # CORE_SECRETS_MASTER_KEY (cf. app.secrets.crypto.load_master_key) : la
    # KeyError('CORE_SECRETS_MASTER_KEY') levée par os.environ[...] ne doit
    # jamais être confondue avec la KeyError(name) « secret absent » de ce
    # Protocol.
    _create_secret(
        session,
        tenant,
        user,
        name="my-bearer",
        kind="bearer_token",
        payload={
            "kind": "bearer_token",
            "token": "s3cr3t-tok",
        },
    )
    monkeypatch.delenv("CORE_SECRETS_MASTER_KEY", raising=False)
    resolver = connector_runtime.PostgresSecretResolver(session, tenant.id, user)
    with pytest.raises(RuntimeError) as exc_info:
        resolver.get("my-bearer")
    message = str(exc_info.value)
    assert "not found" not in message
    assert "CORE_SECRETS_MASTER_KEY" in message


from dlt.common.configuration.specs import (  # noqa: E402
    AwsCredentials,
    AzureCredentialsWithoutDefaults,
    GcpServiceAccountCredentials,
)

from app.pipelines.ops.schemas import ReaderConnectorBlobParams  # noqa: E402


def test_materialize_blob_connector_rejects_wrong_secret_kind(conn):
    class _FakeResolver:
        def get(self, name):
            from app.secrets.schemas import PostgresDsnPayload

            return PostgresDsnPayload(dsn="postgresql://x")

    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="s3_credentials"):
        connector_runtime.materialize_blob_connector(
            conn,
            secret_resolver=_FakeResolver(),
            node_id="n1",
            params=ReaderConnectorBlobParams(
                secretName="s1", path="s3://bucket/data.csv", format="csv"
            ),
            view_name="out",
        )


def test_materialize_blob_connector_unsupported_scheme_raises(conn, session, tenant, user):
    _create_secret(
        session,
        tenant,
        user,
        name="s3-secret",
        kind="s3_credentials",
        payload={
            "kind": "s3_credentials",
            "awsAccessKeyId": "AKIA",
            "awsSecretAccessKey": "secret",
        },
    )
    params = ReaderConnectorBlobParams(
        secretName="s3-secret", path="ftp://host/data.csv", format="csv"
    )
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="unsupported path scheme"):
        connector_runtime.materialize_blob_connector(
            conn,
            secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
            node_id="b1",
            params=params,
            view_name="node_b1",
        )


def test_materialize_blob_connector_missing_secret_raises(conn, session, tenant):
    params = ReaderConnectorBlobParams(
        secretName="does-not-exist", path="s3://bucket/data.csv", format="csv"
    )
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="not found"):
        connector_runtime.materialize_blob_connector(
            conn,
            secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
            node_id="b2",
            params=params,
            view_name="node_b2",
        )


class _FakeBlobResource:
    """Point à l'endroit exact où intercepter la matérialisation blob sans
    infra cloud réelle : `connector_runtime.filesystem(...)` (jamais appelé
    contre un vrai S3/Azure/GCS dans ce module de test — pas d'infra
    disponible en CI, cf. brief Task 15 Step 2) puis `| reader()` puis
    `.apply_hints(...)`. `_run_dlt_and_attach` est monkeypatché séparément
    pour ne jamais réellement lancer dlt.pipeline().run() contre ce faux
    objet."""

    def __or__(self, other):
        return self

    def add_map(self, fn):
        return self

    def apply_hints(self, **kwargs):
        pass


def _patch_blob_internals(monkeypatch, captured):
    def _fake_filesystem(*, bucket_url, credentials=None, file_glob="*", kwargs=None):
        captured["fs_kwargs"] = kwargs
        captured["bucket_url"] = bucket_url
        captured["credentials"] = credentials
        captured["file_glob"] = file_glob
        return _FakeBlobResource()

    def _fake_reader_factory(name):
        def _reader():
            captured["reader"] = name
            return _FakeBlobResource()

        return _reader

    monkeypatch.setattr(connector_runtime, "filesystem", _fake_filesystem)
    monkeypatch.setattr(connector_runtime, "read_csv", _fake_reader_factory("csv"))
    monkeypatch.setattr(connector_runtime, "read_jsonl", _fake_reader_factory("jsonl"))
    monkeypatch.setattr(connector_runtime, "read_parquet", _fake_reader_factory("parquet"))
    monkeypatch.setattr(
        connector_runtime,
        "_BLOB_READERS",
        {
            "csv": connector_runtime.read_csv,
            "jsonl": connector_runtime.read_jsonl,
            "parquet": connector_runtime.read_parquet,
        },
    )
    monkeypatch.setattr(
        connector_runtime,
        "_run_dlt_and_attach",
        lambda c, resource, *, node_id, view_name: c.execute(
            f'CREATE TEMP TABLE "{view_name}" AS SELECT 1 AS a'
        ),
    )


def test_materialize_blob_connector_builds_aws_credentials_and_splits_path(
    monkeypatch, conn, session, tenant, user
):
    _create_secret(
        session,
        tenant,
        user,
        name="s3-secret",
        kind="s3_credentials",
        payload={
            "kind": "s3_credentials",
            "awsAccessKeyId": "AKIA123",
            "awsSecretAccessKey": "shh",
            "endpointUrl": "http://minio.local:9000",
            "bucketUrl": "s3://bucket/prefix",
        },
    )
    captured: dict = {}
    _patch_blob_internals(monkeypatch, captured)
    monkeypatch.setattr("socket.getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("93.184.216.34", 0))])

    params = ReaderConnectorBlobParams(
        secretName="s3-secret", path="s3://bucket/prefix/data.csv", format="csv"
    )
    connector_runtime.materialize_blob_connector(
        conn,
        secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
        node_id="b3",
        params=params,
        view_name="node_b3",
    )

    assert captured["bucket_url"] == "s3://bucket"
    assert captured["file_glob"] == "prefix/data.csv"
    assert captured["reader"] == "csv"
    creds = captured["credentials"]
    assert isinstance(creds, AwsCredentials)
    assert creds.aws_access_key_id == "AKIA123"
    assert creds.aws_secret_access_key == "shh"
    assert creds.endpoint_url == "http://minio.local:9000"


def test_materialize_blob_connector_blocks_internal_s3_endpoint(
    monkeypatch, conn, session, tenant, user
):
    _create_secret(
        session,
        tenant,
        user,
        name="s3-internal",
        kind="s3_credentials",
        payload={
            "kind": "s3_credentials",
            "awsAccessKeyId": "AKIA123",
            "awsSecretAccessKey": "shh",
            "endpointUrl": "http://169.254.169.254",
            "bucketUrl": "s3://bucket",
        },
    )
    _patch_blob_internals(monkeypatch, {})
    params = ReaderConnectorBlobParams(
        secretName="s3-internal", path="s3://bucket/data.csv", format="csv"
    )
    with pytest.raises(connector_runtime.EgressBlockedError):
        connector_runtime.materialize_blob_connector(
            conn,
            secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
            node_id="b3x",
            params=params,
            view_name="node_b3x",
        )


def test_materialize_blob_connector_builds_azure_credentials(
    monkeypatch, conn, session, tenant, user
):
    _create_secret(
        session,
        tenant,
        user,
        name="azure-secret",
        kind="azure_blob_credentials",
        payload={
            "kind": "azure_blob_credentials",
            "accountName": "myaccount",
            "accountKey": "base64key==",
            "bucketUrl": "az://container",
        },
    )
    captured: dict = {}
    _patch_blob_internals(monkeypatch, captured)

    params = ReaderConnectorBlobParams(
        secretName="azure-secret", path="az://container/nested/data.jsonl", format="jsonl"
    )
    connector_runtime.materialize_blob_connector(
        conn,
        secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
        node_id="b4",
        params=params,
        view_name="node_b4",
    )

    assert captured["bucket_url"] == "az://container"
    assert captured["file_glob"] == "nested/data.jsonl"
    assert captured["reader"] == "jsonl"
    creds = captured["credentials"]
    assert isinstance(creds, AzureCredentialsWithoutDefaults)
    assert creds.azure_storage_account_name == "myaccount"
    assert creds.azure_storage_account_key == "base64key=="


def test_materialize_blob_connector_builds_gcs_credentials(
    monkeypatch, conn, session, tenant, user
):
    service_account_info = {
        "type": "service_account",
        "project_id": "proj1",
        "private_key_id": "kid1",
        "private_key": "-----BEGIN PRIVATE KEY-----\nabc\n-----END PRIVATE KEY-----\n",
        "client_email": "x@proj1.iam.gserviceaccount.com",
        "token_uri": "https://oauth2.googleapis.com/token",
        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
        # champ hors dataclass GcpServiceAccountCredentials, présent dans un
        # vrai JSON de compte de service GCP — doit être ignoré sans erreur
        # (vérifié empiriquement, cf. GcsCredentialsPayload).
        "universe_domain": "googleapis.com",
    }
    _create_secret(
        session,
        tenant,
        user,
        name="gcs-secret",
        kind="gcs_credentials",
        payload={
            "kind": "gcs_credentials",
            "serviceAccountInfo": service_account_info,
            "bucketUrl": "gs://bucket",
        },
    )
    captured: dict = {}
    _patch_blob_internals(monkeypatch, captured)

    params = ReaderConnectorBlobParams(
        secretName="gcs-secret", path="gs://bucket/data.parquet", format="parquet"
    )
    connector_runtime.materialize_blob_connector(
        conn,
        secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
        node_id="b5",
        params=params,
        view_name="node_b5",
    )

    assert captured["bucket_url"] == "gs://bucket"
    assert captured["file_glob"] == "data.parquet"
    assert captured["reader"] == "parquet"
    creds = captured["credentials"]
    assert isinstance(creds, GcpServiceAccountCredentials)
    assert creds.project_id == "proj1"
    assert creds.client_email == "x@proj1.iam.gserviceaccount.com"


def _blob_s3_secret(session, tenant, user, **extra):
    _create_secret(
        session,
        tenant,
        user,
        name="s3-scoped",
        kind="s3_credentials",
        payload={
            "kind": "s3_credentials",
            "awsAccessKeyId": "AKIA123",
            "awsSecretAccessKey": "shh",
            **extra,
        },
    )


@pytest.mark.parametrize(
    "path",
    [
        "s3://other-bucket/prefix/data.csv",  # autre bucket
        "s3://bucket-evil/prefix/data.csv",  # préfixe de nom de bucket
        "s3://bucket/other/data.csv",  # même bucket, hors préfixe
        "s3://bucket/prefix/../other/data.csv",  # traversée
        "s3://bucket/prefixe/data.csv",  # préfixe de chaîne, pas de segment
        "s3://BUCKET/prefix/data.csv",  # casse : refus strict
    ],
)
def test_materialize_blob_connector_refuses_path_outside_bucket_url(
    monkeypatch, conn, session, tenant, user, path
):
    _blob_s3_secret(session, tenant, user, bucketUrl="s3://bucket/prefix")
    captured: dict = {}
    _patch_blob_internals(monkeypatch, captured)
    params = ReaderConnectorBlobParams(secretName="s3-scoped", path=path, format="csv")
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="outside"):
        connector_runtime.materialize_blob_connector(
            conn,
            secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
            node_id="bo",
            params=params,
            view_name="node_bo",
        )
    assert "bucket_url" not in captured  # jamais allé jusqu'à filesystem()


def test_materialize_blob_connector_accepts_path_inside_bucket_url(
    monkeypatch, conn, session, tenant, user
):
    _blob_s3_secret(session, tenant, user, bucketUrl="s3://bucket/prefix/")
    captured: dict = {}
    _patch_blob_internals(monkeypatch, captured)
    params = ReaderConnectorBlobParams(
        secretName="s3-scoped", path="s3://bucket/prefix/sub/data.csv", format="csv"
    )
    connector_runtime.materialize_blob_connector(
        conn,
        secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
        node_id="bi",
        params=params,
        view_name="node_bi",
    )
    assert captured["bucket_url"] == "s3://bucket"
    assert captured["file_glob"] == "prefix/sub/data.csv"


@pytest.mark.parametrize(
    ("path", "accepted"),
    [("s3://bucket/x", True), ("s3://bucket-evil/x", False)],
)
def test_materialize_blob_connector_bucket_only_scope_name_boundary(
    monkeypatch, conn, session, tenant, user, path, accepted
):
    """REV-197 : « s3://bucket » ne couvre pas « s3://bucket-evil » (préfixe terminé par « / »)."""
    _blob_s3_secret(session, tenant, user, bucketUrl="s3://bucket")
    captured: dict = {}
    _patch_blob_internals(monkeypatch, captured)
    params = ReaderConnectorBlobParams(secretName="s3-scoped", path=path, format="csv")
    args = dict(
        secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
        node_id="bb",
        params=params,
        view_name="node_bb",
    )
    if accepted:
        connector_runtime.materialize_blob_connector(conn, **args)
        assert captured["bucket_url"] == "s3://bucket"
    else:
        with pytest.raises(connector_runtime.ConnectorRuntimeError, match="outside"):
            connector_runtime.materialize_blob_connector(conn, **args)
        assert "bucket_url" not in captured


def test_materialize_blob_connector_legacy_secret_without_bucket_url_fails_clearly(
    monkeypatch, conn, session, tenant, user
):
    _blob_s3_secret(session, tenant, user)  # secret chiffré avant REV-197
    _patch_blob_internals(monkeypatch, {})
    params = ReaderConnectorBlobParams(
        secretName="s3-scoped", path="s3://bucket/data.csv", format="csv"
    )
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="bucketUrl"):
        connector_runtime.materialize_blob_connector(
            conn,
            secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
            node_id="bl",
            params=params,
            view_name="node_bl",
        )


# --- P16.02 / P16.03 : garde d'egress du DSN, délais prouvés par un serveur lent ---


def _pg_params(query="SELECT 1 AS x"):
    return ReaderConnectorPostgresParams(secretName="slow-pg", query=query)


def _pg_dsn_secret(session, tenant, user, dsn):
    _create_secret(
        session,
        tenant,
        user,
        name="slow-pg",
        kind="postgres_dsn",
        payload={"kind": "postgres_dsn", "dsn": dsn},
    )


def _run_pg(conn, session, tenant, user, params):
    connector_runtime.materialize_postgres_connector(
        conn,
        secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
        node_id="slow",
        params=params,
        view_name="node_slow",
    )


@pytest.mark.parametrize(
    "dsn",
    [
        "postgresql://u:p@127.0.0.1:5432/db",
        "postgresql://u:p@10.0.0.5/db",
        "postgresql://u:p@db.example/db?host=169.254.169.254",
    ],
)
def test_postgres_dsn_internal_host_is_blocked_by_egress_guard(
    conn, session, tenant, user, monkeypatch, dsn
):
    monkeypatch.setattr(pipelines_egress, "assert_egress_allowed", _REAL_ASSERT_EGRESS_ALLOWED)
    monkeypatch.setattr(
        pipelines_egress.socket,
        "getaddrinfo",
        lambda *a, **k: [(2, 1, 6, "", ("93.184.216.34", 0))],
    )
    _pg_dsn_secret(session, tenant, user, dsn)
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="egress blocked"):
        _run_pg(conn, session, tenant, user, _pg_params())


def test_postgres_connect_timeout_against_a_server_that_never_answers(
    conn, session, tenant, user, monkeypatch
):
    import socket
    import time

    monkeypatch.setenv("CORE_PIPELINES_CONNECT_TIMEOUT_S", "1")
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)  # accepte au niveau noyau, ne répond jamais au handshake
    try:
        port = srv.getsockname()[1]
        _pg_dsn_secret(session, tenant, user, f"postgresql://u:p@127.0.0.1:{port}/db")
        t0 = time.monotonic()
        with pytest.raises(connector_runtime.ConnectorRuntimeError, match="extraction failed"):
            _run_pg(conn, session, tenant, user, _pg_params())
        assert time.monotonic() - t0 < 8  # sans délai : bloqué indéfiniment
    finally:
        srv.close()


def test_postgres_statement_timeout_against_a_slow_query(
    conn, session, tenant, user, pg_engine, monkeypatch
):
    import time

    monkeypatch.setenv("CORE_PIPELINES_QUERY_TIMEOUT_S", "1")
    _pg_dsn_secret(session, tenant, user, _pg_dsn(pg_engine))
    t0 = time.monotonic()
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="extraction failed"):
        # pg_sleep est refusé par validate_external_select (AUD-081) : requête lourde.
        q = "SELECT count(*) AS x FROM generate_series(1, 10000000000)"
        _run_pg(conn, session, tenant, user, _pg_params(q))
    assert time.monotonic() - t0 < 6


def test_postgres_row_cap(conn, session, tenant, user, pg_engine, monkeypatch):
    monkeypatch.setenv("CORE_PIPELINES_CONNECTOR_MAX_ROWS", "5")
    _pg_dsn_secret(session, tenant, user, _pg_dsn(pg_engine))
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="plafond de 5 lignes"):
        _run_pg(
            conn, session, tenant, user, _pg_params("SELECT g AS x FROM generate_series(1,50) g")
        )


def test_rest_read_timeout_against_a_slow_server(
    conn, session, tenant, user, httpserver, monkeypatch
):
    import time

    monkeypatch.setenv("CORE_PIPELINES_QUERY_TIMEOUT_S", "1")

    def slow(_request):
        time.sleep(4)
        from werkzeug.wrappers import Response

        return Response("[]", content_type="application/json")

    httpserver.expect_request("/items").respond_with_handler(slow)
    params = ReaderConnectorRestParams(baseUrl=httpserver.url_for("/"), path="items")
    t0 = time.monotonic()
    with pytest.raises(connector_runtime.ConnectorRuntimeError):
        connector_runtime.materialize_rest_connector(
            conn,
            secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
            node_id="slowrest",
            params=params,
            view_name="node_slowrest",
        )
    assert (
        time.monotonic() - t0 < 3.5
    )  # coupé par le délai de lecture, pas par la fin de la réponse


def test_rest_row_cap(conn, session, tenant, user, httpserver, monkeypatch):
    monkeypatch.setenv("CORE_PIPELINES_CONNECTOR_MAX_ROWS", "3")
    httpserver.expect_request("/items").respond_with_json([{"id": i} for i in range(10)])
    params = ReaderConnectorRestParams(baseUrl=httpserver.url_for("/"), path="items")
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="plafond de 3 lignes"):
        connector_runtime.materialize_rest_connector(
            conn,
            secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
            node_id="cap",
            params=params,
            view_name="node_cap",
        )


def _blob_secret_and_resolver(session, tenant, user):
    _create_secret(
        session,
        tenant,
        user,
        name="s3-secret",
        kind="s3_credentials",
        payload={
            "kind": "s3_credentials",
            "awsAccessKeyId": "AKIA",
            "awsSecretAccessKey": "shh",
            "bucketUrl": "s3://bucket",
        },
    )
    return connector_runtime.PostgresSecretResolver(session, tenant.id, user)


def test_materialize_blob_connector_literal_glob_with_zero_rows_raises(
    monkeypatch, conn, session, tenant, user
):
    resolver = _blob_secret_and_resolver(session, tenant, user)
    _patch_blob_internals(monkeypatch, {})
    monkeypatch.setattr(
        connector_runtime,
        "_run_dlt_and_attach",
        lambda c, resource, *, node_id, view_name: c.execute(
            f'CREATE TEMP TABLE "{view_name}" (a INTEGER)'
        ),
    )
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="no row loaded"):
        connector_runtime.materialize_blob_connector(
            conn,
            secret_resolver=resolver,
            node_id="b10",
            params=ReaderConnectorBlobParams(
                secretName="s3-secret", path="s3://bucket/prefix/data.csv", format="csv"
            ),
            view_name="node_b10",
        )


def test_materialize_blob_connector_literal_glob_missing_table_gets_a_clear_message(
    monkeypatch, conn, session, tenant, user
):
    resolver = _blob_secret_and_resolver(session, tenant, user)
    _patch_blob_internals(monkeypatch, {})

    def _dlt_without_table(c, resource, *, node_id, view_name):
        # Même chaînage que _run_dlt_and_attach : la cause DuckDB est typée.
        raise connector_runtime.ConnectorRuntimeError(
            "reader.connector extraction failed: Catalog Error: Table with name records "
            "does not exist!"
        ) from duckdb.CatalogException("Table with name records does not exist!")

    monkeypatch.setattr(connector_runtime, "_run_dlt_and_attach", _dlt_without_table)
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="no row loaded"):
        connector_runtime.materialize_blob_connector(
            conn,
            secret_resolver=resolver,
            node_id="b11",
            params=ReaderConnectorBlobParams(
                secretName="s3-secret", path="s3://bucket/data.csv", format="csv"
            ),
            view_name="node_b11",
        )


def test_materialize_blob_connector_bucket_error_containing_does_not_exist_is_not_masked(
    monkeypatch, conn, session, tenant, user
):
    """REV-300 M2 : la reconnaissance de « table records absente » repose sur le TYPE de la
    cause (duckdb.CatalogException), pas sur la sous-chaîne « does not exist » — une erreur
    de bucket qui la contient doit ressortir telle quelle."""
    resolver = _blob_secret_and_resolver(session, tenant, user)
    _patch_blob_internals(monkeypatch, {})

    def _bucket_missing(c, resource, *, node_id, view_name):
        raise connector_runtime.ConnectorRuntimeError(
            "reader.connector extraction failed: The specified bucket does not exist"
        ) from FileNotFoundError("The specified bucket does not exist")

    monkeypatch.setattr(connector_runtime, "_run_dlt_and_attach", _bucket_missing)
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="bucket does not exist"):
        connector_runtime.materialize_blob_connector(
            conn,
            secret_resolver=resolver,
            node_id="b12",
            params=ReaderConnectorBlobParams(
                secretName="s3-secret", path="s3://bucket/data.csv", format="csv"
            ),
            view_name="node_b12",
        )


def test_materialize_blob_connector_wildcard_glob_with_zero_rows_is_accepted(
    monkeypatch, conn, session, tenant, user
):
    resolver = _blob_secret_and_resolver(session, tenant, user)
    _patch_blob_internals(monkeypatch, {})
    monkeypatch.setattr(
        connector_runtime,
        "_run_dlt_and_attach",
        lambda c, resource, *, node_id, view_name: c.execute(
            f'CREATE TEMP TABLE "{view_name}" (a INTEGER)'
        ),
    )
    connector_runtime.materialize_blob_connector(
        conn,
        secret_resolver=resolver,
        node_id="b12",
        params=ReaderConnectorBlobParams(
            secretName="s3-secret", path="s3://bucket/prefix/*.csv", format="csv"
        ),
        view_name="node_b12",
    )
    assert conn.execute('SELECT count(*) FROM "node_b12"').fetchone() == (0,)


def _local_csv_files(tmp_path, sizes):
    """sizes = {nom: nb_lignes}. `filesystem` dlt réel sur un dossier local."""
    from dlt.sources.filesystem import filesystem

    for name, n in sizes.items():
        (tmp_path / name).write_text("x\n" + "\n".join(str(i) for i in range(n)) + "\n")
    return filesystem(bucket_url=str(tmp_path), file_glob="*.csv")


def _run_capped(conn, tmp_path, sizes):
    files = _local_csv_files(tmp_path, sizes)
    resource = connector_runtime._blob_resource(files, connector_runtime.read_csv())
    resource.apply_hints(table_name="records", write_disposition="replace")
    connector_runtime._run_dlt_and_attach(conn, resource, node_id="cap", view_name="node_cap")


def test_blob_file_cap(conn, tmp_path, monkeypatch):
    monkeypatch.setenv("CORE_PIPELINES_BLOB_MAX_FILES", "2")
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="plafond de 2 fichiers"):
        _run_capped(conn, tmp_path, {"a.csv": 1, "b.csv": 1, "c.csv": 1})


def test_blob_byte_cap(conn, tmp_path, monkeypatch):
    monkeypatch.setenv("CORE_PIPELINES_BLOB_MAX_BYTES", "10")
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="plafond de 10 octets"):
        _run_capped(conn, tmp_path, {"a.csv": 50})


def test_blob_row_cap(conn, tmp_path, monkeypatch):
    monkeypatch.setenv("CORE_PIPELINES_CONNECTOR_MAX_ROWS", "3")
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="plafond de 3 lignes"):
        _run_capped(conn, tmp_path, {"a.csv": 10})


def test_blob_deadline(conn, tmp_path, monkeypatch):
    monkeypatch.setattr(connector_runtime, "_blob_timeout_s", lambda: -1)  # échéance déjà passée
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="délai de -1s dépassé"):
        _run_capped(conn, tmp_path, {"a.csv": 2})


def test_materialize_blob_connector_refuses_recursive_glob(
    monkeypatch, conn, session, tenant, user
):
    _blob_s3_secret(session, tenant, user, bucketUrl="s3://bucket/prefix/")
    captured: dict = {}
    _patch_blob_internals(monkeypatch, captured)
    params = ReaderConnectorBlobParams(
        secretName="s3-scoped", path="s3://bucket/prefix/**/*.csv", format="csv"
    )
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="joker récursif"):
        connector_runtime.materialize_blob_connector(
            conn,
            secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
            node_id="bg",
            params=params,
            view_name="node_bg",
        )
    assert "bucket_url" not in captured


def test_blob_gzip_decompressed_bytes_are_capped(conn, tmp_path, monkeypatch):
    import gzip

    from dlt.sources.filesystem import filesystem

    # ~400 Ko décompressés pour ~1 Ko compressé : la taille annoncée passe sous
    # le plafond, les octets décompressés non.
    (tmp_path / "a.csv.gz").write_bytes(gzip.compress(b"x\n" + b"0\n" * 200_000))
    monkeypatch.setenv("CORE_PIPELINES_BLOB_MAX_BYTES", "50000")
    files = filesystem(bucket_url=str(tmp_path), file_glob="*.csv.gz")
    resource = connector_runtime._blob_resource(files, connector_runtime.read_csv())
    resource.apply_hints(table_name="records", write_disposition="replace")
    with pytest.raises(Exception, match="octets décompressés"):
        connector_runtime._run_dlt_and_attach(conn, resource, node_id="gz", view_name="node_gz")


def test_blob_under_caps_loads_all_rows(conn, tmp_path):
    _run_capped(conn, tmp_path, {"a.csv": 4, "b.csv": 3})
    assert conn.execute("SELECT count(*) FROM node_cap").fetchone()[0] == 7


def test_materialize_blob_connector_passes_provider_timeouts(
    monkeypatch, conn, session, tenant, user
):
    monkeypatch.setenv("CORE_PIPELINES_CONNECT_TIMEOUT_S", "7")
    monkeypatch.setenv("CORE_PIPELINES_QUERY_TIMEOUT_S", "42")
    _create_secret(
        session,
        tenant,
        user,
        name="s3-t",
        kind="s3_credentials",
        payload={
            "kind": "s3_credentials",
            "awsAccessKeyId": "AKIA123",
            "awsSecretAccessKey": "shh",
            "bucketUrl": "s3://bucket",
        },
    )
    captured: dict = {}
    _patch_blob_internals(monkeypatch, captured)
    connector_runtime.materialize_blob_connector(
        conn,
        secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
        node_id="bt",
        params=ReaderConnectorBlobParams(
            secretName="s3-t", path="s3://bucket/data.csv", format="csv"
        ),
        view_name="node_bt",
    )
    cfg = captured["fs_kwargs"]["config_kwargs"]
    assert cfg["connect_timeout"] == 7 and cfg["read_timeout"] == 42


def test_materialize_blob_connector_pins_the_s3_endpoint_resolver(
    monkeypatch, conn, session, tenant, user
):
    from app.pipelines.egress import PinnedAioResolver

    _create_secret(
        session,
        tenant,
        user,
        name="s3-pin",
        kind="s3_credentials",
        payload={
            "kind": "s3_credentials",
            "awsAccessKeyId": "AKIA123",
            "awsSecretAccessKey": "shh",
            "bucketUrl": "s3://bucket",
            "endpointUrl": "http://minio.local:9000",
        },
    )
    captured: dict = {}
    _patch_blob_internals(monkeypatch, captured)
    monkeypatch.setattr("socket.getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("93.184.216.34", 0))])
    connector_runtime.materialize_blob_connector(
        conn,
        secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
        node_id="bp",
        params=ReaderConnectorBlobParams(
            secretName="s3-pin", path="s3://bucket/data.csv", format="csv"
        ),
        view_name="node_bp",
    )
    cfg = captured["fs_kwargs"]["config_kwargs"]
    assert isinstance(cfg["connector_args"]["resolver"], PinnedAioResolver)


def test_materialize_blob_connector_without_endpoint_has_no_custom_resolver(
    monkeypatch, conn, session, tenant, user
):
    _create_secret(
        session,
        tenant,
        user,
        name="s3-aws",
        kind="s3_credentials",
        payload={
            "kind": "s3_credentials",
            "awsAccessKeyId": "AKIA123",
            "awsSecretAccessKey": "shh",
            "bucketUrl": "s3://bucket",
        },
    )
    captured: dict = {}
    _patch_blob_internals(monkeypatch, captured)
    connector_runtime.materialize_blob_connector(
        conn,
        secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
        node_id="ba",
        params=ReaderConnectorBlobParams(
            secretName="s3-aws", path="s3://bucket/data.csv", format="csv"
        ),
        view_name="node_ba",
    )
    assert "connector_args" not in captured["fs_kwargs"]["config_kwargs"]


@pytest.mark.parametrize("raw", ["0", "-5"])
def test_non_positive_limit_is_refused_at_startup(monkeypatch, raw):
    from pydantic import ValidationError

    from app.settings import get_settings

    monkeypatch.setenv("CORE_PIPELINES_BLOB_MAX_FILES", raw)
    with pytest.raises(ValidationError):
        get_settings()


def test_stream_sql_passes_hostaddr_pin_to_the_driver(monkeypatch):
    seen: dict = {}

    def fake_create_engine(dsn, connect_args=None, **kw):
        seen["connect_args"] = connect_args
        raise RuntimeError("stop")

    monkeypatch.setattr(connector_runtime.sa, "create_engine", fake_create_engine)
    monkeypatch.setattr(connector_runtime, "assert_dsn_egress_allowed", lambda dsn: None)
    monkeypatch.setattr(
        connector_runtime, "dsn_pin_connect_args", lambda dsn: {"hostaddr": "93.184.216.34"}
    )
    with pytest.raises(RuntimeError, match="stop"):
        list(
            connector_runtime._stream_sql(
                "postgresql://u:p@db.example.com/d", "SELECT 1", expected_backend="postgresql"
            )
        )
    assert seen["connect_args"]["hostaddr"] == "93.184.216.34"
    assert "connect_timeout" in seen["connect_args"]  # les délais P16.03 sont conservés


def test_stream_sql_connects_to_the_pinned_ip_for_mssql(monkeypatch):
    monkeypatch.setattr(connector_runtime, "assert_dsn_egress_allowed", lambda dsn: None)
    monkeypatch.setattr(
        connector_runtime,
        "pin_dsn_host",
        lambda dsn: dsn.replace("db.example.com", "93.184.216.34"),
    )
    seen: dict = {}

    class _Engine:
        def connect(self):
            raise RuntimeError("stop")  # on ne vérifie que le DSN

        def dispose(self):
            pass

    def fake_create_engine(dsn, **kw):
        seen["dsn"] = dsn
        return _Engine()

    monkeypatch.setattr(connector_runtime.sa, "create_engine", fake_create_engine)
    with pytest.raises(RuntimeError, match="stop"):
        list(
            connector_runtime._stream_sql(
                "mssql+pymssql://u:p@db.example.com/app", "select 1", expected_backend="mssql"
            )
        )
    assert "93.184.216.34" in seen["dsn"] and "db.example.com" not in seen["dsn"]


def test_capped_reader_close_closes_the_underlying_open_file():
    import io

    class _OF:  # imite fsspec.OpenFile : flux né à l'entrée, fermé via l'OpenFile
        def __init__(self):
            self.closed = False
            self.fh = io.BytesIO(b"x")

        def __enter__(self):
            return self.fh

        def close(self):
            self.closed = True

    of = _OF()
    reader = connector_runtime._CappedReader(of, {"raw_bytes": 0}, 10)
    with reader:
        pass
    assert of.closed


def test_blob_gzip_jsonl_still_loads_rows_through_the_buffered_cap(conn, tmp_path):
    import gzip
    import json

    from dlt.sources.filesystem import filesystem

    raw = b"".join(json.dumps({"a": i}).encode() + b"\n" for i in range(5))
    (tmp_path / "a.jsonl.gz").write_bytes(gzip.compress(raw))
    files = filesystem(bucket_url=str(tmp_path), file_glob="*.jsonl.gz")
    resource = connector_runtime._blob_resource(files, connector_runtime.read_jsonl())
    resource.apply_hints(table_name="records", write_disposition="replace")
    connector_runtime._run_dlt_and_attach(conn, resource, node_id="gz2", view_name="node_gz2")
    assert conn.execute("SELECT count(*) FROM node_gz2").fetchone()[0] == 5


def test_blob_gzip_parquet_is_readable_through_a_seekable_spool(conn, tmp_path):
    """REV-323 A : parquet exige un flux seekable ; le .gz décompressé est
    spoolé (toujours plafonné par _CappedReader)."""
    import gzip
    import io as _io

    import pyarrow as pa
    import pyarrow.parquet as pq
    from dlt.sources.filesystem import filesystem

    buf = _io.BytesIO()
    pq.write_table(pa.table({"a": list(range(5))}), buf)
    (tmp_path / "a.parquet.gz").write_bytes(gzip.compress(buf.getvalue()))
    files = filesystem(bucket_url=str(tmp_path), file_glob="*.parquet.gz")
    resource = connector_runtime._blob_resource(
        files, connector_runtime.read_parquet(), seekable=True
    )
    resource.apply_hints(table_name="records", write_disposition="replace")
    connector_runtime._run_dlt_and_attach(conn, resource, node_id="gz3", view_name="node_gz3")
    assert conn.execute("SELECT count(*) FROM node_gz3").fetchone()[0] == 5


def test_blob_format_parquet_requests_a_seekable_stream():
    import inspect

    assert "seekable=" in inspect.getsource(connector_runtime.materialize_blob_connector)


# --- REV-110 : Databricks ---------------------------------------------------

from app.pipelines.ops.schemas import ReaderConnectorDatabricksParams  # noqa: E402

_DBX_DSN = "databricks://token:dapi1@adb-1.azuredatabricks.net?http_path=/sql/1.0/warehouses/a"


def test_materialize_databricks_connector_rejects_non_select(conn, session, tenant):
    params = ReaderConnectorDatabricksParams(secretName="x", query="DELETE FROM t")
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="query rejected"):
        connector_runtime.materialize_databricks_connector(
            conn,
            secret_resolver=None,
            node_id="dbx1",
            params=params,
            view_name="node_dbx1",
        )


def test_materialize_databricks_connector_wrong_secret_kind_raises(conn, session, tenant, user):
    _create_secret(
        session,
        tenant,
        user,
        name="bearer-dbx",
        kind="bearer_token",
        payload={"kind": "bearer_token", "token": "tok"},
    )
    params = ReaderConnectorDatabricksParams(secretName="bearer-dbx", query="SELECT 1")
    with pytest.raises(
        connector_runtime.ConnectorRuntimeError, match="not usable by reader.connector.databricks"
    ):
        connector_runtime.materialize_databricks_connector(
            conn,
            secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
            node_id="dbx2",
            params=params,
            view_name="node_dbx2",
        )


def test_databricks_dialect_resolves_lazily_and_stream_applies_guard_and_timeout(monkeypatch):
    # Le dialecte se résout par entry point, sans réseau avant .connect().
    import sqlalchemy as sa

    engine = sa.create_engine(_DBX_DSN)
    assert engine.dialect.name == "databricks"
    engine.dispose()
    seen: dict = {"guarded": []}

    def fake_create_engine(dsn, connect_args=None, **kw):
        seen["connect_args"] = connect_args
        raise RuntimeError("stop")

    monkeypatch.setattr(connector_runtime.sa, "create_engine", fake_create_engine)
    monkeypatch.setattr(
        connector_runtime, "assert_dsn_egress_allowed", lambda d: seen["guarded"].append(d)
    )
    with pytest.raises(RuntimeError, match="stop"):
        list(connector_runtime._stream_sql(_DBX_DSN, "SELECT 1", expected_backend="databricks"))
    assert seen["guarded"] == [_DBX_DSN]  # hôte du workspace : garde d'egress appliquée
    assert "_socket_timeout" in seen["connect_args"]


# --- REV-110 : Redshift (délai d'attente) -----------------------------------

_RS = "postgresql://u:p@c1.abc.eu-west-1.redshift.amazonaws.com:5439/dev"


def test_timeout_args_drop_options_for_redshift_host_only():
    pg = connector_runtime._timeout_connect_args("postgresql", "db.example.com")
    assert "options" in pg  # PostgreSQL ordinaire : inchangé
    for host in (
        "c1.abc.eu-west-1.redshift.amazonaws.com",
        "wg.123.eu-west-1.redshift-serverless.amazonaws.com",
        "c1.abc.cn-north-1.redshift.amazonaws.com.cn",
        "C1.ABC.EU-WEST-1.REDSHIFT.AMAZONAWS.COM",
        "c1.abc.eu-west-1.redshift.amazonaws.com.",  # FQDN à point final
    ):
        rs = connector_runtime._timeout_connect_args("postgresql", host)
        assert "options" not in rs and "connect_timeout" in rs


def test_stream_sql_sets_statement_timeout_by_listener_on_redshift(monkeypatch):
    seen: dict = {}

    def fake_create_engine(dsn, connect_args=None, **kw):
        seen["connect_args"] = connect_args
        return "engine"

    def fake_listen(engine, event, fn):
        seen["listener"] = (event, fn)
        raise RuntimeError("stop")

    monkeypatch.setattr(connector_runtime.sa, "create_engine", fake_create_engine)
    monkeypatch.setattr(connector_runtime.sa.event, "listen", fake_listen)
    monkeypatch.setattr(connector_runtime, "assert_dsn_egress_allowed", lambda dsn: None)
    monkeypatch.setattr(connector_runtime, "dsn_pin_connect_args", lambda dsn: {})
    monkeypatch.setenv("CORE_PIPELINES_QUERY_TIMEOUT_S", "7")
    with pytest.raises(RuntimeError, match="stop"):
        list(connector_runtime._stream_sql(_RS, "SELECT 1", expected_backend="postgresql"))
    assert "options" not in seen["connect_args"]
    event, fn = seen["listener"]
    assert event == "connect"
    executed: list[str] = []

    class Cur:
        def execute(self, sql):
            executed.append(sql)

        def close(self):
            pass

    class Dbapi:
        def cursor(self):
            return Cur()

    fn(Dbapi(), None)
    assert executed == ["SET statement_timeout TO 7000"]


@pytest.mark.redshift_manual
def test_redshift_real_cluster_round_trip():
    # Manuel uniquement (aucun émulateur Redshift) : CORE_TEST_REDSHIFT_DSN.
    dsn = os.environ.get("CORE_TEST_REDSHIFT_DSN")
    if not dsn:
        pytest.skip("CORE_TEST_REDSHIFT_DSN non défini — test Redshift manuel (REV-110)")
    assert list(
        connector_runtime._stream_sql(dsn, "SELECT 1 AS x", expected_backend="postgresql")
    ) == [{"x": 1}]


@pytest.mark.databricks_manual
def test_databricks_real_warehouse_round_trip():
    # Manuel uniquement (aucun émulateur Databricks) : CORE_TEST_DATABRICKS_DSN.
    dsn = os.environ.get("CORE_TEST_DATABRICKS_DSN")
    if not dsn:
        pytest.skip("CORE_TEST_DATABRICKS_DSN non défini — test Databricks manuel (REV-110)")
    assert list(
        connector_runtime._stream_sql(dsn, "SELECT 1 AS x", expected_backend="databricks")
    ) == [{"x": 1}]


# --- AUD-081 : lecteurs SQL externes durcis -------------------------------------


def test_stream_sql_postgres_session_is_read_only(monkeypatch):
    seen: dict = {}

    def fake_create_engine(dsn, connect_args=None, **kw):
        seen["connect_args"] = connect_args
        raise RuntimeError("stop")

    monkeypatch.setattr(connector_runtime.sa, "create_engine", fake_create_engine)
    monkeypatch.setattr(connector_runtime, "assert_dsn_egress_allowed", lambda dsn: None)
    monkeypatch.setattr(connector_runtime, "dsn_pin_connect_args", lambda dsn: {})
    with pytest.raises(RuntimeError, match="stop"):
        list(
            connector_runtime._stream_sql(
                "postgresql://u:p@h/db", "SELECT 1", expected_backend="postgresql"
            )
        )
    assert "-c default_transaction_read_only=on" in seen["connect_args"]["options"]
    # Les writers externes partagent _timeout_connect_args : jamais en lecture seule.
    assert "read_only" not in connector_runtime._timeout_connect_args("postgresql")["options"]


def test_stream_sql_refuses_a_dialect_foreign_to_the_secret(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("create_engine ne doit pas être appelé")

    monkeypatch.setattr(connector_runtime.sa, "create_engine", boom)
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="sqlite"):
        list(
            connector_runtime._stream_sql(
                "sqlite:////tmp/x.db", "SELECT 1", expected_backend="postgresql"
            )
        )


def test_materialize_postgres_connector_rejects_side_effect_functions(
    conn, session, tenant, pg_secret
):
    params = ReaderConnectorPostgresParams(
        secretName="warehouse-pg", query="SELECT pg_terminate_backend(1)"
    )
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="query rejected"):
        connector_runtime.materialize_postgres_connector(
            conn,
            secret_resolver=connector_runtime.PostgresSecretResolver(session, tenant.id, user),
            node_id="p2",
            params=params,
            view_name="node_p2",
        )


def test_postgres_reader_session_is_read_only_on_a_real_server(
    conn, session, tenant, user, pg_engine
):
    # AUD-081 : vérifié côté serveur, pas seulement dans connect_args.
    _pg_dsn_secret(session, tenant, user, _pg_dsn(pg_engine))
    q = "SELECT current_setting('transaction_read_only') AS ro"
    _run_pg(conn, session, tenant, user, _pg_params(q))
    assert conn.execute("SELECT ro FROM node_slow").fetchall() == [("on",)]
