// SPDX-License-Identifier: Apache-2.0
import { STAT_KEYS } from "../../api/domains/datasets";
import type { DataRecord, DataSource } from "../../api/types";

// AUD-002 (décision B) / DATA-06 : agrégats qu'une source `features` peut demander au
// cœur pour obtenir la valeur EXACTE sur toutes les lignes filtrées, au lieu de la page.
export const EXACT_AGGS: ReadonlySet<string> = new Set(["sum", "avg", "min", "max"]);

// Clés OGC que POST /aggregate ne sait pas traduire : leur présence interdit la bascule
// (le résultat exact ne porterait pas le même filtre que la page). Recoupé avec
// RESERVED_QUERY_PARAMS (core/app/features/routes.py) et buildAggregateBody : sans cette
// liste, `datetime_field`/`geom_intersects` deviendraient des filtres attributaires, et
// `geomIntersects` (objet, ignoré par l'URL de la page) filtrerait l'agrégat seul.
const UNTRANSLATABLE = new Set([
  "filter",
  "filter-lang",
  "filter-crs",
  "datetime",
  "datetime_field",
  "crs",
  "bbox-crs",
  "geom_intersects",
  "geomIntersects",
]);
const STAT_PASSTHROUGH = new Set(["bbox", "agg", "field"]);
// Pagination/tri/format : sans effet sur un agrégat, retirés.
const PAGING = new Set(["limit", "offset", "sortby", "cursor", "f", "format"]);

export function exactStatisticsSource(
  source: DataSource | undefined,
  agg: string,
  field: string,
): DataSource | null {
  if (!source || source.type !== "features" || !EXACT_AGGS.has(agg) || !field) return null;
  const entries = Object.entries(source.query ?? {});
  if (entries.some(([k]) => UNTRANSLATABLE.has(k))) return null;
  // Revue T14 (I1) : toute clé « statistiques » résiduelle (groupBy, measures, bucket…)
  // structurerait l'agrégat (plusieurs lignes) ; seules bbox (filtre appliqué aussi à la
  // page, DATA-06) et agg/field (écrasées ci-dessous) sont compatibles.
  if (entries.some(([k]) => STAT_KEYS.has(k) && !STAT_PASSTHROUGH.has(k))) return null;
  const filters = Object.fromEntries(entries.filter(([k]) => !PAGING.has(k)));
  return {
    ...source,
    id: `${source.id}#exact`,
    type: "statistics",
    query: { ...filters, agg, field },
  };
}

export function pageAggregate(records: DataRecord[], agg: string, field: string): number | null {
  const values = records
    .map((r) => r.properties[field])
    .filter((v) => v !== null && v !== undefined && v !== "")
    .map(Number)
    .filter((n) => Number.isFinite(n));
  if (values.length === 0) return agg === "sum" ? 0 : null;
  if (agg === "sum") return values.reduce((a, b) => a + b, 0);
  if (agg === "avg") return values.reduce((a, b) => a + b, 0) / values.length;
  if (agg === "min") return Math.min(...values);
  if (agg === "max") return Math.max(...values);
  return null;
}
