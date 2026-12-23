// SPDX-License-Identifier: Apache-2.0
// Q09 : alternative textuelle des graphiques (AUD-114), testée directement et non plus
// seulement à travers EChart.
import { expect, test } from "vitest";
import type { EChartsOption } from "echarts";
import { chartTable } from "./chartTable";

const opt = (o: Record<string, unknown>) => o as EChartsOption;

test("aucune série : pas de tableau", () => {
  expect(chartTable(opt({}))).toBeNull();
  expect(chartTable(opt({ series: [] }))).toBeNull();
});

test("série unique non tableau + catégories en yAxis (barres horizontales)", () => {
  expect(chartTable(opt({ series: { data: [1, null] }, yAxis: [{ data: ["a", "b"] }] }))).toEqual({
    head: ["", "1"],
    rows: [
      ["a", "1"],
      ["b", ""],
    ],
  });
});

test("dataset.source + encode : une colonne par série, nom de série ou colonne y", () => {
  const table = chartTable(
    opt({
      dataset: { source: [{ k: "a", v: 1, w: 2 }, { v: 3 }] },
      series: [{ name: "V", encode: { x: "k", y: "v" } }, { encode: { x: "k", y: "w" } }],
    }),
  );
  expect(table).toEqual({
    head: ["", "V", "w"],
    rows: [
      ["a", "1", "2"],
      ["", "3", ""],
    ],
  });
});

test("dataset.source avec des x différents : repli sur data, sinon null", () => {
  const series = [{ encode: { x: "a", y: "v" } }, { encode: { x: "b", y: "v" } }];
  expect(chartTable(opt({ dataset: { source: [] }, series }))).toBeNull();
});

test("cellules : { value } scalaire ou tableau, tableau nu, texte", () => {
  const table = chartTable(
    opt({
      xAxis: { data: ["a", "b", "c", "d"] },
      series: [{ name: "S", data: [{ value: 2 }, { value: ["x", 5] }, ["y", 7], "t"] }],
    }),
  );
  expect(table?.rows).toEqual([
    ["a", "2"],
    ["b", "5"],
    ["c", "7"],
    ["d", "t"],
  ]);
});

test("points nommés (camembert) ; sans nom de série, en-tête vide", () => {
  expect(chartTable(opt({ series: [{ data: [{ name: "A", value: 4 }] }] }))).toEqual({
    head: ["", ""],
    rows: [["A", "4"]],
  });
});

test("ni catégories ni points nommés : pas de tableau", () => {
  expect(chartTable(opt({ series: [{ data: [[1, 2]] }] }))).toBeNull();
  expect(chartTable(opt({ series: [{ data: [] }] }))).toBeNull();
});

test("au plus 200 lignes", () => {
  const cats = Array.from({ length: 250 }, (_, i) => `c${i}`);
  const table = chartTable(opt({ xAxis: { data: cats }, series: [{ data: cats.map(() => 1) }] }));
  expect(table?.rows).toHaveLength(200);
});
