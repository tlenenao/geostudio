# SPDX-License-Identifier: Apache-2.0
"""Moteur d'isolation du SQL analyste (SP-11c). La frontière de sécurité est
DuckDB (SET enable_external_access=false + lock_configuration=true, cf.
run_analyst_sql), PAS ces fonctions d'AST : parse_ast/validate_select_only/
collect_table_refs servent seulement à rejeter tôt le non-SELECT et à décider
quelles vues matérialiser. Chaînes de nœuds AST confirmées par le spike
scripts/spike_duckdb_sql_sandbox.py (Task 1) — y compris SET_OPERATION_NODE,
re-confirmé directement en Task 7 via `SELECT 1 UNION SELECT 2`.

Correction empirique reportée du spike (Task 1) : `duckdb.Exception` n'existe
pas en DuckDB 1.5.4 (AttributeError à l'exécution) — la base commune réelle
de toutes les exceptions DuckDB est `duckdb.Error`, utilisée ci-dessous."""

import functools
import json
import math
import threading
from collections.abc import Iterator
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import duckdb

from app.analytics.aggregate import _EXCLUDED_PROPERTIES, _dedup_cte, _has_any_file, lake_as_of
from app.analytics.duckdb_conn import retry_on_vanished_file
from app.collections.introspection import TableInfo
from app.sql_ident import quote_ident_duckdb as _qi

ROW_CAP = 10_000
STATEMENT_TIMEOUT_S = 10.0
MEMORY_LIMIT = "512MB"
THREADS = 2

# Types de nœuds json_serialize_sql (confirmés par le spike Task 1 + re-confirmés
# en Task 7 pour SET_OPERATION_NODE via `SELECT 1 UNION SELECT 2`) :
_SELECT_NODE_TYPES = {"SELECT_NODE", "SET_OPERATION_NODE"}
_BASE_TABLE_TYPE = "BASE_TABLE"


class SqlSandboxError(Exception):
    """Erreur SQL analyste destinée à un 400."""


def parse_ast(conn: duckdb.DuckDBPyConnection, sql: str) -> dict[str, Any]:
    try:
        row = conn.execute("SELECT json_serialize_sql(?)", [sql]).fetchone()
    except duckdb.Error as exc:
        raise SqlSandboxError(f"invalid SQL: {exc}") from exc
    # json_serialize_sql toujours une seule ligne/colonne en sortie d'un SELECT
    # scalaire réussi ; la branche `is None` ne peut pas se produire en
    # pratique, mais fetchone() est typé Optional par duckdb — on le rend
    # explicite plutôt que de forcer l'indexation.
    if row is None:  # pragma: no cover
        raise SqlSandboxError("invalid SQL: no result from json_serialize_sql")
    raw = row[0]
    doc: dict[str, Any] = json.loads(raw)
    if doc.get("error"):
        raise SqlSandboxError(doc.get("error_message") or "invalid SQL")
    return doc


def validate_select_only(ast: dict[str, Any]) -> None:
    statements = ast.get("statements", [])
    if len(statements) != 1:
        raise SqlSandboxError("exactly one SELECT statement is required")
    node = statements[0].get("node", {})
    if node.get("type") not in _SELECT_NODE_TYPES:
        raise SqlSandboxError("only read-only SELECT queries are allowed")


# AUD-081 : fonctions à effet de bord qu'une requête « SELECT » peut appeler sur
# une base distante (le type du nœud racine ne suffit pas). Défense en profondeur :
# le parseur est celui de DuckDB, pas le dialecte distant ; la vraie barrière est
# la session en lecture seule (Postgres/Oracle) ou un compte en lecture seule.
_FORBIDDEN_FUNCTIONS = frozenset(
    {
        "pg_terminate_backend",
        "pg_cancel_backend",
        "pg_reload_conf",
        "pg_rotate_logfile",
        "lo_import",
        "lo_export",
        "lo_unlink",
        "pg_read_file",
        "pg_read_binary_file",
        "pg_ls_dir",
        "pg_stat_file",
        "set_config",
        "nextval",
        "setval",
        "dblink",
        "dblink_exec",
        "pg_sleep",
        "xp_cmdshell",
    }
)


