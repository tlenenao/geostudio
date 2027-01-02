# SPDX-License-Identifier: Apache-2.0
"""Inventaire des données rattachées à un utilisateur (REV-272, Z01).

Une entrée par colonne du cœur qui désigne un utilisateur, avec ce que l'effacement (Art. 17)
en fait. Le dossier d'accès (Art. 15/20) couvre toutes ces colonnes : les sections dédiées
d'`export.py` d'abord, la section générique `records` pour le reste. Une colonne absente de
cet inventaire fait échouer `tests/test_compliance_user_data.py` : l'ajout d'une table qui
référence un utilisateur oblige à décider de son sort.

- `DELETE` : lignes supprimées par `anonymize_user` (boucle sur cet inventaire).
- `REVOKE` : révoquées ou désactivées par `revoke_user_credentials`.
- `DETACH` : acteur retiré (`erase_actor`, journal d'entité).
- `KEEP` : conservées, rattachées au compte pseudonymisé (objets de travail, traçabilité)."""

from datetime import datetime

from sqlalchemy import Table, delete, select
from sqlalchemy.orm import Session

from app.clock import iso_z
from app.db import Base, core_table_names

DELETE, REVOKE, DETACH, KEEP = "delete", "revoke", "detach", "keep"

USER_REFERENCES: dict[str, str] = {
    # K05 : accusé de réception d'une alerte (traçabilité de l'épisode), comme les journaux.
    "alert_evaluations.acknowledged_by": KEEP,
    "api_keys.created_by": REVOKE,
    "app_export_jobs.user_id": KEEP,
    "attachments.created_by": KEEP,
    "audit_log.actor_id": KEEP,  # charge utile expurgée (AUD-092)
    "collect_client_ops.actor_id": KEEP,
    "collection_export_jobs.requested_by": KEEP,
    "collection_geo_limits.created_by": KEEP,
    "collection_indexes.created_by": KEEP,
    "collection_relations.created_by": KEEP,
    "collections.owner_id": KEEP,
    "connector_secrets.created_by": KEEP,
    "entity_history.actor_id": DETACH,
    "export_jobs.user_id": KEEP,
    "extensions.owner_id": KEEP,
    "file_triggers.created_by": REVOKE,
    "geocode_jobs.created_by": KEEP,
    "group_claim_mappings.created_by": KEEP,
    "group_members.user_id": DELETE,
    "groups.created_by": KEEP,
    "idempotency_keys.actor_id": KEEP,  # Z04 : rétention 30 j, aucun contenu personnel
    "harvest_sources.owner_id": KEEP,
    "ingestion_jobs.created_by": KEEP,
    "items.owner_id": KEEP,
    "llm_usage.user_id": KEEP,  # comptabilité de quota, sans contenu
    "map_icons.created_by": KEEP,
    "notification_preferences.user_id": DELETE,
    "notifications.recipient_user_id": DELETE,
    "outbound_webhooks.created_by": REVOKE,
    "pipeline_webhook_tokens.created_by": REVOKE,
    "purge_receipts.requested_by_user_id": KEEP,  # preuve de purge (obligation légale)
    "quality_reports.requested_by": KEEP,
    "raster_jobs.created_by": KEEP,
    "sample_datasets.loaded_by": KEEP,
    "saved_queries.owner_id": DELETE,
    "share_link.created_by": REVOKE,
    "submission_tokens.created_by": REVOKE,
    "submissions.moderated_by": KEEP,
    "tenant_basemaps.created_by": KEEP,
    "tenant_brands.updated_by": KEEP,  # T13 : dernier auteur de la marque du tenant (traçabilité)
    "terrain3d_jobs.created_by": KEEP,
    "tileset3d_jobs.created_by": KEEP,
}

# Colonnes couvertes par une section dédiée du dossier d'accès (`export.py`).
DEDICATED_EXPORT = frozenset(
    {
        "api_keys.created_by",
        "audit_log.actor_id",
        "collections.owner_id",
        "entity_history.actor_id",
        "group_members.user_id",
        "items.owner_id",
        "notifications.recipient_user_id",
        "saved_queries.owner_id",
    }
)

# Section générique : seules ces colonnes sortent, jamais un jeton, un condensat ou un secret.
_RECORD_COLUMNS = (
    "id",
    "name",
    "title",
    "kind",
    "status",
    "format",
    "value",
    "item_id",
    "collection_id",
    "created_at",
)


def _table_column(ref: str) -> tuple[Table, str]:
    core_table_names()  # enregistre tous les modèles
    table_name, column = ref.split(".")
    return Base.metadata.tables[table_name], column


def _owned_by(table: Table, column: str, *, tenant_id: str, user_id: str) -> list:
    clauses = [table.c[column] == user_id]
    if "tenant_id" in table.c:  # purge_receipts survit au tenant : pas de colonne tenant_id
        clauses.append(table.c.tenant_id == tenant_id)
    return clauses


def delete_user_rows(session: Session, *, tenant_id: str, user_id: str) -> None:
    for ref, disposition in USER_REFERENCES.items():
        if disposition == DELETE:
            table, column = _table_column(ref)
            session.execute(
                delete(table).where(*_owned_by(table, column, tenant_id=tenant_id, user_id=user_id))
            )


def _plain(value: object) -> object:
    return iso_z(value) if isinstance(value, datetime) else value


def export_user_records(
    session: Session, *, tenant_id: str, user_id: str, limit: int
) -> tuple[dict[str, list[dict]], list[str]]:
    """Section `records` du dossier : par colonne non couverte ailleurs, les lignes rattachées
    (colonnes de `_RECORD_COLUMNS` présentes dans la table). Retourne aussi les sections
    tronquées à `limit`."""
    records: dict[str, list[dict]] = {}
    truncated: list[str] = []
    for ref in sorted(set(USER_REFERENCES) - DEDICATED_EXPORT):
        table, column = _table_column(ref)
        cols = [table.c[c] for c in _RECORD_COLUMNS if c in table.c]
        rows = session.execute(
            select(*cols)
            .where(*_owned_by(table, column, tenant_id=tenant_id, user_id=user_id))
            .limit(limit + 1)
        ).all()
        if len(rows) > limit:
            truncated.append(f"records.{ref}")
            rows = rows[:limit]
        if rows:
            records[ref] = [{k: _plain(v) for k, v in r._mapping.items()} for r in rows]
    return records, truncated
