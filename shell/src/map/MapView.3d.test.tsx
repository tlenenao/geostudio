// SPDX-License-Identifier: Apache-2.0
import { render } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { MapConfig } from "../api/types";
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

test("mounts a Tile3DLayer for a visible tiles3d layer", async () => {
  const cfg: MapConfig = {
    ...config,
    layers: [
      {
        id: "bldg",
        title: "Bâtiments",
        visible: true,
        kind: "tiles3d",
        url: "https://example.test/tileset.json",
      },
    ],
  };
  render(<MapView config={cfg} />);
  await waitForDeckOverlay();
  const layers = overlayInstances[0].props.layers;
  expect(layers).toHaveLength(1);
  expect(layers[0].deckType).toBe("Tile3DLayer");
  expect(layers[0].props).toMatchObject({ id: "bldg", data: "https://example.test/tileset.json" });
});

test("excludes a hidden tiles3d layer from the overlay", async () => {
  const cfg: MapConfig = {
    ...config,
    layers: [
      {
        id: "bldg",
        title: "Bâtiments",
        visible: false,
        kind: "tiles3d",
        url: "https://example.test/tileset.json",
      },
    ],
  };
  render(<MapView config={cfg} />);
  // SHELL-01 : aucune couche deck/tiles3d visible, deck.gl n'est ni chargé ni monté.
  await new Promise((r) => setTimeout(r, 0));
  expect(overlayInstances).toHaveLength(0);
});

test("skips tiles3d layers in the MapLibre-native layer path", () => {
  const cfg: MapConfig = {
    ...config,
    layers: [
      {
        id: "bldg",
        title: "Bâtiments",
        visible: true,
        kind: "tiles3d",
        url: "https://example.test/tileset.json",
      },
    ],
  };
  render(<MapView config={cfg} />);
  expect(mapInstances[0].getLayer("bldg")).toBeUndefined();
});

test("shows a tiles3d layer's title in the legend", () => {
  const cfg: MapConfig = {
    ...config,
    layers: [
      {
        id: "bldg",
        title: "Bâtiments",
        visible: true,
        kind: "tiles3d",
        url: "https://example.test/tileset.json",
      },
    ],
  };
  render(<MapView config={cfg} />);
  expect(document.body.textContent).toContain("Bâtiments");
});

test("enables terrain on load when config.terrain is present", () => {
  const cfg: MapConfig = {
    ...config,
    terrain: {
      tilesUrl: "https://example.test/dem/{z}/{x}/{y}.png",
      encoding: "terrarium",
      exaggeration: 1.5,
    },
  };
  render(<MapView config={cfg} />);
  const map = mapInstances[0];
  expect(map.getSource("__terrain__")).toMatchObject({
    spec: {
      type: "raster-dem",
      tiles: ["https://example.test/dem/{z}/{x}/{y}.png"],
      encoding: "terrarium",
    },
  });
  expect(map.terrain).toEqual({ source: "__terrain__", exaggeration: 1.5 });
});

test("defaults terrain exaggeration to 1 when not specified", () => {
  const cfg: MapConfig = {
    ...config,
    terrain: { tilesUrl: "https://example.test/dem/{z}/{x}/{y}.png", encoding: "terrarium" },
  };
  render(<MapView config={cfg} />);
  expect(mapInstances[0].terrain).toEqual({ source: "__terrain__", exaggeration: 1 });
});

test("removes terrain when config.terrain is cleared", () => {
  const withTerrain: MapConfig = {
    ...config,
    terrain: { tilesUrl: "https://example.test/dem/{z}/{x}/{y}.png", encoding: "terrarium" },
  };
  const { rerender } = render(<MapView config={withTerrain} />);
  expect(mapInstances[0].terrain).not.toBeNull();
  rerender(<MapView config={{ ...config, terrain: null }} />);
  expect(mapInstances[0].terrain).toBeNull();
  expect(mapInstances[0].getSource("__terrain__")).toBeUndefined();
});

test("does not build a terrain source while the DEM URL is still blank", () => {
  // TerrainPanel emits { tilesUrl: "" } the instant the box is ticked.
  const cfg: MapConfig = {
    ...config,
    terrain: { tilesUrl: "   ", encoding: "terrarium", exaggeration: 1 },
  };
  render(<MapView config={cfg} />);
  expect(mapInstances[0].getSource("__terrain__")).toBeUndefined();
  expect(mapInstances[0].terrain).toBeNull();
});

