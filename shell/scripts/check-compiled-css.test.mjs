// SPDX-License-Identifier: Apache-2.0
import { describe, expect, it } from "vitest";
import { auditCss, compare } from "./check-compiled-css.mjs";

describe("auditCss", () => {
  it("accepte les jetons, la mécanique Tailwind et les mots-clés neutres", () => {
    const css = [
      ".a { color: var(--color-ink); border-radius: var(--gs-radius-md); }",
      ".b { background-color: color-mix(in oklab, var(--color-accent) 40%, transparent); }",
      ".c { transition-duration: var(--tw-duration, var(--default-transition-duration)); }",
      ".d { outline-color: transparent; border-radius: calc(infinity * 1px); }",
    ].join("\n");
    expect(auditCss(css)).toEqual({});
  });

  it("signale littéraux et couleurs de palette, quelle que soit la propriété surveillée", () => {
    const css = [
      ".rounded-xl { border-radius: var(--radius-xl); }",
      ".bg-red-500 { background-color: var(--color-red-500); }",
      ".duration-300 { --tw-duration: 300ms; transition-duration: 300ms; }",
      ".font-x { font-family: Arial; }",
    ].join("\n");
    expect(Object.keys(auditCss(css)).sort()).toEqual([
      "--tw-duration",
      "background-color",
      "border-radius",
      "font-family",
      "transition-duration",
    ]);
  });
});

describe("compare (cliquet)", () => {
  it("échoue sur une hausse comme sur une baisse non reportée", () => {
    const leaks = { color: ["a", "b"], "outline-color": [] };
    expect(compare(leaks, { color: 1, "outline-color": 1 })).toEqual({
      regressions: ["color"],
      stale: ["outline-color"],
    });
    expect(compare({ color: ["a"] }, { color: 1 })).toEqual({ regressions: [], stale: [] });
  });
});
