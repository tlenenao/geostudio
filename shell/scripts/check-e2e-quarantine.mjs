#!/usr/bin/env node
// SPDX-License-Identifier: Apache-2.0
//
// QDC-07/SHELL-11 : l'E2E tourne à `retries: 0` ; un test instable n'est jamais
// « réessayé jusqu'au vert » mais mis en quarantaine NOMINATIVE et DATÉE dans
// e2e/quarantine.json (exclu des runs par grepInvert, cf. e2e/quarantine.ts).
// Ce garde échoue si une entrée est incomplète, orpheline (titre introuvable) ou
// plus vieille que MAX_QUARANTINE_DAYS : la quarantaine est un sursis, pas un oubli.
import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

export const MAX_QUARANTINE_DAYS = 14;
const REQUIRED = ["file", "title", "owner", "since", "ticket", "reason"];

export function quarantineViolations(entries, { today, fileText }) {
  const out = [];
  for (const e of entries) {
    const id = `${e.file ?? "?"} › ${e.title ?? "?"}`;
    const missing = REQUIRED.filter((k) => typeof e[k] !== "string" || !e[k].trim());
    if (missing.length) {
      out.push(`${id} : champ(s) manquant(s) ${missing.join(", ")}`);
      continue;
    }
    // Aller-retour ISO : rejette 2026-13-45 (NaN) comme 2026-02-30 (glisserait au 2 mars).
    const parsed = Date.parse(e.since);
    if (Number.isNaN(parsed) || new Date(parsed).toISOString().slice(0, 10) !== e.since) {
      out.push(`${id} : since invalide (${e.since})`);
      continue;
    }
    const age = Math.round((Date.parse(today) - parsed) / 86_400_000);
    if (age < 0) {
      out.push(`${id} : since dans le futur (${e.since}) — la quarantaine n'expirerait jamais`);
      continue;
    }
    if (age > MAX_QUARANTINE_DAYS) {
      out.push(
        `${id} : en quarantaine depuis ${age} j (> ${MAX_QUARANTINE_DAYS}) — corriger ou supprimer le test (${e.ticket}, ${e.owner})`,
      );
    }
    const text = fileText(e.file);
    if (text === null) out.push(`${id} : fichier introuvable`);
    else if (!text.includes(e.title)) out.push(`${id} : titre introuvable dans le fichier`);
  }
  return out;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const { entries } = JSON.parse(readFileSync("e2e/quarantine.json", "utf8"));
  const today = new Date().toISOString().slice(0, 10);
  const violations = quarantineViolations(entries, {
    today,
    fileText: (f) => (existsSync(f) ? readFileSync(f, "utf8") : null),
  });
  if (violations.length) {
    console.error(violations.join("\n"));
    process.exit(1);
  }
  console.log(
    `quarantaine E2E : ${entries.length} entrée(s), toutes de moins de ${MAX_QUARANTINE_DAYS} j`,
  );
}
