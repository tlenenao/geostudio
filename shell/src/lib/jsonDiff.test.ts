// SPDX-License-Identifier: Apache-2.0
import { expect, test } from "vitest";
import { diffJson } from "./jsonDiff";

test("liste chaque feuille modifiée, ajoutée ou retirée avec son chemin", () => {
  const before = { title: "A", layers: [{ id: "l1", opacity: 1 }], legend: true };
  const after = { title: "B", layers: [{ id: "l1", opacity: 0.5 }, { id: "l2" }], zoom: 3 };
  expect(diffJson(before, after)).toEqual([
    { path: "title", before: "A", after: "B" },
    { path: "layers[0].opacity", before: 1, after: 0.5 },
    { path: "layers[1]", before: undefined, after: { id: "l2" } },
    { path: "legend", before: true, after: undefined },
    { path: "zoom", before: undefined, after: 3 },
  ]);
});

test("deux documents égaux ne produisent aucune différence", () => {
  expect(diffJson({ a: [1, { b: null }] }, { a: [1, { b: null }] })).toEqual([]);
});

test("un changement de type est une seule différence, pas une descente", () => {
  expect(diffJson({ a: [1] }, { a: { 0: 1 } })).toEqual([
    { path: "a", before: [1], after: { 0: 1 } },
  ]);
});
