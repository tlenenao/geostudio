# SPDX-License-Identifier: Apache-2.0
"""CORE-06 : configuration du cœur, lue une seule fois et validée au démarrage.

Un champ par variable d'environnement, nommé comme elle en minuscules (`CORE_AUTH_MODE` ->
`core_auth_mode`). Une valeur vide vaut « non posée » (même sémantique que `${VAR:-défaut}` du
compose). Module racine sans import applicatif : importable par les feuilles du contrat de
couches. La documentation opérateur de chaque variable reste `.env.example` (garde :
tests/test_deployability.py)."""

import re
from functools import cache
from typing import Any

from pydantic import (
    NonNegativeFloat,
    NonNegativeInt,
    PositiveFloat,
    PositiveInt,
    field_validator,
)
from pydantic_settings import (
    BaseSettings,
    EnvSettingsSource,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)

_MIB = 1024 * 1024
_GIB = 1024 * _MIB

# Interrupteurs lus historiquement avec `.lower() == "true"` : « 1 », « yes », « on » valaient FAUX
# (et valent toujours faux : une capacité ne s'active pas par accident).
_TRUE_ONLY = (
    "core_read_only_mode",
    "core_minio_console_published",
    "core_mcp_stateless",
    "core_admin_tools_enabled",
    "core_etl_enabled",
    "core_pipeline_file_io_enabled",
    "core_pipeline_experimental_ops_enabled",
    "core_export_enabled",
    "core_appexport_enabled",
    "core_tileset3d_enabled",
    "core_raster_enabled",
    "core_terrain3d_enabled",
    "core_quotas_enabled",
    "core_ows_enabled",
    "core_ows_wms_enabled",
)
# Interrupteurs lus avec `(v or défaut).lower() in ("1", "true")` : « yes »/« on » valaient FAUX.
_ONE_OR_TRUE = ("core_cdc_compaction_monthly", "core_lake_snapshot_enabled")
# Variables dont la chaîne vide est une valeur (pas « non posée »).
_KEEP_EMPTY = frozenset(
    {
        "core_trusted_proxies",
        "core_geocoding_url",
        "core_llm_provider",
        "core_geocoding_egress_allowlist",
        "core_embedding_provider",
    }
)


