// SPDX-License-Identifier: Apache-2.0
// SHELL-01 : une carte 2D ne doit jamais évaluer le module deck.gl. Fichier séparé de
// MapView.*.test.tsx : le cache de modules est partagé entre les tests d'un même fichier.
import { render, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, test, vi } from "vitest";
import type { MapConfig } from "../api/types";
import { mapInstances } from "../test/MockMaplibreMap";
import { overlayInstances } from "../test/MockDeckgl";

const deck = vi.hoisted(() => ({ loads: 0 }));

vi.mock("maplibre-gl", async () => {
  const { MockMap } = await import("../test/MockMaplibreMap");
  class ScaleControl {
    constructor(public opts: unknown) {}
  }
  return { Map: MockMap, ScaleControl, setWorkerUrl: () => {} };
});
vi.mock("./mapDeckOverlay", async (importOriginal) => {
  deck.loads += 1;
  return importOriginal();
});
vi.mock("@deck.gl/mapbox", async () => {
  const { MockMapboxOverlay } = await import("../test/MockDeckgl");
  return { MapboxOverlay: MockMapboxOverlay };
});
vi.mock("@deck.gl/aggregation-layers", async () => {
  const { HeatmapLayer, HexagonLayer } = await import("../test/MockDeckgl");
  return { HeatmapLayer, HexagonLayer };
});
vi.mock("@deck.gl/layers", async () => {
  const { ColumnLayer } = await import("../test/MockDeckgl");
  return { ColumnLayer };
});
vi.mock("@deck.gl/geo-layers", async () => {
  const { Tile3DLayer } = await import("../test/MockDeckgl");
  return { Tile3DLayer };
});
vi.mock("@loaders.gl/3d-tiles", async () => {
  const { Tiles3DLoader } = await import("../test/MockLoadersGl");
  return { Tiles3DLoader };
});

const { MapView } = await import("./MapView");

const base: MapConfig = {
  basemap: { style: "https://demotiles.maplibre.org/style.json" },
  view: { center: [2, 46], zoom: 5 },
  layers: [],
};

beforeEach(() => {
  mapInstances.length = 0;
  overlayInstances.length = 0;
});

// Ordre voulu : le cache de modules est partagé, un module déjà chargé ne se recompte pas.
describe("chargement de deck.gl", { shuffle: false }, () => {
  test("une carte 2D sans couche deck ni tiles3d n'évalue jamais le module deck.gl", async () => {
    render(<MapView config={base} />);
    expect(mapInstances).toHaveLength(1);
    // Laisse passer une éventuelle promesse d'import dynamique.
    await new Promise((r) => setTimeout(r, 0));
    expect(deck.loads).toBe(0);
    expect(overlayInstances).toHaveLength(0);
  });

  test("une couche deck visible charge le module puis monte l'overlay entrelacé", async () => {
    const cfg: MapConfig = {
      ...base,
      layers: [
        { id: "h", title: "H", visible: true, kind: "deck", deckType: "heatmap", dataUrl: "d" },
      ],
    };
    render(<MapView config={cfg} />);
    await waitFor(() => expect(overlayInstances).toHaveLength(1));
    expect(deck.loads).toBe(1);
    expect(overlayInstances[0].constructorProps).toMatchObject({ interleaved: true });
    expect(mapInstances[0].controls).toContain(overlayInstances[0]);
    expect(overlayInstances[0].props.layers[0].deckType).toBe("HeatmapLayer");
  });
});
