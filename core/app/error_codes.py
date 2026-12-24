# SPDX-License-Identifier: Apache-2.0
"""CORE-03 : catalogue énuméré des codes d'erreur (membre `code` des réponses RFC 7807).

Contrat client : un code ne change jamais quand le texte `detail` est reformulé ou traduit.
Toute modification met à jour tests/fixtures/error_codes.txt et le CHANGELOG. Les valeurs issues
de la migration (2026-12) reprennent le slug que le cœur émettait déjà, y compris quand il est
disgracieux : la normalisation éventuelle est une décision du gel de contrat (v0.6)."""

from enum import StrEnum


class ErrorCode(StrEnum):
    # Génériques (repli par statut HTTP et réponses construites par le cœur lui-même).
    BAD_REQUEST = "bad_request"
    DATABASE_BUSY = "database_busy"
    UNAUTHORIZED = "unauthorized"
    FORBIDDEN = "forbidden"
    NOT_FOUND = "not_found"
    METHOD_NOT_ALLOWED = "method_not_allowed"
    NOT_ACCEPTABLE = "not_acceptable"
    CONFLICT = "conflict"
    GONE = "gone"
    LENGTH_REQUIRED = "length_required"
    PRECONDITION_FAILED = "precondition_failed"
    CONTENT_TOO_LARGE = "content_too_large"
    UNSUPPORTED_MEDIA_TYPE = "unsupported_media_type"
    UNPROCESSABLE_CONTENT = "unprocessable_content"
    PRECONDITION_REQUIRED = "precondition_required"
    TOO_MANY_REQUESTS = "too_many_requests"
    INTERNAL_SERVER_ERROR = "internal_server_error"
    NOT_IMPLEMENTED = "not_implemented"
    BAD_GATEWAY = "bad_gateway"
    SERVICE_UNAVAILABLE = "service_unavailable"
    GATEWAY_TIMEOUT = "gateway_timeout"
    HTTP_ERROR = "http_error"
    VALIDATION_FAILED = "validation_failed"
    QUOTA_EXCEEDED = "quota_exceeded"
    TOO_MANY_CONCURRENT_AGGREGATES = "too_many_concurrent_aggregates"
    RATE_LIMITED = "rate_limited"
    READ_ONLY_MODE = "read_only_mode"
    BODY_TOO_LARGE = "body_too_large"
    TOO_MANY_NOTIFICATION_STREAMS = "too_many_notification_streams"
    TOO_MANY_LIVE_STREAMS = "too_many_live_streams"
    TILE_AGGREGATION_TIMED_OUT = "tile_aggregation_timed_out"
    IF_MATCH_REQUIRED = "if_match_required"
    INVALID_GEO_LIMIT = "invalid_geo_limit"
    INVALID_FIELD_DOMAINS = "invalid_field_domains"
    INVALID_ATTRIBUTE_RULES = "invalid_attribute_rules"
    UNSUPPORTED_TABLE = "unsupported_table"
    TENANT_COLUMN_MISMATCH = "tenant_column_mismatch"
    REFERENCED_BY_OTHER_ITEMS = "referenced_by_other_items"
    ANONYMIZATION_LOCKOUT = "anonymization_lockout"
    INVALID_CONFIG_DOCUMENT = "invalid_config_document"
    EXTENSION_PERMISSION_DENIED = "extension_permission_denied"
    SLUG_ALREADY_TAKEN = "slug_already_taken"
    INVALID_SLUG = "invalid_slug"
    INVALID_WIDGET_CONFIG = "invalid_widget_config"
    INVALID_TILE_COORDS = "invalid_tile_coords"
    UPLOAD_TOO_LARGE = "upload_too_large"
    INGESTION_PARSE_ERROR = "ingestion_parse_error"
    INGESTION_INVALID_REQUEST = "ingestion_invalid_request"
    OWS_EXCEPTION = "ows_exception"
    EXPERIMENTAL_OP_DISABLED = "experimental_op_disabled"
    REMOVED_OP = "removed_op"
    INVALID_PIPELINE_NODE = "invalid_pipeline_node"
    PIPELINE_PREVIEW_FAILED = "pipeline_preview_failed"
    INVALID_COLUMN_NAME = "invalid_column_name"
    INVALID_PIPELINE_PARAMS = "invalid_pipeline_params"
    INVALID_RASTER_REQUEST = "invalid_raster_request"
    INVALID_RASTER_REFERENCE = "invalid_raster_reference"
    ZONAL_STATS_BUSY = "zonal_stats_busy"
    ZONAL_STATS_FAILED = "zonal_stats_failed"
    ROUTING_UNAVAILABLE = "routing_unavailable"
    ANTIVIRUS_UNAVAILABLE = "antivirus_unavailable"  # REV-451 : clamd configuré, injoignable
    ROUTING_FAILED = "routing_failed"
    SECRET_IN_USE = "secret_in_use"
    SECOND_FACTOR_REQUIRED = "second_factor_required"
    INVALID_TRIGGER_CONFIG = "invalid_trigger_config"
    INVALID_XLSFORM = "invalid_xlsform"
    # BEGIN CODES (zone réécrite par le codemod de migration, triée)
    ADMIN_SESSION_REVOKED = "admin_session_revoked"
    ALERT_NOT_FIRING = "alert_not_firing"
    ALERT_RULE_NOT_FOUND = "alert_rule_not_found"
    API_KEY_NOT_FOUND = "api_key_not_found"
    APP_EXPORT_JOB_NOT_FOUND = "app_export_job_not_found"
    APP_NOT_FOUND = "app_not_found"
    ARCGIS_LAYER_NOT_FOUND = "arcgis_layer_not_found"
    ARCGIS_SERVICE_UNAVAILABLE = "arcgis_service_unavailable"
    ATTACHMENTFIELDS_KEY_S_COLLIDE_WITH_AN_EXISTING_COLUMN = (
        "attachmentfields_key_s_collide_with_an_existing_column"
    )
    ATTACHMENT_ALREADY_REGISTERED = "attachment_already_registered"
    ATTACHMENT_FILE_NOT_FOUND = "attachment_file_not_found"
    ATTACHMENT_NOT_FOUND = "attachment_not_found"
    ATTACHMENT_TOO_LARGE = "attachment_too_large"
    AT_MOST_FILES = "at_most_files"
    AT_MOST_IDS = "at_most_ids"
    AT_MOST_SAVED_QUERIES = "at_most_saved_queries"
    AUTHENTICATION_REQUIRED = "authentication_required"
    A_BUILT_IN_ROLE_CANNOT_BE_DELETED = "a_built_in_role_cannot_be_deleted"
    A_BUILT_IN_ROLE_CANNOT_BE_EDITED = "a_built_in_role_cannot_be_edited"
    A_DELETION_CANNOT_BE_RESTORED = "a_deletion_cannot_be_restored"
    A_PURGE_IS_ALREADY_IN_PROGRESS = "a_purge_is_already_in_progress"
    A_RELATION_WITH_THIS_NAME_ALREADY_EXISTS = "a_relation_with_this_name_already_exists"
    A_ROLE_HOLDING_ADMIN_COLLECTIONS_MANAGE_IS_NEVER_GEO_LIMITED_ADM = (
        "a_role_holding_admin_collections_manage_is_never_geo_limited_adm"
    )
    A_SAVED_QUERY_HAS_THIS_NAME = "a_saved_query_has_this_name"
    BACKING_TABLE_NOT_FOUND = "backing_table_not_found"
    BASEMAP_NOT_FOUND = "basemap_not_found"
    BBOX_AND_INTERSECTS_ARE_MUTUALLY_EXCLUSIVE = "bbox_and_intersects_are_mutually_exclusive"
    BBOX_MUST_BE_MINX_MINY_MAXX_MAXY = "bbox_must_be_minx_miny_maxx_maxy"
    BOOKMARK_NOT_FOUND = "bookmark_not_found"
    BRAND_NOT_FOUND = "brand_not_found"
    BUCKET_SPLIT_BINS_ARE_NOT_SUPPORTED_FOR_ARCGIS_SOURCED_DATASETS = (
        "bucket_split_bins_are_not_supported_for_arcgis_sourced_datasets"
    )
    CANNOT_DISABLE_YOUR_OWN_ACCOUNT = "cannot_disable_your_own_account"
    CANNOT_GRANT_PRIVILEGES_YOU_DO_NOT_HOLD = "cannot_grant_privileges_you_do_not_hold"
    CANNOT_HAVE_BOTH_AND_A_SECONDARY_INPUT_EDGE = "cannot_have_both_and_a_secondary_input_edge"
    CANNOT_LEAVE_THE_TENANT_WITHOUT_AN_ADMIN = "cannot_leave_the_tenant_without_an_admin"
    CANNOT_READ_ENTRY = "cannot_read_entry"
    CANNOT_VIEW_ANOTHER_ACTOR_S_TASKS = "cannot_view_another_actor_s_tasks"
    CASCADE_BLOCKED_BY_RELATION_SOME_RELATED_RECORDS_ARE_NOT_DELETAB = (
        "cascade_blocked_by_relation_some_related_records_are_not_deletab"
    )
    CASCADE_BLOCKED_BY_RELATION_SOME_RELATED_RECORDS_ARE_NOT_UPDATAB = (
        "cascade_blocked_by_relation_some_related_records_are_not_updatab"
    )
    CHAQUE_ADRESSE_DOIT_FAIRE_3_200_CARACT_RES = "chaque_adresse_doit_faire_3_200_caract_res"
    COLLECTION_HAS_NO_CONSTRAINT_BATCH_RULE = "collection_has_no_constraint_batch_rule"
    COLLECTION_HAS_NO_GEOMETRY_COLUMN = "collection_has_no_geometry_column"
    COLLECTION_IS_NOT_EDITABLE = "collection_is_not_editable"
    COLLECTION_IS_NOT_WRITABLE = "collection_is_not_writable"
    COLLECTION_IS_USED_BY_RELATION_S_REMOVE_THEM_FIRST = (
        "collection_is_used_by_relation_s_remove_them_first"
    )
    COLLECTION_NOT_FOUND = "collection_not_found"
    CONFIG_KIND_CANNOT_CHANGE_ON_UPDATE_ITEM_IS_GOT = (
        "config_kind_cannot_change_on_update_item_is_got"
    )
    CONFIG_NOT_FOUND = "config_not_found"
    CONFIG_OR_VERSION_NOT_FOUND = "config_or_version_not_found"
    CONFIRMATION_REFUS_E = "confirmation_refus_e"
    CONFIRMATION_SLUG_MISMATCH = "confirmation_slug_mismatch"
    CONFIRMATION_USERNAME_DOES_NOT_MATCH = "confirmation_username_does_not_match"
    CONNECTOR_DOES_NOT_SUPPORT_COPY_MODE = "connector_does_not_support_copy_mode"
    CORE_GEOCODING_URL_EST_REQUIS_AVEC_LE_FOURNISSEUR_NOMINATIM = (
        "core_geocoding_url_est_requis_avec_le_fournisseur_nominatim"
    )
    CORE_TABLE_CANNOT_BE_REGISTERED = "core_table_cannot_be_registered"
    CRON_EXPRESSION_HAS_NO_FUTURE_OCCURRENCE = "cron_expression_has_no_future_occurrence"
    CRON_MUST_HAVE_EXACTLY_5_FIELDS = "cron_must_have_exactly_5_fields"
    CROSS_TENANT_PURGE_NOT_SUPPORTED = "cross_tenant_purge_not_supported"
    DATASET_NOT_FOUND = "dataset_not_found"
    DATA_VIEW_SENSITIVE_OR_ADMIN_COLLECTIONS_MANAGE_REQUIRED_FOR_SEN = (
        "data_view_sensitive_or_admin_collections_manage_required_for_sen"
    )
    DATETIME_MUST_BE_AN_RFC_3339_INSTANT_OR_INTERVAL = (
        "datetime_must_be_an_rfc_3339_instant_or_interval"
    )
    DELETE_RESTRICTED_BY_RELATION_RELATED_RECORDS_EXIST = (
        "delete_restricted_by_relation_related_records_exist"
    )
    DELIVERY_NOT_FOUND = "delivery_not_found"
    DOES_NOT_ACCEPT_A_SECONDARY_INPUT_EDGE = "does_not_accept_a_secondary_input_edge"
    ENTITYID_ATLAS_REQUIRE_AN_APP_WITH_PRINTLAYOUT_ATLAS = (
        "entityid_atlas_require_an_app_with_printlayout_atlas"
    )
    ENTITYID_ATLAS_REQUIRE_FORMAT_PDF = "entityid_atlas_require_format_pdf"
    ENTRY_NOT_FOUND = "entry_not_found"
    ENTRY_TOO_LARGE = "entry_too_large"
    ETL_CAPABILITY_DISABLED_ON_THIS_INSTANCE = "etl_capability_disabled_on_this_instance"
    EXPORT_CAPABILITY_DISABLED_ON_THIS_INSTANCE = "export_capability_disabled_on_this_instance"
    EXPORT_JOB_ALREADY_FINISHED = "export_job_already_finished"
    EXPORT_JOB_NOT_FOUND = "export_job_not_found"
    EXPORT_TOKEN_IS_READ_ONLY = "export_token_is_read_only"
    EXTENSION_ALREADY_REGISTERED = "extension_already_registered"
    EXTENSION_DE_FICHIER_NON_AUTORIS_E = "extension_de_fichier_non_autoris_e"
    EXTENSION_INTEGRITY_REQUIRED = "extension_integrity_required"
    EXTENSION_NOT_FOUND = "extension_not_found"
    EXTENSION_TRUSTED_ORIGIN_NOT_ALLOWED = "extension_trusted_origin_not_allowed"
    FEATURE_CONFLICTS_WITH_AN_EXISTING_ROW = "feature_conflicts_with_an_existing_row"
    FEATURE_NOT_FOUND = "feature_not_found"
    FICHIER_TROP_VOLUMINEUX_MO = "fichier_trop_volumineux_mo"
    FICHIER_TROP_VOLUMINEUX_OCTETS = "fichier_trop_volumineux_octets"
    FIELDKEYS_MUST_MATCH_THE_FILES_ONE_TO_ONE = "fieldkeys_must_match_the_files_one_to_one"
    FILES_TOO_LARGE_25_MB_TOTAL = "files_too_large_25_mb_total"
    FILE_DE_JOBS_INDISPONIBLE_R_ESSAYEZ = "file_de_jobs_indisponible_r_essayez"
    FILE_INFECTED = "file_infected"  # REV-451 : refusé par l'antivirus
    FILE_MUST_BE_AN_IMAGE = "file_must_be_an_image"
    FILE_TOO_LARGE = "file_too_large"
    FILE_TRIGGER_NOT_FOUND = "file_trigger_not_found"
    FORMAT_MUST_BE_PNG_PDF_OR_SVG = "format_must_be_png_pdf_or_svg"
    FOURNISSEUR_DE_G_OCODAGE_INCONNU_ATTENDU_BAN_OU_NOMINATIM = (
        "fournisseur_de_g_ocodage_inconnu_attendu_ban_ou_nominatim"
    )
    FUSEAU_HORAIRE_INCONNU = "fuseau_horaire_inconnu"
    GARDE_D_EGRESS_LLM_CIBLE_BLOQU_E = "garde_d_egress_llm_cible_bloqu_e"
    GEOCODE_JOB_NOT_FINISHED = "geocode_job_not_finished"
    GEOCODE_RESULT_NOT_FOUND = "geocode_result_not_found"
    GEO_LIMITS_REQUIRE_A_GEOMETRY_COLUMN_ON_POSTGIS = (
        "geo_limits_require_a_geometry_column_on_postgis"
    )
    GEO_LIMIT_NOT_FOUND = "geo_limit_not_found"
    GEO_LIMIT_STRADDLING = "geo_limit_straddling"
    GEO_LIMIT_UNSUPPORTED = "geo_limit_unsupported"
    GROUP_NOT_FOUND = "group_not_found"
    GROUP_OR_USER_NOT_FOUND = "group_or_user_not_found"
    G_OCODAGE_D_SACTIV_SUR_CETTE_INSTANCE = "g_ocodage_d_sactiv_sur_cette_instance"
    G_OM_TRIES_H_T_ROG_NES_EN_SORTIE_FILTRER_PAR_TYPE_AVANT_D_CRIRE = (
        "g_om_tries_h_t_rog_nes_en_sortie_filtrer_par_type_avant_d_crire"
    )
    HARVEST_SOURCE_ALREADY_EXISTS = "harvest_source_already_exists"
    HARVEST_SOURCE_IS_ALREADY_RUNNING = "harvest_source_is_already_running"
    HARVEST_SOURCE_NOT_FOUND = "harvest_source_not_found"
    HEIGHT_FIELD_MUST_BE_NUMERIC = "height_field_must_be_numeric"
    ICON_FILE_NOT_FOUND = "icon_file_not_found"
    ICON_NOT_FOUND = "icon_not_found"
    ICON_TOO_LARGE_LIMITE_OCTETS = "icon_too_large_limite_octets"
    IDEMPOTENCY_KEY_REUSED = "idempotency_key_reused"
    IDEMPOTENT_OPERATION_IN_PROGRESS = "idempotent_operation_in_progress"
    IDEMPOTENT_OPERATION_UNAVAILABLE = "idempotent_operation_unavailable"
    IDENTITY_PROVIDER_UNREACHABLE = "identity_provider_unreachable"
    INVALID = "invalid"
    INVALID_ADMIN_SESSION = "invalid_admin_session"
    INVALID_API_KEY = "invalid_api_key"
    INVALID_BBOX = "invalid_bbox"
    INVALID_CRON_EXPRESSION = "invalid_cron_expression"
    INVALID_EXPORT_TOKEN = "invalid_export_token"
    INVALID_IDEMPOTENCY_KEY = "invalid_idempotency_key"
    INVALID_IF_MATCH_VERSION = "invalid_if_match_version"
    INVALID_LAUNCH_TOKEN = "invalid_launch_token"
    INVALID_OR_EXPIRED_SHARE_LINK = "invalid_or_expired_share_link"
    INVALID_PAGINATION_TOKEN = "invalid_pagination_token"
    INVALID_STATUS = "invalid_status"
    INVALID_TOKEN = "invalid_token"
    INVALID_UPLOAD_KEY = "invalid_upload_key"
    ITEM_KIND_IS_NOT_EXPORTABLE_APP_DASHBOARD_ONLY = (
        "item_kind_is_not_exportable_app_dashboard_only"
    )
    ITEM_NOT_FOUND = "item_not_found"
    JETON_MCP_INVALIDE = "jeton_mcp_invalide"
    JOB_ALREADY_FINISHED_CANNOT_BE_CANCELLED = "job_already_finished_cannot_be_cancelled"
    JOB_DE_G_OCODAGE_INTROUVABLE = "job_de_g_ocodage_introuvable"
    JOB_IS_CANNOT_BE_CANCELLED = "job_is_cannot_be_cancelled"
    JOB_FAILED = "job_failed"
    JOB_NOT_FOUND = "job_not_found"
    JOB_RESULT_NOT_READY = "job_result_not_ready"
    JOB_QUEUE_FULL = "job_queue_full"
    LA_VERSION_N_EST_PLUS_VALIDE_ET_NE_PEUT_PAS_TRE_RESTAUR_E = (
        "la_version_n_est_plus_valide_et_ne_peut_pas_tre_restaur_e"
    )
    LE_COPILOTE_A_MIS_TROP_DE_TEMPS_R_PONDRE = "le_copilote_a_mis_trop_de_temps_r_pondre"
    LE_FOURNISSEUR_LLM_A_R_PONDU_UNE_ERREUR_HTTP = "le_fournisseur_llm_a_r_pondu_une_erreur_http"
    LE_FOURNISSEUR_LLM_EST_INJOIGNABLE = "le_fournisseur_llm_est_injoignable"
    LE_FOURNISSEUR_LLM_LIMITE_LE_D_BIT_429_R_ESSAYEZ_PLUS_TARD = (
        "le_fournisseur_llm_limite_le_d_bit_429_r_essayez_plus_tard"
    )
    LE_FOURNISSEUR_LLM_N_A_PAS_R_PONDU_TEMPS = "le_fournisseur_llm_n_a_pas_r_pondu_temps"
    LE_FOURNISSEUR_LLM_N_EST_PAS_CONFIGUR = "le_fournisseur_llm_n_est_pas_configur"
    LE_JETON_MCP_NE_CORRESPOND_PAS_L_UTILISATEUR_AUTHENTIFI = (
        "le_jeton_mcp_ne_correspond_pas_l_utilisateur_authentifi"
    )
    LE_SECRET_DOIT_TRE_DE_TYPE = "le_secret_doit_tre_de_type"
    LE_SERVICE_DE_G_OCODAGE_EST_INDISPONIBLE = "le_service_de_g_ocodage_est_indisponible"
    LE_WRITER_N_A_PAS_D_ENTR_E = "le_writer_n_a_pas_d_entr_e"
    MAPPING_ALREADY_EXISTS = "mapping_already_exists"
    MAPPING_NOT_FOUND = "mapping_not_found"
    MCP_LOOPBACK_FAILED = "mcp_loopback_failed"
    MEMBER_NOT_FOUND = "member_not_found"
    MISSING_BEARER_TOKEN = "missing_bearer_token"
    MODE_MUST_BE_ONE_OF = "mode_must_be_one_of"
    MODIFICATION_IMPOSSIBLE_PLUS_PERSONNE_NE_POURRAIT_G_RER_LES_UTIL = (
        "modification_impossible_plus_personne_ne_pourrait_g_rer_les_util"
    )
    MUST_BE_BETWEEN_1_AND_CHARACTERS = "must_be_between_1_and_characters"
    NODE_HAS_MORE_THAN_ONE_INCOMING_EDGE_LINEAR_JOIN_TOPOLOGY_ONLY_S = (
        "node_has_more_than_one_incoming_edge_linear_join_topology_only_s"
    )
    NODE_HAS_MORE_THAN_ONE_SECONDARY_INCOMING_EDGE = (
        "node_has_more_than_one_secondary_incoming_edge"
    )
    NODE_HAS_NO_INCOMING_EDGE = "node_has_no_incoming_edge"
    NODE_IS_A_READER_AND_CANNOT_HAVE_AN_INCOMING_EDGE = (
        "node_is_a_reader_and_cannot_have_an_incoming_edge"
    )
    NODE_IS_A_WRITER_AND_ACCEPTS_NO_SECONDARY_INPUT = (
        "node_is_a_writer_and_accepts_no_secondary_input"
    )
    NODE_IS_A_WRITER_AND_CANNOT_HAVE_AN_OUTGOING_EDGE = (
        "node_is_a_writer_and_cannot_have_an_outgoing_edge"
    )
    NOTIFICATION_NOT_FOUND = "notification_not_found"
    NOT_ALLOWED = "not_allowed"
    NOT_ALLOWED_TO_MODIFY_THIS_ITEM = "not_allowed_to_modify_this_item"
    NOT_ALLOWED_TO_SHARE_THIS_ITEM = "not_allowed_to_share_this_item"
    NOT_ALLOWED_WITH_AN_API_KEY = "not_allowed_with_an_api_key"
    NO_ADMIN_SESSION = "no_admin_session"
    NO_PIPELINE_STORED_FOR_THIS_ITEM = "no_pipeline_stored_for_this_item"
    NO_THUMBNAIL = "no_thumbnail"
    OBJET_INTROUVABLE = "objet_introuvable"
    ONE_TO_ONE_RELATION_PARENT_ALREADY_LINKED = "one_to_one_relation_parent_already_linked"
    OP_NON_AUTORIS_E_DANS_LE_SIDECAR = "op_non_autoris_e_dans_le_sidecar"
    OUTIL_D_CRITURE_NON_AUTORIS = "outil_d_criture_non_autoris"
    OUTSIDE_GEO_LIMIT_GEOMETRY_IS_OUTSIDE_YOUR_GEOGRAPHIC_LIMIT = (
        "outside_geo_limit_geometry_is_outside_your_geographic_limit"
    )
    PARTNUMBER_MUST_BE_BETWEEN_1_AND_10000 = "partnumber_must_be_between_1_and_10000"
    PAYLOAD_TOO_LARGE = "payload_too_large"
    PIPELINE_GRAPH_MUST_BE_ACYCLIC = "pipeline_graph_must_be_acyclic"
    PIPELINE_NOT_FOUND = "pipeline_not_found"
    PLAFOND_DE_WEBHOOKS_PAR_TENANT_ATTEINT = "plafond_de_webhooks_par_tenant_atteint"
    PLANIFICATION_TROP_FR_QUENTE_INTERVALLE_MINIMAL_MINUTES_LE_BALAY = (
        "planification_trop_fr_quente_intervalle_minimal_minutes_le_balay"
    )
    POINT_OUTSIDE_THE_RASTER = "point_outside_the_raster"
    PRECONDITION_FAILED_THE_FEATURE_CHANGED_SINCE_IT_WAS_READ = (
        "precondition_failed_the_feature_changed_since_it_was_read"
    )
    PRIVILEGES_NOT_HELD = "privileges_not_held"
    PRIVILEGE_REQUIRED = "privilege_required"
    PROOF_OF_WORK_MISSING_INVALID_OR_EXPIRED = "proof_of_work_missing_invalid_or_expired"
    PURGE_COULD_NOT_BE_QUEUED = "purge_could_not_be_queued"
    PURGE_STILL_IN_PROGRESS_OR_UNKNOWN = "purge_still_in_progress_or_unknown"
    QUALITY_REPORT_NOT_FOUND = "quality_report_not_found"
    QUERY_TIMED_OUT_NARROW_THE_FILTER = "query_timed_out_narrow_the_filter"
    QUOTA_QUOTIDIEN_DE_JETONS_LLM_ATTEINT_POUR_CETTE_ORGANISATION = (
        "quota_quotidien_de_jetons_llm_atteint_pour_cette_organisation"
    )
    RASTER_NOT_FOUND = "raster_not_found"
    RASTER_SERVICE_ERROR = "raster_service_error"
    RASTER_SERVICE_UNAVAILABLE = "raster_service_unavailable"
    RASTER_TILE_SERVICE_BUSY = "raster_tile_service_busy"
    RASTER_TILE_SERVICE_ERROR = "raster_tile_service_error"
    RASTER_TILE_SERVICE_UNAVAILABLE = "raster_tile_service_unavailable"
    READ_ONLY_API_KEY = "read_only_api_key"
    RECORD_NOT_FOUND = "record_not_found"
    RELATION_CASCADE_TOO_DEEP = "relation_cascade_too_deep"
    RELATION_NOT_FOUND = "relation_not_found"
    REPORT_SCHEDULE_NOT_FOUND = "report_schedule_not_found"
    REPRISE_REJEU_REFUS_LE_WRITER_A_UN_EFFET_EXTERNE_NON_IDEMPOTENT_ = (
        "reprise_rejeu_refus_le_writer_a_un_effet_externe_non_idempotent_"
    )
    REQUIRES_A_PRIMARY_INPUT_EDGE = "requires_a_primary_input_edge"
    REQUIRES_EITHER_OR_A_SECONDARY_INPUT_EDGE = "requires_either_or_a_secondary_input_edge"
    ROLE_NOT_FOUND = "role_not_found"
    RUN_IS_CANNOT_BE_CANCELLED = "run_is_cannot_be_cancelled"
    RUN_IS_ONLY_A_FAILED_RUN_CAN_BE_RETRIED = "run_is_only_a_failed_run_can_be_retried"
    RUN_NOT_FOUND = "run_not_found"
    R_PONSE_DU_FOURNISSEUR_LLM_ILLISIBLE = "r_ponse_du_fournisseur_llm_illisible"
    SAVED_QUERY_NOT_FOUND = "saved_query_not_found"
    SECRET_INTROUVABLE = "secret_introuvable"
    SECRET_IS_NOT_USABLE_BY_THE_CURRENT_USER = "secret_is_not_usable_by_the_current_user"
    RETIRED_SECRET_KIND = "retired_secret_kind"
    SECRET_KIND_CANNOT_CHANGE = "secret_kind_cannot_change"
    SECRET_NOT_FOUND = "secret_not_found"
    SENSITIVEFIELDS_MUST_BE_REAL_NON_RESERVED_COLUMN_S = (
        "sensitivefields_must_be_real_non_reserved_column_s"
    )
    SENSITIVEFIELDS_WOULD_HIDE_RELATION_KEY_S_REMOVE_IT_FIRST = (
        "sensitivefields_would_hide_relation_key_s_remove_it_first"
    )
    SHARE_ACCESS_REQUIRED = "share_access_required"
    SHARE_ACCESS_REQUIRED_TO_PUBLISH = "share_access_required_to_publish"
    SHARE_LINKS_UNAVAILABLE_CORE_SHARE_LINK_TOKEN_SECRET_IS_NOT_CONF = (
        "share_links_unavailable_core_share_link_token_secret_is_not_conf"
    )
    SHARE_LINK_NOT_FOUND = "share_link_not_found"
    SINCE_MUST_NOT_BE_AFTER_UNTIL = "since_must_not_be_after_until"
    SITEMAP_SLICE_NOT_FOUND = "sitemap_slice_not_found"
    SITE_NOT_FOUND = "site_not_found"
    STALE_VERSION_THE_CONFIG_IS_NOW_AT_VERSION = "stale_version_the_config_is_now_at_version"
    STALE_VERSION_THE_ITEM_IS_NOW_AT = "stale_version_the_item_is_now_at"
    STAT_SUM_AVG_REQUIRES_A_NUMERIC_FIELD_OF_THE_COLLECTION = (
        "stat_sum_avg_requires_a_numeric_field_of_the_collection"
    )
    SUBMISSION_ALREADY_MODERATED = "submission_already_moderated"
    SUBMISSION_LINK_EXPIRED_OR_REVOKED = "submission_link_expired_or_revoked"
    SUBMISSION_LINK_NOT_FOUND = "submission_link_not_found"
    SUBMISSION_NOT_FOUND = "submission_not_found"
    SUBMISSION_QUOTA_EXHAUSTED = "submission_quota_exhausted"
    TABLE_ALREADY_REGISTERED = "table_already_registered"
    TABLE_ID_ALREADY_REGISTERED_BY_ANOTHER_TENANT = "table_id_already_registered_by_another_tenant"
    TABLE_NOT_FOUND_IN_SCHEMA_PUBLIC = "table_not_found_in_schema_public"
    TARGET_APP_NOT_READABLE = "target_app_not_readable"
    TEMPORALEND_MUST_NOT_PRECEDE_TEMPORALSTART = "temporalend_must_not_precede_temporalstart"
    TERRAIN3D_CONFIGS_CAN_ONLY_BE_CREATED_BY_THE_CONVERSION_TASK = (
        "terrain3d_configs_can_only_be_created_by_the_conversion_task"
    )
    TERRAIN_NOT_FOUND = "terrain_not_found"
    TERRAIN_TILE_SERVICE_BUSY = "terrain_tile_service_busy"
    TERRAIN_TILE_SERVICE_ERROR = "terrain_tile_service_error"
    TERRAIN_TILE_SERVICE_UNAVAILABLE = "terrain_tile_service_unavailable"
    THIS_ACCOUNT_HAS_BEEN_ERASED = "this_account_has_been_erased"
    THIS_ACCOUNT_IS_DISABLED = "this_account_is_disabled"
    THIS_COLLECTION_DOES_NOT_ACCEPT_ATTACHMENTS = "this_collection_does_not_accept_attachments"
    THUMBNAIL_TOO_LARGE = "thumbnail_too_large"
    TILESET3D_CONFIGS_CAN_ONLY_BE_CREATED_BY_THE_FINALIZE_TASK = (
        "tileset3d_configs_can_only_be_created_by_the_finalize_task"
    )
    TILESET_NOT_FOUND = "tileset_not_found"
    TILE_NOT_FOUND = "tile_not_found"
    TOKEN_NOT_FOUND = "token_not_found"
    TOO_MANY_ENTITIES_MATCHED_REFINE_YOUR_FILTERS = "too_many_entities_matched_refine_your_filters"
    TOO_MANY_POLYGONS_MAX = "too_many_polygons_max"
    TOO_MANY_RELATED_RECORDS_TO_CASCADE = "too_many_related_records_to_cascade"
    TOO_MANY_SUBMISSIONS_FOR_THIS_FORM_RETRY_LATER = (
        "too_many_submissions_for_this_form_retry_later"
    )
    TOO_MANY_SUBMISSIONS_RETRY_LATER = "too_many_submissions_retry_later"
    TROP_DE_LOTS_DE_G_OCODAGE_EN_COURS_R_ESSAYEZ_PLUS_TARD = (
        "trop_de_lots_de_g_ocodage_en_cours_r_essayez_plus_tard"
    )
    TROP_DE_REQU_TES_DE_ROUTAGE_R_ESSAYEZ_DANS_UNE_MINUTE = (
        "trop_de_requ_tes_de_routage_r_essayez_dans_une_minute"
    )
    TYPE_DE_CONTENU_INVALIDE = "type_de_contenu_invalide"
    TYPE_DE_FICHIER_NON_AUTORIS = "type_de_fichier_non_autoris"
    TYPE_DE_G_OM_TRIE_IND_TERMIN_LE_FLUX_NE_PRODUIT_AUCUNE_G_OM_TRIE = (
        "type_de_g_om_trie_ind_termin_le_flux_ne_produit_aucune_g_om_trie"
    )
    UNE_CL_D_API_EST_REQUISE_AVEC_UNE_URL = "une_cl_d_api_est_requise_avec_une_url"
    UNE_EX_CUTION_DE_CE_PIPELINE_EST_D_J_EN_COURS_OU_EN_FILE_D_ATTEN = (
        "une_ex_cution_de_ce_pipeline_est_d_j_en_cours_ou_en_file_d_atten"
    )
    UNKNOWN_ATTACHMENT_FIELD = "unknown_attachment_field"
    UNKNOWN_CATALOG = "unknown_catalog"
    UNKNOWN_OP = "unknown_op"
    UNKNOWN_PREFERENCE_VALUE = "unknown_preference_value"
    UNKNOWN_PRIVILEGES = "unknown_privileges"
    UNKNOWN_TILE_MATRIX_SET = "unknown_tile_matrix_set"
    UNKNOWN_TIMEZONE = "unknown_timezone"
    UNSUPPORTED_CONTENT_TYPE = "unsupported_content_type"
    UNSUPPORTED_PARAMETER_S = "unsupported_parameter_s"
    UNSUPPORTED_SCHEMA_VERSION = "unsupported_schema_version"
    UN_LOT_DE_G_OCODAGE_EST_D_J_EN_COURS_R_ESSAYEZ = (
        "un_lot_de_g_ocodage_est_d_j_en_cours_r_essayez"
    )
    UN_R_LE_PORTE_D_J_CE_NOM = "un_r_le_porte_d_j_ce_nom"
    UN_SECRET_PORTE_D_J_CE_NOM = "un_secret_porte_d_j_ce_nom"
    UPDATE_RESTRICTED_BY_RELATION_CHANGING_WOULD_ORPHAN_RELATED_RECO = (
        "update_restricted_by_relation_changing_would_orphan_related_reco"
    )
    UPLOAD_KEY_ALREADY_USED = "upload_key_already_used"
    URL_DU_FOURNISSEUR_REFUS_E = "url_du_fournisseur_refus_e"
    URL_REFUS_E = "url_refus_e"
    USER_ALREADY_ERASED = "user_already_erased"
    USER_NOT_FOUND = "user_not_found"
    USER_NOT_FOUND_IN_THIS_TENANT = "user_not_found_in_this_tenant"
    UTILISATEUR_S_ONT_ENCORE_CE_R_LE_R_AFFECTEZ_LES_AVANT_DE_LE_SUPP = (
        "utilisateur_s_ont_encore_ce_r_le_r_affectez_les_avant_de_le_supp"
    )
    VERSION_NOT_FOUND = "version_not_found"
    WEBHOOK_DISABLED_RE_ENABLE_IT_PATCH_ENABLED_TRUE_FIRST = (
        "webhook_disabled_re_enable_it_patch_enabled_true_first"
    )
    WEBHOOK_NOT_FOUND = "webhook_not_found"
    WEBHOOK_SECRET_UNCHANGED = "webhook_secret_unchanged"
    WEBHOOK_TOKEN_NOT_FOUND = "webhook_token_not_found"
    WRITE_ACCESS_REQUIRED = "write_access_required"
    # END CODES