class _KeepEmptySource(EnvSettingsSource):
    """Relit l'environnement SANS ignorer le vide, pour les seuls champs de `_KEEP_EMPTY` :
    `CORE_TRUSTED_PROXIES=""` = aucun proxy de confiance (le défaut RFC 1918 permettrait de
    forger X-Forwarded-For) ; `CORE_GEOCODING_URL=""` = géocodage désactivé ;
    `CORE_LLM_PROVIDER=""` = non configuré (503, pas le faux fournisseur) ;
    `CORE_GEOCODING_EGRESS_ALLOWLIST=""` = seules les plages internes bloquées ;
    `CORE_EMBEDDING_PROVIDER=""` = fournisseur inconnu (erreur, pas les embeddings factices)."""

    def __call__(self) -> dict[str, Any]:
        return {k: v for k, v in super().__call__().items() if k in _KEEP_EMPTY}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_ignore_empty=True, extra="ignore", frozen=True)

    # --- socle et déploiement ---
    core_env: str | None = None
    database_url: str | None = None
    cdc_database_url: str | None = None
    geostudio_version: str | None = None
    geostudio_allow_destructive_downgrade: bool = False
    core_base_url: str = "http://localhost:8200"
    core_internal_base_url: str | None = None
    public_base_url: str | None = None
    shell_base_url: str | None = None
    export_core_internal_url: str | None = None
    core_trusted_proxies: str = "127.0.0.1,::1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,fc00::/7"
    core_cors_allowed_origins: str = ""
    core_default_locale: str | None = None
    core_db_statement_timeout_ms: NonNegativeInt = 60000  # 0 = désactivé
    core_db_api_statement_timeout_ms: NonNegativeInt = 60000  # 0 = désactivé
    core_db_api_idle_tx_timeout_ms: NonNegativeInt = 300000  # 0 = désactivé
    core_jobs_retention_days: NonNegativeInt = 30  # 0 désactive la purge
    # Z02 : rétention (jours) ; 0 = conservation illimitée.
    core_notifications_read_retention_days: NonNegativeInt = 90
    core_notifications_unread_retention_days: NonNegativeInt = 365
    core_runs_retention_days: NonNegativeInt = 0
    # Z05 : contre-pression, plafond de jobs `todo` par file (type de job) au-delà duquel une
    # route répond 503 `job_queue_full` ; 0 = sans limite. Surcharges « file=n,file=n ».
    core_job_queue_max_todo: NonNegativeInt = 1000
    core_job_queue_limits: str = ""
    core_read_only_mode: bool = False
    core_secrets_master_key: str | None = None
    core_csp_mode: str = "report-only"
    # D6 : origines https des extensions autorisées in-DOM (« trusted »), séparées par des virgules.
    core_extensions_trusted_origins: str = ""
    core_stalled_job_minutes: int | None = None
    core_minio_console_published: bool = False
    otel_exporter_otlp_endpoint: str | None = None
    otel_service_name: str = "geostudio-core"
    appexport_runtime_dir: str | None = None

    # --- authentification, partage, débit ---
    core_auth_mode: str = "oidc"
    core_default_role: str = ""  # vide = « reader » (app/users/repository.py)
    core_oidc_issuer: str | None = None
    core_oidc_audience: str | None = None
    core_oidc_jwks_url: str | None = None
    # REV-423 : `aud` accepté d'un logout token (OIDC Back-Channel Logout 1.0) = clients dont
    # Keycloak notifie la déconnexion (liste séparée par des virgules).
    core_oidc_backchannel_audiences: str = "geostudio-shell"
    core_identity_sync_client_secret: str | None = None  # SEC-05 : vide = synchro coupée
    core_oidc_groups_claim: str = "groups"
    core_mcp_audience: str = "geostudio-mcp"
    core_mcp_stateless: bool = False
    core_admin_subs: str = ""
    core_analyst_subs: str = ""
    core_admin_tools_enabled: bool = False
    core_admin_tools_token_secret: str | None = None
    core_admin_tools_gateway_url: str = ""
    core_export_token_secret: str | None = None
    core_share_link_token_secret: str | None = None
    core_ratelimit_backend: str = "memory"
    core_ratelimit_share_link_per_min: PositiveInt = 60
    # Z06 : plafond agrégé d'un tenant = budget par appelant x ce facteur ; 0 = désactivé.
    core_ratelimit_tenant_multiplier: NonNegativeInt = 0
    core_public_submit_pow_disabled: bool = False
    core_public_submit_token_hourly_limit: PositiveInt = 1000

    # --- capacités optionnelles ---
    core_etl_enabled: bool = False
    # AUD-029 : un run de pipeline dans un sous-processus jetable (`pipelines/isolation.py`).
    core_etl_run_isolation: str = "subprocess"
    core_etl_run_memory_mb: int = 0  # 0 = sans plafond (RLIMIT_DATA)
    core_etl_kill_grace_s: float = 30.0
    core_pipeline_file_io_enabled: bool = False
    core_pipeline_experimental_ops_enabled: bool = False
    core_export_enabled: bool = False
    core_appexport_enabled: bool = False
    core_tileset3d_enabled: bool = False
    core_raster_enabled: bool = False
    core_terrain3d_enabled: bool = False
    core_quotas_enabled: bool = False
    core_ows_enabled: bool = True  # GEO-11 / ADR 0033 : WFS 2.0 + OGC API Tiles en lecture
    core_ows_wms_enabled: bool = True  # GEO-11 / ADR 0033 : WMS 1.3.0 + WMTS 1.0.0
    core_external_basemaps_enabled: bool = True
    core_routing_url: str = ""

    # --- IA (copilote, recherche sémantique) ---
    core_llm_provider: str | None = None
    core_llm_api_url: str | None = None
    core_llm_api_key: str | None = None
    core_llm_model: str = "gpt-4o-mini"
    core_llm_daily_tokens: NonNegativeInt | None = None
    core_llm_egress_allowlist: str = ""
    core_llm_allow_private_endpoint: bool = False
    core_embedding_provider: str = "fake"
    core_embedding_api_url: str | None = None
    core_embedding_api_key: str | None = None
    core_embedding_model: str = "text-embedding-3-small"
    core_embedding_egress_allowlist: str = ""

    # --- géocodage ---
    core_geocoding_provider: str = "ban"
    core_geocoding_url: str | None = None
    core_geocoding_user_agent: str | None = None
    core_geocoding_egress_allowlist: str = "data.geopf.fr"

    # --- stockage objet ---
    s3_endpoint_url: str | None = None
    s3_access_key: str | None = None
    s3_secret_key: str | None = None
    s3_public_endpoint_url: str | None = None
    s3_cdc_bucket_base_uri: str | None = None  # couture de test : lac sur disque local
    s3_appexports_bucket: str = "geostudio-appexports"
    s3_attachments_bucket: str = "geostudio-attachments"
    s3_cdc_bucket: str = "geostudio-cdc"
    s3_compliance_bucket: str = "geostudio-compliance"
    s3_exports_bucket: str = "geostudio-exports"
    s3_mapicons_bucket: str = "geostudio-mapicons"
    s3_raster_bucket: str = "geostudio-raster"
    s3_terrain3d_bucket: str = "geostudio-terrain3d"
    s3_thumbnails_bucket: str = "geostudio-thumbnails"
    s3_tileset3d_bucket: str = "geostudio-tileset3d"
    s3_uploads_bucket: str = "geostudio-uploads"
    titiler_url: str = "http://titiler:8000"
    # REV-451 : clamd (profil compose `antivirus`), `hôte:port` ; vide = aucune analyse.
    core_clamav_address: str = ""

    # --- plafonds : import, export, tuiles, audit, quotas ---
    core_upload_max_bytes: PositiveInt = 512 * _MIB
    core_export_items_max: PositiveInt = 100_000
    core_export_sync_max: PositiveInt = 100_000
    core_export_job_max: PositiveInt | None = None
    core_export_running_timeout_minutes: PositiveInt | None = None
    core_export_trusted_origins: str = ""
    core_export_egress_allowlist: str = ""
    core_audit_retention_days: int = 0
    core_tile_agg_max_zoom: NonNegativeInt = 7
    # GEO-06 : budget (octets) du cache de tuiles MVT en mémoire de processus ; 0 = désactivé.
    core_tile_cache_bytes: NonNegativeInt = 64 * _MIB
    # O06 : budget (octets) du niveau partagé (table Postgres UNLOGGED, entre processus et
    # réplicas) ; 0 = désactivé (cache mémoire seul).
    core_tile_cache_shared_bytes: NonNegativeInt = 256 * _MIB
    core_tile_proxy_cache_bytes: PositiveInt = 64 * _MIB
    core_tile_proxy_concurrency: PositiveInt = 16
    core_quota_max_items_per_tenant: int | None = None
    core_quota_max_collections_per_tenant: int | None = None
    core_quota_max_storage_bytes_per_tenant: int | None = None
    core_quota_max_users_per_tenant: int | None = None
    core_quota_max_active_runs_per_tenant: int | None = None

    # --- raster, terrain, tilesets 3D ---
    core_raster_max_upload_bytes: PositiveInt = 2 * _GIB
    core_raster_conversion_timeout_seconds: PositiveInt = 900
    # E08 : hôtes HTTPS des COG référencés sans copie. Vide = référencement refusé (fermé).
    core_raster_reference_allowlist: str = ""
    core_terrain3d_max_upload_bytes: PositiveInt = 2 * _GIB
    core_terrain3d_conversion_timeout_seconds: PositiveInt = 900
    core_tileset3d_max_entries: PositiveInt = 20000
    core_tileset3d_max_total_bytes: PositiveInt = 20 * _GIB
    core_tileset3d_max_entry_bytes: PositiveInt = 2 * _GIB
    core_tileset3d_max_proxy_read_bytes: PositiveInt = 128 * _MIB

    # --- pipelines, lac, analytique, moissonnage, alertes ---
    core_duckdb_memory_limit: str = "512MB"
    core_duckdb_max_temp_size: str = "5GB"
    core_duckdb_threads: PositiveInt = 4
    core_duckdb_statement_timeout_s: NonNegativeFloat = 30  # 0 = budget épuisé (tests)
    core_analysis_max_features: PositiveInt = 100_000
    core_sql_executor_timeout_s: PositiveFloat = 60
    core_pipeline_checkpoint_dir: str | None = None
    core_pipeline_checkpoint_retention_hours: NonNegativeFloat = 24  # 0 = purge immédiate
    core_pipelines_connect_timeout_s: PositiveInt = 10
    core_pipelines_query_timeout_s: PositiveInt = 60
    core_pipelines_connector_max_rows: PositiveInt = 1_000_000
    core_pipelines_connector_max_pages: PositiveInt = 1000
    core_appexport_max_bytes: PositiveInt = 2 * _GIB  # plafond du zip d'export d'app
    core_pipelines_blob_max_files: PositiveInt = 100
    core_pipelines_blob_max_bytes: PositiveInt = _GIB
    core_pipelines_blob_timeout_s: PositiveInt = 600
    core_pipelines_preview_timeout_s: NonNegativeFloat = 30  # 0 = budget épuisé (tests)
    core_pipelines_run_timeout_s: PositiveFloat = 21600
    core_pipelines_http_call_max_rows: PositiveInt = 10_000
    core_pipelines_http_call_max_total_bytes: PositiveInt = 256 * _MIB
    core_pipelines_http_call_max_response_bytes: PositiveInt = 5 * _MIB
    core_pipelines_egress_allowlist: str = ""
    core_cdc_compaction_recent_days: PositiveInt = 7
    core_cdc_compaction_monthly: bool = False
    core_lake_snapshot_enabled: bool = True
    core_lake_snapshot_min_delta_files: PositiveInt = 20
    core_lake_snapshot_keep: PositiveInt = 2
    core_lake_snapshot_grace_s: PositiveInt = 300
    core_lake_snapshot_max_age_hours: PositiveInt = 24
    core_harvest_egress_allowlist: str = ""
    core_harvest_max_response_bytes: PositiveInt = 10 * _MIB
    core_alerts_egress_allowlist: str = ""
    # REV-437 : communs à toutes les gardes d'egress (app/egress_guard.py).
    core_egress_allowed_ports: str = "80,443"
    core_egress_allowlist: str = ""

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        keep = _KeepEmptySource(settings_cls, env_ignore_empty=False)
        return (init_settings, keep, env_settings, dotenv_settings, file_secret_settings)

    @field_validator("core_job_queue_limits")
    @classmethod
    def _queue_limits(cls, v: str) -> str:
        job_queue_limits(v)  # format refusé au démarrage, pas au premier 503
        return v

    @field_validator(*_TRUE_ONLY, mode="before")
    @classmethod
    def _true_only(cls, v: Any) -> Any:
        return v.lower() == "true" if isinstance(v, str) else v

    @field_validator(*_ONE_OR_TRUE, mode="before")
    @classmethod
    def _one_or_true(cls, v: Any) -> Any:
        return v.lower() in ("1", "true") if isinstance(v, str) else v

    @field_validator(
        "core_public_submit_pow_disabled", "geostudio_allow_destructive_downgrade", mode="before"
    )
    @classmethod
    def _one_only(cls, v: Any) -> Any:
        return (
            v == "1" if isinstance(v, str) else v
        )  # seul « 1 » (désactive la preuve de travail ; autorise le downgrade destructif)

    @field_validator("core_extensions_trusted_origins")
    @classmethod
    def _https_origins(cls, v: str) -> str:
        """Revue T11 : une entrée mal formée ne correspondrait jamais, en silence ; on la refuse.
        Normalisée (casse, `/` final) en liste `https://hôte[:port]` séparée par des virgules."""
        origins = [o.strip().rstrip("/").lower() for o in v.split(",") if o.strip()]
        for origin in origins:
            if not re.fullmatch(r"https://[a-z0-9.-]+(:[0-9]{1,5})?", origin) or origin.endswith(
                ":443"
            ):
                raise ValueError(
                    f"invalid origin {origin!r}: expected https://host[:port], without path "
                    "nor explicit default port :443"
                )
        return ",".join(origins)

    @field_validator("core_external_basemaps_enabled", mode="before")
    @classmethod
    def _not_false(cls, v: Any) -> Any:
        return v.strip().lower() != "false" if isinstance(v, str) else v

    def required(self, name: str) -> str:
        """Valeur obligatoire : `KeyError(NOM)` si absente ou vide, l'exception qu'`os.environ[...]`
        levait à chaque site migré (aucun appelant ne change de contrat)."""
        value = getattr(self, name)
        if value is None or value == "":
            raise KeyError(name.upper())
        return str(value)


