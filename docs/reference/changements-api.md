# Journal des changements de l'API

> Fichier **généré** par `scripts/release/api_changelog.py` (oasdiff) — ne pas l'éditer ; le job CI `api-breaking` échoue s'il est périmé. Une section par version publiée, de la plus récente à la plus ancienne ; les routes `x-experimental` y figurent aussi (hors contrat, ADR 0030).

## v0.6.0 (depuis v0.2.0)

### API Changes

#### POST /v1/admin-tools/launch/{tool}
-  endpoint added


#### GET /v1/admin-tools/session/{tool}
-  endpoint added


#### GET /v1/admin-tools/verify
-  endpoint added


#### POST /v1/analytics/sql
-  the response's body `type` was narrowed from `any` to `object` for status `200`
-  added the optional property `asOf` to the response with the `200` status
-  added the optional property `lagBytes` to the response with the `200` status
-  added the required property `columns` to the response with the `200` status
-  added the required property `rows` to the response with the `200` status
-  added the required property `truncated` to the response with the `200` status


#### GET /v1/api
-  endpoint added


#### POST /v1/app-exports
-  endpoint added


#### GET /v1/app-exports/jobs/{job_id}
-  endpoint added


#### POST /v1/collections/empty
- :warning: the `srid/anyOf[subschema #1]` request property's max was set to `998999.00`
- :warning: the `srid/anyOf[subschema #1]` request property's min was set to `1.00`


#### GET /v1/collections/{collection_id}/indexes
-  endpoint added


#### POST /v1/collections/{collection_id}/indexes
-  endpoint added


#### DELETE /v1/collections/{collection_id}/indexes/{index_id}
-  endpoint added


#### GET /v1/collections/{collection_id}/items
- :warning: for the `query` request parameter `limit`, the max was set to `1000.00`
-  media type `application/json` was changed to a more specific media type `application/geo+json` for the response status `200`
-  added the non-success response with the status `400`
-  removed the non-success response with the status `422`


#### GET /v1/collections/{collection_id}/items/{fid}
-  media type `application/json` was changed to a more specific media type `application/geo+json` for the response status `200`
-  added the non-success response with the status `400`
-  removed the non-success response with the status `422`


#### GET /v1/collections/{collection_id}/profile
-  added the optional property `lagBytes` to the response with the `200` status


#### GET /v1/collections/{collection_id}/tiles
-  endpoint added


#### GET /v1/collections/{collection_id}/tiles/{tms}
-  endpoint added


#### GET /v1/collections/{collection_id}/tiles/{tms}/{tileMatrix}/{tileRow}/{tileCol}
-  endpoint added


#### POST /v1/compliance/users/{user_id}/disable
-  endpoint added


#### POST /v1/compliance/users/{user_id}/enable
-  endpoint added


#### POST /v1/configs
-  added the new optional request property `config/dataset/anyOf[subschema #1: DatasetPayload]/filters`
-  added the new optional request property `config/schemaVersion`
-  the `version` request property default value `1.00` was removed
-  request property `config/version` deprecated
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/filters` to the response with the `201` status
-  added the optional property `config/schemaVersion` to the response with the `201` status
-  the `version` response's property default value `1.00` was removed for the status `201`
-  response property `config/version` deprecated


#### GET /v1/configs/by-item/{item_id}
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/filters` to the response with the `200` status
-  added the optional property `config/schemaVersion` to the response with the `200` status
-  the `version` response's property default value `1.00` was removed for the status `200`
-  response property `config/version` deprecated


#### PUT /v1/configs/by-item/{item_id}
-  added the new optional request property `dataset/anyOf[subschema #1: DatasetPayload]/filters`
-  added the new optional request property `schemaVersion`
-  the `version` request property default value `1.00` was removed
-  request property `version` deprecated
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/filters` to the response with the `200` status
-  added the optional property `config/schemaVersion` to the response with the `200` status
-  the `version` response's property default value `1.00` was removed for the status `200`
-  response property `config/version` deprecated


#### GET /v1/configs/{config_id}
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/filters` to the response with the `200` status
-  added the optional property `config/schemaVersion` to the response with the `200` status
-  the `version` response's property default value `1.00` was removed for the status `200`
-  response property `config/version` deprecated


