// SPDX-License-Identifier: Apache-2.0
// K02 : opérateurs de séries temporelles du widget graphique (rééchantillonnage, fenêtre
// glissante, anomalies par z-score). Purs, appliqués aux buckets déjà agrégés par le cœur
// (au plus MAX_GROUPS lignes) : pas de deuxième moteur d'agrégation.
import type { BucketGranularity } from "./comparisonWindow";

export type SeriesAgg = "sum" | "mean" | "min" | "max" | "last";
export type Point = { t: string; v: number | null };

// ponytail: plafond de trous comblés, aligné sur MAX_GROUPS du cœur ; au-delà, pas de comblement.
const MAX_FILLED = 10_000;

// Le cœur rend un bucket en heure murale du fuseau d'affichage, sans décalage : on le lit en
// UTC pour que les calculs de calendrier ne dépendent jamais du fuseau du navigateur.
function parse(t: string): Date | null {
  let s = t.trim().replace(" ", "T");
  if (/T\d{2}:\d{2}(:\d{2}(\.\d+)?)?$/.test(s)) s += "Z";
  const d = new Date(s);
  return Number.isNaN(d.getTime()) ? null : d;
}

function floor(d: Date, grain: BucketGranularity): Date {
  const y = d.getUTCFullYear();
  const m = d.getUTCMonth();
  const day = d.getUTCDate();
  switch (grain) {
    case "hour":
      return new Date(Date.UTC(y, m, day, d.getUTCHours()));
    case "day":
      return new Date(Date.UTC(y, m, day));
    case "week": // semaine ISO, lundi (comme DATE_TRUNC('week') de DuckDB)
      return new Date(Date.UTC(y, m, day - ((d.getUTCDay() + 6) % 7)));
    case "month":
      return new Date(Date.UTC(y, m, 1));
    case "quarter":
      return new Date(Date.UTC(y, m - (m % 3), 1));
    case "year":
      return new Date(Date.UTC(y, 0, 1));
  }
}

function step(d: Date, grain: BucketGranularity): Date {
  const n = new Date(d);
  if (grain === "hour") n.setUTCHours(n.getUTCHours() + 1);
  else if (grain === "day") n.setUTCDate(n.getUTCDate() + 1);
  else if (grain === "week") n.setUTCDate(n.getUTCDate() + 7);
  else n.setUTCMonth(n.getUTCMonth() + (grain === "month" ? 1 : grain === "quarter" ? 3 : 12));
  return n;
}

function label(d: Date, grain: BucketGranularity): string {
  const iso = d.toISOString();
  return grain === "hour" ? iso.slice(0, 13) + ":00" : iso.slice(0, 10);
}

export function truncate(t: string, grain: BucketGranularity): string | null {
  const d = parse(t);
  return d ? label(floor(d, grain), grain) : null;
}

function reduce(values: number[], agg: SeriesAgg): number | null {
  if (values.length === 0) return agg === "sum" ? 0 : null;
  switch (agg) {
    case "sum":
      return values.reduce((a, b) => a + b, 0);
    case "mean":
      return values.reduce((a, b) => a + b, 0) / values.length;
    case "min":
      return Math.min(...values);
    case "max":
      return Math.max(...values);
    case "last":
      return values[values.length - 1];
  }
}

// Regroupe les points au grain demandé puis comble chaque bucket manquant entre le premier et
// le dernier (somme -> 0, autres agrégats -> null : un trou n'est jamais une mesure nulle).
export function resample(points: Point[], grain: BucketGranularity, agg: SeriesAgg): Point[] {
  const groups = new Map<number, number[]>();
  for (const p of points) {
    const d = parse(p.t);
    if (!d) continue;
    const key = floor(d, grain).getTime();
    const bucket = groups.get(key) ?? [];
    if (p.v !== null && Number.isFinite(p.v)) bucket.push(p.v);
    groups.set(key, bucket);
  }
  const keys = [...groups.keys()].sort((a, b) => a - b);
  if (keys.length === 0) return [];
  const out: Point[] = [];
  const last = keys[keys.length - 1];
  for (let d = new Date(keys[0]); d.getTime() <= last; d = step(d, grain)) {
    if (out.length >= MAX_FILLED) {
      return keys.map((k) => ({ t: label(new Date(k), grain), v: reduce(groups.get(k)!, agg) }));
    }
    out.push({ t: label(d, grain), v: reduce(groups.get(d.getTime()) ?? [], agg) });
  }
  return out;
}

// Fenêtre glissante arrière de `size` points ; null tant que la fenêtre est incomplète, les
// trous (null) ne comptent pas comme des valeurs.
export function rolling(
  values: (number | null)[],
  size: number,
  agg: Exclude<SeriesAgg, "last">,
): (number | null)[] {
  return values.map((_, i) => {
    if (i < size - 1) return null;
    const win = values.slice(i - size + 1, i + 1).filter((v): v is number => v !== null);
    return win.length === 0 ? null : reduce(win, agg);
  });
}

// Anomalie simple : |z| >= seuil, z calculé sur toute la série (écart-type de population) ;
// série constante : z = 0/0 = NaN, jamais une anomalie.
export function zScoreAnomalies(values: (number | null)[], threshold: number): number[] {
  const xs = values.filter((v): v is number => v !== null);
  if (xs.length < 2 || !(threshold > 0)) return [];
  const mean = xs.reduce((a, b) => a + b, 0) / xs.length;
  const sd = Math.sqrt(xs.reduce((a, b) => a + (b - mean) ** 2, 0) / xs.length);
  return values.flatMap((v, i) => (v !== null && Math.abs(v - mean) / sd >= threshold ? [i] : []));
}
