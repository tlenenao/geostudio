// SPDX-License-Identifier: Apache-2.0
// UX-19/20, porte V13 : chaque persona de la promesse 1.0 a une phrase de promesse et au moins
// un parcours réel joué chaque nuit (nightly.txt, v0.4-E). Appelé par `npm run lint`.
import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

export const PERSONAS = [
  "decideur",
  "analyste-sig",
  "data-engineer",
  "admin-systeme",
  "dev-tiers",
  "auditeur-securite",
];

export function personaViolations({ personas, nightly, exists }) {
  const out = [];
  const listed = new Set(nightly);
  for (const p of PERSONAS) {
    const entry = personas[p];
    if (!entry) {
      out.push(`persona ${p} absent de personas.json`);
      continue;
    }
    if (!entry.promise?.trim()) out.push(`persona ${p} : promesse vide`);
    for (const j of entry.journeys ?? [])
      if (!exists(j)) out.push(`persona ${p} : ${j} introuvable`);
    if (!(entry.journeys ?? []).some((j) => listed.has(j))) {
      out.push(`persona ${p} : aucun parcours dans nightly.txt (porte V13)`);
    }
  }
  return out;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  // Chemins relatifs à shell/, comme nightly.txt (« Chemins relatifs à shell/ », en-tête du fichier).
  const shellDir = join(dirname(fileURLToPath(import.meta.url)), "..");
  const journeysDir = join(shellDir, "e2e", "journeys");
  const personas = JSON.parse(readFileSync(join(journeysDir, "personas.json"), "utf-8"));
  const nightly = readFileSync(join(journeysDir, "nightly.txt"), "utf-8")
    .split("\n")
    .map((l) => l.trim())
    .filter((l) => l && !l.startsWith("#"));
  const errors = personaViolations({
    personas,
    nightly,
    exists: (j) => existsSync(join(shellDir, j)),
  });
  for (const e of errors) console.error(e);
  process.exit(errors.length ? 1 : 0);
}
