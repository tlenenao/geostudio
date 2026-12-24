# Privilèges par route

> Fichier **généré** par `core/scripts/gen_reference_docs.py` — ne pas l'éditer ; `core/tests/test_reference_docs.py` échoue s'il est périmé.

Source : `x-required-privilege` de `core/openapi.json`. **Authentification** : schémas acceptés (`bearerAuth` = jeton OIDC, clé d'API ou jeton d'export ; `anonyme` = appel sans jeton accepté). **Privilège** : privilège de rôle exigé avant le handler ; « dans le handler » = contrôle conditionnel fait par le handler ou par le service partagé avec le MCP ; « — » = aucun privilège déclaré à l'export : la porte d'objet `can()` (propriétaire, partage, publication) décide, et le handler peut encore exiger un privilège qui dépend de l'objet (privilège du type d'item à l'écriture, `require_kind_privilege`). La porte d'objet s'ajoute partout où un objet est lu ou écrit.

318 opérations.

| Méthode | Chemin | Authentification | Privilège |
|---|---|---|---|
| GET | `/health` | anonyme | — |
| GET | `/v1/` | anonyme | — |
| POST | `/v1/admin-tools/launch/{tool}` | bearerAuth | `settings.instance.manage` |
| POST | `/v1/admin-tools/session/{tool}` | anonyme | — |
| GET | `/v1/admin-tools/verify` | adminSession | — |
| GET | `/v1/admin/api-keys` | bearerAuth | `admin.users.manage` |
| DELETE | `/v1/admin/api-keys/{key_id}` | bearerAuth | `admin.users.manage` |
| GET | `/v1/admin/usage` | bearerAuth | `settings.instance.manage` |
| PUT | `/v1/admin/usage/limits` | bearerAuth | `admin.quotas.manage` |
| POST | `/v1/alerts/{item_id}/acknowledge` | bearerAuth | — |
| POST | `/v1/alerts/{item_id}/evaluate` | bearerAuth | — |
| GET | `/v1/alerts/{item_id}/evaluations` | bearerAuth | — |
| GET | `/v1/analysis/tools` | bearerAuth | — |
| POST | `/v1/analytics/sql` | bearerAuth | `analytics.sql_lab.access` |
| GET | `/v1/analytics/sql/saved` | bearerAuth | — |
| POST | `/v1/analytics/sql/saved` | bearerAuth | — |
| PUT | `/v1/analytics/sql/saved/{query_id}` | bearerAuth | — |
| DELETE | `/v1/analytics/sql/saved/{query_id}` | bearerAuth | — |
| GET | `/v1/api` | anonyme | — |
| GET | `/v1/api-keys` | bearerAuth | — |
| POST | `/v1/api-keys` | bearerAuth | — |
| DELETE | `/v1/api-keys/{key_id}` | bearerAuth | — |
| POST | `/v1/app-exports` | bearerAuth | — |
| GET | `/v1/app-exports/jobs/{job_id}` | bearerAuth | — |
| POST | `/v1/auth/backchannel-logout` | anonyme | — |
| GET | `/v1/basemaps` | bearerAuth | — |
| POST | `/v1/basemaps` | bearerAuth | `settings.instance.manage` |
| DELETE | `/v1/basemaps/{basemap_id}` | bearerAuth | `settings.instance.manage` |
| GET | `/v1/collections` | bearerAuth, shareLinkToken, anonyme | — |
| POST | `/v1/collections` | bearerAuth | `admin.collections.manage` |
| GET | `/v1/collections/candidates` | bearerAuth | `admin.collections.manage` |
| POST | `/v1/collections/empty` | bearerAuth | `data.manage` |
| GET | `/v1/collections/{collection_id}` | bearerAuth, shareLinkToken, anonyme | — |
| PATCH | `/v1/collections/{collection_id}` | bearerAuth | — |
| DELETE | `/v1/collections/{collection_id}` | bearerAuth | — |
| POST | `/v1/collections/{collection_id}/aggregate` | bearerAuth, shareLinkToken, anonyme | — |
| POST | `/v1/collections/{collection_id}/analysis` | bearerAuth | — |
| GET | `/v1/collections/{collection_id}/changes` | bearerAuth | — |
| GET | `/v1/collections/{collection_id}/collect-kit` | bearerAuth | — |
| POST | `/v1/collections/{collection_id}/export` | bearerAuth | — |
| GET | `/v1/collections/{collection_id}/export/items` | bearerAuth | — |
| GET | `/v1/collections/{collection_id}/export/jobs/{job_id}` | bearerAuth | — |
| POST | `/v1/collections/{collection_id}/export/jobs/{job_id}/cancel` | bearerAuth | — |
| GET | `/v1/collections/{collection_id}/geo-limits` | bearerAuth | — |
| PUT | `/v1/collections/{collection_id}/geo-limits/{target_type}/{target_id}` | bearerAuth | — |
| DELETE | `/v1/collections/{collection_id}/geo-limits/{target_type}/{target_id}` | bearerAuth | — |
| GET | `/v1/collections/{collection_id}/impact` | bearerAuth | — |
| GET | `/v1/collections/{collection_id}/indexes` | bearerAuth | — |
| POST | `/v1/collections/{collection_id}/indexes` | bearerAuth | — |
| DELETE | `/v1/collections/{collection_id}/indexes/{index_id}` | bearerAuth | — |
| GET | `/v1/collections/{collection_id}/items` | bearerAuth, shareLinkToken, anonyme | — |
| POST | `/v1/collections/{collection_id}/items` | bearerAuth | — |
| GET | `/v1/collections/{collection_id}/items/{fid}` | bearerAuth, shareLinkToken, anonyme | — |
| PUT | `/v1/collections/{collection_id}/items/{fid}` | bearerAuth | — |
| DELETE | `/v1/collections/{collection_id}/items/{fid}` | bearerAuth | — |
| GET | `/v1/collections/{collection_id}/items/{fid}/attachments` | bearerAuth, shareLinkToken, anonyme | — |
| POST | `/v1/collections/{collection_id}/items/{fid}/attachments` | bearerAuth | — |
| POST | `/v1/collections/{collection_id}/items/{fid}/attachments/presign` | bearerAuth | — |
| DELETE | `/v1/collections/{collection_id}/items/{fid}/attachments/{attachment_id}` | bearerAuth | — |
| GET | `/v1/collections/{collection_id}/items/{fid}/attachments/{attachment_id}/file` | bearerAuth, shareLinkToken, anonyme | — |
| GET | `/v1/collections/{collection_id}/items/{fid}/history` | bearerAuth | — |
| POST | `/v1/collections/{collection_id}/items/{fid}/history/{version_id}/restore` | bearerAuth | — |
| GET | `/v1/collections/{collection_id}/items/{fid}/related/{relation_id}` | bearerAuth, shareLinkToken, anonyme | — |
| GET | `/v1/collections/{collection_id}/lineage` | bearerAuth | — |
| GET | `/v1/collections/{collection_id}/metadata` | bearerAuth, shareLinkToken, anonyme | — |
| GET | `/v1/collections/{collection_id}/my-entries` | bearerAuth | — |
| GET | `/v1/collections/{collection_id}/profile` | bearerAuth, shareLinkToken, anonyme | — |
| GET | `/v1/collections/{collection_id}/quality-checks` | bearerAuth | — |
| POST | `/v1/collections/{collection_id}/quality-checks` | bearerAuth | — |
| GET | `/v1/collections/{collection_id}/quality-checks/{report_id}` | bearerAuth | — |
| GET | `/v1/collections/{collection_id}/quality-score` | bearerAuth | — |
| GET | `/v1/collections/{collection_id}/queryables` | bearerAuth, shareLinkToken, anonyme | — |
| GET | `/v1/collections/{collection_id}/relations` | bearerAuth, anonyme | — |
| GET | `/v1/collections/{collection_id}/schema` | bearerAuth, shareLinkToken, anonyme | — |
| GET | `/v1/collections/{collection_id}/sharing` | bearerAuth | — |
| PUT | `/v1/collections/{collection_id}/sharing` | bearerAuth | — |
| GET | `/v1/collections/{collection_id}/submission-tokens` | bearerAuth | — |
| POST | `/v1/collections/{collection_id}/submission-tokens` | bearerAuth | — |
| DELETE | `/v1/collections/{collection_id}/submission-tokens/{token_id}` | bearerAuth | — |
| GET | `/v1/collections/{collection_id}/submissions` | bearerAuth | — |
| POST | `/v1/collections/{collection_id}/submissions/{submission_id}/approve` | bearerAuth | — |
| GET | `/v1/collections/{collection_id}/submissions/{submission_id}/attachment` | bearerAuth | — |
| POST | `/v1/collections/{collection_id}/submissions/{submission_id}/reject` | bearerAuth | — |
| GET | `/v1/collections/{collection_id}/tiles` | bearerAuth, shareLinkToken, anonyme | — |
| GET | `/v1/collections/{collection_id}/tiles/{tms}` | bearerAuth, shareLinkToken, anonyme | — |
| GET | `/v1/collections/{collection_id}/tiles/{tms}/{tileMatrix}/{tileRow}/{tileCol}` | bearerAuth, shareLinkToken, anonyme | — |
| GET | `/v1/collections/{collection_id}/tiles/{z}/{x}/{y}.mvt` | bearerAuth, shareLinkToken, anonyme | — |
| GET | `/v1/compliance/audit` | bearerAuth | `compliance.manage` |
| GET | `/v1/compliance/audit/verify` | bearerAuth | `compliance.manage` |
| GET | `/v1/compliance/purges/{purge_id}` | bearerAuth | `compliance.manage` |
| POST | `/v1/compliance/tenants/{tenant_id}/purge` | bearerAuth | — |
| POST | `/v1/compliance/users/{user_id}/disable` | bearerAuth | `admin.users.manage` |
| POST | `/v1/compliance/users/{user_id}/enable` | bearerAuth | `admin.users.manage` |
| POST | `/v1/compliance/users/{user_id}/erase` | bearerAuth | — |
| GET | `/v1/compliance/users/{user_id}/export` | bearerAuth | — |
| POST | `/v1/configs` | bearerAuth | — |
| GET | `/v1/configs/by-item/{item_id}` | bearerAuth, shareLinkToken, anonyme | — |
| PUT | `/v1/configs/by-item/{item_id}` | bearerAuth | — |
| DELETE | `/v1/configs/by-item/{item_id}` | bearerAuth | — |
| GET | `/v1/configs/{config_id}` | bearerAuth | — |
| PUT | `/v1/configs/{config_id}` | bearerAuth | — |
| DELETE | `/v1/configs/{config_id}` | bearerAuth | — |
| GET | `/v1/configs/{config_id}/revisions` | bearerAuth | — |
| GET | `/v1/configs/{config_id}/revisions/{version}` | bearerAuth | — |
| POST | `/v1/configs/{config_id}/rollback` | bearerAuth | — |
| GET | `/v1/conformance` | anonyme | — |
| GET | `/v1/copilot/llm-settings` | bearerAuth | `settings.instance.manage` |
| PUT | `/v1/copilot/llm-settings` | bearerAuth | `settings.instance.manage` |
| DELETE | `/v1/copilot/llm-settings` | bearerAuth | `settings.instance.manage` |
| POST | `/v1/copilot/turn` | bearerAuth | — |
| POST | `/v1/copilot/turn/stream` | bearerAuth | — |
| GET | `/v1/copilot/usage` | bearerAuth | `settings.instance.manage` |
| GET | `/v1/datasets/{item_id}/alerts` | bearerAuth | — |
| POST | `/v1/datasets/{item_id}/arcgis/aggregate` | bearerAuth | — |
| POST | `/v1/datasets/{item_id}/arcgis/export` | bearerAuth | — |
| GET | `/v1/datasets/{item_id}/arcgis/export/items` | bearerAuth | — |
| GET | `/v1/datasets/{item_id}/arcgis/items` | bearerAuth | — |
| GET | `/v1/dcat/catalog` | bearerAuth, shareLinkToken, anonyme | — |
| GET | `/v1/dcat/datasets/{collection_id}` | bearerAuth, shareLinkToken, anonyme | — |
| POST | `/v1/export` | bearerAuth | — |
| GET | `/v1/export/jobs/{job_id}` | bearerAuth | — |
| POST | `/v1/export/jobs/{job_id}/cancel` | bearerAuth | — |
| GET | `/v1/extensions` | bearerAuth, anonyme | — |
| POST | `/v1/extensions` | bearerAuth | `admin.extensions.manage` |
| PATCH | `/v1/extensions/{extension_id}` | bearerAuth | `admin.extensions.manage` |
| DELETE | `/v1/extensions/{extension_id}` | bearerAuth | `admin.extensions.manage` |
| GET | `/v1/file-triggers` | bearerAuth | — |
| POST | `/v1/file-triggers` | bearerAuth | — |
| DELETE | `/v1/file-triggers/{trigger_id}` | bearerAuth | — |
| GET | `/v1/geocode` | bearerAuth | — |
| POST | `/v1/geocode/batch` | bearerAuth | — |
| POST | `/v1/geocode/jobs` | bearerAuth | `data.manage` |
| GET | `/v1/geocode/jobs/{job_id}` | bearerAuth | — |
| PATCH | `/v1/geocode/jobs/{job_id}/results/{index}` | bearerAuth | `data.manage` |
| GET | `/v1/geocode/reverse` | bearerAuth | — |
| GET | `/v1/groups` | bearerAuth | — |
| POST | `/v1/groups` | bearerAuth | `catalog.manage` |
| GET | `/v1/groups/claim-mappings` | bearerAuth | — |
| POST | `/v1/groups/claim-mappings` | bearerAuth | — |
| DELETE | `/v1/groups/claim-mappings/{mapping_id}` | bearerAuth | — |
| PATCH | `/v1/groups/{group_id}` | bearerAuth | — |
| DELETE | `/v1/groups/{group_id}` | bearerAuth | — |
| GET | `/v1/groups/{group_id}/members` | bearerAuth | — |
| POST | `/v1/groups/{group_id}/members` | bearerAuth | — |
| DELETE | `/v1/groups/{group_id}/members/{member_id}` | bearerAuth | — |
| GET | `/v1/harvest/feature-layers` | bearerAuth | — |
| GET | `/v1/harvest/layers` | bearerAuth | — |
| GET | `/v1/harvest/sources` | bearerAuth | `admin.harvest.manage` |
| POST | `/v1/harvest/sources` | bearerAuth | `admin.harvest.manage` |
| GET | `/v1/harvest/sources/{source_id}` | bearerAuth | `admin.harvest.manage` |
| PATCH | `/v1/harvest/sources/{source_id}` | bearerAuth | `admin.harvest.manage` |
| DELETE | `/v1/harvest/sources/{source_id}` | bearerAuth | `admin.harvest.manage` |
| GET | `/v1/harvest/sources/{source_id}/records` | bearerAuth | `admin.harvest.manage` |
| POST | `/v1/harvest/sources/{source_id}/run` | bearerAuth | `admin.harvest.manage` |
| GET | `/v1/instance` | anonyme | — |
| GET | `/v1/instance/status` | bearerAuth | `settings.instance.manage` |
| GET | `/v1/items` | bearerAuth | — |
| GET | `/v1/items/facets` | bearerAuth | — |
| GET | `/v1/items/{item_id}` | bearerAuth | — |
| PATCH | `/v1/items/{item_id}` | bearerAuth | — |
| DELETE | `/v1/items/{item_id}` | bearerAuth | — |
| GET | `/v1/items/{item_id}/dependencies` | bearerAuth | — |
| POST | `/v1/items/{item_id}/dependencies/fixes` | bearerAuth | — |
| POST | `/v1/items/{item_id}/derived-dashboard` | bearerAuth | — |
| GET | `/v1/items/{item_id}/impact` | bearerAuth | — |
| GET | `/v1/items/{item_id}/lineage` | bearerAuth | — |
| GET | `/v1/items/{item_id}/metadata` | bearerAuth, anonyme | — |
| GET | `/v1/items/{item_id}/share-links` | bearerAuth | — |
| POST | `/v1/items/{item_id}/share-links` | bearerAuth | — |
| DELETE | `/v1/items/{item_id}/share-links/{link_id}` | bearerAuth | — |
| GET | `/v1/items/{item_id}/sharing` | bearerAuth | — |
| PUT | `/v1/items/{item_id}/sharing` | bearerAuth | — |
| GET | `/v1/items/{item_id}/thumbnail` | bearerAuth | — |
| POST | `/v1/items/{item_id}/thumbnail` | bearerAuth | — |
| GET | `/v1/jobs/{job_id}` | bearerAuth | — |
| GET | `/v1/jobs/{job_id}/results` | bearerAuth | — |
| GET | `/v1/live/collections` | bearerAuth | — |
| GET | `/v1/looks/tenant-{tenant_id}.css` | anonyme | — |
| GET | `/v1/map-icons` | bearerAuth | — |
| POST | `/v1/map-icons` | bearerAuth | `maps.manage` |
| DELETE | `/v1/map-icons/{icon_id}` | bearerAuth | — |
| GET | `/v1/map-icons/{icon_id}/file` | bearerAuth, shareLinkToken, anonyme | — |
| GET | `/v1/maps/{item_id}/export/gpkg` | bearerAuth | — |
| GET | `/v1/me` | bearerAuth | — |
| GET | `/v1/me/preferences` | bearerAuth | — |
| PUT | `/v1/me/preferences` | bearerAuth | — |
| POST | `/v1/me/sign-out` | bearerAuth | — |
| GET | `/v1/metadata-catalog` | bearerAuth | — |
| GET | `/v1/notifications` | bearerAuth | — |
| GET | `/v1/notifications/preference` | bearerAuth | — |
| PATCH | `/v1/notifications/preference` | bearerAuth | — |
| POST | `/v1/notifications/read-all` | bearerAuth | — |
| GET | `/v1/notifications/stream` | bearerAuth | — |
| GET | `/v1/notifications/unread-count` | bearerAuth | — |
| POST | `/v1/notifications/{notification_id}/read` | bearerAuth | — |
| GET | `/v1/ows/wfs` | bearerAuth, shareLinkToken, anonyme | — |
| GET | `/v1/ows/wms` | bearerAuth, shareLinkToken, anonyme | — |
| GET | `/v1/ows/wmts` | bearerAuth, shareLinkToken, anonyme | — |
| GET | `/v1/ows/wmts/1.0.0/WMTSCapabilities.xml` | bearerAuth, anonyme | — |
| GET | `/v1/ows/wmts/1.0.0/{layer}/{style}/{tms}/{z}/{row}/{col}.png` | bearerAuth, shareLinkToken, anonyme | — |
| GET | `/v1/pipelines/next-run` | bearerAuth | — |
| GET | `/v1/pipelines/ops` | bearerAuth | — |
| POST | `/v1/pipelines/preview` | bearerAuth | `automation.manage` |
| POST | `/v1/pipelines/runs/{run_id}/retry` | bearerAuth | — |
| POST | `/v1/pipelines/target-collection` | bearerAuth | `automation.manage` et `data.manage` |
| POST | `/v1/pipelines/{item_id}/preview` | bearerAuth | — |
| GET | `/v1/pipelines/{item_id}/reader-state` | bearerAuth | — |
| DELETE | `/v1/pipelines/{item_id}/reader-state` | bearerAuth | — |
| POST | `/v1/pipelines/{item_id}/run` | bearerAuth | — |
| GET | `/v1/pipelines/{item_id}/runs` | bearerAuth | — |
| POST | `/v1/pipelines/{item_id}/runs/{run_id}/cancel` | bearerAuth | — |
| POST | `/v1/pipelines/{item_id}/trigger` | pipelineTriggerToken | — |
| GET | `/v1/pipelines/{item_id}/webhook-tokens` | bearerAuth | — |
| POST | `/v1/pipelines/{item_id}/webhook-tokens` | bearerAuth | — |
| DELETE | `/v1/pipelines/{item_id}/webhook-tokens/{token_id}` | bearerAuth | — |
| GET | `/v1/processes` | bearerAuth | — |
| GET | `/v1/processes/{process_id}` | bearerAuth | — |
| POST | `/v1/processes/{process_id}/execution` | bearerAuth | — |
| GET | `/v1/public/configs/by-item/{item_id}` | anonyme | — |
| GET | `/v1/public/datasets/{collection_id}/social-preview` | anonyme | — |
| GET | `/v1/public/items` | anonyme | — |
| GET | `/v1/public/items/{item_id}` | anonyme | — |
| GET | `/v1/public/items/{item_id}/social-preview` | anonyme | — |
| GET | `/v1/public/items/{item_id}/thumbnail` | anonyme | — |
| GET | `/v1/public/robots.txt` | anonyme | — |
| GET | `/v1/public/sitemap-{n}.xml` | anonyme | — |
| GET | `/v1/public/sitemap.xml` | anonyme | — |
| GET | `/v1/public/sites/{slug}` | anonyme | — |
| GET | `/v1/public/sites/{slug}/social-preview` | anonyme | — |
| POST | `/v1/public/submit/{token}` | anonyme | — |
| GET | `/v1/public/submit/{token}/challenge` | anonyme | — |
| GET | `/v1/public/submit/{token}/kit` | anonyme | — |
| POST | `/v1/raster/references` | bearerAuth | `catalog.manage` |
| POST | `/v1/raster/uploads` | bearerAuth | `catalog.manage` |
| POST | `/v1/raster/uploads/presign` | bearerAuth | `catalog.manage` |
| GET | `/v1/raster/uploads/{job_id}` | bearerAuth | — |
| GET | `/v1/raster/{item_id}` | bearerAuth, shareLinkToken, anonyme | — |
| GET | `/v1/raster/{item_id}/cog` | bearerAuth, shareLinkToken, anonyme | — |
| GET | `/v1/raster/{item_id}/coverage` | bearerAuth, shareLinkToken, anonyme | — |
| GET | `/v1/raster/{item_id}/map` | bearerAuth, shareLinkToken, anonyme | — |
| GET | `/v1/raster/{item_id}/point` | bearerAuth, shareLinkToken, anonyme | — |
| GET | `/v1/raster/{item_id}/tiles/{z}/{x}/{y}` | bearerAuth, shareLinkToken, anonyme | — |
| POST | `/v1/raster/{item_id}/zonal-stats` | bearerAuth | — |
| GET | `/v1/records` | anonyme | — |
| GET | `/v1/records/collections` | anonyme | — |
| GET | `/v1/records/collections/{catalog_id}` | anonyme | — |
| GET | `/v1/records/collections/{catalog_id}/items` | bearerAuth, shareLinkToken, anonyme | — |
| GET | `/v1/records/collections/{catalog_id}/items/{record_id}` | bearerAuth, shareLinkToken, anonyme | — |
| GET | `/v1/records/conformance` | anonyme | — |
| POST | `/v1/referentiels/communes` | bearerAuth | `data.manage` |
| POST | `/v1/relations` | bearerAuth | `data.manage` |
| DELETE | `/v1/relations/{relation_id}` | bearerAuth | `data.manage` |
| GET | `/v1/reports/{item_id}/runs` | bearerAuth | — |
| GET | `/v1/roles` | bearerAuth | `admin.roles.manage` |
| POST | `/v1/roles` | bearerAuth | `admin.roles.manage` |
| GET | `/v1/roles/catalog` | bearerAuth | `admin.roles.manage` |
| PATCH | `/v1/roles/{role_id}` | bearerAuth | `admin.roles.manage` |
| DELETE | `/v1/roles/{role_id}` | bearerAuth | `admin.roles.manage` |
| POST | `/v1/routing/isochrone` | bearerAuth | — |
| POST | `/v1/routing/matrix` | bearerAuth | — |
| POST | `/v1/routing/route` | bearerAuth | — |
| POST | `/v1/routing/service-area` | bearerAuth | — |
| GET | `/v1/samples` | bearerAuth | — |
| POST | `/v1/samples/{sample_id}/load` | bearerAuth | — |
| GET | `/v1/schemas` | anonyme | — |
| GET | `/v1/schemas/app-config` | anonyme | — |
| GET | `/v1/schemas/widgets` | bearerAuth, anonyme | — |
| GET | `/v1/schemas/{kind}` | anonyme | — |
| GET | `/v1/secrets` | bearerAuth | `admin.secrets.manage` ou `automation.secrets.manage` |
| POST | `/v1/secrets` | bearerAuth | `admin.secrets.manage` ou `automation.secrets.manage` |
| PUT | `/v1/secrets/{secret_id}` | bearerAuth | `admin.secrets.manage` ou `automation.secrets.manage` |
| DELETE | `/v1/secrets/{secret_id}` | bearerAuth | `admin.secrets.manage` ou `automation.secrets.manage` |
| GET | `/v1/share-links/{token}` | anonyme | — |
| GET | `/v1/stac` | bearerAuth, anonyme | — |
| GET | `/v1/stac/collections` | bearerAuth, shareLinkToken, anonyme | — |
| GET | `/v1/stac/collections/{collection_id}` | bearerAuth, shareLinkToken, anonyme | — |
| GET | `/v1/stac/collections/{collection_id}/items` | bearerAuth, shareLinkToken, anonyme | — |
| GET | `/v1/stac/collections/{collection_id}/items/{feature_id}` | bearerAuth, shareLinkToken, anonyme | — |
| GET | `/v1/stac/conformance` | anonyme | — |
| GET | `/v1/stac/search` | bearerAuth, shareLinkToken, anonyme | — |
| POST | `/v1/stac/search` | bearerAuth, shareLinkToken, anonyme | — |
| POST | `/v1/styles/qgs/import` | bearerAuth | — |
| POST | `/v1/styles/sld` | bearerAuth | — |
| POST | `/v1/styles/sld/import` | bearerAuth | — |
| POST | `/v1/templates/{template_id}/instances` | bearerAuth | — |
| GET | `/v1/tenant/brand` | bearerAuth | — |
| PUT | `/v1/tenant/brand` | bearerAuth | `tenant.brand.manage` |
| DELETE | `/v1/tenant/brand` | bearerAuth | `tenant.brand.manage` |
| POST | `/v1/terrain3d/uploads` | bearerAuth | `catalog.manage` |
| POST | `/v1/terrain3d/uploads/presign` | bearerAuth | `catalog.manage` |
| GET | `/v1/terrain3d/uploads/{job_id}` | bearerAuth | — |
| GET | `/v1/terrain3d/{item_id}/tiles/{z}/{x}/{y}.png` | bearerAuth, shareLinkToken, anonyme | — |
| GET | `/v1/tileMatrixSets` | anonyme | — |
| GET | `/v1/tileMatrixSets/{tms_id}` | anonyme | — |
| POST | `/v1/tileset3d/from-collection` | bearerAuth | `catalog.manage` |
| POST | `/v1/tileset3d/uploads` | bearerAuth | `catalog.manage` |
| GET | `/v1/tileset3d/uploads/{job_id}` | bearerAuth | — |
| POST | `/v1/tileset3d/uploads/{job_id}/complete` | bearerAuth | `catalog.manage` |
| POST | `/v1/tileset3d/uploads/{job_id}/parts/{part_number}/presign` | bearerAuth | — |
| GET | `/v1/tileset3d/{item_id}/{path}` | bearerAuth, shareLinkToken, anonyme | — |
| POST | `/v1/uploads` | bearerAuth | `data.manage` |
| POST | `/v1/uploads/inspect` | bearerAuth | `data.manage` |
| POST | `/v1/uploads/presign` | bearerAuth | `data.manage` |
| GET | `/v1/uploads/{job_id}` | bearerAuth | — |
| POST | `/v1/uploads/{job_id}/cancel` | bearerAuth | — |
| GET | `/v1/usage/summary` | bearerAuth | `tasks.view_all` |
| GET | `/v1/usage/tasks` | bearerAuth | `tasks.view` ou `tasks.view_all` |
| GET | `/v1/users` | bearerAuth | `admin.users.manage` |
| GET | `/v1/users/directory` | bearerAuth | — |
| PATCH | `/v1/users/{user_id}` | bearerAuth | `admin.users.manage` |
| GET | `/v1/webhooks` | bearerAuth | — |
| POST | `/v1/webhooks` | bearerAuth | — |
| PATCH | `/v1/webhooks/{webhook_id}` | bearerAuth | — |
| DELETE | `/v1/webhooks/{webhook_id}` | bearerAuth | — |
| GET | `/v1/webhooks/{webhook_id}/deliveries` | bearerAuth | — |
| POST | `/v1/webhooks/{webhook_id}/deliveries/{event_id}/replay` | bearerAuth | — |
| POST | `/v1/webhooks/{webhook_id}/rotate-secret` | bearerAuth | — |
| POST | `/v1/xlsform/import` | bearerAuth | `data.manage` |
