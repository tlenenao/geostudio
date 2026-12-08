// SPDX-License-Identifier: Apache-2.0
import { expression } from "@maplibre/maplibre-gl-style-spec";
import { describe, expect, test } from "vitest";
import { AGGREGATE_RADIUS, addAggregateLayer } from "./mapLayerBuild";

function radius(pointCount: number): number {
  const compiled = expression.createExpression(AGGREGATE_RADIUS, "layers[0].paint.circle-radius");
  if (compiled.result !== "success") throw new Error("expression invalide");
  return compiled.value.evaluate({ zoom: 5 }, {
    type: "Point",
    properties: { point_count: pointCount },
  } as never) as number;
}

describe("t03-009 : rayon des cellules agrégées", () => {
  test("croît sans saturer : 10x plus de points = cercle visiblement plus grand", () => {
    expect(radius(20_000) - radius(2_000)).toBeGreaterThanOrEqual(3);
    expect(radius(200_000) - radius(20_000)).toBeGreaterThanOrEqual(3);
    expect(radius(1)).toBeGreaterThanOrEqual(3);
    expect(radius(1_000_000)).toBeLessThanOrEqual(40);
  });

  test("la couche __agg utilise ce rayon", () => {
    const added: Array<Record<string, unknown>> = [];
    const map = { addLayer: (l: Record<string, unknown>) => added.push(l) };
    addAggregateLayer(map as never, "big", "big", "#000");
    expect((added[0].paint as Record<string, unknown>)["circle-radius"]).toEqual(AGGREGATE_RADIUS);
  });
});
