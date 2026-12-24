#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Empreintes de données avant/après une montée de version (porte V5, OPS-07).

Par table : nombre de lignes + empreinte des lignes, calculée en SQL sur les colonnes
présentes AVANT la montée : une colonne ajoutée par une migration ne fausse rien, une valeur
modifiée ou une ligne perdue est détectée. L'empreinte est une somme commutative (numeric
exact) de 64 bits de md5 par ligne : ordre des lignes indifférent, mémoire constante, un seul
scan, aucun tri (pas de plafond de 1 Go comme avec un string_agg).

Conditions d'exécution (forcées ou vérifiées) :
- DSN DIRECT vers postgis (pas PgBouncer) ; tout se passe dans une transaction REPEATABLE READ
  (comptage et empreinte cohérents même si la stack écrit) et les paramètres de rendu texte
  (TimeZone, DateStyle, IntervalStyle, extra_float_digits, bytea_output) sont fixés en SET LOCAL.
- Rôle qui voit TOUTES les lignes : superuser, BYPASSRLS, ou propriétaire des tables à RLS non
  FORCE. Sinon `snapshot` et `verify` refusent (la RLS masquerait des lignes : avant = après =
  vert à vide).
- Périmètre : schéma `public` de Postgres uniquement. Le lac GeoParquet / les objets S3 ne sont
  PAS empreints ici (hors périmètre).

Exemptions (`--allow expected-changes.json --version <cible>`), versionnées :
  {"tables": {"<table>": {"version": "v0.3.0", "reason": "<pourquoi>"}}}
`version` peut être une liste (la release et le tag mouvant `edge` qui la précède). Une entrée
n'agit que si --version y figure ; raison vide refusée. Une table exemptée reste
vérifiée sur son existence et ne doit pas perdre de lignes.

