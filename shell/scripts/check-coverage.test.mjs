// SPDX-License-Identifier: Apache-2.0
// node --test (vite.config.ts exclut scripts/** de vitest : ce fichier n'était
// jamais exécuté tant qu'il importait "vitest").
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { checkCoverage, checkModuleFloors, parseThresholds } from "./check-coverage.mjs";

function summary({ lines, branches, functions, statements }) {
  return {
    total: {
      lines: { pct: lines },
      branches: { pct: branches },
      functions: { pct: functions },
      statements: { pct: statements },
    },
  };
}

describe("parseThresholds", () => {
  it("un nombre nu (format historique) s'applique aux quatre métriques", () => {
    assert.deepEqual(parseThresholds("88"), {
      lines: 88,
      branches: 88,
      functions: 88,
      statements: 88,
    });
  });

  it("un objet JSON donne un seuil distinct par métrique", () => {
    assert.deepEqual(
      parseThresholds('{"lines": 90, "branches": 83, "functions": 88, "statements": 90}'),
      { lines: 90, branches: 83, functions: 88, statements: 90 },
    );
  });
});

describe("checkCoverage", () => {
  const thresholds = { lines: 88, branches: 83, functions: 88, statements: 88 };
  const metrics = (s) => checkCoverage(s, thresholds).map((f) => f.metric);

  it("ne signale rien quand les quatre métriques sont au-dessus du seuil", () => {
    assert.deepEqual(
      metrics(summary({ lines: 90, branches: 85, functions: 90, statements: 90 })),
      [],
    );
  });

  it("signale lines seule — REV-078 : la porte d'origine ne lisait que lines.pct", () => {
    assert.deepEqual(metrics(summary({ lines: 80, branches: 85, functions: 90, statements: 90 })), [
      "lines",
    ]);
  });

  it("signale branches seule, avec mesure et seuil", () => {
    const s = summary({ lines: 90, branches: 70, functions: 90, statements: 90 });
    assert.deepEqual(checkCoverage(s, thresholds), [
      { metric: "branches", measured: 70, threshold: 83 },
    ]);
  });

  it("signale functions seule", () => {
    assert.deepEqual(metrics(summary({ lines: 90, branches: 85, functions: 50, statements: 90 })), [
      "functions",
    ]);
  });

  it("signale statements seule", () => {
    assert.deepEqual(metrics(summary({ lines: 90, branches: 85, functions: 90, statements: 50 })), [
      "statements",
    ]);
  });

  it("ignore la clé modules (planchers par module, Q09)", () => {
    const s = summary({ lines: 90, branches: 85, functions: 90, statements: 90 });
    assert.deepEqual(checkCoverage(s, { ...thresholds, modules: {} }), []);
  });

  it("signale les quatre métriques quand toutes sont sous le seuil", () => {
    assert.deepEqual(metrics(summary({ lines: 10, branches: 10, functions: 10, statements: 10 })), [
      "lines",
      "branches",
      "functions",
      "statements",
    ]);
  });
});

// Q09 : planchers de branches par module sensible, agrégés sur les fichiers
// du module (somme des branches couvertes / somme des branches).
describe("checkModuleFloors", () => {
  const branches = (covered, total) => ({ branches: { covered, total } });
  const files = {
    total: {},
    "/repo/shell/src/auth/a.ts": branches(9, 10),
    "/repo/shell/src/auth/b.ts": branches(1, 10),
    "/repo/shell/src/api/c.ts": branches(10, 10),
    "/repo/shell/src/authz/d.ts": branches(0, 10),
  };

  it("agrège les fichiers du module et signale un plancher non tenu", () => {
    assert.deepEqual(checkModuleFloors(files, { "src/auth/": { branches: 60 } }), [
      { module: "src/auth/", metric: "branches", measured: 50, threshold: 60 },
    ]);
  });

  it("ne signale rien quand le plancher est tenu ; src/auth/ n'englobe pas src/authz/", () => {
    assert.deepEqual(
      checkModuleFloors(files, { "src/auth/": { branches: 50 }, "src/api/": { branches: 100 } }),
      [],
    );
  });

  it("un module sans aucun fichier mesuré est une erreur (préfixe faux ou module renommé)", () => {
    assert.deepEqual(checkModuleFloors(files, { "src/absent/": { branches: 10 } }), [
      { module: "src/absent/", metric: "branches", measured: null, threshold: 10 },
    ]);
  });

  it("sans clé modules, aucun plancher", () => {
    assert.deepEqual(checkModuleFloors(files, undefined), []);
  });
});
