// SPDX-License-Identifier: Apache-2.0
import { test } from "node:test";
import assert from "node:assert/strict";
import { findWaits, waitViolations } from "./check-e2e-waits.mjs";

const src = [
  "await page.waitForTimeout(800);",
  "// e2e-wait-ok: fenêtre d'observation du sondage (45 s)",
  "await page.waitForTimeout(95_000);",
  "await page.waitForTimeout(300); // e2e-wait-ok: GC CDP",
].join("\n");

test("repère chaque attente fixe et son pragma", () => {
  assert.deepEqual(
    findWaits(src, "a.ts").map((w) => [w.line, w.reasoned]),
    [
      [1, false],
      [3, true],
      [4, true],
    ],
  );
});

test("au-delà du budget, échec", () => {
  const [v] = waitViolations(findWaits(src, "a.ts"), { max: 2, requireReason: false });
  assert.match(v, /3 waitForTimeout \(budget 2\)/);
});

test("pragma exigé : l'attente sans raison est nommée", () => {
  const v = waitViolations(findWaits(src, "a.ts"), { max: 20, requireReason: true });
  assert.deepEqual(v, ["a.ts:1 : waitForTimeout sans `// e2e-wait-ok: <raison>`"]);
});
