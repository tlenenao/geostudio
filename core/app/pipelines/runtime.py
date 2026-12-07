# SPDX-License-Identifier: Apache-2.0
"""Exécution d'un Pipeline (SP-15a) — étage 1 uniquement (DuckDB
in-process), nœud par nœud, sans fusion (design §1 non-but, mitigation D4
de l'étude de faisabilité). Réutilise tel quel : la connexion DuckDB
éphémère (app.analytics.duckdb_conn), le CTE de dédoublonnage GeoParquet
CDC (app.analytics.aggregate._dedup_cte), le chemin d'écriture OGC
Features (insert_feature/rls_scope/validate_feature).

Deux passes, dans cet ordre (comme app.analytics.sql_sandbox._materialize
puis _lock_down — jamais l'inverse) :
  1. matérialiser TOUTES les lectures externes (chaque reader.collection +
     le withCollectionId de chaque transform.join) en TEMP TABLE — pas TEMP
     VIEW, qui resterait paresseuse et referait un accès disque après le
     verrouillage (bug constaté à l'exécution, corrigé en Task 8) ;
  2. verrouiller l'accès externe (enable_external_access=false,
     lock_configuration=true), PUIS exécuter transforms/writers dans
     l'ordre topologique — les expr bornées (filter/derive/aggregate
     metrics) sont validées juste avant d'être compilées (Task 6), jamais
     avant (design Global Constraints : la validation sémantique est une
     affaire d'exécution, pas de sauvegarde).

Convention de colonne géométrie : chaque vue de reader matérialisée
renomme sa colonne géométrie source en "geometry" (quel que soit son nom
réel dans la collection), pour que le reste de la chaîne (writer.collection
compris) n'ait jamais à connaître le nom d'origine — cf. Task 8 note."""

import csv
import io
import json
import logging
import os
import re
import tempfile
import threading
import time
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass
from functools import partial
from typing import Any

import duckdb
from sqlalchemy.orm import Session

from app.analytics.aggregate import _dedup_cte, _has_any_file, lake_as_of
from app.analytics.duckdb_conn import open_connection
from app.analytics.lake_lag import LakeWaitRefusedError, lake_lag_bytes, wait_for_lake
from app.audit.writer import write_audit
from app.auth.dependency import is_pipeline_file_io_enabled
from app.cell_safety import sanitize_cell
from app.collections import repository as collections_repo
from app.collections.domains import with_attribute_rules
from app.collections.introspection import (
    TableInfo,
    TableNotFound,
    UnsupportedTable,
    hide_sensitive_columns,
)
from app.collections.introspection_pg import introspect_table
from app.collections.sensitive import masked_fields_for
from app.configs import repository as configs_repo
from app.configs.pipeline_params import PipelineParamError, apply_params, resolve_params
from app.configs.schemas import BuilderConfig, DatasetPayload, PipelineNode, PipelinePayload
from app.features.repository import delete_all_features
from app.ingestion.storage import ensure_uploads_bucket
from app.items import repository as items_repo
from app.pipelines import compiler, connector_runtime
from app.pipelines.checkpoints import Checkpoint
from app.pipelines.collection_writer import write_rows
from app.pipelines.errors import (  # noqa: F401 (réexportés pour compatibilité)
    PipelineCancelledError,
    PipelineRuntimeError,
    PipelineTerminatedError,
)
from app.pipelines.expr_validation import validate_bounded_expr
from app.pipelines.ops.contracts import (
    BINARY_OPS,
    OP_PARAMS,
    blocked_experimental_ops,
    experimental_refusal,
)
from app.pipelines.ops.operation_contract import IN_PREVIEW
from app.pipelines.ops.schemas import (
    ReaderCollectionParams,
    ReaderConnectorBigQueryParams,
    ReaderConnectorBlobParams,
    ReaderConnectorDatabricksParams,
    ReaderConnectorMssqlParams,
    ReaderConnectorOracleParams,
    ReaderConnectorPostgresParams,
    ReaderConnectorRestParams,
    ReaderConnectorSnowflakeParams,
    ReaderFileParams,
    TransformAggregateParams,
    TransformDeriveParams,
    TransformFilterParams,
    TransformH3AggregateParams,
    WriterCollectionParams,
    WriterDatasetParams,
    WriterExportParams,
    WriterFileParams,
)
from app.pipelines.ordering import STABLE_SRC, Order, stable_key, stable_order
from app.pipelines.reader_state import ReaderState, apply_incremental
from app.relations.service import restricting_relation
from app.roles.guards import has_privilege, require_privilege
from app.roles.privileges import Privilege
from app.settings import get_settings
from app.sharing.authorization import can
from app.sharing.geo_limits import resolve_geo_limits
from app.sql_ident import quote_ident_duckdb as _qi
from app.users.models import User

# Dérivé de BINARY_OPS (REV-198) : une op binaire ajoutée au registre est ici d'office.
_JOIN_PARAM_MODELS: dict[str, type] = {op: OP_PARAMS[op] for op in BINARY_OPS}


def _ql(value: str) -> str:
    # Littéral SQL DuckDB (jamais un identifiant, contrairement à _qi
    # ci-dessus) — ST_Read()/COPY ... TO n'acceptent pas de paramètre lié
    # pour leur argument chemin, donc tout chemin utilisateur interpolé DOIT
    # passer par ici. Même patron que app.collections.ddl._quote_literal /
    # app.analytics.aggregate._quote_literal (duplication déjà acceptée
    # dans ce dépôt, même raisonnement que _qi lui-même).
    return "'" + value.replace("'", "''") + "'"


logger = logging.getLogger(__name__)

_WRITE_BATCH_SIZE = 2000


class NodeStat:
    def __init__(
        self, node_id: str, op: str, row_count: int | None = None, extra: dict | None = None
    ):
        self.nodeId = node_id
        self.op = op
        self.rowCount = row_count
        self.extra = extra or {}  # F1/F2 : détail d'écriture, rejets, rapport qualité

    def to_dict(self) -> dict:
        return {"nodeId": self.nodeId, "op": self.op, "rowCount": self.rowCount, **self.extra}


def _require_readable_collection_id(
    session: Session,
    *,
    tenant_id: str,
    user: User,
    collection_id: str,
) -> str:
    """Résout la table d'un `reader.collection` (nom de table) ou lève.

    DÉCISION D3 (REV-296, 2026-10-10) : un pipeline suit le PARTAGE EXPLICITE
    seulement (`can(read)` sur la collection : propriétaire, public, partage,
    rôle admin historique `is_admin`). Il n'honore volontairement PAS le
    privilège `admin.collections.manage` que les lectures REST/MCP/tuiles
    acceptent (REV-185, `get_collection_for_read`) : un pipeline s'exécute aussi
    par le cron/webhook, sans utilisateur présent, et ce privilège d'administration
    ne doit pas élargir silencieusement ce qu'un pipeline planifié peut lire.
    Figé par `tests/test_pipeline_reader_collection_scope.py` ; changer cette
    règle = mettre à jour la décision D3 du plan de clôture des 40 REV."""
    collection = collections_repo.get_collection(
        session,
        tenant_id=tenant_id,
        collection_id=collection_id,
    )
    if collection is None:
        raise PipelineRuntimeError(f"collection '{collection_id}' not found")
    if not can(
        session,
        user_id=user.id,
        action="read",
        item=collections_repo.get_access_facts(collection),
        kind="collection",
        actor_is_admin=user.acts_as_admin(),
    ):
        raise PipelineRuntimeError(f"collection '{collection_id}' not found")
    # GAP-27 : le lac/DuckDB n'a pas de RLS — un lecteur ou une jointure sur une
    # collection limitée géographiquement pour `user` est refusé (fail-closed).
    if collection.table_name in resolve_geo_limits(session, tenant_id=tenant_id, user_id=user.id):
        raise PipelineRuntimeError(
            f"collection '{collection_id}' is geo-limited: not readable by a pipeline"
        )
    return collection.table_name


def _masked_fields(
    session: Session, *, tenant_id: str, user: User, collection_id: str
) -> frozenset[str]:
    """GAP-22 : champs sensibles que `user` ne peut pas lire — le lac GeoParquet
    n'a pas de RLS par colonne, donc un reader.collection les laisserait fuiter
    vers l'aperçu ou un writer."""
    collection = collections_repo.get_collection(
        session, tenant_id=tenant_id, collection_id=collection_id
    )
    if collection is None:
        return frozenset()
    return masked_fields_for(session, user, collection)


def access_facts(session: Session, payload: PipelinePayload, *, tenant_id: str, user: User) -> list:
    """Droits dont dépend ce que les lecteurs ont lu (lisibilité et limites géographiques des
    collections lues ou jointes, champs masqués, secrets de connecteur), pour l'acteur du run.
    Ils entrent dans l'empreinte des points de reprise F5 (revue finale vague 4, I1) : un
    droit retiré ou un masquage changé entre l'échec et la reprise invalide les points de
    reprise, donc la reprise relit les sources et réapplique tous les contrôles."""
    facts: list = [user.id]
    resolver = _chain_resolver(session, tenant_id, user)
    for node in payload.nodes:
        refs = [node.params.get("withCollectionId")]
        if node.op == "reader.collection":
            refs.append(node.params.get("collectionId"))
        for cid in refs:
            if not isinstance(cid, str):
                continue
            try:
                _require_readable_collection_id(
                    session, tenant_id=tenant_id, user=user, collection_id=cid
                )
                verdict: object = sorted(
                    _masked_fields(session, tenant_id=tenant_id, user=user, collection_id=cid)
                )
            except PipelineRuntimeError as exc:
                verdict = str(exc)
            facts.append([node.id, cid, verdict])
        name = node.params.get("secretName")
        if isinstance(name, str) and resolver is not None:
            try:
                resolver.get(name)
                usable = True
            except (KeyError, RuntimeError):
                usable = False
            facts.append([node.id, name, usable])
    return facts


def _readable_table_info(
    session: Session, *, tenant_id: str, user: User, collection_id: str, table_name: str
) -> TableInfo:
    """TableInfo d'une collection lue par un reader/une jointure, sans les
    colonnes sensibles que `user` ne peut pas lire."""
    masked = _masked_fields(session, tenant_id=tenant_id, user=user, collection_id=collection_id)
    return hide_sensitive_columns(_table_info_for_collection(session, table_name), sorted(masked))


