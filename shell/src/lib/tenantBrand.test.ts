// SPDX-License-Identifier: Apache-2.0
import { expect, test } from "vitest";
import tokens from "../styles/tokens/tokens.json";
import resolved from "../styles/tokens/build/resolved.json";
import { applyBrandPreview, contrastFailures, resolveBrand, type TenantBrand } from "./tenantBrand";

const palette = (name: "brand" | "neutral") =>
  Object.fromEntries(
    Object.entries(tokens.primitive.color[name]).map(([k, v]) => [
      k,
      (v as { $value: string }).$value,
    ]),
  );
const DEFAULTS = {
  radius: "standard",
  shadow: "standard",
  density: "standard",
  motion: "standard",
  fontUi: "archivo",
  fontDisplay: "archivo",
} as const;
const COBALT = {
  100: "#dde5fb",
  300: "#7aa2f7",
  400: "#5b8af5",
  600: "#1d4ed8",
  700: "#1e3fae",
  900: "#172554",
};

test("parité avec le cœur : les palettes du look geostudio redonnent exactement ce look", () => {
  const brand = {
    ...DEFAULTS,
    accent: palette("brand"),
    neutral: palette("neutral"),
  } as unknown as TenantBrand;
  expect(resolveBrand(brand)).toEqual(resolved.geostudio);
});

test("une marque pilote accent, alias, forme et polices ; aucun jeton inventé", () => {
  const r = resolveBrand({
    ...DEFAULTS,
    accent: COBALT,
    radius: "sharp",
    density: "compact",
    motion: "brisk",
    fontUi: "plex-sans",
  });
  expect(r.light["--gs-accent"]).toBe("#1d4ed8");
  expect(r.light["--gs-focus"]).toBe("#1d4ed8");
  expect(r.dark["--gs-accent"]).toBe("#5b8af5");
  expect(r.light["--gs-button-radius"]).toBe("0px");
  expect(r.light["--gs-control-h"]).toBe("max(var(--gs-touch-min), 2rem * var(--gs-density))");
  expect(r.light["--gs-font-ui"]).toMatch(/^"IBM Plex Sans"/);
  expect(Object.keys(r.light).sort()).toEqual(Object.keys(resolved.geostudio.light).sort());
});

test("aperçu : pose les valeurs par CSSOM sur le sous-arbre seulement", () => {
  const el = document.createElement("div");
  applyBrandPreview(el, { "--gs-accent": "#1d4ed8" });
  expect(el.style.getPropertyValue("--gs-accent")).toBe("#1d4ed8");
  expect(document.documentElement.style.getPropertyValue("--gs-accent")).toBe("");
});

test("refus 422 du cœur : chaque paire fautive est extraite", () => {
  const message =
    "Value error, contraste WCAG AA insuffisant : light : --gs-accent sur --gs-surface = 2.10:1 " +
    "(< 4.5) ; dark : --gs-on-accent sur --gs-accent = 3.02:1 (< 4.5)";
  expect(contrastFailures([message])).toEqual([
    { mode: "light", fg: "--gs-accent", bg: "--gs-surface", ratio: "2.10", min: "4.5" },
    { mode: "dark", fg: "--gs-on-accent", bg: "--gs-accent", ratio: "3.02", min: "4.5" },
  ]);
  expect(contrastFailures(["autre erreur"])).toEqual([]);
});
