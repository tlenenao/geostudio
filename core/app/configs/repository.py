# SPDX-License-Identifier: Apache-2.0
import logging
import uuid
from datetime import datetime

from pydantic import BaseModel, ValidationError
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from app.configs.bbox import recompute_item_bbox
from app.configs.document_migrations import UnsupportedSchemaVersion, upgrade_document
from app.configs.models import Config, ConfigRevision
from app.configs.schemas import BuilderConfig
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.items.models import Item

logger = logging.getLogger(__name__)


class ConfigRead(BaseModel):
    id: str
    kind: str
    itemId: str | None
    version: int
    config: BuilderConfig
    # REV-278/305 : problèmes qu'une écriture refuserait (règle durcie depuis) ;
    # la lecture reste possible. Rempli par les routes/outils de lecture.
    warnings: list[str] = []


class RevisionInfo(BaseModel):
    version: int
    created_at: datetime


def _read_stored(data: dict) -> BuilderConfig:
    """Relecture d'un document stocké : plus récent que le serveur -> 409 typé (jamais un 500)."""
    try:
        return BuilderConfig.model_validate(data, context=_LENIENT)
    except ValidationError as exc:
        for err in exc.errors():
            newer = (err.get("ctx") or {}).get("error")
            if isinstance(newer, UnsupportedSchemaVersion):
                raise ApiError(409, ErrorCode.UNSUPPORTED_SCHEMA_VERSION, str(newer)) from exc
        raise


def _to_read(config: Config, revision: ConfigRevision) -> ConfigRead:
    return ConfigRead(
        id=config.id,
        kind=config.kind,
        itemId=config.item_id,
        version=revision.version,
        config=_read_stored(revision.data),
    )


def _latest_revision(session: Session, config_id: str) -> ConfigRevision | None:
    return session.scalar(
        select(ConfigRevision)
        .where(ConfigRevision.config_id == config_id)
        .order_by(ConfigRevision.version.desc())
        .limit(1)
    )


MAX_CONFIG_BYTES = 5 * 1024 * 1024


def _enforce_size_cap(config: BuilderConfig) -> None:
    """Plafond commun à tous les écrivains (REST, MCP, runtime de pipeline, jobs) :
    le middleware HTTP ne couvre que POST/PUT /v1/configs."""
    if len(config.model_dump_json(by_alias=True)) > MAX_CONFIG_BYTES:
        raise ValueError(f"config too large (max {MAX_CONFIG_BYTES} bytes)")


def create_config(
    session: Session, config: BuilderConfig, item_id: str | None, *, tenant_id: str
) -> ConfigRead:
    _enforce_size_cap(config)
    config_id = uuid.uuid4().hex
    record = Config(
        id=config_id,
        tenant_id=tenant_id,
        kind=config.kind,
        item_id=item_id,
        current_version=1,
    )
    revision = ConfigRevision(
        tenant_id=tenant_id,
        config_id=config_id,
        version=1,
        data=config.model_dump(by_alias=True),
    )
    session.add(record)
    session.add(revision)
    session.flush()
    session.refresh(record)
    if item_id is not None:
        item = session.get(Item, item_id)
        if item is not None:
            recompute_item_bbox(session, item=item, config=config, tenant_id=tenant_id)
    return _to_read(record, revision)


def get_config(session: Session, config_id: str) -> ConfigRead | None:
    record = session.get(Config, config_id)
    if record is None:
        return None
    revision = _latest_revision(session, config_id)
    if revision is None:
        return None
    return _to_read(record, revision)


def get_config_by_item(session: Session, item_id: str) -> ConfigRead | None:
    record = session.scalar(select(Config).where(Config.item_id == item_id))
    if record is None:
        return None
    revision = _latest_revision(session, record.id)
    if revision is None:
        return None
    return _to_read(record, revision)


_LENIENT = {"lenient": True}  # relecture: tolère les clés inconnues (cf. schemas.BaseModel)


