// SPDX-License-Identifier: Apache-2.0
// SHELL-16 : aucun fichier source du shell ne dépasse 600 lignes, hors baseline ; une entrée
// de la baseline ne peut que baisser (ou disparaître).
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { expect, test } from "vitest";

const LIMIT = 600;
// Q07 : un fichier de test au-delà de ce seuil se scinde par thème.
const TEST_LIMIT = 1600;

function walk(dir: string, tests = false, out: string[] = []): string[] {
  for (const e of readdirSync(dir)) {
    const f = join(dir, e);
    if (statSync(f).isDirectory()) {
      if (!f.endsWith("generated")) walk(f, tests, out);
    } else if (/\.tsx?$/.test(f) && /\.test\.tsx?$/.test(f) === tests)
      out.push(f.replaceAll("\\", "/"));
  }
  return out;
}

function large(): Record<string, number> {
  const out: Record<string, number> = {};
  for (const f of walk("src")) {
    const n = readFileSync(f, "utf8").split("\n").length;
    if (n > LIMIT) out[f] = n;
  }
  return out;
}

const BASELINE: Record<string, number> = JSON.parse(
  readFileSync("src/test/largeFileBaseline.json", "utf8"),
);

test("aucun fichier ne franchit 600 lignes ni ne grossit au-delà de sa baseline", () => {
  const grown = Object.entries(large()).filter(([f, n]) => n > (BASELINE[f] ?? LIMIT));
  expect(grown).toEqual([]);
});

test("la baseline suit les découpes (elle ne peut que baisser)", () => {
  const now = large();
  const stale = Object.entries(BASELINE).filter(([f, n]) => (now[f] ?? 0) < n);
  expect(stale).toEqual([]);
});

test("aucun fichier de test ne dépasse le seuil (Q07 : scinder par thème)", () => {
  const big = walk("src", true)
    .map((f) => [f, readFileSync(f, "utf8").split("\n").length] as const)
    .filter(([, n]) => n > TEST_LIMIT);
  expect(big).toEqual([]);
});
