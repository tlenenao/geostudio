// SPDX-License-Identifier: Apache-2.0
// Implémentation "zéro backend" d'ItemClient pour le mode Statique (SP-18a).
// Le cœur a déjà réécrit toute DataSource "features" en "static" avant
// l'export (core/app/appexport/freeze.py) — queryDataSource n'a donc besoin
// que de la même branche "static" que createItemClient (itemClient.ts)
// utilise déjà en direct, jamais de réseau.
//
// Toutes les autres méthodes d'ItemClient (catalogue, partage, harvest,
// ingestion, pipelines, alertes, rapports, 3D, MCP…) n'ont aucun sens sans
// backend : elles rejettent via `partialItemClient` (repli unique, SHELL-08).
import { t } from "../i18n";
import type { AppConfig, DataRecord, DataSource, ItemClient } from "../api/types";
import { partialItemClient } from "../api/partialItemClient";
import "../i18n/domains/widgets";

export function createStaticItemClient(config: AppConfig): ItemClient {
  return partialItemClient(
    {
      // --- Implémentées réellement (Step 3) ---
      async getAppConfig() {
        return config;
      },
      async getPublicAppConfig() {
        return config;
      },
      async queryDataSource(source: DataSource): Promise<DataRecord[]> {
        return (source.query.records as DataRecord[] | undefined) ?? [];
      },
      // Pas de cache dataset en export statique (queryDataSource lit
      // directement source.query.records, jamais resolveDataset()) —
      // no-op plutôt qu'un rejet : signature synchrone (void, pas Promise),
      // même prudence que featuresUrl() ci-dessous vis-à-vis d'un appel
      // synchrone pendant un rendu.
      invalidateDatasetCache(): void {},
      // Must NOT throw: unlike every other method here, this one has a
      // non-Promise signature and can be called synchronously during render
      // (e.g. ExplorerDrawer.tsx builds a MapConfig on every render whenever
      // the Explorer is open) — a throw there unmounts the whole tree with no
      // recovery. "about:blank" is an inert placeholder MapView's
      // maplibregl geojson source can fail to fetch asynchronously (logged,
      // layer skipped) rather than crash synchronously (SP-18a review, I6).
      featuresUrl(): string {
        return "about:blank";
      },

      async getJobsBacklog() {
        return null;
      },
      // Même raisonnement que featuresUrl() ci-dessus : signature synchrone,
      // potentiellement appelée pendant un rendu (popup carte, widget
      // Formulaire) — un throw synchrone démonterait tout l'arbre sans
      // recours. "about:blank" est un placeholder inerte, aucune pièce jointe
      // n'a de sens sans backend réel.
      attachmentFileUrl(): string {
        return "about:blank";
      },
      // getAuthToken?() et getCoreUrl?() sont optionnels sur ItemClient et
      // n'ont pas de sens sans backend réel (aucun jeton, aucune base URL de
      // cœur) : omis intentionnellement plutôt qu'implémentés pour rejeter.
    },
    () => t("staticExport.unsupported"),
  );
}
