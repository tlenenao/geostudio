// SPDX-License-Identifier: Apache-2.0
import { render, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { MapConfig, MapLayer } from "../api/types";
import { mapInstances } from "../test/MockMaplibreMap";
import { overlayInstances } from "../test/MockDeckgl";
import { installImageDecodeStub } from "../test/imageDecodeStub";
import { config, waitForDeckOverlay } from "./MapView.testUtils";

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

test("initializes a MapLibre map with the basemap and view", () => {
  render(<MapView config={config} />);
  expect(mapInstances).toHaveLength(1);
  expect(mapInstances[0].opts.style).toBe("https://demotiles.maplibre.org/style.json");
  expect(mapInstances[0].opts.center).toEqual([2.35, 48.85]);
  expect(mapInstances[0].opts.zoom).toBe(5);
});

test("ARC-16 : monte une échelle graphique seulement avec showScaleBar", () => {
  const scaleControls = () =>
    (mapInstances[0].controls as { opts?: unknown }[]).filter(
      (c) => c.constructor.name === "ScaleControl",
    );
  const { unmount } = render(<MapView config={config} />);
  expect(scaleControls()).toHaveLength(0);
  unmount();
  mapInstances.length = 0;
  render(<MapView config={config} showScaleBar />);
  expect(scaleControls()).toHaveLength(1);
});

test("F07 : gestes coopératifs transmis à MapLibre, aide traduite", () => {
  type Opts = { cooperativeGestures: boolean; locale: Record<string, string> };
  const { unmount } = render(<MapView config={config} />);
  expect((mapInstances[0].opts as unknown as Opts).cooperativeGestures).toBe(false);
  unmount();
  mapInstances.length = 0;
  render(<MapView config={config} cooperativeGestures />);
  const opts = mapInstances[0].opts as unknown as {
    cooperativeGestures: boolean;
    locale: Record<string, string>;
  };
  expect(opts.cooperativeGestures).toBe(true);
  expect(opts.locale["CooperativeGesturesHandler.MobileHelpText"]).toBe(
    "Utilisez deux doigts pour déplacer la carte",
  );
});

test("removes the map on unmount", () => {
  const { unmount } = render(<MapView config={config} />);
  const map = mapInstances[0];
  unmount();
  expect(map.removed).toBe(true);
});

test("adds a vector source and fill layer for a vector layer", () => {
  const cfg: MapConfig = {
    ...config,
    layers: [
      {
        id: "communes",
        title: "Communes",
        visible: true,
        kind: "vector",
        tilesUrl: "https://martin/communes/{z}/{x}/{y}",
        sourceLayer: "communes",
        geometryKind: "polygon",
      },
    ],
  };
  render(<MapView config={cfg} />);
  const map = mapInstances[0];
  expect(map.getSource("communes")).toMatchObject({
    spec: { type: "vector", tiles: ["https://martin/communes/{z}/{x}/{y}"] },
  });
  expect(map.getLayer("communes")).toMatchObject({
    type: "fill",
    source: "communes",
    "source-layer": "communes",
  });
});

test("adds an aggregate circle layer and keeps data layers off aggregated cells", () => {
  const cfg: MapConfig = {
    ...config,
    layers: [
      {
        id: "communes",
        title: "Communes",
        visible: true,
        kind: "vector",
        tilesUrl: "https://martin/communes/{z}/{x}/{y}",
        sourceLayer: "communes",
        geometryKind: "point",
      },
    ],
  };
  render(<MapView config={cfg} />);
  const map = mapInstances[0];
  expect(map.getLayer("communes__agg")).toMatchObject({
    type: "circle",
    filter: ["has", "point_count"],
  });
  expect(map.getLayer("communes")).toMatchObject({ filter: ["!", ["has", "point_count"]] });
});

test("skips non-visible and deck layers", () => {
  const cfg: MapConfig = {
    ...config,
    layers: [
      { id: "hidden", title: "H", visible: false, kind: "raster", tilesUrl: "u" },
      { id: "deck1", title: "D", visible: true, kind: "deck", deckType: "heatmap", dataUrl: "d" },
      {
        id: "ras",
        title: "R",
        visible: true,
        kind: "raster",
        tilesUrl: "https://titiler/{z}/{x}/{y}.png",
        opacity: 0.5,
      },
    ],
  };
  render(<MapView config={cfg} />);
  const map = mapInstances[0];
  expect(map.getLayer("hidden")).toBeUndefined();
  expect(map.getLayer("deck1")).toBeUndefined();
  expect(map.getLayer("ras")).toMatchObject({ type: "raster", paint: { "raster-opacity": 0.5 } });
});

test("re-applies layers when config.layers changes", () => {
  const first: MapConfig = {
    ...config,
    layers: [{ id: "a", title: "A", visible: true, kind: "feature", url: "https://fs/a" }],
  };
  const { rerender } = render(<MapView config={first} />);
  const map = mapInstances[0];
  expect(map.getLayer("a")).toBeDefined();

  const second: MapConfig = {
    ...config,
    layers: [{ id: "b", title: "B", visible: true, kind: "feature", url: "https://fs/b" }],
  };
  rerender(<MapView config={second} />);
  expect(map.getLayer("a")).toBeUndefined();
  expect(map.getLayer("b")).toMatchObject({ type: "fill", source: "b" });
  expect(map.getSource("b")).toMatchObject({ spec: { type: "geojson", data: "https://fs/b" } });
});

test("re-applies layers even while the style has tiles in flight", () => {
  // Same hazard as the terrain effect: the gate must be "the style finished
  // its initial load", not "nothing is loading right now".
  const first: MapConfig = {
    ...config,
    layers: [{ id: "a", title: "A", visible: true, kind: "feature", url: "https://fs/a" }],
  };
  const { rerender } = render(<MapView config={first} />);
  const map = mapInstances[0];
  map.styleSettled = false;
  const second: MapConfig = {
    ...config,
    layers: [{ id: "b", title: "B", visible: true, kind: "feature", url: "https://fs/b" }],
  };
  rerender(<MapView config={second} />);
  expect(map.getLayer("a")).toBeUndefined();
  expect(map.getLayer("b")).toBeDefined();
});

// ARC-01 : clustering de points d'une couche GeoJSON.
const clusterCfg = (cluster: Extract<MapLayer, { kind: "feature" }>["cluster"]): MapConfig => ({
  ...config,
  layers: [
    {
      id: "pts",
      title: "Points",
      visible: true,
      kind: "feature",
      url: "https://fs/pts",
      renderAs: "circle",
      cluster,
    },
  ],
});

test("cluster: the GeoJSON source is clustered and cluster/count layers are added", () => {
  render(<MapView config={clusterCfg({ radius: 60, maxZoom: 12 })} />);
  const map = mapInstances[0];
  expect(map.getSource("pts")?.spec).toMatchObject({
    type: "geojson",
    cluster: true,
    clusterRadius: 60,
    clusterMaxZoom: 12,
  });
  // Les points individuels excluent les clusters ; les clusters ont leur couche.
  expect(map.getLayer("pts")).toMatchObject({ filter: ["!", ["has", "point_count"]] });
  expect(map.getLayer("pts__cluster")).toMatchObject({
    type: "circle",
    filter: ["has", "point_count"],
  });
  expect(map.getLayer("pts__cluster_count")).toMatchObject({ type: "symbol" });
});

test("cluster: defaults radius 50 / maxZoom 14, label:false omits the count layer", () => {
  render(<MapView config={clusterCfg({ label: false })} />);
  const map = mapInstances[0];
  expect(map.getSource("pts")?.spec).toMatchObject({ clusterRadius: 50, clusterMaxZoom: 14 });
  expect(map.getLayer("pts__cluster")).toBeDefined();
  expect(map.getLayer("pts__cluster_count")).toBeUndefined();
});

test("cluster: no cluster option leaves a plain source (non-regression)", () => {
  render(<MapView config={clusterCfg(undefined)} />);
  const map = mapInstances[0];
  expect(map.getSource("pts")?.spec).not.toHaveProperty("cluster");
  expect(map.getLayer("pts")).not.toHaveProperty("filter");
  expect(map.getLayer("pts__cluster")).toBeUndefined();
});

test("cluster: ignored when the layer is not rendered as circles", () => {
  const cfg = clusterCfg({});
  (cfg.layers[0] as { renderAs?: string }).renderAs = "fill";
  render(<MapView config={cfg} />);
  expect(mapInstances[0].getSource("pts")?.spec).not.toHaveProperty("cluster");
});

test("cluster: clicking a cluster eases the camera to its expansion zoom", async () => {
  render(<MapView config={clusterCfg({})} />);
  const map = mapInstances[0];
  map.fireOnLayer("click", "pts__cluster", {
    features: [
      { properties: { cluster_id: 3 }, geometry: { type: "Point", coordinates: [2, 47] } },
    ],
    lngLat: { lng: 2, lat: 47 },
  });
  await waitFor(() => expect(map.easeToArgs).toEqual([{ center: [2, 47], zoom: 7 }]));
});

test("cluster: toggling cluster off removes the cluster layers on the next apply", () => {
  const { rerender } = render(<MapView config={clusterCfg({})} />);
  const map = mapInstances[0];
  expect(map.getLayer("pts__cluster")).toBeDefined();
  rerender(<MapView config={clusterCfg(undefined)} />);
  expect(map.getLayer("pts__cluster")).toBeUndefined();
  expect(map.getLayer("pts__cluster_count")).toBeUndefined();
});

test('renders a circle layer for a feature layer with renderAs "circle"', () => {
  const cfg: MapConfig = {
    ...config,
    layers: [
      {
        id: "pts",
        title: "Points",
        visible: true,
        kind: "feature",
        url: "https://fs/pts",
        renderAs: "circle",
        paint: { "circle-color": "#111" },
      },
    ],
  };
  render(<MapView config={cfg} />);
  const map = mapInstances[0];
  expect(map.getLayer("pts")).toMatchObject({
    type: "circle",
    source: "pts",
    paint: { "circle-color": "#111" },
  });
});

test('renders a line layer for a feature layer with renderAs "line"', () => {
  const cfg: MapConfig = {
    ...config,
    layers: [
      {
        id: "lns",
        title: "Lignes",
        visible: true,
        kind: "feature",
        url: "https://fs/lns",
        renderAs: "line",
      },
    ],
  };
  render(<MapView config={cfg} />);
  const map = mapInstances[0];
  expect(map.getLayer("lns")).toMatchObject({ type: "line", source: "lns" });
});

test("defaults a feature layer to fill when renderAs is not set", () => {
  const cfg: MapConfig = {
    ...config,
    layers: [
      { id: "poly", title: "Polygones", visible: true, kind: "feature", url: "https://fs/poly" },
    ],
  };
  render(<MapView config={cfg} />);
  expect(mapInstances[0].getLayer("poly")).toMatchObject({ type: "fill", source: "poly" });
});

test("a layer with symbology renders paint compiled from its frozen domain, ignoring any stale raw paint", () => {
  const layer: MapLayer = {
    id: "l1",
    title: "Communes",
    visible: true,
    kind: "feature",
    url: "u",
    paint: { "fill-color": "#000000" }, // stale/irrelevant once symbology is present
    symbology: {
      color: {
        field: "pop",
        mode: "numeric",
        palette: "sequential-blue",
        domain: { kind: "numeric", min: 0, max: 100 },
        computedAt: "2026-08-23T00:00:00Z",
      },
    },
  };
  const cfg: MapConfig = { ...config, layers: [layer] };
  render(<MapView config={cfg} />);
  expect(mapInstances[0].getLayer("l1")).toMatchObject({
    type: "fill",
    source: "l1",
    paint: {
      "fill-color": ["interpolate", ["linear"], ["get", "pop"], 0, "#dbeafe", 100, "#1e3a8a"],
    },
  });
});

test("reports view changes on moveend", () => {
  const onViewChange = vi.fn();
  render(<MapView config={config} onViewChange={onViewChange} />);
  mapInstances[0].fire("moveend");
  expect(onViewChange).toHaveBeenCalledWith({
    center: [2.35, 48.85],
    zoom: 5,
    bbox: [0, 0, 0, 0],
    pitch: 0,
    bearing: 0,
  });
});

test("onViewChange includes the current bbox from the map bounds", () => {
  const onViewChange = vi.fn();
  render(<MapView config={config} onViewChange={onViewChange} />);
  mapInstances[0].bounds = [
    [1, 2],
    [3, 4],
  ];
  mapInstances[0].fire("moveend");
  expect(onViewChange).toHaveBeenCalledWith({
    center: [2.35, 48.85],
    zoom: 5,
    bbox: [1, 2, 3, 4],
    pitch: 0,
    bearing: 0,
  });
});

test("onViewChange reports the map's current pitch and bearing", () => {
  const onViewChange = vi.fn();
  const cfg: MapConfig = {
    ...config,
    view: { center: [2.35, 48.85], zoom: 5, pitch: 40, bearing: 200 },
  };
  render(<MapView config={cfg} onViewChange={onViewChange} />);
  mapInstances[0].fire("moveend");
  expect(onViewChange).toHaveBeenCalledWith(expect.objectContaining({ pitch: 40, bearing: 200 }));
});

test("renders a legend of visible layers", () => {
  const cfg: MapConfig = {
    ...config,
    layers: [
      {
        id: "a",
        title: "Communes",
        visible: true,
        kind: "vector",
        tilesUrl: "u",
        sourceLayer: "c",
      },
    ],
  };
  render(<MapView config={cfg} />);
  // MapLegend renders the title
  expect(document.body.textContent).toContain("Communes");
});

test("hideLegend suppresses the built-in MapLegend", () => {
  const cfg: MapConfig = {
    ...config,
    layers: [
      {
        id: "a",
        title: "Communes",
        visible: true,
        kind: "vector",
        tilesUrl: "u",
        sourceLayer: "c",
      },
    ],
  };
  render(<MapView config={cfg} hideLegend />);
  expect(document.body.textContent).not.toContain("Communes");
});

test("mounts a Deck.gl overlay and adds a HeatmapLayer for a heatmap deck layer", async () => {
  const cfg: MapConfig = {
    ...config,
    layers: [
      {
        id: "heat",
        title: "Heat",
        visible: true,
        kind: "deck",
        deckType: "heatmap",
        dataUrl: "https://fs/points",
        props: { radiusPixels: 30 },
      },
    ],
  };
  render(<MapView config={cfg} />);
  await waitForDeckOverlay();
  const map = mapInstances[0];
  expect(map.controls).toContain(overlayInstances[0]);
  expect(overlayInstances).toHaveLength(1);
  const layers = overlayInstances[0].props.layers;
  expect(layers).toHaveLength(1);
  expect(layers[0].deckType).toBe("HeatmapLayer");
  expect(layers[0].props).toMatchObject({
    id: "heat",
    data: "https://fs/points",
    radiusPixels: 30,
  });
});

test("maps hexbin to HexagonLayer and column to ColumnLayer, excluding hidden deck layers", async () => {
  const cfg: MapConfig = {
    ...config,
    layers: [
      {
        id: "hex",
        title: "Hex",
        visible: true,
        kind: "deck",
        deckType: "hexbin",
        dataUrl: "https://fs/a",
      },
      {
        id: "col",
        title: "Col",
        visible: true,
        kind: "deck",
        deckType: "column",
        dataUrl: "https://fs/b",
      },
      {
        id: "off",
        title: "Off",
        visible: false,
        kind: "deck",
        deckType: "heatmap",
        dataUrl: "https://fs/c",
      },
    ],
  };
  render(<MapView config={cfg} />);
  await waitForDeckOverlay();
  const layers = overlayInstances[0].props.layers;
  expect(layers.map((l) => l.deckType)).toEqual(["HexagonLayer", "ColumnLayer"]);
  expect(layers.map((l) => l.props.id)).toEqual(["hex", "col"]);
});

test("isolates a failing layer and still renders the others", () => {
  const good1: MapLayer = { id: "ok1", title: "OK1", visible: true, kind: "feature", url: "u1" };
  const bad: MapLayer = { id: "bad", title: "BAD", visible: true, kind: "feature", url: "u2" };
  const good2: MapLayer = { id: "ok2", title: "OK2", visible: true, kind: "feature", url: "u3" };
  const { rerender } = render(<MapView config={{ ...config, layers: [good1] }} />);
  const map = mapInstances[0];
  map.throwOnAddLayer.add("bad");
  rerender(<MapView config={{ ...config, layers: [good1, bad, good2] }} />);
  expect(map.getLayer("ok1")).toBeDefined();
  expect(map.getLayer("ok2")).toBeDefined();
  expect(map.getLayer("bad")).toBeUndefined();
});

test("re-applies deck layers when config.layers changes", async () => {
  const first: MapConfig = {
    ...config,
    layers: [
      {
        id: "d1",
        title: "D1",
        visible: true,
        kind: "deck",
        deckType: "heatmap",
        dataUrl: "https://fs/1",
      },
    ],
  };
  const { rerender } = render(<MapView config={first} />);
  await waitForDeckOverlay();
  const overlay = overlayInstances[0];
  expect(overlay.props.layers.map((l) => l.props.id)).toEqual(["d1"]);

  const second: MapConfig = {
    ...config,
    layers: [
      {
        id: "d2",
        title: "D2",
        visible: true,
        kind: "deck",
        deckType: "column",
        dataUrl: "https://fs/2",
      },
    ],
  };
  rerender(<MapView config={second} />);
  expect(overlay.props.layers.map((l) => l.props.id)).toEqual(["d2"]);
  expect(overlay.props.layers[0].deckType).toBe("ColumnLayer");
});

test("SHELL-01 : masquer la dernière couche deck vide l'overlay déjà monté", async () => {
  const heat: MapLayer = {
    id: "h",
    title: "H",
    visible: true,
    kind: "deck",
    deckType: "heatmap",
    dataUrl: "d",
  };
  const { rerender } = render(<MapView config={{ ...config, layers: [heat] }} />);
  await waitForDeckOverlay();
  rerender(<MapView config={{ ...config, layers: [{ ...heat, visible: false }] }} />);
  expect(overlayInstances).toHaveLength(1);
  expect(overlayInstances[0].props.layers).toHaveLength(0);
});