def _require_writable_collection(
    session: Session, *, tenant_id: str, user: User, collection_id: str
):
    collection = collections_repo.get_collection(
        session,
        tenant_id=tenant_id,
        collection_id=collection_id,
    )
    if collection is None:
        raise PipelineRuntimeError(f"collection '{collection_id}' not found")
    if not can(
        session,
        user_id=user.id,
        action="write",
        item=collections_repo.get_access_facts(collection),
        kind="collection",
        actor_is_admin=user.acts_as_admin(),
    ):
        raise PipelineRuntimeError(f"collection '{collection_id}' is not writable")
    if not collection.editable:
        raise PipelineRuntimeError(f"collection '{collection_id}' is not writable")
    return collection


def _table_info_for_collection(session: Session, collection_id: str) -> TableInfo:
    try:
        return introspect_table(session, collection_id)
    except TableNotFound as exc:
        raise PipelineRuntimeError(f"backing table for '{collection_id}' not found") from exc
    except UnsupportedTable as exc:
        raise PipelineRuntimeError(exc.reason) from exc


def _materialize_reader(
    conn,
    *,
    view_name: str,
    base_uri: str,
    tenant_id: str,
    collection_id: str,
    table_info: TableInfo,
) -> None:
    # Comme app.analytics.sql_sandbox._materialize : DuckDB ne peut pas
    # déduire un schéma d'un glob qui ne correspond à aucun fichier, donc pas
    # de "vue vide typée" possible ici — échec propre et explicite plutôt
    # qu'une vue dont le schéma serait un mensonge (même choix que
    # sql_sandbox, qui lève SqlSandboxError dans exactement ce cas).
    if not _has_any_file(conn, base_uri, tenant_id, collection_id):
        raise PipelineRuntimeError(f"collection '{collection_id}' has no data yet")
    geom_col = table_info.geometry_column
    # Liste explicite (pk + colonnes déclarées + géométrie renommée), jamais
    # "SELECT *" : "live" porte aussi les colonnes de plomberie du CDC
    # (_op/_lsn/_ts, cf. app.analytics.aggregate._dedup_cte) et celles du
    # hive-partitioning du chemin GeoParquet (tenant_id=/collection_id=/dt=,
    # exposées par read_parquet(hive_partitioning=true)) — jamais de vraies
    # données, elles doivent s'arrêter ici plutôt que fuiter jusqu'au writer
    # (où elles feraient échouer validate_feature en "propriété inconnue").
    reserved = {table_info.pk_column, "tenant_id", geom_col}
    prop_cols = [c.name for c in table_info.columns if c.name not in reserved]
    select_parts = [_qi(table_info.pk_column)] + [_qi(c) for c in prop_cols]
    if geom_col:
        select_parts.append(f"{_qi(geom_col)} AS geometry")
    select_list = ", ".join(select_parts)
    cte = _dedup_cte(conn, table_info, base_uri, tenant_id, collection_id)
    # TABLE, pas VIEW : comme app.analytics.sql_sandbox._materialize, il faut
    # matérialiser EAGERLY avant _lock_down — une VIEW resterait paresseuse et
    # ré-exécuterait read_parquet() (donc un accès disque) à chaque requête
    # ultérieure, ce qui échoue une fois enable_external_access=false posé.
    conn.execute(f"CREATE TEMP TABLE {_qi(view_name)} AS {cte} SELECT {select_list} FROM live")


# Garde du run en cours (`_RunGuard.check`), pour les attentes Python hors DuckDB
# qu'un `conn.interrupt()` ne couperait pas (attente du lac, DATA-03).
RUN_CHECK: ContextVar[Callable[[], None] | None] = ContextVar("pipeline_run_check", default=None)
# Attente du lac déjà satisfaite dans ce run (revue T20 M1) : le slot CDC est global, la
# 1re cible atteinte vaut pour tous les lecteurs suivants (plafond = maxWaitSeconds par run).
RUN_LAKE_WAIT: ContextVar[dict[str, bool] | None] = ContextVar(
    "pipeline_run_lake_wait", default=None
)


def _read_collection(
    conn,
    *,
    session: Session,
    tenant_id: str,
    node_id: str,
    params: dict,
    view_name: str,
    user: User,
    base_uri: str,
) -> int:
    """reader.collection (registre READERS, app.pipelines.registries) —
    corps identique à l'ancienne branche if/elif inline de _prepare()
    (résolution _require_readable_collection_id + _table_info_for_collection
    + _materialize_reader), seule sa forme change (fonction nommée plutôt que
    branche inline, retourne le srid au lieu de l'écrire directement dans
    srid_by_node — c'est l'appelant, _prepare(), qui l'affecte désormais).
    Reste défini ICI (pas dans registries.py) : plusieurs tests
    monkeypatchent `runtime._table_info_for_collection`/
    `runtime._require_readable_collection_id` directement — un nom se
    résout via le namespace du module où la fonction est DÉFINIE, jamais
    celui d'où elle est appelée, donc ce déplacement préserve ces mocks."""
    p = ReaderCollectionParams.model_validate(params)
    table_name = _require_readable_collection_id(
        session,
        tenant_id=tenant_id,
        user=user,
        collection_id=p.collectionId,
    )
    if p.waitForLake and not IN_PREVIEW.get():
        # DATA-03 : avant toute lecture du lac, après l'autorisation. Aperçu = jamais
        # d'attente. RUN_CHECK (garde du run) est rappelé à chaque tour : annulation et
        # durée maximale du run coupent l'attente au lieu d'attendre maxWaitSeconds.
        memo = RUN_LAKE_WAIT.get()
        if session is None:
            raise PipelineRuntimeError(
                "reader.collection : waitForLake exige la base du cœur, indisponible ici "
                "(aucune attente possible)",
                node_id=node_id,
            )
        if not (memo or {}).get("caught_up"):
            try:
                caught_up = wait_for_lake(
                    session, max_wait_s=p.maxWaitSeconds, check=RUN_CHECK.get()
                )
            except LakeWaitRefusedError as exc:
                raise PipelineRuntimeError(f"reader.collection : {exc}", node_id=node_id) from exc
            if not caught_up:
                raise PipelineRuntimeError(
                    f"reader.collection : le lac n'a pas rattrapé la base en {p.maxWaitSeconds} s "
                    "(réplication CDC en retard ou arrêtée)",
                    node_id=node_id,
                )
            if memo is not None:
                memo["caught_up"] = True
    table_info = _readable_table_info(
        session, tenant_id=tenant_id, user=user, collection_id=p.collectionId, table_name=table_name
    )
    _materialize_reader(
        conn,
        view_name=view_name,
        base_uri=base_uri,
        tenant_id=tenant_id,
        collection_id=p.collectionId,
        table_info=table_info,
    )
    return table_info.srid or 4326


def _read_connector_rest(
    conn,
    *,
    session: Session,
    tenant_id: str,
    node_id: str,
    params: dict,
    view_name: str,
    user: User,
    base_uri: str,
) -> int:
    """reader.connector.rest (registre READERS) — même comportement que
    l'ancienne branche inline de _prepare(). `user`/`base_uri` ignorés
    (ce reader n'en a pas besoin) : présents uniquement pour que READERS
    expose un appel uniforme à _prepare() (cf. app.pipelines.registries)."""
    p = ReaderConnectorRestParams.model_validate(params)
    resolver = connector_runtime.PostgresSecretResolver(session, tenant_id, user)
    try:
        connector_runtime.materialize_rest_connector(
            conn,
            secret_resolver=resolver,
            node_id=node_id,
            params=p,
            view_name=view_name,
        )
    except connector_runtime.ConnectorRuntimeError as exc:
        raise PipelineRuntimeError(str(exc)) from exc
    return 4326


def _read_connector_postgres(
    conn,
    *,
    session: Session,
    tenant_id: str,
    node_id: str,
    params: dict,
    view_name: str,
    user: User,
    base_uri: str,
) -> int:
    """reader.connector.postgres (registre READERS) — pendant de
    _read_connector_rest ci-dessus, même rationale."""
    p = ReaderConnectorPostgresParams.model_validate(params)
    resolver = connector_runtime.PostgresSecretResolver(session, tenant_id, user)
    try:
        connector_runtime.materialize_postgres_connector(
            conn,
            secret_resolver=resolver,
            node_id=node_id,
            params=p,
            view_name=view_name,
        )
    except connector_runtime.ConnectorRuntimeError as exc:
        raise PipelineRuntimeError(str(exc)) from exc
    return 4326


def _read_connector_snowflake(
    conn,
    *,
    session: Session,
    tenant_id: str,
    node_id: str,
    params: dict,
    view_name: str,
    user: User,
    base_uri: str,
) -> int:
    """reader.connector.snowflake (registre READERS) — pendant de
    _read_connector_postgres, même rationale (GAP-16)."""
    p = ReaderConnectorSnowflakeParams.model_validate(params)
    resolver = connector_runtime.PostgresSecretResolver(session, tenant_id, user)
    try:
        connector_runtime.materialize_snowflake_connector(
            conn,
            secret_resolver=resolver,
            node_id=node_id,
            params=p,
            view_name=view_name,
        )
    except connector_runtime.ConnectorRuntimeError as exc:
        raise PipelineRuntimeError(str(exc)) from exc
    return 4326


def _read_connector_bigquery(
    conn,
    *,
    session: Session,
    tenant_id: str,
    node_id: str,
    params: dict,
    view_name: str,
    user: User,
    base_uri: str,
) -> int:
    """reader.connector.bigquery (registre READERS) — pendant de
    _read_connector_snowflake, même rationale (Vague 2 §6.1)."""
    p = ReaderConnectorBigQueryParams.model_validate(params)
    resolver = connector_runtime.PostgresSecretResolver(session, tenant_id, user)
    try:
        connector_runtime.materialize_bigquery_connector(
            conn,
            secret_resolver=resolver,
            node_id=node_id,
            params=p,
            view_name=view_name,
        )
    except connector_runtime.ConnectorRuntimeError as exc:
        raise PipelineRuntimeError(str(exc)) from exc
    return 4326


def _read_connector_mssql(
    conn,
    *,
    session: Session,
    tenant_id: str,
    node_id: str,
    params: dict,
    view_name: str,
    user: User,
    base_uri: str,
) -> int:
    """reader.connector.mssql (registre READERS) — pendant de
    _read_connector_bigquery/_read_connector_snowflake, même rationale
    (Vague 2 §6.1)."""
    p = ReaderConnectorMssqlParams.model_validate(params)
    resolver = connector_runtime.PostgresSecretResolver(session, tenant_id, user)
    try:
        connector_runtime.materialize_mssql_connector(
            conn,
            secret_resolver=resolver,
            node_id=node_id,
            params=p,
            view_name=view_name,
        )
    except connector_runtime.ConnectorRuntimeError as exc:
        raise PipelineRuntimeError(str(exc)) from exc
    return 4326


