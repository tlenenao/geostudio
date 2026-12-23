// SPDX-License-Identifier: Apache-2.0
// R05 : grepInvert nominatif, seul le test nommé, dans le fichier nommé, est exclu.
// Chaîne de grep Playwright 1.62 : « <racine> <projet> <fichier relatif au testDir> <describe…> <titre> <tags…> ».
import { expect, test } from "vitest";
import { quarantineGrepInvert } from "../e2e/quarantine.ts";

const q = [
  {
    file: "e2e/journeys/j01/a.spec.ts",
    title: "un test (instable)",
    owner: "tanguy",
    since: "2026-12-01",
    ticket: "REV-999",
    reason: "course",
  },
];

test("n'exclut que le titre exact du fichier nommé, relatif au testDir de la config", () => {
  const e2e = quarantineGrepInvert("e2e", q);
  const journeys = quarantineGrepInvert("e2e/journeys", q);
  expect(e2e?.test(" chromium journeys/j01/a.spec.ts groupe un test (instable)")).toBe(true);
  expect(journeys?.test(" journeys j01/a.spec.ts un test (instable) @lent")).toBe(true);
  expect(e2e?.test(" chromium b.spec.ts un test (instable)")).toBe(false);
  expect(e2e?.test(" chromium x/journeys/j01/a.spec.ts un test (instable)")).toBe(false);
  expect(e2e?.test(" chromium journeys/j01/a.spec.ts un test (instable) bis")).toBe(false);
  expect(quarantineGrepInvert("e2e-oidc", q)).toBeUndefined();
  expect(quarantineGrepInvert("e2e", [])).toBeUndefined();
});
