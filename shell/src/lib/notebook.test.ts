// SPDX-License-Identifier: Apache-2.0
import { beforeEach, expect, test } from "vitest";
import { newCell, notebookChartOption, readNotebook, writeNotebook } from "./notebook";
import { purgeLocalHistories } from "./userStorage";

beforeEach(() => localStorage.clear());

const result = {
  columns: ["nom", "surface", "note"],
  rows: [
    ["Parc A", 12, "x"],
    ["Parc B", "30", null],
  ],
};

test("le carnet est relu tel qu'écrit et vide par défaut", () => {
  expect(readNotebook()).toEqual([]);
  const cells = [{ ...newCell(), sql: "select 1", viz: { kind: "bar" as const, x: "a", y: "b" } }];
  writeNotebook(cells);
  expect(readNotebook()).toEqual(cells);
});

test("un contenu corrompu ou mal formé est ignoré", () => {
  writeNotebook([newCell()]);
  const key = Object.keys(localStorage)[0];
  localStorage.setItem(key, "{pas du json");
  expect(readNotebook()).toEqual([]);
  localStorage.setItem(key, JSON.stringify([{ id: 1, sql: null }, { foo: "bar" }]));
  expect(readNotebook()).toEqual([]);
});

test("la déconnexion purge le carnet", () => {
  writeNotebook([newCell()]);
  purgeLocalHistories();
  expect(readNotebook()).toEqual([]);
});

test("le graphique prend par défaut la 1re colonne en x et la 1re colonne numérique en y", () => {
  const option = notebookChartOption(result, { kind: "bar" }) as {
    xAxis: { data: string[] };
    series: { type: string; data: (number | null)[] }[];
  };
  expect(option.xAxis.data).toEqual(["Parc A", "Parc B"]);
  expect(option.series).toEqual([{ type: "bar", name: "surface", data: [12, 30] }]);
});

test("le graphique respecte les colonnes choisies et le type courbe", () => {
  const option = notebookChartOption(result, { kind: "line", x: "surface", y: "surface" }) as {
    xAxis: { data: string[] };
    series: { type: string }[];
  };
  expect(option.xAxis.data).toEqual(["12", "30"]);
  expect(option.series[0].type).toBe("line");
});

test("pas de graphique sans colonne numérique ou en mode tableau", () => {
  expect(notebookChartOption({ columns: ["a"], rows: [["x"]] }, { kind: "bar" })).toBeNull();
  expect(notebookChartOption(result, { kind: "table" })).toBeNull();
  expect(notebookChartOption(result, { kind: "bar", y: "inconnue" })).toBeNull();
});

test("un contenu JSON qui n'est pas une liste est ignoré", () => {
  writeNotebook([newCell()]);
  localStorage.setItem(Object.keys(localStorage)[0], JSON.stringify({ cells: [] }));
  expect(readNotebook()).toEqual([]);
});

test("x vide ou absent devient une catégorie vide, y vide n'est pas un zéro", () => {
  const option = notebookChartOption(
    {
      columns: ["k", "v"],
      rows: [
        [null, ""],
        [undefined, 4],
      ],
    },
    { kind: "bar" },
  ) as { xAxis: { data: string[] }; series: { data: (number | null)[] }[] };
  expect(option.xAxis.data).toEqual(["", ""]);
  expect(option.series[0].data).toEqual([null, 4]);
});