def _function_names(node: Any) -> Iterator[str]:
    if isinstance(node, dict):
        if node.get("class") == "FUNCTION" and isinstance(node.get("function_name"), str):
            yield node["function_name"].lower()
        for value in node.values():
            yield from _function_names(value)
    elif isinstance(node, list):
        for value in node:
            yield from _function_names(value)


def validate_external_select(ast: dict[str, Any]) -> None:
    """SELECT seul ET aucune fonction à effet de bord (lecteurs SQL externes)."""
    validate_select_only(ast)
    bad = sorted({n for n in _function_names(ast) if n in _FORBIDDEN_FUNCTIONS})
    if bad:
        raise SqlSandboxError(f"function not allowed in a connector query: {', '.join(bad)}")


def collect_table_refs(ast: dict[str, Any]) -> set[str]:
    found: set[str] = set()

    def walk(obj: object) -> None:
        if isinstance(obj, dict):
            if obj.get("type") == _BASE_TABLE_TYPE and isinstance(obj.get("table_name"), str):
                found.add(obj["table_name"])
            for value in obj.values():
                walk(value)
        elif isinstance(obj, list):
            for value in obj:
                walk(value)

    walk(ast)
    return found


def collect_column_refs(ast: dict[str, Any]) -> set[str] | None:
    """Noms (minuscules) de colonnes lus par la requête, ou None = « toutes ».

    Projection de la matérialisation (AUD-062) : on ne copie que ces colonnes.
    Surinclusif par construction (noms pris sans résoudre les alias ni les
    tables) ; toute forme qui peut lire des colonnes sans les nommer (`*`,
    `t.*`, `COLUMNS(...)`, référence à la table entière `SELECT t FROM t`)
    renvoie None, donc le comportement d'avant."""
    names: set[str] = set()
    tables = {t.lower() for t in collect_table_refs(ast)}
    whole = False

    def walk(obj: object) -> None:
        nonlocal whole
        if isinstance(obj, dict):
            if obj.get("class") == "STAR":
                whole = True
            if obj.get("class") == "COLUMN_REF" and obj.get("column_names"):
                name = str(obj["column_names"][-1]).lower()
                names.add(name)
                if len(obj["column_names"]) == 1 and name in tables:
                    whole = True
            for value in obj.values():
                walk(value)
        elif isinstance(obj, list):
            for value in obj:
                walk(value)

    walk(ast)
    return None if whole else names


def _apply_limits(conn: duckdb.DuckDBPyConnection) -> None:
    conn.execute(f"SET memory_limit = '{MEMORY_LIMIT}'")
    conn.execute(f"SET threads = {THREADS}")


def _materialize(
    conn: duckdb.DuckDBPyConnection,
    *,
    name: str,
    table_info: TableInfo,
    base_uri: str,
    tenant_id: str,
    masked_fields: frozenset[str] = frozenset(),
    needed: set[str] | None = None,
) -> None:
    if not _has_any_file(conn, base_uri, tenant_id, name):
        raise SqlSandboxError(f"collection '{name}' has no data yet")
    cte = _dedup_cte(conn, table_info, base_uri, tenant_id, name)
    reserved = {table_info.pk_column} | _EXCLUDED_PROPERTIES | masked_fields
    # Colonnes temporelles retypées (j05-012) : le lac les stocke en texte,
    # SQL Lab doit pouvoir faire date_trunc/intervalles sans cast.
    cast = {"datetime": "TIMESTAMPTZ", "date": "DATE"}
    select_parts = [_qi(table_info.pk_column)] + [
        f"CAST({_qi(c.name)} AS {cast[c.type]}) AS {_qi(c.name)}" if c.type in cast else _qi(c.name)
        for c in table_info.columns
        if c.name not in reserved and (needed is None or c.name.lower() in needed)
    ]
    if (
        table_info.geometry_column
        and table_info.geometry_column not in reserved
        and (needed is None or table_info.geometry_column.lower() in needed)
    ):
        select_parts.append(_qi(table_info.geometry_column))
    select_list = ", ".join(select_parts)
    conn.execute(f"CREATE TEMP TABLE {_qi(name)} AS {cte} SELECT {select_list} FROM live")


