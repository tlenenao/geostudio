// SPDX-License-Identifier: Apache-2.0
import { describe, expect, it } from "vitest";
import { applyDatasetFilters, resolveMetricMeasures } from "./datasetMetrics";

const metrics = { rec: { field: "montant", agg: "sum", label: "Recettes" } };

describe("resolveMetricMeasures", () => {
  it("remplace la mesure par la métrique, libellé de ligne = clé", () => {
    const out = resolveMetricMeasures(
      { groupBy: "commune", measures: [{ metric: "rec" }, { agg: "count", label: "n" }] },
      metrics,
    );
    expect(out.measures).toEqual([
      { field: "montant", agg: "sum", p: undefined, label: "rec" },
      { agg: "count", label: "n" },
    ]);
  });
  it("conserve un libellé explicite", () => {
    const out = resolveMetricMeasures({ measures: [{ metric: "rec", label: "x" }] }, metrics);
    expect((out.measures as { label: string }[])[0].label).toBe("x");
  });
  it("refuse une métrique inconnue", () => {
    expect(() => resolveMetricMeasures({ measures: [{ metric: "zz" }] }, metrics)).toThrow(
      /unknown metric/,
    );
  });
  it("laisse intacte une requête sans métrique", () => {
    const q = { agg: "count" };
    expect(resolveMetricMeasures(q, undefined)).toBe(q);
  });
});

describe("applyDatasetFilters", () => {
  it("fusionne, le filtre du dataset l'emporte (DATA-13)", () => {
    expect(applyDatasetFilters({ zone: "A", statut: "clos" }, { statut: "ouvert" })).toEqual({
      zone: "A",
      statut: "ouvert",
    });
  });
  it("sans filtre, rend la requête telle quelle", () => {
    const q = { zone: "A" };
    expect(applyDatasetFilters(q, {})).toBe(q);
    expect(applyDatasetFilters(q, undefined)).toBe(q);
  });
});