#### PUT /v1/configs/{config_id}
-  added the new optional request property `dataset/anyOf[subschema #1: DatasetPayload]/filters`
-  added the new optional request property `schemaVersion`
-  the `version` request property default value `1.00` was removed
-  request property `version` deprecated
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/filters` to the response with the `200` status
-  added the optional property `config/schemaVersion` to the response with the `200` status
-  the `version` response's property default value `1.00` was removed for the status `200`
-  response property `config/version` deprecated


#### POST /v1/configs/{config_id}/rollback
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/filters` to the response with the `200` status
-  added the optional property `config/schemaVersion` to the response with the `200` status
-  the `version` response's property default value `1.00` was removed for the status `200`
-  response property `config/version` deprecated


#### POST /v1/copilot/turn
-  endpoint added


#### POST /v1/copilot/turn/stream
-  endpoint added


#### POST /v1/export
-  endpoint added


#### GET /v1/export/jobs/{job_id}
-  endpoint added


#### POST /v1/export/jobs/{job_id}/cancel
-  endpoint added


#### GET /v1/extensions
- :warning: endpoint stability level decreased from `stable` to `alpha`


#### POST /v1/extensions
- :warning: endpoint stability level decreased from `stable` to `alpha`


#### DELETE /v1/extensions/{extension_id}
- :warning: endpoint stability level decreased from `stable` to `alpha`


#### PATCH /v1/extensions/{extension_id}
- :warning: endpoint stability level decreased from `stable` to `alpha`


#### POST /v1/geocode/batch
-  endpoint deprecated with sunset date `2027-07-01`


#### GET /v1/items/{item_id}/dependencies
-  endpoint added


#### POST /v1/items/{item_id}/dependencies/fixes
-  endpoint added


#### POST /v1/items/{item_id}/derived-dashboard
-  endpoint added


#### GET /v1/items/{item_id}/share-links
-  added the optional property `items/allowedOrigins` to the response with the `200` status


#### POST /v1/items/{item_id}/share-links
-  added the new optional request property `allowedOrigins`


#### GET /v1/me
-  added the optional property `copilotProviderHost` to the response with the `200` status


#### GET /v1/ows/wfs
-  endpoint added


#### GET /v1/ows/wms
-  endpoint added


#### GET /v1/ows/wmts
-  endpoint added


#### GET /v1/ows/wmts/1.0.0/WMTSCapabilities.xml
-  endpoint added


#### GET /v1/ows/wmts/1.0.0/{layer}/{style}/{tms}/{z}/{row}/{col}.png
-  endpoint added


#### GET /v1/pipelines/next-run
-  endpoint added


#### GET /v1/pipelines/ops
-  endpoint added


#### POST /v1/pipelines/preview
-  endpoint added


#### POST /v1/pipelines/runs/{run_id}/retry
-  endpoint added


#### POST /v1/pipelines/target-collection
-  endpoint added


#### POST /v1/pipelines/{item_id}/preview
-  endpoint added


#### DELETE /v1/pipelines/{item_id}/reader-state
-  endpoint added


#### GET /v1/pipelines/{item_id}/reader-state
-  endpoint added


#### POST /v1/pipelines/{item_id}/run
-  endpoint added


#### GET /v1/pipelines/{item_id}/runs
-  endpoint added


#### POST /v1/pipelines/{item_id}/runs/{run_id}/cancel
-  endpoint added


#### POST /v1/pipelines/{item_id}/trigger
-  endpoint added


#### GET /v1/pipelines/{item_id}/webhook-tokens
-  endpoint added


#### POST /v1/pipelines/{item_id}/webhook-tokens
-  endpoint added


#### DELETE /v1/pipelines/{item_id}/webhook-tokens/{token_id}
-  endpoint added