Usage : upgrade_snapshot.py snapshot <dsn> <sortie.json>
        upgrade_snapshot.py verify <dsn> <avant.json> [--allow <fichier.json> --version V]"""

import argparse
import json
import pathlib
import sys

from sqlalchemy import create_engine, text

# État d'exécution de Keycloak, qui partage la base : découverte de cluster JGroups et sessions
# hors ligne, réécrits par la simple marche de la stack (la montée N-1 → N rejoue une connexion
# OIDC). Ce n'est pas une donnée GeoStudio ; les comptes et la configuration de Keycloak, eux,
# restent comparés (mesuré sur le run « Upgrade test » du 2026-12-23 : seuls ces trois écarts).
KEYCLOAK_RUNTIME = {"jgroups_ping", "offline_client_session", "offline_user_session"}
EXCLUDED = {"alembic_version", "spatial_ref_sys"} | KEYCLOAK_RUNTIME
EXCLUDED_PREFIXES = ("procrastinate_",)  # file de jobs : état de la file, pas de la donnée
# Tables dont le contenu change légitimement quand la stack tourne : comptage seul (jamais de
# baisse, sauf PURGED). Chaque entrée est justifiée ; users/tenants/items/collections n'y
# figureront JAMAIS (test). Toute nouvelle table du schéma force une décision (test d'exhaustivité).
VOLATILE = {
    # balayages de fond / reprise au démarrage : statut, tentatives, heartbeat réécrits
    "pipeline_runs": "reprise des runs, heartbeat",
    "report_runs": "cron de rapports",
    "export_jobs": "reprise des jobs pending",
    "app_export_jobs": "reprise des jobs pending",
    "collection_export_jobs": "reprise des jobs pending",
    "ingestion_jobs": "reprise des jobs pending",
    "geocode_jobs": "reprise des jobs pending",
    "raster_jobs": "reprise des jobs pending",
    "terrain3d_jobs": "reprise des jobs pending",
    "tileset3d_jobs": "reprise des jobs pending",
    "alert_evaluations": "évaluation cron des alertes",
    "quality_reports": "balayage qualité",
    "harvest_records": "moissonnage cron, enregistrements remplacés",
    "pipeline_reader_state": "curseurs incrémentaux de lecteurs",
    # télémétrie / files écrites par l'activité de la stack
    "rate_limit_counters": "limiteur partagé, fenêtres glissantes",
    "outbox": "livraison des webhooks sortants",
    "file_trigger_seen": "déclencheur S3, objets déjà vus",
    "notifications": "cloche : statuts lus/créés par les jobs",
    "llm_usage": "compteurs de jetons par jour",
    "collect_client_ops": "idempotence de collecte, purgée par âge",
    "idempotency_keys": "idempotence REST (Z04), purgée par âge",
    "collection_tile_versions": "journal de versions des tuiles (trigger d'écriture), compacté",
    "tile_cache_entries": "cache de tuiles partagé, évincé par budget (UNLOGGED)",
    "rate_limit_verified_tokens": "jetons vérifiés du limiteur, TTL 300 s (UNLOGGED)",
}
# Sous-ensemble de VOLATILE légitimement purgé par un balayage de rétention : baisse tolérée.
PURGED = {
    "pipeline_runs", "report_runs", "export_jobs", "app_export_jobs", "collection_export_jobs",
    "ingestion_jobs", "geocode_jobs", "raster_jobs", "terrain3d_jobs", "tileset3d_jobs",
    "rate_limit_counters", "outbox", "file_trigger_seen", "notifications",
    "collect_client_ops", "idempotency_keys", "harvest_records", "quality_reports",
    "alert_evaluations",
    "collection_tile_versions", "tile_cache_entries", "rate_limit_verified_tokens",
}  # fmt: skip
APPEND_ONLY = {"audit_log"}  # peut croître pendant la montée, jamais décroître
# Colonnes réécrites par la simple marche de la stack, exclues de l'empreinte (le reste de la
# table reste comparé).
IGNORED_COLUMNS = {
    "users": {"updated_at"},  # upsert à la connexion OIDC
    "harvest_sources": {"last_run_at", "last_status", "last_error", "updated_at"},
    "api_keys": {"last_used_at"},
    "pipeline_webhook_tokens": {"last_used_at"},
    "collection_indexes": {"status", "error", "updated_at"},  # balayage de construction (GEO-08)
}
NEVER_VOLATILE = {"users", "tenants", "items", "collections"}
_SETTINGS = (
    "SET LOCAL TimeZone = 'UTC'",
    "SET LOCAL DateStyle = 'ISO, MDY'",
    "SET LOCAL IntervalStyle = 'postgres'",
    "SET LOCAL extra_float_digits = 3",
    "SET LOCAL bytea_output = 'hex'",
)


def _begin(conn):
    conn.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"))  # 1re instruction
    for stmt in _SETTINGS:
        conn.execute(text(stmt))


def _require_full_visibility(conn, schema):
    """Refuse un rôle que la RLS priverait de lignes."""
    blind = list(
        conn.execute(
            text(
                "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname = :s AND c.relkind = 'r' AND c.relrowsecurity "
                "AND (c.relforcerowsecurity "
                "OR NOT pg_has_role(current_user, c.relowner, 'USAGE')) "
                "AND NOT (SELECT rolsuper OR rolbypassrls FROM pg_roles "
                "WHERE rolname = current_user) ORDER BY 1"
            ),
            {"s": schema},
        ).scalars()
    )
    if blind:
        raise SystemExit(
            f"rôle refusé : soumis à la RLS sur {blind} (ni superuser, ni BYPASSRLS, ni "
            "propriétaire). Les empreintes seraient vides ou partielles : utiliser le DSN "
            "du propriétaire des tables."
        )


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
    kept = [c for c in columns if c not in IGNORED_COLUMNS.get(table, ())]
    row = ", ".join(q(c) for c in kept)
    digest = conn.execute(
        text(
            "SELECT coalesce(sum(('x' || substr(md5(ROW(" + row + ")::text), 1, 16))"
            f"::bit(64)::bigint::numeric), 0)::text FROM {rel}"
        )
    ).scalar_one()
    return count, digest


def snapshot(conn, schema="public"):
    _begin(conn)
    _require_full_visibility(conn, schema)
    out = {}
    for table in _tables(conn, schema):
        columns = _columns(conn, schema, table)
        count, digest = _measure(
            conn, schema, table, columns, table not in VOLATILE and table not in APPEND_ONLY
        )
        out[table] = {"count": count, "columns": columns}
        if digest is not None:
            out[table]["digest"] = digest
    return out


def verify(conn, before, allowed, schema="public"):
    """`allowed` : ensemble de noms de tables exemptées (déjà filtré par version)."""
    _begin(conn)
    _require_full_visibility(conn, schema)
    present = set(_tables(conn, schema))
    diffs = []
    for table in sorted(allowed - set(before)):
        print(f"AVERTISSEMENT exemption pour une table inconnue : {table}", file=sys.stderr)
    for table, old in sorted(before.items()):
        if table not in present:
            diffs.append(f"{table} : table disparue")
            continue
        missing = sorted(set(old["columns"]) - set(_columns(conn, schema, table)))
        if missing:
            diffs.append(f"{table} : colonnes disparues {missing}")
            continue
        exempt = table in allowed
        count, digest = _measure(
            conn, schema, table, old["columns"], "digest" in old and not exempt
        )
        no_loss = table in APPEND_ONLY or (table in VOLATILE and table not in PURGED) or exempt
        if no_loss and count < old["count"]:
            diffs.append(f"{table} : {old['count']} lignes avant, {count} après (perte)")
        elif "digest" in old and not exempt and (count, digest) != (old["count"], old["digest"]):
            diffs.append(f"{table} : contenu modifié ({old['count']} lignes avant, {count} après)")
    return diffs


def load_exemptions(path, version):
    """Tables exemptées pour `version` ; refuse une entrée sans version ni raison."""
    entries = json.loads(path.read_text())["tables"]
    for name, e in entries.items():
        if not isinstance(e, dict) or not e.get("version") or not str(e.get("reason", "")).strip():
            raise SystemExit(f"exemption {name} : 'version' et 'reason' non vide requis")
    return {
        name
        for name, e in entries.items()
        if version in ([e["version"]] if isinstance(e["version"], str) else e["version"])
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["snapshot", "verify"])
    parser.add_argument("dsn")
    parser.add_argument("path", type=pathlib.Path)
    parser.add_argument("--allow", type=pathlib.Path)
    parser.add_argument("--version", help="version cible, requise avec --allow")
    args = parser.parse_args()
    if args.allow and not args.version:
        parser.error("--allow exige --version (les exemptions sont versionnées)")
    with create_engine(args.dsn).connect() as conn:
        if args.mode == "snapshot":
            args.path.write_text(json.dumps(snapshot(conn), indent=2, sort_keys=True))
            return 0
        allowed = load_exemptions(args.allow, args.version) if args.allow else set()
        diffs = verify(conn, json.loads(args.path.read_text()), allowed)
    for diff in diffs:
        print(f"ÉCART {diff}", file=sys.stderr)
    print(f"{len(diffs)} écart(s)")
    return 1 if diffs else 0


if __name__ == "__main__":
    raise SystemExit(main())
