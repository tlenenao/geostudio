// SPDX-License-Identifier: Apache-2.0
import assert from "node:assert/strict";
import { test } from "node:test";
import { PERSONAS, personaViolations } from "./check-persona-gates.mjs";

const full = Object.fromEntries(
  PERSONAS.map((p) => [p, { promise: `promesse ${p}`, journeys: [`e2e/journeys/${p}/a.spec.ts`] }]),
);
const nightly = PERSONAS.map((p) => `e2e/journeys/${p}/a.spec.ts`);

test("six personas, chacun avec une promesse et un parcours nocturne existant : vert", () => {
  assert.deepEqual(personaViolations({ personas: full, nightly, exists: () => true }), []);
});

test("un persona manquant, sans promesse, ou sans parcours nocturne : rouge", () => {
  const { decideur: _decideur, ...rest } = full;
  assert.match(personaViolations({ personas: rest, nightly, exists: () => true })[0], /decideur/);
  const noPromise = {
    ...full,
    decideur: { promise: "", journeys: ["e2e/journeys/decideur/a.spec.ts"] },
  };
  assert.match(
    personaViolations({ personas: noPromise, nightly, exists: () => true })[0],
    /promesse/,
  );
  const notNightly = nightly.filter((n) => !n.startsWith("e2e/journeys/dev-tiers"));
  assert.match(
    personaViolations({ personas: full, nightly: notNightly, exists: () => true })[0],
    /dev-tiers/,
  );
  assert.match(
    personaViolations({ personas: full, nightly, exists: () => false })[0],
    /introuvable/,
  );
});
