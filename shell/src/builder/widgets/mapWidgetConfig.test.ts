// SPDX-License-Identifier: Apache-2.0
import { describe, expect, test } from "vitest";
import type { MapConfig, MapLayer } from "../../api/types";
import {
  composeWidgetMapConfig,
  hasInlineMapSettings,
  inlineMapConfig,
  legendLayersOf,
  mapItemIdsOf,
  textKeyedData,
} from "./mapWidgetConfig";

const vector = (id: string, collectionId: string): MapLayer =>
  ({
    id,
    title: id,
    visible: true,
    kind: "vector",
    tilesUrl: "t",
    sourceLayer: "s",
    collectionId,
  }) as MapLayer;
const base: MapConfig = {
  basemap: { style: "s.json" },
  view: { center: [4.8, 45.7], zoom: 9 },
  layers: [vector("a", "c1"), vector("b", "c2")],
};

describe("config du widget carte (D13)", () => {
  test("la superposition remplace la couche de la même collection, garde les autres", () => {
    const overlay = { ...vector("ds-x", "c1"), kind: "feature", url: "u" } as MapLayer;
    const out = composeWidgetMapConfig(base, overlay);
    expect(out.layers.map((l) => l.id)).toEqual(["b", "ds-x"]);
    expect(out.view).toEqual(base.view);
  });

  test("sans superposition, la carte est rendue telle quelle", () => {
    expect(composeWidgetMapConfig(base, null)).toEqual(base);
  });

  test("détection et lecture des réglages inline hérités", () => {
    expect(hasInlineMapSettings({ dataSourceId: "ds" })).toBe(false);
    expect(hasInlineMapSettings({ zoom: 8 })).toBe(true);
    const cfg = inlineMapConfig({ zoom: 8, basemapStyle: "x.json" }, "fallback.json");
    expect(cfg.basemap.style).toBe("x.json");
    expect(cfg.view).toMatchObject({ center: [2.4, 46.6], zoom: 8 });
  });

  test("la légende de la page lit les couches de la carte référencée", () => {
    const items = [{ id: "w", widget: "map", x: 0, y: 0, w: 1, h: 1, props: { mapItemId: "m1" } }];
    expect(legendLayersOf(items as never, { m1: base }).map((l) => l.id)).toEqual(["a", "b"]);
  });
});

test("mapItemIdsOf suit pages et widgets imbriqués, sans doublon", () => {
  const map = (id: string, ref: unknown) => ({ id, widget: "map", props: { mapItemId: ref } });
  const config = {
    layout: {
      items: [map("a", "m1"), { id: "modal", widget: "modal", props: { items: [map("b", "m2")] } }],
    },
    pages: [{ layout: { items: [map("c", "m1"), map("d", ""), map("e", 3)] } }],
  };
  expect(mapItemIdsOf(config)).toEqual(["m1", "m2"]);
});

test("textKeyedData : clé texte portée en attribut, rien pour des clés numériques", () => {
  const rec = (id: string | number) => ({
    id,
    properties: { nom: "x" },
    geometry: { type: "Point", coordinates: [1, 2] },
  });
  expect(textKeyedData([rec(1), rec("2")], "gid")).toBeNull();
  expect(textKeyedData([rec("01001")], undefined)).toBeNull();
  const fc = textKeyedData([rec("01001"), { id: "2A004", properties: {} }], "insee");
  expect(fc?.features).toEqual([
    {
      type: "Feature",
      id: "01001",
      properties: { nom: "x", insee: "01001" },
      geometry: { type: "Point", coordinates: [1, 2] },
    },
  ]);
});
