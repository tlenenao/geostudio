// SPDX-License-Identifier: Apache-2.0
import { act, fireEvent, render, screen } from "@testing-library/react";
import { createRef } from "react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { MapConfig } from "../api/types";
import { mapInstances } from "../test/MockMaplibreMap";
import { overlayInstances } from "../test/MockDeckgl";
import { installImageDecodeStub } from "../test/imageDecodeStub";
import type { MapViewHandle } from "./MapView";
import { config } from "./MapView.testUtils";
// Chargés à la demande par MapTopLeftTools : importés ici pour ne pas dépendre de la vitesse du poste.
import "./MapMeasureSketchToolbar";
import "./MapSelectionTool";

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

function mockMatchMedia(matches: boolean) {
  vi.stubGlobal(
    "matchMedia",
    vi.fn().mockReturnValue({
      matches,
      addEventListener: () => {},
      removeEventListener: () => {},
    }),
  );
}

test("exposes an imperative flyTo that drives the map", () => {
  mockMatchMedia(false);
  const ref = createRef<MapViewHandle>();
  render(<MapView ref={ref} config={config} />);
  ref.current!.flyTo({ center: [5, 6], zoom: 12 });
  expect(mapInstances[0].flyToArgs).toContainEqual({ center: [5, 6], zoom: 12 });
});

test("D42 : bascule sur jumpTo (jamais flyTo) quand le visiteur préfère un mouvement réduit", () => {
  mockMatchMedia(true);
  const ref = createRef<MapViewHandle>();
  render(<MapView ref={ref} config={config} />);
  const map = mapInstances[0];
  const flyToSpy = vi.spyOn(map, "flyTo");
  const jumpToSpy = vi.spyOn(map, "jumpTo");
  ref.current!.flyTo({ center: [5, 6], zoom: 12 });
  expect(jumpToSpy).toHaveBeenCalledWith({ center: [5, 6], zoom: 12 });
  expect(flyToSpy).not.toHaveBeenCalled();
});

test("highlight sets the highlight source data and clears it on null", () => {
  const ref = createRef<MapViewHandle>();
  render(<MapView ref={ref} config={config} />);
  const map = mapInstances[0];
  ref.current!.highlight({ type: "Point", coordinates: [1, 2] });
  expect(map.getSource("__highlight__")).toMatchObject({
    spec: { data: { type: "Feature", geometry: { type: "Point", coordinates: [1, 2] } } },
  });
  ref.current!.highlight(null);
  expect(map.getSource("__highlight__")).toMatchObject({
    spec: { data: { type: "FeatureCollection", features: [] } },
  });
});

test("emits a feature click via onFeatureClick", () => {
  const onFeatureClick = vi.fn();
  const cfg: MapConfig = {
    ...config,
    layers: [{ id: "a", title: "A", visible: true, kind: "feature", url: "https://fs/a" }],
  };
  render(<MapView config={cfg} onFeatureClick={onFeatureClick} />);
  mapInstances[0].fireOnLayer("click", "a", {
    features: [
      { id: 7, properties: { nom: "Parc A" }, geometry: { type: "Point", coordinates: [1, 2] } },
    ],
  });
  expect(onFeatureClick).toHaveBeenCalledWith(
    {
      id: 7,
      properties: { nom: "Parc A" },
      geometry: { type: "Point", coordinates: [1, 2] },
    },
    { additive: false, layerId: "a" },
  );
});

test("sélection : clic remplace, Maj+clic compose sans popup, autre couche ignorée, surbrillance", async () => {
  const onChange = vi.fn();
  const feature = (id: string) => ({
    id,
    title: id,
    visible: true,
    kind: "feature" as const,
    url: `https://fs/${id}`,
    popup: { mode: "simple" as const, fields: [] },
  });
  const cfg = { ...config, layers: [feature("a"), feature("b")] } as unknown as MapConfig;
  const view = (ids: string[], layers = cfg) => (
    <MapView
      config={layers}
      interactiveTools
      selection={{ layerId: "a", pkColumn: "code", ids, onChange }}
    />
  );
  const { rerender } = render(view(["1"]));
  const map = mapInstances[0];
  const click = (layer: string, id: number, shiftKey = false) =>
    act(() =>
      map.fireOnLayer("click", layer, {
        features: [{ id, properties: {}, geometry: null }],
        lngLat: { lng: 1, lat: 2 },
        originalEvent: { shiftKey },
      }),
    );
  click("a", 2, true);
  expect(onChange).toHaveBeenLastCalledWith(["1", "2"]);
  expect(screen.queryByRole("dialog")).toBeNull();
  click("a", 1, true);
  expect(onChange).toHaveBeenLastCalledWith([]);
  click("a", 2);
  expect(onChange).toHaveBeenLastCalledWith(["2"]);
  onChange.mockClear();
  click("b", 5);
  expect(onChange).not.toHaveBeenCalled();
  // Un clic de mesure ne touche pas la sélection.
  fireEvent.click(await screen.findByRole("button", { name: "Mesurer" }));
  click("a", 5);
  expect(onChange).not.toHaveBeenCalled();
  expect(JSON.stringify(map.getFilter("__selection__line"))).toContain('["literal",["1"]]');
  // Reconstruction des couches : la surbrillance suit ; sélection vide : elle disparaît.
  rerender(view(["1"], { ...cfg, layers: [feature("a")] } as unknown as MapConfig));
  expect(map.getLayer("__selection__point")).toMatchObject({ source: "a" });
  rerender(view([]));
  expect(map.getLayer("__selection__line")).toBeUndefined();
});