def list_configs_by_kind(
    session: Session, kind: str, *, refresh_enabled_only: bool = False
) -> list[tuple[str, str, BuilderConfig]]:
    """Scan cross-tenant (pas de filtre tenant_id) — réservé aux tâches
    système (balayage périodique, SP-15h), jamais exposé via une route :
    contrairement à ConfigRead (response_model public), le tuple retourné
    porte tenant_id en clair. `refresh_enabled_only` (REV-279b) : ne charge
    que les configs dont `<kind>.refreshPolicy.enabled` est vrai, en SQL."""
    # Une seule requête (P24.06) : révision courante par jointure, plus de N+1.
    stmt = (
        select(Config, ConfigRevision)
        .join(
            ConfigRevision,
            (ConfigRevision.config_id == Config.id)
            & (ConfigRevision.version == Config.current_version),
        )
        .where(Config.kind == kind)
    )
    if refresh_enabled_only:
        enabled = ConfigRevision.data[(kind, "refreshPolicy", "enabled")].as_boolean()
        stmt = stmt.where(enabled.is_(True))
    rows = session.execute(stmt).all()
    result: list[tuple[str, str, BuilderConfig]] = []
    for record, revision in rows:
        if record.item_id is None:
            continue
        try:
            config = BuilderConfig.model_validate(revision.data, context=_LENIENT)
        except ValidationError:
            # Une config stockée corrompue (édition manuelle en base,
            # durcissement de schéma depuis l'écriture) ne doit jamais faire
            # planter tout le balayage cross-tenant (SP-15h) : on la
            # journalise et on l'ignore, plutôt que de bloquer le
            # traitement de tous les autres tenants.
            logger.warning(
                "list_configs_by_kind: config invalide ignorée (item_id=%s, tenant_id=%s, kind=%s)",
                record.item_id,
                record.tenant_id,
                kind,
            )
            continue
        result.append((record.item_id, record.tenant_id, config))
    return result


def list_configs_by_kind_and_tenant(
    session: Session, *, kind: str, tenant_id: str
) -> list[tuple[str, BuilderConfig]]:
    """Variante tenant-scopée de list_configs_by_kind, sûre à exposer via une
    route (le filtre tenant_id est appliqué en SQL, jamais après coup en
    mémoire) : contrairement à sa sœur cross-tenant, aucune ligne d'un autre
    tenant n'est jamais chargée par le process."""
    rows = session.execute(
        select(Config, ConfigRevision)
        .join(
            ConfigRevision,
            (ConfigRevision.config_id == Config.id)
            & (ConfigRevision.version == Config.current_version),
        )
        .where(Config.kind == kind, Config.tenant_id == tenant_id)
    ).all()
    result: list[tuple[str, BuilderConfig]] = []
    for record, revision in rows:
        if record.item_id is None:
            continue
        try:
            config = BuilderConfig.model_validate(revision.data, context=_LENIENT)
        except ValidationError:
            # Même discipline que list_configs_by_kind : une config stockée
            # corrompue est journalisée et ignorée plutôt que de faire
            # planter la requête pour tout le tenant.
            logger.warning(
                "list_configs_by_kind_and_tenant: config invalide ignorée "
                "(item_id=%s, tenant_id=%s, kind=%s)",
                record.item_id,
                record.tenant_id,
                kind,
            )
            continue
        result.append((record.item_id, config))
    return result


