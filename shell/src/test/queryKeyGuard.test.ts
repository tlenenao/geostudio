// SPDX-License-Identifier: Apache-2.0
// SHELL-15 : toute clé React Query passe par `qk` (src/api/queryKeys.ts). Cliquet : les
// littéraux restants (clés locales à un composant) ne peuvent que baisser.
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { expect, test } from "vitest";

function walk(dir: string, out: string[] = []): string[] {
  for (const e of readdirSync(dir)) {
    const f = join(dir, e);
    if (statSync(f).isDirectory()) walk(f, out);
    else if (/\.tsx?$/.test(f) && !/\.test\.tsx?$/.test(f)) out.push(f.replaceAll("\\", "/"));
  }
  return out;
}

// `queryKey: [` et les clés en position getQueryData/setQueryData (REV-581 : la garde ne les voyait pas).
const LITERAL = /queryKey: \[|(?:get|set)QueryData(?:<[^>()]*>)?\(\s*\[/g;

function counts(): Record<string, number> {
  const out: Record<string, number> = {};
  for (const f of walk("src")) {
    if (f === "src/api/queryKeys.ts") continue;
    const n = (readFileSync(f, "utf8").match(LITERAL) ?? []).length;
    if (n > 0) out[f] = n;
  }
  return out;
}

const BASELINE: Record<string, number> = JSON.parse(
  readFileSync("src/test/queryKeyBaseline.json", "utf8"),
);

test("aucune clé React Query littérale nouvelle : utiliser qk", () => {
  const grown = Object.entries(counts()).filter(([f, n]) => n > (BASELINE[f] ?? 0));
  expect(grown).toEqual([]);
});

test("la baseline suit les migrations (elle ne peut que baisser)", () => {
  const now = counts();
  const stale = Object.entries(BASELINE).filter(([f, n]) => (now[f] ?? 0) < n);
  expect(stale).toEqual([]);
});