test("picks up a terrain tilesUrl typed after the terrain was enabled, without a remount", () => {
  // Regression: the reactive [config.terrain] effect used to be gated on
  // map.isStyleLoaded(), which the blank-URL source's failing tile requests
  // kept false — so the real URL never reached MapLibre.
  const blank: MapConfig = {
    ...config,
    terrain: { tilesUrl: "", encoding: "terrarium", exaggeration: 1 },
  };
  const { rerender } = render(<MapView config={blank} />);
  const map = mapInstances[0];
  expect(map.getSource("__terrain__")).toBeUndefined();
  // Whatever else the map has in flight at this moment must not swallow the
  // author's edit.
  map.styleSettled = false;

  const typed: MapConfig = {
    ...config,
    terrain: {
      tilesUrl: "https://example.test/dem/{z}/{x}/{y}.png",
      encoding: "terrarium",
      exaggeration: 1,
    },
  };
  rerender(<MapView config={typed} />);
  expect(mapInstances).toHaveLength(1); // same map instance: no remount
  expect(map.getSource("__terrain__")).toMatchObject({
    spec: { type: "raster-dem", tiles: ["https://example.test/dem/{z}/{x}/{y}.png"] },
  });
  expect(map.terrain).toEqual({ source: "__terrain__", exaggeration: 1 });

  const changed: MapConfig = {
    ...config,
    terrain: {
      tilesUrl: "https://example.test/other/{z}/{x}/{y}.png",
      encoding: "terrarium",
      exaggeration: 2,
    },
  };
  rerender(<MapView config={changed} />);
  expect(map.getSource("__terrain__")).toMatchObject({
    spec: { tiles: ["https://example.test/other/{z}/{x}/{y}.png"] },
  });
  expect(map.terrain).toEqual({ source: "__terrain__", exaggeration: 2 });
});

test("applies terrain and a tiles3d layer together without interfering", async () => {
  const cfg: MapConfig = {
    ...config,
    layers: [
      {
        id: "bldg",
        title: "Bâtiments",
        visible: true,
        kind: "tiles3d",
        url: "https://example.test/tileset.json",
      },
    ],
    terrain: {
      tilesUrl: "https://example.test/dem/{z}/{x}/{y}.png",
      encoding: "terrarium",
      exaggeration: 1.5,
    },
  };
  render(<MapView config={cfg} />);
  await waitForDeckOverlay();
  const map = mapInstances[0];
  expect(map.getSource("__terrain__")).toMatchObject({
    spec: { type: "raster-dem", tiles: ["https://example.test/dem/{z}/{x}/{y}.png"] },
  });
  expect(map.terrain).toEqual({ source: "__terrain__", exaggeration: 1.5 });
  const layers = overlayInstances[0].props.layers;
  expect(layers).toHaveLength(1);
  expect(layers[0].deckType).toBe("Tile3DLayer");
  expect(layers[0].props).toMatchObject({ id: "bldg", data: "https://example.test/tileset.json" });
});

test("mounts the Deck.gl overlay in interleaved mode", async () => {
  const cfg: MapConfig = {
    ...config,
    layers: [
      { id: "h", title: "H", visible: true, kind: "deck", deckType: "heatmap", dataUrl: "d" },
    ],
  };
  render(<MapView config={cfg} />);
  await waitForDeckOverlay();
  expect(overlayInstances[0].constructorProps.interleaved).toBe(true);
});

function fireTilesetLoad(layerIndex = 0) {
  const layer = overlayInstances[0].props.layers[layerIndex];
  (layer.props.onTilesetLoad as () => void)();
}

test("holds onReady until a tiles3d layer's tileset has loaded", async () => {
  const onReady = vi.fn();
  const cfg: MapConfig = {
    ...config,
    layers: [
      {
        id: "bldg",
        title: "Bâtiments",
        visible: true,
        kind: "tiles3d",
        url: "https://example.test/tileset.json",
      },
    ],
  };
  render(<MapView config={cfg} onReady={onReady} />);
  await waitForDeckOverlay();
  mapInstances[0].fire("idle");
  expect(onReady).not.toHaveBeenCalled();
  fireTilesetLoad();
  expect(onReady).toHaveBeenCalledTimes(1);
});

