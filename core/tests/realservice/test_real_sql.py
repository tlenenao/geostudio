# SPDX-License-Identifier: Apache-2.0
"""DATA-08 : connecteurs SQL Server et Oracle rejoués contre de vrais serveurs (aller-retour
SELECT, refus d'un non-SELECT conservé)."""

import pytest
from sqlalchemy import create_engine, text

from app.pipelines import connector_runtime
from app.pipelines.ops.schemas import ReaderConnectorMssqlParams, ReaderConnectorOracleParams
from tests.realservice.conftest import real_url, store_secret

pytestmark = pytest.mark.realservice


# Table d'essai recréée par chaque test qui la lit (aucun ordre d'exécution supposé). Le
# nettoyage est celui des conteneurs jetables (real-services.sh down / runner éphémère).
TOWNS = {
    "mssql": [
        "IF OBJECT_ID('gs_towns') IS NOT NULL DROP TABLE gs_towns",
        "CREATE TABLE gs_towns (id INT, name NVARCHAR(20))",
        "INSERT INTO gs_towns VALUES (1, N'Nord'), (2, N'Sud')",
    ],
    "oracle": [
        "BEGIN EXECUTE IMMEDIATE 'DROP TABLE gs_towns'; EXCEPTION WHEN OTHERS THEN NULL; END;",
        "CREATE TABLE gs_towns (id NUMBER(5), name VARCHAR2(20))",
        "INSERT INTO gs_towns VALUES (1, 'Nord')",
        "INSERT INTO gs_towns VALUES (2, 'Sud')",
    ],
}


def _seed(url: str, ddl: list[str]) -> None:
    engine = create_engine(url)
    with engine.begin() as c:
        for stmt in ddl:
            c.execute(text(stmt))
    engine.dispose()


def _run(materialize, params, rs_session, rs_tenant, rs_user, duck):
    materialize(
        duck,
        secret_resolver=connector_runtime.PostgresSecretResolver(rs_session, rs_tenant.id, rs_user),
        node_id="s1",
        params=params,
        view_name="node_s1",
    )
    return duck.execute("SELECT * FROM node_s1 ORDER BY 1").fetchall()


def test_mssql_round_trip(rs_session, rs_tenant, rs_user, duck, loopback_egress):
    url = real_url("mssql")
    _seed(url, TOWNS["mssql"])
    store_secret(rs_session, rs_tenant, rs_user, "ms", {"kind": "mssql_dsn", "dsn": url})
    rows = _run(
        connector_runtime.materialize_mssql_connector,
        ReaderConnectorMssqlParams(secretName="ms", query="SELECT id, name FROM gs_towns"),
        rs_session,
        rs_tenant,
        rs_user,
        duck,
    )
    assert [(int(a), b) for a, b in rows] == [(1, "Nord"), (2, "Sud")]


def test_oracle_round_trip(rs_session, rs_tenant, rs_user, duck, loopback_egress):
    url = real_url("oracle")
    _seed(url, TOWNS["oracle"])
    store_secret(rs_session, rs_tenant, rs_user, "ora", {"kind": "oracle_dsn", "dsn": url})
    rows = _run(
        connector_runtime.materialize_oracle_connector,
        ReaderConnectorOracleParams(secretName="ora", query="SELECT id, name FROM gs_towns"),
        rs_session,
        rs_tenant,
        rs_user,
        duck,
    )
    assert [(int(a), b) for a, b in rows] == [(1, "Nord"), (2, "Sud")]


def test_oracle_reads_a_table_created_just_before(loopback_egress):
    """ORA-01466 : une transaction READ ONLY (AUD-081) refuse, pendant ~1 s, une table dont le DDL
    est plus récent que la granularité SCN↔temps d'Oracle (10/10 échecs mesurés sans réessai). Un
    pipeline déclenché juste après la reconstruction d'une table source tombait dessus."""
    url = real_url("oracle")
    _seed(
        url,
        [
            "BEGIN EXECUTE IMMEDIATE 'DROP TABLE gs_fresh'; EXCEPTION WHEN OTHERS THEN NULL; END;",
            "CREATE TABLE gs_fresh (id NUMBER(5))",
            "INSERT INTO gs_fresh VALUES (7)",
        ],
    )
    rows = list(
        connector_runtime._stream_sql(url, "SELECT id FROM gs_fresh", expected_backend="oracle")
    )
    assert [int(r["id"]) for r in rows] == [7]


@pytest.mark.parametrize(
    ("family", "materialize", "params_cls", "kind"),
    [
        (
            "mssql",
            connector_runtime.materialize_mssql_connector,
            ReaderConnectorMssqlParams,
            "mssql_dsn",
        ),
        (
            "oracle",
            connector_runtime.materialize_oracle_connector,
            ReaderConnectorOracleParams,
            "oracle_dsn",
        ),
    ],
)
def test_non_select_refused_and_data_untouched(
    family, materialize, params_cls, kind, rs_session, rs_tenant, rs_user, duck, loopback_egress
):
    url = real_url(family)
    _seed(url, TOWNS[family])
    store_secret(rs_session, rs_tenant, rs_user, "x", {"kind": kind, "dsn": url})
    with pytest.raises(connector_runtime.ConnectorRuntimeError, match="rejected"):
        _run(
            materialize,
            params_cls(secretName="x", query="DELETE FROM gs_towns"),
            rs_session,
            rs_tenant,
            rs_user,
            duck,
        )
    engine = create_engine(url)
    with engine.connect() as c:
        assert c.execute(text("SELECT COUNT(*) FROM gs_towns")).scalar() == 2
    engine.dispose()
