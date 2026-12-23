// SPDX-License-Identifier: Apache-2.0
// QDC-06 : une réponse mockée passe par fulfillTyped (vérifiée contre l'OpenAPI). Cliquet :
// les `.fulfill(`/`fulfillRaw(` non typés restants ne peuvent que baisser ; mocks.ts n'en a plus.
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { expect, test } from "vitest";

function walk(dir: string, out: string[] = []): string[] {
  for (const e of readdirSync(dir)) {
    const f = join(dir, e);
    if (statSync(f).isDirectory()) walk(f, out);
    else if (f.endsWith(".ts")) out.push(f.replaceAll("\\", "/"));
  }
  return out;
}

// `.fulfill(` (route.fulfill, r.fulfill, …) et `fulfillRaw(` : les deux contournent la vérification
// OpenAPI de fulfillTyped.
const UNTYPED = /\.fulfill\(|\bfulfillRaw\(/g;

const HORS_CONTRAT = /\/\/ hors-contrat-openapi : \S.{9,}/;

function counts(pattern: RegExp = UNTYPED): Record<string, number> {
  const out: Record<string, number> = {};
  for (const f of walk("e2e")) {
    if (f === "e2e/typedRoute.ts") continue;
    // Fond de carte local : style, tuiles PNG et glyphes d'hôtes tiers, aucun contrat OpenAPI du cœur.
    if (f === "e2e/fixtures/mapStyle.ts") continue;
    // Exemption ligne à ligne, justifiée sur place : réponse sans contrat OpenAPI du cœur (code tiers
    // servi à une sandbox, filet 404 des routes non mockées), marqueur sur la ligne ou celle d'avant ;
    // raison obligatoire après les deux-points.
    const lines = readFileSync(f, "utf8").split("\n");
    const n = lines
      .filter((line, i) => !HORS_CONTRAT.test(line) && !HORS_CONTRAT.test(lines[i - 1] ?? ""))
      .reduce((acc, line) => acc + (line.match(pattern) ?? []).length, 0);
    if (n > 0) out[f] = n;
  }
  return out;
}

const BASELINE: Record<string, number> = JSON.parse(
  readFileSync("src/test/e2eUntypedFulfillBaseline.json", "utf8"),
);

test("mocks.ts ne contient plus aucune réponse non typée", () => {
  expect(counts(/\.fulfill\(/g)["e2e/mocks.ts"] ?? 0).toBe(0);
});

test("aucune réponse E2E non typée nouvelle", () => {
  expect(Object.entries(counts()).filter(([f, n]) => n > (BASELINE[f] ?? 0))).toEqual([]);
});

test("la baseline suit les migrations (elle ne peut que baisser)", () => {
  const now = counts();
  expect(Object.entries(BASELINE).filter(([f, n]) => (now[f] ?? 0) < n)).toEqual([]);
});
