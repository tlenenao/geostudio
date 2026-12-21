--
-- PostgreSQL database dump
--

-- Dumped from database version 16.16 (Debian 16.16-1.pgdg12+1)
-- Dumped by pg_dump version 16.16 (Debian 16.16-1.pgdg12+1)

--
-- Data for Name: tenants; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.tenants VALUES ('default', 'default', 'Default', '2026-12-08 08:37:54.218986');

--
-- Data for Name: roles; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.roles VALUES ('1947c3d762684b59a8951a4282beb0a7', 'default', 'Administrateur', 'admin', true, '["catalog.manage", "maps.manage", "data.view", "data.manage", "apps.manage", "automation.manage", "automation.secrets.manage", "analytics.view", "analytics.sql_lab.access", "tasks.view", "tasks.view_all", "admin.users.manage", "admin.roles.manage", "admin.harvest.manage", "admin.collections.manage", "admin.extensions.manage", "admin.secrets.manage", "settings.instance.manage", "data.view_sensitive", "items.publish"]', '2026-12-08 08:37:54.169785', '2026-12-08 08:37:54.169785');
INSERT INTO public.roles VALUES ('e4479e164016453b9e1e7d5ec146116b', 'default', 'Créateur', 'creator', true, '["catalog.manage", "items.publish", "maps.manage", "data.view", "data.manage", "apps.manage", "automation.manage", "automation.secrets.manage", "analytics.view", "tasks.view"]', '2026-12-08 08:37:54.169785', '2026-12-08 08:37:54.169785');
INSERT INTO public.roles VALUES ('c4cb2667b519494aa58a6cbd956d8927', 'default', 'Analyste', 'analyst', true, '["data.view", "analytics.view", "analytics.sql_lab.access", "tasks.view"]', '2026-12-08 08:37:54.169785', '2026-12-08 08:37:54.169785');
INSERT INTO public.roles VALUES ('7aab8f3c03c64f52839a1e1eb5ee6640', 'default', 'Lecteur', 'reader', true, '["analytics.view"]', '2026-12-08 08:37:54.169785', '2026-12-08 08:37:54.169785');

--
-- Data for Name: users; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: items; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: alert_evaluations; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: api_keys; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: app_export_jobs; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: collections; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: attachments; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: audit_log; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: collect_client_ops; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: collection_export_jobs; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: collection_geo_limits; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: collection_relations; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: groups; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: collection_shares; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: configs; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: config_revisions; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: connector_secrets; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: entity_history; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: export_jobs; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: extensions; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: file_triggers; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: file_trigger_seen; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: geocode_jobs; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: group_claim_mappings; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: group_members; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: harvest_sources; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: harvest_records; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: ingestion_jobs; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: item_shares; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: llm_usage; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: map_icons; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: notification_preferences; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: notifications; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: outbound_webhooks; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: outbox; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: pipeline_reader_state; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: pipeline_runs; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: pipeline_webhook_tokens; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: purge_receipts; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: quality_reports; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: raster_assets; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: raster_jobs; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: rate_limit_counters; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: report_runs; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: saved_queries; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: share_link; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: spatial_ref_sys; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: submission_tokens; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: submissions; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: submission_files; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: tenant_basemaps; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: tenant_limits; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: tenant_llm_settings; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: terrain3d_jobs; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Data for Name: tileset3d_jobs; Type: TABLE DATA; Schema: public; Owner: -
--

--
-- Name: audit_log_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.audit_log_id_seq', 1, false);

--
-- Name: config_revisions_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.config_revisions_id_seq', 1, false);

--
-- Name: entity_history_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.entity_history_id_seq', 1, false);

--
-- PostgreSQL database dump complete
--
