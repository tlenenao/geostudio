// SPDX-License-Identifier: Apache-2.0
// Sources « Analyse » d'une app : un outil serveur appliqué à une autre source, relancé quand la
// requête effective de celle-ci (filtres, contexte, sélection) change.
import { useEffect, useMemo, useState } from "react";
import { useQueries, useQueryClient } from "@tanstack/react-query";
import { analysisFiltersOf } from "../api/domains/datasets";
import { qk } from "../api/queryKeys";
import { useItemClient } from "../api/ItemClientProvider";
import type { AnalysisRequest, DataRecord, DataSource, DataSourceState } from "../api/types";
import { lastDataOf, refreshIntervalMs } from "./dataSourceQuery";
import { errorStatusOf } from "./widgets/DataError";

export const ANALYSIS_DELAY_MS = 400;
const MAX_FEATURES = 5000; // borne du cœur
const STALE_MS = 5 * 60_000; // revenir à un filtre récent ne relance pas l'analyse

/** Entrée résolue ; `undefined` tant que son dataset charge, `null` si elle n'est pas analysable. */
export type AnalysisInput = { collectionId: string; query: Record<string, unknown> };
type ResolveInput = (input: DataSource) => AnalysisInput | null | undefined;
type Run = { collectionId: string; body: AnalysisRequest };

/** Entrées admises : une source `features` du cœur (même règle que le cœur à l'enregistrement). */
export const canFeedAnalysis = (s: DataSource) => s.type === "features" && s.service === "core";

const PENDING: DataSourceState = { loading: true, error: false, records: [] };
const FAILED: DataSourceState = { loading: false, error: true, records: [] };
const NEEDS_LOGIN: DataSourceState = { ...FAILED, needsLogin: true };

export function useAnalysisSources(
  sources: DataSource[],
  resolveInput: ResolveInput,
): Record<string, DataSourceState> {
  const client = useItemClient();
  const queryClient = useQueryClient();
  // Relu à chaque rendu : `AppRenderer` consomme `useAuth`, donc suit l'ouverture de session.
  const anonymous = Boolean(client.getAuthToken && !client.getAuthToken());

  const analyses = sources.filter((s) => s.type === "analysis");
  const states: Record<string, DataSourceState> = {};
  const wanted: Record<string, Run> = {};
  for (const s of analyses) {
    const a = s.analysis;
    const input = sources.find((x) => x.id === a?.inputSourceId && canFeedAnalysis(x));
    const resolved = input && a?.tool ? resolveInput(input) : null;
    if (anonymous) states[s.id] = NEEDS_LOGIN;
    else if (resolved === undefined) states[s.id] = PENDING;
    else if (resolved === null || !a) states[s.id] = FAILED;
    else
      wanted[s.id] = {
        collectionId: resolved.collectionId,
        body: {
          tool: a.tool,
          params: a.params,
          otherCollectionId: a.otherCollectionId || undefined,
          output: "ephemeral",
          limit: MAX_FEATURES,
          ...analysisFiltersOf(resolved.query),
        },
      };
  }

  // Filtre en cours de saisie, curseur glissé : une seule analyse, une fois la requête stable.
  const wantedKey = JSON.stringify(wanted);
  const [stableKey, setStableKey] = useState(wantedKey);
  useEffect(() => {
    if (wantedKey === stableKey) return;
    const timer = setTimeout(() => setStableKey(wantedKey), ANALYSIS_DELAY_MS);
    return () => clearTimeout(timer);
  }, [wantedKey, stableKey]);
  const stable = useMemo(() => JSON.parse(stableKey) as Record<string, Run>, [stableKey]);

  const active = analyses.filter((s) => wanted[s.id]);
  const results = useQueries({
    queries: active.map((s) => {
      const run = stable[s.id] as Run | undefined;
      const { collectionId } = wanted[s.id];
      return {
        queryKey: qk.analysisSourceRun(s.id, collectionId, run ?? null),
        enabled: run !== undefined,
        staleTime: STALE_MS,
        // Sans intervalle propre, celui de l'entrée : le résultat vieillit au même rythme qu'elle.
        refetchInterval: refreshIntervalMs({
          ...s,
          refreshSeconds:
            s.refreshSeconds ??
            sources.find((x) => x.id === s.analysis?.inputSourceId)?.refreshSeconds,
        }),
        placeholderData: () => lastDataOf(queryClient, qk.analysisSource(s.id, collectionId)),
        queryFn: async ({ signal }: { signal: AbortSignal }) => {
          const { collectionId, body } = run!;
          const result = await client.runAnalysis(collectionId, body, signal);
          // L'aperçu du cœur ne donne pas d'id : le rang sert aux lignes et aux clics.
          const features = (result.featureCollection?.features ?? []).map((f, id) => ({
            ...(f as GeoJSON.Feature),
            properties: (f as GeoJSON.Feature).properties ?? {},
            id,
          }));
          return {
            records: features as DataRecord[],
            analysis: {
              tool: body.tool,
              params: body.params,
              featureCollection: { type: "FeatureCollection" as const, features },
              truncated: result.truncated ?? false,
            },
          };
        },
      };
    }),
  });
  active.forEach((s, i) => {
    const r = results[i];
    const outdated = JSON.stringify(stable[s.id]) !== JSON.stringify(wanted[s.id]);
    states[s.id] = {
      loading: r.isPending,
      stale: r.isPlaceholderData || outdated,
      error: r.isError,
      errorStatus: errorStatusOf(r.error),
      records: r.data?.records ?? PENDING.records,
      total: r.data && !r.data.analysis.truncated ? r.data.records.length : null,
      analysis: r.data?.analysis,
      hasGeometry: true,
    };
  });
  return states;
}
