#!/usr/bin/env node
// SPDX-License-Identifier: Apache-2.0
//
// SHELL-11 : une attente fixe (`waitForTimeout`) masque une course au lieu de la
// résoudre. Budget décroissant lot après lot (couloir ETL v0.4) jusqu'à <= 20 ; chaque
// attente restante doit être une fenêtre d'observation VOULUE, déclarée par
// `// e2e-wait-ok: <raison>` (même ligne ou ligne précédente). Parcours manuel
// readdirSync (même patron que check-raw-colors.mjs).
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

export const MAX_WAITS = 58;
export const REQUIRE_REASON = false;
const PRAGMA = "// e2e-wait-ok:";

export function findWaits(source, file) {
  const lines = source.split("\n");
  const out = [];
  lines.forEach((text, i) => {
    if (!text.includes("waitForTimeout(")) return;
    const reasoned = text.includes(PRAGMA) || (i > 0 && lines[i - 1].trim().startsWith(PRAGMA));
    out.push({ file, line: i + 1, reasoned });
  });
  return out;
}

export function waitViolations(waits, { max, requireReason }) {
  const out = [];
  if (waits.length > max)
    out.push(
      `${waits.length} waitForTimeout (budget ${max}) : remplacer par une attente sur signal`,
    );
  if (requireReason) {
    for (const w of waits) {
      if (!w.reasoned) out.push(`${w.file}:${w.line} : waitForTimeout sans \`${PRAGMA} <raison>\``);
    }
  }
  return out;
}

function walk(dir, out = []) {
  for (const entry of readdirSync(dir)) {
    const full = join(dir, entry);
    if (statSync(full).isDirectory()) walk(full, out);
    else if (full.endsWith(".ts")) out.push(full);
  }
  return out;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const waits = walk("e2e").flatMap((f) => findWaits(readFileSync(f, "utf8"), f));
  if (process.argv.includes("--count")) {
    console.log(waits.length);
    process.exit(0);
  }
  const violations = waitViolations(waits, { max: MAX_WAITS, requireReason: REQUIRE_REASON });
  if (violations.length) {
    console.error(violations.join("\n"));
    process.exit(1);
  }
  console.log(`waitForTimeout E2E : ${waits.length} (budget ${MAX_WAITS})`);
}
