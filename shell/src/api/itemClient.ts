// SPDX-License-Identifier: Apache-2.0
import type { ItemClient } from "./types";
import {
  createBase,
  FeatureValidationError,
  SqlQueryError,
  toFrontLayer,
  type RawMapLayer,
} from "./base";
import { createAlertsMethods } from "./domains/alerts";
import { createAppsMethods } from "./domains/apps";
import { createAttachmentsMethods } from "./domains/attachments";
import { createCollectKitMethods } from "./domains/collectKit";
import { createCollectionsAdminMethods } from "./domains/collectionsAdmin";
import { createImpactMethods } from "./domains/impact";
import { createDatasetsMethods } from "./domains/datasets";
import { createExportsIngestionMethods } from "./domains/exportsIngestion";
import { createExtensionsAdminToolsMethods } from "./domains/extensionsAdminTools";
import { createFeaturesMethods } from "./domains/features";
import { createIdentityMethods } from "./domains/identity";
import { createItemsMethods } from "./domains/items";
import { createLayersMethods } from "./domains/layers";
import { createApiKeysMethods } from "./domains/apiKeys";
import { createLlmGovernanceMethods } from "./domains/llmGovernance";
import { createNotificationsMethods } from "./domains/notifications";
import { createSavedQueriesMethods } from "./domains/savedQueries";
import { createStarterMethods } from "./domains/starter";
import { createPipelinesMethods } from "./domains/pipelines";
import { createQuotaUsageMethods } from "./domains/quotaUsage";
import { createReportsMethods } from "./domains/reports";
import { createSecretsMethods } from "./domains/secrets";
import { createRasterMethods } from "./domains/raster";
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
}): ItemClient {
  const base = createBase(opts);

  return {
    ...createIdentityMethods(base),
    ...createApiKeysMethods(base),
    ...createLlmGovernanceMethods(base),
    ...createNotificationsMethods(base),
    ...createSavedQueriesMethods(base),
    ...createStarterMethods(base),
    ...createItemsMethods(base),
    ...createCollectionsAdminMethods(base),
    ...createImpactMethods(base),
    ...createExtensionsAdminToolsMethods(base),
    ...createLayersMethods(base),
    ...createDatasetsMethods(base),
    ...createPipelinesMethods(base),
    ...createAlertsMethods(base),
    ...createReportsMethods(base),
    ...createAppsMethods(base),
    ...createAttachmentsMethods(base),
    ...createCollectKitMethods(base),
    ...createFeaturesMethods(base),
    ...createExportsIngestionMethods(base),
    ...createTiles3dMethods(base),
    ...createRasterMethods(base),
    ...createUsageMethods(base),
    ...createGeocodingMethods(base),
    ...createAnalysisMethods(base),
    ...createRoutingMethods(base),
    ...createQuotaUsageMethods(base),
    ...createSecretsMethods(base),
    getAuthToken: base.getToken,
    getCoreUrl: () => base.coreUrl,
    getShareLinkToken: base.getShareLinkToken,
    fetchUrl: base.fetchUrl,
  };
}