def _read_connector_oracle(
    conn,
    *,
    session: Session,
    tenant_id: str,
    node_id: str,
    params: dict,
    view_name: str,
    user: User,
    base_uri: str,
) -> int:
    """reader.connector.oracle (registre READERS) — pendant de
    _read_connector_mssql/_read_connector_bigquery/_read_connector_snowflake,
    même rationale (Vague 2 §6.1)."""
    p = ReaderConnectorOracleParams.model_validate(params)
    resolver = connector_runtime.PostgresSecretResolver(session, tenant_id, user)
    try:
        connector_runtime.materialize_oracle_connector(
            conn,
            secret_resolver=resolver,
            node_id=node_id,
            params=p,
            view_name=view_name,
        )
    except connector_runtime.ConnectorRuntimeError as exc:
        raise PipelineRuntimeError(str(exc)) from exc
    return 4326


def _read_connector_databricks(
    conn,
    *,
    session: Session,
    tenant_id: str,
    node_id: str,
    params: dict,
    view_name: str,
    user: User,
    base_uri: str,
) -> int:
    """reader.connector.databricks (registre READERS) — pendant de
    _read_connector_mssql/_read_connector_bigquery/_read_connector_snowflake,
    même rationale (Vague 2 §6.1)."""
    p = ReaderConnectorDatabricksParams.model_validate(params)
    resolver = connector_runtime.PostgresSecretResolver(session, tenant_id, user)
    try:
        connector_runtime.materialize_databricks_connector(
            conn,
            secret_resolver=resolver,
            node_id=node_id,
            params=p,
            view_name=view_name,
        )
    except connector_runtime.ConnectorRuntimeError as exc:
        raise PipelineRuntimeError(str(exc)) from exc
    return 4326


def _read_connector_blob(
    conn,
    *,
    session: Session,
    tenant_id: str,
    node_id: str,
    params: dict,
    view_name: str,
    user: User,
    base_uri: str,
) -> int:
    """reader.connector.blob (registre READERS) — pendant de
    _read_connector_oracle/_read_connector_mssql/_read_connector_bigquery/
    _read_connector_snowflake, même rationale (Vague 2 §6.1, Task 15)."""
    p = ReaderConnectorBlobParams.model_validate(params)
    resolver = connector_runtime.PostgresSecretResolver(session, tenant_id, user)
    try:
        connector_runtime.materialize_blob_connector(
            conn,
            secret_resolver=resolver,
            node_id=node_id,
            params=p,
            view_name=view_name,
        )
    except connector_runtime.ConnectorRuntimeError as exc:
        raise PipelineRuntimeError(str(exc)) from exc
    return 4326


def _read_file(
    conn,
    *,
    session: Session,
    tenant_id: str,
    node_id: str,
    params: dict,
    view_name: str,
    user: User,
    base_uri: str,
) -> int:
    """reader.file (registre READERS, design desktop-etl §3) — matérialise
    un fichier local via ST_Read() (DuckDB spatial/GDAL), même détection de
    la colonne géométrie par TYPE (jamais par nom) que
    _materialize_reader (cf. en-tête du module) ; comme elle, élimine aussi
    "fid" — colonne d'identifiant de ligne synthétique imposée
    par la spec OGC GeoPackage sur tout .gpkg — pour la même raison : un
    writer.collection en aval la rejette comme "unknown property 'fid'".
    session/tenant_id/node_id/user/base_uri ignorés (même convention que
    _read_connector_rest) : accès disque local, jamais de collection ni de
    secret. S'exécute dans la boucle reader de _prepare(), AVANT
    _lock_down() : aucun besoin d'un répertoire autorisé, contrairement à
    writer.file."""
    if not is_pipeline_file_io_enabled():
        raise PipelineRuntimeError("reader.file requires CORE_PIPELINE_FILE_IO_ENABLED=true")
    p = ReaderFileParams.model_validate(params)
    _refuse_virtual_path("reader.file", p.path)
    probe_cols = conn.execute(f"SELECT * FROM ST_Read({_ql(p.path)}) LIMIT 0").description
    geom_cols = [d[0] for d in probe_cols if d[1].id == "geometry"]
    if not geom_cols:
        raise PipelineRuntimeError(f"reader.file: '{p.path}' has no geometry column")
    geom_col = geom_cols[0]
    # "fid"/"OGC_FID" (comparés sans casse, comme _write_file) sont les noms
    # synthétiques que GeoPackage/GDAL réservent à leur propre identifiant de
    # ligne — un writer.collection en aval les rejette comme propriété
    # inconnue s'ils survivent.
    other_cols = [
        d[0] for d in probe_cols if d[0] != geom_col and d[0].lower() not in ("fid", "ogc_fid")
    ]
    if geom_col.lower() != "geometry" and any(c.lower() == "geometry" for c in other_cols):
        # Collision de nom : une colonne non-géométrique du fichier s'appelle
        # déjà "geometry" (ex. properties.geometry dans un GeoJSON) — DuckDB
        # a alors renommé la VRAIE colonne géométrie (ex. "geom") pour éviter
        # le doublon. Sans ce garde, l'alias "AS geometry" ci-dessous
        # écraserait silencieusement la colonne réelle par cet attribut
        # utilisateur (corruption silencieuse, vérifiée empiriquement). La
        # comparaison est insensible à la casse : DuckDB résout les
        # identifiants sans respecter la casse, donc une variante comme
        # "Geometry" cause la même collision qu'une correspondance exacte.
        raise PipelineRuntimeError(
            f"reader.file: '{p.path}' has a non-geometry column named 'geometry', "
            "which would collide with the geometry column alias"
        )
    select_list = ", ".join([_qi(c) for c in other_cols] + [f"{_qi(geom_col)} AS geometry"])
    conn.execute(
        f"CREATE TEMP TABLE {_qi(view_name)} AS SELECT {select_list} FROM ST_Read({_ql(p.path)})"
    )
    if p.srid is not None:
        return p.srid
    row = conn.execute(f"SELECT st_crs(geometry) FROM {_qi(view_name)} LIMIT 1").fetchone()
    crs = row[0] if row else None
    if crs and crs.upper().startswith("EPSG:"):
        return int(crs.split(":", 1)[1])
    return 4326


def _refuse_virtual_path(op: str, path: str) -> None:
    """AUD-159 : ni chemin virtuel GDAL (/vsicurl/, /vsizip/…) ni URL (http://, s3://) sur un
    reader/writer.file — l'accès fichier est local, jamais un egress contourné."""
    if "\x00" in path or path.lower().startswith("/vsi") or "://" in path:
        raise PipelineRuntimeError(f"{op}: chemin virtuel ou URL refusé")


def _lock_down(
    conn: duckdb.DuckDBPyConnection, *, extra_allowed_dirs: list[str] | None = None
) -> None:
    # allowed_directories doit être posé AVANT enable_external_access=false :
    # c'est la seule échappatoire documentée par DuckDB ("List of
    # directories/prefixes that are ALWAYS allowed to be queried — even when
    # enable_external_access is false"). extra_allowed_dirs (design
    # desktop-etl §3) : répertoires cibles de tout nœud writer.file du
    # payload, calculés par l'appelant (_prepare()) AVANT ce verrouillage —
    # sans quoi une écriture writer.file après verrouillage lèverait une
    # PermissionException réelle (chemin arbitraire choisi par l'auteur du
    # pipeline, jamais accessible sans figurer dans cette liste).
    allowed_dirs = [*(extra_allowed_dirs or [])]
    quoted = ", ".join(_ql(d) for d in allowed_dirs)
    conn.execute(f"SET allowed_directories = [{quoted}]")
    conn.execute("SET enable_external_access = false")
    conn.execute("SET lock_configuration = true")


def _validate_node_exprs(conn: duckdb.DuckDBPyConnection, node: PipelineNode) -> None:
    if node.op == "transform.filter":
        p = TransformFilterParams.model_validate(node.params)
        validate_bounded_expr(conn, p.expr)
    elif node.op == "transform.derive":
        p = TransformDeriveParams.model_validate(node.params)
        validate_bounded_expr(conn, p.expr)
    elif node.op == "transform.aggregate":
        p = TransformAggregateParams.model_validate(node.params)
        for metric_expr in p.metrics.values():
            validate_bounded_expr(conn, metric_expr)
    elif node.op == "transform.h3Aggregate":
        p = TransformH3AggregateParams.model_validate(node.params)
        for metric_expr in p.metrics.values():
            validate_bounded_expr(conn, metric_expr)


