#!/usr/bin/env node
// SPDX-License-Identifier: Apache-2.0
// T2.1 : référence LCP/INP = médiane, par clé, de N rejeux (un dossier de rapports Playwright
// chacun). Fermé par défaut : moins de 3 rejeux, rapport illisible ou clé absente d'un rejeu = erreur.
// Usage : perf-baseline.mjs --out perf-baseline.json <dossier-run1> <dossier-run2> <dossier-run3>
import { readdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { perfMetrics } from "./perf-report.mjs";

export const MIN_RUNS = 3;

export function median(values) {
  const s = [...values].sort((a, b) => a - b);
  const m = s.length >> 1;
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
}

export function medianMetrics(runs) {
  if (runs.length < MIN_RUNS) throw new Error(`${runs.length} rejeu(x) : ${MIN_RUNS} minimum`);
  const keys = new Set(runs.flatMap((r) => Object.keys(r)));
  if (!keys.size) throw new Error("aucune métrique perf dans les rejeux");
  const out = {};
  for (const k of [...keys].sort()) {
    const vals = runs.map((r) => r[k]);
    if (vals.some((v) => v === undefined)) throw new Error(`${k} : mesure absente d'un rejeu`);
    out[k] = Math.round(median(vals));
  }
  return out;
}

export function readRun(dir) {
  const files = readdirSync(dir).filter((f) => f.endsWith(".json"));
  const metrics = {};
  for (const f of files)
    Object.assign(metrics, perfMetrics(JSON.parse(readFileSync(join(dir, f), "utf-8"))));
  return metrics;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const args = process.argv.slice(2);
  const i = args.indexOf("--out");
  const out = i < 0 ? null : args.splice(i, 2)[1];
  try {
    if (!out) throw new Error("--out requis");
    const metrics = medianMetrics(args.map(readRun));
    const doc = { measured_at: new Date().toISOString().slice(0, 10), runs: args.length, metrics };
    writeFileSync(out, JSON.stringify(doc, null, 2) + "\n");
    console.log(`référence écrite : ${out}\n${JSON.stringify(doc, null, 2)}`);
  } catch (e) {
    console.error(`perf-baseline : ${e.message}`);
    process.exitCode = 1;
  }
}
