--
-- PostgreSQL database dump
--

-- Dumped from database version 16.16 (Debian 16.16-1.pgdg12+1)
-- Dumped by pg_dump version 16.16 (Debian 16.16-1.pgdg12+1)

--
-- Name: public; Type: SCHEMA; Schema: -; Owner: -
--

--
-- Name: SCHEMA public; Type: COMMENT; Schema: -; Owner: -
--

--
-- Name: audit_log_guard(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.audit_log_guard() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
  IF current_setting('app.audit_maintenance', true) = 'on' THEN
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
  END IF;
  IF TG_OP = 'UPDATE' AND OLD.hash IS NULL AND NEW.hash IS NOT NULL
     AND (to_jsonb(NEW) - 'hash' - 'prev_hash' - 'chain_seq')
       = (to_jsonb(OLD) - 'hash' - 'prev_hash' - 'chain_seq') THEN
    RETURN NEW;
  END IF;
  RAISE EXCEPTION 'audit_log is append-only' USING ERRCODE = 'insufficient_privilege';
END;
$$;

--
-- Name: alert_evaluations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alert_evaluations (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    alert_rule_item_id character varying NOT NULL,
    value double precision,
    state character varying NOT NULL,
    transitioned boolean DEFAULT false NOT NULL,
    error character varying,
    created_at timestamp without time zone NOT NULL,
    notify_status character varying,
    notify_error character varying,
    notify_channels json
);

--
-- Name: api_keys; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.api_keys (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    created_by character varying NOT NULL,
    name character varying NOT NULL,
    key_prefix character varying NOT NULL,
    key_hash character varying NOT NULL,
    expires_at timestamp without time zone NOT NULL,
    revoked_at timestamp without time zone,
    last_used_at timestamp without time zone,
    created_at timestamp without time zone NOT NULL,
    scopes json,
    read_only boolean DEFAULT false NOT NULL
);

--
-- Name: app_export_jobs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.app_export_jobs (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    item_id character varying NOT NULL,
    user_id character varying NOT NULL,
    mode character varying NOT NULL,
    status character varying DEFAULT 'pending'::character varying NOT NULL,
    error character varying,
    result_key character varying,
    started_at timestamp without time zone,
    finished_at timestamp without time zone,
    created_at timestamp without time zone NOT NULL,
    byte_size integer
);

--
-- Name: attachments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.attachments (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    collection_id character varying NOT NULL,
    fid character varying NOT NULL,
    field_key character varying NOT NULL,
    filename character varying NOT NULL,
    content_type character varying NOT NULL,
    byte_size integer NOT NULL,
    s3_key character varying NOT NULL,
    created_by character varying NOT NULL,
    created_at timestamp without time zone NOT NULL
);

--
-- Name: audit_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.audit_log (
    id integer NOT NULL,
    tenant_id character varying NOT NULL,
    actor_id character varying,
    actor_kind character varying NOT NULL,
    action character varying NOT NULL,
    object_type character varying NOT NULL,
    object_id character varying NOT NULL,
    payload json NOT NULL,
    created_at timestamp without time zone NOT NULL,
    chain_seq integer,
    prev_hash character varying,
    hash character varying
);

--
-- Name: audit_log_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.audit_log_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: audit_log_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.audit_log_id_seq OWNED BY public.audit_log.id;

--
-- Name: collect_client_ops; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.collect_client_ops (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    collection_id character varying NOT NULL,
    actor_id character varying NOT NULL,
    client_op_id character varying NOT NULL,
    kind character varying NOT NULL,
    result json,
    created_at timestamp without time zone NOT NULL
);

--
-- Name: collection_export_jobs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.collection_export_jobs (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    collection_id character varying NOT NULL,
    requested_by character varying NOT NULL,
    format character varying NOT NULL,
    query json,
    status character varying DEFAULT 'pending'::character varying NOT NULL,
    masked boolean NOT NULL,
    result_key character varying,
    filename character varying,
    error character varying,
    created_at timestamp without time zone NOT NULL,
    started_at timestamp without time zone,
    finished_at timestamp without time zone,
    expires_at timestamp without time zone NOT NULL
);

--
-- Name: collection_geo_limits; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.collection_geo_limits (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    collection_id character varying NOT NULL,
    target_type character varying NOT NULL,
    target_id character varying NOT NULL,
    geometry json NOT NULL,
    created_by character varying NOT NULL,
    created_at timestamp without time zone NOT NULL,
    updated_at timestamp without time zone NOT NULL
);

--
-- Name: collection_relations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.collection_relations (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    name character varying NOT NULL,
    cardinality character varying NOT NULL,
    parent_collection_id character varying NOT NULL,
    child_collection_id character varying NOT NULL,
    parent_key character varying NOT NULL,
    child_key character varying NOT NULL,
    link_collection_id character varying,
    link_parent_key character varying,
    link_child_key character varying,
    on_delete character varying DEFAULT 'restrict'::character varying NOT NULL,
    created_by character varying,
    created_at timestamp without time zone NOT NULL
);

--
-- Name: collection_shares; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.collection_shares (
    collection_id character varying NOT NULL,
    group_id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    role character varying NOT NULL,
    expires_at timestamp without time zone,
    CONSTRAINT ck_collection_shares_role CHECK ((role IN ('viewer', 'editor', 'manager')))
);

--
-- Name: collections; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.collections (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    owner_id character varying NOT NULL,
    table_name character varying NOT NULL,
    title character varying NOT NULL,
    description character varying DEFAULT ''::character varying NOT NULL,
    pk_column character varying NOT NULL,
    geometry_column character varying,
    geometry_type character varying,
    srid integer,
    is_public boolean DEFAULT false NOT NULL,
    editable boolean DEFAULT true NOT NULL,
    created_at timestamp without time zone NOT NULL,
    updated_at timestamp without time zone NOT NULL,
    feature_count integer,
    embedding public.vector(1536),
    attachment_fields json DEFAULT '[]'::json NOT NULL,
    license character varying DEFAULT ''::character varying NOT NULL,
    license_uri character varying DEFAULT ''::character varying NOT NULL,
    producer character varying DEFAULT ''::character varying NOT NULL,
    contact character varying DEFAULT ''::character varying NOT NULL,
    update_frequency character varying DEFAULT ''::character varying NOT NULL,
    lineage character varying DEFAULT ''::character varying NOT NULL,
    language character varying DEFAULT 'fr'::character varying NOT NULL,
    version character varying DEFAULT ''::character varying NOT NULL,
    temporal_start date,
    temporal_end date,
    sensitive_fields json DEFAULT '[]'::json NOT NULL,
    field_domains json DEFAULT '{}'::json NOT NULL,
    subtypes json DEFAULT '{}'::json NOT NULL,
    attribute_rules json DEFAULT '[]'::json NOT NULL,
    ows_enabled boolean DEFAULT false NOT NULL,
    keywords json DEFAULT '[]'::json NOT NULL,
    inspire_theme character varying DEFAULT ''::character varying NOT NULL,
    geometry_required boolean DEFAULT false NOT NULL
);

--
-- Name: config_revisions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_revisions (
    id integer NOT NULL,
    config_id character varying NOT NULL,
    version integer NOT NULL,
    data json NOT NULL,
    created_at timestamp without time zone NOT NULL,
    tenant_id character varying NOT NULL
);

--
-- Name: config_revisions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.config_revisions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: config_revisions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.config_revisions_id_seq OWNED BY public.config_revisions.id;

--
-- Name: configs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.configs (
    id character varying NOT NULL,
    kind character varying NOT NULL,
    item_id character varying NOT NULL,
    current_version integer NOT NULL,
    created_at timestamp without time zone NOT NULL,
    updated_at timestamp without time zone NOT NULL,
    tenant_id character varying NOT NULL
);

--
-- Name: connector_secrets; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.connector_secrets (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    name character varying NOT NULL,
    kind character varying NOT NULL,
    ciphertext bytea NOT NULL,
    nonce bytea NOT NULL,
    created_by character varying NOT NULL,
    created_at timestamp without time zone NOT NULL,
    updated_at timestamp without time zone NOT NULL
);

--
-- Name: entity_history; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.entity_history (
    id integer NOT NULL,
    tenant_id character varying NOT NULL,
    collection_id character varying NOT NULL,
    fid character varying NOT NULL,
    op character varying NOT NULL,
    before json,
    after json,
    actor_id character varying,
    created_at timestamp without time zone NOT NULL
);

--
-- Name: entity_history_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.entity_history_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

--
-- Name: entity_history_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.entity_history_id_seq OWNED BY public.entity_history.id;

--
-- Name: export_jobs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.export_jobs (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    item_id character varying NOT NULL,
    user_id character varying NOT NULL,
    format character varying NOT NULL,
    status character varying DEFAULT 'pending'::character varying NOT NULL,
    error character varying,
    result_key character varying,
    started_at timestamp without time zone,
    finished_at timestamp without time zone,
    created_at timestamp without time zone NOT NULL,
    page_id character varying,
    ctx character varying,
    byte_size integer,
    scope character varying
);

--
-- Name: extensions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.extensions (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    owner_id character varying NOT NULL,
    tag character varying NOT NULL,
    label character varying NOT NULL,
    module_url character varying NOT NULL,
    props json NOT NULL,
    events json,
    actions json,
    default_size json NOT NULL,
    permissions json NOT NULL,
    enabled boolean DEFAULT true NOT NULL,
    created_at timestamp without time zone NOT NULL,
    sdk_version integer DEFAULT 1 NOT NULL,
    integrity character varying,
    connect_hosts json DEFAULT '[]'::json NOT NULL,
    img_hosts json DEFAULT '[]'::json NOT NULL
);

--
-- Name: file_trigger_seen; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.file_trigger_seen (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    trigger_id character varying NOT NULL,
    object_key character varying NOT NULL,
    etag character varying NOT NULL,
    run_id character varying,
    created_at timestamp without time zone NOT NULL
);

--
-- Name: file_triggers; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.file_triggers (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    pipeline_item_id character varying NOT NULL,
    secret_name character varying NOT NULL,
    prefix character varying NOT NULL,
    enabled boolean DEFAULT true NOT NULL,
    created_by character varying NOT NULL,
    created_at timestamp without time zone NOT NULL,
    last_error character varying
);

--
-- Name: geocode_jobs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.geocode_jobs (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    created_by character varying NOT NULL,
    status character varying DEFAULT 'pending'::character varying NOT NULL,
    addresses json NOT NULL,
    results json NOT NULL,
    error character varying,
    created_at timestamp without time zone NOT NULL,
    updated_at timestamp without time zone NOT NULL
);

--
-- Name: group_claim_mappings; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.group_claim_mappings (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    group_id character varying NOT NULL,
    claim_value character varying NOT NULL,
    created_by character varying NOT NULL,
    created_at timestamp without time zone NOT NULL
);

--
-- Name: group_members; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.group_members (
    group_id character varying NOT NULL,
    user_id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    origin character varying DEFAULT 'manual'::character varying NOT NULL
);

--
-- Name: groups; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.groups (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    name character varying NOT NULL,
    created_at timestamp without time zone NOT NULL,
    created_by character varying NOT NULL
);

--
-- Name: harvest_records; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.harvest_records (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    source_id character varying NOT NULL,
    external_id character varying NOT NULL,
    item_id character varying,
    collection_id character varying,
    content_hash character varying,
    harvested_at timestamp without time zone NOT NULL,
    is_stale boolean DEFAULT false NOT NULL,
    external_url character varying,
    tiles_url character varying,
    layer_kind character varying
);

--
-- Name: harvest_sources; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.harvest_sources (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    owner_id character varying NOT NULL,
    type character varying NOT NULL,
    url character varying NOT NULL,
    mode character varying DEFAULT 'reference'::character varying NOT NULL,
    enabled boolean DEFAULT true NOT NULL,
    interval_minutes integer,
    last_run_at timestamp without time zone,
    last_status character varying,
    last_error character varying,
    created_at timestamp without time zone NOT NULL,
    updated_at timestamp without time zone NOT NULL,
    consecutive_failures integer DEFAULT 0 NOT NULL
);

--
-- Name: ingestion_jobs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ingestion_jobs (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    created_by character varying NOT NULL,
    status character varying DEFAULT 'pending'::character varying NOT NULL,
    source_key character varying NOT NULL,
    filename character varying NOT NULL,
    collection_title character varying NOT NULL,
    lat_field character varying,
    lon_field character varying,
    error_message character varying,
    collection_id character varying,
    item_id character varying,
    created_at timestamp without time zone NOT NULL,
    updated_at timestamp without time zone NOT NULL,
    layer_name character varying,
    wkt_field character varying,
    geometry_mode character varying,
    target_collection_id character varying,
    report json
);

--
-- Name: item_shares; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.item_shares (
    item_id character varying NOT NULL,
    group_id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    role character varying NOT NULL,
    expires_at timestamp without time zone,
    CONSTRAINT ck_item_shares_role CHECK ((role IN ('viewer', 'editor', 'manager')))
);

--
-- Name: items; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.items (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    owner_id character varying NOT NULL,
    resource_type character varying NOT NULL,
    title character varying NOT NULL,
    abstract character varying DEFAULT ''::character varying NOT NULL,
    keywords json NOT NULL,
    thumbnail_key character varying,
    is_published boolean DEFAULT false NOT NULL,
    created_at timestamp without time zone NOT NULL,
    updated_at timestamp without time zone NOT NULL,
    is_public boolean DEFAULT false NOT NULL,
    embedding public.vector(1536),
    slug character varying,
    license character varying DEFAULT ''::character varying NOT NULL,
    language character varying DEFAULT 'fr'::character varying NOT NULL,
    bbox_min_x double precision,
    bbox_min_y double precision,
    bbox_max_x double precision,
    bbox_max_y double precision,
    content_status character varying DEFAULT 'none'::character varying NOT NULL,
    categories json DEFAULT '[]'::json NOT NULL
);

--
-- Name: llm_usage; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.llm_usage (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    user_id character varying,
    surface character varying(32) NOT NULL,
    model character varying(128) DEFAULT ''::character varying NOT NULL,
    prompt_tokens bigint DEFAULT '0'::bigint NOT NULL,
    completion_tokens bigint DEFAULT '0'::bigint NOT NULL,
    created_at timestamp without time zone NOT NULL
);

--
-- Name: map_icons; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.map_icons (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    title character varying NOT NULL,
    category character varying NOT NULL,
    s3_key character varying NOT NULL,
    content_type character varying NOT NULL,
    created_by character varying NOT NULL,
    created_at timestamp without time zone NOT NULL
);

--
-- Name: notification_preferences; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.notification_preferences (
    user_id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    value character varying DEFAULT 'all'::character varying NOT NULL,
    updated_at timestamp without time zone NOT NULL
);

--
-- Name: notifications; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.notifications (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    recipient_user_id character varying NOT NULL,
    kind character varying NOT NULL,
    status character varying NOT NULL,
    item_id character varying,
    item_resource_type character varying,
    item_title character varying NOT NULL,
    error_message character varying,
    created_at timestamp without time zone NOT NULL,
    read_at timestamp without time zone
);

--
-- Name: outbound_webhooks; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.outbound_webhooks (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    url character varying NOT NULL,
    event_types json NOT NULL,
    secret_name character varying NOT NULL,
    enabled boolean DEFAULT true NOT NULL,
    consecutive_failures integer DEFAULT 0 NOT NULL,
    disabled_reason character varying,
    created_by character varying NOT NULL,
    created_at timestamp without time zone NOT NULL
);

--
-- Name: outbox; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.outbox (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    webhook_id character varying NOT NULL,
    event_type character varying NOT NULL,
    payload json NOT NULL,
    status character varying NOT NULL,
    attempts integer DEFAULT 0 NOT NULL,
    next_attempt_at timestamp without time zone NOT NULL,
    last_error character varying,
    created_at timestamp without time zone NOT NULL,
    delivered_at timestamp without time zone
);

--
-- Name: pipeline_reader_state; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pipeline_reader_state (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    pipeline_item_id character varying NOT NULL,
    node_id character varying NOT NULL,
    cursor_value character varying NOT NULL,
    updated_at timestamp without time zone NOT NULL
);

--
-- Name: pipeline_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pipeline_runs (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    pipeline_item_id character varying NOT NULL,
    status character varying DEFAULT 'queued'::character varying NOT NULL,
    started_at timestamp without time zone,
    finished_at timestamp without time zone,
    error character varying,
    node_stats json DEFAULT '{}'::json NOT NULL,
    created_at timestamp without time zone NOT NULL,
    params json,
    attempt integer DEFAULT 1 NOT NULL,
    next_retry_at timestamp without time zone,
    resume_of character varying,
    resumable boolean DEFAULT false NOT NULL,
    heartbeat_at timestamp without time zone,
    idempotency_key character varying(128),
    failed_node_id text
);

--
-- Name: pipeline_webhook_tokens; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pipeline_webhook_tokens (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    pipeline_item_id character varying NOT NULL,
    token_hash character varying NOT NULL,
    created_by character varying NOT NULL,
    created_at timestamp without time zone NOT NULL,
    last_used_at timestamp without time zone
);

--
-- Name: purge_receipts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.purge_receipts (
    id character varying NOT NULL,
    tenant_slug character varying NOT NULL,
    requested_by_user_id character varying NOT NULL,
    requested_at timestamp without time zone NOT NULL,
    completed_at timestamp without time zone,
    counts json NOT NULL,
    status character varying DEFAULT 'done'::character varying NOT NULL,
    error character varying,
    purged_tenant_id character varying
);

--
-- Name: quality_reports; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.quality_reports (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    collection_id character varying NOT NULL,
    requested_by character varying NOT NULL,
    status character varying DEFAULT 'pending'::character varying NOT NULL,
    masked boolean NOT NULL,
    checked integer DEFAULT 0 NOT NULL,
    summary json,
    violations json,
    error character varying,
    created_at timestamp without time zone NOT NULL,
    started_at timestamp without time zone,
    finished_at timestamp without time zone
);

--
-- Name: raster_assets; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.raster_assets (
    item_id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    source_key character varying NOT NULL,
    srid integer NOT NULL,
    bounds json NOT NULL,
    width integer NOT NULL,
    height integer NOT NULL,
    dtype character varying NOT NULL,
    nodata double precision,
    bands json NOT NULL,
    size_bytes bigint NOT NULL,
    limit_collection_id character varying,
    created_at timestamp without time zone NOT NULL
);

--
-- Name: raster_jobs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.raster_jobs (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    created_by character varying NOT NULL,
    status character varying DEFAULT 'uploaded'::character varying NOT NULL,
    source_key character varying NOT NULL,
    converted_key character varying,
    filename character varying NOT NULL,
    title character varying NOT NULL,
    limit_collection_id character varying,
    error_message character varying,
    item_id character varying,
    created_at timestamp without time zone NOT NULL,
    updated_at timestamp without time zone NOT NULL
);

--
-- Name: rate_limit_counters; Type: TABLE; Schema: public; Owner: -
--

CREATE UNLOGGED TABLE public.rate_limit_counters (
    key_hash character varying(64) NOT NULL,
    grp character varying NOT NULL,
    window_start bigint NOT NULL,
    hits integer NOT NULL
);

--
-- Name: report_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.report_runs (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    report_item_id character varying NOT NULL,
    export_job_id character varying,
    notified_at timestamp without time zone,
    created_at timestamp without time zone NOT NULL
);

--
-- Name: roles; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.roles (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    name character varying NOT NULL,
    slug character varying NOT NULL,
    is_built_in boolean DEFAULT false NOT NULL,
    privileges json NOT NULL,
    created_at timestamp without time zone NOT NULL,
    updated_at timestamp without time zone NOT NULL
);

--
-- Name: saved_queries; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.saved_queries (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    owner_id character varying NOT NULL,
    name character varying NOT NULL,
    sql text NOT NULL,
    created_at timestamp without time zone NOT NULL,
    updated_at timestamp without time zone NOT NULL
);

--
-- Name: share_link; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.share_link (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    item_id character varying NOT NULL,
    created_by character varying NOT NULL,
    expires_at timestamp without time zone NOT NULL,
    revoked_at timestamp without time zone,
    created_at timestamp without time zone NOT NULL
);

--
-- Name: submission_files; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.submission_files (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    submission_id character varying NOT NULL,
    field_key character varying NOT NULL,
    attachment json,
    attachment_key character varying
);

--
-- Name: submission_tokens; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.submission_tokens (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    collection_id character varying NOT NULL,
    created_by character varying NOT NULL,
    name character varying NOT NULL,
    token_prefix character varying NOT NULL,
    token_hash character varying NOT NULL,
    expires_at timestamp without time zone NOT NULL,
    max_submissions integer NOT NULL,
    submission_count integer DEFAULT 0 NOT NULL,
    revoked_at timestamp without time zone,
    created_at timestamp without time zone NOT NULL
);

--
-- Name: submissions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.submissions (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    collection_id character varying NOT NULL,
    token_id character varying NOT NULL,
    status character varying NOT NULL,
    payload json NOT NULL,
    attachment json,
    attachment_key character varying,
    created_at timestamp without time zone NOT NULL,
    moderated_by character varying,
    moderated_at timestamp without time zone,
    reject_reason character varying,
    feature_id character varying,
    client_op_id character varying
);

--
-- Name: tenant_basemaps; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tenant_basemaps (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    label character varying NOT NULL,
    style character varying NOT NULL,
    created_by character varying NOT NULL,
    created_at timestamp without time zone NOT NULL
);

--
-- Name: tenant_limits; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tenant_limits (
    tenant_id character varying NOT NULL,
    max_items bigint,
    max_collections bigint,
    max_storage_bytes bigint,
    max_users bigint,
    max_active_runs bigint
);

--
-- Name: tenant_llm_settings; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tenant_llm_settings (
    tenant_id character varying NOT NULL,
    model character varying(128),
    api_url character varying(512),
    key_ciphertext bytea,
    key_nonce bytea,
    daily_token_limit bigint,
    updated_at timestamp without time zone NOT NULL
);

--
-- Name: tenants; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tenants (
    id character varying NOT NULL,
    slug character varying NOT NULL,
    name character varying NOT NULL,
    created_at timestamp without time zone NOT NULL
);

--
-- Name: terrain3d_jobs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.terrain3d_jobs (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    created_by character varying NOT NULL,
    status character varying DEFAULT 'uploaded'::character varying NOT NULL,
    source_key character varying NOT NULL,
    converted_key character varying,
    filename character varying NOT NULL,
    title character varying NOT NULL,
    error_message character varying,
    item_id character varying,
    created_at timestamp without time zone NOT NULL,
    updated_at timestamp without time zone NOT NULL
);

--
-- Name: tileset3d_jobs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tileset3d_jobs (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    created_by character varying NOT NULL,
    status character varying DEFAULT 'pending'::character varying NOT NULL,
    source_key character varying NOT NULL,
    upload_id character varying NOT NULL,
    filename character varying NOT NULL,
    title character varying NOT NULL,
    error_message character varying,
    item_id character varying,
    created_at timestamp without time zone NOT NULL,
    updated_at timestamp without time zone NOT NULL
);

--
-- Name: users; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.users (
    id character varying NOT NULL,
    tenant_id character varying NOT NULL,
    oidc_sub character varying NOT NULL,
    username character varying NOT NULL,
    email character varying,
    first_name character varying DEFAULT ''::character varying NOT NULL,
    last_name character varying DEFAULT ''::character varying NOT NULL,
    created_at timestamp without time zone NOT NULL,
    updated_at timestamp without time zone NOT NULL,
    is_admin boolean DEFAULT false NOT NULL,
    role_id character varying NOT NULL,
    erased_at timestamp without time zone,
    locale character varying(8),
    timezone character varying(64)
);

--
-- Name: audit_log id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_log ALTER COLUMN id SET DEFAULT nextval('public.audit_log_id_seq'::regclass);

--
-- Name: config_revisions id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_revisions ALTER COLUMN id SET DEFAULT nextval('public.config_revisions_id_seq'::regclass);

--
-- Name: entity_history id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entity_history ALTER COLUMN id SET DEFAULT nextval('public.entity_history_id_seq'::regclass);

--
-- Name: alert_evaluations alert_evaluations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alert_evaluations
    ADD CONSTRAINT alert_evaluations_pkey PRIMARY KEY (id);

--
-- Name: api_keys api_keys_key_prefix_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.api_keys
    ADD CONSTRAINT api_keys_key_prefix_key UNIQUE (key_prefix);

--
-- Name: api_keys api_keys_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.api_keys
    ADD CONSTRAINT api_keys_pkey PRIMARY KEY (id);

--
-- Name: app_export_jobs app_export_jobs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.app_export_jobs
    ADD CONSTRAINT app_export_jobs_pkey PRIMARY KEY (id);

--
-- Name: attachments attachments_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.attachments
    ADD CONSTRAINT attachments_pkey PRIMARY KEY (id);

--
-- Name: audit_log audit_log_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_log
    ADD CONSTRAINT audit_log_pkey PRIMARY KEY (id);

--
-- Name: collect_client_ops collect_client_ops_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collect_client_ops
    ADD CONSTRAINT collect_client_ops_pkey PRIMARY KEY (id);

--
-- Name: collection_export_jobs collection_export_jobs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collection_export_jobs
    ADD CONSTRAINT collection_export_jobs_pkey PRIMARY KEY (id);

--
-- Name: collection_geo_limits collection_geo_limits_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collection_geo_limits
    ADD CONSTRAINT collection_geo_limits_pkey PRIMARY KEY (id);

--
-- Name: collection_relations collection_relations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collection_relations
    ADD CONSTRAINT collection_relations_pkey PRIMARY KEY (id);

--
-- Name: collection_shares collection_shares_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collection_shares
    ADD CONSTRAINT collection_shares_pkey PRIMARY KEY (collection_id, group_id);

--
-- Name: collections collections_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collections
    ADD CONSTRAINT collections_pkey PRIMARY KEY (id);

--
-- Name: config_revisions config_revisions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_revisions
    ADD CONSTRAINT config_revisions_pkey PRIMARY KEY (id);

--
-- Name: configs configs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.configs
    ADD CONSTRAINT configs_pkey PRIMARY KEY (id);

--
-- Name: connector_secrets connector_secrets_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.connector_secrets
    ADD CONSTRAINT connector_secrets_pkey PRIMARY KEY (id);

--
-- Name: entity_history entity_history_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entity_history
    ADD CONSTRAINT entity_history_pkey PRIMARY KEY (id);

--
-- Name: export_jobs export_jobs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.export_jobs
    ADD CONSTRAINT export_jobs_pkey PRIMARY KEY (id);

--
-- Name: extensions extensions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.extensions
    ADD CONSTRAINT extensions_pkey PRIMARY KEY (id, tenant_id);

--
-- Name: file_trigger_seen file_trigger_seen_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.file_trigger_seen
    ADD CONSTRAINT file_trigger_seen_pkey PRIMARY KEY (id);

--
-- Name: file_triggers file_triggers_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.file_triggers
    ADD CONSTRAINT file_triggers_pkey PRIMARY KEY (id);

--
-- Name: geocode_jobs geocode_jobs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.geocode_jobs
    ADD CONSTRAINT geocode_jobs_pkey PRIMARY KEY (id);

--
-- Name: group_claim_mappings group_claim_mappings_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.group_claim_mappings
    ADD CONSTRAINT group_claim_mappings_pkey PRIMARY KEY (id);

--
-- Name: group_members group_members_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.group_members
    ADD CONSTRAINT group_members_pkey PRIMARY KEY (group_id, user_id);

--
-- Name: groups groups_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.groups
    ADD CONSTRAINT groups_pkey PRIMARY KEY (id);

--
-- Name: harvest_records harvest_records_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.harvest_records
    ADD CONSTRAINT harvest_records_pkey PRIMARY KEY (id);

--
-- Name: harvest_sources harvest_sources_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.harvest_sources
    ADD CONSTRAINT harvest_sources_pkey PRIMARY KEY (id);

--
-- Name: ingestion_jobs ingestion_jobs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ingestion_jobs
    ADD CONSTRAINT ingestion_jobs_pkey PRIMARY KEY (id);

--
-- Name: item_shares item_shares_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.item_shares
    ADD CONSTRAINT item_shares_pkey PRIMARY KEY (item_id, group_id);

--
-- Name: items items_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.items
    ADD CONSTRAINT items_pkey PRIMARY KEY (id);

--
-- Name: llm_usage llm_usage_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.llm_usage
    ADD CONSTRAINT llm_usage_pkey PRIMARY KEY (id);

--
-- Name: map_icons map_icons_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.map_icons
    ADD CONSTRAINT map_icons_pkey PRIMARY KEY (id);

--
-- Name: notification_preferences notification_preferences_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification_preferences
    ADD CONSTRAINT notification_preferences_pkey PRIMARY KEY (user_id);

--
-- Name: notifications notifications_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT notifications_pkey PRIMARY KEY (id);

--
-- Name: outbound_webhooks outbound_webhooks_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.outbound_webhooks
    ADD CONSTRAINT outbound_webhooks_pkey PRIMARY KEY (id);

--
-- Name: outbox outbox_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.outbox
    ADD CONSTRAINT outbox_pkey PRIMARY KEY (id);

--
-- Name: pipeline_reader_state pipeline_reader_state_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pipeline_reader_state
    ADD CONSTRAINT pipeline_reader_state_pkey PRIMARY KEY (id);

--
-- Name: pipeline_runs pipeline_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pipeline_runs
    ADD CONSTRAINT pipeline_runs_pkey PRIMARY KEY (id);

--
-- Name: pipeline_webhook_tokens pipeline_webhook_tokens_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pipeline_webhook_tokens
    ADD CONSTRAINT pipeline_webhook_tokens_pkey PRIMARY KEY (id);

--
-- Name: pipeline_webhook_tokens pipeline_webhook_tokens_token_hash_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pipeline_webhook_tokens
    ADD CONSTRAINT pipeline_webhook_tokens_token_hash_key UNIQUE (token_hash);

--
-- Name: purge_receipts purge_receipts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.purge_receipts
    ADD CONSTRAINT purge_receipts_pkey PRIMARY KEY (id);

--
-- Name: quality_reports quality_reports_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.quality_reports
    ADD CONSTRAINT quality_reports_pkey PRIMARY KEY (id);

--
-- Name: raster_assets raster_assets_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.raster_assets
    ADD CONSTRAINT raster_assets_pkey PRIMARY KEY (item_id);

--
-- Name: raster_jobs raster_jobs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.raster_jobs
    ADD CONSTRAINT raster_jobs_pkey PRIMARY KEY (id);

--
-- Name: rate_limit_counters rate_limit_counters_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.rate_limit_counters
    ADD CONSTRAINT rate_limit_counters_pkey PRIMARY KEY (key_hash, grp, window_start);

--
-- Name: report_runs report_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.report_runs
    ADD CONSTRAINT report_runs_pkey PRIMARY KEY (id);

--
-- Name: roles roles_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.roles
    ADD CONSTRAINT roles_pkey PRIMARY KEY (id);

--
-- Name: saved_queries saved_queries_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.saved_queries
    ADD CONSTRAINT saved_queries_pkey PRIMARY KEY (id);

--
-- Name: share_link share_link_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.share_link
    ADD CONSTRAINT share_link_pkey PRIMARY KEY (id);

--
-- Name: submission_files submission_files_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.submission_files
    ADD CONSTRAINT submission_files_pkey PRIMARY KEY (id);

--
-- Name: submission_tokens submission_tokens_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.submission_tokens
    ADD CONSTRAINT submission_tokens_pkey PRIMARY KEY (id);

--
-- Name: submission_tokens submission_tokens_token_prefix_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.submission_tokens
    ADD CONSTRAINT submission_tokens_token_prefix_key UNIQUE (token_prefix);

--
-- Name: submissions submissions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.submissions
    ADD CONSTRAINT submissions_pkey PRIMARY KEY (id);

--
-- Name: tenant_basemaps tenant_basemaps_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tenant_basemaps
    ADD CONSTRAINT tenant_basemaps_pkey PRIMARY KEY (id);

--
-- Name: tenant_limits tenant_limits_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tenant_limits
    ADD CONSTRAINT tenant_limits_pkey PRIMARY KEY (tenant_id);

--
-- Name: tenant_llm_settings tenant_llm_settings_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tenant_llm_settings
    ADD CONSTRAINT tenant_llm_settings_pkey PRIMARY KEY (tenant_id);

--
-- Name: tenants tenants_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tenants
    ADD CONSTRAINT tenants_pkey PRIMARY KEY (id);

--
-- Name: tenants tenants_slug_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tenants
    ADD CONSTRAINT tenants_slug_key UNIQUE (slug);

--
-- Name: terrain3d_jobs terrain3d_jobs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.terrain3d_jobs
    ADD CONSTRAINT terrain3d_jobs_pkey PRIMARY KEY (id);

--
-- Name: tileset3d_jobs tileset3d_jobs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tileset3d_jobs
    ADD CONSTRAINT tileset3d_jobs_pkey PRIMARY KEY (id);

--
-- Name: collect_client_ops uq_collect_client_ops_op; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collect_client_ops
    ADD CONSTRAINT uq_collect_client_ops_op UNIQUE (tenant_id, collection_id, actor_id, kind, client_op_id);

--
-- Name: collection_relations uq_collection_relations_name; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collection_relations
    ADD CONSTRAINT uq_collection_relations_name UNIQUE (parent_collection_id, name);

--
-- Name: collections uq_collections_tenant_table; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collections
    ADD CONSTRAINT uq_collections_tenant_table UNIQUE (tenant_id, table_name);

--
-- Name: connector_secrets uq_connector_secrets_tenant_name; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.connector_secrets
    ADD CONSTRAINT uq_connector_secrets_tenant_name UNIQUE (tenant_id, name);

--
-- Name: file_trigger_seen uq_fts; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.file_trigger_seen
    ADD CONSTRAINT uq_fts UNIQUE (trigger_id, object_key, etag);

--
-- Name: group_claim_mappings uq_gcm; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.group_claim_mappings
    ADD CONSTRAINT uq_gcm UNIQUE (tenant_id, claim_value, group_id);

--
-- Name: collection_geo_limits uq_geo_limit_target; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collection_geo_limits
    ADD CONSTRAINT uq_geo_limit_target UNIQUE (collection_id, target_type, target_id);

--
-- Name: pipeline_reader_state uq_pipeline_reader_state_node; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pipeline_reader_state
    ADD CONSTRAINT uq_pipeline_reader_state_node UNIQUE (pipeline_item_id, node_id);

--
-- Name: roles uq_roles_tenant_slug; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.roles
    ADD CONSTRAINT uq_roles_tenant_slug UNIQUE (tenant_id, slug);

--
-- Name: saved_queries uq_saved_query_name; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.saved_queries
    ADD CONSTRAINT uq_saved_query_name UNIQUE (tenant_id, owner_id, name);

--
-- Name: users uq_users_tenant_oidc_sub; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT uq_users_tenant_oidc_sub UNIQUE (tenant_id, oidc_sub);

--
-- Name: users users_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);