def _lock_down(conn: duckdb.DuckDBPyConnection) -> None:
    conn.execute("SET enable_external_access = false")
    conn.execute("SET lock_configuration = true")


def _coerce(value: object) -> object:
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).hex()
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, float) and not math.isfinite(value):
        return None  # P25.08 : inf/NaN non sérialisables en JSON
    return value


def _execute(
    conn: duckdb.DuckDBPyConnection, sql: str
) -> tuple[list[str], list[list[object]], bool]:
    cur = conn.execute(sql)
    fetched = cur.fetchmany(ROW_CAP + 1)
    columns = [d[0] for d in cur.description]
    truncated = len(fetched) > ROW_CAP
    rows = [[_coerce(v) for v in row] for row in fetched[:ROW_CAP]]
    return columns, rows, truncated


def run_analyst_sql(
    conn: duckdb.DuckDBPyConnection,
    *,
    sql: str,
    allowed: dict[str, TableInfo],
    base_uri: str,
    tenant_id: str,
    masked_fields_by_collection: dict[str, frozenset[str]] | None = None,
    as_of_out: dict[str, str | None] | None = None,
) -> tuple[list[str], list[list[object]], bool]:
    """Exécute le SQL de l'analyste confiné aux vues autorisées. `allowed` :
    {collection_id: TableInfo}. Retourne (columns, rows, truncated). L'ordre est
    critique : matérialiser (accès externe encore ouvert) PUIS verrouiller PUIS
    exécuter — jamais l'inverse.

    Le budget de temps (STATEMENT_TIMEOUT_S) démarre AVANT la boucle de
    matérialisation et couvre tout le corps de la fonction (REV-028) : une
    collection lente/volumineuse à matérialiser (dedup CTE coûteuse) pouvait
    auparavant épuiser un worker sans jamais être interrompue, le timer ne
    couvrant que la requête finale — contournable pour épuiser un worker.

    `as_of_out` (facultatif) reçoit, par collection lue, l'horodatage du dernier
    flush CDC présent dans le lac (None = pas encore répliquée)."""
    ast = parse_ast(conn, sql)
    validate_select_only(ast)
    refs = collect_table_refs(ast)
    needed = collect_column_refs(ast)
    _apply_limits(conn)
    fired = threading.Event()

    def _fire() -> None:
        fired.set()
        conn.interrupt()

    def _check_budget() -> None:
        # Une interruption tombée hors requête DuckDB (ou avalée par lake_as_of, qui rend
        # None) est perdue : sans ce test, la suite tournerait sans borne (revue T18).
        if fired.is_set():
            raise SqlSandboxError("query exceeded the time limit")

    timer = threading.Timer(STATEMENT_TIMEOUT_S, _fire)
    timer.start()
    masked_by_collection = masked_fields_by_collection or {}
    try:
        for name in sorted(refs & set(allowed)):
            # DATA-10 : seule la matérialisation lit le lac (la requête de l'analyste
            # tourne ensuite sur les tables temporaires, accès externe coupé).
            retry_on_vanished_file(
                functools.partial(
                    _materialize,
                    conn,
                    name=name,
                    table_info=allowed[name],
                    base_uri=base_uri,
                    tenant_id=tenant_id,
                    masked_fields=masked_by_collection.get(name, frozenset()),
                    needed=needed,
                )
            )
            if as_of_out is not None:
                # DATA-03 : fraîcheur lue tant que l'accès fichier est ouvert (avant _lock_down).
                as_of_out[name] = lake_as_of(conn, base_uri, tenant_id, name)
            _check_budget()
        _lock_down(conn)
        _check_budget()
        return _execute(conn, sql)
    except duckdb.InterruptException as exc:
        raise SqlSandboxError("query exceeded the time limit") from exc
    except duckdb.Error as exc:
        raise SqlSandboxError(str(exc)) from exc
    finally:
        timer.cancel()
