// SPDX-License-Identifier: Apache-2.0
import { expect, test } from "vitest";
import { colorDistance, looksLikeDanger } from "./colorDistance";

const DANGER = "#b3261e";

test("un accent rouge ou brique passe pour le danger, un bleu ou un gris foncé non", () => {
  expect(looksLikeDanger("#c62828", DANGER)).toBe(true);
  expect(looksLikeDanger("#b45309", DANGER)).toBe(true);
  expect(looksLikeDanger("#1d4ed8", DANGER)).toBe(false);
  expect(looksLikeDanger("#1f2937", DANGER)).toBe(false); // teinte d'un gris : du bruit
});

test("vert et rouge de même luminance : distincts à l'œil, confondus par un daltonien", () => {
  const d = colorDistance("#567d2e", "#b3541e")!;
  expect(d.hue).toBeGreaterThan(60);
  expect(looksLikeDanger("#567d2e", "#b3541e")).toBe(true);
});

test("valeur non hexadécimale : pas d'avis", () => {
  expect(looksLikeDanger("var(--x)", DANGER)).toBe(false);
});