--
-- Name: ix_alert_evaluations_rule; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_alert_evaluations_rule ON public.alert_evaluations USING btree (alert_rule_item_id, tenant_id, created_at);

--
-- Name: ix_api_keys_tenant_created_by; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_api_keys_tenant_created_by ON public.api_keys USING btree (tenant_id, created_by);

--
-- Name: ix_app_export_jobs_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_app_export_jobs_tenant_id ON public.app_export_jobs USING btree (tenant_id, id);

--
-- Name: ix_attachments_entity; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_attachments_entity ON public.attachments USING btree (tenant_id, collection_id, fid, field_key);

--
-- Name: ix_audit_log_tenant_actor_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_audit_log_tenant_actor_created ON public.audit_log USING btree (tenant_id, actor_id, created_at);

--
-- Name: ix_audit_log_tenant_chain; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_audit_log_tenant_chain ON public.audit_log USING btree (tenant_id, chain_seq);

--
-- Name: ix_audit_log_tenant_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_audit_log_tenant_created ON public.audit_log USING btree (tenant_id, created_at);

--
-- Name: ix_audit_log_unsealed; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_audit_log_unsealed ON public.audit_log USING btree (tenant_id, id) WHERE (hash IS NULL);

--
-- Name: ix_collect_client_ops_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_collect_client_ops_created_at ON public.collect_client_ops USING btree (created_at);

