// SPDX-License-Identifier: Apache-2.0
import { describe, expect, test } from "vitest";
import { resample, rolling, zScoreAnomalies, truncate } from "./timeSeries";

describe("truncate", () => {
  test("tronque au grain en heure murale (sans décalage = UTC), semaine ISO au lundi", () => {
    expect(truncate("2026-03-05 14:37:00", "hour")).toBe("2026-03-05T14:00");
    expect(truncate("2026-03-05T14:37:00", "day")).toBe("2026-03-05");
    expect(truncate("2026-03-05", "week")).toBe("2026-03-02"); // jeudi -> lundi
    expect(truncate("2026-03-01", "week")).toBe("2026-02-23"); // dimanche -> lundi précédent
    expect(truncate("2026-03-05", "month")).toBe("2026-03-01");
    expect(truncate("2026-08-20", "quarter")).toBe("2026-07-01");
    expect(truncate("2026-08-20", "year")).toBe("2026-01-01");
    expect(truncate("pas une date", "day")).toBeNull();
  });
});

describe("resample", () => {
  const pts = [
    { t: "2026-01-01", v: 1 },
    { t: "2026-01-01 12:00:00", v: 2 },
    { t: "2026-01-04", v: 5 },
  ];

  test("regroupe au grain et comble les trous (somme -> 0)", () => {
    expect(resample(pts, "day", "sum")).toEqual([
      { t: "2026-01-01", v: 3 },
      { t: "2026-01-02", v: 0 },
      { t: "2026-01-03", v: 0 },
      { t: "2026-01-04", v: 5 },
    ]);
  });

  test("moyenne : trou = null, jamais 0", () => {
    expect(resample(pts, "day", "mean").map((p) => p.v)).toEqual([1.5, null, null, 5]);
  });

  test("min, max, dernier ; valeurs nulles ignorées", () => {
    const withNull = [...pts, { t: "2026-01-04 06:00:00", v: null }];
    // jeudi 1er et dimanche 4 janvier : même semaine ISO (lundi 29 décembre).
    expect(resample(withNull, "week", "min")).toEqual([{ t: "2025-12-29", v: 1 }]);
    expect(resample(withNull, "month", "max")).toEqual([{ t: "2026-01-01", v: 5 }]);
    expect(resample(withNull, "month", "last")).toEqual([{ t: "2026-01-01", v: 5 }]);
  });

  test("points non datés écartés", () => {
    expect(resample([{ t: "x", v: 1 }], "day", "sum")).toEqual([]);
  });
});

describe("rolling", () => {
  test("fenêtre glissante arrière, null tant que la fenêtre est incomplète", () => {
    expect(rolling([1, 2, 3, 4], 2, "mean")).toEqual([null, 1.5, 2.5, 3.5]);
    expect(rolling([1, 2, 3, 4], 3, "sum")).toEqual([null, null, 6, 9]);
    expect(rolling([3, 1, 2], 2, "min")).toEqual([null, 1, 1]);
    expect(rolling([3, 1, 2], 2, "max")).toEqual([null, 3, 2]);
    expect(rolling([1, 2], 3, "mean")).toEqual([null, null]); // série plus courte que la fenêtre
  });

  test("les trous (null) ne comptent pas ; fenêtre entièrement vide = null", () => {
    expect(rolling([1, null, 3], 2, "mean")).toEqual([null, 1, 3]);
    expect(rolling([null, null], 2, "mean")).toEqual([null, null]);
  });
});

describe("zScoreAnomalies", () => {
  test("indices dont |z| atteint le seuil", () => {
    const values = [10, 10, 10, 10, 10, 10, 10, 10, 10, 50];
    expect(zScoreAnomalies(values, 2)).toEqual([9]);
    expect(zScoreAnomalies(values, 4)).toEqual([]);
  });

  test("série constante ou trop courte : aucune anomalie", () => {
    expect(zScoreAnomalies([5, 5, 5], 1)).toEqual([]);
    expect(zScoreAnomalies([5], 1)).toEqual([]);
    expect(zScoreAnomalies([1, null, 1, 9], 1)).toEqual([3]);
  });
});
