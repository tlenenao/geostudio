// SPDX-License-Identifier: Apache-2.0
// Implémentation "sidecar loopback" d'ItemClient pour le desktop-etl (Phase
// G, docs/archive/v0/superpowers/plans/2026-09-18-desktop-etl-phase-fg.md, Tâche 4).
// Même repli que StaticItemClient.ts : `partialItemClient` (SHELL-08) rejette
// tout ce qui n'a pas de sens sans backend cœur (catalogue, partage, harvest,
// connecteurs, secrets, 3D, MCP…) ; implémentation réelle seulement pour les
// méthodes pipeline.
import type {
  ConfigRevisionInfo,
  Item,
  ItemClient,
  PageParams,
  PipelineOpsCatalog,
  PipelinePayload,
  PipelineRun,
} from "../api/types";
import { OWNER_PERMISSIONS } from "../auth/permissions";
import { partialItemClient } from "../api/partialItemClient";
import { t } from "../i18n";
import "../i18n/domains/misc";

function unsupported<T = never>(): Promise<T> {
  return Promise.reject(new Error(t("desktop.unsupported")));
}

export function createDesktopItemClient(connection: {
  baseUrl: string;
  token: string;
}): ItemClient {
  const { baseUrl, token } = connection;
  // Le sidecar n'a pas de GET /pipelines/{id} (contrat verrouillé, roadmap
  // §3.1 — seul un PUT existe) : le payload actif doit donc être gardé ici,
  // côté client desktop, en plus d'être poussé au sidecar à chaque PUT.
  const localPayloads = new Map<string, PipelinePayload>();
  // PipelineBuilderPage (route /pipelines/:pk/edit) appelle aussi
  // useItem(pk) -> client.getItem(pk) pour le garde de permission
  // (hasPermission(itemQuery.data, "write")) — sans ce cache, getItem()
  // rejetait toujours (méthode générique "hors périmètre desktop"),
  // itemQuery passait en isError, et la page affichait "Pipeline
  // introuvable." juste après un Enregistrer réussi. Trouvé en exécutant
  // le golden path réel sur Windows (Tâche 6).
  const localItems = new Map<string, Item>();

  async function sidecarFetch<T>(method: string, path: string, body?: unknown): Promise<T> {
    const res = await fetch(`${baseUrl}${path}`, {
      method,
      headers: {
        Authorization: `Bearer ${token}`,
        ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
    if (!res.ok) throw new Error(`sidecar ${method} ${path} -> ${res.status}`);
    if (res.status === 204) return undefined as T;
    return (await res.json()) as T;
  }

  return partialItemClient(
    {
      async createPipelineItem(input: {
        title: string;
        owner: string;
        pipeline: PipelinePayload;
      }): Promise<Item> {
        const pk = crypto.randomUUID();
        localPayloads.set(pk, input.pipeline);
        await sidecarFetch<void>("PUT", `/pipelines/${pk}`, input.pipeline);
        const item: Item = {
          pk,
          resourceType: "pipeline",
          title: input.title,
          abstract: "",
          owner: input.owner,
          thumbnailUrl: null,
          date: new Date().toISOString(),
          configId: pk,
          isPublished: false,
          license: "",
          language: "fr",
          permissions: OWNER_PERMISSIONS,
        };
        localItems.set(pk, item);
        return item;
      },

      async getPipelineConfig(pk: string): Promise<PipelinePayload> {
        const payload = localPayloads.get(pk);
        if (!payload) throw new Error(`getPipelineConfig: no local pipeline for ${pk}`);
        return payload;
      },

      async savePipelineConfig(pk: string, payload: PipelinePayload): Promise<number | undefined> {
        localPayloads.set(pk, payload);
        await sidecarFetch<void>("PUT", `/pipelines/${pk}`, payload);
        return undefined; // le sidecar n'a pas de versionnage de config
      },

      async getPipelineOps(): Promise<PipelineOpsCatalog> {
        return sidecarFetch<PipelineOpsCatalog>("GET", "/pipelines/ops");
      },

      async getPipelineNextRun(cron: string): Promise<{ nextRun: string }> {
        return sidecarFetch<{ nextRun: string }>(
          "GET",
          `/pipelines/next-run?cron=${encodeURIComponent(cron)}`,
        );
      },

      async runPipeline(pk: string): Promise<{ runId: string }> {
        return sidecarFetch<{ runId: string }>("POST", `/pipelines/${pk}/run`);
      },

      async getPipelineRuns(pk: string, params?: PageParams): Promise<PipelineRun[]> {
        const query = new URLSearchParams();
        if (params?.limit !== undefined) query.set("limit", String(params.limit));
        if (params?.offset !== undefined) query.set("offset", String(params.offset));
        const qs = query.toString();
        return sidecarFetch<PipelineRun[]>("GET", `/pipelines/${pk}/runs${qs ? `?${qs}` : ""}`);
      },

      async previewPipeline(
        pk: string | null,
        upToNodeId: string,
        draft?: PipelinePayload,
      ): Promise<Record<string, unknown>[]> {
        if (pk === null) {
          // Le sidecar stocke les pipelines par item : pas d'aperçu avant enregistrement.
          return unsupported();
        }
        return sidecarFetch<Record<string, unknown>[]>(
          "POST",
          `/pipelines/${pk}/preview?upTo=${encodeURIComponent(upToNodeId)}`,
          draft !== undefined ? { pipeline: draft } : undefined,
        );
      },

      // Exception délibérée à la discipline "rejet explicite" ci-dessous :
      // ConfigHistoryPanel.tsx (rendu inconditionnellement par
      // PipelineBuilderPage dès pk !== null) affiche un bandeau d'erreur
      // visible en permanence sur un rejet ; [] est une réponse vraie (aucune
      // révision n'existe en desktop, design §1 non-but) et rend un panneau
      // "aucune version" au lieu d'un faux état d'erreur, pour zéro coût.
      async listConfigRevisions(_pk: string): Promise<ConfigRevisionInfo[]> {
        return [];
      },

      // Pas de cache dataset côté sidecar (queryDataSource est
      // non supporté en mode desktop, aucune résolution de DataSource) —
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

      async getItem(pk: string): Promise<Item> {
        const item = localItems.get(pk);
        if (!item) throw new Error(`getItem: no local pipeline for ${pk}`);
        return item;
      },
      // PipelineBuilderPage attend etlEnabled (D09) avant d'afficher la palette :
      // le sidecar desktop EST le moteur ETL, seul le pipeline est disponible.
      async getInstanceInfo(..._args: unknown[]) {
        return {
          readOnly: false,
          etlEnabled: true,
          exportEnabled: false,
          appExportEnabled: false,
          tileset3dEnabled: false,
          terrain3dEnabled: false,
          copilotEnabled: false,
          adminToolsEnabled: false,
          quotasEnabled: false,
          rasterEnabled: false,
          routingEnabled: false,
          experimentalOpsEnabled: false,
          externalBasemapsEnabled: false,
        };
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
      // getShareLinkToken?() est réservé à l'ItemClient de la page /embed —
      // omis pour la même raison.
    },
    () => t("desktop.unsupported"),
  );
}