--
-- Name: ix_collection_export_jobs_expires_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_collection_export_jobs_expires_at ON public.collection_export_jobs USING btree (expires_at);

--
-- Name: ix_collection_export_jobs_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_collection_export_jobs_status ON public.collection_export_jobs USING btree (status);

--
-- Name: ix_collection_export_jobs_tenant_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_collection_export_jobs_tenant_status ON public.collection_export_jobs USING btree (tenant_id, status);

--
-- Name: ix_collection_relations_child; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_collection_relations_child ON public.collection_relations USING btree (child_collection_id);

--
-- Name: ix_collection_relations_link; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_collection_relations_link ON public.collection_relations USING btree (link_collection_id);

--
-- Name: ix_collection_relations_parent; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_collection_relations_parent ON public.collection_relations USING btree (parent_collection_id);

--
-- Name: ix_collection_relations_tenant; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_collection_relations_tenant ON public.collection_relations USING btree (tenant_id);

--
-- Name: ix_collections_embedding; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_collections_embedding ON public.collections USING hnsw (embedding public.vector_cosine_ops);

--
-- Name: ix_collections_trgm; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_collections_trgm ON public.collections USING gin (((((title)::text || ' '::text) || (description)::text)) public.gin_trgm_ops);

--
-- Name: ix_config_revisions_config_version; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_config_revisions_config_version ON public.config_revisions USING btree (config_id, version);

