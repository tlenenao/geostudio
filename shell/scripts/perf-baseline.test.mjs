// SPDX-License-Identifier: Apache-2.0
import { describe, expect, it } from "vitest";
import { median, medianMetrics } from "./perf-baseline.mjs";
import { regressions } from "./perf-report.mjs";

describe("perf-baseline", () => {
  it("médiane impaire et paire", () => {
    expect(median([30, 10, 20])).toBe(20);
    expect(median([10, 20, 30, 40])).toBe(25);
  });
  it("médiane par clé sur 3 rejeux, insensible à une valeur aberrante", () => {
    expect(medianMetrics([{ "lcp:/": 800 }, { "lcp:/": 5000 }, { "lcp:/": 900 }])).toEqual({
      "lcp:/": 900,
    });
  });
  it("moins de 3 rejeux : refus", () => {
    expect(() => medianMetrics([{ a: 1 }, { a: 2 }])).toThrow(/3 minimum/);
  });
  it("clé absente d'un rejeu ou aucune métrique : refus", () => {
    expect(() => medianMetrics([{ a: 1 }, { a: 2 }, {}])).toThrow(/absente/);
    expect(() => medianMetrics([{}, {}, {}])).toThrow(/aucune/);
  });
  it("la référence produite arme la comparaison à +10 %", () => {
    const ref = { metrics: medianMetrics([{ "inp:d": 200 }, { "inp:d": 200 }, { "inp:d": 200 }]) };
    expect(regressions({ "inp:d": 215 }, ref)).toEqual([]);
    expect(regressions({ "inp:d": 260 }, ref)).toHaveLength(1);
  });
});

describe("perf-report CLI : référence absente", () => {
  it("échoue avec un message actionnable (jamais un faux vert)", async () => {
    const { spawnSync } = await import("node:child_process");
    const r = spawnSync(
      "node",
      ["scripts/perf-report.mjs", "--baseline", "/nonexistent/perf-baseline.json"],
      { encoding: "utf-8" },
    );
    expect(r.status).toBe(1);
    expect(r.stdout).toMatch(/référence absente[\s\S]*Perf baseline[\s\S]*committer/);
  });
});
