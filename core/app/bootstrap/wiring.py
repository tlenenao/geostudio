# SPDX-License-Identifier: Apache-2.0
"""CORE-10 : montage des routeurs /v1 et surcharges de dépendances, déplacés à l'identique de
create_app. Les gardes `if is_x_enabled():` vivent ici (lues par scripts/export_openapi.py et
scripts/feature_health/rest_surface.py)."""

from fastapi import APIRouter, FastAPI

from app.admin_tools import routes as admin_tools_routes
from app.alerts import routes as alerts_routes
from app.api_contract import experimental
from app.apikeys import routes as apikeys_routes
from app.appexport import routes as appexport_routes
from app.attachments import routes as attachments_routes
from app.auth import routes as auth_routes
from app.auth.dependency import (
    is_admin_tools_enabled,
    is_appexport_enabled,
    is_copilot_enabled,
    is_etl_enabled,
    is_export_enabled,
    is_raster_enabled,
    is_terrain3d_enabled,
    is_tileset3d_enabled,
)
from app.catalog import routes as catalog_routes
from app.collections import dataset_validation as collections_dataset_validation  # noqa: F401
from app.collections import geo_limits_routes as collections_geo_limits_routes
from app.collections import indexes_routes as collections_indexes_routes
from app.collections import routes as collections_routes
from app.compliance import routes as compliance_routes
from app.configs import routes as configs_routes
from app.copilot import admin_routes as copilot_admin_routes
from app.copilot import governance as copilot_governance
from app.copilot import routes as copilot_routes
from app.dataexport import map_gpkg as map_gpkg_routes
from app.dataexport import routes as dataexport_routes
from app.dcat import routes as dcat_routes
from app.export import routes as export_routes
from app.extensions import routes as extensions_routes
from app.features import live as features_live
from app.features import routes as features_routes
from app.features import tiles as tiles_routes
from app.geocoding import routes as geocoding_routes
from app.harvest import dataset_validation as harvest_dataset_validation  # noqa: F401
from app.harvest import routes as harvest_routes
from app.history import routes as history_routes
from app.ingestion import routes as ingestion_routes
from app.instance import routes as instance_routes
from app.items import routes as items_routes
from app.lineage import routes as lineage_routes
from app.looks import routes as looks_routes
from app.mapicons import routes as mapicons_routes
from app.notifications import routes as notifications_routes
from app.ows import routes as ows_routes
from app.ows import wms_routes
from app.pipelines import analysis_routes as analysis_routes
from app.pipelines import config_validation as pipelines_config_validation  # noqa: F401
from app.pipelines import processes as processes_routes
from app.pipelines import routes as pipelines_routes
from app.public import routes as public_routes
from app.public_submit import routes as public_submit_routes
from app.quality import routes as quality_routes
from app.quotas import routes as quotas_routes
from app.raster import routes as raster_routes
from app.records import routes as records_routes
from app.referentiels import routes as referentiels_routes
from app.relations import routes as relations_routes
from app.relations.service import RelationHooks
from app.reports import routes as reports_routes
from app.roles import routes as roles_routes
from app.routing import routes as routing_routes
from app.saved_queries import routes as saved_queries_routes
from app.schemas_routes import router as schemas_router
from app.secrets import routes as secrets_routes
from app.security import routes as security_routes
from app.settings import get_settings
from app.sharing import routes as sharing_routes
from app.stac import routes as stac_routes
from app.starter import routes as starter_routes
from app.styles import routes as styles_routes
from app.terrain3d import routes as terrain3d_routes
from app.tileset3d import routes as tileset3d_routes
from app.usage import routes as usage_routes
from app.webhooks import routes as webhooks_routes
from app.xlsform import routes as xlsform_routes