--
-- Name: ix_configs_item_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_configs_item_id ON public.configs USING btree (item_id);

--
-- Name: ix_configs_kind_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_configs_kind_tenant_id ON public.configs USING btree (kind, tenant_id);

--
-- Name: ix_entity_history_entity; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_entity_history_entity ON public.entity_history USING btree (collection_id, fid, id);

--
-- Name: ix_entity_history_tenant_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_entity_history_tenant_at ON public.entity_history USING btree (tenant_id, collection_id, created_at);

--
-- Name: ix_export_jobs_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_export_jobs_tenant_id ON public.export_jobs USING btree (tenant_id, id);

--
-- Name: ix_file_triggers_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_file_triggers_tenant_id ON public.file_triggers USING btree (tenant_id);

--
-- Name: ix_geo_limits_tenant_collection; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_geo_limits_tenant_collection ON public.collection_geo_limits USING btree (tenant_id, collection_id);

--
-- Name: ix_geocode_jobs_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_geocode_jobs_tenant_id ON public.geocode_jobs USING btree (tenant_id);

--
-- Name: ix_group_members_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_group_members_user_id ON public.group_members USING btree (user_id);

--
-- Name: ix_items_embedding; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_items_embedding ON public.items USING hnsw (embedding public.vector_cosine_ops);

