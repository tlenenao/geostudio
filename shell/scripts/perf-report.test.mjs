// SPDX-License-Identifier: Apache-2.0
import { describe, expect, it } from "vitest";
import { perfRows, toMarkdown } from "./perf-report.mjs";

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
