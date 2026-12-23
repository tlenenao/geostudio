#!/usr/bin/env node
// SPDX-License-Identifier: Apache-2.0
// #275b / V9 : publie les mesures brutes de performance des parcours (annotations « mesure » et
// « conditions » posées par e2e/journeys/t03) depuis les rapports JSON de Playwright, en
// markdown pour le résumé du job nocturne. Un rapport illisible est signalé, jamais bloquant :
// la porte, ce sont les assertions des specs elles-mêmes.
import { readFileSync } from "node:fs";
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
  const rows = [];
  for (const f of process.argv.slice(2)) {
    try {
      rows.push(...perfRows(JSON.parse(readFileSync(f, "utf-8"))));
    } catch (e) {
      console.error(`rapport illisible ${f} : ${e.message}`);
    }
  }
  process.stdout.write(toMarkdown(rows));
}
