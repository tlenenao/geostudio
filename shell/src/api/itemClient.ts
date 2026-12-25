// SPDX-License-Identifier: Apache-2.0
import type { ItemClient } from "./types";
import { lazyDomain } from "./lazyDomain";
import { createBase, FeatureValidationError, SqlQueryError } from "./base";
import { toFrontLayer, type RawMapLayer } from "./mapLayerMapping";
import { createAttachmentsMethods } from "./domains/attachments";
import { createCollectKitMethods } from "./domains/collectKit";
import { createImpactMethods } from "./domains/impact";
import { createDatasetsMethods } from "./domains/datasets";
import { createIdentityMethods } from "./domains/identity";
import { createApiKeysMethods } from "./domains/apiKeys";
import { createTenantBrandMethods } from "./domains/tenantBrand";
import { createLlmGovernanceMethods } from "./domains/llmGovernance";
import { createNotificationsMethods } from "./domains/notifications";
import { createLiveMethods } from "./domains/live";
import { createSavedQueriesMethods } from "./domains/savedQueries";
import { createStarterMethods } from "./domains/starter";
import { createQuotaUsageMethods } from "./domains/quotaUsage";
import { createSecretsMethods } from "./domains/secrets";
import { createWebhooksMethods } from "./domains/webhooks";
import { createTiles3dMethods } from "./domains/tiles3d";
import { createUsageMethods } from "./domains/usage";
import { createGeocodingMethods } from "./domains/geocoding";
import { createAnalysisMethods } from "./domains/analysis";
import { createRoutingMethods } from "./domains/routing";

export { FeatureValidationError, SqlQueryError, toFrontLayer, type RawMapLayer };

