// SPDX-License-Identifier: Apache-2.0
import { expect, test } from "vitest";
import {
  buildLegend,
  buildMapPaint,
  paintExtrasOf,
  symbologyToPaintInputs,
  type GeometryKind,
} from "./mapSymbology";
import { resultMapLayer, resultSymbology } from "./resultSymbology";

const poly = {
  type: "Polygon",
  coordinates: [
    [
      [0, 0],
      [1, 0],
      [1, 1],
      [0, 0],
    ],
  ],
} as const;
const point = { type: "Point", coordinates: [0, 0] } as const;
const feat = (properties: Record<string, unknown>, geometry: unknown = poly) =>
  ({ type: "Feature", properties, geometry }) as GeoJSON.Feature;

function compile(
  tool: string,
  features: GeoJSON.Feature[],
  kind: GeometryKind = "polygon",
  params = {},
) {
  const s = resultSymbology(tool, features, params);
  const { encodings, colorDomain, palette, stroke } = symbologyToPaintInputs(s, undefined);
  const extras = paintExtrasOf(s, stroke);
  return {
    legend: buildLegend(encodings, colorDomain, null, kind, palette, extras)!,
    paint: buildMapPaint(encodings, colorDomain, null, kind, palette, extras).paint,
  };
}

test("isochrone à trois durées : trois entrées de légende, la plus grande dessinée d'abord", () => {
  const features = [5, 15, 10].map((m) => feat({ contour_minutes: m }));
  const { legend } = compile("isochrone", features);
  expect(legend.color).toMatchObject({
    kind: "categorical",
    entries: [{ value: "5 min" }, { value: "10 min" }, { value: "15 min" }],
  });
  const { layer } = resultMapLayer("r", "isochrone", features)!;
  expect(layer.data!.features.map((f) => f.properties!.contour_minutes)).toEqual([
    "15 min",
    "10 min",
    "5 min",
  ]);
});

test("cluster : hors groupe en neutre, jamais la couleur du premier groupe", () => {
  const features = [2, null, 0, 1].map((c) => feat({ cluster_id: c }, point));
  const { legend, paint } = compile("cluster", features, "point");
  if (legend.color?.kind !== "categorical") throw new Error("légende catégorielle attendue");
  const { entries } = legend.color;
  expect(entries.map((e) => e.value)).toEqual(["0", "1", "2", "Hors groupe"]);
  expect(new Set(entries.map((e) => e.color)).size).toBe(4);
  const match = paint["circle-color"] as unknown[];
  expect(match[match.indexOf("Hors groupe") + 1]).toBe(entries[3].color);
  const { layer } = resultMapLayer("r", "cluster", features)!;
  expect(layer.data!.features[1].properties!.cluster_id).toBe("Hors groupe");
  expect(layer.renderAs).toBe("circle");
});

test("comptage constant : aucune interpolation à bornes égales", () => {
  const { paint } = compile("countWithin", [feat({ n: 3 }), feat({ n: 3 })], "polygon", {
    countColumn: "n",
  });
  expect(typeof paint["fill-color"]).toBe("string");
});

test("densité et voisin : rampe sur la valeur ; sans voisin = neutre", () => {
  expect(compile("density", [feat({ count: 1 }), feat({ count: 9 })]).legend.color).toMatchObject({
    kind: "numeric",
    field: "count",
    min: 1,
    max: 9,
  });
  const { paint } = compile(
    "nearest",
    [
      feat({ nearest_distance: 10 }),
      feat({ nearest_distance: 90 }),
      feat({ nearest_distance: null }),
    ],
    "point",
  );
  expect((paint["circle-color"] as unknown[])[0]).toBe("case");
});

test("autres outils : couleur unie translucide, légendée", () => {
  const { legend, paint } = compile("buffer", [feat({})]);
  expect(legend.color).toMatchObject({ entries: [{ value: "Résultat de l'analyse" }] });
  expect(paint["fill-opacity"]).toBe(0.5);
});

test("resultMapLayer : entités sans géométrie ignorées, ligne épaissie, 5 000 au plus", () => {
  expect(resultMapLayer("r", "buffer", [{}, {}])).toBeNull();
  const line = {
    type: "LineString",
    coordinates: [
      [0, 0],
      [1, 1],
    ],
  };
  expect(resultMapLayer("r", "", [feat({}, line)])!.layer.paint).toMatchObject({ "line-width": 4 });
  const many = Array.from({ length: 5001 }, () => feat({}));
  expect(resultMapLayer("r", "buffer", many)!.layer.data!.features).toHaveLength(5000);
});
