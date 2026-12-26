// SPDX-License-Identifier: Apache-2.0
import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { MapLayer } from "../api/types";
import { mapInstances } from "../test/MockMaplibreMap";
import { overlayInstances } from "../test/MockDeckgl";
import { installImageDecodeStub } from "../test/imageDecodeStub";
import { clickPayload, config, tiled } from "./MapView.testUtils";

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

test("a tiled point collection is rendered as circles, not as a fill", () => {
  render(<MapView config={tiled({ geometryKind: "point" })} />);
  expect(mapInstances[0].getLayer("communes")).toMatchObject({ type: "circle" });
});

test("a tiled line collection is rendered as lines", () => {
  render(<MapView config={tiled({ geometryKind: "line" })} />);
  expect(mapInstances[0].getLayer("communes")).toMatchObject({ type: "line" });
});

// I1 de la revue finale SP-24 : `geometryKind` absent (géométrie inconnue ou
// mixte côté PostGIS, ex. Point + MultiPoint dans la même colonne) posait un
// unique layer "fill" — une couche de points ou de lignes ne rendait alors
// RIEN, silencieusement. La couche pose désormais trois sous-couches
// typées, chacune filtrée par type de géométrie réel de l'entité.
test("a tiled layer without geometryKind renders three typed sub-layers, not a single fill", () => {
  render(<MapView config={tiled()} />);
  const map = mapInstances[0];
  expect(map.getLayer("communes")).toBeUndefined();
  expect(map.getLayer("communes__point")).toMatchObject({
    type: "circle",
    source: "communes",
    "source-layer": "communes",
    filter: [
      "all",
      ["match", ["geometry-type"], ["Point", "MultiPoint"], true, false],
      ["!", ["has", "point_count"]],
    ],
  });
  expect(map.getLayer("communes__line")).toMatchObject({
    type: "line",
    filter: [
      "all",
      ["match", ["geometry-type"], ["LineString", "MultiLineString"], true, false],
      ["!", ["has", "point_count"]],
    ],
  });
  expect(map.getLayer("communes__polygon")).toMatchObject({
    type: "fill",
    filter: [
      "all",
      ["match", ["geometry-type"], ["Polygon", "MultiPolygon"], true, false],
      ["!", ["has", "point_count"]],
    ],
  });
});

test("a mixed-geometry layer's paint is split by prefix across its sub-layers", () => {
  render(
    <MapView
      config={tiled({
        paint: { "circle-color": "red", "line-color": "blue", "fill-color": "green", stray: "x" },
      })}
    />,
  );
  const map = mapInstances[0];
  expect(map.getLayer("communes__point")).toMatchObject({ paint: { "circle-color": "red" } });
  expect(map.getLayer("communes__line")).toMatchObject({ paint: { "line-color": "blue" } });
  expect(map.getLayer("communes__polygon")).toMatchObject({ paint: { "fill-color": "green" } });
});

test("clicking any mixed-geometry sub-layer reports the same feature, keyed by the layer's own id", () => {
  const onFeatureClick = vi.fn();
  render(<MapView config={tiled()} onFeatureClick={onFeatureClick} />);
  mapInstances[0].fireOnLayer("click", "communes__point", {
    features: [{ id: 7, properties: { nom: "Tulle" }, geometry: { type: "Point" } }],
    lngLat: { lng: 1, lat: 2 },
  });
  expect(onFeatureClick).toHaveBeenCalledWith(
    expect.objectContaining({ id: 7, properties: { nom: "Tulle" } }),
    expect.anything(),
  );
});

test("clicking a mixed-geometry sub-layer opens the popup declared on the layer, not on the sub-layer", () => {
  render(<MapView config={tiled({ popup: { titleField: "nom" } })} />);
  act(() => mapInstances[0].fireOnLayer("click", "communes__polygon", clickPayload));
  expect(screen.getByRole("dialog")).toBeInTheDocument();
  expect(screen.getByText("Tulle")).toBeInTheDocument();
});

