#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Empreintes de données avant/après une montée de version (porte V5, OPS-07).

Par table : nombre de lignes + empreinte md5 de l'ensemble des lignes (ordre indifférent),
calculée en SQL sur les colonnes présentes AVANT la montée : une colonne ajoutée par une
migration ne fausse rien, une valeur modifiée ou une ligne perdue est détectée.

Usage : upgrade_snapshot.py snapshot <dsn> <sortie.json>
        upgrade_snapshot.py verify <dsn> <avant.json> [--allow <expected-changes.json>]"""

import argparse
import json
import pathlib
import sys

from sqlalchemy import create_engine, text

EXCLUDED = {"alembic_version", "spatial_ref_sys"}
EXCLUDED_PREFIXES = ("procrastinate_",)
# Écrites par le simple fait que la stack tourne (limiteur, évaluations, curseurs, sessions) :
# existence vérifiée, contenu non comparé.
VOLATILE = {
    "rate_limit_counters",
    "alert_evaluations",
    "outbox",
    "pipeline_reader_state",
    "file_trigger_seen",
    "users",
}
APPEND_ONLY = {"audit_log"}  # peut croître pendant la montée, jamais décroître


def _tables(conn, schema):
    rows = conn.execute(
        text(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = :s AND table_type = 'BASE TABLE' ORDER BY 1"
        ),
        {"s": schema},
    ).scalars()
    return [t for t in rows if t not in EXCLUDED and not t.startswith(EXCLUDED_PREFIXES)]


def _columns(conn, schema, table):
    return list(
        conn.execute(
            text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = :s AND table_name = :t ORDER BY ordinal_position"
            ),
            {"s": schema, "t": table},
        ).scalars()
    )


def _measure(conn, schema, table, columns, with_digest):
    q = conn.dialect.identifier_preparer.quote
    rel = f"{q(schema)}.{q(table)}"
    count = conn.execute(text(f"SELECT count(*) FROM {rel}")).scalar_one()
    if not with_digest:
        return count, None
    row = ", ".join(q(c) for c in columns)
    digest = conn.execute(
        text(
            f"SELECT md5(coalesce(string_agg(h, '' ORDER BY h), '')) "
            f"FROM (SELECT md5(ROW({row})::text) AS h FROM {rel}) s"
        )
    ).scalar_one()
    return count, digest


def snapshot(conn, schema="public"):
    conn.execute(text("SET TimeZone = 'UTC'"))  # rendu texte des timestamptz stable
    out = {}
    for table in _tables(conn, schema):
        columns = _columns(conn, schema, table)
        count, digest = _measure(conn, schema, table, columns, table not in VOLATILE | APPEND_ONLY)
        out[table] = {"count": count, "columns": columns}
        if digest is not None:
            out[table]["digest"] = digest
    return out


def verify(conn, before, allowed, schema="public"):
    conn.execute(text("SET TimeZone = 'UTC'"))
    present = set(_tables(conn, schema))
    diffs = []
    for table, old in sorted(before.items()):
        if table in allowed:
            continue
        if table not in present:
            diffs.append(f"{table} : table disparue")
            continue
        missing = sorted(set(old["columns"]) - set(_columns(conn, schema, table)))
        if missing:
            diffs.append(f"{table} : colonnes disparues {missing}")
            continue
        count, digest = _measure(conn, schema, table, old["columns"], "digest" in old)
        if table in APPEND_ONLY and count < old["count"]:
            diffs.append(
                f"{table} : {old['count']} lignes avant, {count} après (journal en ajout seul)"
            )
        elif "digest" in old and (count, digest) != (old["count"], old["digest"]):
            diffs.append(f"{table} : contenu modifié ({old['count']} lignes avant, {count} après)")
    return diffs


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["snapshot", "verify"])
    parser.add_argument("dsn")
    parser.add_argument("path", type=pathlib.Path)
    parser.add_argument("--allow", type=pathlib.Path)
    args = parser.parse_args()
    with create_engine(args.dsn).connect() as conn:
        if args.mode == "snapshot":
            args.path.write_text(json.dumps(snapshot(conn), indent=2, sort_keys=True))
            return 0
        allowed = set(json.loads(args.allow.read_text())["tables"]) if args.allow else set()
        diffs = verify(conn, json.loads(args.path.read_text()), allowed)
    for diff in diffs:
        print(f"ÉCART {diff}", file=sys.stderr)
    print(f"{len(diffs)} écart(s)")
    return 1 if diffs else 0


if __name__ == "__main__":
    raise SystemExit(main())
