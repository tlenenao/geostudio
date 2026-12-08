// SPDX-License-Identifier: Apache-2.0
import { describe, expect, it, test } from "vitest";
import {
  BASEMAPS,
  BLANK_BASEMAP,
  DEFAULT_BASEMAP,
  IGN_PLAN_STYLE,
  allowedBasemaps,
  defaultBasemapStyle,
  resolveBasemapStyle,
} from "./basemaps";

describe("fonds de carte souverains (AUD-122)", () => {
  it("SEC-19 / D2 : le fond par défaut est le Plan IGN, les fonds Carto et démo restent proposés", () => {
    expect(DEFAULT_BASEMAP.id).toBe("ign-plan");
    expect(DEFAULT_BASEMAP.style).toBe(IGN_PLAN_STYLE);
    // Littéral : un changement du gabarit WMTS doit être délibéré.
    expect(IGN_PLAN_STYLE).toBe(
      "xyz:https://data.geopf.fr/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&STYLE=normal" +
        "&TILEMATRIXSET=PM&TILEMATRIX={z}&TILECOL={x}&TILEROW={y}" +
        "&LAYER=GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2&FORMAT=image/png",
    );
    expect(BASEMAPS.map((b) => b.id)).toEqual([
      "ign-plan",
      "ign-ortho",
      "ign-plan-vecteur",
      "clair",
      "positron",
      "voyager",
      "vierge",
    ]);
    expect(BASEMAPS.find((b) => b.id === "ign-plan-vecteur")?.external).toBe(true);
  });

  it("propose les fonds IGN Géoplateforme en raster", () => {
    const ign = BASEMAPS.filter((b) => b.id.startsWith("ign-"));
    expect(ign.map((b) => b.id)).toEqual(["ign-plan", "ign-ortho", "ign-plan-vecteur"]);
    for (const b of ign.filter((x) => x.style.startsWith("xyz:")))
      expect(b.style.startsWith("xyz:https://data.geopf.fr/wmts?")).toBe(true);
    const style = resolveBasemapStyle(ign[0].style);
    expect(typeof style).toBe("object");
    if (typeof style === "object") {
      const source = style.sources.basemap as { attribution?: string };
      expect(source.attribution).toContain("IGN");
    }
  });

  it("masque les fonds externes et passe au fond vierge en mode souverain", () => {
    expect(defaultBasemapStyle(true)).toBe(DEFAULT_BASEMAP.style);
    expect(defaultBasemapStyle(false)).toBe("/basemaps/blank.json");
    expect(allowedBasemaps(BASEMAPS, false)).toEqual([BLANK_BASEMAP]);
    expect(allowedBasemaps(BASEMAPS, true)).toEqual(BASEMAPS);
  });
});

test("une URL de style est transmise telle quelle", () => {
  expect(resolveBasemapStyle("https://h/style.json")).toBe("https://h/style.json");
});

test("un fond xyz: devient un style raster minimal", () => {
  const style = resolveBasemapStyle("xyz:https://h/{z}/{x}/{y}.png");
  expect(style).toMatchObject({
    version: 8,
    sources: { basemap: { type: "raster", tiles: ["https://h/{z}/{x}/{y}.png"] } },
    layers: [{ type: "raster", source: "basemap" }],
  });
});

test("un fond xyz: déclare des glyphs (étiquettes, clusters, mesures) — AUD-049", () => {
  const style = resolveBasemapStyle("xyz:https://h/{z}/{x}/{y}.png");
  expect(typeof style === "object" && style.glyphs).toContain("{fontstack}/{range}.pbf");
});

test("AUD-126 : le fond vierge lit le jeton --gs-map-land (thème clair/sombre)", () => {
  document.documentElement.style.setProperty("--gs-map-land", "#16242a");
  try {
    const style = resolveBasemapStyle(BLANK_BASEMAP.style);
    expect(typeof style === "object" && style.layers[0].paint).toEqual({
      "background-color": "#16242a",
    });
  } finally {
    document.documentElement.style.removeProperty("--gs-map-land");
  }
});

test("le fond vierge est rendu en ligne, sans URL (export statique, desktop)", () => {
  const style = resolveBasemapStyle(BLANK_BASEMAP.style);
  expect(typeof style).toBe("object");
  if (typeof style === "object") {
    expect(style.sources).toEqual({});
    expect(style.layers.map((l) => l.type)).toEqual(["background"]);
  }
});