def _prepare(
    conn,
    session: Session,
    payload: PipelinePayload,
    *,
    tenant_id: str,
    user: User,
    base_uri: str,
    reader_state: ReaderState | None = None,
    checkpoint: Checkpoint | None = None,
    allow_writer_dirs: bool = True,
    lake_reads: dict[str, dict[str, Any]] | None = None,
) -> tuple[list[PipelineNode], dict[str, str], dict[str, int], dict[str, int]]:
    """Passe 1 : matérialise tous les readers (+ le withCollectionId de
    chaque transform.join/intersection/countWithin), puis verrouille.
    Retourne (ordre topologique, view_name par node.id, srid par node.id
    pour les readers, srid par node.id pour la vue __join des 3 op
    binaires) — writer nodes n'ont pas encore de vue."""
    # Import local (pas au niveau module) : app.pipelines.registries importe
    # app.pipelines.runtime à SON niveau module (pour référencer les
    # fonctions ci-dessous par attribut, cf. son docstring) — si cet import
    # était au niveau module ici, les deux modules se chargeraient l'un
    # l'autre en même temps, chacun avant que l'autre ait fini de définir ce
    # dont il a besoin (cycle réel). Différé à l'intérieur de la fonction,
    # il ne se déclenche qu'à l'exécution, quand app.pipelines.runtime est
    # déjà entièrement chargé (cf. registries.py pour le raisonnement
    # complet).
    from app.pipelines.registries import READERS

    # Lot 9 : config enregistrée avant l'extinction du flag, planifiée ou déclenchée par
    # webhook — échec lisible (PipelineRuntimeError), jamais une exécution partielle.
    if blocked := blocked_experimental_ops(n.op for n in payload.nodes):
        raise PipelineRuntimeError(experimental_refusal(blocked))

    ordered = compiler.topological_order(payload.nodes, payload.edges)
    view_by_node: dict[str, str] = {}
    srid_by_node: dict[str, int] = {}

    for node in ordered:
        if node.kind != "reader":
            continue
        view_name = f"node_{node.id}"
        if checkpoint is not None and checkpoint.has(node.id):
            # F5 : reprise — la sortie du reader (et son curseur incrémental en
            # attente) vient du point de reprise, la source n'est pas relue.
            srid_by_node[node.id] = checkpoint.load(conn, node.id, view_name)
            view_by_node[node.id] = view_name
            if reader_state is not None:
                for k, v in checkpoint.cursors(node.id).items():
                    reader_state.stage(k, v)
            continue
        reader_fn = READERS.get(node.op)
        if reader_fn is None:
            raise PipelineRuntimeError(f"unknown reader op '{node.op}'")
        try:
            srid_by_node[node.id] = reader_fn(
                conn,
                session=session,
                tenant_id=tenant_id,
                node_id=node.id,
                params=node.params,
                view_name=view_name,
                user=user,
                base_uri=base_uri,
            )
        except PipelineRuntimeError as exc:  # AUD-087 : le nœud fautif reste connu
            exc.node_id = exc.node_id or node.id
            raise
        view_by_node[node.id] = view_name
        if lake_reads is not None and node.op == "reader.collection":
            # DATA-03 : fraîcheur lue avant _lock_down (accès fichier encore ouvert). Une
            # interruption du _RunGuard avalée ici (None) est rattrapée par guard.check()
            # juste après _prepare (et le fil la renvoie toutes les _GUARD_POLL_S).
            lake_reads[node.id] = {
                "lakeAsOf": lake_as_of(conn, base_uri, tenant_id, node.params["collectionId"])
            }
        if node.op.startswith("reader.connector."):
            try:
                decoded_srid = _decode_connector_geometry(conn, view_name, node.params)
            except duckdb.Error as exc:
                raise _node_error(node, exc) from exc
            if decoded_srid is not None:
                srid_by_node[node.id] = decoded_srid
        # ARC-K2/F4 : lecture incrémentale des readers connecteurs (table
        # temporaire) — filtre aux lignes plus récentes que le curseur du dernier
        # run réussi ; le nouveau curseur reste « en attente » jusqu'au succès.
        incremental = (
            node.params.get("incremental") if node.op.startswith("reader.connector.") else None
        )
        if reader_state is not None and isinstance(incremental, dict):
            cursor = apply_incremental(
                conn, view_name, str(incremental.get("cursorField", "")), reader_state.get(node.id)
            )
            if cursor is not None:
                reader_state.stage(node.id, cursor)

    join_srid_by_node: dict[str, int] = {}
    for node in ordered:
        model = _JOIN_PARAM_MODELS.get(node.op)
        if model is None:
            continue
        if compiler.secondary_predecessor_id(node.id, payload.edges) is not None:
            # La seconde entrée vient d'un nœud du pipeline déjà (ou bientôt)
            # matérialisé par le reste de l'exécution — rien à matérialiser
            # ici (design SP-15g §3.3).
            continue
        p = model.model_validate(node.params)
        if p.withCollectionId is None:
            raise PipelineRuntimeError(
                f"'{node.op}': requires either 'withCollectionId' or a secondary input edge",
                node_id=node.id,
            )
        join_view = f"node_{node.id}__join"
        try:
            table_name = _require_readable_collection_id(
                session,
                tenant_id=tenant_id,
                user=user,
                collection_id=p.withCollectionId,
            )
            table_info = _readable_table_info(
                session,
                tenant_id=tenant_id,
                user=user,
                collection_id=p.withCollectionId,
                table_name=table_name,
            )
            _materialize_reader(
                conn,
                view_name=join_view,
                base_uri=base_uri,
                tenant_id=tenant_id,
                collection_id=p.withCollectionId,
                table_info=table_info,
            )
        except PipelineRuntimeError as exc:  # AUD-087 : le nœud fautif reste connu
            exc.node_id = exc.node_id or node.id
            raise
        join_srid_by_node[node.id] = table_info.srid or 4326
        if lake_reads is not None:
            lake_reads.setdefault(node.id, {})["joinLakeAsOf"] = lake_as_of(
                conn, base_uri, tenant_id, p.withCollectionId
            )

    # DATA-03 : le retard WAL n'est dit qu'aux exploitants (même filtre que /aggregate).
    if lake_reads and session is not None and user is not None:
        if has_privilege(session, user, Privilege.SETTINGS_INSTANCE_MANAGE.value):
            lag = lake_lag_bytes(session)
            for entry in lake_reads.values():
                entry["lakeLagBytes"] = lag

    # Élargissement de allowed_directories réservé au flag actif : sinon un
    # nœud writer.file ciblant un chemin arbitraire (ex. /etc) élargit quand
    # même la connexion verrouillée pour TOUTE la chaîne de transform, même
    # avec CORE_PIPELINE_FILE_IO_ENABLED=false et même si ce nœud writer
    # n'est jamais exécuté (ex. preview qui s'arrête avant lui) — une lecture
    # arbitraire de fichier local via transform.derive + read_text() devient
    # alors possible avec le flag éteint (trouvé en revue finale, vérifié
    # empiriquement contre preview_pipeline()).
    writer_file_dirs = (
        [
            os.path.dirname(node.params["path"])
            for node in payload.nodes
            if node.op == "writer.file"
            and isinstance(node.params.get("path"), str)
            and not node.params["path"].lower().startswith("/vsi")
            and "://" not in node.params["path"]
        ]
        if allow_writer_dirs and is_pipeline_file_io_enabled()
        else []
    )
    # F5 : le répertoire des points de reprise DU RUN est le seul ajouté.
    checkpoint_dirs = [checkpoint.dir] if checkpoint is not None else []
    _lock_down(conn, extra_allowed_dirs=[*writer_file_dirs, *checkpoint_dirs])
    return ordered, view_by_node, srid_by_node, join_srid_by_node


def _chain_resolver(session, tenant_id: str, user):
    """Résolveur de secrets pour les op `execute` à contexte (transform.httpCall) ; None sans
    session (tests, contextes sans base) — l'op échoue alors proprement si elle exige un secret."""
    if session is None:
        return None
    return connector_runtime.PostgresSecretResolver(session, tenant_id, user)


class _Orders:
    """DATA-02 : ordre déclaré de la sortie de chaque nœud, résolu à la demande (cf.
    app.pipelines.ordering). `transform.sort` établit `<ses clés>, <ordre amont>` ; une op
    `preserves_order` transmet l'ordre amont si les colonnes qu'il lit existent encore ;
    sinon, clé stable de la vue quand elle est matérialisée et que `verify` est vrai (un
    `count(DISTINCT)` sur une table, jamais une chaîne de VIEW rejouée), ou None (ligne
    entière : même ordre que la clé quand elle existe, d'où un aperçu sans vérification).
    Op qui réécrit la géométrie sous un ordre qui la lit (Hilbert) : ordre figé (`frozen`) —
    compilée sur la vue triée de son entrée, matérialisée (aperçu compris), ordre = `rowid`.
    Une op `execute` produisant une VIEW (testFilter) n'a pas de clé en run (`of_view` exige
    une table) : son consommateur trie sur la ligne entière — correct, plus cher."""

    def __init__(self, conn, nodes, edges, view_by_node: dict[str, str], *, verify: bool):
        self.conn = conn
        self.nodes = {n.id: n for n in nodes}
        self.edges = edges
        self.view_by_node = view_by_node
        self.verify = verify
        self._by_node: dict[str, Order | None] = {}
        self._by_view: dict[str | tuple[str, str], Order | None] = {}

    def _is_table(self, view: str) -> bool:
        return bool(
            self.conn.execute(
                "SELECT count(*) FROM duckdb_tables() WHERE table_name = ?", [view]
            ).fetchone()[0]
        )

    def _columns(self, view: str) -> set[str]:
        cols = {d[0] for d in self.conn.execute(f"DESCRIBE {_qi(view)}").fetchall()}
        return cols | {"rowid"} if self._is_table(view) else cols

    def _pred(self, node_id: str) -> str | None:
        node = self.nodes[node_id]
        return compiler.predecessor_id(node_id, self.edges) if node.kind == "transform" else None

    def _reads_geometry(self, node_id: str) -> bool:
        """L'ordre déclaré de `node_id` lit-il la géométrie (sort bySpatialHilbert amont non
        figé) ? Structurel : aucune requête."""
        from app.pipelines.ops.contracts import OPERATIONS

        node, pred = self.nodes[node_id], self._pred(node_id)
        if pred is None:
            return False
        if node.op == "transform.sort":
            return "geometry" in compiler.sort_columns(node.params) or self._reads_geometry(pred)
        contract = OPERATIONS.get(node.op)
        preserves = contract is not None and contract.preserves_order
        return preserves and not self.frozen(node_id) and self._reads_geometry(pred)

    def frozen(self, node_id: str) -> bool:
        """I-A : op `compile` qui réécrit la géométrie sous un ordre qui la lit — compilée sur
        la vue triée de son entrée et matérialisée ; son ordre est son ordre d'insertion."""
        from app.pipelines.ops.contracts import GEOMETRY_REWRITING_OPS, OPERATIONS

        node, pred = self.nodes[node_id], self._pred(node_id)
        contract = OPERATIONS.get(node.op)
        return (
            pred is not None
            and contract is not None
            and contract.execute is None
            and node.op in GEOMETRY_REWRITING_OPS
            and self._reads_geometry(pred)
        )

    def needs_table(self, node_id: str) -> bool:
        """Sortie à matérialiser même en aperçu : son ordre déclaré lit `rowid` — nœud figé,
        ou tri / op `preserves_order` en aval d'une sortie qui le lit (une VIEW n'expose
        pas `rowid` : l'aperçu retomberait sur la clé stable, le run sur Hilbert)."""
        from app.pipelines.ops.contracts import OPERATIONS

        if self.frozen(node_id):
            return True
        node, pred = self.nodes[node_id], self._pred(node_id)
        if pred is None:
            return False
        contract = OPERATIONS.get(node.op)
        transmits = node.op == "transform.sort" or (
            contract is not None and contract.preserves_order
        )
        return transmits and self.needs_table(pred)

    def of_view(self, view: str) -> Order | None:
        """Clé stable d'une vue sans nœud amont connu (vue `__join` d'un withCollectionId)."""
        if view not in self._by_view:
            order = None
            if self.verify and self._is_table(view) and (key := stable_key(self.conn, _qi(view))):
                order = Order(tie=f"{STABLE_SRC}.{key}")
            self._by_view[view] = order
        return self._by_view[view]

    def key_of(self, node_id: str) -> Order | None:
        """Clé stable de la sortie de `node_id`, vérifiée même sur une VIEW et en aperçu
        (sampler random : l'échantillon hache la clé, il doit être le même en aperçu et en
        run ; le `count(DISTINCT)` rejoue la chaîne, que le tirage lit en entier de toute
        façon)."""
        view = self.view_by_node[node_id]
        if (view, "key") not in self._by_view:
            key = stable_key(self.conn, _qi(view))
            self._by_view[(view, "key")] = Order(tie=f"{STABLE_SRC}.{key}") if key else None
        return self._by_view[(view, "key")]

    def of(self, node_id: str) -> Order | None:
        if node_id in self._by_node:
            return self._by_node[node_id]
        from app.pipelines.ops.contracts import OPERATIONS

        node = self.nodes[node_id]
        view = self.view_by_node[node_id]
        pred = compiler.predecessor_id(node_id, self.edges) if node.kind == "transform" else None
        contract = OPERATIONS.get(node.op)
        order = None
        if pred is not None and node.op == "transform.sort":
            base = self.of(pred) or Order()
            keys = compiler.sort_keys(
                node.params, input_view=self.view_by_node[pred], alias=STABLE_SRC
            )
            order = Order(
                keys=(*keys, *base.keys),
                tie=base.tie,
                cols=base.cols | compiler.sort_columns(node.params),
            )
        elif self.frozen(node_id):
            order = Order(tie=f"{STABLE_SRC}.rowid", cols=frozenset({"rowid"}))
        elif pred is not None and contract is not None and contract.preserves_order:
            inherited = self.of(pred)
            if inherited is not None and inherited.cols <= self._columns(view):
                order = inherited
        if order is None:
            order = self.of_view(view)
        self._by_node[node_id] = order
        return order

    def sorted_view(self, node_id: str, name: str) -> str:
        """Vue `name` = sortie de `node_id` triée par son ordre déclaré (DuckDB conserve cet
        ORDER BY à travers projection, filtre, LIMIT et COPY — vérifié en 1.5.5, testé)."""
        self.conn.execute(
            f"CREATE OR REPLACE TEMP VIEW {_qi(name)} AS SELECT {STABLE_SRC}.* "
            f"FROM {_qi(self.view_by_node[node_id])} {STABLE_SRC} "
            f"ORDER BY {stable_order(self.of(node_id))}"
        )
        return name


