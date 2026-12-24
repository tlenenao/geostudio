// SPDX-License-Identifier: Apache-2.0
export { useItemClient } from "./ItemClientProvider";

export * from "./domains/identity.hooks";
export * from "./domains/apiKeys.hooks";
export * from "./domains/tenantBrand.hooks";
export * from "./domains/llmGovernance.hooks";
export * from "./domains/notifications.hooks";
export * from "./domains/savedQueries.hooks";
// starter.hooks (parcours de démarrage) n'est pas réexporté : ses consommateurs sont tous
// paresseux, l'importer directement le garde hors de la charge initiale (SHELL-02).
export * from "./domains/items.hooks";
export * from "./domains/collectionsAdmin.hooks";
export * from "./domains/impact.hooks";
export * from "./domains/extensionsAdminTools.hooks";
export * from "./domains/layers.hooks";
export * from "./domains/datasets.hooks";
export * from "./domains/pipelines.hooks";
export * from "./domains/alerts.hooks";
export * from "./domains/reports.hooks";
export * from "./domains/apps.hooks";
export * from "./domains/usage.hooks";
export * from "./domains/secrets.hooks";
export * from "./domains/webhooks.hooks";
export * from "./domains/quotaUsage.hooks";
