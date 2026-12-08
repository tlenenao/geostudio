// SPDX-License-Identifier: Apache-2.0
import { CONFIG_SCHEMA_VERSION } from "../configSchemaVersion";
import type {
  ActionMessage,
  AppConfig,
  CopilotTurnResult,
  DataSource,
  ItemClient,
  Page,
  PrintLayoutConfig,
  PublicMapConfig,
  Theme,
  Variable,
} from "../types";
import { toFrontLayer, type ItemClientBase, type RawMapLayer } from "../base";
import { ifMatchHeader } from "../ifMatch";
import { datasetPreviewConfig, mapRuntimeConfig } from "./publicSynth";

type AppsMethods = Pick<
  ItemClient,
  "getAppConfig" | "getPublicAppConfig" | "saveAppConfig" | "copilotTurn" | "getAppConfigSchema"
>;

// Le cœur accorde jusqu'à 30s à un tour de copilote (TURN_TIMEOUT_SECONDS,
// core/app/copilot/routes.py) : 30s + 5s de marge, au lieu des 15s par défaut
// de fetchWithTimeout (base.ts) qui coupaient un tour encore en cours.
export const COPILOT_TURN_TIMEOUT_MS = 35_000;

export function createAppsMethods(base: ItemClientBase): AppsMethods {
  const { request } = base;
  return {
    async getAppConfig(pk: string, mode?: "runtime"): Promise<AppConfig> {
      const qs = mode ? `?mode=${mode}` : "";
      const data = await request<{
        version?: number;
        warnings?: string[];
        config?: {
          kind?: "app" | "dashboard";
          theme?: Theme;
          dataSources?: DataSource[];
          messages?: ActionMessage[];
          pages?: Page[];
          variables?: Variable[];
          layout?: AppConfig["layout"] | null;
          navigationMode?: "tabs" | "story";
          interactions?: "auto" | "manual";
          printLayout?: PrintLayoutConfig | null;
        };
      }>("GET", `/configs/by-item/${pk}${qs}`);
      const c = data.config;
      if (!c?.layout) throw new Error("getAppConfig: config has no layout");
      return {
        kind: c.kind ?? "app",
        theme: c.theme ?? {},
        dataSources: c.dataSources ?? [],
        // Configs enregistrées avant P10.01 : le cœur renvoie id null/absent.
        messages: (c.messages ?? []).map((m, i) => (m.id ? m : { ...m, id: `msg-${i}` })),
        // Idem pour les actions d'entrée de chapitre (j10-006) : sans id, retirer l'une les retire toutes.
        pages: c.pages?.map((p) => ({
          ...p,
          onEnter: p.onEnter?.map((m, i) => (m.id ? m : { ...m, id: `${p.id}-enter-${i}` })),
        })),
        variables: c.variables,
        layout: c.layout,
        navigationMode: c.navigationMode,
        interactions: c.interactions,
        printLayout: c.printLayout ?? null,
        baseVersion: data.version,
        ...(data.warnings?.length ? { warnings: data.warnings } : {}),
      };
    },

    async getPublicAppConfig(pk: string): Promise<AppConfig> {
      const data = await request<{
        config?: {
          kind?: "app" | "dashboard" | "map" | "dataset";
          theme?: Theme;
          dataSources?: DataSource[];
          messages?: ActionMessage[];
          pages?: Page[];
          variables?: Variable[];
          layout?: AppConfig["layout"] | null;
          navigationMode?: "tabs" | "story";
          interactions?: "auto" | "manual";
          map?: PublicMapConfig;
          dataset?: { source?: string; collectionId?: string | null };
        };
      }>("GET", `/public/configs/by-item/${encodeURIComponent(pk)}`);
      const c = data.config;
      // AUD-075 : map/dataset n'ont pas de layout, on en synthétise un (en mémoire).
      // Piège n°5 : mêmes couches que le chemin authentifié (toFrontLayer : défauts, champs nuls).
      if (c?.kind === "map" && c.map)
        return mapRuntimeConfig({
          ...c.map,
          layers: (c.map.layers ?? []).map((l) => toFrontLayer(l as unknown as RawMapLayer)),
        });
      if (c?.kind === "dataset" && c.dataset?.source === "collection" && c.dataset.collectionId)
        return datasetPreviewConfig(c.dataset.collectionId);
      if (!c?.layout) throw new Error("getPublicAppConfig: config has no layout");
      return {
        kind: c.kind === "dashboard" ? "dashboard" : "app",
        theme: c.theme ?? {},
        dataSources: c.dataSources ?? [],
        messages: c.messages ?? [],
        pages: c.pages,
        variables: c.variables,
        layout: c.layout,
        navigationMode: c.navigationMode,
        interactions: c.interactions,
      };
    },

    async saveAppConfig(pk: string, config: AppConfig): Promise<number | undefined> {
      const saved = await request<{ version?: number }>(
        "PUT",
        `/configs/by-item/${pk}`,
        {
          schemaVersion: CONFIG_SCHEMA_VERSION,
          kind: config.kind,
          theme: config.theme,
          dataSources: config.dataSources,
          messages: config.messages,
          pages: config.pages,
          variables: config.variables,
          layout: config.layout,
          navigationMode: config.navigationMode,
          interactions: config.interactions,
          printLayout: config.printLayout ?? null,
        },
        undefined,
        ifMatchHeader(config.baseVersion),
      );
      return saved?.version;
    },

    async copilotTurn(itemId, payload): Promise<CopilotTurnResult> {
      return request<CopilotTurnResult>(
        "POST",
        "/copilot/turn",
        { itemId, ...payload },
        COPILOT_TURN_TIMEOUT_MS,
      );
    },

    async getAppConfigSchema(): Promise<Record<string, unknown>> {
      return request<Record<string, unknown>>("GET", "/schemas/app-config");
    },
  };
}
