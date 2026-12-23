// SPDX-License-Identifier: Apache-2.0
import type { DatasetDimension, DatasetMetric } from "../api/types";

const term = (m: DatasetMetric) => ({
  field: m.field ?? undefined,
  agg: m.agg,
  p: m.p ?? undefined,
});

// REV-119 : remplace chaque mesure `{ metric: nom }` d'une requête `statistics`
// par la définition (field/agg/p) de la métrique nommée du dataset. Le libellé de
// ligne est la CLÉ de la métrique (stable), sauf libellé explicite — même règle que
// core `resolve_metrics`. Métrique inconnue : erreur, jamais un `count` silencieux.
// DATA-13 : une métrique `ratio` devient une mesure { agg: "ratio", numerator, denominator }.
export function resolveMetricMeasures(
  query: Record<string, unknown>,
  metrics: Record<string, DatasetMetric> | undefined,
): Record<string, unknown> {
  const measures = query.measures;
  if (!Array.isArray(measures) || !measures.some((m) => m && m.metric)) return query;
  return {
    ...query,
    measures: measures.map((m) => {
      if (!m?.metric) return m;
      const named = metrics?.[m.metric as string];
      if (!named) throw new Error(`unknown metric '${String(m.metric)}'`);
      const label = m.label || m.metric;
      if (named.agg === "ratio") {
        const num = metrics?.[named.numerator ?? ""];
        const den = metrics?.[named.denominator ?? ""];
        if (!num || !den) throw new Error(`invalid ratio metric '${String(m.metric)}'`);
        return { agg: "ratio", numerator: term(num), denominator: term(den), label };
      }
      return { ...term(named), label };
    }),
  };
}

// DATA-13 : `dimensions` (clés du dataset) -> groupBy (+ bucket), même règle que core
// `resolve_dimensions`. Dimension inconnue ou combinée à un groupBy : erreur.
export function resolveDimensions(
  query: Record<string, unknown>,
  dimensions: Record<string, DatasetDimension> | undefined,
): Record<string, unknown> {
  const keys = query.dimensions;
  if (!Array.isArray(keys)) return query;
  if (query.groupBy) throw new Error("dimensions cannot combine with groupBy");
  const named = keys.map((k) => {
    const dim = dimensions?.[String(k)];
    if (!dim) throw new Error(`unknown dimension '${String(k)}'`);
    return dim;
  });
  const buckets = [...new Set(named.map((d) => d.bucket).filter(Boolean))];
  if (buckets.length > 1) throw new Error("dimensions with different buckets");
  const { dimensions: _drop, ...rest } = query;
  const fields = named.map((d) => d.field);
  return {
    ...rest,
    groupBy: fields.length === 1 ? fields[0] : fields.length ? fields : undefined,
    bucket: query.bucket ?? buckets[0] ?? undefined,
  };
}

// Métriques nommées puis dimensions du dataset (jumelle de core `apply_dataset`, hors filtre).
export function resolveDatasetQuery(
  query: Record<string, unknown>,
  dataset:
    | { metrics?: Record<string, DatasetMetric>; dimensions?: Record<string, DatasetDimension> }
    | null
    | undefined,
): Record<string, unknown> {
  return resolveDimensions(resolveMetricMeasures(query, dataset?.metrics), dataset?.dimensions);
}

// DATA-13 : filtre de présentation du dataset, prioritaire sur celui de la source (même règle que le cœur).
export function applyDatasetFilters(
  query: Record<string, unknown>,
  filters: Record<string, string> | undefined,
): Record<string, unknown> {
  return filters && Object.keys(filters).length > 0 ? { ...query, ...filters } : query;
}
