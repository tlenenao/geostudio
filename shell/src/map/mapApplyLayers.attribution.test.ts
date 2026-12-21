// SPDX-License-Identifier: Apache-2.0
import type * as maplibregl from "maplibre-gl";
import { expect, test } from "vitest";
import type { MapLayer } from "../api/types";
import { MockMap } from "../test/MockMaplibreMap";
import { applyLayers } from "./mapApplyLayers";

function sourceOf(tilesUrl: string) {
  const map = new MockMap({ style: "x", center: [0, 0], zoom: 1 } as MockMap["opts"]);
  const layer: MapLayer = { id: "r", title: "r", visible: true, kind: "raster", tilesUrl };
  applyLayers(
    map as unknown as maplibregl.Map,
    [layer],
    new Set(),
    new Map(),
    new Map(),
    () => {},
    () => {},
    undefined,
  );
  return (map.getSource("r") as unknown as { spec: { attribution?: string } }).spec;
}

test("UX-16 : une couche raster Géoplateforme porte l'attribution © IGN, une autre non", () => {
  expect(sourceOf("https://data.geopf.fr/wmts?x={z}").attribution).toBe("© IGN");
  expect(sourceOf("https://tiles.example/{z}/{x}/{y}.png").attribution).toBeUndefined();
});
