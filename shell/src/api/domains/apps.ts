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
import { apiErrorFromProblem } from "../ApiError";
import { ensureOk, type ItemClientBase } from "../base";
import { toFrontLayer, type RawMapLayer } from "../mapLayerMapping";
import { ifMatchHeader } from "../ifMatch";
import { takeSseEvents } from "../sse";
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
          look?: AppConfig["look"];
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
        look: c.look ?? null,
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
          look?: AppConfig["look"];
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
        look: c.look ?? null,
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
          look: config.look ?? null,
        },
        undefined,
        ifMatchHeader(config.baseVersion),
      );
      return saved?.version;
    },

    async copilotTurn(itemId, payload, onStep, signal, onToken): Promise<CopilotTurnResult> {
      const plain = () =>
        request<CopilotTurnResult>(
          "POST",
          "/copilot/turn",
          { itemId, ...payload },
          COPILOT_TURN_TIMEOUT_MS,
        );
      if (!onStep) return plain();
      // GEO-19 : même corps, réponse diffusée (fetch + flux : EventSource ne sait pas faire de POST).
      const res = await base.authFetch(
        `${base.coreUrl}/copilot/turn/stream`,
        {
          method: "POST",
          headers: { Accept: "text/event-stream", "Content-Type": "application/json" },
          body: JSON.stringify({ itemId, ...payload }),
          signal,
        },
        COPILOT_TURN_TIMEOUT_MS,
      );
      // Cœur sans la route de flux : repli sur la route non-flux.
      if (res.status === 404 || res.status === 405) return plain();
      await ensureOk(res);
      if (!res.body) throw new Error("copilot stream without body");
      const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
      let buffer = "";
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        const { events, rest } = takeSseEvents(buffer + value);
        buffer = rest;
        for (const { event, data } of events) {
          const parsed = JSON.parse(data) as Record<string, unknown>;
          if (event === "step") onStep(parsed.tool as string);
          else if (event === "token") onToken?.(parsed.text as string);
          else if (event === "result") {
            void reader.cancel();
            return parsed as unknown as CopilotTurnResult;
          } else if (event === "error") {
            void reader.cancel();
            throw apiErrorFromProblem(parsed, {
              retryAfter: typeof parsed.retryAfter === "number" ? parsed.retryAfter : undefined,
            });
          }
        }
      }
      throw new Error("copilot stream ended without result");
    },

    async getAppConfigSchema(): Promise<Record<string, unknown>> {
      return request<Record<string, unknown>>("GET", "/schemas/app-config");
    },
  };
}
