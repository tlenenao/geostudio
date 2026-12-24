// SPDX-License-Identifier: Apache-2.0
import { test } from "node:test";
import assert from "node:assert/strict";
import { quarantineViolations, MAX_QUARANTINE_DAYS } from "./check-e2e-quarantine.mjs";

const entry = (over = {}) => ({
  file: "e2e/a.spec.ts",
  title: "un test instable",
  owner: "tanguy",
  since: "2026-12-01",
  ticket: "REV-999",
  reason: "course sur la cloche",
  ...over,
});
const files = { "e2e/a.spec.ts": 'test("un test instable", async () => {});' };
const opts = (today) => ({ today, fileText: (f) => files[f] ?? null });

test("une quarantaine complète et récente passe", () => {
  assert.deepEqual(quarantineViolations([entry()], opts("2026-12-06")), []);
});

test("au-delà de 14 jours, la quarantaine échoue en nommant le propriétaire et le ticket", () => {
  assert.equal(MAX_QUARANTINE_DAYS, 14);
  const [v] = quarantineViolations([entry({ since: "2026-11-20" })], opts("2026-12-06"));
  assert.match(v, /16 j \(> 14\)/);
  assert.match(v, /REV-999/);
  assert.match(v, /tanguy/);
});

test("exactement 14 jours passe encore", () => {
  assert.deepEqual(quarantineViolations([entry({ since: "2026-11-22" })], opts("2026-12-06")), []);
});

test("un champ manquant (propriétaire, ticket) échoue", () => {
  const [v] = quarantineViolations([entry({ owner: "" })], opts("2026-12-06"));
  assert.match(v, /owner/);
});

test("un titre absent du fichier échoue (quarantaine orpheline)", () => {
  const [v] = quarantineViolations([entry({ title: "renommé" })], opts("2026-12-06"));
  assert.match(v, /titre introuvable/);
});

test("une date impossible échoue au lieu de ne jamais expirer", () => {
  for (const since of ["2026-13-45", "2026-02-30"]) {
    const [v] = quarantineViolations([entry({ since })], opts("2026-12-06"));
    assert.match(v, /since invalide/);
  }
});

test("une date future échoue (elle repousserait l'expiration)", () => {
  const [v] = quarantineViolations([entry({ since: "2027-06-01" })], opts("2026-12-06"));
  assert.match(v, /dans le futur/);
});