def include_routers(app: FastAPI) -> None:
    # SP-57b : tous les routeurs de l'API du cœur passent sous /v1 — /health
    # (app.get direct, plus bas) et le montage MCP (app.mount("/", ...), plus
    # bas également) restent hors versionnement, contrats externes à
    # protocole fixe (healthcheck Docker, découverte OAuth MCP). Pas de
    # compatibilité ascendante (spec §2.6) : migration directe, aucun double
    # montage /items ET /v1/items.
    v1_router = APIRouter(prefix="/v1")
    v1_router.include_router(configs_routes.router)
    v1_router.include_router(starter_routes.router)  # UX-05
    v1_router.include_router(experimental(extensions_routes.router))
    v1_router.include_router(secrets_routes.router)
    v1_router.include_router(roles_routes.router)
    v1_router.include_router(mapicons_routes.router)
    v1_router.include_router(looks_routes.router)  # T13 : marque blanche du tenant
    v1_router.include_router(instance_routes.router)
    v1_router.include_router(items_routes.router)
    v1_router.include_router(security_routes.router)  # P10 : CSP de /embed/:token
    v1_router.include_router(auth_routes.router)
    v1_router.include_router(sharing_routes.router)
    v1_router.include_router(public_routes.router)
    v1_router.include_router(schemas_router)
    v1_router.include_router(collections_routes.router)
    v1_router.include_router(collections_geo_limits_routes.router)
    v1_router.include_router(collections_indexes_routes.router)
    v1_router.include_router(catalog_routes.router)
    v1_router.include_router(features_routes.router)
    v1_router.include_router(features_live.router)  # Z07 / ADR 0026
    v1_router.include_router(analysis_routes.router)
    v1_router.include_router(quality_routes.router)
    v1_router.include_router(history_routes.router)
    v1_router.include_router(relations_routes.router)  # ARC-21
    v1_router.include_router(dataexport_routes.router)
    v1_router.include_router(map_gpkg_routes.router)  # E07
    v1_router.include_router(tiles_routes.router)
    v1_router.include_router(attachments_routes.router)
    v1_router.include_router(ingestion_routes.router)
    v1_router.include_router(stac_routes.router)
    v1_router.include_router(dcat_routes.router)
    v1_router.include_router(records_routes.router)
    v1_router.include_router(harvest_routes.router)
    v1_router.include_router(alerts_routes.router)
    v1_router.include_router(webhooks_routes.router)  # ARC4-F6
    v1_router.include_router(lineage_routes.router)  # ARC4-F15
    v1_router.include_router(reports_routes.router)
    v1_router.include_router(notifications_routes.router)
    v1_router.include_router(public_submit_routes.router)
    v1_router.include_router(xlsform_routes.router)
    v1_router.include_router(apikeys_routes.router)
    v1_router.include_router(usage_routes.router)
    v1_router.include_router(saved_queries_routes.router)  # AUD-062
    v1_router.include_router(quotas_routes.router)
    v1_router.include_router(compliance_routes.router)
    v1_router.include_router(geocoding_routes.router)
    # Préversion (REV-575) : la route dépend d'un service IGN que le projet ne maîtrise pas.
    v1_router.include_router(experimental(referentiels_routes.router))
    v1_router.include_router(experimental(routing_routes.router))
    v1_router.include_router(styles_routes.router)
    app.state.ogc_processes_enabled = is_etl_enabled()  # I01 : /conformance, page d'accueil
    if is_etl_enabled():
        v1_router.include_router(pipelines_routes.router)
        v1_router.include_router(processes_routes.router)  # I01 : OGC API Processes
    if is_export_enabled():
        v1_router.include_router(experimental(export_routes.router))
    if is_appexport_enabled():
        v1_router.include_router(experimental(appexport_routes.router))
    app.state.ogc_tiles_enabled = ows_routes.is_ows_enabled()  # AUD-042 : /conformance
    if ows_routes.is_ows_enabled():  # ARC-11 : WFS + OGC API Tiles (ADR 0018)
        # ADR 0033 : actif par défaut, donc hors `experimental()` (ADR 0030) et sous le gel 1.0.
        v1_router.include_router(ows_routes.router)
    if wms_routes.is_wms_enabled():  # ARC-20 : WMS 1.3.0 + WMTS 1.0.0 rendus par le cœur (ADR 0020)
        v1_router.include_router(wms_routes.router)  # ADR 0033, idem
    if is_tileset3d_enabled():
        v1_router.include_router(experimental(tileset3d_routes.router))
    if is_terrain3d_enabled():
        v1_router.include_router(experimental(terrain3d_routes.router))
    if is_raster_enabled():  # ARC-33 : COG + proxy TiTiler authentifié (ADR 0024)
        v1_router.include_router(experimental(raster_routes.router))
        from app.raster.stac import RasterStacCatalog
        from app.stac.routes import RasterCatalog, get_raster_catalog

        raster_catalog: RasterCatalog = RasterStacCatalog()  # Protocol vérifié par mypy ici
        app.dependency_overrides[get_raster_catalog] = lambda: raster_catalog
    v1_router.include_router(copilot_admin_routes.router)  # AUD-106/149 : sans flag
    if is_copilot_enabled():
        v1_router.include_router(experimental(copilot_routes.router))
    if is_admin_tools_enabled():
        v1_router.include_router(experimental(admin_tools_routes.router))
    app.include_router(v1_router)