test("does nothing when a click event carries no features", () => {
  const onFeatureClick = vi.fn();
  const cfg: MapConfig = {
    ...config,
    layers: [{ id: "a", title: "A", visible: true, kind: "feature", url: "https://fs/a" }],
  };
  render(<MapView config={cfg} onFeatureClick={onFeatureClick} />);
  mapInstances[0].fireOnLayer("click", "a", { features: [] });
  expect(onFeatureClick).not.toHaveBeenCalled();
});

test("ignores a clicked feature with no id", () => {
  const onFeatureClick = vi.fn();
  const cfg: MapConfig = {
    ...config,
    layers: [{ id: "a", title: "A", visible: true, kind: "feature", url: "https://fs/a" }],
  };
  render(<MapView config={cfg} onFeatureClick={onFeatureClick} />);
  mapInstances[0].fireOnLayer("click", "a", {
    features: [{ properties: { nom: "Parc A" }, geometry: null }],
  });
  expect(onFeatureClick).not.toHaveBeenCalled();
});

test("calls onReady once the map fires 'idle'", () => {
  const onReady = vi.fn();
  render(<MapView config={config} onReady={onReady} />);
  const map = mapInstances[0];
  map.fire("idle");
  expect(onReady).toHaveBeenCalledTimes(1);
});

test("does not call onReady before 'idle' fires", () => {
  const onReady = vi.fn();
  render(<MapView config={config} onReady={onReady} />);
  expect(onReady).not.toHaveBeenCalled();
});

test("only calls onReady once even if 'idle' fires again (map.once semantics)", () => {
  const onReady = vi.fn();
  render(<MapView config={config} onReady={onReady} />);
  const map = mapInstances[0];
  map.fire("idle");
  map.fire("idle");
  expect(onReady).toHaveBeenCalledTimes(1);
});

test("fitBounds calls the underlying MapLibre fitBounds with the given bbox", () => {
  const ref = createRef<MapViewHandle>();
  render(<MapView ref={ref} config={config} />);
  ref.current?.fitBounds([1, 10, 3, 20], { padding: 40, maxZoom: 14 });
  const map = mapInstances[0];
  expect(map.fitBoundsArgs).toHaveLength(1);
  expect(map.fitBoundsArgs[0]).toEqual({
    bounds: [
      [1, 10],
      [3, 20],
    ],
    opts: { padding: 40, maxZoom: 14 },
  });
});

test("detaches the old layer's click handler when config.layers replaces it", () => {
  const onFeatureClick = vi.fn();
  const first: MapConfig = {
    ...config,
    layers: [{ id: "a", title: "A", visible: true, kind: "feature", url: "https://fs/a" }],
  };
  const { rerender } = render(<MapView config={first} onFeatureClick={onFeatureClick} />);
  const map = mapInstances[0];
  const second: MapConfig = {
    ...config,
    layers: [{ id: "b", title: "B", visible: true, kind: "feature", url: "https://fs/b" }],
  };
  rerender(<MapView config={second} onFeatureClick={onFeatureClick} />);
  map.fireOnLayer("click", "a", { features: [{ id: 1, properties: {}, geometry: null }] });
  expect(onFeatureClick).not.toHaveBeenCalled();
  map.fireOnLayer("click", "b", { features: [{ id: 2, properties: {}, geometry: null }] });
  expect(onFeatureClick).toHaveBeenCalledWith(
    { id: 2, properties: {}, geometry: null },
    { additive: false, layerId: "b" },
  );
});

test("initializes the map with pitch and bearing from the view", () => {
  const cfg: MapConfig = {
    ...config,
    view: { center: [2.35, 48.85], zoom: 5, pitch: 30, bearing: 120 },
  };
  render(<MapView config={cfg} />);
  expect(mapInstances[0].opts.pitch).toBe(30);
  expect(mapInstances[0].opts.bearing).toBe(120);
});

test("defaults pitch and bearing to 0 when absent from the view", () => {
  render(<MapView config={config} />);
  expect(mapInstances[0].opts.pitch).toBe(0);
  expect(mapInstances[0].opts.bearing).toBe(0);
});

test("résultat d'analyse : posé au-dessus sans reconstruire les couches, remplacé puis retiré", () => {
  const layer = {
    id: "a",
    title: "A",
    visible: true,
    kind: "feature" as const,
    url: "https://fs/a",
  };
  const cfg = { ...config, layers: [layer] } as MapConfig;
  const data = { type: "FeatureCollection" as const, features: [] };
  const result = (n: number) => ({ ...layer, id: `r${n}`, url: "", data });
  const { rerender } = render(<MapView config={cfg} resultLayer={result(1)} />);
  const map = mapInstances[0];
  expect(map.getSource("r1")).toMatchObject({ spec: { data } });
  const base = map.getSource("a");
  rerender(<MapView config={cfg} resultLayer={result(2)} />);
  expect(map.getSource("r1")).toBeUndefined();
  expect(map.getLayer("r2")).toBeTruthy();
  expect(map.getSource("a")).toBe(base);
  // Reconstruction des couches de la config : le résultat repasse au-dessus.
  const next = { ...config, layers: [layer, { ...layer, id: "b" }] } as MapConfig;
  rerender(<MapView config={next} resultLayer={result(2)} />);
  const order = map.getStyle().layers.map((l: { id: string }) => l.id);
  expect(order.indexOf("r2")).toBeGreaterThan(order.indexOf("b"));
  rerender(<MapView config={next} />);
  expect(map.getSource("r2")).toBeUndefined();
});
