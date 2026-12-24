// SPDX-License-Identifier: Apache-2.0
// Refonte UI (T15, 2026-12-24) : les couleurs du thème d'app portent les noms sémantiques du
// contrat (--gs-primary, --gs-text, --gs-border…, utilitaires bg-primary, text-text…). Les
// --gs-color-* ne sont plus que des alias dépréciés du contrat SDK v1, émis pour les extensions
// tierces : aucun code du shell ne doit les relire. Seuls l'émetteur et la liste du contrat
// les nomment.
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { expect, test } from "vitest";

const ALLOWED = new Set([
  "src/builder/theme.ts", // émission des alias (themeToCssVars)
  "src/builder/sandbox/protocol.ts", // contrat public SANDBOX_CSS_VARS
]);

function walk(dir: string, out: string[] = []): string[] {
  for (const e of readdirSync(dir)) {
    const f = join(dir, e);
    if (statSync(f).isDirectory()) walk(f, out);
    else if (/\.(tsx?|css)$/.test(f) && !/\.test\.tsx?$/.test(f) && !f.endsWith(".d.ts"))
      out.push(f.replaceAll("\\", "/"));
  }
  return out;
}

test("aucune lecture de --gs-color-* dans le shell : noms sémantiques seulement (T15)", () => {
  const offenders = walk("src").filter(
    (f) => !ALLOWED.has(f) && /--gs-color-/.test(readFileSync(f, "utf8")),
  );
  expect(offenders).toEqual([]);
});

test("chaque dispense nomme encore réellement --gs-color-* (pas de dispense morte)", () => {
  expect([...ALLOWED].filter((f) => !/--gs-color-/.test(readFileSync(f, "utf8")))).toEqual([]);
});
