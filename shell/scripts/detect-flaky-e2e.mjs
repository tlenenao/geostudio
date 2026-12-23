#!/usr/bin/env node
// SPDX-License-Identifier: Apache-2.0
//
// T05 (V10) : détection des tests E2E instables. La nocturne `e2e-flaky.yml` rejoue la suite
// mock en `--repeat-each` (reporter JSON) ; un test qui passe ET échoue sur les répétitions est
// instable. Ce script n'édite jamais e2e/quarantine.json : il PROPOSE les entrées, `owner` et
// `ticket` vides, que check-e2e-quarantine.mjs refuse tant qu'un humain ne les a pas remplis.
// Un rouge constant n'est pas proposé : c'est un vrai défaut, la CI le voit déjà.
// Usage : node scripts/detect-flaky-e2e.mjs <rapport.json> ; sort en 1 s'il y a des propositions.
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const FAILED = new Set(["failed", "timedOut", "interrupted"]);

function* specs(suites) {
  for (const s of suites ?? []) {
    yield* s.specs ?? [];
    yield* specs(s.suites);
  }
}

export function flakyProposals(report, { today, quarantined }) {
  const seen = new Set(quarantined.map((q) => `${q.file}\0${q.title}`));
  // Compté par projet : un même spec tourne sous plusieurs projets (touch-map.spec.ts sous
  // mobile-touch ET tablet-touch) et le rapport les fusionne ; vert ici + rouge là n'est pas instable.
  const runs = new Map();
  for (const spec of specs(report.suites))
    for (const t of spec.tests) {
      const key = `e2e/${spec.file}\0${spec.title}\0${t.projectName ?? ""}`;
      const r = runs.get(key) ?? { file: `e2e/${spec.file}`, title: spec.title, ok: 0, ko: 0 };
      for (const res of t.results) {
        if (res.status === "passed") r.ok++;
        else if (FAILED.has(res.status)) r.ko++;
      }
      runs.set(key, r);
    }
  // Une proposition par fichier+titre (clé de quarantaine), cumulée sur les projets instables.
  const flaky = new Map();
  for (const r of runs.values()) {
    const key = `${r.file}\0${r.title}`;
    if (!r.ok || !r.ko || seen.has(key)) continue;
    const f = flaky.get(key) ?? { file: r.file, title: r.title, ok: 0, ko: 0 };
    f.ok += r.ok;
    f.ko += r.ko;
    flaky.set(key, f);
  }
  return [...flaky.values()].map((r) => ({
    file: r.file,
    title: r.title,
    owner: "",
    since: today,
    ticket: "",
    reason: `instable au rejeu nocturne : ${r.ko} échec(s) sur ${r.ok + r.ko}`,
  }));
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const report = JSON.parse(readFileSync(process.argv[2], "utf8"));
  const { entries } = JSON.parse(readFileSync("e2e/quarantine.json", "utf8"));
  const today = new Date().toISOString().slice(0, 10);
  const proposals = flakyProposals(report, { today, quarantined: entries });
  if (!proposals.length) {
    console.log("rejeu E2E : aucun test instable");
  } else {
    console.log(
      `rejeu E2E : ${proposals.length} test(s) instable(s). Quarantaine proposée (à compléter ` +
        "owner/ticket, puis ajouter à e2e/quarantine.json) :",
    );
    console.log(JSON.stringify(proposals, null, 2));
    process.exit(1);
  }
}