// I4 de la revue finale SP-25 : `effectivePaint` calculait un seul paint
// pour "polygon" puis le filtrait par préfixe — les sous-couches
// point/ligne d'une géométrie mixte/inconnue recevaient donc un paint vide
// (non stylé) au lieu de leur propre expression compilée pour LEUR
// géométrie réelle.
test("a mixed-geometry symbologized layer compiles distinct paint per sub-layer geometry, not just polygon", () => {
  render(
    <MapView
      config={tiled({
        symbology: {
          color: {
            field: "categorie",
            mode: "categorical",
            palette: "categorical-a",
            domain: { kind: "categorical", values: ["A", "B"] },
            computedAt: "2026-08-23T00:00:00Z",
          },
        },
      })}
    />,
  );
  const map = mapInstances[0];
  const expectedMatch = ["match", ["get", "categorie"], "A", "#2563eb", "B", "#dc2626", "#2563eb"];
  expect(map.getLayer("communes__point")).toMatchObject({
    paint: { "circle-color": expectedMatch },
  });
  expect(map.getLayer("communes__line")).toMatchObject({
    paint: { "line-color": expectedMatch },
  });
  expect(map.getLayer("communes__polygon")).toMatchObject({
    paint: { "fill-color": expectedMatch },
  });
});

test("removing a mixed-geometry layer detaches all three sub-layer click handlers", () => {
  const { rerender } = render(<MapView config={tiled()} />);
  rerender(<MapView config={config} />);
  const map = mapInstances[0];
  expect(map.layerHandlers["click:communes__point"] ?? []).toHaveLength(0);
  expect(map.layerHandlers["click:communes__line"] ?? []).toHaveLength(0);
  expect(map.layerHandlers["click:communes__polygon"] ?? []).toHaveLength(0);
  expect(map.getLayer("communes__point")).toBeUndefined();
  expect(map.getSource("communes")).toBeUndefined();
});

test("a failing mixed-geometry sub-layer rolls back its siblings instead of orphaning the source", () => {
  const good: MapLayer = { id: "ok", title: "OK", visible: true, kind: "feature", url: "u1" };
  const { rerender } = render(<MapView config={{ ...config, layers: [good] }} />);
  const map = mapInstances[0];
  map.throwOnAddLayer.add("communes__line");
  rerender(<MapView config={{ ...config, layers: [good, ...tiled().layers] }} />);
  expect(map.getLayer("communes__point")).toBeUndefined();
  expect(map.getLayer("communes__polygon")).toBeUndefined();
  expect(map.getSource("communes")).toBeUndefined();
  expect(map.getLayer("ok")).toBeDefined();
});

test("clicking a tiled feature reports it, like a geojson one", () => {
  const onFeatureClick = vi.fn();
  render(<MapView config={tiled({ geometryKind: "polygon" })} onFeatureClick={onFeatureClick} />);
  mapInstances[0].fireOnLayer("click", "communes", {
    features: [{ id: 7, properties: { nom: "Tulle" }, geometry: { type: "Point" } }],
    lngLat: { lng: 1, lat: 2 },
  });
  expect(onFeatureClick).toHaveBeenCalledWith(
    expect.objectContaining({ id: 7, properties: { nom: "Tulle" } }),
    expect.anything(),
  );
});

test("a tiled feature with a text primary key falls back to the pk property", () => {
  // ST_AsMVT ne pose un feature id que sur une PK entière (core/app/features/
  // tiles.py) : sans repli, une collection à PK texte serait inerte.
  const onFeatureClick = vi.fn();
  render(
    <MapView
      config={tiled({ geometryKind: "polygon", pkColumn: "code" })}
      onFeatureClick={onFeatureClick}
    />,
  );
  mapInstances[0].fireOnLayer("click", "communes", {
    features: [{ id: null, properties: { code: "19272", nom: "Tulle" } }],
    lngLat: { lng: 1, lat: 2 },
  });
  expect(onFeatureClick).toHaveBeenCalledWith(
    expect.objectContaining({ id: "19272" }),
    expect.anything(),
  );
});

test("the click handler of a removed tiled layer is detached", () => {
  const { rerender } = render(<MapView config={tiled({ geometryKind: "polygon" })} />);
  rerender(<MapView config={config} />);
  expect(mapInstances[0].layerHandlers["click:communes"] ?? []).toHaveLength(0);
});

test("core collection tile requests carry the session bearer token", () => {
  render(
    <MapView
      config={tiled({ geometryKind: "polygon" })}
      getAuthToken={() => "tok"}
      getCoreUrl={() => "http://core.test"}
    />,
  );
  const t = mapInstances[0].opts.transformRequest!;
  expect(t("http://core.test/collections/communes/tiles/1/2/3.mvt")).toEqual({
    url: "http://core.test/collections/communes/tiles/1/2/3.mvt",
    headers: { Authorization: "Bearer tok" },
  });
});