def _execute_transform_chain(
    conn,
    ordered: list[PipelineNode],
    edges,
    view_by_node: dict[str, str],
    srid_by_node: dict[str, int],
    join_srid_by_node: dict[str, int],
    *,
    stop_at: str | None = None,
    on_node_complete: Callable[["NodeStat"], None] | None = None,
    secret_resolver=None,
    preview: bool = False,
    checkpoint: Checkpoint | None = None,
    reader_state: ReaderState | None = None,
    check: Callable[[], None] | None = None,
    orders: _Orders | None = None,
    lake_reads: dict[str, dict[str, Any]] | None = None,
) -> list["NodeStat"]:
    stats: list[NodeStat] = []
    if orders is None:
        orders = _Orders(conn, ordered, edges, view_by_node, verify=not preview)
    for node in ordered:
        if check is not None:
            check()
        if node.kind == "reader":
            if checkpoint is not None and not checkpoint.has(node.id):
                _checkpoint_save(
                    checkpoint,
                    conn,
                    node.id,
                    view_by_node[node.id],
                    srid_by_node[node.id],
                    {node.id: reader_state.pending[node.id]}
                    if reader_state is not None and node.id in reader_state.pending
                    else None,
                )
            stat = NodeStat(node.id, node.op, _view_row_count(conn, view_by_node[node.id]))
            stat.extra.update((lake_reads or {}).get(node.id, {}))
            stats.append(stat)
            if on_node_complete is not None:
                on_node_complete(stat)
            if stop_at == node.id:
                return stats
            continue
        if node.kind != "transform":
            break  # writer nodes are handled by the caller, not here
        pred_id = compiler.predecessor_id(node.id, edges)
        if pred_id is None:
            raise PipelineRuntimeError(f"node '{node.id}' has no incoming edge")
        if checkpoint is not None and checkpoint.has(node.id):
            # F5 : nœud déjà réussi lors d'une exécution précédente — jamais rejoué.
            view_name = f"node_{node.id}"
            srid_by_node[node.id] = checkpoint.load(conn, node.id, view_name)
            view_by_node[node.id] = view_name
            stat = NodeStat(node.id, node.op, _view_row_count(conn, view_name))
            stats.append(stat)
            if on_node_complete is not None:
                on_node_complete(stat)
            if stop_at == node.id:
                return stats
            continue
        input_view = view_by_node[pred_id]
        input_srid = srid_by_node[pred_id]
        join_view = None
        join_srid = None
        secondary_pred = None
        if node.op in _JOIN_PARAM_MODELS:
            secondary_pred = compiler.secondary_predecessor_id(node.id, edges)
            if secondary_pred is not None:
                join_view = view_by_node[secondary_pred]
                join_srid = srid_by_node[secondary_pred]
            else:
                join_view = f"node_{node.id}__join"
                join_srid = join_srid_by_node.get(node.id)
        try:
            _validate_node_exprs(conn, node)
        except PipelineRuntimeError as exc:
            exc.node_id = exc.node_id or node.id
            raise
        except Exception as exc:  # SqlSandboxError et voisins : refus métier, jamais un 500
            raise PipelineRuntimeError(
                f"nœud '{node.id}' ({node.op}) : {exc}", node_id=node.id
            ) from exc
        try:
            output_srid = compiler.transform_output_srid(
                node.op,
                node.params,
                input_srid=input_srid,
                join_srid=join_srid,
            )
        except ValueError as exc:
            raise PipelineRuntimeError(str(exc), node_id=node.id) from exc
        view_name = f"node_{node.id}"
        from app.pipelines.ops.contracts import OPERATIONS

        contract = OPERATIONS.get(node.op)
        if contract is None:
            raise PipelineRuntimeError(
                f"opération de pipeline inconnue : {node.op!r} — a-t-elle été "
                "retirée ? Voir CHANGELOG.md pour la liste des ruptures et "
                "leur migration."
            )
        try:
            if contract.execute is not None:
                if contract.needs_order:
                    input_view = orders.sorted_view(pred_id, f"node_{node.id}__in")
                extra = (
                    {
                        "secret_resolver": secret_resolver,
                        "preview": preview,
                        "input_srid": input_srid,
                    }
                    if contract.needs_runtime_context
                    else {}
                )
                contract.execute(
                    conn,
                    input_view=input_view,
                    view_name=view_name,
                    params=node.params,
                    **extra,
                )
            else:
                if orders.frozen(node.id):  # I-A : ordre figé sur la géométrie d'origine
                    input_view = orders.sorted_view(pred_id, f"node_{node.id}__in")
                if contract.pre_check is not None:
                    contract.pre_check(conn, input_view=input_view, params=node.params)
                input_columns = None
                join_columns = None
                if contract.needs_columns:
                    input_columns = [
                        d[0] for d in conn.execute(f"DESCRIBE {_qi(input_view)}").fetchall()
                    ]
                    if join_view is not None:
                        join_columns = [
                            d[0] for d in conn.execute(f"DESCRIBE {_qi(join_view)}").fetchall()
                        ]
                # DATA-02 : ordres résolus paresseusement — une clé n'est calculée que si la
                # compilation la lit (spatialJoin `all` n'en lit aucune, countWithin une seule).
                input_order = join_order = None
                if contract.needs_order:
                    input_order = partial(
                        orders.key_of
                        if node.op == "transform.sampler" and node.params.get("mode") == "random"
                        else orders.of,
                        pred_id,
                    )
                    join_order = (
                        partial(orders.of, secondary_pred)
                        if secondary_pred is not None
                        else partial(orders.of_view, join_view)
                        if join_view is not None
                        else None
                    )
                sql = compiler.compile_transform_sql(
                    node.op,
                    node.params,
                    input_view=input_view,
                    join_view=join_view,
                    input_srid=input_srid,
                    input_columns=input_columns,
                    join_columns=join_columns,
                    input_order=input_order,
                    join_order=join_order,
                )
                # AUD-078 : en run, matérialiser — une VIEW est ré-évaluée par chaque nœud
                # aval (coût quadratique en profondeur) et par le comptage. En aperçu, la
                # VIEW reste (LIMIT en bout de chaîne) et le comptage est sauté.
                kind = "VIEW" if preview and not orders.needs_table(node.id) else "TABLE"
                conn.execute(f"CREATE TEMP {kind} {_qi(view_name)} AS {sql}")
            stat = NodeStat(node.id, node.op, None if preview else _view_row_count(conn, view_name))
        except duckdb.Error as exc:
            raise _node_error(node, exc) from exc
        except PipelineRuntimeError as exc:  # AUD-087 : le nœud fautif reste connu
            exc.node_id = exc.node_id or node.id
            raise
        view_by_node[node.id] = view_name
        srid_by_node[node.id] = output_srid
        if checkpoint is not None:
            _checkpoint_save(checkpoint, conn, node.id, view_name, output_srid, None)
        stat.extra.update((lake_reads or {}).get(node.id, {}))
        stats.append(stat)
        if on_node_complete is not None:
            on_node_complete(stat)
        if stop_at == node.id:
            return stats
    return stats


def _checkpoint_save(checkpoint, conn, node_id, view_name, srid, cursors) -> None:
    """Best-effort : un disque plein ou une erreur d'écriture coûte la reprise
    de ce nœud, jamais le run. Aucun point de reprise après une publication de raster
    dans ce run (revue finale FME, I2) : l'item est annulé avec la transaction du run en
    cas d'échec, une reprise rechargerait un `raster_item_id` fantôme."""
    from app.raster.publish import RUN_PUBLISHED_KEYS

    if RUN_PUBLISHED_KEYS.get():
        return
    try:
        checkpoint.save(conn, node_id, view_name, srid, cursors)
    except Exception:  # noqa: BLE001
        logger.warning("point de reprise du nœud %s non écrit", node_id, exc_info=True)


def _node_error(node: PipelineNode, exc: Exception) -> PipelineRuntimeError:
    """j06b-007 : message métier (nœud + cause) au lieu du texte brut DuckDB
    (SQL interne, noms de vues node_*, LINE 1) ; le détail reste dans les logs."""
    logger.warning("pipeline node %s (%s) failed: %s", node.id, node.op, exc)
    cause = re.sub(r"^[\w ]+ Error:\s*", "", str(exc).splitlines()[0] if str(exc) else "")
    cause = re.sub(r"\bnode_\w+", "l'entrée du nœud", cause)
    return PipelineRuntimeError(
        f"nœud '{node.id}' ({node.op}) : {cause or 'échec de l’opération'}", node_id=node.id
    )


