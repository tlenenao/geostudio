// SPDX-License-Identifier: Apache-2.0
// Fabrique des clés React Query invalidées depuis plusieurs fichiers (SHELL-15). Module sans
// dépendance (charge initiale). Les rest-args conservent l'arité du littéral remplacé :
// `["items", undefined]` et `["items"]` sont deux clés distinctes pour React Query.
export const qk = {
  alertEvaluations: (...a: [string] | [string, number | undefined, number | undefined]) =>
    ["alert-evaluations", ...a] as const,
  alertRules: (datasetItemId: string) => ["alert-rules", datasetItemId] as const,
  items: (...a: [] | [unknown]) => ["items", ...a] as const,
  itemFacets: (params: unknown) => ["item-facets", params] as const,
  instance: () => ["instance"] as const,
  groups: (...a: [] | [string]) => ["groups", ...a] as const,
  groupMembers: (groupId: string) => ["groupMembers", groupId] as const,
  groupClaimMappings: () => ["group-claim-mappings"] as const,
  userDirectory: (q: string) => ["userDirectory", q] as const,
  sharing: (...a: [] | [string | undefined]) => ["sharing", ...a] as const,
  shareLinks: (itemId: string | undefined) => ["shareLinks", itemId] as const,
  metadataCatalog: () => ["metadata-catalog"] as const,
  featureGeojson: (url: string | undefined) => ["feature-geojson", url] as const,
  item: (pk: string | undefined) => ["item", pk] as const,
  publicItem: (pk: string) => ["public-item", pk] as const,
  publicItemConfig: (pk: string) => ["public-item-config", pk] as const,
  collectionSchema: (id: string | undefined) => ["collection-schema", id] as const,
  collectionSharing: (...a: [] | [string | undefined]) => ["collection-sharing", ...a] as const,
  dataset: (id: string | undefined) => ["dataset", id] as const,
  dependencies: (...a: [] | [string | undefined] | [string, "anonymous"]) =>
    ["dependencies", ...a] as const,
  map: (pk: string | undefined) => ["map", pk] as const,
  notifications: (...a: unknown[]) => ["notifications", ...a] as const,
  webhooks: () => ["webhooks"] as const,
  webhookDeliveries: (...a: [string] | [string, string]) =>
    ["webhooks", a[0], "deliveries", ...a.slice(1)] as const,
  widgetManifests: () => ["widget-manifests"] as const,
  apiKeys: (...a: unknown[]) => ["api-keys", ...a] as const,
  app: (...a: unknown[]) => ["app", ...a] as const,
  collections: (...a: unknown[]) => ["collections", ...a] as const,
  geoLimits: (...a: unknown[]) => ["geo-limits", ...a] as const,
  collectionIndexes: (...a: unknown[]) => ["collection-indexes", ...a] as const,
  pipeline: (...a: unknown[]) => ["pipeline", ...a] as const,
  pipelineWebhookTokens: (...a: unknown[]) => ["pipeline-webhook-tokens", ...a] as const,
  me: (...a: unknown[]) => ["me", ...a] as const,
  roles: (...a: unknown[]) => ["roles", ...a] as const,
  users: (...a: unknown[]) => ["users", ...a] as const,
  reportSchedule: (...a: unknown[]) => ["report-schedule", ...a] as const,
  samples: (...a: unknown[]) => ["samples", ...a] as const,
  secrets: (...a: unknown[]) => ["secrets", ...a] as const,
  llmUsage: (...a: unknown[]) => ["llm-usage", ...a] as const,
  llmSettings: (...a: unknown[]) => ["llm-settings", ...a] as const,
  extensions: (...a: unknown[]) => ["extensions", ...a] as const,
  harvestSources: (...a: unknown[]) => ["harvest-sources", ...a] as const,
  myEntries: (...a: unknown[]) => ["my-entries", ...a] as const,
  mapDataVersion: (sourceId: string) => ["map-data-version", sourceId] as const,
  /** Préfixe « datasource » : une écriture dans l'app périme aussi l'analyse (isSourceQuery). */
  analysisSource: (sourceId: string, collectionId: string) =>
    ["datasource", sourceId, "analysis", collectionId] as const,
  analysisSourceRun: (sourceId: string, collectionId: string, run: unknown) =>
    [...qk.analysisSource(sourceId, collectionId), run] as const,
  analysisTools: () => ["analysis-tools"] as const,
  analysisCollections: () => ["analysis-collections"] as const,
  analysisRasters: () => ["analysis-rasters"] as const,
  attachments: (...a: unknown[]) => ["attachments", ...a] as const,
} as const;

// Requêtes nourries par les données d'une source, clé [préfixe, id de source, de dataset ou de collection, …].
const SOURCE_QUERY_PREFIXES = new Set<unknown>([
  "datasource",
  "table-page",
  "indicator-exact",
  "kpi-value",
  "kpi-reference",
  "kpi-sparkline",
  "chart-compare-current",
  "chart-compare-reference",
  "datasource-explorer",
  "analytics-filter-options",
  "analytics-filter-bounds",
  "my-entries",
  "related-records",
  "map-data-version",
]);

/** Prédicat d'invalidation : une écriture ou une nouvelle version périme tout ce qui en dérive. */
export const isSourceQuery = (q: { queryKey: readonly unknown[] }) =>
  SOURCE_QUERY_PREFIXES.has(q.queryKey[0]);