--
-- Name: ix_items_trgm; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_items_trgm ON public.items USING gin (((((title)::text || ' '::text) || (abstract)::text)) public.gin_trgm_ops);

--
-- Name: ix_llm_usage_tenant_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_llm_usage_tenant_created ON public.llm_usage USING btree (tenant_id, created_at);

--
-- Name: ix_map_icons_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_map_icons_tenant_id ON public.map_icons USING btree (tenant_id);

--
-- Name: ix_notifications_recipient_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_notifications_recipient_created ON public.notifications USING btree (tenant_id, recipient_user_id, created_at);

--
-- Name: ix_notifications_recipient_unread; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_notifications_recipient_unread ON public.notifications USING btree (tenant_id, recipient_user_id, read_at);

--
-- Name: ix_outbound_webhooks_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_outbound_webhooks_tenant_id ON public.outbound_webhooks USING btree (tenant_id);

--
-- Name: ix_outbox_due; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_outbox_due ON public.outbox USING btree (status, next_attempt_at);

--
-- Name: ix_outbox_webhook_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_outbox_webhook_id ON public.outbox USING btree (webhook_id);

--
-- Name: ix_pipeline_runs_pipeline; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_pipeline_runs_pipeline ON public.pipeline_runs USING btree (pipeline_item_id, tenant_id, created_at);

