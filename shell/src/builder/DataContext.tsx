// SPDX-License-Identifier: Apache-2.0
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { useQueries, useQueryClient } from "@tanstack/react-query";
import { useItemClient } from "../api/ItemClientProvider";
import type { DataRecord, DataSource, DataSourceState, DatasetConfig } from "../api/types";
import { useAnalyticsContext } from "./AnalyticsContext";
import { derivePatch } from "../lib/analyticsPatch";
import { applyDatasetFilters } from "../lib/datasetMetrics";
import { lastDataOf, refreshIntervalMs } from "./dataSourceQuery";
import { useAnalysisSources } from "./useAnalysisSources";
import { isSourceQuery, qk } from "../api/queryKeys";
import { keepStreaming } from "../api/sse";
import { errorStatusOf } from "./widgets/DataError";

type SetFilter = (sourceId: string, query: Record<string, unknown>) => void;

/** Identité d'une source : l'id seul n'est pas global (gabarits : même id, autre collection). */
const sourceIdentity = (s: DataSource) =>
  ["datasource", s.id, s.type, s.service, s.layer, s.datasetId ?? null] as const;

const EMPTY_RECORDS: DataRecord[] = [];

/** SHELL-06 : deux états de source équivalents gardent la même identité (memo des widgets).
 * Itère sur l'union des clés : un champ ajouté plus tard à DataSourceState est comparé d'office. */
export function sameDataSourceState(a: DataSourceState, b: DataSourceState): boolean {
  const keys = new Set([...Object.keys(a), ...Object.keys(b)]) as Set<keyof DataSourceState>;
  for (const k of keys) {
    if (k === "resolvedSource") {
      if (JSON.stringify(a[k]) !== JSON.stringify(b[k])) return false;
    } else if (!Object.is(a[k], b[k])) return false;
  }
  return true;
}

export const DatasetsContext = createContext<Record<string, DatasetConfig>>({});
const DataStatesContext = createContext<Record<string, DataSourceState>>({});
const SetFilterContext = createContext<SetFilter>(() => {});

export function DataProvider({
  sources,
  children,
}: {
  sources: DataSource[];
  children: ReactNode;
}) {
  const client = useItemClient();
  const queryClient = useQueryClient();
  const analyticsCtx = useAnalyticsContext();
  const [filters, setFilters] = useState<Record<string, Record<string, unknown>>>({});
  const setFilter = useCallback<SetFilter>((sourceId, query) => {
    setFilters((prev) => ({ ...prev, [sourceId]: query }));
  }, []);

  // Resolve DatasetConfig for every distinct datasetId referenced by `sources`
  // — same queryKey ("dataset", pk) as useDatasetConfig() elsewhere, so React
  // Query dedups the fetch, and getDatasetConfig() itself dedups further via
  // itemClient's internal resolveDataset cache.
  const datasetIds = [
    ...new Set(sources.map((s) => s.datasetId).filter((id): id is string => Boolean(id))),
  ];
  const datasetResults = useQueries({
    queries: datasetIds.map((id) => ({
      queryKey: qk.dataset(id),
      queryFn: () => client.getDatasetConfig(id),
    })),
  });
  const datasets: Record<string, DatasetConfig> = {};
  datasetIds.forEach((id, i) => {
    const data = datasetResults[i].data;
    if (data) datasets[id] = data;
  });

  // Resolve the primary-key column name for every distinct collection behind
  // those datasets, so table/map widgets can cross-filter by pk without
  // fetching a schema themselves (they only read ctx.data.pkColumn).
  // Une source `type: "features"` sans `datasetId` porte directement son
  // collectionId dans `layer` quand `service === "core"` (chantier 4.12,
  // DataSourcePanel.tsx : champ « Collection » en saisie libre, ou
  // previewConfig de DatasetPage.tsx pour /sites/{slug}, qui n'a pas de
  // dataset enregistré) — résolu ici au même titre qu'un dataset partagé,
  // pour que le widget carte connaisse pkColumn/collectionId dans les deux
  // cas sans requête supplémentaire.
  const directCollectionIds = sources
    .filter((s) => s.type === "features" && s.service === "core" && !s.datasetId && s.layer)
    .map((s) => s.layer);
  const collectionIds = [
    ...new Set([
      ...Object.values(datasets)
        .filter(
          (d): d is Extract<DatasetConfig, { source: "collection" }> => d.source === "collection",
        )
        .map((d) => d.collectionId),
      ...directCollectionIds,
    ]),
  ];
  const schemaResults = useQueries({
    queries: collectionIds.map((id) => ({
      queryKey: qk.collectionSchema(id),
      queryFn: () => client.getCollectionSchema(id),
    })),
  });
  const pkByCollection: Record<string, string> = {};
  const hasGeometryByCollection: Record<string, boolean> = {};
  collectionIds.forEach((id, i) => {
    const data = schemaResults[i].data;
    if (data) {
      pkByCollection[id] = data.pk;
      hasGeometryByCollection[id] = data.geometry != null;
    }
  });

  function mergedQueryFor(s: DataSource, includeOwn = false): DataSource {
    const contextPatch = derivePatch(s, analyticsCtx, datasets, includeOwn);
    return { ...s, query: { ...s.query, ...contextPatch, ...(filters[s.id] ?? {}) } };
  }

  const analysisStates = useAnalysisSources(sources, (input) => {
    const { query } = mergedQueryFor(input, true);
    if (!input.datasetId) return input.layer ? { collectionId: input.layer, query } : null;
    const dataset = datasets[input.datasetId];
    if (!dataset)
      return datasetResults[datasetIds.indexOf(input.datasetId)].isError ? null : undefined;
    if (dataset.source !== "collection") return null;
    return {
      collectionId: dataset.collectionId,
      query: applyDatasetFilters(query, dataset.filters),
    };
  });

  const plainSources = sources.filter((s) => s.type !== "analysis");
  const results = useQueries({
    queries: plainSources.map((s) => {
      const merged = mergedQueryFor(s);
      return {
        queryKey: [...sourceIdentity(s), merged.query],
        // SHELL-04 : un filtre/cross-filter change la clé ; les lignes précédentes restent
        // affichées pendant le rechargement (isLoading reste faux, aucun spinner).
        // useQueries crée un observateur neuf par clé : `keepPreviousData` n'a rien à reprendre,
        // on relit donc la dernière réponse en cache de cette source.
        placeholderData: () => lastDataOf(queryClient, sourceIdentity(s)),
        // AUD-131 (D7) : rafraîchissement planifié par source, sans flux. react-query le met en
        // pause onglet masqué (refetchIntervalInBackground = false par défaut) ; borné à 5 s.
        refetchInterval: refreshIntervalMs(s),
        queryFn: async () =>
          client.queryDataSourcePage
            ? client.queryDataSourcePage(merged)
            : { records: await client.queryDataSource(merged), total: null, lake: undefined },
      };
    }),
  });

  const prevStates = useRef<Record<string, DataSourceState>>({});
  const states: Record<string, DataSourceState> = {};
  const keep = (id: string, next: DataSourceState) => {
    const prev = prevStates.current[id];
    states[id] = prev && sameDataSourceState(prev, next) ? prev : next;
  };
  for (const [id, next] of Object.entries(analysisStates)) keep(id, next);
  plainSources.forEach((s, i) => {
    const r = results[i];
    const merged = mergedQueryFor(s);
    const dataset = s.datasetId ? datasets[s.datasetId] : undefined;
    const directId =
      s.type === "features" && s.service === "core" && !s.datasetId && s.layer
        ? s.layer
        : undefined;
    const resolvedCollectionId =
      dataset && dataset.source === "collection" ? dataset.collectionId : directId;
    const hasGeometry = dataset
      ? dataset.source === "arcgis"
        ? true
        : (hasGeometryByCollection[dataset.collectionId] ?? false)
      : false;
    const next: DataSourceState = {
      loading: r.isLoading,
      stale: r.isPlaceholderData,
      error: r.isError,
      errorStatus: errorStatusOf(r.error),
      records: r.data?.records ?? EMPTY_RECORDS,
      total: r.data?.total ?? null,
      ...(r.data?.lake ? { lake: r.data.lake } : {}),
      layer: s.layer,
      // Dataset pas encore résolu : l'URL viserait une collection vide (404 pour la carte).
      url:
        s.type === "features" && (!s.datasetId || dataset) ? client.featuresUrl(merged) : undefined,
      datasetId: s.datasetId,
      pkColumn: resolvedCollectionId ? pkByCollection[resolvedCollectionId] : undefined,
      collectionId: resolvedCollectionId,
      resolvedSource: merged,
      hasGeometry,
    };
    keep(s.id, next);
  });
  useEffect(() => {
    prevStates.current = states;
  });
  useLiveSources(sources, states);

  return (
    <SetFilterContext.Provider value={setFilter}>
      <DatasetsContext.Provider value={datasets}>
        <DataStatesContext.Provider value={states}>{children}</DataStatesContext.Provider>
      </DatasetsContext.Provider>
    </SetFilterContext.Provider>
  );
}