def find_referencing_config_kinds(
    session: Session,
    *,
    tenant_id: str,
    item_id: str | None = None,
    collection_id: str | None = None,
) -> list[str]:
    """SP-42/F-coeur-contenu-04 : les kinds de config du même tenant qui
    référencent encore `item_id` (via alert.datasetItemId /
    report.bookmarkItemId / dataset.sourcePipelineId) ou `collection_id`
    (via dataset.collectionId, report.collectionId) — pour refuser une suppression qui
    orphelinerait silencieusement une AlertRule/un ReportSchedule/un autre
    Dataset. Même patron que GET /datasets/{item_id}/alerts
    (app/alerts/routes.py) : un scan approximatif par kind, pas une vraie FK
    — les configs sont des documents JSON versionnés. D13 : une app/un tableau
    de bord/un site dont un widget carte porte `props.mapItemId == item_id`.
    Dédupliqué, ordre stable (alert, report, dataset, app)."""
    found: list[str] = []
    if item_id is not None:
        for _rule_item_id, config in list_configs_by_kind_and_tenant(
            session, kind="alert", tenant_id=tenant_id
        ):
            if config.alert is not None and config.alert.datasetItemId == item_id:
                found.append("alert")
                break
        for _report_item_id, config in list_configs_by_kind_and_tenant(
            session, kind="report", tenant_id=tenant_id
        ):
            if config.report is not None and config.report.bookmarkItemId == item_id:
                found.append("report")
                break
    if collection_id is not None and "report" not in found:
        # K04 : rapport XLSX, export sec d'une collection.
        for _report_item_id, config in list_configs_by_kind_and_tenant(
            session, kind="report", tenant_id=tenant_id
        ):
            if config.report is not None and config.report.collectionId == collection_id:
                found.append("report")
                break
    dataset_referenced = False
    for _dataset_item_id, config in list_configs_by_kind_and_tenant(
        session, kind="dataset", tenant_id=tenant_id
    ):
        if config.dataset is None:
            continue
        if item_id is not None and config.dataset.sourcePipelineId == item_id:
            dataset_referenced = True
            break
        if collection_id is not None and config.dataset.collectionId == collection_id:
            dataset_referenced = True
            break
    if dataset_referenced:
        found.append("dataset")
    if item_id is not None and any(
        node.op == "transform.subPipeline" and node.params.get("pipelineId") == item_id
        for pipeline_item_id, config in list_configs_by_kind_and_tenant(
            session, kind="pipeline", tenant_id=tenant_id
        )
        # Un pipeline qui réutilise une version antérieure de lui-même ne bloque pas sa suppression.
        if config.pipeline is not None and pipeline_item_id != item_id
        for node in config.pipeline.nodes
    ):
        found.append("pipeline")  # DATA-20 : sous-pipeline d'un autre pipeline
    if (
        item_id is not None
        and _is_map_item(session, item_id)
        and _map_referenced(session, tenant_id=tenant_id, map_item_id=item_id)
    ):
        found.append("app")
    return found


def _is_map_item(session: Session, item_id: str) -> bool:
    item = session.get(Item, item_id)
    return item is not None and item.resource_type == "map"


# D13 : widget carte (pages et widgets imbriqués compris) qui référence la carte $id.
_MAP_REFERENCE_PATH = '$.** ? (@.widget == "map" && @.props.mapItemId == $id)'


def _map_referenced(session: Session, *, tenant_id: str, map_item_id: str) -> bool:
    """Une app/un tableau de bord/un site du tenant (dernière révision, hors la carte elle-même)
    dont un widget carte porte `props.mapItemId == map_item_id` — requête SQL, sans charger ni
    valider les configs."""
    return bool(
        session.execute(
            text(
                "SELECT 1 FROM configs c JOIN LATERAL (SELECT data FROM config_revisions"
                "   WHERE config_id = c.id ORDER BY version DESC LIMIT 1) r ON true"
                " WHERE c.tenant_id = :t AND c.kind IN ('app', 'dashboard', 'site')"
                " AND c.item_id <> :id"
                " AND jsonb_path_exists(r.data::jsonb, CAST(:path AS jsonpath),"
                "   jsonb_build_object('id', CAST(:id AS text)))"
                " LIMIT 1"
            ),
            {"t": tenant_id, "id": map_item_id, "path": _MAP_REFERENCE_PATH},
        ).first()
    )


class StaleConfigVersion(Exception):
    """L'écrivain a lu une version qui n'est plus la courante (P09.04)."""

    def __init__(self, current: int) -> None:
        super().__init__(f"stale version: current is {current}")
        self.current = current


