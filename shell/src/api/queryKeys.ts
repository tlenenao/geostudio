// SPDX-License-Identifier: Apache-2.0
// Fabrique des clés React Query invalidées depuis plusieurs fichiers (SHELL-15). Module sans
// dépendance (charge initiale). Les rest-args conservent l'arité du littéral remplacé :
// `["items", undefined]` et `["items"]` sont deux clés distinctes pour React Query.
export const qk = {
  alertEvaluations: (...a: [string] | [string, number | undefined, number | undefined]) =>
    ["alert-evaluations", ...a] as const,
  alertRules: (datasetItemId: string) => ["alert-rules", datasetItemId] as const,
  items: (...a: [] | [unknown]) => ["items", ...a] as const,
  item: (pk: string | undefined) => ["item", pk] as const,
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
} as const;