test("core collection tile requests carry the share-link header when no auth token is set", () => {
  render(
    <MapView
      config={tiled({ geometryKind: "polygon" })}
      getAuthToken={() => undefined}
      getShareLinkToken={() => "share-tok"}
      getCoreUrl={() => "http://core.test"}
    />,
  );
  const t = mapInstances[0].opts.transformRequest!;
  expect(t("http://core.test/collections/communes/tiles/1/2/3.mvt")).toEqual({
    url: "http://core.test/collections/communes/tiles/1/2/3.mvt",
    headers: { "X-Share-Link-Token": "share-tok" },
  });
});

test("core collection tile requests never carry both Authorization and X-Share-Link-Token from a normal authenticated client", () => {
  render(
    <MapView
      config={tiled({ geometryKind: "polygon" })}
      getAuthToken={() => "tok"}
      getCoreUrl={() => "http://core.test"}
      // getShareLinkToken absent — client normal
    />,
  );
  const t = mapInstances[0].opts.transformRequest!;
  expect(t("http://core.test/collections/communes/tiles/1/2/3.mvt")).toEqual({
    url: "http://core.test/collections/communes/tiles/1/2/3.mvt",
    headers: { Authorization: "Bearer tok" },
  });
});

test("an external url that merely looks like ours gets no token", () => {
  render(
    <MapView
      config={tiled({ geometryKind: "polygon" })}
      getAuthToken={() => "tok"}
      getCoreUrl={() => "http://core.test"}
    />,
  );
  const t = mapInstances[0].opts.transformRequest!;
  expect(t("https://attacker.test/collections/x/tiles/1/2/3.mvt")).toEqual({
    url: "https://attacker.test/collections/x/tiles/1/2/3.mvt",
  });
});

// C1 de la revue finale SP-24 : docker-compose.prod.yml pose
// VITE_CORE_URL="https://hôte/api" — une vraie URL de tuile en production est
// donc "/api/collections/…", jamais "/collections/…" tout court. Sans le
// chemin de base dans la comparaison, le jeton ne s'attachait jamais en prod.
test("a tile url under the core API's base path carries the session bearer token", () => {
  render(
    <MapView
      config={tiled({
        geometryKind: "polygon",
        tilesUrl: "https://hote.test/api/collections/communes/tiles/{z}/{x}/{y}.mvt",
      })}
      getAuthToken={() => "tok"}
      getCoreUrl={() => "https://hote.test/api"}
    />,
  );
  const t = mapInstances[0].opts.transformRequest!;
  expect(t("https://hote.test/api/collections/communes/tiles/1/2/3.mvt")).toEqual({
    url: "https://hote.test/api/collections/communes/tiles/1/2/3.mvt",
    headers: { Authorization: "Bearer tok" },
  });
});

// SP-57b : coreUrl porte désormais /v1 (createBase(), point unique) — le
// contrat réel devient "https://hote.test/api/v1" (composition de l'ancien
// C1 SP-24 ET du nouveau préfixe de version). Ce test prouve que la
// détection d'URL hébergée fonctionne toujours quand coreUrl porte les deux
// segments à la fois, pas seulement l'un ou l'autre isolément.
test("a tile url under the core API's base path AND the /v1 prefix carries the session bearer token", () => {
  render(
    <MapView
      config={tiled({
        geometryKind: "polygon",
        tilesUrl: "https://hote.test/api/v1/collections/communes/tiles/{z}/{x}/{y}.mvt",
      })}
      getAuthToken={() => "tok"}
      getCoreUrl={() => "https://hote.test/api/v1"}
    />,
  );
  const t = mapInstances[0].opts.transformRequest!;
  expect(t("https://hote.test/api/v1/collections/communes/tiles/1/2/3.mvt")).toEqual({
    url: "https://hote.test/api/v1/collections/communes/tiles/1/2/3.mvt",
    headers: { Authorization: "Bearer tok" },
  });
});

test("a same-origin url outside the core API's base path gets no token", () => {
  render(
    <MapView
      config={tiled({ geometryKind: "polygon" })}
      getAuthToken={() => "tok"}
      getCoreUrl={() => "https://hote.test/api"}
    />,
  );
  const t = mapInstances[0].opts.transformRequest!;
  // Même origine que le cœur, mais hors du chemin de base "/api" — un autre
  // service sur le même hôte, pas la route tuiles authentifiée.
  expect(t("https://hote.test/collections/communes/tiles/1/2/3.mvt")).toEqual({
    url: "https://hote.test/collections/communes/tiles/1/2/3.mvt",
  });
});