def override_dependencies(app: FastAPI) -> None:
    settings = get_settings()
    s3_endpoint = settings.s3_endpoint_url
    s3_access_key = settings.s3_access_key
    s3_secret_key = settings.s3_secret_key
    s3_bucket = settings.s3_thumbnails_bucket
    if s3_endpoint and s3_access_key and s3_secret_key:
        from app.items.storage import S3ThumbnailStore

        app.dependency_overrides[items_routes.get_thumbnail_store] = lambda: S3ThumbnailStore(
            endpoint_url=s3_endpoint,
            access_key=s3_access_key,
            secret_key=s3_secret_key,
            bucket=s3_bucket,
        )

    app.dependency_overrides[features_routes.get_relation_hooks] = lambda: RelationHooks()  # ARC-21
    # L8 (M1) : pièces jointes seulement sur un fid existant, relu par la porte de lecture
    # de features (app.attachments est en dessous dans le contrat : injection).
    app.dependency_overrides[attachments_routes.get_entity_checker] = (
        features_routes.get_feature_exists
    )
    app.dependency_overrides[features_routes.get_export_job_starter] = lambda: (
        dataexport_routes.default_starter
    )
    # SEC-22 : app.auth est sous app.copilot dans le contrat de couches (injection).
    app.dependency_overrides[auth_routes.get_provider_host_resolver] = lambda: (
        copilot_governance.effective_provider_host
    )

    s3_uploads_bucket = settings.s3_uploads_bucket
    s3_exports_bucket = settings.s3_exports_bucket
    if s3_endpoint and s3_access_key and s3_secret_key:
        from app.ingestion.storage import make_s3_client

        app.dependency_overrides[ingestion_routes.get_s3_client] = lambda: make_s3_client(
            endpoint_url=s3_endpoint,
            access_key=s3_access_key,
            secret_key=s3_secret_key,
        )
        app.dependency_overrides[ingestion_routes.get_uploads_bucket] = lambda: s3_uploads_bucket
        # app.export.routes réutilise ingestion_routes.get_s3_client verbatim
        # (même clé d'override, cf. app/export/routes.py) — seul le bucket
        # diffère, donc seul get_exports_bucket a besoin de son propre
        # override ici (revue SP-17a, finding Important task 7, fix round 1).
        app.dependency_overrides[export_routes.get_exports_bucket] = lambda: s3_exports_bucket
        s3_appexports_bucket = settings.s3_appexports_bucket
        app.dependency_overrides[appexport_routes.get_appexports_bucket] = lambda: (
            s3_appexports_bucket
        )
        s3_tileset3d_bucket = settings.s3_tileset3d_bucket
        app.dependency_overrides[tileset3d_routes.get_tileset3d_bucket] = lambda: (
            s3_tileset3d_bucket
        )
        s3_raster_bucket = settings.s3_raster_bucket
        app.dependency_overrides[raster_routes.get_raster_bucket] = lambda: s3_raster_bucket
        s3_terrain3d_bucket = settings.s3_terrain3d_bucket
        app.dependency_overrides[terrain3d_routes.get_terrain3d_bucket] = lambda: (
            s3_terrain3d_bucket
        )
        # Clé d'override DISTINCTE de ingestion_routes.get_s3_client : ce
        # stub est défini localement dans app.attachments.routes (pas
        # réutilisé depuis app.ingestion) — cf. spec SP-40 §3.1. Partagée
        # entre les propres routes d'app.attachments (déjà incluses ci-dessus)
        # ET app.features.routes::remove_feature (cascade de suppression),
        # même mécanisme que les cinq modules ci-dessus avec la clé
        # ingestion_routes.get_s3_client.
        app.dependency_overrides[attachments_routes.get_s3_client] = lambda: make_s3_client(
            endpoint_url=s3_endpoint,
            access_key=s3_access_key,
            secret_key=s3_secret_key,
        )
        # Clé d'override DISTINCTE, de nouveau : collections_routes.get_s3_client
        # est lui aussi un stub redéfini localement (SP-42/
        # F-securite-tenant-rls-03, même raison que ci-dessus) — consommé par
        # unregister_collection (purge des pièces jointes avant suppression
        # d'une collection).
        app.dependency_overrides[collections_routes.get_s3_client] = lambda: make_s3_client(
            endpoint_url=s3_endpoint,
            access_key=s3_access_key,
            secret_key=s3_secret_key,
        )
        # Clé d'override DISTINCTE, encore : app.quotas.routes.get_s3_client
        # est lui aussi un stub local (SP-58 Tâche 3, même rationale que les
        # deux ci-dessus) — usage_for_tenant() lit les 4 buckets
        # tenant-préfixés directement depuis les variables d'environnement
        # (pas de dépendance par bucket), un seul client générique suffit.
        app.dependency_overrides[instance_routes.get_s3_client] = lambda: make_s3_client(
            endpoint_url=s3_endpoint,
            access_key=s3_access_key,
            secret_key=s3_secret_key,
        )
        app.dependency_overrides[quotas_routes.get_s3_client] = lambda: make_s3_client(
            endpoint_url=s3_endpoint,
            access_key=s3_access_key,
            secret_key=s3_secret_key,
        )