--
-- Name: ix_pipeline_webhook_tokens_pipeline; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_pipeline_webhook_tokens_pipeline ON public.pipeline_webhook_tokens USING btree (tenant_id, pipeline_item_id);

--
-- Name: ix_quality_reports_collection; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_quality_reports_collection ON public.quality_reports USING btree (tenant_id, collection_id, created_at);

--
-- Name: ix_quality_reports_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_quality_reports_status ON public.quality_reports USING btree (status);

--
-- Name: ix_raster_assets_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_raster_assets_tenant_id ON public.raster_assets USING btree (tenant_id);

--
-- Name: ix_raster_jobs_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_raster_jobs_tenant_id ON public.raster_jobs USING btree (tenant_id, id);

--
-- Name: ix_report_runs_report; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_report_runs_report ON public.report_runs USING btree (report_item_id, tenant_id, created_at);

--
-- Name: ix_report_runs_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_report_runs_tenant_id ON public.report_runs USING btree (tenant_id, id);

--
-- Name: ix_saved_queries_owner_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_saved_queries_owner_id ON public.saved_queries USING btree (owner_id);

--
-- Name: ix_saved_queries_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_saved_queries_tenant_id ON public.saved_queries USING btree (tenant_id);

--
-- Name: ix_share_link_tenant_item; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_share_link_tenant_item ON public.share_link USING btree (tenant_id, item_id);

--
-- Name: ix_submission_files_attachment_key; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_submission_files_attachment_key ON public.submission_files USING btree (attachment_key);

--
-- Name: ix_submission_files_submission; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_submission_files_submission ON public.submission_files USING btree (submission_id);

--
-- Name: ix_submission_tokens_collection; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_submission_tokens_collection ON public.submission_tokens USING btree (tenant_id, collection_id);

--
-- Name: ix_submissions_attachment_key; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_submissions_attachment_key ON public.submissions USING btree (attachment_key);

--
-- Name: ix_submissions_queue; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_submissions_queue ON public.submissions USING btree (tenant_id, collection_id, status, created_at);

--
-- Name: ix_tenant_basemaps_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_tenant_basemaps_tenant_id ON public.tenant_basemaps USING btree (tenant_id);

--
-- Name: ix_terrain3d_jobs_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_terrain3d_jobs_tenant_id ON public.terrain3d_jobs USING btree (tenant_id, id);

--
-- Name: ix_tileset3d_jobs_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_tileset3d_jobs_tenant_id ON public.tileset3d_jobs USING btree (tenant_id, id);

--
-- Name: uq_attachments_tenant_s3_key; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_attachments_tenant_s3_key ON public.attachments USING btree (tenant_id, s3_key);

--
-- Name: uq_harvest_records_tenant_source_external; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_harvest_records_tenant_source_external ON public.harvest_records USING btree (tenant_id, source_id, external_id);

--
-- Name: uq_harvest_sources_tenant_type_url; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_harvest_sources_tenant_type_url ON public.harvest_sources USING btree (tenant_id, type, url);

--
-- Name: uq_items_tenant_slug; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_items_tenant_slug ON public.items USING btree (tenant_id, slug) WHERE (slug IS NOT NULL);

--
-- Name: uq_submissions_token_client_op; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_submissions_token_client_op ON public.submissions USING btree (token_id, client_op_id) WHERE (client_op_id IS NOT NULL);

--
-- Name: ux_pipeline_runs_idempotency; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ux_pipeline_runs_idempotency ON public.pipeline_runs USING btree (pipeline_item_id, idempotency_key) WHERE (idempotency_key IS NOT NULL);

--
-- Name: audit_log audit_log_guard; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER audit_log_guard BEFORE DELETE OR UPDATE ON public.audit_log FOR EACH ROW EXECUTE FUNCTION public.audit_log_guard();

--
-- Name: alert_evaluations alert_evaluations_alert_rule_item_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alert_evaluations
    ADD CONSTRAINT alert_evaluations_alert_rule_item_id_fkey FOREIGN KEY (alert_rule_item_id) REFERENCES public.items(id) ON DELETE CASCADE;

--
-- Name: alert_evaluations alert_evaluations_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alert_evaluations
    ADD CONSTRAINT alert_evaluations_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: api_keys api_keys_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.api_keys
    ADD CONSTRAINT api_keys_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id);

--
-- Name: api_keys api_keys_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.api_keys
    ADD CONSTRAINT api_keys_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: app_export_jobs app_export_jobs_item_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.app_export_jobs
    ADD CONSTRAINT app_export_jobs_item_id_fkey FOREIGN KEY (item_id) REFERENCES public.items(id) ON DELETE CASCADE;

--
-- Name: app_export_jobs app_export_jobs_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.app_export_jobs
    ADD CONSTRAINT app_export_jobs_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: app_export_jobs app_export_jobs_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.app_export_jobs
    ADD CONSTRAINT app_export_jobs_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);

--
-- Name: attachments attachments_collection_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.attachments
    ADD CONSTRAINT attachments_collection_id_fkey FOREIGN KEY (collection_id) REFERENCES public.collections(id) ON DELETE CASCADE;

--
-- Name: attachments attachments_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.attachments
    ADD CONSTRAINT attachments_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id);

--
-- Name: attachments attachments_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.attachments
    ADD CONSTRAINT attachments_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: audit_log audit_log_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_log
    ADD CONSTRAINT audit_log_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: collect_client_ops collect_client_ops_collection_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collect_client_ops
    ADD CONSTRAINT collect_client_ops_collection_id_fkey FOREIGN KEY (collection_id) REFERENCES public.collections(id) ON DELETE CASCADE;

--
-- Name: collect_client_ops collect_client_ops_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collect_client_ops
    ADD CONSTRAINT collect_client_ops_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: collection_export_jobs collection_export_jobs_collection_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collection_export_jobs
    ADD CONSTRAINT collection_export_jobs_collection_id_fkey FOREIGN KEY (collection_id) REFERENCES public.collections(id) ON DELETE CASCADE;

--
-- Name: collection_export_jobs collection_export_jobs_requested_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collection_export_jobs
    ADD CONSTRAINT collection_export_jobs_requested_by_fkey FOREIGN KEY (requested_by) REFERENCES public.users(id);

--
-- Name: collection_export_jobs collection_export_jobs_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collection_export_jobs
    ADD CONSTRAINT collection_export_jobs_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: collection_geo_limits collection_geo_limits_collection_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collection_geo_limits
    ADD CONSTRAINT collection_geo_limits_collection_id_fkey FOREIGN KEY (collection_id) REFERENCES public.collections(id) ON DELETE CASCADE;

--
-- Name: collection_geo_limits collection_geo_limits_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collection_geo_limits
    ADD CONSTRAINT collection_geo_limits_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id);