test("does not call onReady on tileset load alone, before the map is idle", async () => {
  const onReady = vi.fn();
  const cfg: MapConfig = {
    ...config,
    layers: [
      {
        id: "bldg",
        title: "Bâtiments",
        visible: true,
        kind: "tiles3d",
        url: "https://example.test/tileset.json",
      },
    ],
  };
  render(<MapView config={cfg} onReady={onReady} />);
  await waitForDeckOverlay();
  fireTilesetLoad();
  expect(onReady).not.toHaveBeenCalled();
  mapInstances[0].fire("idle");
  expect(onReady).toHaveBeenCalledTimes(1);
});

test("waits for every visible tiles3d tileset before onReady", async () => {
  const onReady = vi.fn();
  const cfg: MapConfig = {
    ...config,
    layers: [
      { id: "a", title: "A", visible: true, kind: "tiles3d", url: "https://example.test/a.json" },
      { id: "b", title: "B", visible: true, kind: "tiles3d", url: "https://example.test/b.json" },
      {
        id: "off",
        title: "Off",
        visible: false,
        kind: "tiles3d",
        url: "https://example.test/off.json",
      },
    ],
  };
  render(<MapView config={cfg} onReady={onReady} />);
  await waitForDeckOverlay();
  mapInstances[0].fire("idle");
  fireTilesetLoad(0);
  expect(onReady).not.toHaveBeenCalled();
  fireTilesetLoad(1);
  expect(onReady).toHaveBeenCalledTimes(1);
});

test("attaches a bearer token to a hosted (/tileset3d/) tiles3d layer's requests", async () => {
  const cfg: MapConfig = {
    ...config,
    layers: [
      {
        id: "bldg",
        title: "Bâtiments",
        visible: true,
        kind: "tiles3d",
        url: "https://core.test/tileset3d/item-1/tileset.json",
      },
    ],
  };
  let token = "secret-token";
  render(
    <MapView config={cfg} getAuthToken={() => token} getCoreUrl={() => "https://core.test"} />,
  );
  await waitForDeckOverlay();
  const layers = overlayInstances[0].props.layers;
  // AUD-053 : `fetch` est une fonction qui relit le jeton à chaque requête.
  const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("{}"));
  const call = async () => {
    await (layers[0].props.loadOptions as { fetch: (u: string) => Promise<Response> }).fetch(
      "https://core.test/tileset3d/item-1/tileset.json",
    );
    return new Headers((fetchSpy.mock.calls.at(-1)?.[1] as RequestInit).headers);
  };
  expect((await call()).get("Authorization")).toBe("Bearer secret-token");
  token = "refreshed-token";
  expect((await call()).get("Authorization")).toBe("Bearer refreshed-token");
  fetchSpy.mockRestore();
});

test("a guest (share link) presents X-Share-Link-Token on a hosted tiles3d layer (AUD-053)", async () => {
  const cfg: MapConfig = {
    ...config,
    layers: [
      {
        id: "bldg",
        title: "Bâtiments",
        visible: true,
        kind: "tiles3d",
        url: "https://core.test/tileset3d/item-1/tileset.json",
      },
    ],
  };
  render(
    <MapView
      config={cfg}
      getCoreUrl={() => "https://core.test"}
      getShareLinkToken={() => "share-abc"}
    />,
  );
  await waitForDeckOverlay();
  const layers = overlayInstances[0].props.layers;
  const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("{}"));
  await (layers[0].props.loadOptions as { fetch: (u: string) => Promise<Response> }).fetch(
    "https://core.test/tileset3d/item-1/tileset.json",
  );
  const headers = new Headers((fetchSpy.mock.calls.at(-1)?.[1] as RequestInit).headers);
  expect(headers.get("X-Share-Link-Token")).toBe("share-abc");
  expect(headers.get("Authorization")).toBeNull();
  fetchSpy.mockRestore();
});