export function createItemClient(opts: {
  coreUrl: string;
  getToken: () => string | undefined;
  getShareLinkToken?: () => string | undefined;
  onUnauthorized?: () => Promise<string | undefined>;
  onSecondFactorRequired?: () => void;
}): ItemClient {
  const base = createBase(opts);

  return {
    ...createIdentityMethods(base),
    ...createApiKeysMethods(base),
    ...createTenantBrandMethods(base),
    ...createLlmGovernanceMethods(base),
    ...createNotificationsMethods(base),
    ...createLiveMethods(base),
    ...createSavedQueriesMethods(base),
    ...createStarterMethods(base),
    ...lazyDomain(base, () => import("./domains/items").then((m) => m.createItemsMethods), [
      "listItems",
      "getItemFacets",
      "getItem",
      "getItemBySlug",
      "getPublicItem",
      "listPublicItems",
      "getMetadataCatalog",
      "getInstanceInfo",
      "getWidgetManifests",
      "createConfigItem",
      "updateItem",
      "uploadThumbnail",
      "deleteItem",
      "listGroups",
      "createGroup",
      "addGroupMember",
      "listGroupMembers",
      "removeGroupMember",
      "renameGroup",
      "deleteGroup",
      "listGroupClaimMappings",
      "createGroupClaimMapping",
      "deleteGroupClaimMapping",
      "searchUserDirectory",
      "getSharing",
      "setSharing",
      "createShareLink",
      "listShareLinks",
      "revokeShareLink",
      "listConfigRevisions",
      "rollbackConfig",
      "getConfigRevision",
      "createBookmarkItem",
      "getBookmarkConfig",
    ]),
    ...lazyDomain(
      base,
      () => import("./domains/collectionsAdmin").then((m) => m.createCollectionsAdminMethods),
      [
        "listCollections",
        "listCandidateTables",
        "createCollection",
        "createEmptyCollection",
        "updateCollection",
        "deleteCollection",
        "getCollectionSharing",
        "setCollectionSharing",
        "listGeoLimits",
        "putGeoLimit",
        "deleteGeoLimit",
        "listCollectionIndexes",
        "createCollectionIndex",
        "deleteCollectionIndex",
      ],
    ),
    ...createImpactMethods(base),
    ...lazyDomain(
      base,
      () =>
        import("./domains/extensionsAdminTools").then((m) => m.createExtensionsAdminToolsMethods),
      [
        "listActiveExtensions",
        "listAllExtensions",
        "setExtensionEnabled",
        "createExtension",
        "updateExtension",
        "deleteExtension",
        "launchAdminTool",
        "getInstanceStatus",
        "getJobsBacklog",
        "listHarvestSources",
        "createHarvestSource",
        "updateHarvestSource",
        "deleteHarvestSource",
        "runHarvestSource",
        "listHarvestSourceRecords",
      ],
    ),
    ...lazyDomain(base, () => import("./domains/layers").then((m) => m.createLayersMethods), [
      "createMapItem",
      "getMapConfig",
      "saveMapConfig",
      "listLayerSources",
      "listFeatureLayers",
      "sampleCollectionField",
      "uploadMapIcon",
      "listMapIcons",
      "listTenantBasemaps",
      "deleteMapIcon",
      "fetchMapIconBlob",
      "importSldPaint",
      "exportMapGpkg",
      "importQgisProject",
    ]),
    ...createDatasetsMethods(base),
    ...lazyDomain(base, () => import("./domains/pipelines").then((m) => m.createPipelinesMethods), [
      "createPipelineItem",
      "getPipelineConfig",
      "savePipelineConfig",
      "getPipelineOps",
      "getPipelineNextRun",
      "runPipeline",
      "getPipelineRuns",
      "cancelPipelineRun",
      "retryPipelineRun",
      "previewPipeline",
      "createPipelineTargetCollection",
      "listPipelineWebhookTokens",
      "createPipelineWebhookToken",
      "revokePipelineWebhookToken",
    ]),
    ...lazyDomain(base, () => import("./domains/alerts").then((m) => m.createAlertsMethods), [
      "createAlertRuleItem",
      "getAlertRuleConfig",
      "saveAlertRuleConfig",
      "listAlertRulesForDataset",
      "getAlertEvaluations",
      "evaluateAlertRule",
      "acknowledgeAlertRule",
    ]),
    ...lazyDomain(base, () => import("./domains/reports").then((m) => m.createReportsMethods), [
      "createReportScheduleItem",
      "getReportScheduleConfig",
      "saveReportScheduleConfig",
      "getReportRuns",
    ]),
    ...lazyDomain(base, () => import("./domains/apps").then((m) => m.createAppsMethods), [
      "getAppConfig",
      "getPublicAppConfig",
      "saveAppConfig",
      "copilotTurn",
      "getAppConfigSchema",
    ]),
    ...createAttachmentsMethods(base),
    ...createCollectKitMethods(base),
    ...lazyDomain(base, () => import("./domains/features").then((m) => m.createFeaturesMethods), [
      "getCollection",
      "getCollectionPermission",
      "createFeature",
      "updateFeature",
      "deleteFeature",
      "getFeature",
      "listFeatureHistory",
      "restoreFeatureVersion",
      "listCollectionRelations",
      "listRelatedRecords",
      "listSubmissions",
      "approveSubmission",
      "rejectSubmission",
      "listSubmissionTokens",
      "createSubmissionToken",
      "revokeSubmissionToken",
      "listMyEntries",
      "importXlsForm",
    ]),
    ...lazyDomain(
      base,
      () => import("./domains/exportsIngestion").then((m) => m.createExportsIngestionMethods),
      [
        "createExport",
        "getExportJob",
        "cancelExport",
        "createAppExport",
        "getAppExportJob",
        "presignUpload",
        "uploadToPresignedUrl",
        "inspectUpload",
        "createIngestionJob",
        "getIngestionJob",
        "cancelIngestionJob",
        "cancelExportJob",
        "runAnalyticsSql",
        "loadFrenchCommunes",
      ],
    ),
    ...createTiles3dMethods(base),
    ...lazyDomain(base, () => import("./domains/raster").then((m) => m.createRasterMethods), [
      "listHostedRasterSources",
      "presignRasterUpload",
      "createRasterUpload",
      "getRasterUploadJob",
      "getRasterInfo",
      "rasterZonalStats",
    ]),
    ...createUsageMethods(base),
    ...createGeocodingMethods(base),
    ...createAnalysisMethods(base),
    ...createRoutingMethods(base),
    ...createQuotaUsageMethods(base),
    ...createSecretsMethods(base),
    ...createWebhooksMethods(base),
    getAuthToken: base.getToken,
    getCoreUrl: () => base.coreUrl,
    getShareLinkToken: base.getShareLinkToken,
    fetchUrl: base.fetchUrl,
  };
}