--
-- Name: collection_geo_limits collection_geo_limits_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collection_geo_limits
    ADD CONSTRAINT collection_geo_limits_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: collection_relations collection_relations_child_collection_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collection_relations
    ADD CONSTRAINT collection_relations_child_collection_id_fkey FOREIGN KEY (child_collection_id) REFERENCES public.collections(id) ON DELETE CASCADE;

--
-- Name: collection_relations collection_relations_link_collection_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collection_relations
    ADD CONSTRAINT collection_relations_link_collection_id_fkey FOREIGN KEY (link_collection_id) REFERENCES public.collections(id) ON DELETE CASCADE;

--
-- Name: collection_relations collection_relations_parent_collection_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collection_relations
    ADD CONSTRAINT collection_relations_parent_collection_id_fkey FOREIGN KEY (parent_collection_id) REFERENCES public.collections(id) ON DELETE CASCADE;

--
-- Name: collection_relations collection_relations_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collection_relations
    ADD CONSTRAINT collection_relations_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: collection_shares collection_shares_collection_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collection_shares
    ADD CONSTRAINT collection_shares_collection_id_fkey FOREIGN KEY (collection_id) REFERENCES public.collections(id) ON DELETE CASCADE;

--
-- Name: collection_shares collection_shares_group_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collection_shares
    ADD CONSTRAINT collection_shares_group_id_fkey FOREIGN KEY (group_id) REFERENCES public.groups(id) ON DELETE CASCADE;

--
-- Name: collection_shares collection_shares_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collection_shares
    ADD CONSTRAINT collection_shares_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: collections collections_owner_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collections
    ADD CONSTRAINT collections_owner_id_fkey FOREIGN KEY (owner_id) REFERENCES public.users(id);

--
-- Name: collections collections_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collections
    ADD CONSTRAINT collections_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: config_revisions config_revisions_config_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_revisions
    ADD CONSTRAINT config_revisions_config_id_fkey FOREIGN KEY (config_id) REFERENCES public.configs(id);

--
-- Name: configs configs_item_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.configs
    ADD CONSTRAINT configs_item_id_fkey FOREIGN KEY (item_id) REFERENCES public.items(id) ON DELETE CASCADE;

--
-- Name: connector_secrets connector_secrets_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.connector_secrets
    ADD CONSTRAINT connector_secrets_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id);

--
-- Name: connector_secrets connector_secrets_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.connector_secrets
    ADD CONSTRAINT connector_secrets_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: entity_history entity_history_collection_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entity_history
    ADD CONSTRAINT entity_history_collection_id_fkey FOREIGN KEY (collection_id) REFERENCES public.collections(id) ON DELETE CASCADE;

--
-- Name: entity_history entity_history_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entity_history
    ADD CONSTRAINT entity_history_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: export_jobs export_jobs_item_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.export_jobs
    ADD CONSTRAINT export_jobs_item_id_fkey FOREIGN KEY (item_id) REFERENCES public.items(id) ON DELETE CASCADE;

--
-- Name: export_jobs export_jobs_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.export_jobs
    ADD CONSTRAINT export_jobs_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: export_jobs export_jobs_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.export_jobs
    ADD CONSTRAINT export_jobs_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);

--
-- Name: extensions extensions_owner_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.extensions
    ADD CONSTRAINT extensions_owner_id_fkey FOREIGN KEY (owner_id) REFERENCES public.users(id);

--
-- Name: extensions extensions_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.extensions
    ADD CONSTRAINT extensions_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: file_trigger_seen file_trigger_seen_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.file_trigger_seen
    ADD CONSTRAINT file_trigger_seen_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: file_trigger_seen file_trigger_seen_trigger_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.file_trigger_seen
    ADD CONSTRAINT file_trigger_seen_trigger_id_fkey FOREIGN KEY (trigger_id) REFERENCES public.file_triggers(id) ON DELETE CASCADE;

--
-- Name: file_triggers file_triggers_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.file_triggers
    ADD CONSTRAINT file_triggers_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id);

--
-- Name: file_triggers file_triggers_pipeline_item_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.file_triggers
    ADD CONSTRAINT file_triggers_pipeline_item_id_fkey FOREIGN KEY (pipeline_item_id) REFERENCES public.items(id) ON DELETE CASCADE;

--
-- Name: file_triggers file_triggers_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.file_triggers
    ADD CONSTRAINT file_triggers_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: config_revisions fk_config_revisions_tenant; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_revisions
    ADD CONSTRAINT fk_config_revisions_tenant FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: configs fk_configs_tenant; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.configs
    ADD CONSTRAINT fk_configs_tenant FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: geocode_jobs geocode_jobs_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.geocode_jobs
    ADD CONSTRAINT geocode_jobs_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id);

--
-- Name: geocode_jobs geocode_jobs_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.geocode_jobs
    ADD CONSTRAINT geocode_jobs_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: group_claim_mappings group_claim_mappings_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.group_claim_mappings
    ADD CONSTRAINT group_claim_mappings_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id);

--
-- Name: group_claim_mappings group_claim_mappings_group_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.group_claim_mappings
    ADD CONSTRAINT group_claim_mappings_group_id_fkey FOREIGN KEY (group_id) REFERENCES public.groups(id) ON DELETE CASCADE;

--
-- Name: group_claim_mappings group_claim_mappings_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.group_claim_mappings
    ADD CONSTRAINT group_claim_mappings_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: group_members group_members_group_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.group_members
    ADD CONSTRAINT group_members_group_id_fkey FOREIGN KEY (group_id) REFERENCES public.groups(id) ON DELETE CASCADE;

--
-- Name: group_members group_members_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.group_members
    ADD CONSTRAINT group_members_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: group_members group_members_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.group_members
    ADD CONSTRAINT group_members_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);

--
-- Name: groups groups_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.groups
    ADD CONSTRAINT groups_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id);

--
-- Name: groups groups_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.groups
    ADD CONSTRAINT groups_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: harvest_records harvest_records_collection_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.harvest_records
    ADD CONSTRAINT harvest_records_collection_id_fkey FOREIGN KEY (collection_id) REFERENCES public.collections(id) ON DELETE SET NULL;

--
-- Name: harvest_records harvest_records_item_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.harvest_records
    ADD CONSTRAINT harvest_records_item_id_fkey FOREIGN KEY (item_id) REFERENCES public.items(id) ON DELETE SET NULL;

--
-- Name: harvest_records harvest_records_source_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.harvest_records
    ADD CONSTRAINT harvest_records_source_id_fkey FOREIGN KEY (source_id) REFERENCES public.harvest_sources(id) ON DELETE CASCADE;

--
-- Name: harvest_records harvest_records_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.harvest_records
    ADD CONSTRAINT harvest_records_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: harvest_sources harvest_sources_owner_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.harvest_sources
    ADD CONSTRAINT harvest_sources_owner_id_fkey FOREIGN KEY (owner_id) REFERENCES public.users(id);

--
-- Name: harvest_sources harvest_sources_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.harvest_sources
    ADD CONSTRAINT harvest_sources_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: ingestion_jobs ingestion_jobs_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ingestion_jobs
    ADD CONSTRAINT ingestion_jobs_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id);

--
-- Name: ingestion_jobs ingestion_jobs_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ingestion_jobs
    ADD CONSTRAINT ingestion_jobs_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: item_shares item_shares_group_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.item_shares
    ADD CONSTRAINT item_shares_group_id_fkey FOREIGN KEY (group_id) REFERENCES public.groups(id) ON DELETE CASCADE;

--
-- Name: item_shares item_shares_item_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.item_shares
    ADD CONSTRAINT item_shares_item_id_fkey FOREIGN KEY (item_id) REFERENCES public.items(id) ON DELETE CASCADE;

--
-- Name: item_shares item_shares_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.item_shares
    ADD CONSTRAINT item_shares_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: items items_owner_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.items
    ADD CONSTRAINT items_owner_id_fkey FOREIGN KEY (owner_id) REFERENCES public.users(id);