def job_queue_limits(raw: str) -> dict[str, int]:
    """Z05 : « file=n,file=n » -> {file: n} ; n entier >= 0 (0 = sans limite)."""
    limits: dict[str, int] = {}
    for pair in filter(None, (p.strip() for p in raw.split(","))):
        name, sep, n = pair.partition("=")
        if not sep or not name.strip() or not n.strip().isdigit():
            raise ValueError(f"CORE_JOB_QUEUE_LIMITS : entrée invalide {pair!r} (attendu file=n)")
        limits[name.strip()] = int(n)
    return limits


@cache
def get_settings() -> Settings:
    """Lecture unique par processus. Les tests invalident le cache (tests/conftest.py)."""
    return Settings()


def reset_settings() -> None:
    get_settings.cache_clear()


def env_names() -> frozenset[str]:
    return frozenset(name.upper() for name in Settings.model_fields)


_EXAMPLE_MARKER = "changezmoi"


def reject_example_values(settings: Settings) -> None:
    """Hors développement, refuse les valeurs d'exemple de `.env.example` (`ChangezMoi…`), vues
    par le cœur à travers DATABASE_URL, CDC_DATABASE_URL et S3_SECRET_KEY. Ne cite jamais la
    valeur, seulement le nom de la variable."""
    if settings.core_env == "development":
        return
    offenders = sorted(
        name.upper()
        for name, value in settings.model_dump().items()
        if isinstance(value, str) and _EXAMPLE_MARKER in value.lower()
    )
    if offenders:
        raise RuntimeError(
            "valeurs d'exemple de .env.example (ChangezMoi…) dans : "
            f"{', '.join(offenders)}. Générer de vrais secrets (scripts/bootstrap-env.sh) "
            "avant de démarrer hors CORE_ENV=development."
        )
