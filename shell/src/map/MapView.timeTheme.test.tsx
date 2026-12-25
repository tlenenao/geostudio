// SPDX-License-Identifier: Apache-2.0
import { act, render } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { MapConfig } from "../api/types";
import { mapInstances } from "../test/MockMaplibreMap";
import { overlayInstances } from "../test/MockDeckgl";
import { installImageDecodeStub } from "../test/imageDecodeStub";
import { config, tiled } from "./MapView.testUtils";

vi.mock("maplibre-gl", async () => {
  const { MockMap } = await import("../test/MockMaplibreMap");
  class ScaleControl {
    constructor(public opts: unknown) {}
  }
  return { Map: MockMap, ScaleControl, setWorkerUrl: () => {} };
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

beforeEach(() => {
  mapInstances.length = 0;
  overlayInstances.length = 0;
});

let imageStub: ReturnType<typeof installImageDecodeStub> | undefined;
afterEach(() => {
  imageStub?.restore();
  imageStub = undefined;
  vi.unstubAllGlobals();
});

// REV-304 : la fenêtre temporelle filtre les couches `vector` déclarant un
// `timeField` par setFilter (jamais en recréant sources et couches).
test("timeRange filters a vector layer with timeField through setFilter, without rebuilding", () => {
  const cfg = tiled({ geometryKind: "polygon", timeField: "date" });
  const { rerender } = render(
    <MapView config={cfg} timeRange={{ from: "2024-01-01", to: "2024-01-07" }} />,
  );
  const map = mapInstances[0];
  const filterOf = () => (map.getLayer("communes") as { filter?: unknown[] }).filter;
  expect(filterOf()).toEqual([
    "all",
    expect.anything(),
    [
      "all",
      [">=", ["get", "date"], "2024-01-01"],
      ["<=", ["get", "date"], "2024-01-07T23:59:59.999999"],
    ],
  ]);
  const source = map.getSource("communes");

  rerender(<MapView config={cfg} timeRange={{ from: "2024-01-08", to: "2024-01-14" }} />);
  expect(JSON.stringify(filterOf())).toContain("2024-01-14");
  expect(JSON.stringify(filterOf())).not.toContain("2024-01-07");
  // Pas de reconstruction : même source, pas de second filtre empilé.
  expect(map.getSource("communes")).toBe(source);
  expect(filterOf()).toHaveLength(3);

  rerender(<MapView config={cfg} timeRange={null} />);
  expect(JSON.stringify(filterOf())).not.toContain("date");
});

// AUD-049 : les couches d'effet lisent la même source : elles suivent la fenêtre.
test("timeRange filters the effect sublayers too (shadow/bloom)", () => {
  const cfg = tiled({
    geometryKind: "point",
    timeField: "date",
    symbology: { effects: { shadow: true, bloom: true } },
  });
  render(<MapView config={cfg} timeRange={{ from: "2024-01-01", to: "2024-01-07" }} />);
  const map = mapInstances[0];
  for (const id of ["communes__fx_shadow", "communes__fx_bloom"]) {
    const filter = (map.getLayer(id) as { filter?: unknown }).filter;
    expect(JSON.stringify(filter)).toContain("2024-01-07T23:59:59.999999");
  }
});

// AUD-049 : couche GeoJSON à pkColumn texte : la sélection (onFeatureClick) fonctionne
// via properties[pkColumn] (pas de promoteId : une PK absente des propriétés ferait perdre
// l'id GeoJSON top-level, cf. e2e analytics-context SP-14h).
test("a feature layer with a text pkColumn emits onFeatureClick from the property", () => {
  const onFeatureClick = vi.fn();
  const cfg: MapConfig = {
    ...config,
    layers: [
      {
        id: "a",
        title: "A",
        visible: true,
        kind: "feature",
        url: "https://fs/a",
        pkColumn: "uid",
      },
    ],
  };
  render(<MapView config={cfg} onFeatureClick={onFeatureClick} />);
  const map = mapInstances[0];
  expect(map.getSource("a")).not.toMatchObject({ spec: { promoteId: expect.anything() } });
  map.fireOnLayer("click", "a", {
    features: [{ properties: { uid: "abc-1" }, geometry: { type: "Point", coordinates: [1, 2] } }],
  });
  expect(onFeatureClick).toHaveBeenCalledWith(
    expect.objectContaining({ id: "abc-1" }),
    expect.anything(),
  );
});

// REV-304 : les cellules `__agg` n'ont pas de champ temporel : masquées pendant la fenêtre,
// rétablies (filtre d'origine) à sa levée.
test("timeRange masks the precomputed aggregate cells and restores them afterwards", () => {
  const cfg = tiled({ geometryKind: "point", timeField: "date" });
  const { rerender } = render(<MapView config={cfg} />);
  const map = mapInstances[0];
  const aggFilter = () => (map.getLayer("communes__agg") as { filter?: unknown }).filter;
  const original = aggFilter();
  rerender(<MapView config={cfg} timeRange={{ from: "2024-01-01", to: "2024-01-07" }} />);
  expect(aggFilter()).toEqual(["==", 1, 0]);
  rerender(<MapView config={cfg} timeRange={null} />);
  expect(aggFilter()).toEqual(original);
});

// REV-285 (e) : surbrillance et cellules agrégées suivent la bascule
// clair/sombre par setPaintProperty, sans recréer carte, sources ni couches.
test("theme switch repaints the highlight and aggregate layers in place", async () => {
  const { unmount } = render(<MapView config={tiled({ geometryKind: "point" })} />);
  const map = mapInstances[0];
  const paintOf = (id: string) =>
    (map.getLayer(id) as unknown as { paint: Record<string, unknown> }).paint;
  const source = map.getSource("communes");
  document.documentElement.style.setProperty("--gs-danger", "#010203");
  document.documentElement.style.setProperty("--gs-accent", "#040506");
  document.documentElement.dataset.theme = "dark";
  await new Promise((r) => setTimeout(r, 0));
  try {
    expect(paintOf("__highlight__")["line-color"]).toBe("#010203");
    expect(paintOf("communes__agg")["circle-color"]).toBe("#040506");
    expect(mapInstances).toHaveLength(1);
    expect(map.getSource("communes")).toBe(source);
    unmount();
    document.documentElement.style.setProperty("--gs-danger", "#070809");
    document.documentElement.dataset.theme = "light";
    await new Promise((r) => setTimeout(r, 0));
    expect(paintOf("__highlight__")["line-color"]).toBe("#010203"); // désabonné
  } finally {
    document.documentElement.style.removeProperty("--gs-danger");
    document.documentElement.style.removeProperty("--gs-accent");
    delete document.documentElement.dataset.theme;
  }
});

test("theme switch keeps an aggregate color fixed by the app theme primary", async () => {
  render(
    <MapView config={tiled({ geometryKind: "point" })} themeColors={{ primary: "#aa0000" }} />,
  );
  const map = mapInstances[0];
  document.documentElement.style.setProperty("--gs-accent", "#040506");
  document.documentElement.dataset.theme = "dark";
  await new Promise((r) => setTimeout(r, 0));
  try {
    const agg = map.getLayer("communes__agg") as unknown as { paint: Record<string, unknown> };
    expect(agg.paint["circle-color"]).toBe("#aa0000");
  } finally {
    document.documentElement.style.removeProperty("--gs-accent");
    delete document.documentElement.dataset.theme;
  }
});

test("a vector layer without timeField is left alone by timeRange", () => {
  const cfg = tiled({ geometryKind: "polygon" });
  render(<MapView config={cfg} timeRange={{ from: "2024-01-01", to: "2024-01-07" }} />);
  const layer = mapInstances[0].getLayer("communes") as { filter?: unknown };
  expect(JSON.stringify(layer.filter)).not.toContain("2024-01-01");
});

// ARC-17 : effets (couches « dessous ») et Dot Density.
test("effets : ombre et halo posés avant la couche principale, sans handler de clic", () => {
  render(
    <MapView
      config={tiled({
        geometryKind: "point",
        popup: { titleField: "nom" },
        symbology: { effects: { shadow: true, bloom: true } },
      })}
    />,
  );
  const map = mapInstances[0];
  expect(map.getLayer("communes__fx_shadow")).toMatchObject({ type: "circle", source: "communes" });
  expect(map.getLayer("communes__fx_bloom")).toMatchObject({
    type: "circle",
    paint: { "circle-blur": 1 },
  });
  expect(map.layerHandlers["click:communes__fx_bloom"] ?? []).toHaveLength(0);
});

test("effets : retirer la couche retire aussi ses couches d'effet", () => {
  const { rerender } = render(
    <MapView
      config={tiled({ geometryKind: "polygon", symbology: { effects: { blend: true } } })}
    />,
  );
  expect(mapInstances[0].getLayer("communes__fx_blend")).toBeDefined();
  rerender(<MapView config={config} />);
  expect(mapInstances[0].getLayer("communes__fx_blend")).toBeUndefined();
  expect(mapInstances[0].getSource("communes")).toBeUndefined();
});

test("Dot Density : idle génère les points dans la source dédiée", async () => {
  render(
    <MapView
      config={tiled({
        geometryKind: "polygon",
        pkColumn: "code",
        symbology: {
          advanced: { kind: "dotDensity", field: "pop", valuePerDot: 10, color: "#112233" },
        },
      })}
    />,
  );
  const map = mapInstances[0];
  expect(map.getLayer("communes__dots")).toMatchObject({ type: "circle" });
  map.sourceFeatures["communes"] = [
    {
      id: 1,
      properties: { pop: 50 },
      geometry: {
        type: "Polygon",
        coordinates: [
          [
            [0, 0],
            [1, 0],
            [1, 1],
            [0, 1],
            [0, 0],
          ],
        ],
      },
    },
  ];
  act(() => map.fire("idle"));
  await vi.waitFor(() => {
    const src = map.getSource("communes__dotsrc") as { spec: { data?: { features: unknown[] } } };
    expect(src.spec.data?.features).toHaveLength(5);
  });
});