#### GET /v1/public/configs/by-item/{item_id}
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/filters` to the response with the `200` status
-  added the optional property `config/schemaVersion` to the response with the `200` status
-  the `version` response's property default value `1.00` was removed for the status `200`
-  response property `config/version` deprecated


#### POST /v1/raster/uploads
-  endpoint added


#### POST /v1/raster/uploads/presign
-  endpoint added


#### GET /v1/raster/uploads/{job_id}
-  endpoint added


#### GET /v1/raster/{item_id}
-  endpoint added


#### GET /v1/raster/{item_id}/cog
-  endpoint added


#### GET /v1/raster/{item_id}/point
-  endpoint added


#### GET /v1/raster/{item_id}/tiles/{z}/{x}/{y}
-  endpoint added


#### POST /v1/raster/{item_id}/zonal-stats
-  endpoint added


#### POST /v1/referentiels/communes
-  endpoint added


#### POST /v1/routing/isochrone
- :warning: endpoint stability level decreased from `stable` to `alpha`


#### POST /v1/routing/matrix
- :warning: endpoint stability level decreased from `stable` to `alpha`


#### POST /v1/routing/route
- :warning: endpoint stability level decreased from `stable` to `alpha`


#### POST /v1/routing/service-area
- :warning: endpoint stability level decreased from `stable` to `alpha`


#### GET /v1/samples
-  endpoint added


#### POST /v1/samples/{sample_id}/load
-  endpoint added


#### GET /v1/schemas
-  endpoint added


#### GET /v1/schemas/widgets
-  endpoint added


#### GET /v1/schemas/{kind}
-  endpoint added


#### GET /v1/stac/collections
- :warning: `query` request parameter `limit` list-of-types was narrowed by removing types `integer`
-  the `query` request parameter `limit` became nullable
-  for the `query` request parameter `limit`, default value `100.00` was removed
-  for the `query` request parameter `limit`, the min was unset from `1.00`


#### GET /v1/stac/collections/{collection_id}/items
- :warning: `query` request parameter `limit` list-of-types was narrowed by removing types `integer`
-  the `query` request parameter `limit` became nullable
-  for the `query` request parameter `limit`, default value `100.00` was removed
-  for the `query` request parameter `limit`, the min was unset from `1.00`
-  added the non-success response with the status `400`
-  removed the non-success response with the status `422`


#### GET /v1/stac/search
- :warning: `query` request parameter `limit` list-of-types was narrowed by removing types `integer`
-  the `query` request parameter `limit` became nullable
-  for the `query` request parameter `limit`, default value `100.00` was removed
-  for the `query` request parameter `limit`, the min was unset from `1.00`


#### POST /v1/stac/search
-  the `limit` request property default value `100.00` was removed
-  the `limit` request property's min was unset from `1.00`
-  the `bbox/anyOf[subschema #1]/items` request property `type` was widened from `number` to `any`
-  the `limit` request property `type` was widened from `integer` to `any`


#### POST /v1/styles/sld/import
-  endpoint added


#### POST /v1/templates/{template_id}/instances
-  endpoint added


#### POST /v1/terrain3d/uploads
-  endpoint added


#### POST /v1/terrain3d/uploads/presign
-  endpoint added


#### GET /v1/terrain3d/uploads/{job_id}
-  endpoint added


#### GET /v1/terrain3d/{item_id}/tiles/{z}/{x}/{y}.png
-  endpoint added


#### GET /v1/tileMatrixSets
-  endpoint added


#### GET /v1/tileMatrixSets/{tms_id}
-  endpoint added


#### POST /v1/tileset3d/uploads
-  endpoint added


#### GET /v1/tileset3d/uploads/{job_id}
-  endpoint added


#### POST /v1/tileset3d/uploads/{job_id}/complete
-  endpoint added


#### POST /v1/tileset3d/uploads/{job_id}/parts/{part_number}/presign
-  endpoint added


#### GET /v1/tileset3d/{item_id}/{path}
-  endpoint added


#### POST /v1/webhooks
-  added the new `alert.fired` enum value to the request property `eventTypes/items`
-  added the new `feature.changed` enum value to the request property `eventTypes/items`
-  added the new `item.deleted` enum value to the request property `eventTypes/items`
-  added the new `item.published` enum value to the request property `eventTypes/items`


#### PATCH /v1/webhooks/{webhook_id}
-  added the new `alert.fired` enum value to the request property `eventTypes/anyOf[subschema #1]/items`
-  added the new `feature.changed` enum value to the request property `eventTypes/anyOf[subschema #1]/items`
-  added the new `item.deleted` enum value to the request property `eventTypes/anyOf[subschema #1]/items`
-  added the new `item.published` enum value to the request property `eventTypes/anyOf[subschema #1]/items`




### Info
-  the API version changed from `0.1.0` to `0.6.0`

## v0.2.0 (depuis v0.1.0)

### API Changes

#### GET /
- :warning: API path removed without deprecation


#### GET /alerts/{item_id}/evaluations
- :warning: API path removed without deprecation


#### POST /analytics/sql
- :warning: API path removed without deprecation


#### GET /collections
- :warning: API path removed without deprecation


#### POST /collections
- :warning: API path removed without deprecation


#### GET /collections/candidates
- :warning: API path removed without deprecation


#### POST /collections/empty
- :warning: API path removed without deprecation


#### DELETE /collections/{collection_id}
- :warning: API path removed without deprecation


#### GET /collections/{collection_id}
- :warning: API path removed without deprecation


#### PATCH /collections/{collection_id}
- :warning: API path removed without deprecation


#### POST /collections/{collection_id}/aggregate
- :warning: API path removed without deprecation


#### POST /collections/{collection_id}/export
- :warning: API path removed without deprecation


#### GET /collections/{collection_id}/export/items
- :warning: API path removed without deprecation


#### GET /collections/{collection_id}/items
- :warning: API path removed without deprecation


#### POST /collections/{collection_id}/items
- :warning: API path removed without deprecation


#### DELETE /collections/{collection_id}/items/{fid}
- :warning: API path removed without deprecation


#### GET /collections/{collection_id}/items/{fid}
- :warning: API path removed without deprecation


#### PUT /collections/{collection_id}/items/{fid}
- :warning: API path removed without deprecation


#### GET /collections/{collection_id}/schema
- :warning: API path removed without deprecation


#### GET /collections/{collection_id}/sharing
- :warning: API path removed without deprecation


#### PUT /collections/{collection_id}/sharing
- :warning: API path removed without deprecation


#### POST /configs
- :warning: API path removed without deprecation


#### DELETE /configs/by-item/{item_id}
- :warning: API path removed without deprecation


#### GET /configs/by-item/{item_id}
- :warning: API path removed without deprecation


#### PUT /configs/by-item/{item_id}
- :warning: API path removed without deprecation


#### DELETE /configs/{config_id}
- :warning: API path removed without deprecation


#### GET /configs/{config_id}
- :warning: API path removed without deprecation


#### PUT /configs/{config_id}
- :warning: API path removed without deprecation


#### GET /configs/{config_id}/revisions
- :warning: API path removed without deprecation


#### POST /configs/{config_id}/rollback
- :warning: API path removed without deprecation


#### GET /conformance
- :warning: API path removed without deprecation


#### GET /datasets/{item_id}/alerts
- :warning: API path removed without deprecation


#### POST /datasets/{item_id}/arcgis/aggregate
- :warning: API path removed without deprecation


#### POST /datasets/{item_id}/arcgis/export
- :warning: API path removed without deprecation


#### GET /datasets/{item_id}/arcgis/export/items
- :warning: API path removed without deprecation


#### GET /datasets/{item_id}/arcgis/items
- :warning: API path removed without deprecation


#### GET /dcat/catalog
- :warning: API path removed without deprecation


#### GET /dcat/datasets/{collection_id}
- :warning: API path removed without deprecation


#### GET /extensions
- :warning: API path removed without deprecation


#### POST /extensions
- :warning: API path removed without deprecation


#### PATCH /extensions/{extension_id}
- :warning: API path removed without deprecation


#### GET /groups
- :warning: API path removed without deprecation


#### POST /groups
- :warning: API path removed without deprecation


#### POST /groups/{group_id}/members
- :warning: API path removed without deprecation


#### GET /harvest/feature-layers
- :warning: API path removed without deprecation


#### GET /harvest/layers
- :warning: API path removed without deprecation


#### GET /harvest/sources
- :warning: API path removed without deprecation


#### POST /harvest/sources
- :warning: API path removed without deprecation


#### DELETE /harvest/sources/{source_id}
- :warning: API path removed without deprecation


#### GET /harvest/sources/{source_id}
- :warning: API path removed without deprecation


#### PATCH /harvest/sources/{source_id}
- :warning: API path removed without deprecation


#### POST /harvest/sources/{source_id}/run
- :warning: API path removed without deprecation


#### GET /health
-  the endpoint scheme security `bearerAuth` was added to the API
-  API tag `health` added


#### GET /instance
- :warning: API path removed without deprecation


#### GET /items
- :warning: API path removed without deprecation


#### DELETE /items/{item_id}
- :warning: API path removed without deprecation


#### GET /items/{item_id}
- :warning: API path removed without deprecation


#### PATCH /items/{item_id}
- :warning: API path removed without deprecation


#### GET /items/{item_id}/sharing
- :warning: API path removed without deprecation


#### PUT /items/{item_id}/sharing
- :warning: API path removed without deprecation


#### GET /items/{item_id}/thumbnail
- :warning: API path removed without deprecation


#### POST /items/{item_id}/thumbnail
- :warning: API path removed without deprecation


#### GET /me
- :warning: API path removed without deprecation


#### GET /public/configs/by-item/{item_id}
- :warning: API path removed without deprecation


#### GET /public/items
- :warning: API path removed without deprecation


#### GET /public/items/{item_id}
- :warning: API path removed without deprecation


#### GET /public/sites/{slug}
- :warning: API path removed without deprecation


#### GET /reports/{item_id}/runs
- :warning: API path removed without deprecation


#### GET /schemas/app-config
- :warning: API path removed without deprecation


#### GET /secrets
- :warning: API path removed without deprecation


#### POST /secrets
- :warning: API path removed without deprecation


#### DELETE /secrets/{secret_id}
- :warning: API path removed without deprecation


#### GET /stac
- :warning: API path removed without deprecation


#### GET /stac/collections
- :warning: API path removed without deprecation


#### GET /stac/collections/{collection_id}
- :warning: API path removed without deprecation


#### GET /stac/collections/{collection_id}/items
- :warning: API path removed without deprecation


#### GET /stac/collections/{collection_id}/items/{feature_id}
- :warning: API path removed without deprecation


#### GET /stac/conformance
- :warning: API path removed without deprecation


#### GET /stac/search
- :warning: API path removed without deprecation


#### POST /stac/search
- :warning: API path removed without deprecation


#### POST /uploads
- :warning: API path removed without deprecation


#### POST /uploads/inspect
- :warning: API path removed without deprecation


#### POST /uploads/presign
- :warning: API path removed without deprecation


#### GET /uploads/{job_id}
- :warning: API path removed without deprecation


#### GET /users
- :warning: API path removed without deprecation


#### PATCH /users/{user_id}
- :warning: API path removed without deprecation


#### GET /v1/
-  endpoint added


#### GET /v1/admin/api-keys
-  endpoint added


#### DELETE /v1/admin/api-keys/{key_id}
-  endpoint added


#### GET /v1/admin/usage
-  endpoint added


#### PUT /v1/admin/usage/limits
-  endpoint added


#### POST /v1/alerts/{item_id}/evaluate
-  endpoint added


#### GET /v1/alerts/{item_id}/evaluations
-  endpoint added


#### GET /v1/analysis/tools
-  endpoint added


#### POST /v1/analytics/sql
-  endpoint added


#### GET /v1/analytics/sql/saved
-  endpoint added


#### POST /v1/analytics/sql/saved
-  endpoint added


#### DELETE /v1/analytics/sql/saved/{query_id}
-  endpoint added


#### PUT /v1/analytics/sql/saved/{query_id}
-  endpoint added


#### GET /v1/api-keys
-  endpoint added


#### POST /v1/api-keys
-  endpoint added


#### DELETE /v1/api-keys/{key_id}
-  endpoint added


#### GET /v1/basemaps
-  endpoint added


#### POST /v1/basemaps
-  endpoint added


#### DELETE /v1/basemaps/{basemap_id}
-  endpoint added


#### GET /v1/collections
-  endpoint added


#### POST /v1/collections
-  endpoint added


#### GET /v1/collections/candidates
-  endpoint added


#### POST /v1/collections/empty
-  endpoint added


#### DELETE /v1/collections/{collection_id}
-  endpoint added


#### GET /v1/collections/{collection_id}
-  endpoint added


#### PATCH /v1/collections/{collection_id}
-  endpoint added


#### POST /v1/collections/{collection_id}/aggregate
-  endpoint added


#### POST /v1/collections/{collection_id}/analysis
-  endpoint added


#### GET /v1/collections/{collection_id}/changes
-  endpoint added


#### GET /v1/collections/{collection_id}/collect-kit
-  endpoint added


#### POST /v1/collections/{collection_id}/export
-  endpoint added


#### GET /v1/collections/{collection_id}/export/items
-  endpoint added


#### GET /v1/collections/{collection_id}/export/jobs/{job_id}
-  endpoint added


#### POST /v1/collections/{collection_id}/export/jobs/{job_id}/cancel
-  endpoint added


#### GET /v1/collections/{collection_id}/geo-limits
-  endpoint added


#### DELETE /v1/collections/{collection_id}/geo-limits/{target_type}/{target_id}
-  endpoint added


#### PUT /v1/collections/{collection_id}/geo-limits/{target_type}/{target_id}
-  endpoint added


#### GET /v1/collections/{collection_id}/impact
-  endpoint added


#### GET /v1/collections/{collection_id}/items
-  endpoint added


#### POST /v1/collections/{collection_id}/items
-  endpoint added


#### DELETE /v1/collections/{collection_id}/items/{fid}
-  endpoint added


#### GET /v1/collections/{collection_id}/items/{fid}
-  endpoint added


#### PUT /v1/collections/{collection_id}/items/{fid}
-  endpoint added


#### GET /v1/collections/{collection_id}/items/{fid}/attachments
-  endpoint added


#### POST /v1/collections/{collection_id}/items/{fid}/attachments
-  endpoint added


#### POST /v1/collections/{collection_id}/items/{fid}/attachments/presign
-  endpoint added


#### DELETE /v1/collections/{collection_id}/items/{fid}/attachments/{attachment_id}
-  endpoint added


#### GET /v1/collections/{collection_id}/items/{fid}/attachments/{attachment_id}/file
-  endpoint added


#### GET /v1/collections/{collection_id}/items/{fid}/history
-  endpoint added


#### POST /v1/collections/{collection_id}/items/{fid}/history/{version_id}/restore
-  endpoint added


#### GET /v1/collections/{collection_id}/items/{fid}/related/{relation_id}
-  endpoint added


#### GET /v1/collections/{collection_id}/lineage
-  endpoint added


#### GET /v1/collections/{collection_id}/metadata
-  endpoint added


#### GET /v1/collections/{collection_id}/my-entries
-  endpoint added


#### GET /v1/collections/{collection_id}/profile
-  endpoint added


#### GET /v1/collections/{collection_id}/quality-checks
-  endpoint added


#### POST /v1/collections/{collection_id}/quality-checks
-  endpoint added


#### GET /v1/collections/{collection_id}/quality-checks/{report_id}
-  endpoint added


#### GET /v1/collections/{collection_id}/queryables
-  endpoint added


#### GET /v1/collections/{collection_id}/relations
-  endpoint added


#### GET /v1/collections/{collection_id}/schema
-  endpoint added


#### GET /v1/collections/{collection_id}/sharing
-  endpoint added


#### PUT /v1/collections/{collection_id}/sharing
-  endpoint added


#### GET /v1/collections/{collection_id}/submission-tokens
-  endpoint added


#### POST /v1/collections/{collection_id}/submission-tokens
-  endpoint added


#### DELETE /v1/collections/{collection_id}/submission-tokens/{token_id}
-  endpoint added


#### GET /v1/collections/{collection_id}/submissions
-  endpoint added


#### POST /v1/collections/{collection_id}/submissions/{submission_id}/approve
-  endpoint added


#### GET /v1/collections/{collection_id}/submissions/{submission_id}/attachment
-  endpoint added


#### POST /v1/collections/{collection_id}/submissions/{submission_id}/reject
-  endpoint added


#### GET /v1/collections/{collection_id}/tiles/{z}/{x}/{y}.mvt
-  endpoint added


#### GET /v1/compliance/audit
-  endpoint added


#### GET /v1/compliance/audit/verify
-  endpoint added


#### GET /v1/compliance/purges/{purge_id}
-  endpoint added


#### POST /v1/compliance/tenants/{tenant_id}/purge
-  endpoint added


#### POST /v1/compliance/users/{user_id}/erase
-  endpoint added


#### GET /v1/compliance/users/{user_id}/export
-  endpoint added


#### POST /v1/configs
-  endpoint added


#### DELETE /v1/configs/by-item/{item_id}
-  endpoint added


#### GET /v1/configs/by-item/{item_id}
-  endpoint added


#### PUT /v1/configs/by-item/{item_id}
-  endpoint added


#### DELETE /v1/configs/{config_id}
-  endpoint added


#### GET /v1/configs/{config_id}
-  endpoint added


#### PUT /v1/configs/{config_id}
-  endpoint added


#### GET /v1/configs/{config_id}/revisions
-  endpoint added


#### POST /v1/configs/{config_id}/rollback
-  endpoint added


#### GET /v1/conformance
-  endpoint added


#### DELETE /v1/copilot/llm-settings
-  endpoint added


#### GET /v1/copilot/llm-settings
-  endpoint added


#### PUT /v1/copilot/llm-settings
-  endpoint added


#### GET /v1/copilot/usage
-  endpoint added


#### GET /v1/datasets/{item_id}/alerts
-  endpoint added


#### POST /v1/datasets/{item_id}/arcgis/aggregate
-  endpoint added


#### POST /v1/datasets/{item_id}/arcgis/export
-  endpoint added


#### GET /v1/datasets/{item_id}/arcgis/export/items
-  endpoint added


#### GET /v1/datasets/{item_id}/arcgis/items
-  endpoint added


#### GET /v1/dcat/catalog
-  endpoint added


#### GET /v1/dcat/datasets/{collection_id}
-  endpoint added


#### GET /v1/extensions
-  endpoint added


#### POST /v1/extensions
-  endpoint added


#### DELETE /v1/extensions/{extension_id}
-  endpoint added


#### PATCH /v1/extensions/{extension_id}
-  endpoint added


#### GET /v1/file-triggers
-  endpoint added


#### POST /v1/file-triggers
-  endpoint added


#### DELETE /v1/file-triggers/{trigger_id}
-  endpoint added


#### GET /v1/geocode
-  endpoint added


#### POST /v1/geocode/batch
-  endpoint added


#### POST /v1/geocode/jobs
-  endpoint added


#### GET /v1/geocode/jobs/{job_id}
-  endpoint added


#### GET /v1/geocode/reverse
-  endpoint added


#### GET /v1/groups
-  endpoint added


#### POST /v1/groups
-  endpoint added


#### GET /v1/groups/claim-mappings
-  endpoint added


#### POST /v1/groups/claim-mappings
-  endpoint added


#### DELETE /v1/groups/claim-mappings/{mapping_id}
-  endpoint added


#### DELETE /v1/groups/{group_id}
-  endpoint added


#### PATCH /v1/groups/{group_id}
-  endpoint added


#### GET /v1/groups/{group_id}/members
-  endpoint added


#### POST /v1/groups/{group_id}/members
-  endpoint added


#### DELETE /v1/groups/{group_id}/members/{member_id}
-  endpoint added


#### GET /v1/harvest/feature-layers
-  endpoint added


#### GET /v1/harvest/layers
-  endpoint added


#### GET /v1/harvest/sources
-  endpoint added


#### POST /v1/harvest/sources
-  endpoint added


#### DELETE /v1/harvest/sources/{source_id}
-  endpoint added


#### GET /v1/harvest/sources/{source_id}
-  endpoint added


#### PATCH /v1/harvest/sources/{source_id}
-  endpoint added


#### GET /v1/harvest/sources/{source_id}/records
-  endpoint added


#### POST /v1/harvest/sources/{source_id}/run
-  endpoint added


#### GET /v1/instance
-  endpoint added


#### GET /v1/instance/status
-  endpoint added


#### GET /v1/items
-  endpoint added


#### GET /v1/items/facets
-  endpoint added


#### DELETE /v1/items/{item_id}
-  endpoint added


#### GET /v1/items/{item_id}
-  endpoint added


#### PATCH /v1/items/{item_id}
-  endpoint added


#### GET /v1/items/{item_id}/impact
-  endpoint added


#### GET /v1/items/{item_id}/lineage
-  endpoint added


#### GET /v1/items/{item_id}/share-links
-  endpoint added


#### POST /v1/items/{item_id}/share-links
-  endpoint added


#### DELETE /v1/items/{item_id}/share-links/{link_id}
-  endpoint added


#### GET /v1/items/{item_id}/sharing
-  endpoint added


#### PUT /v1/items/{item_id}/sharing
-  endpoint added


#### GET /v1/items/{item_id}/thumbnail
-  endpoint added


#### POST /v1/items/{item_id}/thumbnail
-  endpoint added


#### GET /v1/map-icons
-  endpoint added


#### POST /v1/map-icons
-  endpoint added


#### DELETE /v1/map-icons/{icon_id}
-  endpoint added


#### GET /v1/map-icons/{icon_id}/file
-  endpoint added


#### GET /v1/me
-  endpoint added


#### GET /v1/me/preferences
-  endpoint added


#### PUT /v1/me/preferences
-  endpoint added


#### GET /v1/metadata-catalog
-  endpoint added


#### GET /v1/notifications
-  endpoint added


#### GET /v1/notifications/preference
-  endpoint added


#### PATCH /v1/notifications/preference
-  endpoint added


#### POST /v1/notifications/read-all
-  endpoint added


#### GET /v1/notifications/stream
-  endpoint added


#### GET /v1/notifications/unread-count
-  endpoint added


#### POST /v1/notifications/{notification_id}/read
-  endpoint added


#### GET /v1/public/configs/by-item/{item_id}
-  endpoint added


#### GET /v1/public/datasets/{collection_id}/social-preview
-  endpoint added


#### GET /v1/public/items
-  endpoint added


#### GET /v1/public/items/{item_id}
-  endpoint added


#### GET /v1/public/items/{item_id}/social-preview
-  endpoint added


#### GET /v1/public/items/{item_id}/thumbnail
-  endpoint added


#### GET /v1/public/robots.txt
-  endpoint added


#### GET /v1/public/sitemap-{n}.xml
-  endpoint added


#### GET /v1/public/sitemap.xml
-  endpoint added


#### GET /v1/public/sites/{slug}
-  endpoint added


#### GET /v1/public/sites/{slug}/social-preview
-  endpoint added


#### POST /v1/public/submit/{token}
-  endpoint added


#### GET /v1/public/submit/{token}/challenge
-  endpoint added


#### GET /v1/public/submit/{token}/kit
-  endpoint added


#### GET /v1/records
-  endpoint added


#### GET /v1/records/collections
-  endpoint added


#### GET /v1/records/collections/{catalog_id}
-  endpoint added


#### GET /v1/records/collections/{catalog_id}/items
-  endpoint added


#### GET /v1/records/collections/{catalog_id}/items/{record_id}
-  endpoint added


#### GET /v1/records/conformance
-  endpoint added


#### POST /v1/relations
-  endpoint added


#### DELETE /v1/relations/{relation_id}
-  endpoint added


#### GET /v1/reports/{item_id}/runs
-  endpoint added


#### GET /v1/roles
-  endpoint added


#### POST /v1/roles
-  endpoint added


#### GET /v1/roles/catalog
-  endpoint added


#### DELETE /v1/roles/{role_id}
-  endpoint added


#### PATCH /v1/roles/{role_id}
-  endpoint added


#### POST /v1/routing/isochrone
-  endpoint added


#### POST /v1/routing/matrix
-  endpoint added


#### POST /v1/routing/route
-  endpoint added


#### POST /v1/routing/service-area
-  endpoint added


#### GET /v1/schemas/app-config
-  endpoint added


#### GET /v1/secrets
-  endpoint added


#### POST /v1/secrets
-  endpoint added


#### DELETE /v1/secrets/{secret_id}
-  endpoint added


#### PUT /v1/secrets/{secret_id}
-  endpoint added


#### GET /v1/share-links/{token}
-  endpoint added


#### GET /v1/stac
-  endpoint added


#### GET /v1/stac/collections
-  endpoint added


#### GET /v1/stac/collections/{collection_id}
-  endpoint added


#### GET /v1/stac/collections/{collection_id}/items
-  endpoint added


#### GET /v1/stac/collections/{collection_id}/items/{feature_id}
-  endpoint added


#### GET /v1/stac/conformance
-  endpoint added


#### GET /v1/stac/search
-  endpoint added


#### POST /v1/stac/search
-  endpoint added


#### POST /v1/styles/sld
-  endpoint added


#### POST /v1/uploads
-  endpoint added


#### POST /v1/uploads/inspect
-  endpoint added


#### POST /v1/uploads/presign
-  endpoint added


#### GET /v1/uploads/{job_id}
-  endpoint added


#### POST /v1/uploads/{job_id}/cancel
-  endpoint added


#### GET /v1/usage/summary
-  endpoint added


#### GET /v1/usage/tasks
-  endpoint added


#### GET /v1/users
-  endpoint added


#### GET /v1/users/directory
-  endpoint added


#### PATCH /v1/users/{user_id}
-  endpoint added


#### GET /v1/webhooks
-  endpoint added


#### POST /v1/webhooks
-  endpoint added


#### DELETE /v1/webhooks/{webhook_id}
-  endpoint added


#### PATCH /v1/webhooks/{webhook_id}
-  endpoint added


#### GET /v1/webhooks/{webhook_id}/deliveries
-  endpoint added


#### POST /v1/webhooks/{webhook_id}/deliveries/{event_id}/replay
-  endpoint added


#### POST /v1/xlsform/import
-  endpoint added




### Components
-  removed the schema `Body_upload_thumbnail_items__item_id__thumbnail_post`
-  removed the schema `UserAdminPatch`
-  the component security scheme `bearerAuth` was added

## v0.1.0

Première version publiée du contrat : pas de diff.
