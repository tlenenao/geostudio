# Journal des changements de l'API

> Fichier **généré** par `scripts/release/api_changelog.py` (oasdiff) — ne pas l'éditer ; le job CI `api-breaking` échoue s'il est périmé. Une section par version publiée, de la plus récente à la plus ancienne ; les routes `x-experimental` y figurent aussi (hors contrat, ADR 0030).

## v0.6.1 (depuis v0.6.0)

### API Changes

#### GET /health
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/admin/api-keys
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### DELETE /v1/admin/api-keys/{key_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/admin/usage
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### PUT /v1/admin/usage/limits
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/alerts/{item_id}/acknowledge
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/alerts/{item_id}/evaluate
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/alerts/{item_id}/evaluations
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/analysis/tools
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/analytics/sql
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/analytics/sql/saved
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/analytics/sql/saved
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### DELETE /v1/analytics/sql/saved/{query_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### PUT /v1/analytics/sql/saved/{query_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/api
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/api-keys
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/api-keys
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### DELETE /v1/api-keys/{key_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/basemaps
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/basemaps
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### DELETE /v1/basemaps/{basemap_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/collections
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections/candidates
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/collections/empty
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### DELETE /v1/collections/{collection_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections/{collection_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### PATCH /v1/collections/{collection_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/collections/{collection_id}/aggregate
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/collections/{collection_id}/analysis
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections/{collection_id}/changes
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections/{collection_id}/collect-kit
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/collections/{collection_id}/export
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections/{collection_id}/export/items
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections/{collection_id}/export/jobs/{job_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/collections/{collection_id}/export/jobs/{job_id}/cancel
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections/{collection_id}/geo-limits
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### DELETE /v1/collections/{collection_id}/geo-limits/{target_type}/{target_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### PUT /v1/collections/{collection_id}/geo-limits/{target_type}/{target_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections/{collection_id}/impact
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections/{collection_id}/indexes
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/collections/{collection_id}/indexes
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### DELETE /v1/collections/{collection_id}/indexes/{index_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections/{collection_id}/items
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `400`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/collections/{collection_id}/items
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### DELETE /v1/collections/{collection_id}/items/{fid}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections/{collection_id}/items/{fid}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `400`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### PUT /v1/collections/{collection_id}/items/{fid}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections/{collection_id}/items/{fid}/attachments
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/collections/{collection_id}/items/{fid}/attachments
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/collections/{collection_id}/items/{fid}/attachments/presign
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### DELETE /v1/collections/{collection_id}/items/{fid}/attachments/{attachment_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections/{collection_id}/items/{fid}/attachments/{attachment_id}/file
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections/{collection_id}/items/{fid}/history
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/collections/{collection_id}/items/{fid}/history/{version_id}/restore
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections/{collection_id}/items/{fid}/related/{relation_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections/{collection_id}/lineage
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections/{collection_id}/metadata
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections/{collection_id}/my-entries
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections/{collection_id}/profile
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections/{collection_id}/quality-checks
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/collections/{collection_id}/quality-checks
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections/{collection_id}/quality-checks/{report_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections/{collection_id}/quality-score
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections/{collection_id}/queryables
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections/{collection_id}/relations
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections/{collection_id}/schema
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections/{collection_id}/sharing
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### PUT /v1/collections/{collection_id}/sharing
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections/{collection_id}/submission-tokens
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/collections/{collection_id}/submission-tokens
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### DELETE /v1/collections/{collection_id}/submission-tokens/{token_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections/{collection_id}/submissions
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/collections/{collection_id}/submissions/{submission_id}/approve
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections/{collection_id}/submissions/{submission_id}/attachment
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/collections/{collection_id}/submissions/{submission_id}/reject
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections/{collection_id}/tiles
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections/{collection_id}/tiles/{tms}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections/{collection_id}/tiles/{tms}/{tileMatrix}/{tileRow}/{tileCol}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/collections/{collection_id}/tiles/{z}/{x}/{y}.mvt
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/compliance/audit
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/compliance/audit/verify
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/compliance/purges/{purge_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/compliance/tenants/{tenant_id}/purge
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/compliance/users/{user_id}/disable
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/compliance/users/{user_id}/enable
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/compliance/users/{user_id}/erase
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/compliance/users/{user_id}/export
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/configs
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### DELETE /v1/configs/by-item/{item_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/configs/by-item/{item_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### PUT /v1/configs/by-item/{item_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### DELETE /v1/configs/{config_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/configs/{config_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### PUT /v1/configs/{config_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/configs/{config_id}/revisions
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/configs/{config_id}/revisions/{version}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/configs/{config_id}/rollback
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/conformance
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### DELETE /v1/copilot/llm-settings
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/copilot/llm-settings
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### PUT /v1/copilot/llm-settings
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/copilot/usage
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/datasets/{item_id}/alerts
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/datasets/{item_id}/arcgis/aggregate
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/datasets/{item_id}/arcgis/export
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/datasets/{item_id}/arcgis/export/items
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/datasets/{item_id}/arcgis/items
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/dcat/catalog
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/dcat/datasets/{collection_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/file-triggers
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/file-triggers
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### DELETE /v1/file-triggers/{trigger_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/geocode
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/geocode/batch
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/geocode/jobs
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/geocode/jobs/{job_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### PATCH /v1/geocode/jobs/{job_id}/results/{index}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/geocode/reverse
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/groups
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/groups
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/groups/claim-mappings
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/groups/claim-mappings
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### DELETE /v1/groups/claim-mappings/{mapping_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### DELETE /v1/groups/{group_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### PATCH /v1/groups/{group_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/groups/{group_id}/members
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/groups/{group_id}/members
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### DELETE /v1/groups/{group_id}/members/{member_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/harvest/feature-layers
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/harvest/layers
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/harvest/sources
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/harvest/sources
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### DELETE /v1/harvest/sources/{source_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/harvest/sources/{source_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### PATCH /v1/harvest/sources/{source_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/harvest/sources/{source_id}/records
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/harvest/sources/{source_id}/run
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/instance
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/instance/status
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/items
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/items/facets
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### DELETE /v1/items/{item_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/items/{item_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### PATCH /v1/items/{item_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/items/{item_id}/dependencies
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/items/{item_id}/dependencies/fixes
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/items/{item_id}/derived-dashboard
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/items/{item_id}/impact
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/items/{item_id}/lineage
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/items/{item_id}/metadata
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/items/{item_id}/share-links
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/items/{item_id}/share-links
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### DELETE /v1/items/{item_id}/share-links/{link_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/items/{item_id}/sharing
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### PUT /v1/items/{item_id}/sharing
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/items/{item_id}/thumbnail
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/items/{item_id}/thumbnail
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/jobs/{job_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/jobs/{job_id}/results
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/live/collections
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/looks/tenant-{tenant_id}.css
-  endpoint added


#### GET /v1/map-icons
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/map-icons
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### DELETE /v1/map-icons/{icon_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/map-icons/{icon_id}/file
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/maps/{item_id}/export/gpkg
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/me
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/me/preferences
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### PUT /v1/me/preferences
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/me/sign-out
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/metadata-catalog
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/notifications
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/notifications/preference
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### PATCH /v1/notifications/preference
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/notifications/read-all
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/notifications/stream
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/notifications/unread-count
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/notifications/{notification_id}/read
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/ows/wfs
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/ows/wms
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/ows/wmts
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/ows/wmts/1.0.0/WMTSCapabilities.xml
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/ows/wmts/1.0.0/{layer}/{style}/{tms}/{z}/{row}/{col}.png
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/pipelines/next-run
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/pipelines/ops
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/pipelines/preview
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/pipelines/runs/{run_id}/retry
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/pipelines/target-collection
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/pipelines/{item_id}/preview
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### DELETE /v1/pipelines/{item_id}/reader-state
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/pipelines/{item_id}/reader-state
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/pipelines/{item_id}/run
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/pipelines/{item_id}/runs
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/pipelines/{item_id}/runs/{run_id}/cancel
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/pipelines/{item_id}/trigger
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/pipelines/{item_id}/webhook-tokens
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/pipelines/{item_id}/webhook-tokens
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### DELETE /v1/pipelines/{item_id}/webhook-tokens/{token_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/processes
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/processes/{process_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/processes/{process_id}/execution
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/public/configs/by-item/{item_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/public/datasets/{collection_id}/social-preview
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/public/items
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/public/items/{item_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/public/items/{item_id}/social-preview
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/public/items/{item_id}/thumbnail
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/public/robots.txt
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/public/sitemap-{n}.xml
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/public/sitemap.xml
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/public/sites/{slug}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/public/sites/{slug}/social-preview
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/public/submit/{token}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/public/submit/{token}/challenge
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/public/submit/{token}/kit
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/records
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/records/collections
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/records/collections/{catalog_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/records/collections/{catalog_id}/items
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/records/collections/{catalog_id}/items/{record_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/records/conformance
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/referentiels/communes
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/relations
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### DELETE /v1/relations/{relation_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/reports/{item_id}/runs
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/roles
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/roles
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/roles/catalog
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### DELETE /v1/roles/{role_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### PATCH /v1/roles/{role_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/samples
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/samples/{sample_id}/load
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/schemas
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/schemas/app-config
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/schemas/widgets
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/schemas/{kind}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/secrets
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/secrets
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### DELETE /v1/secrets/{secret_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### PUT /v1/secrets/{secret_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/share-links/{token}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/stac
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/stac/collections
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/stac/collections/{collection_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/stac/collections/{collection_id}/items
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `400`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/stac/collections/{collection_id}/items/{feature_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/stac/conformance
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/stac/search
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/stac/search
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/styles/qgs/import
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/styles/sld
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/styles/sld/import
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/templates/{template_id}/instances
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### DELETE /v1/tenant/brand
-  endpoint added


#### GET /v1/tenant/brand
-  endpoint added


#### PUT /v1/tenant/brand
-  endpoint added


#### GET /v1/tileMatrixSets
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/tileMatrixSets/{tms_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/uploads
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/uploads/inspect
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/uploads/presign
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/uploads/{job_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/uploads/{job_id}/cancel
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/usage/summary
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/usage/tasks
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/users
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/users/directory
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### PATCH /v1/users/{user_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/webhooks
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/webhooks
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### DELETE /v1/webhooks/{webhook_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### PATCH /v1/webhooks/{webhook_id}
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### GET /v1/webhooks/{webhook_id}/deliveries
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/webhooks/{webhook_id}/deliveries/{event_id}/replay
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/webhooks/{webhook_id}/rotate-secret
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`


#### POST /v1/xlsform/import
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `401`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `403`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `422`
- :warning: added the new `brand_not_found` enum value to the `code` response property for the response status `default`

## v0.6.0 (depuis v0.2.0)

### API Changes

#### POST /v1/admin-tools/launch/{tool}
-  endpoint added


#### POST /v1/admin-tools/session/{tool}
-  endpoint added


#### GET /v1/admin-tools/verify
-  endpoint added


#### GET /v1/admin/api-keys
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### DELETE /v1/admin/api-keys/{key_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/admin/usage
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `rateLimits` to the response with the `200` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### PUT /v1/admin/usage/limits
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/alerts/{item_id}/acknowledge
-  endpoint added


#### POST /v1/alerts/{item_id}/evaluate
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/alerts/{item_id}/evaluations
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  added the optional property `items/acknowledgedAt` to the response with the `200` status
-  added the optional property `items/acknowledgedBy` to the response with the `200` status
-  added the optional property `items/conditionMet` to the response with the `200` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/analysis/tools
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/analytics/sql
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `sql` request property's maxLength was set to `20000`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  the response's body `type` was narrowed from `any` to `object` for status `200`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `asOf` to the response with the `200` status
-  added the optional property `errors` to the response with the `422` status
-  added the optional property `lagBytes` to the response with the `200` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `columns` to the response with the `200` status
-  added the required property `rows` to the response with the `200` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `truncated` to the response with the `200` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/analytics/sql/saved
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/analytics/sql/saved
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### DELETE /v1/analytics/sql/saved/{query_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### PUT /v1/analytics/sql/saved/{query_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/api
-  endpoint added


#### GET /v1/api-keys
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/api-keys
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `scopes/anyOf[subschema #1]/items` request property's maxLength was set to `4096`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### DELETE /v1/api-keys/{key_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/app-exports
-  endpoint added


#### GET /v1/app-exports/jobs/{job_id}
-  endpoint added


#### GET /v1/basemaps
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/basemaps
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### DELETE /v1/basemaps/{basemap_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/collections
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  the endpoint scheme security `shareLinkToken` was added to the API
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/collections
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `description` request property's maxLength was set to `20000`
- :warning: the `title/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/collections/candidates
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/collections/empty
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `title` request property's maxLength was set to `4096`
- :warning: the `srid/anyOf[subschema #1]` request property's max was set to `998999.00`
- :warning: the `srid/anyOf[subschema #1]` request property's min was set to `1.00`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### DELETE /v1/collections/{collection_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/collections/{collection_id}
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  the endpoint scheme security `shareLinkToken` was added to the API
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### PATCH /v1/collections/{collection_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `attachmentFields/anyOf[subschema #1]/items/key` request property's maxLength was set to `4096`
- :warning: the `attachmentFields/anyOf[subschema #1]/items/label` request property's maxLength was set to `4096`
- :warning: the `attributeRules/anyOf[subschema #1]/items/field/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `attributeRules/anyOf[subschema #1]/items/id` request property's maxLength was set to `4096`
- :warning: the `contact/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `description/anyOf[subschema #1]` request property's maxLength was set to `20000`
- :warning: the `fieldDomains/anyOf[subschema #1]/additionalProperties/labels/anyOf[subschema #1]/additionalProperties` request property's maxLength was set to `4096` (shared schema: `FieldDomain`, also at `subtypes/anyOf[subschema #1: Subtypes]/items/items/domains/additionalProperties/labels/anyOf[subschema #1]/additionalProperties`)
- :warning: the `fieldDomains/anyOf[subschema #1]/additionalProperties/values/anyOf[subschema #1]/items/anyOf[subschema #1]` request property's maxLength was set to `4096` (shared schema: `FieldDomain`, also at `subtypes/anyOf[subschema #1: Subtypes]/items/items/domains/additionalProperties/values/anyOf[subschema #1]/items/anyOf[subschema #1]`)
- :warning: the `inspireTheme/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `keywords/anyOf[subschema #1]/items` request property's maxLength was set to `4096`
- :warning: the `language/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `license/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `licenseUri/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `lineage/anyOf[subschema #1]` request property's maxLength was set to `20000`
- :warning: the `producer/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `sensitiveFields/anyOf[subschema #1]/items` request property's maxLength was set to `4096`
- :warning: the `subtypes/anyOf[subschema #1: Subtypes]/field` request property's maxLength was set to `4096`
- :warning: the `subtypes/anyOf[subschema #1: Subtypes]/items/items/label` request property's maxLength was set to `4096`
- :warning: the `subtypes/anyOf[subschema #1: Subtypes]/items/items/value/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `title/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `updateFrequency/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `version/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  added the new optional request property `offlineEnabled`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/collections/{collection_id}/aggregate
- :warning: removed `subschema #1, subschema #2` from the `groupBy` request property `anyOf` list
- :warning: the `agg` request property's maxLength was set to `4096`
- :warning: the `field/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `filters/additionalProperties` request property's maxLength was set to `4096`
- :warning: the `measures/anyOf[subschema #1]/items/agg` request property's maxLength was set to `4096`
- :warning: the `measures/anyOf[subschema #1]/items/field/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `measures/anyOf[subschema #1]/items/label/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `measures/anyOf[subschema #1]/items/metric/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `orderBy/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `split/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `timeZone/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  the endpoint scheme security `shareLinkToken` was added to the API
-  added the new optional request property `dimensions`
-  added the new optional request property `measures/anyOf[subschema #1]/items/denominator`
-  added the new optional request property `measures/anyOf[subschema #1]/items/numerator`
-  added `subschema #1, subschema #2` to the `groupBy` request property `anyOf` list
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/collections/{collection_id}/analysis
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `otherCollectionId/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `title/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `tool` request property's maxLength was set to `4096`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/collections/{collection_id}/changes
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/collections/{collection_id}/collect-kit
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/collections/{collection_id}/export
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: removed `subschema #1, subschema #2` from the `groupBy` request property `anyOf` list
- :warning: the `agg` request property's maxLength was set to `4096`
- :warning: the `field/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `filters/additionalProperties` request property's maxLength was set to `4096`
- :warning: the `measures/anyOf[subschema #1]/items/agg` request property's maxLength was set to `4096`
- :warning: the `measures/anyOf[subschema #1]/items/field/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `measures/anyOf[subschema #1]/items/label/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `measures/anyOf[subschema #1]/items/metric/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `orderBy/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `split/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `timeZone/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  added the new optional request property `dimensions`
-  added the new optional request property `measures/anyOf[subschema #1]/items/denominator`
-  added the new optional request property `measures/anyOf[subschema #1]/items/numerator`
-  added `subschema #1, subschema #2` to the `groupBy` request property `anyOf` list
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/collections/{collection_id}/export/items
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/collections/{collection_id}/export/jobs/{job_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/collections/{collection_id}/export/jobs/{job_id}/cancel
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/collections/{collection_id}/geo-limits
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### DELETE /v1/collections/{collection_id}/geo-limits/{target_type}/{target_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### PUT /v1/collections/{collection_id}/geo-limits/{target_type}/{target_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/collections/{collection_id}/impact
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/collections/{collection_id}/indexes
-  endpoint added


#### POST /v1/collections/{collection_id}/indexes
-  endpoint added


#### DELETE /v1/collections/{collection_id}/indexes/{index_id}
-  endpoint added


#### GET /v1/collections/{collection_id}/items
- :warning: for the `query` request parameter `limit`, the max was set to `1000.00`
- :warning: deleted the `header` request parameter `authorization`
-  the endpoint scheme security `shareLinkToken` was added to the API
-  media type `application/json` was changed to a more specific media type `application/geo+json` for the response status `200`
-  added the non-success response with the status `400`
-  added the non-success response with the status `401`
-  removed the non-success response with the status `422`


#### POST /v1/collections/{collection_id}/items
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### DELETE /v1/collections/{collection_id}/items/{fid}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/collections/{collection_id}/items/{fid}
- :warning: deleted the `header` request parameter `authorization`
-  the endpoint scheme security `shareLinkToken` was added to the API
-  media type `application/json` was changed to a more specific media type `application/geo+json` for the response status `200`
-  added the non-success response with the status `400`
-  added the non-success response with the status `401`
-  removed the non-success response with the status `422`


#### PUT /v1/collections/{collection_id}/items/{fid}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/collections/{collection_id}/items/{fid}/attachments
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  the endpoint scheme security `shareLinkToken` was added to the API
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/collections/{collection_id}/items/{fid}/attachments
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `contentType` request property's maxLength was set to `4096`
- :warning: the `fieldKey` request property's maxLength was set to `4096`
- :warning: the `filename` request property's maxLength was set to `4096`
- :warning: the `key` request property's maxLength was set to `4096`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/collections/{collection_id}/items/{fid}/attachments/presign
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `contentType` request property's maxLength was set to `4096`
- :warning: the `fieldKey` request property's maxLength was set to `4096`
- :warning: the `filename` request property's maxLength was set to `4096`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### DELETE /v1/collections/{collection_id}/items/{fid}/attachments/{attachment_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/collections/{collection_id}/items/{fid}/attachments/{attachment_id}/file
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  the endpoint scheme security `shareLinkToken` was added to the API
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/collections/{collection_id}/items/{fid}/history
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/collections/{collection_id}/items/{fid}/history/{version_id}/restore
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/collections/{collection_id}/items/{fid}/related/{relation_id}
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  the endpoint scheme security `shareLinkToken` was added to the API
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  the response property `numberMatched` became required for the status `200`
-  added the required property `code` to the response with the `422` status
-  added the required property `features/items/id` to the response with the `200` status
-  added the required property `features/items/properties` to the response with the `200` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/collections/{collection_id}/lineage
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/collections/{collection_id}/metadata
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  the endpoint scheme security `shareLinkToken` was added to the API
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/collections/{collection_id}/my-entries
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/collections/{collection_id}/profile
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  the endpoint scheme security `shareLinkToken` was added to the API
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the optional property `errors` to the response with the `422` status
-  added the optional property `lagBytes` to the response with the `200` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/collections/{collection_id}/quality-checks
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `items/score` to the response with the `200` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/collections/{collection_id}/quality-checks
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `score` to the response with the `202` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/collections/{collection_id}/quality-checks/{report_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `score` to the response with the `200` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/collections/{collection_id}/quality-score
-  endpoint added


#### GET /v1/collections/{collection_id}/queryables
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  the endpoint scheme security `shareLinkToken` was added to the API
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/collections/{collection_id}/relations
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/collections/{collection_id}/schema
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  the endpoint scheme security `shareLinkToken` was added to the API
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/collections/{collection_id}/sharing
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  the `groups/items/groupId` response property's maxLength was set to `4096` for the response status `200`
-  the `groups/items/name/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### PUT /v1/collections/{collection_id}/sharing
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `groups/items/groupId` request property's maxLength was set to `4096`
- :warning: the `groups/items/name/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  the `groups/items/groupId` response property's maxLength was set to `4096` for the response status `200`
-  the `groups/items/name/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/collections/{collection_id}/submission-tokens
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/collections/{collection_id}/submission-tokens
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `expiresInDays` request property's max was decreased to `90.00`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### DELETE /v1/collections/{collection_id}/submission-tokens/{token_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/collections/{collection_id}/submissions
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/collections/{collection_id}/submissions/{submission_id}/approve
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/collections/{collection_id}/submissions/{submission_id}/attachment
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/collections/{collection_id}/submissions/{submission_id}/reject
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/collections/{collection_id}/tiles
-  endpoint added


#### GET /v1/collections/{collection_id}/tiles/{tms}
-  endpoint added


#### GET /v1/collections/{collection_id}/tiles/{tms}/{tileMatrix}/{tileRow}/{tileCol}
-  endpoint added


#### GET /v1/collections/{collection_id}/tiles/{z}/{x}/{y}.mvt
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  the endpoint scheme security `shareLinkToken` was added to the API
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/compliance/audit
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/compliance/audit/verify
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/compliance/purges/{purge_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the `status` response property for the response status `200` was restricted to a list of enum values
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/compliance/tenants/{tenant_id}/purge
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `confirmSlug` request property's maxLength was set to `4096`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/compliance/users/{user_id}/disable
-  endpoint added


#### POST /v1/compliance/users/{user_id}/enable
-  endpoint added


#### POST /v1/compliance/users/{user_id}/erase
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `confirmUsername` request property's maxLength was set to `4096`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/compliance/users/{user_id}/export
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/configs
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: removed `subschema #1, subschema #2` from the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/groupBy` request property `anyOf` list
- :warning: the `config/report/anyOf[subschema #1: ReportSchedulePayload]/channels` request property's maxItems was set to `20`
- :warning: the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/agg` request property's maxLength was set to `4096`
- :warning: the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/field/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/filters/additionalProperties` request property's maxLength was set to `4096`
- :warning: the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/agg` request property's maxLength was set to `4096`
- :warning: the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/field/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/label/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/metric/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/orderBy/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/split/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/timeZone/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `slug/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `title` request property's maxLength was set to `4096`
- :warning: added `subschema #1, subschema #2` to the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/groupBy` response property `anyOf` list for the response status `201`
- :warning: the response property `config/report/anyOf[subschema #1: ReportSchedulePayload]/bookmarkItemId` became nullable for the status `201`
- :warning: the response property `config/report/anyOf[subschema #1: ReportSchedulePayload]/bookmarkItemId` became optional for the status `201`
- :warning: added the new `xlsx` enum value to the `config/report/anyOf[subschema #1: ReportSchedulePayload]/format` response property for the response status `201`
- :warning: response property `config/report/anyOf[subschema #1: ReportSchedulePayload]/bookmarkItemId` list-of-types was widened by adding types `null` to media type `application/json` of response `201`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  added the new optional request property `config/alert/anyOf[subschema #1: AlertRulePayload]/condition/forEvaluations`
-  added the new optional request property `config/alert/anyOf[subschema #1: AlertRulePayload]/query/dimensions`
-  added the new optional request property `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/denominator`
-  added the new optional request property `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/numerator`
-  added the new optional request property `config/alert/anyOf[subschema #1: AlertRulePayload]/silencedUntil`
-  added the new optional request property `config/alert/anyOf[subschema #1: AlertRulePayload]/window`
-  added the new optional request property `config/dataSources/items/live`
-  added the new optional request property `config/dataset/anyOf[subschema #1: DatasetPayload]/dimensions`
-  added the new optional request property `config/dataset/anyOf[subschema #1: DatasetPayload]/filters`
-  added the new optional request property `config/dataset/anyOf[subschema #1: DatasetPayload]/metrics/additionalProperties/denominator`
-  added the new optional request property `config/dataset/anyOf[subschema #1: DatasetPayload]/metrics/additionalProperties/numerator`
-  added the new optional request property `config/report/anyOf[subschema #1: ReportSchedulePayload]/collectionId`
-  added the new optional request property `config/report/anyOf[subschema #1: ReportSchedulePayload]/layout`
-  added the new optional request property `config/schemaVersion`
-  added `subschema #1, subschema #2` to the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/groupBy` request property `anyOf` list
-  the request property `config/report/anyOf[subschema #1: ReportSchedulePayload]/bookmarkItemId` became nullable
-  the request property `config/report/anyOf[subschema #1: ReportSchedulePayload]/bookmarkItemId` became optional
-  the `version` request property default value `1.00` was removed
-  request property `config/version` deprecated
-  added the new `xlsx` enum value to the request property `config/report/anyOf[subschema #1: ReportSchedulePayload]/format`
-  request property `config/report/anyOf[subschema #1: ReportSchedulePayload]/bookmarkItemId` list-of-types was widened by adding types `null` to media type `application/json`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/condition/forEvaluations` to the response with the `201` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/query/dimensions` to the response with the `201` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/denominator` to the response with the `201` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/numerator` to the response with the `201` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/silencedUntil` to the response with the `201` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/window` to the response with the `201` status
-  added the optional property `config/dataSources/items/live` to the response with the `201` status
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/dimensions` to the response with the `201` status
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/filters` to the response with the `201` status
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/metrics/additionalProperties/denominator` to the response with the `201` status
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/metrics/additionalProperties/numerator` to the response with the `201` status
-  added the optional property `config/report/anyOf[subschema #1: ReportSchedulePayload]/collectionId` to the response with the `201` status
-  added the optional property `config/report/anyOf[subschema #1: ReportSchedulePayload]/layout` to the response with the `201` status
-  added the optional property `config/schemaVersion` to the response with the `201` status
-  added the optional property `errors` to the response with the `422` status
-  removed `subschema #1, subschema #2` from the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/groupBy` response property `anyOf` list for the response status `201`
-  the response property `detail` became required for the status `422`
-  the `version` response's property default value `1.00` was removed for the status `201`
-  response property `config/version` deprecated
-  the `config/report/anyOf[subschema #1: ReportSchedulePayload]/channels` response property's maxItems was set to `20` for the response status `201`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/agg` response property's maxLength was set to `4096` for the response status `201`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/field/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `201`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/filters/additionalProperties` response property's maxLength was set to `4096` for the response status `201`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/agg` response property's maxLength was set to `4096` for the response status `201`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/field/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `201`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/label/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `201`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/metric/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `201`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/orderBy/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `201`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/split/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `201`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/timeZone/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `201`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### DELETE /v1/configs/by-item/{item_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/configs/by-item/{item_id}
- :warning: added `subschema #1, subschema #2` to the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/groupBy` response property `anyOf` list for the response status `200`
- :warning: the response property `config/report/anyOf[subschema #1: ReportSchedulePayload]/bookmarkItemId` became nullable for the status `200`
- :warning: the response property `config/report/anyOf[subschema #1: ReportSchedulePayload]/bookmarkItemId` became optional for the status `200`
- :warning: added the new `xlsx` enum value to the `config/report/anyOf[subschema #1: ReportSchedulePayload]/format` response property for the response status `200`
- :warning: response property `config/report/anyOf[subschema #1: ReportSchedulePayload]/bookmarkItemId` list-of-types was widened by adding types `null` to media type `application/json` of response `200`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  the endpoint scheme security `shareLinkToken` was added to the API
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/condition/forEvaluations` to the response with the `200` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/query/dimensions` to the response with the `200` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/denominator` to the response with the `200` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/numerator` to the response with the `200` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/silencedUntil` to the response with the `200` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/window` to the response with the `200` status
-  added the optional property `config/dataSources/items/live` to the response with the `200` status
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/dimensions` to the response with the `200` status
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/filters` to the response with the `200` status
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/metrics/additionalProperties/denominator` to the response with the `200` status
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/metrics/additionalProperties/numerator` to the response with the `200` status
-  added the optional property `config/report/anyOf[subschema #1: ReportSchedulePayload]/collectionId` to the response with the `200` status
-  added the optional property `config/report/anyOf[subschema #1: ReportSchedulePayload]/layout` to the response with the `200` status
-  added the optional property `config/schemaVersion` to the response with the `200` status
-  added the optional property `errors` to the response with the `422` status
-  removed `subschema #1, subschema #2` from the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/groupBy` response property `anyOf` list for the response status `200`
-  the response property `detail` became required for the status `422`
-  the `version` response's property default value `1.00` was removed for the status `200`
-  response property `config/version` deprecated
-  the `config/report/anyOf[subschema #1: ReportSchedulePayload]/channels` response property's maxItems was set to `20` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/agg` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/field/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/filters/additionalProperties` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/agg` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/field/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/label/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/metric/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/orderBy/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/split/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/timeZone/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### PUT /v1/configs/by-item/{item_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: removed `subschema #1, subschema #2` from the `alert/anyOf[subschema #1: AlertRulePayload]/query/groupBy` request property `anyOf` list
- :warning: the `report/anyOf[subschema #1: ReportSchedulePayload]/channels` request property's maxItems was set to `20`
- :warning: the `alert/anyOf[subschema #1: AlertRulePayload]/query/agg` request property's maxLength was set to `4096`
- :warning: the `alert/anyOf[subschema #1: AlertRulePayload]/query/field/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `alert/anyOf[subschema #1: AlertRulePayload]/query/filters/additionalProperties` request property's maxLength was set to `4096`
- :warning: the `alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/agg` request property's maxLength was set to `4096`
- :warning: the `alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/field/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/label/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/metric/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `alert/anyOf[subschema #1: AlertRulePayload]/query/orderBy/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `alert/anyOf[subschema #1: AlertRulePayload]/query/split/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `alert/anyOf[subschema #1: AlertRulePayload]/query/timeZone/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: added `subschema #1, subschema #2` to the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/groupBy` response property `anyOf` list for the response status `200`
- :warning: the response property `config/report/anyOf[subschema #1: ReportSchedulePayload]/bookmarkItemId` became nullable for the status `200`
- :warning: the response property `config/report/anyOf[subschema #1: ReportSchedulePayload]/bookmarkItemId` became optional for the status `200`
- :warning: added the new `xlsx` enum value to the `config/report/anyOf[subschema #1: ReportSchedulePayload]/format` response property for the response status `200`
- :warning: response property `config/report/anyOf[subschema #1: ReportSchedulePayload]/bookmarkItemId` list-of-types was widened by adding types `null` to media type `application/json` of response `200`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  added the new optional request property `alert/anyOf[subschema #1: AlertRulePayload]/condition/forEvaluations`
-  added the new optional request property `alert/anyOf[subschema #1: AlertRulePayload]/query/dimensions`
-  added the new optional request property `alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/denominator`
-  added the new optional request property `alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/numerator`
-  added the new optional request property `alert/anyOf[subschema #1: AlertRulePayload]/silencedUntil`
-  added the new optional request property `alert/anyOf[subschema #1: AlertRulePayload]/window`
-  added the new optional request property `dataSources/items/live`
-  added the new optional request property `dataset/anyOf[subschema #1: DatasetPayload]/dimensions`
-  added the new optional request property `dataset/anyOf[subschema #1: DatasetPayload]/filters`
-  added the new optional request property `dataset/anyOf[subschema #1: DatasetPayload]/metrics/additionalProperties/denominator`
-  added the new optional request property `dataset/anyOf[subschema #1: DatasetPayload]/metrics/additionalProperties/numerator`
-  added the new optional request property `report/anyOf[subschema #1: ReportSchedulePayload]/collectionId`
-  added the new optional request property `report/anyOf[subschema #1: ReportSchedulePayload]/layout`
-  added the new optional request property `schemaVersion`
-  added `subschema #1, subschema #2` to the `alert/anyOf[subschema #1: AlertRulePayload]/query/groupBy` request property `anyOf` list
-  the request property `report/anyOf[subschema #1: ReportSchedulePayload]/bookmarkItemId` became nullable
-  the request property `report/anyOf[subschema #1: ReportSchedulePayload]/bookmarkItemId` became optional
-  the `version` request property default value `1.00` was removed
-  request property `version` deprecated
-  added the new `xlsx` enum value to the request property `report/anyOf[subschema #1: ReportSchedulePayload]/format`
-  request property `report/anyOf[subschema #1: ReportSchedulePayload]/bookmarkItemId` list-of-types was widened by adding types `null` to media type `application/json`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/condition/forEvaluations` to the response with the `200` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/query/dimensions` to the response with the `200` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/denominator` to the response with the `200` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/numerator` to the response with the `200` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/silencedUntil` to the response with the `200` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/window` to the response with the `200` status
-  added the optional property `config/dataSources/items/live` to the response with the `200` status
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/dimensions` to the response with the `200` status
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/filters` to the response with the `200` status
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/metrics/additionalProperties/denominator` to the response with the `200` status
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/metrics/additionalProperties/numerator` to the response with the `200` status
-  added the optional property `config/report/anyOf[subschema #1: ReportSchedulePayload]/collectionId` to the response with the `200` status
-  added the optional property `config/report/anyOf[subschema #1: ReportSchedulePayload]/layout` to the response with the `200` status
-  added the optional property `config/schemaVersion` to the response with the `200` status
-  added the optional property `errors` to the response with the `422` status
-  removed `subschema #1, subschema #2` from the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/groupBy` response property `anyOf` list for the response status `200`
-  the response property `detail` became required for the status `422`
-  the `version` response's property default value `1.00` was removed for the status `200`
-  response property `config/version` deprecated
-  the `config/report/anyOf[subschema #1: ReportSchedulePayload]/channels` response property's maxItems was set to `20` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/agg` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/field/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/filters/additionalProperties` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/agg` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/field/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/label/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/metric/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/orderBy/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/split/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/timeZone/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### DELETE /v1/configs/{config_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/configs/{config_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: added `subschema #1, subschema #2` to the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/groupBy` response property `anyOf` list for the response status `200`
- :warning: the response property `config/report/anyOf[subschema #1: ReportSchedulePayload]/bookmarkItemId` became nullable for the status `200`
- :warning: the response property `config/report/anyOf[subschema #1: ReportSchedulePayload]/bookmarkItemId` became optional for the status `200`
- :warning: added the new `xlsx` enum value to the `config/report/anyOf[subschema #1: ReportSchedulePayload]/format` response property for the response status `200`
- :warning: response property `config/report/anyOf[subschema #1: ReportSchedulePayload]/bookmarkItemId` list-of-types was widened by adding types `null` to media type `application/json` of response `200`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/condition/forEvaluations` to the response with the `200` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/query/dimensions` to the response with the `200` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/denominator` to the response with the `200` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/numerator` to the response with the `200` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/silencedUntil` to the response with the `200` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/window` to the response with the `200` status
-  added the optional property `config/dataSources/items/live` to the response with the `200` status
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/dimensions` to the response with the `200` status
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/filters` to the response with the `200` status
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/metrics/additionalProperties/denominator` to the response with the `200` status
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/metrics/additionalProperties/numerator` to the response with the `200` status
-  added the optional property `config/report/anyOf[subschema #1: ReportSchedulePayload]/collectionId` to the response with the `200` status
-  added the optional property `config/report/anyOf[subschema #1: ReportSchedulePayload]/layout` to the response with the `200` status
-  added the optional property `config/schemaVersion` to the response with the `200` status
-  added the optional property `errors` to the response with the `422` status
-  removed `subschema #1, subschema #2` from the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/groupBy` response property `anyOf` list for the response status `200`
-  the response property `detail` became required for the status `422`
-  the `version` response's property default value `1.00` was removed for the status `200`
-  response property `config/version` deprecated
-  the `config/report/anyOf[subschema #1: ReportSchedulePayload]/channels` response property's maxItems was set to `20` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/agg` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/field/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/filters/additionalProperties` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/agg` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/field/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/label/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/metric/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/orderBy/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/split/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/timeZone/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### PUT /v1/configs/{config_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: removed `subschema #1, subschema #2` from the `alert/anyOf[subschema #1: AlertRulePayload]/query/groupBy` request property `anyOf` list
- :warning: the `report/anyOf[subschema #1: ReportSchedulePayload]/channels` request property's maxItems was set to `20`
- :warning: the `alert/anyOf[subschema #1: AlertRulePayload]/query/agg` request property's maxLength was set to `4096`
- :warning: the `alert/anyOf[subschema #1: AlertRulePayload]/query/field/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `alert/anyOf[subschema #1: AlertRulePayload]/query/filters/additionalProperties` request property's maxLength was set to `4096`
- :warning: the `alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/agg` request property's maxLength was set to `4096`
- :warning: the `alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/field/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/label/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/metric/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `alert/anyOf[subschema #1: AlertRulePayload]/query/orderBy/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `alert/anyOf[subschema #1: AlertRulePayload]/query/split/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `alert/anyOf[subschema #1: AlertRulePayload]/query/timeZone/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: added `subschema #1, subschema #2` to the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/groupBy` response property `anyOf` list for the response status `200`
- :warning: the response property `config/report/anyOf[subschema #1: ReportSchedulePayload]/bookmarkItemId` became nullable for the status `200`
- :warning: the response property `config/report/anyOf[subschema #1: ReportSchedulePayload]/bookmarkItemId` became optional for the status `200`
- :warning: added the new `xlsx` enum value to the `config/report/anyOf[subschema #1: ReportSchedulePayload]/format` response property for the response status `200`
- :warning: response property `config/report/anyOf[subschema #1: ReportSchedulePayload]/bookmarkItemId` list-of-types was widened by adding types `null` to media type `application/json` of response `200`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  added the new optional request property `alert/anyOf[subschema #1: AlertRulePayload]/condition/forEvaluations`
-  added the new optional request property `alert/anyOf[subschema #1: AlertRulePayload]/query/dimensions`
-  added the new optional request property `alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/denominator`
-  added the new optional request property `alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/numerator`
-  added the new optional request property `alert/anyOf[subschema #1: AlertRulePayload]/silencedUntil`
-  added the new optional request property `alert/anyOf[subschema #1: AlertRulePayload]/window`
-  added the new optional request property `dataSources/items/live`
-  added the new optional request property `dataset/anyOf[subschema #1: DatasetPayload]/dimensions`
-  added the new optional request property `dataset/anyOf[subschema #1: DatasetPayload]/filters`
-  added the new optional request property `dataset/anyOf[subschema #1: DatasetPayload]/metrics/additionalProperties/denominator`
-  added the new optional request property `dataset/anyOf[subschema #1: DatasetPayload]/metrics/additionalProperties/numerator`
-  added the new optional request property `report/anyOf[subschema #1: ReportSchedulePayload]/collectionId`
-  added the new optional request property `report/anyOf[subschema #1: ReportSchedulePayload]/layout`
-  added the new optional request property `schemaVersion`
-  added `subschema #1, subschema #2` to the `alert/anyOf[subschema #1: AlertRulePayload]/query/groupBy` request property `anyOf` list
-  the request property `report/anyOf[subschema #1: ReportSchedulePayload]/bookmarkItemId` became nullable
-  the request property `report/anyOf[subschema #1: ReportSchedulePayload]/bookmarkItemId` became optional
-  the `version` request property default value `1.00` was removed
-  request property `version` deprecated
-  added the new `xlsx` enum value to the request property `report/anyOf[subschema #1: ReportSchedulePayload]/format`
-  request property `report/anyOf[subschema #1: ReportSchedulePayload]/bookmarkItemId` list-of-types was widened by adding types `null` to media type `application/json`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/condition/forEvaluations` to the response with the `200` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/query/dimensions` to the response with the `200` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/denominator` to the response with the `200` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/numerator` to the response with the `200` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/silencedUntil` to the response with the `200` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/window` to the response with the `200` status
-  added the optional property `config/dataSources/items/live` to the response with the `200` status
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/dimensions` to the response with the `200` status
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/filters` to the response with the `200` status
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/metrics/additionalProperties/denominator` to the response with the `200` status
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/metrics/additionalProperties/numerator` to the response with the `200` status
-  added the optional property `config/report/anyOf[subschema #1: ReportSchedulePayload]/collectionId` to the response with the `200` status
-  added the optional property `config/report/anyOf[subschema #1: ReportSchedulePayload]/layout` to the response with the `200` status
-  added the optional property `config/schemaVersion` to the response with the `200` status
-  added the optional property `errors` to the response with the `422` status
-  removed `subschema #1, subschema #2` from the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/groupBy` response property `anyOf` list for the response status `200`
-  the response property `detail` became required for the status `422`
-  the `version` response's property default value `1.00` was removed for the status `200`
-  response property `config/version` deprecated
-  the `config/report/anyOf[subschema #1: ReportSchedulePayload]/channels` response property's maxItems was set to `20` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/agg` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/field/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/filters/additionalProperties` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/agg` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/field/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/label/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/metric/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/orderBy/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/split/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/timeZone/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/configs/{config_id}/revisions
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/configs/{config_id}/revisions/{version}
-  endpoint added


#### POST /v1/configs/{config_id}/rollback
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: added `subschema #1, subschema #2` to the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/groupBy` response property `anyOf` list for the response status `200`
- :warning: the response property `config/report/anyOf[subschema #1: ReportSchedulePayload]/bookmarkItemId` became nullable for the status `200`
- :warning: the response property `config/report/anyOf[subschema #1: ReportSchedulePayload]/bookmarkItemId` became optional for the status `200`
- :warning: added the new `xlsx` enum value to the `config/report/anyOf[subschema #1: ReportSchedulePayload]/format` response property for the response status `200`
- :warning: response property `config/report/anyOf[subschema #1: ReportSchedulePayload]/bookmarkItemId` list-of-types was widened by adding types `null` to media type `application/json` of response `200`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/condition/forEvaluations` to the response with the `200` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/query/dimensions` to the response with the `200` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/denominator` to the response with the `200` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/numerator` to the response with the `200` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/silencedUntil` to the response with the `200` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/window` to the response with the `200` status
-  added the optional property `config/dataSources/items/live` to the response with the `200` status
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/dimensions` to the response with the `200` status
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/filters` to the response with the `200` status
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/metrics/additionalProperties/denominator` to the response with the `200` status
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/metrics/additionalProperties/numerator` to the response with the `200` status
-  added the optional property `config/report/anyOf[subschema #1: ReportSchedulePayload]/collectionId` to the response with the `200` status
-  added the optional property `config/report/anyOf[subschema #1: ReportSchedulePayload]/layout` to the response with the `200` status
-  added the optional property `config/schemaVersion` to the response with the `200` status
-  added the optional property `errors` to the response with the `422` status
-  removed `subschema #1, subschema #2` from the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/groupBy` response property `anyOf` list for the response status `200`
-  the response property `detail` became required for the status `422`
-  the `version` response's property default value `1.00` was removed for the status `200`
-  response property `config/version` deprecated
-  the `config/report/anyOf[subschema #1: ReportSchedulePayload]/channels` response property's maxItems was set to `20` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/agg` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/field/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/filters/additionalProperties` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/agg` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/field/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/label/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/metric/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/orderBy/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/split/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/timeZone/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### DELETE /v1/copilot/llm-settings
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/copilot/llm-settings
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### PUT /v1/copilot/llm-settings
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/copilot/turn
-  endpoint added


#### POST /v1/copilot/turn/stream
-  endpoint added


#### GET /v1/copilot/usage
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/datasets/{item_id}/alerts
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/datasets/{item_id}/arcgis/aggregate
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: removed `subschema #1, subschema #2` from the `groupBy` request property `anyOf` list
- :warning: the `agg` request property's maxLength was set to `4096`
- :warning: the `field/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `filters/additionalProperties` request property's maxLength was set to `4096`
- :warning: the `measures/anyOf[subschema #1]/items/agg` request property's maxLength was set to `4096`
- :warning: the `measures/anyOf[subschema #1]/items/field/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `measures/anyOf[subschema #1]/items/label/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `measures/anyOf[subschema #1]/items/metric/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `orderBy/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `split/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `timeZone/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  added the new optional request property `dimensions`
-  added the new optional request property `measures/anyOf[subschema #1]/items/denominator`
-  added the new optional request property `measures/anyOf[subschema #1]/items/numerator`
-  added `subschema #1, subschema #2` to the `groupBy` request property `anyOf` list
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/datasets/{item_id}/arcgis/export
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: removed `subschema #1, subschema #2` from the `groupBy` request property `anyOf` list
- :warning: the `agg` request property's maxLength was set to `4096`
- :warning: the `field/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `filters/additionalProperties` request property's maxLength was set to `4096`
- :warning: the `measures/anyOf[subschema #1]/items/agg` request property's maxLength was set to `4096`
- :warning: the `measures/anyOf[subschema #1]/items/field/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `measures/anyOf[subschema #1]/items/label/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `measures/anyOf[subschema #1]/items/metric/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `orderBy/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `split/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `timeZone/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  added the new optional request property `dimensions`
-  added the new optional request property `measures/anyOf[subschema #1]/items/denominator`
-  added the new optional request property `measures/anyOf[subschema #1]/items/numerator`
-  added `subschema #1, subschema #2` to the `groupBy` request property `anyOf` list
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/datasets/{item_id}/arcgis/export/items
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/datasets/{item_id}/arcgis/items
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/dcat/catalog
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  the endpoint scheme security `shareLinkToken` was added to the API
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/dcat/datasets/{collection_id}
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  the endpoint scheme security `shareLinkToken` was added to the API
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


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


#### GET /v1/file-triggers
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/file-triggers
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `pipelineItemId` request property's maxLength was set to `4096`
- :warning: the `prefix` request property's maxLength was set to `4096`
- :warning: the `secretName` request property's maxLength was set to `4096`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### DELETE /v1/file-triggers/{trigger_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/geocode
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  added the optional property `results/items/score` to the response with the `200` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/geocode/batch
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `addresses/items` request property's maxLength was set to `4096`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  endpoint deprecated with sunset date `2027-07-01`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  added the optional property `results/items/corrected` to the response with the `200` status
-  added the optional property `results/items/score` to the response with the `200` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/geocode/jobs
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `addresses/items` request property's maxLength was set to `4096`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  added the optional property `quality` to the response with the `202` status
-  added the optional property `results/anyOf[subschema #1]/items/corrected` to the response with the `202` status
-  added the optional property `results/anyOf[subschema #1]/items/score` to the response with the `202` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/geocode/jobs/{job_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  added the optional property `quality` to the response with the `200` status
-  added the optional property `results/anyOf[subschema #1]/items/corrected` to the response with the `200` status
-  added the optional property `results/anyOf[subschema #1]/items/score` to the response with the `200` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### PATCH /v1/geocode/jobs/{job_id}/results/{index}
-  endpoint added


#### GET /v1/geocode/reverse
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  added the optional property `result/anyOf[subschema #1: GeocodeResult]/score` to the response with the `200` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/groups
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/groups
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/groups/claim-mappings
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/groups/claim-mappings
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `groupId` request property's maxLength was set to `4096`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### DELETE /v1/groups/claim-mappings/{mapping_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### DELETE /v1/groups/{group_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### PATCH /v1/groups/{group_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/groups/{group_id}/members
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/groups/{group_id}/members
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `userId` request property's maxLength was set to `4096`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### DELETE /v1/groups/{group_id}/members/{member_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/harvest/feature-layers
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/harvest/layers
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/harvest/sources
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/harvest/sources
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### DELETE /v1/harvest/sources/{source_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/harvest/sources/{source_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### PATCH /v1/harvest/sources/{source_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/harvest/sources/{source_id}/records
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/harvest/sources/{source_id}/run
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/instance/status
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/items
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the `items/items/resourceType` response property for the response status `200` was restricted to a list of enum values
-  the response property `detail` became required for the status `422`
-  the `items/items/bbox/anyOf[subschema #1]` response property's maxItems was set to `4` for the response status `200`
-  the `items/items/bbox/anyOf[subschema #1]` response property's minItems was set to `4` for the response status `200`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/items/facets
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### DELETE /v1/items/{item_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/items/{item_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the `resourceType` response property for the response status `200` was restricted to a list of enum values
-  the response property `detail` became required for the status `422`
-  the `bbox/anyOf[subschema #1]` response property's maxItems was set to `4` for the response status `200`
-  the `bbox/anyOf[subschema #1]` response property's minItems was set to `4` for the response status `200`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### PATCH /v1/items/{item_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `abstract/anyOf[subschema #1]` request property's maxLength was set to `20000`
- :warning: the `categories/anyOf[subschema #1]/items` request property's maxLength was set to `4096`
- :warning: the `keywords/anyOf[subschema #1]/items` request property's maxLength was set to `4096`
- :warning: the `language/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `license/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `slug/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `title/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the `resourceType` response property for the response status `200` was restricted to a list of enum values
-  the response property `detail` became required for the status `422`
-  the `bbox/anyOf[subschema #1]` response property's maxItems was set to `4` for the response status `200`
-  the `bbox/anyOf[subschema #1]` response property's minItems was set to `4` for the response status `200`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/items/{item_id}/dependencies
-  endpoint added


#### POST /v1/items/{item_id}/dependencies/fixes
-  endpoint added


#### POST /v1/items/{item_id}/derived-dashboard
-  endpoint added


#### GET /v1/items/{item_id}/impact
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/items/{item_id}/lineage
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/items/{item_id}/metadata
-  endpoint added


#### GET /v1/items/{item_id}/share-links
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  added the optional property `items/allowedOrigins` to the response with the `200` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/items/{item_id}/share-links
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  added the new optional `header` request parameter `Idempotency-Key`
-  added the new optional request property `allowedOrigins`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### DELETE /v1/items/{item_id}/share-links/{link_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/items/{item_id}/sharing
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  the `groups/items/groupId` response property's maxLength was set to `4096` for the response status `200`
-  the `groups/items/name/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### PUT /v1/items/{item_id}/sharing
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `groups/items/groupId` request property's maxLength was set to `4096`
- :warning: the `groups/items/name/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/items/{item_id}/thumbnail
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/items/{item_id}/thumbnail
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/jobs/{job_id}
-  endpoint added


#### GET /v1/jobs/{job_id}/results
-  endpoint added


#### GET /v1/live/collections
-  endpoint added


#### GET /v1/map-icons
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/map-icons
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### DELETE /v1/map-icons/{icon_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/map-icons/{icon_id}/file
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  the endpoint scheme security `shareLinkToken` was added to the API
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/maps/{item_id}/export/gpkg
-  endpoint added


#### GET /v1/me
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `copilotProviderHost` to the response with the `200` status
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/me/preferences
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  the `timezone/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### PUT /v1/me/preferences
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `timezone/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  the `timezone/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/me/sign-out
-  endpoint added


#### GET /v1/metadata-catalog
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/notifications
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the `notifications/items/itemResourceType/anyOf[subschema #1]` response property for the response status `200` was restricted to a list of enum values
-  the `notifications/items/kind` response property for the response status `200` was restricted to a list of enum values
-  the `notifications/items/status` response property for the response status `200` was restricted to a list of enum values
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/notifications/preference
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### PATCH /v1/notifications/preference
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `value` request property's maxLength was set to `4096`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/notifications/read-all
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/notifications/stream
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/notifications/unread-count
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/notifications/{notification_id}/read
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the `itemResourceType/anyOf[subschema #1]` response property for the response status `200` was restricted to a list of enum values
-  the `kind` response property for the response status `200` was restricted to a list of enum values
-  the `status` response property for the response status `200` was restricted to a list of enum values
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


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


#### GET /v1/processes
-  endpoint added


#### GET /v1/processes/{process_id}
-  endpoint added


#### POST /v1/processes/{process_id}/execution
-  endpoint added


#### GET /v1/public/configs/by-item/{item_id}
- :warning: added `subschema #1, subschema #2` to the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/groupBy` response property `anyOf` list for the response status `200`
- :warning: the response property `config/report/anyOf[subschema #1: ReportSchedulePayload]/bookmarkItemId` became nullable for the status `200`
- :warning: the response property `config/report/anyOf[subschema #1: ReportSchedulePayload]/bookmarkItemId` became optional for the status `200`
- :warning: added the new `xlsx` enum value to the `config/report/anyOf[subschema #1: ReportSchedulePayload]/format` response property for the response status `200`
- :warning: response property `config/report/anyOf[subschema #1: ReportSchedulePayload]/bookmarkItemId` list-of-types was widened by adding types `null` to media type `application/json` of response `200`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/condition/forEvaluations` to the response with the `200` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/query/dimensions` to the response with the `200` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/denominator` to the response with the `200` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/numerator` to the response with the `200` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/silencedUntil` to the response with the `200` status
-  added the optional property `config/alert/anyOf[subschema #1: AlertRulePayload]/window` to the response with the `200` status
-  added the optional property `config/dataSources/items/live` to the response with the `200` status
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/dimensions` to the response with the `200` status
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/filters` to the response with the `200` status
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/metrics/additionalProperties/denominator` to the response with the `200` status
-  added the optional property `config/dataset/anyOf[subschema #1: DatasetPayload]/metrics/additionalProperties/numerator` to the response with the `200` status
-  added the optional property `config/report/anyOf[subschema #1: ReportSchedulePayload]/collectionId` to the response with the `200` status
-  added the optional property `config/report/anyOf[subschema #1: ReportSchedulePayload]/layout` to the response with the `200` status
-  added the optional property `config/schemaVersion` to the response with the `200` status
-  added the optional property `errors` to the response with the `422` status
-  removed `subschema #1, subschema #2` from the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/groupBy` response property `anyOf` list for the response status `200`
-  the response property `detail` became required for the status `422`
-  the `version` response's property default value `1.00` was removed for the status `200`
-  response property `config/version` deprecated
-  the `config/report/anyOf[subschema #1: ReportSchedulePayload]/channels` response property's maxItems was set to `20` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/agg` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/field/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/filters/additionalProperties` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/agg` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/field/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/label/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/measures/anyOf[subschema #1]/items/metric/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/orderBy/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/split/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  the `config/alert/anyOf[subschema #1: AlertRulePayload]/query/timeZone/anyOf[subschema #1]` response property's maxLength was set to `4096` for the response status `200`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/public/datasets/{collection_id}/social-preview
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/public/items
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the optional property `errors` to the response with the `422` status
-  the `items/items/resourceType` response property for the response status `200` was restricted to a list of enum values
-  the response property `detail` became required for the status `422`
-  the `items/items/bbox/anyOf[subschema #1]` response property's maxItems was set to `4` for the response status `200`
-  the `items/items/bbox/anyOf[subschema #1]` response property's minItems was set to `4` for the response status `200`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/public/items/{item_id}
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the optional property `errors` to the response with the `422` status
-  the `resourceType` response property for the response status `200` was restricted to a list of enum values
-  the response property `detail` became required for the status `422`
-  the `bbox/anyOf[subschema #1]` response property's maxItems was set to `4` for the response status `200`
-  the `bbox/anyOf[subschema #1]` response property's minItems was set to `4` for the response status `200`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/public/items/{item_id}/social-preview
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/public/items/{item_id}/thumbnail
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/public/sitemap-{n}.xml
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/public/sites/{slug}
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the optional property `errors` to the response with the `422` status
-  the `resourceType` response property for the response status `200` was restricted to a list of enum values
-  the response property `detail` became required for the status `422`
-  the `bbox/anyOf[subschema #1]` response property's maxItems was set to `4` for the response status `200`
-  the `bbox/anyOf[subschema #1]` response property's minItems was set to `4` for the response status `200`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/public/sites/{slug}/social-preview
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/public/submit/{token}
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/public/submit/{token}/challenge
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/public/submit/{token}/kit
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/raster/references
-  endpoint added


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


#### GET /v1/raster/{item_id}/coverage
-  endpoint added


#### GET /v1/raster/{item_id}/map
-  endpoint added


#### GET /v1/raster/{item_id}/point
-  endpoint added


#### GET /v1/raster/{item_id}/tiles/{z}/{x}/{y}
-  endpoint added


#### POST /v1/raster/{item_id}/zonal-stats
-  endpoint added


#### GET /v1/records/collections/{catalog_id}
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/records/collections/{catalog_id}/items
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  the endpoint scheme security `shareLinkToken` was added to the API
-  added the new optional `header` request parameter `X-Share-Link-Token`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/records/collections/{catalog_id}/items/{record_id}
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  the endpoint scheme security `shareLinkToken` was added to the API
-  added the new optional `header` request parameter `X-Share-Link-Token`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/referentiels/communes
-  endpoint added


#### POST /v1/relations
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `childCollectionId` request property's maxLength was set to `4096`
- :warning: the `childKey/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `linkChildKey/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `linkCollectionId/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `linkParentKey/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `parentCollectionId` request property's maxLength was set to `4096`
- :warning: the `parentKey/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### DELETE /v1/relations/{relation_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/reports/{item_id}/runs
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the `items/status` response property for the response status `200` was restricted to a list of enum values
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/roles
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/roles
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `privileges/items` request property's maxLength was set to `4096`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/roles/catalog
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### DELETE /v1/roles/{role_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### PATCH /v1/roles/{role_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `privileges/anyOf[subschema #1]/items` request property's maxLength was set to `4096`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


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


#### GET /v1/secrets
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/secrets
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `payload/oneOf[subschema #10: MssqlDsnPayload]/dsn` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #11: OracleDsnPayload]/dsn` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #12: DatabricksDsnPayload]/dsn` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #13: S3CredentialsPayload]/awsAccessKeyId` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #13: S3CredentialsPayload]/awsSecretAccessKey` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #13: S3CredentialsPayload]/bucketUrl/anyOf[subschema #1]` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #13: S3CredentialsPayload]/endpointUrl/anyOf[subschema #1]` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #14: AzureBlobCredentialsPayload]/accountKey` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #14: AzureBlobCredentialsPayload]/accountName` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #14: AzureBlobCredentialsPayload]/bucketUrl/anyOf[subschema #1]` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #15: GcsCredentialsPayload]/bucketUrl/anyOf[subschema #1]` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #16: MongoDbUriPayload]/uri` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #1: ApiKeyPayload]/baseUrl/anyOf[subschema #1]` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #1: ApiKeyPayload]/key` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #1: ApiKeyPayload]/value` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #2: BearerTokenPayload]/baseUrl/anyOf[subschema #1]` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #2: BearerTokenPayload]/token` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #3: BasicAuthPayload]/baseUrl/anyOf[subschema #1]` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #3: BasicAuthPayload]/password` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #3: BasicAuthPayload]/username` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #4: OAuth2ClientCredentialsPayload]/baseUrl/anyOf[subschema #1]` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #4: OAuth2ClientCredentialsPayload]/clientId` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #4: OAuth2ClientCredentialsPayload]/clientSecret` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #4: OAuth2ClientCredentialsPayload]/tokenUrl` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #5: OAuth2ClientPayload]/baseUrl/anyOf[subschema #1]` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #5: OAuth2ClientPayload]/clientId` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #5: OAuth2ClientPayload]/clientSecret` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #5: OAuth2ClientPayload]/refreshToken/anyOf[subschema #1]` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #5: OAuth2ClientPayload]/scope/anyOf[subschema #1]` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #5: OAuth2ClientPayload]/tokenUrl` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #6: PostgresDsnPayload]/dsn` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #7: SmtpCredentialsPayload]/fromAddress` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #7: SmtpCredentialsPayload]/host` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #7: SmtpCredentialsPayload]/password` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #7: SmtpCredentialsPayload]/username` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #8: SnowflakeDsnPayload]/dsn` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #9: BigQueryDsnPayload]/dsn` request property's maxLength was set to `16384`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### DELETE /v1/secrets/{secret_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### PUT /v1/secrets/{secret_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `payload/oneOf[subschema #10: MssqlDsnPayload]/dsn` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #11: OracleDsnPayload]/dsn` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #12: DatabricksDsnPayload]/dsn` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #13: S3CredentialsPayload]/awsAccessKeyId` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #13: S3CredentialsPayload]/awsSecretAccessKey` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #13: S3CredentialsPayload]/bucketUrl/anyOf[subschema #1]` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #13: S3CredentialsPayload]/endpointUrl/anyOf[subschema #1]` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #14: AzureBlobCredentialsPayload]/accountKey` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #14: AzureBlobCredentialsPayload]/accountName` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #14: AzureBlobCredentialsPayload]/bucketUrl/anyOf[subschema #1]` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #15: GcsCredentialsPayload]/bucketUrl/anyOf[subschema #1]` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #16: MongoDbUriPayload]/uri` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #1: ApiKeyPayload]/baseUrl/anyOf[subschema #1]` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #1: ApiKeyPayload]/key` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #1: ApiKeyPayload]/value` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #2: BearerTokenPayload]/baseUrl/anyOf[subschema #1]` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #2: BearerTokenPayload]/token` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #3: BasicAuthPayload]/baseUrl/anyOf[subschema #1]` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #3: BasicAuthPayload]/password` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #3: BasicAuthPayload]/username` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #4: OAuth2ClientCredentialsPayload]/baseUrl/anyOf[subschema #1]` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #4: OAuth2ClientCredentialsPayload]/clientId` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #4: OAuth2ClientCredentialsPayload]/clientSecret` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #4: OAuth2ClientCredentialsPayload]/tokenUrl` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #5: OAuth2ClientPayload]/baseUrl/anyOf[subschema #1]` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #5: OAuth2ClientPayload]/clientId` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #5: OAuth2ClientPayload]/clientSecret` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #5: OAuth2ClientPayload]/refreshToken/anyOf[subschema #1]` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #5: OAuth2ClientPayload]/scope/anyOf[subschema #1]` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #5: OAuth2ClientPayload]/tokenUrl` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #6: PostgresDsnPayload]/dsn` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #7: SmtpCredentialsPayload]/fromAddress` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #7: SmtpCredentialsPayload]/host` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #7: SmtpCredentialsPayload]/password` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #7: SmtpCredentialsPayload]/username` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #8: SnowflakeDsnPayload]/dsn` request property's maxLength was set to `16384`
- :warning: the `payload/oneOf[subschema #9: BigQueryDsnPayload]/dsn` request property's maxLength was set to `16384`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/share-links/{token}
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/stac
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/stac/collections
- :warning: `query` request parameter `limit` list-of-types was narrowed by removing types `integer`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  the endpoint scheme security `shareLinkToken` was added to the API
-  the `query` request parameter `limit` became nullable
-  for the `query` request parameter `limit`, default value `100.00` was removed
-  for the `query` request parameter `limit`, the min was unset from `1.00`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/stac/collections/{collection_id}
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  the endpoint scheme security `shareLinkToken` was added to the API
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/stac/collections/{collection_id}/items
- :warning: `query` request parameter `limit` list-of-types was narrowed by removing types `integer`
- :warning: deleted the `header` request parameter `authorization`
-  the endpoint scheme security `shareLinkToken` was added to the API
-  the `query` request parameter `limit` became nullable
-  for the `query` request parameter `limit`, default value `100.00` was removed
-  for the `query` request parameter `limit`, the min was unset from `1.00`
-  added the non-success response with the status `400`
-  added the non-success response with the status `401`
-  removed the non-success response with the status `422`


#### GET /v1/stac/collections/{collection_id}/items/{feature_id}
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  the endpoint scheme security `shareLinkToken` was added to the API
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/stac/search
- :warning: `query` request parameter `limit` list-of-types was narrowed by removing types `integer`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  the endpoint scheme security `shareLinkToken` was added to the API
-  the `query` request parameter `limit` became nullable
-  for the `query` request parameter `limit`, default value `100.00` was removed
-  for the `query` request parameter `limit`, the min was unset from `1.00`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/stac/search
- :warning: the `collections/anyOf[subschema #1]/items` request property's maxLength was set to `4096`
- :warning: the `datetime/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `ids/anyOf[subschema #1]/items` request property's maxLength was set to `4096`
- :warning: the `token/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  the endpoint scheme security `shareLinkToken` was added to the API
-  the `limit` request property default value `100.00` was removed
-  the `limit` request property's min was unset from `1.00`
-  the `bbox/anyOf[subschema #1]/items` request property `type` was widened from `number` to `any`
-  the `limit` request property `type` was widened from `integer` to `any`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/styles/qgs/import
-  endpoint added


#### POST /v1/styles/sld
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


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


#### POST /v1/tileset3d/from-collection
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


#### POST /v1/uploads
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `collectionId/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `collectionTitle` request property's maxLength was set to `4096`
- :warning: the `key` request property's maxLength was set to `4096`
- :warning: the `latField/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `layerName/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `lonField/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `wktField/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  added the new optional `header` request parameter `Idempotency-Key`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/uploads/inspect
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `key` request property's maxLength was set to `4096`
- :warning: the `layerName/anyOf[subschema #1]` request property's maxLength was set to `4096`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/uploads/presign
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/uploads/{job_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/uploads/{job_id}/cancel
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/usage/summary
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/usage/tasks
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/users
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/users/directory
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### PATCH /v1/users/{user_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `roleId` request property's maxLength was set to `4096`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/webhooks
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `items/previousSecretExpiresAt` to the response with the `200` status
-  added the required property `items/previousSecretName` to the response with the `200` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/webhooks
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `secretName` request property's maxLength was set to `4096`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  added the new `alert.fired` enum value to the request property `eventTypes/items`
-  added the new `feature.changed` enum value to the request property `eventTypes/items`
-  added the new `item.deleted` enum value to the request property `eventTypes/items`
-  added the new `item.published` enum value to the request property `eventTypes/items`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `previousSecretExpiresAt` to the response with the `201` status
-  added the required property `previousSecretName` to the response with the `201` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### DELETE /v1/webhooks/{webhook_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### PATCH /v1/webhooks/{webhook_id}
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  added the new `alert.fired` enum value to the request property `eventTypes/anyOf[subschema #1]/items`
-  added the new `feature.changed` enum value to the request property `eventTypes/anyOf[subschema #1]/items`
-  added the new `item.deleted` enum value to the request property `eventTypes/anyOf[subschema #1]/items`
-  added the new `item.published` enum value to the request property `eventTypes/anyOf[subschema #1]/items`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `previousSecretExpiresAt` to the response with the `200` status
-  added the required property `previousSecretName` to the response with the `200` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### GET /v1/webhooks/{webhook_id}/deliveries
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  added the new optional `query` request parameter `status`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `items/payload` to the response with the `200` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/webhooks/{webhook_id}/deliveries/{event_id}/replay
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status


#### POST /v1/webhooks/{webhook_id}/rotate-secret
-  endpoint added


#### POST /v1/xlsform/import
- :warning: the endpoint no longer allows anonymous access and now only accepts `bearerAuth`
- :warning: the `detail` response's property `type` changed from `array<object>` to `string` for status `422`
- :warning: deleted the `header` request parameter `authorization`
-  media type `application/json` was changed to a more specific media type `application/problem+json` for the response status `422`
-  added the non-success response with the status `401`
-  added the non-success response with the status `403`
-  added the optional property `errors` to the response with the `422` status
-  the response property `detail` became required for the status `422`
-  added the required property `code` to the response with the `422` status
-  added the required property `status` to the response with the `422` status
-  added the required property `title` to the response with the `422` status
-  added the required property `type` to the response with the `422` status




### Components
-  removed the schema `HTTPValidationError`
-  removed the schema `ValidationError`
-  the component security scheme `adminSession` was added
-  the component security scheme `pipelineTriggerToken` was added
-  the component security scheme `shareLinkToken` was added


### Info
-  the API version changed from `0.1.0` to `0.6.0`


### Security
-  the security scheme `bearerAuth` was removed from the API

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