/** Z07 / ADR 0026 : un seul flux SSE pour toutes les collections en direct de l'app ; une
 * version qui change relit les requêtes des sources de cette collection (droits et filtres
 * inchangés : le flux ne porte aucune donnée). La 1re version vue n'est qu'une synchronisation. */
function useLiveSources(sources: DataSource[], states: Record<string, DataSourceState>) {
  const client = useItemClient();
  const queryClient = useQueryClient();
  const pairs = JSON.stringify(
    sources.flatMap((s) => {
      // Une analyse suit la source qu'elle lit.
      const read = s.analysis ? sources.find((x) => x.id === s.analysis?.inputSourceId) : s;
      const collectionId = read?.live && states[read.id]?.collectionId;
      return collectionId ? [[s.id, collectionId, s.datasetId ?? null]] : [];
    }),
  );
  useEffect(() => {
    const live = JSON.parse(pairs) as [string, string, string | null][];
    if (!client.subscribeCollectionVersions || live.length === 0) return;
    const ids = [...new Set(live.map(([, c]) => c))].sort();
    const seen: Record<string, string | null> = {};
    const controller = new AbortController();
    void keepStreaming(
      (alive) =>
        client.subscribeCollectionVersions!(
          ids,
          (versions) => {
            alive();
            for (const [cid, version] of Object.entries(versions)) {
              const changed = cid in seen && seen[cid] !== version;
              seen[cid] = version;
              if (!changed) continue;
              // Clés dérivées : id de source, `<source>#exact`, id de dataset ou de collection.
              const ids = new Set<unknown>([cid]);
              for (const [s, c, d] of live) if (c === cid) ids.add(s).add(`${s}#exact`).add(d);
              void queryClient.invalidateQueries({
                predicate: (q) => isSourceQuery(q) && ids.has(q.queryKey[1]),
              });
            }
          },
          controller.signal,
        ),
      controller.signal,
    );
    return () => {
      controller.abort();
    };
  }, [client, queryClient, pairs]);
}

export function useDataStates(): Record<string, DataSourceState> {
  return useContext(DataStatesContext);
}

export function useDatasets(): Record<string, DatasetConfig> {
  return useContext(DatasetsContext);
}

export function useSetFilter(): SetFilter {
  return useContext(SetFilterContext);
}
