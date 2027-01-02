# SPDX-License-Identifier: Apache-2.0
# Fichier GÉNÉRÉ par core/scripts/gen_python_client.py depuis core/openapi.json :
# ne pas l'éditer à la main, un test échoue s'il est périmé.
# ruff: noqa: E501
from typing import Any

__version__ = '0.6.4'


class Operations:
    """Une méthode par opération de l'API du cœur (nom = `operationId`)."""

    def _request(self, method: str, route: str, /, **kwargs: Any) -> Any:
        raise NotImplementedError

    def acknowledge_alert_v1_alerts__item_id__acknowledge_post(self, item_id: str) -> Any:
        """POST /v1/alerts/{item_id}/acknowledge : Acknowledge Alert"""
        return self._request('POST', '/v1/alerts/{item_id}/acknowledge', path={'item_id': item_id})

    def add_member_v1_groups__group_id__members_post(self, group_id: str, *, body: Any) -> Any:
        """POST /v1/groups/{group_id}/members : Add Member"""
        return self._request('POST', '/v1/groups/{group_id}/members', body=body, path={'group_id': group_id})

    def admin_list_keys_v1_admin_api_keys_get(self, *, user: str) -> Any:
        """GET /v1/admin/api-keys : Admin List Keys"""
        return self._request('GET', '/v1/admin/api-keys', query={'user': user})

    def admin_revoke_key_v1_admin_api_keys__key_id__delete(self, key_id: str) -> Any:
        """DELETE /v1/admin/api-keys/{key_id} : Admin Revoke Key"""
        return self._request('DELETE', '/v1/admin/api-keys/{key_id}', path={'key_id': key_id})

    def aggregate_features_v1_collections__collection_id__aggregate_post(self, collection_id: str, *, x_share_link_token: str | None = None, body: Any) -> Any:
        """POST /v1/collections/{collection_id}/aggregate : Aggregate Features"""
        return self._request('POST', '/v1/collections/{collection_id}/aggregate', body=body, path={'collection_id': collection_id}, header={'X-Share-Link-Token': x_share_link_token})

    def analytics_sql_v1_analytics_sql_post(self, *, x_share_link_token: str | None = None, body: Any) -> Any:
        """POST /v1/analytics/sql : Analytics Sql"""
        return self._request('POST', '/v1/analytics/sql', body=body, header={'X-Share-Link-Token': x_share_link_token})

    def api_definition_v1_api_get(self) -> Any:
        """GET /v1/api : Api Definition"""
        return self._request('GET', '/v1/api')

    def approve_submission_v1_collections__collection_id__submissions__submission_id__approve_post(self, collection_id: str, submission_id: str, *, x_share_link_token: str | None = None) -> Any:
        """POST /v1/collections/{collection_id}/submissions/{submission_id}/approve : Approve Submission"""
        return self._request('POST', '/v1/collections/{collection_id}/submissions/{submission_id}/approve', path={'collection_id': collection_id, 'submission_id': submission_id}, header={'X-Share-Link-Token': x_share_link_token})

    def backchannel_logout_v1_auth_backchannel_logout_post(self, *, body: Any | None = None) -> Any:
        """POST /v1/auth/backchannel-logout : Backchannel Logout"""
        return self._request('POST', '/v1/auth/backchannel-logout', body=body)

    def bootstrap_admin_tool_session_v1_admin_tools_session__tool__post(self, tool: str, *, body: Any) -> Any:
        """POST /v1/admin-tools/session/{tool} : Bootstrap Admin Tool Session"""
        return self._request('POST', '/v1/admin-tools/session/{tool}', body=body, path={'tool': tool})

    def cancel_collection_export_job_v1_collections__collection_id__export_jobs__job_id__cancel_post(self, collection_id: str, job_id: str) -> Any:
        """POST /v1/collections/{collection_id}/export/jobs/{job_id}/cancel : Cancel Collection Export Job"""
        return self._request('POST', '/v1/collections/{collection_id}/export/jobs/{job_id}/cancel', path={'collection_id': collection_id, 'job_id': job_id})

    def cancel_export_job_route_v1_export_jobs__job_id__cancel_post(self, job_id: str) -> Any:
        """POST /v1/export/jobs/{job_id}/cancel : Cancel Export Job Route"""
        return self._request('POST', '/v1/export/jobs/{job_id}/cancel', path={'job_id': job_id})

    def cancel_pipeline_run_route_v1_pipelines__item_id__runs__run_id__cancel_post(self, item_id: str, run_id: str) -> Any:
        """POST /v1/pipelines/{item_id}/runs/{run_id}/cancel : Cancel Pipeline Run Route"""
        return self._request('POST', '/v1/pipelines/{item_id}/runs/{run_id}/cancel', path={'item_id': item_id, 'run_id': run_id})

    def cancel_upload_job_v1_uploads__job_id__cancel_post(self, job_id: str) -> Any:
        """POST /v1/uploads/{job_id}/cancel : Cancel Upload Job"""
        return self._request('POST', '/v1/uploads/{job_id}/cancel', path={'job_id': job_id})

    def collect_kit_v1_collections__collection_id__collect_kit_get(self, collection_id: str) -> Any:
        """GET /v1/collections/{collection_id}/collect-kit : Collect Kit"""
        return self._request('GET', '/v1/collections/{collection_id}/collect-kit', path={'collection_id': collection_id})

    def collection_changes_v1_collections__collection_id__changes_get(self, collection_id: str, *, since: str, limit: int | None = None, cursor: int | None = None, x_share_link_token: str | None = None) -> Any:
        """GET /v1/collections/{collection_id}/changes : Collection Changes"""
        return self._request('GET', '/v1/collections/{collection_id}/changes', path={'collection_id': collection_id}, query={'since': since, 'limit': limit, 'cursor': cursor}, header={'X-Share-Link-Token': x_share_link_token})

    def collection_impact_v1_collections__collection_id__impact_get(self, collection_id: str) -> Any:
        """GET /v1/collections/{collection_id}/impact : Collection Impact"""
        return self._request('GET', '/v1/collections/{collection_id}/impact', path={'collection_id': collection_id})

    def collection_lineage_v1_collections__collection_id__lineage_get(self, collection_id: str) -> Any:
        """GET /v1/collections/{collection_id}/lineage : Collection Lineage"""
        return self._request('GET', '/v1/collections/{collection_id}/lineage', path={'collection_id': collection_id})

    def collection_vector_getTile(self, collection_id: str, tms: str, tile_matrix: int, tile_row: int, tile_col: int, *, x_share_link_token: str | None = None) -> Any:
        """GET /v1/collections/{collection_id}/tiles/{tms}/{tileMatrix}/{tileRow}/{tileCol} : Get Ogc Tile"""
        return self._request('GET', '/v1/collections/{collection_id}/tiles/{tms}/{tileMatrix}/{tileRow}/{tileCol}', path={'collection_id': collection_id, 'tms': tms, 'tileMatrix': tile_matrix, 'tileRow': tile_row, 'tileCol': tile_col}, header={'X-Share-Link-Token': x_share_link_token})

    def collection_vector_getTileSet(self, collection_id: str, tms: str, *, x_share_link_token: str | None = None) -> Any:
        """GET /v1/collections/{collection_id}/tiles/{tms} : Get Tileset"""
        return self._request('GET', '/v1/collections/{collection_id}/tiles/{tms}', path={'collection_id': collection_id, 'tms': tms}, header={'X-Share-Link-Token': x_share_link_token})

    def collection_vector_getTileSetsList(self, collection_id: str, *, x_share_link_token: str | None = None) -> Any:
        """GET /v1/collections/{collection_id}/tiles : List Tilesets"""
        return self._request('GET', '/v1/collections/{collection_id}/tiles', path={'collection_id': collection_id}, header={'X-Share-Link-Token': x_share_link_token})

    def collections_v1_records_collections_get(self) -> Any:
        """GET /v1/records/collections : Collections"""
        return self._request('GET', '/v1/records/collections')

    def complete_tileset3d_upload_v1_tileset3d_uploads__job_id__complete_post(self, job_id: str, *, body: Any) -> Any:
        """POST /v1/tileset3d/uploads/{job_id}/complete : Complete Tileset3D Upload"""
        return self._request('POST', '/v1/tileset3d/uploads/{job_id}/complete', body=body, path={'job_id': job_id})

    def confirm_attachment_v1_collections__collection_id__items__fid__attachments_post(self, collection_id: str, fid: str, *, idempotency_key: str | None = None, x_share_link_token: str | None = None, body: Any) -> Any:
        """POST /v1/collections/{collection_id}/items/{fid}/attachments : Confirm Attachment"""
        return self._request('POST', '/v1/collections/{collection_id}/items/{fid}/attachments', body=body, path={'collection_id': collection_id, 'fid': fid}, header={'idempotency-key': idempotency_key, 'X-Share-Link-Token': x_share_link_token})

    def conformance_v1_conformance_get(self) -> Any:
        """GET /v1/conformance : Conformance"""
        return self._request('GET', '/v1/conformance')

    def conformance_v1_records_conformance_get(self) -> Any:
        """GET /v1/records/conformance : Conformance"""
        return self._request('GET', '/v1/records/conformance')

    def conformance_v1_stac_conformance_get(self) -> Any:
        """GET /v1/stac/conformance : Conformance"""
        return self._request('GET', '/v1/stac/conformance')

    def copilot_turn_stream_v1_copilot_turn_stream_post(self, *, body: Any) -> Any:
        """POST /v1/copilot/turn/stream : Copilot Turn Stream"""
        return self._request('POST', '/v1/copilot/turn/stream', body=body)

    def copilot_turn_v1_copilot_turn_post(self, *, body: Any) -> Any:
        """POST /v1/copilot/turn : Copilot Turn"""
        return self._request('POST', '/v1/copilot/turn', body=body)

    def correct_geocode_result_v1_geocode_jobs__job_id__results__index__patch(self, job_id: str, index: int, *, body: Any) -> Any:
        """PATCH /v1/geocode/jobs/{job_id}/results/{index} : Correct Geocode Result"""
        return self._request('PATCH', '/v1/geocode/jobs/{job_id}/results/{index}', body=body, path={'job_id': job_id, 'index': index})

    def create_app_export_route_v1_app_exports_post(self, *, body: Any) -> Any:
        """POST /v1/app-exports : Create App Export Route"""
        return self._request('POST', '/v1/app-exports', body=body)

    def create_basemap_v1_basemaps_post(self, *, body: Any) -> Any:
        """POST /v1/basemaps : Create Basemap"""
        return self._request('POST', '/v1/basemaps', body=body)

    def create_claim_mapping_v1_groups_claim_mappings_post(self, *, body: Any) -> Any:
        """POST /v1/groups/claim-mappings : Create Claim Mapping"""
        return self._request('POST', '/v1/groups/claim-mappings', body=body)

    def create_collection_index_v1_collections__collection_id__indexes_post(self, collection_id: str, *, body: Any) -> Any:
        """POST /v1/collections/{collection_id}/indexes : Create Collection Index"""
        return self._request('POST', '/v1/collections/{collection_id}/indexes', body=body, path={'collection_id': collection_id})

    def create_config_v1_configs_post(self, *, body: Any) -> Any:
        """POST /v1/configs : Create Config"""
        return self._request('POST', '/v1/configs', body=body)

    def create_empty_collection_route_v1_collections_empty_post(self, *, body: Any) -> Any:
        """POST /v1/collections/empty : Create Empty Collection Route"""
        return self._request('POST', '/v1/collections/empty', body=body)

    def create_export_route_v1_export_post(self, *, idempotency_key: str | None = None, body: Any) -> Any:
        """POST /v1/export : Create Export Route"""
        return self._request('POST', '/v1/export', body=body, header={'Idempotency-Key': idempotency_key})

    def create_feature_v1_collections__collection_id__items_post(self, collection_id: str, *, idempotency_key: str | None = None, x_gs_offline_created_at: str | None = None, x_share_link_token: str | None = None, body: Any) -> Any:
        """POST /v1/collections/{collection_id}/items : Create Feature"""
        return self._request('POST', '/v1/collections/{collection_id}/items', body=body, path={'collection_id': collection_id}, header={'idempotency-key': idempotency_key, 'x-gs-offline-created-at': x_gs_offline_created_at, 'X-Share-Link-Token': x_share_link_token})

    def create_file_trigger_v1_file_triggers_post(self, *, body: Any) -> Any:
        """POST /v1/file-triggers : Create File Trigger"""
        return self._request('POST', '/v1/file-triggers', body=body)

    def create_geocode_job_v1_geocode_jobs_post(self, *, body: Any) -> Any:
        """POST /v1/geocode/jobs : Create Geocode Job"""
        return self._request('POST', '/v1/geocode/jobs', body=body)

    def create_group_v1_groups_post(self, *, body: Any) -> Any:
        """POST /v1/groups : Create Group"""
        return self._request('POST', '/v1/groups', body=body)

    def create_key_v1_api_keys_post(self, *, body: Any) -> Any:
        """POST /v1/api-keys : Create Key"""
        return self._request('POST', '/v1/api-keys', body=body)

    def create_map_icon_v1_map_icons_post(self, *, files: dict[str, Any]) -> Any:
        """POST /v1/map-icons : Create Map Icon"""
        return self._request('POST', '/v1/map-icons', files=files)

    def create_pipeline_target_collection_route_v1_pipelines_target_collection_post(self, *, body: Any) -> Any:
        """POST /v1/pipelines/target-collection : Create Pipeline Target Collection Route"""
        return self._request('POST', '/v1/pipelines/target-collection', body=body)

    def create_raster_reference_v1_raster_references_post(self, *, body: Any) -> Any:
        """POST /v1/raster/references : Create Raster Reference"""
        return self._request('POST', '/v1/raster/references', body=body)

    def create_raster_upload_v1_raster_uploads_post(self, *, body: Any) -> Any:
        """POST /v1/raster/uploads : Create Raster Upload"""
        return self._request('POST', '/v1/raster/uploads', body=body)

    def create_relation_v1_relations_post(self, *, body: Any) -> Any:
        """POST /v1/relations : Create Relation"""
        return self._request('POST', '/v1/relations', body=body)

    def create_saved_query_v1_analytics_sql_saved_post(self, *, body: Any) -> Any:
        """POST /v1/analytics/sql/saved : Create Saved Query"""
        return self._request('POST', '/v1/analytics/sql/saved', body=body)

    def create_secret_route_v1_secrets_post(self, *, body: Any) -> Any:
        """POST /v1/secrets : Create Secret Route"""
        return self._request('POST', '/v1/secrets', body=body)

    def create_share_link_route_v1_items__item_id__share_links_post(self, item_id: str, *, idempotency_key: str | None = None, body: Any) -> Any:
        """POST /v1/items/{item_id}/share-links : Create Share Link Route"""
        return self._request('POST', '/v1/items/{item_id}/share-links', body=body, path={'item_id': item_id}, header={'Idempotency-Key': idempotency_key})

    def create_source_v1_harvest_sources_post(self, *, body: Any) -> Any:
        """POST /v1/harvest/sources : Create Source"""
        return self._request('POST', '/v1/harvest/sources', body=body)

    def create_submission_token_v1_collections__collection_id__submission_tokens_post(self, collection_id: str, *, body: Any) -> Any:
        """POST /v1/collections/{collection_id}/submission-tokens : Create Submission Token"""
        return self._request('POST', '/v1/collections/{collection_id}/submission-tokens', body=body, path={'collection_id': collection_id})

    def create_terrain3d_upload_v1_terrain3d_uploads_post(self, *, body: Any) -> Any:
        """POST /v1/terrain3d/uploads : Create Terrain3D Upload"""
        return self._request('POST', '/v1/terrain3d/uploads', body=body)

    def create_tileset3d_from_collection_v1_tileset3d_from_collection_post(self, *, body: Any) -> Any:
        """POST /v1/tileset3d/from-collection : Create Tileset3D From Collection"""
        return self._request('POST', '/v1/tileset3d/from-collection', body=body)

    def create_tileset3d_upload_v1_tileset3d_uploads_post(self, *, body: Any) -> Any:
        """POST /v1/tileset3d/uploads : Create Tileset3D Upload"""
        return self._request('POST', '/v1/tileset3d/uploads', body=body)

    def create_upload_job_v1_uploads_post(self, *, idempotency_key: str | None = None, body: Any) -> Any:
        """POST /v1/uploads : Create Upload Job"""
        return self._request('POST', '/v1/uploads', body=body, header={'Idempotency-Key': idempotency_key})

    def create_webhook_token_route_v1_pipelines__item_id__webhook_tokens_post(self, item_id: str) -> Any:
        """POST /v1/pipelines/{item_id}/webhook-tokens : Create Webhook Token Route"""
        return self._request('POST', '/v1/pipelines/{item_id}/webhook-tokens', path={'item_id': item_id})

    def create_webhook_v1_webhooks_post(self, *, body: Any) -> Any:
        """POST /v1/webhooks : Create Webhook"""
        return self._request('POST', '/v1/webhooks', body=body)

    def delete_attachment_route_v1_collections__collection_id__items__fid__attachments__attachment_id__delete(self, collection_id: str, fid: str, attachment_id: str, *, x_share_link_token: str | None = None) -> Any:
        """DELETE /v1/collections/{collection_id}/items/{fid}/attachments/{attachment_id} : Delete Attachment Route"""
        return self._request('DELETE', '/v1/collections/{collection_id}/items/{fid}/attachments/{attachment_id}', path={'collection_id': collection_id, 'fid': fid, 'attachment_id': attachment_id}, header={'X-Share-Link-Token': x_share_link_token})

    def delete_basemap_v1_basemaps__basemap_id__delete(self, basemap_id: str) -> Any:
        """DELETE /v1/basemaps/{basemap_id} : Delete Basemap"""
        return self._request('DELETE', '/v1/basemaps/{basemap_id}', path={'basemap_id': basemap_id})

    def delete_claim_mapping_v1_groups_claim_mappings__mapping_id__delete(self, mapping_id: str) -> Any:
        """DELETE /v1/groups/claim-mappings/{mapping_id} : Delete Claim Mapping"""
        return self._request('DELETE', '/v1/groups/claim-mappings/{mapping_id}', path={'mapping_id': mapping_id})

    def delete_collection_index_v1_collections__collection_id__indexes__index_id__delete(self, collection_id: str, index_id: str) -> Any:
        """DELETE /v1/collections/{collection_id}/indexes/{index_id} : Delete Collection Index"""
        return self._request('DELETE', '/v1/collections/{collection_id}/indexes/{index_id}', path={'collection_id': collection_id, 'index_id': index_id})

    def delete_config_by_item_v1_configs_by_item__item_id__delete(self, item_id: str) -> Any:
        """DELETE /v1/configs/by-item/{item_id} : Delete Config By Item"""
        return self._request('DELETE', '/v1/configs/by-item/{item_id}', path={'item_id': item_id})

    def delete_config_v1_configs__config_id__delete(self, config_id: str) -> Any:
        """DELETE /v1/configs/{config_id} : Delete Config"""
        return self._request('DELETE', '/v1/configs/{config_id}', path={'config_id': config_id})

    def delete_extension_v1_extensions__extension_id__delete(self, extension_id: str) -> Any:
        """DELETE /v1/extensions/{extension_id} : Delete Extension"""
        return self._request('DELETE', '/v1/extensions/{extension_id}', path={'extension_id': extension_id})

    def delete_file_trigger_v1_file_triggers__trigger_id__delete(self, trigger_id: str) -> Any:
        """DELETE /v1/file-triggers/{trigger_id} : Delete File Trigger"""
        return self._request('DELETE', '/v1/file-triggers/{trigger_id}', path={'trigger_id': trigger_id})

    def delete_geo_limit_v1_collections__collection_id__geo_limits__target_type___target_id__delete(self, collection_id: str, target_type: str, target_id: str) -> Any:
        """DELETE /v1/collections/{collection_id}/geo-limits/{target_type}/{target_id} : Delete Geo Limit"""
        return self._request('DELETE', '/v1/collections/{collection_id}/geo-limits/{target_type}/{target_id}', path={'collection_id': collection_id, 'target_type': target_type, 'target_id': target_id})

    def delete_group_v1_groups__group_id__delete(self, group_id: str) -> Any:
        """DELETE /v1/groups/{group_id} : Delete Group"""
        return self._request('DELETE', '/v1/groups/{group_id}', path={'group_id': group_id})

    def delete_item_v1_items__item_id__delete(self, item_id: str) -> Any:
        """DELETE /v1/items/{item_id} : Delete Item"""
        return self._request('DELETE', '/v1/items/{item_id}', path={'item_id': item_id})

    def delete_llm_settings_v1_copilot_llm_settings_delete(self) -> Any:
        """DELETE /v1/copilot/llm-settings : Delete Llm Settings"""
        return self._request('DELETE', '/v1/copilot/llm-settings')

    def delete_map_icon_v1_map_icons__icon_id__delete(self, icon_id: str) -> Any:
        """DELETE /v1/map-icons/{icon_id} : Delete Map Icon"""
        return self._request('DELETE', '/v1/map-icons/{icon_id}', path={'icon_id': icon_id})

    def delete_relation_v1_relations__relation_id__delete(self, relation_id: str) -> Any:
        """DELETE /v1/relations/{relation_id} : Delete Relation"""
        return self._request('DELETE', '/v1/relations/{relation_id}', path={'relation_id': relation_id})

    def delete_role_route_v1_roles__role_id__delete(self, role_id: str) -> Any:
        """DELETE /v1/roles/{role_id} : Delete Role Route"""
        return self._request('DELETE', '/v1/roles/{role_id}', path={'role_id': role_id})

    def delete_saved_query_v1_analytics_sql_saved__query_id__delete(self, query_id: str) -> Any:
        """DELETE /v1/analytics/sql/saved/{query_id} : Delete Saved Query"""
        return self._request('DELETE', '/v1/analytics/sql/saved/{query_id}', path={'query_id': query_id})

    def delete_secret_route_v1_secrets__secret_id__delete(self, secret_id: str) -> Any:
        """DELETE /v1/secrets/{secret_id} : Delete Secret Route"""
        return self._request('DELETE', '/v1/secrets/{secret_id}', path={'secret_id': secret_id})

    def delete_source_v1_harvest_sources__source_id__delete(self, source_id: str) -> Any:
        """DELETE /v1/harvest/sources/{source_id} : Delete Source"""
        return self._request('DELETE', '/v1/harvest/sources/{source_id}', path={'source_id': source_id})

    def delete_tenant_brand_v1_tenant_brand_delete(self) -> Any:
        """DELETE /v1/tenant/brand : Delete Tenant Brand"""
        return self._request('DELETE', '/v1/tenant/brand')

    def delete_webhook_token_route_v1_pipelines__item_id__webhook_tokens__token_id__delete(self, item_id: str, token_id: str) -> Any:
        """DELETE /v1/pipelines/{item_id}/webhook-tokens/{token_id} : Delete Webhook Token Route"""
        return self._request('DELETE', '/v1/pipelines/{item_id}/webhook-tokens/{token_id}', path={'item_id': item_id, 'token_id': token_id})

    def delete_webhook_v1_webhooks__webhook_id__delete(self, webhook_id: str) -> Any:
        """DELETE /v1/webhooks/{webhook_id} : Delete Webhook"""
        return self._request('DELETE', '/v1/webhooks/{webhook_id}', path={'webhook_id': webhook_id})

    def describe_process_v1_processes__process_id__get(self, process_id: str) -> Any:
        """GET /v1/processes/{process_id} : Describe Process"""
        return self._request('GET', '/v1/processes/{process_id}', path={'process_id': process_id})

    def disable_account_v1_compliance_users__user_id__disable_post(self, user_id: str) -> Any:
        """POST /v1/compliance/users/{user_id}/disable : Disable Account"""
        return self._request('POST', '/v1/compliance/users/{user_id}/disable', path={'user_id': user_id})

    def download_raster_cog_v1_raster__item_id__cog_get(self, item_id: str, *, x_share_link_token: str | None = None) -> Any:
        """GET /v1/raster/{item_id}/cog : Download Raster Cog"""
        return self._request('GET', '/v1/raster/{item_id}/cog', path={'item_id': item_id}, header={'X-Share-Link-Token': x_share_link_token})

    def enable_account_v1_compliance_users__user_id__enable_post(self, user_id: str) -> Any:
        """POST /v1/compliance/users/{user_id}/enable : Enable Account"""
        return self._request('POST', '/v1/compliance/users/{user_id}/enable', path={'user_id': user_id})

    def entity_history_v1_collections__collection_id__items__fid__history_get(self, collection_id: str, fid: str, *, x_share_link_token: str | None = None) -> Any:
        """GET /v1/collections/{collection_id}/items/{fid}/history : Entity History"""
        return self._request('GET', '/v1/collections/{collection_id}/items/{fid}/history', path={'collection_id': collection_id, 'fid': fid}, header={'X-Share-Link-Token': x_share_link_token})

    def erase_user_v1_compliance_users__user_id__erase_post(self, user_id: str, *, body: Any) -> Any:
        """POST /v1/compliance/users/{user_id}/erase : Erase User"""
        return self._request('POST', '/v1/compliance/users/{user_id}/erase', body=body, path={'user_id': user_id})

    def evaluate_alert_now_v1_alerts__item_id__evaluate_post(self, item_id: str) -> Any:
        """POST /v1/alerts/{item_id}/evaluate : Evaluate Alert Now"""
        return self._request('POST', '/v1/alerts/{item_id}/evaluate', path={'item_id': item_id})

    def execute_process_v1_processes__process_id__execution_post(self, process_id: str, *, prefer: str | None = None, body: Any | None = None) -> Any:
        """POST /v1/processes/{process_id}/execution : Execute Process"""
        return self._request('POST', '/v1/processes/{process_id}/execution', body=body, path={'process_id': process_id}, header={'prefer': prefer})

    def export_audit_v1_compliance_audit_get(self, *, after_id: int | None = None, limit: int | None = None) -> Any:
        """GET /v1/compliance/audit : Export Audit"""
        return self._request('GET', '/v1/compliance/audit', query={'afterId': after_id, 'limit': limit})

    def export_collection_aggregate_v1_collections__collection_id__export_post(self, collection_id: str, *, format: str, x_share_link_token: str | None = None, body: Any) -> Any:
        """POST /v1/collections/{collection_id}/export : Export Collection Aggregate"""
        return self._request('POST', '/v1/collections/{collection_id}/export', body=body, path={'collection_id': collection_id}, query={'format': format}, header={'X-Share-Link-Token': x_share_link_token})

    def export_collection_items_v1_collections__collection_id__export_items_get(self, collection_id: str, *, format: str, bbox: str | None = None, geom_intersects: str | None = None, x_share_link_token: str | None = None) -> Any:
        """GET /v1/collections/{collection_id}/export/items : Export Collection Items"""
        return self._request('GET', '/v1/collections/{collection_id}/export/items', path={'collection_id': collection_id}, query={'format': format, 'bbox': bbox, 'geom_intersects': geom_intersects}, header={'X-Share-Link-Token': x_share_link_token})

    def export_dataset_arcgis_aggregate_v1_datasets__item_id__arcgis_export_post(self, item_id: str, *, format: str, body: Any) -> Any:
        """POST /v1/datasets/{item_id}/arcgis/export : Export Dataset Arcgis Aggregate"""
        return self._request('POST', '/v1/datasets/{item_id}/arcgis/export', body=body, path={'item_id': item_id}, query={'format': format})

    def export_dataset_arcgis_items_v1_datasets__item_id__arcgis_export_items_get(self, item_id: str, *, format: str, bbox: str | None = None) -> Any:
        """GET /v1/datasets/{item_id}/arcgis/export/items : Export Dataset Arcgis Items"""
        return self._request('GET', '/v1/datasets/{item_id}/arcgis/export/items', path={'item_id': item_id}, query={'format': format, 'bbox': bbox})

    def export_map_gpkg_v1_maps__item_id__export_gpkg_get(self, item_id: str, *, x_share_link_token: str | None = None) -> Any:
        """GET /v1/maps/{item_id}/export/gpkg : Export Map Gpkg"""
        return self._request('GET', '/v1/maps/{item_id}/export/gpkg', path={'item_id': item_id}, header={'X-Share-Link-Token': x_share_link_token})

    def export_sld_v1_styles_sld_post(self, *, body: Any) -> Any:
        """POST /v1/styles/sld : Export Sld"""
        return self._request('POST', '/v1/styles/sld', body=body)

    def export_user_v1_compliance_users__user_id__export_get(self, user_id: str) -> Any:
        """GET /v1/compliance/users/{user_id}/export : Export User"""
        return self._request('GET', '/v1/compliance/users/{user_id}/export', path={'user_id': user_id})

    def geocode_many_v1_geocode_batch_post(self, *, body: Any) -> Any:
        """POST /v1/geocode/batch : Geocode Many"""
        return self._request('POST', '/v1/geocode/batch', body=body)

    def geocode_v1_geocode_get(self, *, q: str, limit: int | None = None) -> Any:
        """GET /v1/geocode : Geocode"""
        return self._request('GET', '/v1/geocode', query={'q': q, 'limit': limit})

    def getTileMatrixSet(self, tms_id: str) -> Any:
        """GET /v1/tileMatrixSets/{tms_id} : Get Tile Matrix Set"""
        return self._request('GET', '/v1/tileMatrixSets/{tms_id}', path={'tms_id': tms_id})

    def getTileMatrixSetsList(self) -> Any:
        """GET /v1/tileMatrixSets : List Tile Matrix Sets"""
        return self._request('GET', '/v1/tileMatrixSets')

    def get_alert_evaluations_v1_alerts__item_id__evaluations_get(self, item_id: str, *, limit: int | None = None, offset: int | None = None) -> Any:
        """GET /v1/alerts/{item_id}/evaluations : Get Alert Evaluations"""
        return self._request('GET', '/v1/alerts/{item_id}/evaluations', path={'item_id': item_id}, query={'limit': limit, 'offset': offset})

    def get_app_config_schema_v1_schemas_app_config_get(self) -> Any:
        """GET /v1/schemas/app-config : Get App Config Schema"""
        return self._request('GET', '/v1/schemas/app-config')

    def get_app_export_job_route_v1_app_exports_jobs__job_id__get(self, job_id: str) -> Any:
        """GET /v1/app-exports/jobs/{job_id} : Get App Export Job Route"""
        return self._request('GET', '/v1/app-exports/jobs/{job_id}', path={'job_id': job_id})

    def get_catalog_v1_dcat_catalog_get(self, *, limit: int | None = None, offset: int | None = None, x_share_link_token: str | None = None) -> Any:
        """GET /v1/dcat/catalog : Get Catalog"""
        return self._request('GET', '/v1/dcat/catalog', query={'limit': limit, 'offset': offset}, header={'X-Share-Link-Token': x_share_link_token})

    def get_catalog_v1_records_collections__catalog_id__get(self, catalog_id: str) -> Any:
        """GET /v1/records/collections/{catalog_id} : Get Catalog"""
        return self._request('GET', '/v1/records/collections/{catalog_id}', path={'catalog_id': catalog_id})

    def get_collection_export_job_v1_collections__collection_id__export_jobs__job_id__get(self, collection_id: str, job_id: str) -> Any:
        """GET /v1/collections/{collection_id}/export/jobs/{job_id} : Get Collection Export Job"""
        return self._request('GET', '/v1/collections/{collection_id}/export/jobs/{job_id}', path={'collection_id': collection_id, 'job_id': job_id})

    def get_collection_schema_v1_collections__collection_id__schema_get(self, collection_id: str, *, x_share_link_token: str | None = None) -> Any:
        """GET /v1/collections/{collection_id}/schema : Get Collection Schema"""
        return self._request('GET', '/v1/collections/{collection_id}/schema', path={'collection_id': collection_id}, header={'X-Share-Link-Token': x_share_link_token})

    def get_collection_tile_v1_collections__collection_id__tiles__z___x___y__mvt_get(self, collection_id: str, z: int, x: int, y: int, *, bin: str | None = None, stat: str | None = None, field: str | None = None, bins: int | None = None, x_share_link_token: str | None = None) -> Any:
        """GET /v1/collections/{collection_id}/tiles/{z}/{x}/{y}.mvt : Get Collection Tile"""
        return self._request('GET', '/v1/collections/{collection_id}/tiles/{z}/{x}/{y}.mvt', path={'collection_id': collection_id, 'z': z, 'x': x, 'y': y}, query={'bin': bin, 'stat': stat, 'field': field, 'bins': bins}, header={'X-Share-Link-Token': x_share_link_token})

    def get_collection_v1_collections__collection_id__get(self, collection_id: str, *, x_share_link_token: str | None = None) -> Any:
        """GET /v1/collections/{collection_id} : Get Collection"""
        return self._request('GET', '/v1/collections/{collection_id}', path={'collection_id': collection_id}, header={'X-Share-Link-Token': x_share_link_token})

    def get_collection_v1_stac_collections__collection_id__get(self, collection_id: str, *, x_share_link_token: str | None = None) -> Any:
        """GET /v1/stac/collections/{collection_id} : Get Collection"""
        return self._request('GET', '/v1/stac/collections/{collection_id}', path={'collection_id': collection_id}, header={'X-Share-Link-Token': x_share_link_token})

    def get_config_by_item_v1_configs_by_item__item_id__get(self, item_id: str, *, mode: str | None = None, x_share_link_token: str | None = None) -> Any:
        """GET /v1/configs/by-item/{item_id} : Get Config By Item"""
        return self._request('GET', '/v1/configs/by-item/{item_id}', path={'item_id': item_id}, query={'mode': mode}, header={'X-Share-Link-Token': x_share_link_token})

    def get_config_v1_configs__config_id__get(self, config_id: str) -> Any:
        """GET /v1/configs/{config_id} : Get Config"""
        return self._request('GET', '/v1/configs/{config_id}', path={'config_id': config_id})

    def get_dataset_arcgis_aggregate_v1_datasets__item_id__arcgis_aggregate_post(self, item_id: str, *, body: Any) -> Any:
        """POST /v1/datasets/{item_id}/arcgis/aggregate : Get Dataset Arcgis Aggregate"""
        return self._request('POST', '/v1/datasets/{item_id}/arcgis/aggregate', body=body, path={'item_id': item_id})

    def get_dataset_arcgis_items_v1_datasets__item_id__arcgis_items_get(self, item_id: str, *, limit: int | None = None, offset: int | None = None, bbox: str | None = None) -> Any:
        """GET /v1/datasets/{item_id}/arcgis/items : Get Dataset Arcgis Items"""
        return self._request('GET', '/v1/datasets/{item_id}/arcgis/items', path={'item_id': item_id}, query={'limit': limit, 'offset': offset, 'bbox': bbox})

    def get_dataset_v1_dcat_datasets__collection_id__get(self, collection_id: str, *, x_share_link_token: str | None = None) -> Any:
        """GET /v1/dcat/datasets/{collection_id} : Get Dataset"""
        return self._request('GET', '/v1/dcat/datasets/{collection_id}', path={'collection_id': collection_id}, header={'X-Share-Link-Token': x_share_link_token})

    def get_document_schema_v1_schemas__kind__get(self, kind: str) -> Any:
        """GET /v1/schemas/{kind} : Get Document Schema"""
        return self._request('GET', '/v1/schemas/{kind}', path={'kind': kind})

    def get_export_job_route_v1_export_jobs__job_id__get(self, job_id: str) -> Any:
        """GET /v1/export/jobs/{job_id} : Get Export Job Route"""
        return self._request('GET', '/v1/export/jobs/{job_id}', path={'job_id': job_id})

    def get_geocode_job_v1_geocode_jobs__job_id__get(self, job_id: str) -> Any:
        """GET /v1/geocode/jobs/{job_id} : Get Geocode Job"""
        return self._request('GET', '/v1/geocode/jobs/{job_id}', path={'job_id': job_id})

    def get_instance_info_v1_instance_get(self) -> Any:
        """GET /v1/instance : Get Instance Info"""
        return self._request('GET', '/v1/instance')

    def get_instance_status_v1_instance_status_get(self) -> Any:
        """GET /v1/instance/status : Get Instance Status"""
        return self._request('GET', '/v1/instance/status')

    def get_iso_metadata_v1_collections__collection_id__metadata_get(self, collection_id: str, *, x_share_link_token: str | None = None) -> Any:
        """GET /v1/collections/{collection_id}/metadata : Get Iso Metadata"""
        return self._request('GET', '/v1/collections/{collection_id}/metadata', path={'collection_id': collection_id}, header={'X-Share-Link-Token': x_share_link_token})

    def get_item_facets_v1_items_facets_get(self, *, q: str | None = None, type: str | None = None, scope: str | None = None, owner: str | None = None, status: str | None = None) -> Any:
        """GET /v1/items/facets : Get Item Facets"""
        return self._request('GET', '/v1/items/facets', query={'q': q, 'type': type, 'scope': scope, 'owner': owner, 'status': status})

    def get_item_iso_metadata_v1_items__item_id__metadata_get(self, item_id: str) -> Any:
        """GET /v1/items/{item_id}/metadata : Get Item Iso Metadata"""
        return self._request('GET', '/v1/items/{item_id}/metadata', path={'item_id': item_id})

    def get_item_v1_items__item_id__get(self, item_id: str) -> Any:
        """GET /v1/items/{item_id} : Get Item"""
        return self._request('GET', '/v1/items/{item_id}', path={'item_id': item_id})

    def get_item_v1_stac_collections__collection_id__items__feature_id__get(self, collection_id: str, feature_id: str, *, x_share_link_token: str | None = None) -> Any:
        """GET /v1/stac/collections/{collection_id}/items/{feature_id} : Get Item"""
        return self._request('GET', '/v1/stac/collections/{collection_id}/items/{feature_id}', path={'collection_id': collection_id, 'feature_id': feature_id}, header={'X-Share-Link-Token': x_share_link_token})

    def get_job_results_v1_jobs__job_id__results_get(self, job_id: str) -> Any:
        """GET /v1/jobs/{job_id}/results : Get Job Results"""
        return self._request('GET', '/v1/jobs/{job_id}/results', path={'job_id': job_id})

    def get_job_status_v1_jobs__job_id__get(self, job_id: str) -> Any:
        """GET /v1/jobs/{job_id} : Get Job Status"""
        return self._request('GET', '/v1/jobs/{job_id}', path={'job_id': job_id})

    def get_llm_settings_v1_copilot_llm_settings_get(self) -> Any:
        """GET /v1/copilot/llm-settings : Get Llm Settings"""
        return self._request('GET', '/v1/copilot/llm-settings')

    def get_me_v1_me_get(self) -> Any:
        """GET /v1/me : Get Me"""
        return self._request('GET', '/v1/me')

    def get_metadata_catalog_v1_metadata_catalog_get(self) -> Any:
        """GET /v1/metadata-catalog : Get Metadata Catalog"""
        return self._request('GET', '/v1/metadata-catalog')

    def get_notifications_stream_v1_notifications_stream_get(self) -> Any:
        """GET /v1/notifications/stream : Get Notifications Stream"""
        return self._request('GET', '/v1/notifications/stream')

    def get_notifications_v1_notifications_get(self, *, page: int | None = None, page_size: int | None = None) -> Any:
        """GET /v1/notifications : Get Notifications"""
        return self._request('GET', '/v1/notifications', query={'page': page, 'pageSize': page_size})

    def get_pipeline_next_run_v1_pipelines_next_run_get(self, *, cron: str, tz: str | None = None, item_id: str | None = None) -> Any:
        """GET /v1/pipelines/next-run : Get Pipeline Next Run"""
        return self._request('GET', '/v1/pipelines/next-run', query={'cron': cron, 'tz': tz, 'itemId': item_id})

    def get_pipeline_ops_v1_pipelines_ops_get(self) -> Any:
        """GET /v1/pipelines/ops : Get Pipeline Ops"""
        return self._request('GET', '/v1/pipelines/ops')

    def get_preference_v1_notifications_preference_get(self) -> Any:
        """GET /v1/notifications/preference : Get Preference"""
        return self._request('GET', '/v1/notifications/preference')

    def get_preferences_v1_me_preferences_get(self) -> Any:
        """GET /v1/me/preferences : Get Preferences"""
        return self._request('GET', '/v1/me/preferences')

    def get_public_config_by_item_v1_public_configs_by_item__item_id__get(self, item_id: str) -> Any:
        """GET /v1/public/configs/by-item/{item_id} : Get Public Config By Item"""
        return self._request('GET', '/v1/public/configs/by-item/{item_id}', path={'item_id': item_id})

    def get_public_item_v1_public_items__item_id__get(self, item_id: str) -> Any:
        """GET /v1/public/items/{item_id} : Get Public Item"""
        return self._request('GET', '/v1/public/items/{item_id}', path={'item_id': item_id})

    def get_public_site_v1_public_sites__slug__get(self, slug: str) -> Any:
        """GET /v1/public/sites/{slug} : Get Public Site"""
        return self._request('GET', '/v1/public/sites/{slug}', path={'slug': slug})

    def get_purge_status_v1_compliance_purges__purge_id__get(self, purge_id: str) -> Any:
        """GET /v1/compliance/purges/{purge_id} : Get Purge Status"""
        return self._request('GET', '/v1/compliance/purges/{purge_id}', path={'purge_id': purge_id})

    def get_quality_check_v1_collections__collection_id__quality_checks__report_id__get(self, collection_id: str, report_id: str, *, x_share_link_token: str | None = None) -> Any:
        """GET /v1/collections/{collection_id}/quality-checks/{report_id} : Get Quality Check"""
        return self._request('GET', '/v1/collections/{collection_id}/quality-checks/{report_id}', path={'collection_id': collection_id, 'report_id': report_id}, header={'X-Share-Link-Token': x_share_link_token})

    def get_quality_score_v1_collections__collection_id__quality_score_get(self, collection_id: str, *, limit: int | None = None, x_share_link_token: str | None = None) -> Any:
        """GET /v1/collections/{collection_id}/quality-score : Get Quality Score"""
        return self._request('GET', '/v1/collections/{collection_id}/quality-score', path={'collection_id': collection_id}, query={'limit': limit}, header={'X-Share-Link-Token': x_share_link_token})

    def get_queryables_v1_collections__collection_id__queryables_get(self, collection_id: str, *, x_share_link_token: str | None = None) -> Any:
        """GET /v1/collections/{collection_id}/queryables : Get Queryables"""
        return self._request('GET', '/v1/collections/{collection_id}/queryables', path={'collection_id': collection_id}, header={'X-Share-Link-Token': x_share_link_token})

    def get_raster_info_v1_raster__item_id__get(self, item_id: str, *, x_share_link_token: str | None = None) -> Any:
        """GET /v1/raster/{item_id} : Get Raster Info"""
        return self._request('GET', '/v1/raster/{item_id}', path={'item_id': item_id}, header={'X-Share-Link-Token': x_share_link_token})

    def get_raster_upload_job_v1_raster_uploads__job_id__get(self, job_id: str) -> Any:
        """GET /v1/raster/uploads/{job_id} : Get Raster Upload Job"""
        return self._request('GET', '/v1/raster/uploads/{job_id}', path={'job_id': job_id})

    def get_reader_state_route_v1_pipelines__item_id__reader_state_get(self, item_id: str) -> Any:
        """GET /v1/pipelines/{item_id}/reader-state : Get Reader State Route"""
        return self._request('GET', '/v1/pipelines/{item_id}/reader-state', path={'item_id': item_id})

    def get_record_v1_records_collections__catalog_id__items__record_id__get(self, catalog_id: str, record_id: str, *, x_share_link_token: str | None = None) -> Any:
        """GET /v1/records/collections/{catalog_id}/items/{record_id} : Get Record"""
        return self._request('GET', '/v1/records/collections/{catalog_id}/items/{record_id}', path={'catalog_id': catalog_id, 'record_id': record_id}, header={'X-Share-Link-Token': x_share_link_token})

    def get_report_runs_route_v1_reports__item_id__runs_get(self, item_id: str, *, limit: int | None = None, offset: int | None = None) -> Any:
        """GET /v1/reports/{item_id}/runs : Get Report Runs Route"""
        return self._request('GET', '/v1/reports/{item_id}/runs', path={'item_id': item_id}, query={'limit': limit, 'offset': offset})

    def get_revision_v1_configs__config_id__revisions__version__get(self, config_id: str, version: int) -> Any:
        """GET /v1/configs/{config_id}/revisions/{version} : Get Revision"""
        return self._request('GET', '/v1/configs/{config_id}/revisions/{version}', path={'config_id': config_id, 'version': version})

    def get_roles_catalog_v1_roles_catalog_get(self) -> Any:
        """GET /v1/roles/catalog : Get Roles Catalog"""
        return self._request('GET', '/v1/roles/catalog')

    def get_roles_v1_roles_get(self) -> Any:
        """GET /v1/roles : Get Roles"""
        return self._request('GET', '/v1/roles')

    def get_samples_v1_samples_get(self) -> Any:
        """GET /v1/samples : Get Samples"""
        return self._request('GET', '/v1/samples')

    def get_sharing_v1_collections__collection_id__sharing_get(self, collection_id: str) -> Any:
        """GET /v1/collections/{collection_id}/sharing : Get Sharing"""
        return self._request('GET', '/v1/collections/{collection_id}/sharing', path={'collection_id': collection_id})

    def get_sharing_v1_items__item_id__sharing_get(self, item_id: str) -> Any:
        """GET /v1/items/{item_id}/sharing : Get Sharing"""
        return self._request('GET', '/v1/items/{item_id}/sharing', path={'item_id': item_id})

    def get_single_feature_v1_collections__collection_id__items__fid__get(self, collection_id: str, fid: str, *, crs: str | None = None, x_share_link_token: str | None = None) -> Any:
        """GET /v1/collections/{collection_id}/items/{fid} : Get Single Feature"""
        return self._request('GET', '/v1/collections/{collection_id}/items/{fid}', path={'collection_id': collection_id, 'fid': fid}, query={'crs': crs}, header={'X-Share-Link-Token': x_share_link_token})

    def get_source_v1_harvest_sources__source_id__get(self, source_id: str) -> Any:
        """GET /v1/harvest/sources/{source_id} : Get Source"""
        return self._request('GET', '/v1/harvest/sources/{source_id}', path={'source_id': source_id})

    def get_tenant_brand_v1_tenant_brand_get(self) -> Any:
        """GET /v1/tenant/brand : Get Tenant Brand"""
        return self._request('GET', '/v1/tenant/brand')

    def get_tenant_look_css_v1_looks_tenant__tenant_id__css_get(self, tenant_id: str) -> Any:
        """GET /v1/looks/tenant-{tenant_id}.css : Get Tenant Look Css"""
        return self._request('GET', '/v1/looks/tenant-{tenant_id}.css', path={'tenant_id': tenant_id})

    def get_terrain3d_upload_job_v1_terrain3d_uploads__job_id__get(self, job_id: str) -> Any:
        """GET /v1/terrain3d/uploads/{job_id} : Get Terrain3D Upload Job"""
        return self._request('GET', '/v1/terrain3d/uploads/{job_id}', path={'job_id': job_id})

    def get_tileset3d_upload_job_v1_tileset3d_uploads__job_id__get(self, job_id: str) -> Any:
        """GET /v1/tileset3d/uploads/{job_id} : Get Tileset3D Upload Job"""
        return self._request('GET', '/v1/tileset3d/uploads/{job_id}', path={'job_id': job_id})

    def get_unread_count_v1_notifications_unread_count_get(self) -> Any:
        """GET /v1/notifications/unread-count : Get Unread Count"""
        return self._request('GET', '/v1/notifications/unread-count')

    def get_upload_job_v1_uploads__job_id__get(self, job_id: str) -> Any:
        """GET /v1/uploads/{job_id} : Get Upload Job"""
        return self._request('GET', '/v1/uploads/{job_id}', path={'job_id': job_id})

    def get_usage_summary_v1_usage_summary_get(self, *, since: str | None = None, until: str | None = None, limit: int | None = None) -> Any:
        """GET /v1/usage/summary : Get Usage Summary"""
        return self._request('GET', '/v1/usage/summary', query={'since': since, 'until': until, 'limit': limit})

    def get_usage_v1_admin_usage_get(self) -> Any:
        """GET /v1/admin/usage : Get Usage"""
        return self._request('GET', '/v1/admin/usage')

    def get_usage_v1_copilot_usage_get(self) -> Any:
        """GET /v1/copilot/usage : Get Usage"""
        return self._request('GET', '/v1/copilot/usage')

    def get_users_directory_v1_users_directory_get(self, *, q: str) -> Any:
        """GET /v1/users/directory : Get Users Directory"""
        return self._request('GET', '/v1/users/directory', query={'q': q})

    def get_users_v1_users_get(self, *, page: int | None = None, page_size: int | None = None, q: str | None = None, role_id: str | None = None, sort: str | None = None, desc: bool | None = None) -> Any:
        """GET /v1/users : Get Users"""
        return self._request('GET', '/v1/users', query={'page': page, 'pageSize': page_size, 'q': q, 'roleId': role_id, 'sort': sort, 'desc': desc})

    def get_widget_schemas_v1_schemas_widgets_get(self) -> Any:
        """GET /v1/schemas/widgets : Get Widget Schemas"""
        return self._request('GET', '/v1/schemas/widgets')

    def health_health_get(self) -> Any:
        """GET /health : Health"""
        return self._request('GET', '/health')

    def import_qgs_v1_styles_qgs_import_post(self, *, body: Any) -> Any:
        """POST /v1/styles/qgs/import : Import Qgs"""
        return self._request('POST', '/v1/styles/qgs/import', body=body)

    def import_sld_v1_styles_sld_import_post(self, *, body: Any) -> Any:
        """POST /v1/styles/sld/import : Import Sld"""
        return self._request('POST', '/v1/styles/sld/import', body=body)

    def import_xlsform_v1_xlsform_import_post(self, *, collection_id: str | None = None, files: dict[str, Any]) -> Any:
        """POST /v1/xlsform/import : Import Xlsform"""
        return self._request('POST', '/v1/xlsform/import', files=files, query={'collectionId': collection_id})

    def inspect_upload_v1_uploads_inspect_post(self, *, body: Any) -> Any:
        """POST /v1/uploads/inspect : Inspect Upload"""
        return self._request('POST', '/v1/uploads/inspect', body=body)

    def isochrone_v1_routing_isochrone_post(self, *, body: Any) -> Any:
        """POST /v1/routing/isochrone : Isochrone"""
        return self._request('POST', '/v1/routing/isochrone', body=body)

    def item_dependencies_v1_items__item_id__dependencies_get(self, item_id: str, *, audience: str | None = None) -> Any:
        """GET /v1/items/{item_id}/dependencies : Item Dependencies"""
        return self._request('GET', '/v1/items/{item_id}/dependencies', path={'item_id': item_id}, query={'audience': audience})

    def item_dependency_fixes_v1_items__item_id__dependencies_fixes_post(self, item_id: str, *, body: Any) -> Any:
        """POST /v1/items/{item_id}/dependencies/fixes : Item Dependency Fixes"""
        return self._request('POST', '/v1/items/{item_id}/dependencies/fixes', body=body, path={'item_id': item_id})

    def item_impact_v1_items__item_id__impact_get(self, item_id: str) -> Any:
        """GET /v1/items/{item_id}/impact : Item Impact"""
        return self._request('GET', '/v1/items/{item_id}/impact', path={'item_id': item_id})

    def item_lineage_v1_items__item_id__lineage_get(self, item_id: str) -> Any:
        """GET /v1/items/{item_id}/lineage : Item Lineage"""
        return self._request('GET', '/v1/items/{item_id}/lineage', path={'item_id': item_id})

    def landing_page_v1__get(self) -> Any:
        """GET /v1/ : Landing Page"""
        return self._request('GET', '/v1/')

    def landing_v1_records_get(self) -> Any:
        """GET /v1/records : Landing"""
        return self._request('GET', '/v1/records')

    def landing_v1_stac_get(self) -> Any:
        """GET /v1/stac : Landing"""
        return self._request('GET', '/v1/stac')

    def launch_admin_tool_v1_admin_tools_launch__tool__post(self, tool: str) -> Any:
        """POST /v1/admin-tools/launch/{tool} : Launch Admin Tool"""
        return self._request('POST', '/v1/admin-tools/launch/{tool}', path={'tool': tool})

    def list_alerts_for_dataset_v1_datasets__item_id__alerts_get(self, item_id: str) -> Any:
        """GET /v1/datasets/{item_id}/alerts : List Alerts For Dataset"""
        return self._request('GET', '/v1/datasets/{item_id}/alerts', path={'item_id': item_id})

    def list_analysis_tools_v1_analysis_tools_get(self) -> Any:
        """GET /v1/analysis/tools : List Analysis Tools"""
        return self._request('GET', '/v1/analysis/tools')

    def list_attachments_route_v1_collections__collection_id__items__fid__attachments_get(self, collection_id: str, fid: str, *, field_key: str | None = None, x_share_link_token: str | None = None) -> Any:
        """GET /v1/collections/{collection_id}/items/{fid}/attachments : List Attachments Route"""
        return self._request('GET', '/v1/collections/{collection_id}/items/{fid}/attachments', path={'collection_id': collection_id, 'fid': fid}, query={'fieldKey': field_key}, header={'X-Share-Link-Token': x_share_link_token})

    def list_basemaps_v1_basemaps_get(self) -> Any:
        """GET /v1/basemaps : List Basemaps"""
        return self._request('GET', '/v1/basemaps')

    def list_candidate_tables_v1_collections_candidates_get(self) -> Any:
        """GET /v1/collections/candidates : List Candidate Tables"""
        return self._request('GET', '/v1/collections/candidates')

    def list_claim_mappings_v1_groups_claim_mappings_get(self) -> Any:
        """GET /v1/groups/claim-mappings : List Claim Mappings"""
        return self._request('GET', '/v1/groups/claim-mappings')

    def list_collection_indexes_v1_collections__collection_id__indexes_get(self, collection_id: str) -> Any:
        """GET /v1/collections/{collection_id}/indexes : List Collection Indexes"""
        return self._request('GET', '/v1/collections/{collection_id}/indexes', path={'collection_id': collection_id})

    def list_collection_relations_v1_collections__collection_id__relations_get(self, collection_id: str) -> Any:
        """GET /v1/collections/{collection_id}/relations : List Collection Relations"""
        return self._request('GET', '/v1/collections/{collection_id}/relations', path={'collection_id': collection_id})

    def list_collections_v1_collections_get(self, *, q: str | None = None, limit: int | None = None, offset: int | None = None, x_share_link_token: str | None = None) -> Any:
        """GET /v1/collections : List Collections"""
        return self._request('GET', '/v1/collections', query={'q': q, 'limit': limit, 'offset': offset}, header={'X-Share-Link-Token': x_share_link_token})

    def list_collections_v1_stac_collections_get(self, *, limit: str | None = None, offset: int | str | None = None, x_share_link_token: str | None = None) -> Any:
        """GET /v1/stac/collections : List Collections"""
        return self._request('GET', '/v1/stac/collections', query={'limit': limit, 'offset': offset}, header={'X-Share-Link-Token': x_share_link_token})

    def list_deliveries_v1_webhooks__webhook_id__deliveries_get(self, webhook_id: str, *, limit: int | None = None, status: str | None = None) -> Any:
        """GET /v1/webhooks/{webhook_id}/deliveries : List Deliveries"""
        return self._request('GET', '/v1/webhooks/{webhook_id}/deliveries', path={'webhook_id': webhook_id}, query={'limit': limit, 'status': status})

    def list_document_schemas_v1_schemas_get(self) -> Any:
        """GET /v1/schemas : List Document Schemas"""
        return self._request('GET', '/v1/schemas')

    def list_extensions_v1_extensions_get(self, *, all: bool | None = None) -> Any:
        """GET /v1/extensions : List Extensions"""
        return self._request('GET', '/v1/extensions', query={'all': all})

    def list_feature_layers_v1_harvest_feature_layers_get(self, *, q: str | None = None) -> Any:
        """GET /v1/harvest/feature-layers : List Feature Layers"""
        return self._request('GET', '/v1/harvest/feature-layers', query={'q': q})

    def list_features_v1_collections__collection_id__items_get(self, collection_id: str, *, limit: int | None = None, offset: int | None = None, cursor: str | None = None, bbox: str | None = None, geom_intersects: str | None = None, sortby: str | None = None, datetime: str | None = None, datetime_field: str | None = None, crs: str | None = None, bbox_crs: str | None = None, filter: str | None = None, filter_lang: str | None = None, filter_crs: str | None = None, x_share_link_token: str | None = None) -> Any:
        """GET /v1/collections/{collection_id}/items : List Features"""
        return self._request('GET', '/v1/collections/{collection_id}/items', path={'collection_id': collection_id}, query={'limit': limit, 'offset': offset, 'cursor': cursor, 'bbox': bbox, 'geom_intersects': geom_intersects, 'sortby': sortby, 'datetime': datetime, 'datetime_field': datetime_field, 'crs': crs, 'bbox-crs': bbox_crs, 'filter': filter, 'filter-lang': filter_lang, 'filter-crs': filter_crs}, header={'X-Share-Link-Token': x_share_link_token})

    def list_file_triggers_v1_file_triggers_get(self) -> Any:
        """GET /v1/file-triggers : List File Triggers"""
        return self._request('GET', '/v1/file-triggers')

    def list_geo_limits_v1_collections__collection_id__geo_limits_get(self, collection_id: str) -> Any:
        """GET /v1/collections/{collection_id}/geo-limits : List Geo Limits"""
        return self._request('GET', '/v1/collections/{collection_id}/geo-limits', path={'collection_id': collection_id})

    def list_group_members_v1_groups__group_id__members_get(self, group_id: str) -> Any:
        """GET /v1/groups/{group_id}/members : List Group Members"""
        return self._request('GET', '/v1/groups/{group_id}/members', path={'group_id': group_id})

    def list_groups_v1_groups_get(self, *, q: str | None = None) -> Any:
        """GET /v1/groups : List Groups"""
        return self._request('GET', '/v1/groups', query={'q': q})

    def list_items_v1_items_get(self, *, q: str | None = None, type: str | None = None, scope: str | None = None, page: int | None = None, page_size: int | None = None, sort: str | None = None, owner: str | None = None, keyword: Any | None = None, bbox: str | None = None, status: str | None = None) -> Any:
        """GET /v1/items : List Items"""
        return self._request('GET', '/v1/items', query={'q': q, 'type': type, 'scope': scope, 'page': page, 'pageSize': page_size, 'sort': sort, 'owner': owner, 'keyword': keyword, 'bbox': bbox, 'status': status})

    def list_items_v1_stac_collections__collection_id__items_get(self, collection_id: str, *, limit: str | None = None, offset: int | str | None = None, bbox: str | None = None, x_share_link_token: str | None = None) -> Any:
        """GET /v1/stac/collections/{collection_id}/items : List Items"""
        return self._request('GET', '/v1/stac/collections/{collection_id}/items', path={'collection_id': collection_id}, query={'limit': limit, 'offset': offset, 'bbox': bbox}, header={'X-Share-Link-Token': x_share_link_token})

    def list_keys_v1_api_keys_get(self) -> Any:
        """GET /v1/api-keys : List Keys"""
        return self._request('GET', '/v1/api-keys')

    def list_layers_v1_harvest_layers_get(self, *, q: str | None = None) -> Any:
        """GET /v1/harvest/layers : List Layers"""
        return self._request('GET', '/v1/harvest/layers', query={'q': q})

    def list_map_icons_v1_map_icons_get(self) -> Any:
        """GET /v1/map-icons : List Map Icons"""
        return self._request('GET', '/v1/map-icons')

    def list_pipeline_runs_v1_pipelines__item_id__runs_get(self, item_id: str, *, limit: int | None = None, offset: int | None = None) -> Any:
        """GET /v1/pipelines/{item_id}/runs : List Pipeline Runs"""
        return self._request('GET', '/v1/pipelines/{item_id}/runs', path={'item_id': item_id}, query={'limit': limit, 'offset': offset})

    def list_processes_v1_processes_get(self, *, limit: int | None = None) -> Any:
        """GET /v1/processes : List Processes"""
        return self._request('GET', '/v1/processes', query={'limit': limit})

    def list_public_items_v1_public_items_get(self, *, type: str | None = None, tag: str | None = None, page: int | None = None, page_size: int | None = None) -> Any:
        """GET /v1/public/items : List Public Items"""
        return self._request('GET', '/v1/public/items', query={'type': type, 'tag': tag, 'page': page, 'pageSize': page_size})

    def list_quality_checks_v1_collections__collection_id__quality_checks_get(self, collection_id: str, *, limit: int | None = None, x_share_link_token: str | None = None) -> Any:
        """GET /v1/collections/{collection_id}/quality-checks : List Quality Checks"""
        return self._request('GET', '/v1/collections/{collection_id}/quality-checks', path={'collection_id': collection_id}, query={'limit': limit}, header={'X-Share-Link-Token': x_share_link_token})

    def list_records_v1_records_collections__catalog_id__items_get(self, catalog_id: str, *, q: str | None = None, bbox: str | None = None, type: str | None = None, limit: int | None = None, page: int | None = None, x_share_link_token: str | None = None) -> Any:
        """GET /v1/records/collections/{catalog_id}/items : List Records"""
        return self._request('GET', '/v1/records/collections/{catalog_id}/items', path={'catalog_id': catalog_id}, query={'q': q, 'bbox': bbox, 'type': type, 'limit': limit, 'page': page}, header={'X-Share-Link-Token': x_share_link_token})

    def list_revisions_v1_configs__config_id__revisions_get(self, config_id: str) -> Any:
        """GET /v1/configs/{config_id}/revisions : List Revisions"""
        return self._request('GET', '/v1/configs/{config_id}/revisions', path={'config_id': config_id})

    def list_saved_queries_v1_analytics_sql_saved_get(self) -> Any:
        """GET /v1/analytics/sql/saved : List Saved Queries"""
        return self._request('GET', '/v1/analytics/sql/saved')

    def list_secrets_route_v1_secrets_get(self) -> Any:
        """GET /v1/secrets : List Secrets Route"""
        return self._request('GET', '/v1/secrets')

    def list_share_links_route_v1_items__item_id__share_links_get(self, item_id: str) -> Any:
        """GET /v1/items/{item_id}/share-links : List Share Links Route"""
        return self._request('GET', '/v1/items/{item_id}/share-links', path={'item_id': item_id})

    def list_source_records_v1_harvest_sources__source_id__records_get(self, source_id: str, *, limit: int | None = None, offset: int | None = None) -> Any:
        """GET /v1/harvest/sources/{source_id}/records : List Source Records"""
        return self._request('GET', '/v1/harvest/sources/{source_id}/records', path={'source_id': source_id}, query={'limit': limit, 'offset': offset})

    def list_sources_v1_harvest_sources_get(self) -> Any:
        """GET /v1/harvest/sources : List Sources"""
        return self._request('GET', '/v1/harvest/sources')

    def list_submission_tokens_v1_collections__collection_id__submission_tokens_get(self, collection_id: str) -> Any:
        """GET /v1/collections/{collection_id}/submission-tokens : List Submission Tokens"""
        return self._request('GET', '/v1/collections/{collection_id}/submission-tokens', path={'collection_id': collection_id})

    def list_submissions_v1_collections__collection_id__submissions_get(self, collection_id: str, *, status: str | None = None, x_share_link_token: str | None = None) -> Any:
        """GET /v1/collections/{collection_id}/submissions : List Submissions"""
        return self._request('GET', '/v1/collections/{collection_id}/submissions', path={'collection_id': collection_id}, query={'status': status}, header={'X-Share-Link-Token': x_share_link_token})

    def list_usage_tasks_v1_usage_tasks_get(self, *, page: int | None = None, page_size: int | None = None, actor_id: str | None = None) -> Any:
        """GET /v1/usage/tasks : List Usage Tasks"""
        return self._request('GET', '/v1/usage/tasks', query={'page': page, 'pageSize': page_size, 'actorId': actor_id})

    def list_webhook_tokens_route_v1_pipelines__item_id__webhook_tokens_get(self, item_id: str) -> Any:
        """GET /v1/pipelines/{item_id}/webhook-tokens : List Webhook Tokens Route"""
        return self._request('GET', '/v1/pipelines/{item_id}/webhook-tokens', path={'item_id': item_id})

    def list_webhooks_v1_webhooks_get(self) -> Any:
        """GET /v1/webhooks : List Webhooks"""
        return self._request('GET', '/v1/webhooks')

    def load_communes_route_v1_referentiels_communes_post(self, *, body: Any) -> Any:
        """POST /v1/referentiels/communes : Load Communes Route"""
        return self._request('POST', '/v1/referentiels/communes', body=body)

    def matrix_v1_routing_matrix_post(self, *, body: Any) -> Any:
        """POST /v1/routing/matrix : Matrix"""
        return self._request('POST', '/v1/routing/matrix', body=body)

    def my_entries_v1_collections__collection_id__my_entries_get(self, collection_id: str, *, limit: int | None = None, x_share_link_token: str | None = None) -> Any:
        """GET /v1/collections/{collection_id}/my-entries : My Entries"""
        return self._request('GET', '/v1/collections/{collection_id}/my-entries', path={'collection_id': collection_id}, query={'limit': limit}, header={'X-Share-Link-Token': x_share_link_token})

    def patch_collection_v1_collections__collection_id__patch(self, collection_id: str, *, body: Any) -> Any:
        """PATCH /v1/collections/{collection_id} : Patch Collection"""
        return self._request('PATCH', '/v1/collections/{collection_id}', body=body, path={'collection_id': collection_id})

    def patch_extension_v1_extensions__extension_id__patch(self, extension_id: str, *, body: Any) -> Any:
        """PATCH /v1/extensions/{extension_id} : Patch Extension"""
        return self._request('PATCH', '/v1/extensions/{extension_id}', body=body, path={'extension_id': extension_id})

    def patch_preference_v1_notifications_preference_patch(self, *, body: Any) -> Any:
        """PATCH /v1/notifications/preference : Patch Preference"""
        return self._request('PATCH', '/v1/notifications/preference', body=body)

    def patch_role_v1_roles__role_id__patch(self, role_id: str, *, body: Any) -> Any:
        """PATCH /v1/roles/{role_id} : Patch Role"""
        return self._request('PATCH', '/v1/roles/{role_id}', body=body, path={'role_id': role_id})

    def patch_source_v1_harvest_sources__source_id__patch(self, source_id: str, *, body: Any) -> Any:
        """PATCH /v1/harvest/sources/{source_id} : Patch Source"""
        return self._request('PATCH', '/v1/harvest/sources/{source_id}', body=body, path={'source_id': source_id})

    def patch_user_v1_users__user_id__patch(self, user_id: str, *, body: Any) -> Any:
        """PATCH /v1/users/{user_id} : Patch User"""
        return self._request('PATCH', '/v1/users/{user_id}', body=body, path={'user_id': user_id})

    def post_derived_dashboard_v1_items__item_id__derived_dashboard_post(self, item_id: str, *, body: Any) -> Any:
        """POST /v1/items/{item_id}/derived-dashboard : Post Derived Dashboard"""
        return self._request('POST', '/v1/items/{item_id}/derived-dashboard', body=body, path={'item_id': item_id})

    def post_notification_read_v1_notifications__notification_id__read_post(self, notification_id: str) -> Any:
        """POST /v1/notifications/{notification_id}/read : Post Notification Read"""
        return self._request('POST', '/v1/notifications/{notification_id}/read', path={'notification_id': notification_id})

    def post_notifications_read_all_v1_notifications_read_all_post(self) -> Any:
        """POST /v1/notifications/read-all : Post Notifications Read All"""
        return self._request('POST', '/v1/notifications/read-all')

    def post_role_v1_roles_post(self, *, body: Any) -> Any:
        """POST /v1/roles : Post Role"""
        return self._request('POST', '/v1/roles', body=body)

    def post_sample_load_v1_samples__sample_id__load_post(self, sample_id: str) -> Any:
        """POST /v1/samples/{sample_id}/load : Post Sample Load"""
        return self._request('POST', '/v1/samples/{sample_id}/load', path={'sample_id': sample_id})

    def post_template_instance_v1_templates__template_id__instances_post(self, template_id: str, *, body: Any) -> Any:
        """POST /v1/templates/{template_id}/instances : Post Template Instance"""
        return self._request('POST', '/v1/templates/{template_id}/instances', body=body, path={'template_id': template_id})

    def presign_attachment_v1_collections__collection_id__items__fid__attachments_presign_post(self, collection_id: str, fid: str, *, x_share_link_token: str | None = None, body: Any) -> Any:
        """POST /v1/collections/{collection_id}/items/{fid}/attachments/presign : Presign Attachment"""
        return self._request('POST', '/v1/collections/{collection_id}/items/{fid}/attachments/presign', body=body, path={'collection_id': collection_id, 'fid': fid}, header={'X-Share-Link-Token': x_share_link_token})

    def presign_raster_upload_v1_raster_uploads_presign_post(self, *, body: Any) -> Any:
        """POST /v1/raster/uploads/presign : Presign Raster Upload"""
        return self._request('POST', '/v1/raster/uploads/presign', body=body)

    def presign_terrain3d_upload_v1_terrain3d_uploads_presign_post(self, *, body: Any) -> Any:
        """POST /v1/terrain3d/uploads/presign : Presign Terrain3D Upload"""
        return self._request('POST', '/v1/terrain3d/uploads/presign', body=body)

    def presign_tileset3d_part_v1_tileset3d_uploads__job_id__parts__part_number__presign_post(self, job_id: str, part_number: int) -> Any:
        """POST /v1/tileset3d/uploads/{job_id}/parts/{part_number}/presign : Presign Tileset3D Part"""
        return self._request('POST', '/v1/tileset3d/uploads/{job_id}/parts/{part_number}/presign', path={'job_id': job_id, 'part_number': part_number})

    def presign_upload_v1_uploads_presign_post(self, *, body: Any) -> Any:
        """POST /v1/uploads/presign : Presign Upload"""
        return self._request('POST', '/v1/uploads/presign', body=body)

    def preview_pipeline_route_v1_pipelines__item_id__preview_post(self, item_id: str, *, up_to: str, body: Any | None = None) -> Any:
        """POST /v1/pipelines/{item_id}/preview : Preview Pipeline Route"""
        return self._request('POST', '/v1/pipelines/{item_id}/preview', body=body, path={'item_id': item_id}, query={'upTo': up_to})

    def preview_unsaved_pipeline_route_v1_pipelines_preview_post(self, *, up_to: str, body: Any) -> Any:
        """POST /v1/pipelines/preview : Preview Unsaved Pipeline Route"""
        return self._request('POST', '/v1/pipelines/preview', body=body, query={'upTo': up_to})

    def profile_collection_v1_collections__collection_id__profile_get(self, collection_id: str, *, x_share_link_token: str | None = None) -> Any:
        """GET /v1/collections/{collection_id}/profile : Profile Collection"""
        return self._request('GET', '/v1/collections/{collection_id}/profile', path={'collection_id': collection_id}, header={'X-Share-Link-Token': x_share_link_token})

    def public_challenge_v1_public_submit__token__challenge_get(self, token: str) -> Any:
        """GET /v1/public/submit/{token}/challenge : Public Challenge"""
        return self._request('GET', '/v1/public/submit/{token}/challenge', path={'token': token})

    def public_dataset_social_preview_v1_public_datasets__collection_id__social_preview_get(self, collection_id: str) -> Any:
        """GET /v1/public/datasets/{collection_id}/social-preview : Public Dataset Social Preview"""
        return self._request('GET', '/v1/public/datasets/{collection_id}/social-preview', path={'collection_id': collection_id})

    def public_item_social_preview_v1_public_items__item_id__social_preview_get(self, item_id: str) -> Any:
        """GET /v1/public/items/{item_id}/social-preview : Public Item Social Preview"""
        return self._request('GET', '/v1/public/items/{item_id}/social-preview', path={'item_id': item_id})

    def public_item_thumbnail_v1_public_items__item_id__thumbnail_get(self, item_id: str) -> Any:
        """GET /v1/public/items/{item_id}/thumbnail : Public Item Thumbnail"""
        return self._request('GET', '/v1/public/items/{item_id}/thumbnail', path={'item_id': item_id})

    def public_kit_v1_public_submit__token__kit_get(self, token: str) -> Any:
        """GET /v1/public/submit/{token}/kit : Public Kit"""
        return self._request('GET', '/v1/public/submit/{token}/kit', path={'token': token})

    def public_robots_v1_public_robots_txt_get(self) -> Any:
        """GET /v1/public/robots.txt : Public Robots"""
        return self._request('GET', '/v1/public/robots.txt')

    def public_site_social_preview_v1_public_sites__slug__social_preview_get(self, slug: str) -> Any:
        """GET /v1/public/sites/{slug}/social-preview : Public Site Social Preview"""
        return self._request('GET', '/v1/public/sites/{slug}/social-preview', path={'slug': slug})

    def public_sitemap_slice_v1_public_sitemap__n__xml_get(self, n: int) -> Any:
        """GET /v1/public/sitemap-{n}.xml : Public Sitemap Slice"""
        return self._request('GET', '/v1/public/sitemap-{n}.xml', path={'n': n})

    def public_sitemap_v1_public_sitemap_xml_get(self) -> Any:
        """GET /v1/public/sitemap.xml : Public Sitemap"""
        return self._request('GET', '/v1/public/sitemap.xml')

    def put_feature_v1_collections__collection_id__items__fid__put(self, collection_id: str, fid: str, *, if_match: str | None = None, x_share_link_token: str | None = None, body: Any) -> Any:
        """PUT /v1/collections/{collection_id}/items/{fid} : Put Feature"""
        return self._request('PUT', '/v1/collections/{collection_id}/items/{fid}', body=body, path={'collection_id': collection_id, 'fid': fid}, header={'if-match': if_match, 'X-Share-Link-Token': x_share_link_token})

    def put_geo_limit_v1_collections__collection_id__geo_limits__target_type___target_id__put(self, collection_id: str, target_type: str, target_id: str, *, body: Any) -> Any:
        """PUT /v1/collections/{collection_id}/geo-limits/{target_type}/{target_id} : Put Geo Limit"""
        return self._request('PUT', '/v1/collections/{collection_id}/geo-limits/{target_type}/{target_id}', body=body, path={'collection_id': collection_id, 'target_type': target_type, 'target_id': target_id})

    def put_llm_settings_v1_copilot_llm_settings_put(self, *, body: Any) -> Any:
        """PUT /v1/copilot/llm-settings : Put Llm Settings"""
        return self._request('PUT', '/v1/copilot/llm-settings', body=body)

    def put_preferences_v1_me_preferences_put(self, *, body: Any) -> Any:
        """PUT /v1/me/preferences : Put Preferences"""
        return self._request('PUT', '/v1/me/preferences', body=body)

    def put_sharing_v1_collections__collection_id__sharing_put(self, collection_id: str, *, body: Any) -> Any:
        """PUT /v1/collections/{collection_id}/sharing : Put Sharing"""
        return self._request('PUT', '/v1/collections/{collection_id}/sharing', body=body, path={'collection_id': collection_id})

    def put_tenant_brand_v1_tenant_brand_put(self, *, body: Any) -> Any:
        """PUT /v1/tenant/brand : Put Tenant Brand"""
        return self._request('PUT', '/v1/tenant/brand', body=body)

    def put_tenant_limits_v1_admin_usage_limits_put(self, *, body: Any) -> Any:
        """PUT /v1/admin/usage/limits : Put Tenant Limits"""
        return self._request('PUT', '/v1/admin/usage/limits', body=body)

    def raster_zonal_stats_v1_raster__item_id__zonal_stats_post(self, item_id: str, *, x_share_link_token: str | None = None, body: Any) -> Any:
        """POST /v1/raster/{item_id}/zonal-stats : Raster Zonal Stats"""
        return self._request('POST', '/v1/raster/{item_id}/zonal-stats', body=body, path={'item_id': item_id}, header={'X-Share-Link-Token': x_share_link_token})

    def read_attachment_file_v1_collections__collection_id__items__fid__attachments__attachment_id__file_get(self, collection_id: str, fid: str, attachment_id: str, *, x_share_link_token: str | None = None) -> Any:
        """GET /v1/collections/{collection_id}/items/{fid}/attachments/{attachment_id}/file : Read Attachment File"""
        return self._request('GET', '/v1/collections/{collection_id}/items/{fid}/attachments/{attachment_id}/file', path={'collection_id': collection_id, 'fid': fid, 'attachment_id': attachment_id}, header={'X-Share-Link-Token': x_share_link_token})

    def read_map_icon_file_v1_map_icons__icon_id__file_get(self, icon_id: str, *, x_share_link_token: str | None = None) -> Any:
        """GET /v1/map-icons/{icon_id}/file : Read Map Icon File"""
        return self._request('GET', '/v1/map-icons/{icon_id}/file', path={'icon_id': icon_id}, header={'X-Share-Link-Token': x_share_link_token})

    def read_raster_coverage_v1_raster__item_id__coverage_get(self, item_id: str, *, bbox: str | None = None, bbox_crs: str | None = None, width: int | None = None, height: int | None = None, f: str | None = None, x_share_link_token: str | None = None) -> Any:
        """GET /v1/raster/{item_id}/coverage : Read Raster Coverage"""
        return self._request('GET', '/v1/raster/{item_id}/coverage', path={'item_id': item_id}, query={'bbox': bbox, 'bbox-crs': bbox_crs, 'width': width, 'height': height, 'f': f}, header={'X-Share-Link-Token': x_share_link_token})

    def read_raster_map_v1_raster__item_id__map_get(self, item_id: str, *, bbox: str | None = None, bbox_crs: str | None = None, width: int | None = None, height: int | None = None, f: str | None = None, rescale: str | None = None, colormap_name: str | None = None, bidx: str | None = None, x_share_link_token: str | None = None) -> Any:
        """GET /v1/raster/{item_id}/map : Read Raster Map"""
        return self._request('GET', '/v1/raster/{item_id}/map', path={'item_id': item_id}, query={'bbox': bbox, 'bbox-crs': bbox_crs, 'width': width, 'height': height, 'f': f, 'rescale': rescale, 'colormap_name': colormap_name, 'bidx': bidx}, header={'X-Share-Link-Token': x_share_link_token})

    def read_raster_point_v1_raster__item_id__point_get(self, item_id: str, *, lon: float, lat: float, x_share_link_token: str | None = None) -> Any:
        """GET /v1/raster/{item_id}/point : Read Raster Point"""
        return self._request('GET', '/v1/raster/{item_id}/point', path={'item_id': item_id}, query={'lon': lon, 'lat': lat}, header={'X-Share-Link-Token': x_share_link_token})

    def read_raster_tile_v1_raster__item_id__tiles__z___x___y__get(self, item_id: str, z: int, x: int, y: int, *, rescale: str | None = None, colormap_name: str | None = None, bidx: str | None = None, x_share_link_token: str | None = None) -> Any:
        """GET /v1/raster/{item_id}/tiles/{z}/{x}/{y} : Read Raster Tile"""
        return self._request('GET', '/v1/raster/{item_id}/tiles/{z}/{x}/{y}', path={'item_id': item_id, 'z': z, 'x': x, 'y': y}, query={'rescale': rescale, 'colormap_name': colormap_name, 'bidx': bidx}, header={'X-Share-Link-Token': x_share_link_token})

    def read_submission_attachment_v1_collections__collection_id__submissions__submission_id__attachment_get(self, collection_id: str, submission_id: str, *, file_id: str | None = None, x_share_link_token: str | None = None) -> Any:
        """GET /v1/collections/{collection_id}/submissions/{submission_id}/attachment : Read Submission Attachment"""
        return self._request('GET', '/v1/collections/{collection_id}/submissions/{submission_id}/attachment', path={'collection_id': collection_id, 'submission_id': submission_id}, query={'fileId': file_id}, header={'X-Share-Link-Token': x_share_link_token})

    def read_terrain3d_tile_v1_terrain3d__item_id__tiles__z___x___y__png_get(self, item_id: str, z: int, x: int, y: int, *, x_share_link_token: str | None = None) -> Any:
        """GET /v1/terrain3d/{item_id}/tiles/{z}/{x}/{y}.png : Read Terrain3D Tile"""
        return self._request('GET', '/v1/terrain3d/{item_id}/tiles/{z}/{x}/{y}.png', path={'item_id': item_id, 'z': z, 'x': x, 'y': y}, header={'X-Share-Link-Token': x_share_link_token})

    def read_thumbnail_v1_items__item_id__thumbnail_get(self, item_id: str) -> Any:
        """GET /v1/items/{item_id}/thumbnail : Read Thumbnail"""
        return self._request('GET', '/v1/items/{item_id}/thumbnail', path={'item_id': item_id})

    def read_tileset3d_entry_v1_tileset3d__item_id___path__get(self, item_id: str, path: str, *, x_share_link_token: str | None = None) -> Any:
        """GET /v1/tileset3d/{item_id}/{path} : Read Tileset3D Entry"""
        return self._request('GET', '/v1/tileset3d/{item_id}/{path}', path={'item_id': item_id, 'path': path}, header={'X-Share-Link-Token': x_share_link_token})

    def register_collection_v1_collections_post(self, *, body: Any) -> Any:
        """POST /v1/collections : Register Collection"""
        return self._request('POST', '/v1/collections', body=body)

    def register_extension_v1_extensions_post(self, *, body: Any) -> Any:
        """POST /v1/extensions : Register Extension"""
        return self._request('POST', '/v1/extensions', body=body)

    def reject_submission_v1_collections__collection_id__submissions__submission_id__reject_post(self, collection_id: str, submission_id: str, *, x_share_link_token: str | None = None, body: Any) -> Any:
        """POST /v1/collections/{collection_id}/submissions/{submission_id}/reject : Reject Submission"""
        return self._request('POST', '/v1/collections/{collection_id}/submissions/{submission_id}/reject', body=body, path={'collection_id': collection_id, 'submission_id': submission_id}, header={'X-Share-Link-Token': x_share_link_token})

    def related_records_v1_collections__collection_id__items__fid__related__relation_id__get(self, collection_id: str, fid: str, relation_id: str, *, direction: str | None = None, limit: int | None = None, offset: int | None = None, x_share_link_token: str | None = None) -> Any:
        """GET /v1/collections/{collection_id}/items/{fid}/related/{relation_id} : Related Records"""
        return self._request('GET', '/v1/collections/{collection_id}/items/{fid}/related/{relation_id}', path={'collection_id': collection_id, 'fid': fid, 'relation_id': relation_id}, query={'direction': direction, 'limit': limit, 'offset': offset}, header={'X-Share-Link-Token': x_share_link_token})

    def remove_feature_v1_collections__collection_id__items__fid__delete(self, collection_id: str, fid: str, *, if_match: str | None = None, x_share_link_token: str | None = None) -> Any:
        """DELETE /v1/collections/{collection_id}/items/{fid} : Remove Feature"""
        return self._request('DELETE', '/v1/collections/{collection_id}/items/{fid}', path={'collection_id': collection_id, 'fid': fid}, header={'if-match': if_match, 'X-Share-Link-Token': x_share_link_token})

    def remove_group_member_v1_groups__group_id__members__member_id__delete(self, group_id: str, member_id: str) -> Any:
        """DELETE /v1/groups/{group_id}/members/{member_id} : Remove Group Member"""
        return self._request('DELETE', '/v1/groups/{group_id}/members/{member_id}', path={'group_id': group_id, 'member_id': member_id})

    def rename_group_v1_groups__group_id__patch(self, group_id: str, *, body: Any) -> Any:
        """PATCH /v1/groups/{group_id} : Rename Group"""
        return self._request('PATCH', '/v1/groups/{group_id}', body=body, path={'group_id': group_id})

    def replay_delivery_v1_webhooks__webhook_id__deliveries__event_id__replay_post(self, webhook_id: str, event_id: str) -> Any:
        """POST /v1/webhooks/{webhook_id}/deliveries/{event_id}/replay : Replay Delivery"""
        return self._request('POST', '/v1/webhooks/{webhook_id}/deliveries/{event_id}/replay', path={'webhook_id': webhook_id, 'event_id': event_id})

    def request_tenant_purge_v1_compliance_tenants__tenant_id__purge_post(self, tenant_id: str, *, body: Any) -> Any:
        """POST /v1/compliance/tenants/{tenant_id}/purge : Request Tenant Purge"""
        return self._request('POST', '/v1/compliance/tenants/{tenant_id}/purge', body=body, path={'tenant_id': tenant_id})

    def reset_reader_state_route_v1_pipelines__item_id__reader_state_delete(self, item_id: str, *, node_id: str | None = None) -> Any:
        """DELETE /v1/pipelines/{item_id}/reader-state : Reset Reader State Route"""
        return self._request('DELETE', '/v1/pipelines/{item_id}/reader-state', path={'item_id': item_id}, query={'nodeId': node_id})

    def resolve_share_link_route_v1_share_links__token__get(self, token: str) -> Any:
        """GET /v1/share-links/{token} : Resolve Share Link Route"""
        return self._request('GET', '/v1/share-links/{token}', path={'token': token})

    def restore_feature_version_v1_collections__collection_id__items__fid__history__version_id__restore_post(self, collection_id: str, fid: str, version_id: int, *, x_share_link_token: str | None = None) -> Any:
        """POST /v1/collections/{collection_id}/items/{fid}/history/{version_id}/restore : Restore Feature Version"""
        return self._request('POST', '/v1/collections/{collection_id}/items/{fid}/history/{version_id}/restore', path={'collection_id': collection_id, 'fid': fid, 'version_id': version_id}, header={'X-Share-Link-Token': x_share_link_token})

    def retry_pipeline_run_route_v1_pipelines_runs__run_id__retry_post(self, run_id: str, *, body: Any | None = None) -> Any:
        """POST /v1/pipelines/runs/{run_id}/retry : Retry Pipeline Run Route"""
        return self._request('POST', '/v1/pipelines/runs/{run_id}/retry', body=body, path={'run_id': run_id})

    def reverse_geocode_v1_geocode_reverse_get(self, *, lon: float, lat: float) -> Any:
        """GET /v1/geocode/reverse : Reverse Geocode"""
        return self._request('GET', '/v1/geocode/reverse', query={'lon': lon, 'lat': lat})

    def revoke_key_v1_api_keys__key_id__delete(self, key_id: str) -> Any:
        """DELETE /v1/api-keys/{key_id} : Revoke Key"""
        return self._request('DELETE', '/v1/api-keys/{key_id}', path={'key_id': key_id})

    def revoke_share_link_route_v1_items__item_id__share_links__link_id__delete(self, item_id: str, link_id: str) -> Any:
        """DELETE /v1/items/{item_id}/share-links/{link_id} : Revoke Share Link Route"""
        return self._request('DELETE', '/v1/items/{item_id}/share-links/{link_id}', path={'item_id': item_id, 'link_id': link_id})

    def revoke_submission_token_v1_collections__collection_id__submission_tokens__token_id__delete(self, collection_id: str, token_id: str) -> Any:
        """DELETE /v1/collections/{collection_id}/submission-tokens/{token_id} : Revoke Submission Token"""
        return self._request('DELETE', '/v1/collections/{collection_id}/submission-tokens/{token_id}', path={'collection_id': collection_id, 'token_id': token_id})

    def rollback_config_v1_configs__config_id__rollback_post(self, config_id: str, *, body: Any) -> Any:
        """POST /v1/configs/{config_id}/rollback : Rollback Config"""
        return self._request('POST', '/v1/configs/{config_id}/rollback', body=body, path={'config_id': config_id})

    def rotate_webhook_secret_v1_webhooks__webhook_id__rotate_secret_post(self, webhook_id: str, *, body: Any) -> Any:
        """POST /v1/webhooks/{webhook_id}/rotate-secret : Rotate Webhook Secret"""
        return self._request('POST', '/v1/webhooks/{webhook_id}/rotate-secret', body=body, path={'webhook_id': webhook_id})

    def route_v1_routing_route_post(self, *, body: Any) -> Any:
        """POST /v1/routing/route : Route"""
        return self._request('POST', '/v1/routing/route', body=body)

    def run_collection_analysis_v1_collections__collection_id__analysis_post(self, collection_id: str, *, x_share_link_token: str | None = None, body: Any) -> Any:
        """POST /v1/collections/{collection_id}/analysis : Run Collection Analysis"""
        return self._request('POST', '/v1/collections/{collection_id}/analysis', body=body, path={'collection_id': collection_id}, header={'X-Share-Link-Token': x_share_link_token})

    def run_pipeline_route_v1_pipelines__item_id__run_post(self, item_id: str, *, body: Any | None = None) -> Any:
        """POST /v1/pipelines/{item_id}/run : Run Pipeline Route"""
        return self._request('POST', '/v1/pipelines/{item_id}/run', body=body, path={'item_id': item_id})

    def run_source_v1_harvest_sources__source_id__run_post(self, source_id: str) -> Any:
        """POST /v1/harvest/sources/{source_id}/run : Run Source"""
        return self._request('POST', '/v1/harvest/sources/{source_id}/run', path={'source_id': source_id})

    def search_get_v1_stac_search_get(self, *, bbox: str | None = None, datetime: str | None = None, collections: str | None = None, ids: str | None = None, intersects: str | None = None, limit: str | None = None, token: str | None = None, x_share_link_token: str | None = None) -> Any:
        """GET /v1/stac/search : Search Get"""
        return self._request('GET', '/v1/stac/search', query={'bbox': bbox, 'datetime': datetime, 'collections': collections, 'ids': ids, 'intersects': intersects, 'limit': limit, 'token': token}, header={'X-Share-Link-Token': x_share_link_token})

    def search_post_v1_stac_search_post(self, *, x_share_link_token: str | None = None, body: Any) -> Any:
        """POST /v1/stac/search : Search Post"""
        return self._request('POST', '/v1/stac/search', body=body, header={'X-Share-Link-Token': x_share_link_token})

    def service_area_v1_routing_service_area_post(self, *, body: Any) -> Any:
        """POST /v1/routing/service-area : Service Area"""
        return self._request('POST', '/v1/routing/service-area', body=body)

    def set_sharing_v1_items__item_id__sharing_put(self, item_id: str, *, body: Any) -> Any:
        """PUT /v1/items/{item_id}/sharing : Set Sharing"""
        return self._request('PUT', '/v1/items/{item_id}/sharing', body=body, path={'item_id': item_id})

    def sign_out_v1_me_sign_out_post(self) -> Any:
        """POST /v1/me/sign-out : Sign Out"""
        return self._request('POST', '/v1/me/sign-out')

    def start_quality_check_v1_collections__collection_id__quality_checks_post(self, collection_id: str, *, x_share_link_token: str | None = None) -> Any:
        """POST /v1/collections/{collection_id}/quality-checks : Start Quality Check"""
        return self._request('POST', '/v1/collections/{collection_id}/quality-checks', path={'collection_id': collection_id}, header={'X-Share-Link-Token': x_share_link_token})

    def stream_collection_versions_v1_live_collections_get(self, *, ids: Any) -> Any:
        """GET /v1/live/collections : Stream Collection Versions"""
        return self._request('GET', '/v1/live/collections', query={'ids': ids})

    def submit_v1_public_submit__token__post(self, token: str, *, files: dict[str, Any]) -> Any:
        """POST /v1/public/submit/{token} : Submit"""
        return self._request('POST', '/v1/public/submit/{token}', files=files, path={'token': token})

    def trigger_pipeline_webhook_route_v1_pipelines__item_id__trigger_post(self, item_id: str, *, idempotency_key: str | None = None, body: Any | None = None) -> Any:
        """POST /v1/pipelines/{item_id}/trigger : Trigger Pipeline Webhook Route"""
        return self._request('POST', '/v1/pipelines/{item_id}/trigger', body=body, path={'item_id': item_id}, header={'Idempotency-Key': idempotency_key})

    def unregister_collection_v1_collections__collection_id__delete(self, collection_id: str) -> Any:
        """DELETE /v1/collections/{collection_id} : Unregister Collection"""
        return self._request('DELETE', '/v1/collections/{collection_id}', path={'collection_id': collection_id})

    def update_config_by_item_v1_configs_by_item__item_id__put(self, item_id: str, *, if_match: str | None = None, body: Any) -> Any:
        """PUT /v1/configs/by-item/{item_id} : Update Config By Item"""
        return self._request('PUT', '/v1/configs/by-item/{item_id}', body=body, path={'item_id': item_id}, header={'if-match': if_match})

    def update_config_v1_configs__config_id__put(self, config_id: str, *, if_match: str | None = None, body: Any) -> Any:
        """PUT /v1/configs/{config_id} : Update Config"""
        return self._request('PUT', '/v1/configs/{config_id}', body=body, path={'config_id': config_id}, header={'if-match': if_match})

    def update_item_v1_items__item_id__patch(self, item_id: str, *, if_match: str | None = None, body: Any) -> Any:
        """PATCH /v1/items/{item_id} : Update Item"""
        return self._request('PATCH', '/v1/items/{item_id}', body=body, path={'item_id': item_id}, header={'if-match': if_match})

    def update_saved_query_v1_analytics_sql_saved__query_id__put(self, query_id: str, *, body: Any) -> Any:
        """PUT /v1/analytics/sql/saved/{query_id} : Update Saved Query"""
        return self._request('PUT', '/v1/analytics/sql/saved/{query_id}', body=body, path={'query_id': query_id})

    def update_secret_route_v1_secrets__secret_id__put(self, secret_id: str, *, body: Any) -> Any:
        """PUT /v1/secrets/{secret_id} : Update Secret Route"""
        return self._request('PUT', '/v1/secrets/{secret_id}', body=body, path={'secret_id': secret_id})

    def update_webhook_v1_webhooks__webhook_id__patch(self, webhook_id: str, *, body: Any) -> Any:
        """PATCH /v1/webhooks/{webhook_id} : Update Webhook"""
        return self._request('PATCH', '/v1/webhooks/{webhook_id}', body=body, path={'webhook_id': webhook_id})

    def upload_thumbnail_v1_items__item_id__thumbnail_post(self, item_id: str, *, files: dict[str, Any]) -> Any:
        """POST /v1/items/{item_id}/thumbnail : Upload Thumbnail"""
        return self._request('POST', '/v1/items/{item_id}/thumbnail', files=files, path={'item_id': item_id})

    def verify_admin_tool_session_v1_admin_tools_verify_get(self) -> Any:
        """GET /v1/admin-tools/verify : Verify Admin Tool Session"""
        return self._request('GET', '/v1/admin-tools/verify')

    def verify_audit_v1_compliance_audit_verify_get(self) -> Any:
        """GET /v1/compliance/audit/verify : Verify Audit"""
        return self._request('GET', '/v1/compliance/audit/verify')

    def wfs_endpoint_v1_ows_wfs_get(self, *, x_share_link_token: str | None = None) -> Any:
        """GET /v1/ows/wfs : Wfs Endpoint"""
        return self._request('GET', '/v1/ows/wfs', header={'X-Share-Link-Token': x_share_link_token})

    def wms_endpoint_v1_ows_wms_get(self, *, x_share_link_token: str | None = None) -> Any:
        """GET /v1/ows/wms : Wms Endpoint"""
        return self._request('GET', '/v1/ows/wms', header={'X-Share-Link-Token': x_share_link_token})

    def wmts_capabilities_rest_v1_ows_wmts_1_0_0_WMTSCapabilities_xml_get(self) -> Any:
        """GET /v1/ows/wmts/1.0.0/WMTSCapabilities.xml : Wmts Capabilities Rest"""
        return self._request('GET', '/v1/ows/wmts/1.0.0/WMTSCapabilities.xml')

    def wmts_endpoint_v1_ows_wmts_get(self, *, x_share_link_token: str | None = None) -> Any:
        """GET /v1/ows/wmts : Wmts Endpoint"""
        return self._request('GET', '/v1/ows/wmts', header={'X-Share-Link-Token': x_share_link_token})

    def wmts_tile_rest_v1_ows_wmts_1_0_0__layer___style___tms___z___row___col__png_get(self, layer: str, style: str, tms: str, z: int, row: int, col: int, *, x_share_link_token: str | None = None) -> Any:
        """GET /v1/ows/wmts/1.0.0/{layer}/{style}/{tms}/{z}/{row}/{col}.png : Wmts Tile Rest"""
        return self._request('GET', '/v1/ows/wmts/1.0.0/{layer}/{style}/{tms}/{z}/{row}/{col}.png', path={'layer': layer, 'style': style, 'tms': tms, 'z': z, 'row': row, 'col': col}, header={'X-Share-Link-Token': x_share_link_token})