def _view_row_count(conn, view_name: str) -> int:
    return conn.execute(f"SELECT count(*) FROM {_qi(view_name)}").fetchone()[0]


_GEOMETRY_DECODERS = {
    "wkt": "ST_GeomFromText({c})",
    "wkb_hex": "ST_GeomFromHEXEWKB({c})",
    "geojson": "ST_GeomFromGeoJSON({c})",
}


def _decode_connector_geometry(conn, view_name: str, params: dict) -> int | None:
    """AUD-082 : décode `geometryColumn` d'un reader connecteur en colonne `geometry`.
    Retourne le SRID déclaré, ou None si aucune colonne géométrie n'est configurée."""
    col = params.get("geometryColumn")
    if not col:
        return None
    cols = [d[0] for d in conn.execute(f"DESCRIBE {_qi(view_name)}").fetchall()]
    if col not in cols:
        raise PipelineRuntimeError(f"colonne géométrie {col!r} absente (colonnes : {cols})")
    expr = _GEOMETRY_DECODERS[params.get("geometryFormat", "wkt")].format(c=_qi(col))
    raw = f"{view_name}__raw"
    conn.execute(f"ALTER TABLE {_qi(view_name)} RENAME TO {_qi(raw)}")
    exclude = f"{_qi(col)}, geometry" if "geometry" in cols and col != "geometry" else _qi(col)
    conn.execute(
        f"CREATE TEMP TABLE {_qi(view_name)} AS "
        f"SELECT * EXCLUDE ({exclude}), {expr} AS geometry FROM {_qi(raw)}"
    )
    conn.execute(f"DROP TABLE {_qi(raw)}")
    return int(params.get("geometrySrid", 4326))


def _preview_timeout_s() -> float:
    return get_settings().core_pipelines_preview_timeout_s


_GUARD_POLL_S = 5.0


def _run_timeout_s() -> float:
    return get_settings().core_pipelines_run_timeout_s


class _RunGuard:
    """AUD-083/AUD-029 : annulation et durée maximale d'un run. Un fil surveille
    `should_cancel` et l'échéance et interrompt la requête DuckDB en cours
    (`conn.interrupt()`, même mécanisme que l'aperçu P16.03) — à chaque tour tant que
    l'arrêt est demandé, pour qu'une requête lancée après la demande soit aussi coupée ;
    `check()` est appelé entre deux nœuds et par les writers par lots (`should_stop`). Une
    interruption DuckDB, même enveloppée par une op en PipelineRuntimeError, ressort en
    erreur métier.
    ponytail: un code Python bloquant hors DuckDB (GEOS, GDAL, boucle httpCall) n'est
    arrêté qu'au nœud suivant ; l'arrêter net exigerait un sous-processus par run."""

    def __init__(self, conn, should_cancel: Callable[[], bool] | None, timeout_s: float) -> None:
        self._conn = conn
        self._should_cancel = should_cancel
        self._timeout_s = timeout_s
        self._deadline = time.monotonic() + timeout_s
        self.reason: str | None = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._watch, name="pipeline-run-guard", daemon=True)

    def __enter__(self) -> "_RunGuard":
        self._thread.start()
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        self._stop.set()
        self._thread.join()
        if (
            exc is not None
            and not isinstance(exc, (PipelineCancelledError, PipelineTerminatedError))
            and self._interrupted(exc)
        ):
            self.check()
        return False

    @staticmethod
    def _interrupted(exc: BaseException | None) -> bool:
        while exc is not None:
            if isinstance(exc, duckdb.InterruptException):
                return True
            exc = exc.__cause__ or exc.__context__
        return False

    def _poll(self) -> str | None:
        if self.reason is None:
            if time.monotonic() >= self._deadline:
                self.reason = "timeout"
            elif self._should_cancel is not None and self._should_cancel():
                self.reason = "cancel"
        return self.reason

    def _watch(self) -> None:
        while not self._stop.wait(_GUARD_POLL_S):
            try:
                reason = self._poll()
            except Exception:  # noqa: BLE001 — sonde d'annulation en panne : l'échéance tient
                logger.warning("garde de run : sonde d'annulation en échec", exc_info=True)
                reason = None
            if reason is not None:
                self._conn.interrupt()

    def check(self) -> None:
        reason = self._poll()
        if reason == "cancel":
            raise PipelineCancelledError("run annulé")
        if reason == "timeout":
            raise PipelineTerminatedError(
                f"durée maximale du run dépassée ({self._timeout_s:.0f} s)"
            )

    def should_stop(self) -> bool:
        """`should_cancel` des writers par lots : lève l'erreur adaptée, sinon False."""
        self.check()
        return False


def preview_pipeline(*, limit: int = 50, **kwargs: Any) -> list[dict]:
    """Échantillon de lignes du nœud `up_to` (mêmes arguments que `_on_preview_view`)."""

    def consume(conn: Any, view_name: str, target: PipelineNode, srid: int | None) -> list[dict]:
        # Même conversion que _write_collection : DuckDB renvoie "geometry" en
        # WKB (bytes), que jsonable_encoder (route FastAPI) ne sait pas
        # décoder — on convertit en GeoJSON ici, au point de sortie de la
        # preview, plutôt que de porter du GeoJSON à travers toute la chaîne
        # de transforms intermédiaire (Phase 1 n'a aucune op spatiale).
        input_cols = {
            d[0] for d in conn.execute(f"SELECT * FROM {_qi(view_name)} LIMIT 0").description
        }
        has_geometry = "geometry" in input_cols
        select_list = (
            "* EXCLUDE (geometry), ST_AsGeoJSON(geometry) AS geometry" if has_geometry else "*"
        )
        try:
            rows = conn.execute(
                f"SELECT {select_list} FROM {_qi(view_name)} LIMIT {int(limit)}"
            ).fetchall()
        except duckdb.InterruptException:
            raise
        except duckdb.Error as exc:
            # AUD-078 : en aperçu les nœuds restent des VIEW non comptées — une erreur
            # d'évaluation ne surgit qu'ici ; même message métier qu'en run (jamais un 500).
            raise _node_error(target, exc) from exc
        cols = [d[0] for d in conn.description]
        result = [dict(zip(cols, r, strict=True)) for r in rows]
        if has_geometry:
            # La colonne contient une chaîne GeoJSON (ST_AsGeoJSON) : on la
            # décode en objet pour que la réponse HTTP porte une géométrie
            # GeoJSON réelle, pas une chaîne-dans-une-chaîne.
            for row in result:
                if row.get("geometry") is not None:
                    row["geometry"] = json.loads(row["geometry"])
        return result

    return _on_preview_view(**kwargs, consume=consume)


@dataclass(frozen=True)
class OutputSchema:
    columns: list[tuple[str, str]]  # (nom, type DuckDB)
    srid: int | None
    geometry_types: list[str]  # ST_GeometryType distincts, ex. ["POLYGON", "MULTIPOLYGON"]


def describe_pipeline_output(**kwargs: Any) -> OutputSchema:
    """Schéma de sortie du nœud `up_to` (mêmes arguments que preview_pipeline, sans
    limit) : sert à créer une collection cible typée (AUD-088 F2). Même borne de durée
    que l'aperçu."""

    def consume(conn: Any, view_name: str, target: PipelineNode, srid: int | None) -> OutputSchema:
        try:
            cols = [(d[0], d[1]) for d in conn.execute(f"DESCRIBE {_qi(view_name)}").fetchall()]
            types: list[str] = []
            if any(c == "geometry" for c, _ in cols):
                types = [
                    r[0]
                    for r in conn.execute(
                        "SELECT DISTINCT ST_GeometryType(geometry)::VARCHAR "
                        f"FROM {_qi(view_name)} WHERE geometry IS NOT NULL LIMIT 10"
                    ).fetchall()
                ]
        except duckdb.InterruptException:
            raise
        except duckdb.Error as exc:
            raise _node_error(target, exc) from exc
        return OutputSchema(columns=cols, srid=srid, geometry_types=types)

    return _on_preview_view(**kwargs, consume=consume)


def _on_preview_view[T](
    *,
    session: Session | None,
    payload: PipelinePayload,
    tenant_id: str,
    user: User | None,
    up_to: str,
    endpoint_url: str,
    access_key: str,
    secret_key: str,
    base_uri: str,
    params: dict | None = None,
    consume: Callable[[Any, str, PipelineNode, int | None], T],
) -> T:
    # `{{param.x}}` résolus comme pour un run (défauts + valeurs fournies) —
    # sinon l'aperçu filtre sur le littéral `{{param.x}}` (revue vague 4, I5).
    try:
        payload = apply_params(payload, resolve_params(payload.parameters, params))
    except PipelineParamError as exc:
        raise PipelineRuntimeError(str(exc)) from exc
    target = next((n for n in payload.nodes if n.id == up_to), None)
    if target is None:
        raise PipelineRuntimeError(f"node '{up_to}' not found")
    if target.kind == "writer":
        raise PipelineRuntimeError("preview cannot target a writer node")

    conn = open_connection(endpoint_url=endpoint_url, access_key=access_key, secret_key=secret_key)
    # P16.03 : l'aperçu est borné en durée (les lectures externes ont leurs
    # propres délais ; ceci interrompt la partie DuckDB).
    timed_out = threading.Event()

    def _on_timeout() -> None:
        timed_out.set()
        conn.interrupt()

    timer = threading.Timer(_preview_timeout_s(), _on_timeout)
    timer.daemon = True
    timer.start()
    preview_token = IN_PREVIEW.set(True)
    try:
        ordered, view_by_node, srid_by_node, join_srid_by_node = _prepare(
            conn,
            session,
            payload,
            tenant_id=tenant_id,
            user=user,
            base_uri=base_uri,
            allow_writer_dirs=False,  # AUD-159 : un aperçu n'exécute aucun writer
        )
        _execute_transform_chain(
            conn,
            ordered,
            payload.edges,
            view_by_node,
            srid_by_node,
            join_srid_by_node,
            stop_at=up_to,
            secret_resolver=_chain_resolver(session, tenant_id, user),
            preview=True,
        )
        return consume(conn, view_by_node[up_to], target, srid_by_node.get(up_to))
    except duckdb.InterruptException as exc:
        if timed_out.is_set():
            raise PipelineRuntimeError("aperçu interrompu : durée maximale dépassée") from exc
        raise
    finally:
        IN_PREVIEW.reset(preview_token)
        timer.cancel()
        conn.close()


