// SPDX-License-Identifier: Apache-2.0
import { describe, expect, it } from "vitest";
import { perfMetrics, perfRows, regressions, toMarkdown } from "./perf-report.mjs";

const test = (annotations, status = "passed") => ({
  annotations,
  results: [{ status: "failed" }, { status }],
});

// Forme réelle du reporter JSON de Playwright 1.62 (suites imbriquées, annotations sur tests[]).
const report = {
  suites: [
    {
      title: "t03/lcp-routes.spec.ts",
      specs: [],
      suites: [
        {
          title: "lcp-routes (V9)",
          specs: [
            {
              title: "lcp-routes : / LCP p75 < 2500 ms",
              tests: [
                test([
                  { type: "conditions", description: "chromium 140, viewport 1280x720" },
                  { type: "mesure", description: "/ LCP p75=812 ms (runs 1/2/3/4/5)" },
                ]),
              ],
            },
            { title: "sans mesure", tests: [test([{ type: "issue", description: "x" }])] },
          ],
        },
      ],
    },
  ],
};

describe("perf-report", () => {
  it("extrait mesures et conditions des specs imbriquées, statut du dernier essai", () => {
    expect(perfRows(report)).toEqual([
      {
        title: "lcp-routes (V9) › lcp-routes : / LCP p75 < 2500 ms",
        status: "passed",
        measures: ["/ LCP p75=812 ms (runs 1/2/3/4/5)"],
        conditions: ["chromium 140, viewport 1280x720"],
      },
    ]);
  });

  it("rend un tableau markdown, et dit explicitement quand rien n'a été mesuré", () => {
    const md = toMarkdown(perfRows(report));
    expect(md).toContain("| passed | lcp-routes (V9) › lcp-routes : / LCP p75 < 2500 ms |");
    expect(md).toContain("/ LCP p75=812 ms");
    expect(md).toContain("chromium 140, viewport 1280x720");
    expect(toMarkdown([])).toMatch(/aucune mesure/i);
  });

  it("échappe les barres verticales qui casseraient le tableau", () => {
    const md = toMarkdown([{ title: "a|b", status: "passed", measures: ["x|y"], conditions: [] }]);
    expect(md).toContain("a\\|b");
    expect(md).toContain("x\\|y");
  });
});

// Q15 / V9 : régression > 10 % sur LCP (4 routes) et INP (tableau de bord) bloquante.
describe("perf-report : régression contre la référence", () => {
  const withPerf = (perf) => ({
    suites: [{ title: "x.spec.ts", specs: [{ title: "t", tests: [test(perf)] }] }],
  });

  it("extrait les métriques structurées (annotations « perf » clé=valeur)", () => {
    const r = withPerf([
      { type: "mesure", description: "/ LCP p75=812 ms" },
      { type: "perf", description: "lcp:/=812" },
      { type: "perf", description: "inp:dashboard=96" },
    ]);
    expect(perfMetrics(r)).toEqual({ "lcp:/": 812, "inp:dashboard": 96 });
  });

  it("refuse une annotation « perf » malformée plutôt que de l'ignorer", () => {
    expect(() => perfMetrics(withPerf([{ type: "perf", description: "lcp:/=abc" }]))).toThrow();
  });

  const base = { metrics: { "lcp:/": 1000, "inp:dashboard": 100 } };

  it("tolère jusqu'à +10 % inclus", () => {
    expect(regressions({ "lcp:/": 1100, "inp:dashboard": 110 }, base)).toEqual([]);
  });

  it("bloque au-delà de +10 %", () => {
    const p = regressions({ "lcp:/": 1101, "inp:dashboard": 100 }, base);
    expect(p).toHaveLength(1);
    expect(p[0]).toMatch(/lcp:\/.*1101.*1000/);
  });

  it("un écart sous le plancher de bruit n'est pas une régression (INP de 0 à 16 ms)", () => {
    expect(
      regressions(
        { "lcp:/": 1000, "inp:dashboard": 16 },
        { metrics: { "lcp:/": 1000, "inp:dashboard": 0 } },
      ),
    ).toEqual([]);
    expect(
      regressions(
        { "lcp:/": 1000, "inp:dashboard": 24 },
        { metrics: { "lcp:/": 1000, "inp:dashboard": 0 } },
      ),
    ).toHaveLength(1);
  });

  it("fermé par défaut : mesure absente ou métrique sans référence = échec", () => {
    expect(regressions({ "lcp:/": 900 }, base)).toEqual([
      expect.stringMatching(/inp:dashboard.*absente/),
    ]);
    expect(regressions({ ...base.metrics, "lcp:/public": 1 }, base)).toEqual([
      expect.stringMatching(/lcp:\/public.*sans référence/),
    ]);
  });
});