test("does not attach a bearer token to an external tiles3d layer even when getAuthToken is provided", async () => {
  const cfg: MapConfig = {
    ...config,
    layers: [
      {
        id: "bldg",
        title: "Bâtiments",
        visible: true,
        kind: "tiles3d",
        url: "https://example.test/tileset.json",
      },
    ],
  };
  render(
    <MapView
      config={cfg}
      getAuthToken={() => "secret-token"}
      getCoreUrl={() => "https://core.test"}
    />,
  );
  await waitForDeckOverlay();
  const layers = overlayInstances[0].props.layers;
  expect(layers[0].props.loadOptions).toBeUndefined();
});

test("does not attach a bearer token when the URL merely contains /tileset3d/ on a different origin", async () => {
  const cfg: MapConfig = {
    ...config,
    layers: [
      {
        id: "bldg",
        title: "Bâtiments",
        visible: true,
        kind: "tiles3d",
        url: "https://attacker.test/x/tileset3d/y/tileset.json",
      },
    ],
  };
  render(
    <MapView
      config={cfg}
      getAuthToken={() => "secret-token"}
      getCoreUrl={() => "https://core.test"}
    />,
  );
  await waitForDeckOverlay();
  const layers = overlayInstances[0].props.layers;
  expect(layers[0].props.loadOptions).toBeUndefined();
});

test("does not attach a header for a hosted tileset when getAuthToken is absent", async () => {
  const cfg: MapConfig = {
    ...config,
    layers: [
      {
        id: "bldg",
        title: "Bâtiments",
        visible: true,
        kind: "tiles3d",
        url: "https://core.test/tileset3d/item-1/tileset.json",
      },
    ],
  };
  render(<MapView config={cfg} />);
  await waitForDeckOverlay();
  const layers = overlayInstances[0].props.layers;
  expect(layers[0].props.loadOptions).toBeUndefined();
});

test("transformRequest attaches a bearer token to a hosted (/terrain3d/) terrain tile request", () => {
  const getAuthToken = () => "secret-token";
  const getCoreUrl = () => "https://core.test";
  const cfg: MapConfig = {
    ...config,
    terrain: {
      tilesUrl: "https://core.test/terrain3d/item-1/tiles/{z}/{x}/{y}.png",
      encoding: "terrarium",
    },
  };
  render(<MapView config={cfg} getAuthToken={getAuthToken} getCoreUrl={getCoreUrl} />);
  const transformRequest = mapInstances[0].opts.transformRequest!;
  const result = transformRequest("https://core.test/terrain3d/item-1/tiles/5/10/12.png", "Tile");
  expect(result).toEqual({
    url: "https://core.test/terrain3d/item-1/tiles/5/10/12.png",
    headers: { Authorization: "Bearer secret-token" },
  });
});

test("transformRequest does not attach a bearer token to an external terrain URL", () => {
  const getAuthToken = () => "secret-token";
  const getCoreUrl = () => "https://core.test";
  const cfg: MapConfig = {
    ...config,
    terrain: { tilesUrl: "https://terrain.example/{z}/{x}/{y}.png", encoding: "terrarium" },
  };
  render(<MapView config={cfg} getAuthToken={getAuthToken} getCoreUrl={getCoreUrl} />);
  const transformRequest = mapInstances[0].opts.transformRequest!;
  const result = transformRequest("https://terrain.example/5/10/12.png", "Tile");
  expect(result).toEqual({ url: "https://terrain.example/5/10/12.png" });
});

test("transformRequest does not leak the token when the URL merely contains /terrain3d/ on a different origin", () => {
  const getAuthToken = () => "secret-token";
  const getCoreUrl = () => "https://core.test";
  const cfg: MapConfig = {
    ...config,
    terrain: {
      tilesUrl: "https://attacker.test/x/terrain3d/y/tiles/{z}/{x}/{y}.png",
      encoding: "terrarium",
    },
  };
  render(<MapView config={cfg} getAuthToken={getAuthToken} getCoreUrl={getCoreUrl} />);
  const transformRequest = mapInstances[0].opts.transformRequest!;
  const result = transformRequest("https://attacker.test/x/terrain3d/y/tiles/5/10/12.png", "Tile");
  expect(result).toEqual({ url: "https://attacker.test/x/terrain3d/y/tiles/5/10/12.png" });
});
