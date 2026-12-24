# SPDX-License-Identifier: Apache-2.0
"""Writers d'un pipeline hors écriture de collection (découpés de app.pipelines.runtime,
Q01) : dataset catalogué, export S3, fichier local. Enregistrés dans
app.pipelines.registries.WRITERS via les réexports de app.pipelines.runtime.

writer.collection reste dans runtime.py (mêmes raisons que reader.collection, cf.
app.pipelines.runtime_readers) ; writer.dataset l'appelle par import local."""

import csv
import io
import json
import os
import tempfile
from collections.abc import Callable
from typing import Any

from duckdb import DuckDBPyConnection
from sqlalchemy.orm import Session

from app.analytics.duckdb_conn import fetch_row
from app.audit.writer import write_audit
from app.auth.dependency import is_pipeline_file_io_enabled
from app.cell_safety import sanitize_cell
from app.configs import repository as configs_repo
from app.configs.schemas import BuilderConfig, DatasetPayload, PipelineNode
from app.ingestion.storage import ensure_uploads_bucket
from app.items import repository as items_repo
from app.pipelines.errors import PipelineRuntimeError
from app.pipelines.ops.schemas import WriterDatasetParams, WriterExportParams, WriterFileParams
from app.pipelines.runtime_common import _WRITE_BATCH_SIZE, NodeStat, _ql
from app.pipelines.runtime_readers import _refuse_virtual_path
from app.roles.guards import require_privilege
from app.roles.privileges import Privilege
from app.sharing.authorization import can
from app.sql_ident import quote_ident_duckdb as _qi
from app.users.models import User


def _write_dataset(
    session: Session,
    conn: DuckDBPyConnection,
    *,
    node: PipelineNode,
    view_by_node: dict[str, Any],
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
    from app.pipelines.runtime import _write_collection  # cycle : runtime réexporte ce module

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
        # reactsToExtent, crossFilterLinks, metrics, filters) est copié tel quel, jamais
        # régénéré par le run (design §4).
        updated_dataset = DatasetPayload(
            source="collection",
            collectionId=p.collectionId,
            columns=current.columns,
            timeField=current.timeField,
            reactsToExtent=current.reactsToExtent,
            crossFilterLinks=current.crossFilterLinks,
            metrics=current.metrics,  # REV-119 : jamais perdues par un run
            dimensions=current.dimensions,  # DATA-13 : idem
            filters=current.filters,  # DATA-13 : idem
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
    conn: DuckDBPyConnection,
    s3_client: Any,
    exports_bucket: str,
    *,
    node: PipelineNode,
    view_by_node: dict[str, Any],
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


def _write_file(
    conn: DuckDBPyConnection, *, node: PipelineNode, view_by_node: dict[str, Any], srid: int
) -> NodeStat:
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
    # un scratch dir toujours pré-créé par l'appelant) : GDAL ne crée
    # jamais les répertoires intermédiaires manquants et échoue avec
    # « unable to open database file ».
    if parent := os.path.dirname(p.path):
        os.makedirs(parent, exist_ok=True)
    # SRID 0 (« non défini », voie S FME) : fichier écrit sans système de coordonnées.
    srs = f", SRS {_ql(f'EPSG:{srid}')}" if srid != 0 else ""
    # DATA-02 : `input_view` est déjà triée (contrat needs_order) ; COPY conserve l'ordre.
    conn.execute(
        f"COPY (SELECT {select_list} FROM {_qi(input_view)}) TO {_ql(p.path)} "
        f"WITH (FORMAT GDAL, DRIVER {_ql(p.driver)}{srs})"
    )
    row_count = fetch_row(conn, f"SELECT count(*) FROM {_qi(input_view)}")[0]
    return NodeStat(node.id, node.op, row_count)
