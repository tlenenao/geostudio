// SPDX-License-Identifier: Apache-2.0
import { test } from "node:test";
import assert from "node:assert/strict";
import { flakyProposals } from "./detect-flaky-e2e.mjs";

// Rapport JSON Playwright minimal : `--repeat-each` produit un JSONReportTest par répétition.
const spec = (file, title, statuses) => ({
  file,
  title,
  tests: statuses.map((s) => ({ results: [{ status: s }] })),
});
const report = (...specs) => ({ suites: [{ specs: [], suites: [{ specs }] }] });

test("un test qui passe ET échoue au rejeu est proposé en quarantaine, champs humains vides", () => {
  const r = report(spec("a.spec.ts", "clignote", ["passed", "failed", "passed", "timedOut"]));
  assert.deepEqual(flakyProposals(r, { today: "2026-12-23", quarantined: [] }), [
    {
      file: "e2e/a.spec.ts",
      title: "clignote",
      owner: "",
      since: "2026-12-23",
      ticket: "",
      reason: "instable au rejeu nocturne : 2 échec(s) sur 4",
    },
  ]);
});

test("toujours vert, toujours rouge ou ignoré : rien à proposer (rouge constant = vrai défaut)", () => {
  const r = report(
    spec("a.spec.ts", "vert", ["passed", "passed"]),
    spec("a.spec.ts", "rouge", ["failed", "failed"]),
    spec("a.spec.ts", "ignoré", ["skipped", "skipped"]),
  );
  assert.deepEqual(flakyProposals(r, { today: "2026-12-23", quarantined: [] }), []);
});

test("un test déjà en quarantaine n'est pas reproposé", () => {
  const r = report(spec("a.spec.ts", "clignote", ["passed", "failed"]));
  const quarantined = [{ file: "e2e/a.spec.ts", title: "clignote" }];
  assert.deepEqual(flakyProposals(r, { today: "2026-12-23", quarantined }), []);
});

test("un même titre dans deux fichiers reste deux propositions distinctes", () => {
  const r = report(
    spec("a.spec.ts", "clignote", ["passed", "failed"]),
    spec("b.spec.ts", "clignote", ["failed", "passed"]),
  );
  const out = flakyProposals(r, { today: "2026-12-23", quarantined: [] });
  assert.deepEqual(
    out.map((e) => e.file),
    ["e2e/a.spec.ts", "e2e/b.spec.ts"],
  );
});