--
-- Name: items items_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.items
    ADD CONSTRAINT items_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: llm_usage llm_usage_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.llm_usage
    ADD CONSTRAINT llm_usage_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE CASCADE;

--
-- Name: map_icons map_icons_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.map_icons
    ADD CONSTRAINT map_icons_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id);

--
-- Name: map_icons map_icons_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.map_icons
    ADD CONSTRAINT map_icons_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: notification_preferences notification_preferences_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification_preferences
    ADD CONSTRAINT notification_preferences_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: notification_preferences notification_preferences_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification_preferences
    ADD CONSTRAINT notification_preferences_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);

--
-- Name: notifications notifications_item_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT notifications_item_id_fkey FOREIGN KEY (item_id) REFERENCES public.items(id) ON DELETE SET NULL;

--
-- Name: notifications notifications_recipient_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT notifications_recipient_user_id_fkey FOREIGN KEY (recipient_user_id) REFERENCES public.users(id);

--
-- Name: notifications notifications_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT notifications_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: outbound_webhooks outbound_webhooks_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.outbound_webhooks
    ADD CONSTRAINT outbound_webhooks_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id);

--
-- Name: outbound_webhooks outbound_webhooks_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.outbound_webhooks
    ADD CONSTRAINT outbound_webhooks_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: outbox outbox_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.outbox
    ADD CONSTRAINT outbox_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: outbox outbox_webhook_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.outbox
    ADD CONSTRAINT outbox_webhook_id_fkey FOREIGN KEY (webhook_id) REFERENCES public.outbound_webhooks(id) ON DELETE CASCADE;

--
-- Name: pipeline_reader_state pipeline_reader_state_pipeline_item_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pipeline_reader_state
    ADD CONSTRAINT pipeline_reader_state_pipeline_item_id_fkey FOREIGN KEY (pipeline_item_id) REFERENCES public.items(id) ON DELETE CASCADE;

--
-- Name: pipeline_reader_state pipeline_reader_state_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pipeline_reader_state
    ADD CONSTRAINT pipeline_reader_state_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: pipeline_runs pipeline_runs_pipeline_item_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pipeline_runs
    ADD CONSTRAINT pipeline_runs_pipeline_item_id_fkey FOREIGN KEY (pipeline_item_id) REFERENCES public.items(id) ON DELETE CASCADE;

--
-- Name: pipeline_runs pipeline_runs_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pipeline_runs
    ADD CONSTRAINT pipeline_runs_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: pipeline_webhook_tokens pipeline_webhook_tokens_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pipeline_webhook_tokens
    ADD CONSTRAINT pipeline_webhook_tokens_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id);

--
-- Name: pipeline_webhook_tokens pipeline_webhook_tokens_pipeline_item_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pipeline_webhook_tokens
    ADD CONSTRAINT pipeline_webhook_tokens_pipeline_item_id_fkey FOREIGN KEY (pipeline_item_id) REFERENCES public.items(id) ON DELETE CASCADE;

--
-- Name: pipeline_webhook_tokens pipeline_webhook_tokens_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pipeline_webhook_tokens
    ADD CONSTRAINT pipeline_webhook_tokens_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: quality_reports quality_reports_collection_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.quality_reports
    ADD CONSTRAINT quality_reports_collection_id_fkey FOREIGN KEY (collection_id) REFERENCES public.collections(id) ON DELETE CASCADE;

--
-- Name: quality_reports quality_reports_requested_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.quality_reports
    ADD CONSTRAINT quality_reports_requested_by_fkey FOREIGN KEY (requested_by) REFERENCES public.users(id);

--
-- Name: quality_reports quality_reports_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.quality_reports
    ADD CONSTRAINT quality_reports_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: raster_assets raster_assets_item_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.raster_assets
    ADD CONSTRAINT raster_assets_item_id_fkey FOREIGN KEY (item_id) REFERENCES public.items(id) ON DELETE CASCADE;

--
-- Name: raster_assets raster_assets_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.raster_assets
    ADD CONSTRAINT raster_assets_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: raster_jobs raster_jobs_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.raster_jobs
    ADD CONSTRAINT raster_jobs_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id);

--
-- Name: raster_jobs raster_jobs_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.raster_jobs
    ADD CONSTRAINT raster_jobs_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: report_runs report_runs_report_item_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.report_runs
    ADD CONSTRAINT report_runs_report_item_id_fkey FOREIGN KEY (report_item_id) REFERENCES public.items(id) ON DELETE CASCADE;

--
-- Name: report_runs report_runs_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.report_runs
    ADD CONSTRAINT report_runs_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: roles roles_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.roles
    ADD CONSTRAINT roles_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: saved_queries saved_queries_owner_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.saved_queries
    ADD CONSTRAINT saved_queries_owner_id_fkey FOREIGN KEY (owner_id) REFERENCES public.users(id) ON DELETE CASCADE;

--
-- Name: saved_queries saved_queries_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.saved_queries
    ADD CONSTRAINT saved_queries_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: share_link share_link_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.share_link
    ADD CONSTRAINT share_link_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id);

--
-- Name: share_link share_link_item_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.share_link
    ADD CONSTRAINT share_link_item_id_fkey FOREIGN KEY (item_id) REFERENCES public.items(id) ON DELETE CASCADE;

--
-- Name: share_link share_link_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.share_link
    ADD CONSTRAINT share_link_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: submission_files submission_files_submission_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.submission_files
    ADD CONSTRAINT submission_files_submission_id_fkey FOREIGN KEY (submission_id) REFERENCES public.submissions(id) ON DELETE CASCADE;

--
-- Name: submission_files submission_files_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.submission_files
    ADD CONSTRAINT submission_files_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: submission_tokens submission_tokens_collection_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.submission_tokens
    ADD CONSTRAINT submission_tokens_collection_id_fkey FOREIGN KEY (collection_id) REFERENCES public.collections(id) ON DELETE CASCADE;

--
-- Name: submission_tokens submission_tokens_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.submission_tokens
    ADD CONSTRAINT submission_tokens_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id);

--
-- Name: submission_tokens submission_tokens_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.submission_tokens
    ADD CONSTRAINT submission_tokens_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: submissions submissions_collection_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.submissions
    ADD CONSTRAINT submissions_collection_id_fkey FOREIGN KEY (collection_id) REFERENCES public.collections(id) ON DELETE CASCADE;

--
-- Name: submissions submissions_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.submissions
    ADD CONSTRAINT submissions_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: submissions submissions_token_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.submissions
    ADD CONSTRAINT submissions_token_id_fkey FOREIGN KEY (token_id) REFERENCES public.submission_tokens(id) ON DELETE CASCADE;

--
-- Name: tenant_basemaps tenant_basemaps_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tenant_basemaps
    ADD CONSTRAINT tenant_basemaps_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id);

--
-- Name: tenant_basemaps tenant_basemaps_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tenant_basemaps
    ADD CONSTRAINT tenant_basemaps_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: tenant_limits tenant_limits_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tenant_limits
    ADD CONSTRAINT tenant_limits_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE CASCADE;

--
-- Name: tenant_llm_settings tenant_llm_settings_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tenant_llm_settings
    ADD CONSTRAINT tenant_llm_settings_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE CASCADE;

--
-- Name: terrain3d_jobs terrain3d_jobs_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.terrain3d_jobs
    ADD CONSTRAINT terrain3d_jobs_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id);

--
-- Name: terrain3d_jobs terrain3d_jobs_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.terrain3d_jobs
    ADD CONSTRAINT terrain3d_jobs_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: tileset3d_jobs tileset3d_jobs_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tileset3d_jobs
    ADD CONSTRAINT tileset3d_jobs_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id);

--
-- Name: tileset3d_jobs tileset3d_jobs_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tileset3d_jobs
    ADD CONSTRAINT tileset3d_jobs_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- Name: users users_role_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_role_id_fkey FOREIGN KEY (role_id) REFERENCES public.roles(id);

--
-- Name: users users_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);

--
-- PostgreSQL database dump complete
--
