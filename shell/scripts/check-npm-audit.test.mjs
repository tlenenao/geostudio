// SPDX-License-Identifier: Apache-2.0
import { test } from "node:test";
import assert from "node:assert/strict";
import { evaluate } from "./check-npm-audit.mjs";

const NOW = new Date("2026-12-22T00:00:00Z");
const adv = (id, severity = "high") => ({
  source: 1,
  url: `https://github.com/advisories/${id}`,
  severity,
});
const report = (vulns) => ({
  auditReportVersion: 2,
  vulnerabilities: vulns,
  metadata: {
    vulnerabilities: {
      high: Object.values(vulns).filter((v) => v.severity === "high").length,
      critical: Object.values(vulns).filter((v) => v.severity === "critical").length,
    },
  },
});

test("rapport vide, en erreur, mal formé ou de mauvaise version : échec (fail-closed)", () => {
  for (const r of [
    {},
    { error: { code: "ENOAUDIT" } },
    [],
    null,
    "x",
    { auditReportVersion: 1 },
    { auditReportVersion: 2, vulnerabilities: {} },
  ]) {
    assert.throws(() => evaluate(r, NOW), undefined, JSON.stringify(r));
  }
});

test("champ error présent même avec une forme valide : échec", () => {
  const r = { ...report({}), error: { code: "ENOAUDIT" } };
  assert.throws(() => evaluate(r, NOW), /en erreur/);
});

test("compte metadata incohérent avec les entrées : échec", () => {
  const r = report({});
  r.metadata.vulnerabilities.high = 1;
  assert.throws(() => evaluate(r, NOW), /incohérence/);
});

test("rapport propre : rien de bloquant", () => {
  assert.deepEqual(evaluate(report({}), NOW), { blocking: [], ignored: [] });
});

test("paquet inconnu High/Critical : bloquant", () => {
  const r = evaluate(
    report({ foo: { severity: "critical", via: [adv("GHSA-x", "critical")] } }),
    NOW,
  );
  assert.deepEqual(r.blocking, ["foo (critical)"]);
});

test("avis épinglé accepté ; NOUVEL avis sur le même paquet bloquant", () => {
  const ok = evaluate(
    report({ "lodash-es": { severity: "high", via: [adv("GHSA-r5fr-rjxr-66jc")] } }),
    NOW,
  );
  assert.equal(ok.blocking.length, 0);
  assert.equal(ok.ignored.length, 1);
  const bad = evaluate(
    report({
      "lodash-es": {
        severity: "critical",
        via: [adv("GHSA-r5fr-rjxr-66jc"), adv("GHSA-new-new-new", "critical")],
      },
    }),
    NOW,
  );
  assert.match(bad.blocking[0], /avis GHSA-new-new-new/);
});

test("chaîne : via textuels alloués acceptés, via inconnu bloquant", () => {
  const ok = evaluate(
    report({ "@loaders.gl/textures": { severity: "high", via: ["texture-compressor"] } }),
    NOW,
  );
  assert.equal(ok.blocking.length, 0);
  const bad = evaluate(
    report({ "@loaders.gl/textures": { severity: "high", via: ["autre"] } }),
    NOW,
  );
  assert.match(bad.blocking[0], /via autre/);
});

test("exception expirée : bloquante", () => {
  const r = report({ "lodash-es": { severity: "high", via: [adv("GHSA-r5fr-rjxr-66jc")] } });
  const res = evaluate(r, new Date("2030-01-01T00:00:00Z"));
  assert.match(res.blocking[0], /expirée/);
});
