// SPDX-License-Identifier: Apache-2.0
import { expect, test } from "vitest";
import { presetRange } from "./datePresets";

const today = new Date(2026, 2, 15); // 15 mars 2026, heure locale

test("7 derniers jours : aujourd'hui inclus", () => {
  expect(presetRange("last7", today)).toEqual({ from: "2026-03-09", to: "2026-03-15" });
});
test("30 derniers jours", () => {
  expect(presetRange("last30", today)).toEqual({ from: "2026-02-14", to: "2026-03-15" });
});
test("mois en cours", () => {
  expect(presetRange("monthToDate", today)).toEqual({ from: "2026-03-01", to: "2026-03-15" });
});
test("année en cours", () => {
  expect(presetRange("yearToDate", today)).toEqual({ from: "2026-01-01", to: "2026-03-15" });
});
