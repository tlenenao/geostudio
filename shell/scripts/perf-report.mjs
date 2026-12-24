#!/usr/bin/env node
// SPDX-License-Identifier: Apache-2.0
// #275b / V9 : publie les mesures brutes de performance des parcours (annotations « mesure » et
// « conditions » posées par e2e/journeys/t03) depuis les rapports JSON de Playwright, en
// markdown pour le résumé du job nocturne. Un rapport illisible est signalé, jamais bloquant :
// la porte, ce sont les assertions des specs elles-mêmes.
// Q15 : avec --baseline, compare en plus les annotations « perf » (clé=valeur, ms) à la référence
// committée et sort en erreur sur toute régression > 10 % (fermé par défaut : référence, mesure
// ou clé manquante = échec). --write-baseline écrit les mesures du run comme nouvelle référence.
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

export function perfRows(report) {
  const rows = [];
  const walk = (suite, path) => {
    const here = suite.title && !/\.spec\.ts$/.test(suite.title) ? [...path, suite.title] : path;
    for (const spec of suite.specs ?? [])
      for (const t of spec.tests ?? []) {
        const of = (type) =>
          (t.annotations ?? []).filter((a) => a.type === type).map((a) => a.description);
        const measures = of("mesure");
        if (!measures.length) continue;
        rows.push({
          title: [...here, spec.title].join(" › "),
          status: t.results?.at(-1)?.status ?? "unknown",
          measures,
          conditions: of("conditions"),
        });
      }
    for (const s of suite.suites ?? []) walk(s, here);
  };
  for (const s of report.suites ?? []) walk(s, []);
  return rows;
}

export function perfMetrics(report) {
  const out = {};
  const walk = (suite) => {
    for (const spec of suite.specs ?? [])
      for (const t of spec.tests ?? [])
        for (const a of t.annotations ?? []) {
          if (a.type !== "perf") continue;
          const m = /^([^=]+)=(\d+(?:\.\d+)?)$/.exec(a.description ?? "");
          if (!m) throw new Error(`annotation perf malformée : ${a.description}`);
          out[m[1]] = Number(m[2]);
        }
    for (const s of suite.suites ?? []) walk(s);
  };
  for (const s of report.suites ?? []) walk(s);
  return out;
}

export const TOLERANCE = 0.1;
// ponytail: plancher de bruit absolu par famille (ms) ; Event Timing ne rapporte rien sous 16 ms,
// 5 chargements LCP à froid bougent de quelques dizaines de ms. Bouton de calibrage du runner.
export const NOISE_FLOOR_MS = { lcp: 50, inp: 16 };

export function regressions(metrics, baseline, tolerance = TOLERANCE) {
  const ref = baseline.metrics ?? {};
  const problems = [];
  for (const [key, base] of Object.entries(ref)) {
    const v = metrics[key];
    if (v === undefined) {
      problems.push(`${key} : mesure absente (référence ${base} ms)`);
      continue;
    }
    const floor = NOISE_FLOOR_MS[key.split(":")[0]] ?? 0;
    if (v > base * (1 + tolerance) && v - base > floor)
      problems.push(
        `${key} : ${v} ms > référence ${base} ms + ${tolerance * 100} % (${Math.round(((v - base) / Math.max(base, 1)) * 100)} %)`,
      );
  }
  for (const key of Object.keys(metrics))
    if (!(key in ref)) problems.push(`${key} : métrique sans référence (${metrics[key]} ms)`);
  return problems;
}

const cell = (s) => s.replaceAll("|", "\\|");

export function toMarkdown(rows) {
  if (!rows.length) return "## Mesures de performance (V9)\n\nAucune mesure dans les rapports.\n";
  const lines = rows.map(
    (r) =>
      `| ${r.status} | ${cell(r.title)} | ${r.measures.map(cell).join("<br>")} | ${r.conditions.map(cell).join("<br>")} |`,
  );
  return [
    "## Mesures de performance (V9)",
    "",
    "| statut | parcours | mesures brutes | conditions |",
    "| --- | --- | --- | --- |",
    ...lines,
    "",
  ].join("\n");
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const args = process.argv.slice(2);
  const opt = (name) => {
    const i = args.indexOf(name);
    return i < 0 ? null : args.splice(i, 2)[1];
  };
  const baselinePath = opt("--baseline");
  const writePath = opt("--write-baseline");
  const rows = [];
  const metrics = {};
  let unreadable = false;
  for (const f of args) {
    try {
      const report = JSON.parse(readFileSync(f, "utf-8"));
      rows.push(...perfRows(report));
      Object.assign(metrics, perfMetrics(report));
    } catch (e) {
      unreadable = true;
      console.error(`rapport illisible ${f} : ${e.message}`);
    }
  }
  process.stdout.write(toMarkdown(rows));
  const proposed =
    JSON.stringify({ measured_at: new Date().toISOString().slice(0, 10), metrics }, null, 2) + "\n";
  if (writePath) writeFileSync(writePath, proposed);
  if (baselinePath) {
    let problems;
    if (!existsSync(baselinePath))
      problems = [
        `référence absente (${baselinePath}) : la comparaison n'est pas armée, ce run ne prouve rien. ` +
          `Lancer le workflow « Perf baseline » (workflow_dispatch), télécharger l'artefact ` +
          `perf-baseline et le committer à ${baselinePath}. ` +
          `Ne jamais y coller la mesure d'un poste de dev ni celle de ce run (proposition : perf-baseline.proposed.json).`,
      ];
    else problems = regressions(metrics, JSON.parse(readFileSync(baselinePath, "utf-8")));
    if (unreadable) problems.push("rapport illisible : régression non vérifiable");
    process.stdout.write(
      [
        "",
        "## Régression contre la référence (Q15)",
        "",
        ...(problems.length ? problems.map((p) => `- ${p}`) : ["Aucune régression > 10 %."]),
        "",
      ].join("\n"),
    );
    if (problems.length) process.exitCode = 1;
  }
}
