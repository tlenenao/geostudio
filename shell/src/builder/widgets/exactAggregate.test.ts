// SPDX-License-Identifier: Apache-2.0
import { expect, test } from "vitest";
import { exactStatisticsSource, pageAggregate } from "./exactAggregate";
import type { DataSource } from "../../api/types";

const features: DataSource = {
  id: "s",
  type: "features",
  service: "core",
  layer: "parcs",
  query: { commune: "Lyon", bbox: "4,45,5,46", limit: 100, sortby: "-nom" },
};

test("exactStatisticsSource builds a statistics source with the same filters, without paging", () => {
  expect(exactStatisticsSource(features, "avg", "surface")).toEqual({
    id: "s#exact",
    type: "statistics",
    service: "core",
    layer: "parcs",
    query: { commune: "Lyon", bbox: "4,45,5,46", agg: "avg", field: "surface" },
  });
});

test("exactStatisticsSource refuses what the aggregate cannot translate", () => {
  expect(exactStatisticsSource(features, "count", "")).toBeNull();
  expect(exactStatisticsSource(features, "avg", "")).toBeNull();
  expect(
    exactStatisticsSource({ ...features, query: { filter: "a > 1" } }, "avg", "surface"),
  ).toBeNull();
  expect(exactStatisticsSource({ ...features, type: "static" }, "avg", "surface")).toBeNull();
  expect(exactStatisticsSource(undefined, "avg", "surface")).toBeNull();
});

// Revue T14 (M4) : clés OGC non traduisibles ajoutées par l'écart 1 — chacune bloque.
test.each(["datetime_field", "geom_intersects", "geomIntersects"])(
  "exactStatisticsSource refuses a source carrying %s",
  (key) => {
    expect(
      exactStatisticsSource({ ...features, query: { [key]: "x" } }, "avg", "surface"),
    ).toBeNull();
  },
);

// Revue T14 (I1) : un résidu de clé « statistiques » (source convertie depuis statistics)
// ferait un agrégat groupé dont rows[0] passerait pour la valeur exacte.
test.each(["groupBy", "split", "measures", "bucket", "bins", "sample", "p"])(
  "exactStatisticsSource refuses a source carrying the statistics key %s",
  (key) => {
    expect(
      exactStatisticsSource({ ...features, query: { [key]: "commune" } }, "avg", "surface"),
    ).toBeNull();
  },
);

test("pageAggregate computes sum/avg/min/max on the page, ignoring non-numeric values", () => {
  const rows = [
    { id: 1, properties: { v: 4 } },
    { id: 2, properties: { v: "10" } },
    { id: 3, properties: { v: null } },
    { id: 4, properties: { v: "n/a" } },
  ];
  expect(pageAggregate(rows, "sum", "v")).toBe(14);
  expect(pageAggregate(rows, "avg", "v")).toBe(7);
  expect(pageAggregate(rows, "min", "v")).toBe(4);
  expect(pageAggregate(rows, "max", "v")).toBe(10);
  expect(pageAggregate([], "avg", "v")).toBeNull();
});