def _write_collection(
    session: Session,
    conn,
    *,
    node: PipelineNode,
    view_by_node: dict,
    tenant_id: str,
    user: User,
    on_progress: Callable[["NodeStat"], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
    run_id: str | None = None,
    srid: int = 4326,
) -> NodeStat:
    p = WriterCollectionParams.model_validate(node.params)
    collection = _require_writable_collection(
        session, tenant_id=tenant_id, user=user, collection_id=p.collectionId
    )
    info = with_attribute_rules(  # ARC-13/14 : domaines et règles aussi pour un pipeline
        _table_info_for_collection(session, collection.table_name), collection
    )
    # view_by_node[node.id] is set by the caller (run_pipeline) to the
    # predecessor's view name before calling this function.
    input_view = view_by_node[node.id]
    # GAP-22 : un champ sensible que l'utilisateur ne peut pas lire n'est pas écrivable
    # (même contrat que PUT /items : retiré de `info`, donc rejeté comme propriété inconnue).
    masked = _masked_fields(session, tenant_id=tenant_id, user=user, collection_id=collection.id)
    info = hide_sensitive_columns(info, sorted(masked))

    mode = "append" if p.mode == "insert" else p.mode
    geo_limits = resolve_geo_limits(session, tenant_id=tenant_id, user_id=user.id)
    if mode != "append" and collection.table_name in geo_limits:
        # GAP-27 : un mode non-append ne verrait que le périmètre limité.
        raise PipelineRuntimeError(
            f"writer.collection: mode {mode} refused on a geo-limited collection"
        )
    if mode == "replace" and masked:
        # REV-337 (GAP-22) : replace purge puis réécrit sans les colonnes sensibles masquées
        # pour cet utilisateur — elles seraient remises à NULL pour toutes les lignes.
        raise PipelineRuntimeError(
            "writer.collection: mode replace refused: sensitive fields are masked for this user"
        )
    if mode in ("replace", "delete") and (blocking := restricting_relation(session, collection)):
        # ARC-21 : l'écriture en masse contourne la politique de suppression des relations.
        raise PipelineRuntimeError(
            f"writer.collection: mode {mode} refused: relation '{blocking}' has related records"
        )
    res = write_rows(
        session,
        conn,
        input_view=input_view,
        p=p,
        collection=collection,
        info=info,
        tenant_id=tenant_id,
        user=user,
        geo_limits=geo_limits,
        node_id=node.id,
        run_id=run_id,
        batch_size=_WRITE_BATCH_SIZE,
        on_progress=(lambda n: on_progress(NodeStat(node.id, node.op, n)))
        if on_progress is not None
        else None,
        should_cancel=should_cancel,
        replace_purge=lambda: delete_all_features(session, info),
        srid=srid,
    )
    count = res.written
    deleted = res.replace_purged
    # write_audit APRÈS la sortie de rls_scope (RESET ROLE) : audit_log
    # n'est pas grantée au rôle borné gis_rls (cf. docstring de rls_scope),
    # écrire ici en aurait été un bug (permission denied), pas seulement au
    # sens strict du texte littéral du brief — même patron que les
    # write_audit(...) de _write_dataset ci-dessous, qui s'exécutent tous
    # hors de tout rls_scope.
    if deleted is not None:
        write_audit(
            session,
            tenant_id=tenant_id,
            actor_id=user.id,
            actor_kind="user",
            action="collection.replace_purge",
            object_type="collection",
            object_id=collection.id,
            payload={"pipelineNodeId": node.id, "deletedRows": deleted},
        )
    # c03-003 : toute écriture de données laisse une trace, append compris.
    write_audit(
        session,
        tenant_id=tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="collection.pipeline_write",
        object_type="collection",
        object_id=collection.id,
        payload={
            "pipelineNodeId": node.id,
            "mode": p.mode,
            "rows": count,
            "rejected": res.rejected,
        },
    )
    return NodeStat(
        node.id,
        node.op,
        count,
        extra={
            "inserted": res.inserted,
            "updated": res.updated,
            "deleted": res.deleted,
            "unchanged": res.unchanged,
            "rejected": res.rejected,
            "rejectedCollectionId": res.rejected_collection,
            "rejectsByRule": res.rejects_by_rule,
            "quality": res.quality,
        },
    )


def _write_dataset(
    session: Session,
    conn,
    *,
    node: PipelineNode,
    view_by_node: dict,
    tenant_id: str,
    user: User,
    on_progress: Callable[["NodeStat"], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
    run_id: str | None = None,
    srid: int = 4326,
) -> NodeStat:
    # SP-42, revue de la dernière passe de correctifs (point 1, Critical) :
    # POST /pipelines/{id}/run (app.pipelines.routes) et le tool MCP
    # run_pipeline gardent déjà data.manage AVANT de déférer un pipeline
    # writer.dataset — mais run_pipeline_sweep_task (cron */5,
    # app.pipelines.jobs) défère run_pipeline_task directement, sans passer
    # par aucune des deux routes. Ces trois entrées convergent TOUTES ici
    # (le point d'écriture réel) : la garde vit donc à cet endroit plutôt
    # que sur une quatrième route, pour ne plus jamais dépendre de la
    # découverte d'un nouveau point d'entrée.
    require_privilege(session, user, Privilege.DATA_MANAGE.value)
    p = WriterDatasetParams.model_validate(node.params)
    # Réutilise _write_collection TEL QUEL (même chemin d'écriture OGC
    # Features) : writer.dataset n'introduit aucune primitive d'écriture, il
    # catalogue seulement le résultat comme item "dataset" ensuite (design
    # §4 point 1). Le node synthétique porte le même id que node.id : c'est
    # ainsi que _write_collection retrouve la bonne entrée de view_by_node
    # (posée par l'appelant, run_pipeline, avant le dispatch).
    collection_node = PipelineNode(
        id=node.id,
        kind="writer",
        op="writer.collection",
        params={"collectionId": p.collectionId, "mode": p.mode},
    )
    write_stat = _write_collection(
        session,
        conn,
        node=collection_node,
        view_by_node=view_by_node,
        tenant_id=tenant_id,
        user=user,
        on_progress=on_progress,
        should_cancel=should_cancel,
        run_id=run_id,
        srid=srid,
    )

    if p.datasetId is not None:
        facts = items_repo.get_access_facts(session, tenant_id=tenant_id, item_id=p.datasetId)
        if facts is None or not can(session, user_id=user.id, action="write", item=facts):
            raise PipelineRuntimeError(f"dataset '{p.datasetId}' is not writable")
        existing = configs_repo.get_config_by_item(session, p.datasetId)
        if existing is None or existing.config.kind != "dataset":
            raise PipelineRuntimeError(f"dataset '{p.datasetId}' not found")
        current = existing.config.dataset
        assert current is not None
        # Reconstruit un DatasetPayload frais (pas model_copy sur lui-même) :
        # source/collectionId changent, tout le reste (columns, timeField,
        # reactsToExtent, crossFilterLinks, metrics) est copié tel quel, jamais
        # régénéré par le run (design §4).
        updated_dataset = DatasetPayload(
            source="collection",
            collectionId=p.collectionId,
            columns=current.columns,
            timeField=current.timeField,
            reactsToExtent=current.reactsToExtent,
            crossFilterLinks=current.crossFilterLinks,
            metrics=current.metrics,  # REV-119 : jamais perdues par un run
            sourcePipelineId=current.sourcePipelineId,
        )
        # model_copy (pas de re-validation) est sûr ici : seul le champ
        # "dataset" change, et il porte déjà un DatasetPayload fraîchement
        # validé par son propre constructeur ci-dessus ; le reste de
        # existing.config a déjà été validé lors de sa sauvegarde d'origine.
        updated_config = existing.config.model_copy(update={"dataset": updated_dataset})
        configs_repo.update_config(session, existing.id, updated_config, tenant_id=tenant_id)
        write_audit(
            session,
            tenant_id=tenant_id,
            actor_id=user.id,
            actor_kind="user",
            action="config.update",
            object_type="config",
            object_id=existing.id,
            payload={"pipelineNodeId": node.id},
        )
    else:
        assert p.title is not None  # enforced by WriterDatasetParams' model_validator
        item = items_repo.create_item(
            session,
            tenant_id=tenant_id,
            owner_id=user.id,
            resource_type="dataset",
            title=p.title,
        )
        new_config = BuilderConfig(
            kind="dataset",
            dataset=DatasetPayload(source="collection", collectionId=p.collectionId),
        )
        config_result = configs_repo.create_config(
            session, new_config, item_id=item.id, tenant_id=tenant_id
        )
        write_audit(
            session,
            tenant_id=tenant_id,
            actor_id=user.id,
            actor_kind="user",
            action="item.create",
            object_type="item",
            object_id=item.id,
            payload={"title": p.title},
        )
        write_audit(
            session,
            tenant_id=tenant_id,
            actor_id=user.id,
            actor_kind="user",
            action="config.create",
            object_type="config",
            object_id=config_result.id,
            payload={"title": p.title, "kind": "dataset"},
        )
    return NodeStat(node.id, node.op, write_stat.rowCount)


def _write_export(
    conn,
    s3_client,
    exports_bucket: str,
    *,
    node: PipelineNode,
    view_by_node: dict,
    tenant_id: str,
) -> NodeStat:
    p = WriterExportParams.model_validate(node.params)
    input_view = view_by_node[node.id]
    # Même conversion que _write_collection/preview_pipeline : la géométrie
    # brute (WKB bytes) casse json.dumps (geojson) et n'a aucun sens en
    # cellule CSV — on la convertit en chaîne GeoJSON ici, au point de
    # sortie de l'export.
    input_cols = {
        d[0] for d in conn.execute(f"SELECT * FROM {_qi(input_view)} LIMIT 0").description
    }
    has_geometry = "geometry" in input_cols
    select_list = (
        "* EXCLUDE (geometry), ST_AsGeoJSON(geometry) AS geometry" if has_geometry else "*"
    )
    cursor = conn.execute(f"SELECT {select_list} FROM {_qi(input_view)}")
    columns = [d[0] for d in cursor.description]
    # t03b-008 : sérialisation en flux (fetchmany + fichier temporaire, spoolé
    # sur disque au-delà de 8 Mo) — mémoire bornée quel que soit le volume,
    # là où fetchall() + corps en mémoire coûtait ~0,8 Mo par millier de lignes.
    count = 0
    with tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024) as body:
        out = io.TextIOWrapper(body, encoding="utf-8", newline="", write_through=True)
        if p.format == "csv":
            # La colonne "geometry" contient désormais une chaîne GeoJSON : une
            # valeur de cellule CSV utile, pas de traitement supplémentaire requis.
            writer = csv.writer(out)
            writer.writerow([sanitize_cell(c) for c in columns])
        else:
            out.write('{"type": "FeatureCollection", "features": [')
        while batch := cursor.fetchmany(_WRITE_BATCH_SIZE):
            if p.format == "csv":
                writer.writerows([sanitize_cell(v) for v in r] for r in batch)
            else:
                chunks = []
                for row in batch:
                    properties = dict(zip(columns, row, strict=True))
                    # La géométrie ne doit apparaître qu'au niveau "geometry" du
                    # Feature, jamais dupliquée dans "properties" (même contrat
                    # que _write_collection).
                    geometry = None
                    if has_geometry:
                        geometry_json = properties.pop("geometry", None)
                        geometry = json.loads(geometry_json) if geometry_json is not None else None
                    chunks.append(
                        json.dumps(
                            {"type": "Feature", "properties": properties, "geometry": geometry}
                        )
                    )
                out.write(("" if count == 0 else ", ") + ", ".join(chunks))
            count += len(batch)
        if p.format != "csv":
            out.write("]}")
        out.flush()
        body.seek(0)
        # Bucket absent sur un MinIO neuf (j06b-003) ; clé forcée sous le préfixe du
        # tenant (j06b-004) : un Créateur n'écrase plus renders/… ni l'export d'un autre.
        # ponytail: préfixe tenant seul, pas par pipeline (run_pipeline ignore l'id du pipeline).
        ensure_uploads_bucket(s3_client, exports_bucket)
        s3_client.put_object(Bucket=exports_bucket, Key=f"{tenant_id}/pipelines/{p.key}", Body=body)
        out.detach()
    return NodeStat(node.id, node.op, count)


def _write_file(conn, *, node: PipelineNode, view_by_node: dict, srid: int) -> NodeStat:
    """writer.file (registre WRITERS, design desktop-etl §3) — écrit via
    COPY ... FORMAT GDAL DRIVER ..., pas la sérialisation manuelle de
    _write_export. Signature sans session/tenant_id/user (même traitement
    que writer.export, cf. registries.py) : accès disque local, jamais de
    collection."""
    if not is_pipeline_file_io_enabled():
        raise PipelineRuntimeError("writer.file requires CORE_PIPELINE_FILE_IO_ENABLED=true")
    p = WriterFileParams.model_validate(node.params)
    _refuse_virtual_path("writer.file", p.path)
    input_view = view_by_node[node.id]
    cols = [d[0] for d in conn.execute(f"SELECT * FROM {_qi(input_view)} LIMIT 0").description]
    # "fid"/"OGC_FID" sont les noms synthétiques que GDAL réserve à son
    # propre champ d'identifiant de ligne — un writer.file en aval d'un
    # reader.file qui les a laissés passer fait échouer COPY ... DRIVER
    # 'GPKG' ("Cannot find OGR field for Arrow array OGC_FID"), vérifié
    # empiriquement avant d'écrire ce plan.
    keep = [c for c in cols if c.lower() not in ("fid", "ogc_fid")]
    select_list = ", ".join(_qi(c) for c in keep)
    # Le répertoire cible de writer.file peut ne pas exister (contrairement à
    # un scratch dir toujours pré-créé par l'appelant) : GDAL/sqlite ne crée
    # jamais les répertoires intermédiaires manquants et échoue avec
    # "sqlite3_open ... unable to open database file".
    if parent := os.path.dirname(p.path):
        os.makedirs(parent, exist_ok=True)
    # SRID 0 (« non défini », voie S FME) : fichier écrit sans système de coordonnées.
    srs = f", SRS {_ql(f'EPSG:{srid}')}" if srid != 0 else ""
    # DATA-02 : `input_view` est déjà triée (contrat needs_order) ; COPY conserve l'ordre.
    conn.execute(
        f"COPY (SELECT {select_list} FROM {_qi(input_view)}) TO {_ql(p.path)} "
        f"WITH (FORMAT GDAL, DRIVER {_ql(p.driver)}{srs})"
    )
    row_count = conn.execute(f"SELECT count(*) FROM {_qi(input_view)}").fetchone()[0]
    return NodeStat(node.id, node.op, row_count)


# writer.file écrit sans SRS ; writer.ftp refuse toute colonne géométrie.
_SRID_REQUIRED_WRITERS = ("writer.collection", "writer.dataset", "writer.export", "writer.topojson")


def run_pipeline(
    session: Session,
    *,
    payload: PipelinePayload,
    tenant_id: str,
    user: User,
    endpoint_url: str,
    access_key: str,
    secret_key: str,
    base_uri: str,
    s3_client=None,
    exports_bucket: str | None = None,
    on_node_complete: Callable[["NodeStat"], None] | None = None,
    on_progress: Callable[["NodeStat"], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
    run_id: str | None = None,
    reader_state: ReaderState | None = None,
    checkpoint: Checkpoint | None = None,
) -> list[NodeStat]:
    # Import local, même rationale que dans _prepare() : voir registries.py
    # pour le raisonnement complet sur pourquoi cet import doit rester
    # fonction-locale (jamais au niveau module) pour éviter un cycle réel
    # avec app.pipelines.registries (qui importe app.pipelines.runtime, lui,
    # à son niveau module).
    from app.pipelines.ops.contracts import OPERATIONS
    from app.pipelines.registries import WRITERS
    from app.raster import publish as raster_publish

    published: list[str] = []
    conn = open_connection(endpoint_url=endpoint_url, access_key=access_key, secret_key=secret_key)
    published_token = raster_publish.RUN_PUBLISHED_KEYS.set(published)
    lake_reads: dict[str, dict[str, Any]] = {}
    try:
        with _RunGuard(conn, should_cancel, _run_timeout_s()) as guard:
            check_token = RUN_CHECK.set(guard.check)
            lake_wait_token = RUN_LAKE_WAIT.set({})
            try:
                prepared = _prepare(
                    conn,
                    session,
                    payload,
                    tenant_id=tenant_id,
                    user=user,
                    base_uri=base_uri,
                    reader_state=reader_state,
                    checkpoint=checkpoint,
                    lake_reads=lake_reads,
                )
            finally:
                RUN_LAKE_WAIT.reset(lake_wait_token)
                RUN_CHECK.reset(check_token)
            ordered, view_by_node, srid_by_node, join_srid_by_node = prepared
            guard.check()
            orders = _Orders(conn, ordered, payload.edges, view_by_node, verify=True)
            stats = _execute_transform_chain(
                conn,
                ordered,
                payload.edges,
                view_by_node,
                srid_by_node,
                join_srid_by_node,
                on_node_complete=on_node_complete,
                secret_resolver=_chain_resolver(session, tenant_id, user),
                checkpoint=checkpoint,
                reader_state=reader_state,
                check=guard.check,
                orders=orders,
                lake_reads=lake_reads,
            )
            for node in ordered:
                if node.kind != "writer":
                    continue
                guard.check()
                # F5 : une reprise REJOUE toujours les writers (jamais sautés sur la foi de
                # node_stats, commité à part — revue finale vague 4, C1). collection/dataset
                # écrivent dans la transaction du run, annulée à l'échec : rejouables même en
                # `append` (AUD-083). Seuls les writers à effet externe non idempotent
                # (EXTERNAL_EFFECT_WRITER_OPS) sont exclus de retry/reprise (`append_writers()`).
                pred_id = compiler.predecessor_id(node.id, payload.edges)
                if pred_id is None:
                    raise PipelineRuntimeError(f"node '{node.id}' has no incoming edge")
                view_by_node[node.id] = view_by_node[pred_id]
                if (wc := OPERATIONS.get(node.op)) is not None and wc.needs_order:
                    # DATA-02 : writer dont la sortie dépend de l'ordre — vue triée (ordre
                    # hérité d'un transform.sort, sinon clé stable).
                    view_by_node[node.id] = orders.sorted_view(pred_id, f"node_{node.id}__in")
                if srid_by_node[pred_id] == 0 and node.op in _SRID_REQUIRED_WRITERS:
                    # SRID 0 = « non défini » (transform.removeSrid, voie S FME) : la collection
                    # étiquetterait des coordonnées locales avec son propre SRID ; un GeoJSON/
                    # TopoJSON (sans CRS, WGS84 implicite) les ferait passer pour des degrés.
                    raise PipelineRuntimeError(
                        f"{node.op}: SRID non défini (0) en entrée — réassignez un SRID "
                        "(transform.setSrid ou transform.localCoordinateSystem) avant d'écrire"
                    )
                writer_fn = WRITERS.get(node.op)
                if writer_fn is None:
                    raise PipelineRuntimeError(f"unknown writer op '{node.op}'")
                # writer.export a une signature hétérogène (pas de
                # session/tenant_id/user, contrairement aux deux autres writers) :
                # ce registre remplace seulement la SÉLECTION if/elif par un
                # dict.get, jamais l'appel lui-même — chaque op continue de
                # recevoir exactement les arguments qu'il recevait avant ce
                # découpage.
                if node.op == "writer.export":
                    assert s3_client is not None and exports_bucket is not None
                    stat = writer_fn(
                        conn,
                        s3_client,
                        exports_bucket,
                        node=node,
                        view_by_node=view_by_node,
                        tenant_id=tenant_id,
                    )
                elif node.op == "writer.file":
                    stat = writer_fn(
                        conn, node=node, view_by_node=view_by_node, srid=srid_by_node[pred_id]
                    )
                else:
                    extra = {"on_progress": on_progress, "should_cancel": guard.should_stop} | (
                        {"run_id": run_id} if run_id is not None and node.kind == "writer" else {}
                    )
                    if node.op in ("writer.collection", "writer.dataset"):
                        extra["srid"] = srid_by_node[
                            pred_id
                        ]  # SRID natif du flux (≠ 4326 possible)
                    stat = writer_fn(
                        session,
                        conn,
                        node=node,
                        view_by_node=view_by_node,
                        tenant_id=tenant_id,
                        user=user,
                        **extra,
                    )
                stats.append(stat)
                if on_node_complete is not None:
                    on_node_complete(stat)
            return stats
    except BaseException:
        # Échec/annulation : la transaction du run (items raster compris) sera annulée par
        # l'appelant — les COG publiés par le run ne doivent pas rester orphelins au quota.
        # ponytail: un échec du commit APRÈS un run réussi laisse encore l'orphelin (rare).
        for key in published:
            raster_publish.delete_key(key)
        raise
    finally:
        raster_publish.RUN_PUBLISHED_KEYS.reset(published_token)
        conn.close()