_KIND_LABELS = {
    "alert": "une règle d'alerte",
    "report": "un rapport planifié",
    "dataset": "un jeu de données",
    "app": "une application",
    "pipeline": "un pipeline (sous-pipeline)",
}


def referencing_message(kinds: list[str]) -> str:
    """REV-282e : detail du 409 de suppression, lisible par l'utilisateur."""
    labels = ", ".join(_KIND_LABELS.get(k, k) for k in kinds)
    return f"Suppression impossible : encore utilisé par {labels}. Supprimez d'abord ces éléments."


def update_config(
    session: Session,
    config_id: str,
    config: BuilderConfig,
    *,
    tenant_id: str,
    expected_version: int | None = None,
) -> ConfigRead | None:
    # Verrou de ligne : deux PUT concurrents se sérialisent, le second voit
    # la version du premier. `expected_version` None
    # = écriture sans garde (MCP, runtime de pipeline, clients historiques).
    _enforce_size_cap(config)
    record = session.get(Config, config_id, with_for_update=True)
    if record is None:
        return None
    if expected_version is not None and expected_version != record.current_version:
        raise StaleConfigVersion(record.current_version)
    new_version = record.current_version + 1
    revision = ConfigRevision(
        tenant_id=tenant_id,
        config_id=config_id,
        version=new_version,
        data=config.model_dump(by_alias=True),
    )
    record.current_version = new_version
    session.add(revision)
    session.flush()
    session.refresh(record)
    if record.item_id is not None:
        item = session.get(Item, record.item_id)
        if item is not None:
            recompute_item_bbox(session, item=item, config=config, tenant_id=tenant_id)
    return _to_read(record, revision)


def list_revisions(session: Session, config_id: str) -> list[RevisionInfo]:
    rows = session.execute(
        select(ConfigRevision.version, ConfigRevision.created_at)
        .where(ConfigRevision.config_id == config_id)
        .order_by(ConfigRevision.version.asc())
    ).all()
    return [RevisionInfo(version=version, created_at=created_at) for version, created_at in rows]


def rollback_config(
    session: Session, config_id: str, version: int, *, tenant_id: str
) -> ConfigRead | None:
    record = session.get(Config, config_id, with_for_update=True)
    if record is None:
        return None
    source = session.scalar(
        select(ConfigRevision).where(
            ConfigRevision.config_id == config_id, ConfigRevision.version == version
        )
    )
    if source is None:
        return None
    new_version = record.current_version + 1
    revision = ConfigRevision(
        tenant_id=tenant_id,
        config_id=config_id,
        version=new_version,
        # GEO-04 : la révision N+1 est écrite au format courant, jamais en copie brute 0.2.
        data=upgrade_document(source.data),
    )
    record.current_version = new_version
    session.add(revision)
    session.flush()
    session.refresh(record)
    if record.item_id is not None:
        item = session.get(Item, record.item_id)
        if item is not None:
            restored_config = _read_stored(source.data)
            recompute_item_bbox(session, item=item, config=restored_config, tenant_id=tenant_id)
    return _to_read(record, revision)


def get_revision_config(session: Session, config_id: str, version: int) -> BuilderConfig | None:
    """Lit les données d'une révision sans rien écrire — utilisé par la
    route de rollback pour valider la config restaurée AVANT de créer la
    version N+1 (SP-23, chantier 4.18)."""
    source = session.scalar(
        select(ConfigRevision).where(
            ConfigRevision.config_id == config_id, ConfigRevision.version == version
        )
    )
    if source is None:
        return None
    return _read_stored(source.data)


def delete_config(session: Session, config_id: str) -> bool:
    record = session.get(Config, config_id)
    if record is None:
        return False
    session.execute(delete(ConfigRevision).where(ConfigRevision.config_id == config_id))
    session.delete(record)
    session.flush()
    return True
