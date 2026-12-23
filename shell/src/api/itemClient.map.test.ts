// SPDX-License-Identifier: Apache-2.0
import { http, HttpResponse } from "msw";
import { server } from "../test/msw/server";
import { toFrontLayer, type RawMapLayer } from "./itemClient";
import { makeClient } from "../test/itemClientTestClient";

// Les tests qui stubbent `fetch` (copilotTurn…) ne doivent pas fuir sur les suivants.
afterEach(() => vi.unstubAllGlobals());

test("listLayerSources returns one tiled entry per core collection, and no Martin source", async () => {
  // Martin sort du sélecteur (spec SP-24 §3.7) : il se connecte en
  // propriétaire des tables, donc hors RLS, et n'a aucune notion de
  // collection. Une même collection n'apparaît plus qu'une fois.
  let auth: string | null = null;
  server.use(
    http.get("https://core.test/v1/collections", ({ request }) => {
      auth = request.headers.get("authorization");
      return HttpResponse.json({
        collections: [
          { id: "communes", title: "Communes", geometryType: "Polygon", pkColumn: "id" },
          { id: "sans_geom", title: "Sans géométrie", geometryType: null, pkColumn: "id" },
        ],
      });
    }),
    http.get("https://core.test/v1/harvest/layers", () => HttpResponse.json({ layers: [] })),
  );
  const sources = await makeClient("abc").listLayerSources();
  expect(auth).toBe("Bearer abc");
  expect(sources.map((s) => s.service)).not.toContain("martin");
  const communes = sources.find((s) => s.id === "communes")!;
  expect(communes).toMatchObject({
    service: "core",
    kind: "vector",
    collectionId: "communes",
    geometryKind: "polygon",
    pkColumn: "id",
    tilesUrl: "https://core.test/v1/collections/communes/tiles/{z}/{x}/{y}.mvt",
  });
  expect(communes.sourceLayer).toBe("communes");
});

test("a collection without geometry type yields no geometryKind rather than a wrong one", async () => {
  server.use(
    http.get("https://core.test/v1/collections", () =>
      HttpResponse.json({
        collections: [{ id: "sans_geom", title: "Sans géométrie", geometryType: null }],
      }),
    ),
    http.get("https://core.test/v1/harvest/layers", () => HttpResponse.json({ layers: [] })),
  );
  const sources = await makeClient().listLayerSources();
  expect(sources.find((s) => s.id === "sans_geom")?.geometryKind).toBeUndefined();
});

test("the Martin catalog is never fetched any more", async () => {
  server.use(
    http.get("https://core.test/v1/collections", () => HttpResponse.json({ collections: [] })),
    http.get("https://core.test/v1/harvest/layers", () => HttpResponse.json({ layers: [] })),
  );
  const fetchSpy = vi.spyOn(globalThis, "fetch");
  await makeClient().listLayerSources();
  const urls = fetchSpy.mock.calls.map(([u]) => String(u));
  fetchSpy.mockRestore();
  expect(urls.some((u) => u.includes("/catalog"))).toBe(false);
});

test("listLayerSources still returns core collections when another layer service fails", async () => {
  server.use(
    http.get("https://core.test/v1/collections", () =>
      HttpResponse.json({ collections: [{ id: "public.parcs", title: "Parcs" }] }),
    ),
    http.get("https://core.test/v1/harvest/layers", () => new HttpResponse(null, { status: 500 })),
  );
  const sources = await makeClient().listLayerSources();
  expect(sources).toHaveLength(1);
  expect(sources[0].service).toBe("core");
});

test("listLayerSources passes q to /collections", async () => {
  let collectionsUrl: string | null = null;
  server.use(
    http.get("https://core.test/v1/collections", ({ request }) => {
      collectionsUrl = request.url;
      return HttpResponse.json({ collections: [{ id: "c1", title: "Communes" }] });
    }),
    http.get("https://core.test/v1/harvest/layers", () => HttpResponse.json({ layers: [] })),
  );
  const sources = await makeClient().listLayerSources({ q: "commun" });
  expect(collectionsUrl).toContain("q=commun");
  expect(sources.find((s) => s.id === "c1")).toBeDefined();
});

test("listLayerSources throws when all services fail", async () => {
  server.use(
    http.get("https://core.test/v1/collections", () => new HttpResponse(null, { status: 500 })),
    http.get("https://core.test/v1/harvest/layers", () => new HttpResponse(null, { status: 500 })),
    http.get("https://core.test/v1/items", () => new HttpResponse(null, { status: 500 })),
  );
  await expect(makeClient().listLayerSources()).rejects.toThrow();
});

test("createMapItem posts a map skeleton and returns a map Item", async () => {
  let body: any;
  server.use(
    http.post("https://core.test/v1/configs", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({ id: "cfg-1", kind: "map", itemId: "77" }, { status: 201 });
    }),
  );
  const item = await makeClient().createMapItem({ title: "Carte", owner: "alice" });
  expect(body.config.kind).toBe("map");
  expect(body.config.map.layers).toEqual([]);
  expect(item).toMatchObject({ pk: "77", resourceType: "map", title: "Carte", configId: "cfg-1" });
});

test("createMapItem prend le fond vierge quand l'instance coupe les fonds externes", async () => {
  let body: any;
  server.use(
    http.get("https://core.test/v1/instance", () =>
      HttpResponse.json({ readOnly: false, externalBasemapsEnabled: false }),
    ),
    http.post("https://core.test/v1/configs", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({ id: "cfg-1", kind: "map", itemId: "77" }, { status: 201 });
    }),
  );
  await makeClient().createMapItem({ title: "Carte", owner: "alice" });
  expect(body.config.map.basemap.style).toBe("/basemaps/blank.json");
});

test("getMapConfig reads and maps the builder map config", async () => {
  // ConfigRead nests the builder config under "config"; the map is config.map.
  server.use(
    http.get("https://core.test/v1/configs/by-item/77", () =>
      HttpResponse.json({
        id: "cfg-1",
        itemId: "77",
        kind: "map",
        config: {
          kind: "map",
          map: {
            basemap: { style: "https://demo/s.json" },
            view: { center: [1, 47], zoom: 8 },
            layers: [
              {
                id: "a",
                title: "A",
                visible: true,
                kind: "feature",
                url: "https://fs/a",
                tilesUrl: null,
                sourceLayer: null,
                opacity: null,
                deckType: null,
                dataUrl: null,
                paint: null,
                props: null,
              },
            ],
          },
        },
      }),
    ),
  );
  const cfg = await makeClient().getMapConfig("77");
  expect(cfg.view.zoom).toBe(8);
  expect(cfg.layers[0]).toEqual({
    id: "a",
    title: "A",
    visible: true,
    kind: "feature",
    url: "https://fs/a",
  });
});

// SP-24 Task 16 regression: getMapConfig used to drop popup/collectionId/
// geometryKind/pkColumn on load (toFrontLayer never read them off the raw
// server JSON), even though the server round-trips them fine and MapView
// requires layer.popup to be truthy to ever open a popup on click — a
// freshly-loaded map with a saved popup config could never show one.
test("getMapConfig reads popup/collectionId/geometryKind/pkColumn on a vector layer", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/77", () =>
      HttpResponse.json({
        id: "cfg-1",
        itemId: "77",
        kind: "map",
        config: {
          kind: "map",
          map: {
            basemap: { style: "https://demo/s.json" },
            view: { center: [1, 47], zoom: 8 },
            layers: [
              {
                id: "communes",
                title: "Communes",
                visible: true,
                kind: "vector",
                tilesUrl: "https://core.test/collections/communes/tiles/{z}/{x}/{y}.mvt",
                sourceLayer: "communes",
                collectionId: "communes",
                geometryKind: "polygon",
                pkColumn: "id",
                popup: { titleField: "nom", fields: [{ name: "population", label: "Habitants" }] },
              },
            ],
          },
        },
      }),
    ),
  );
  const cfg = await makeClient().getMapConfig("77");
  expect(cfg.layers[0]).toEqual({
    id: "communes",
    title: "Communes",
    visible: true,
    kind: "vector",
    tilesUrl: "https://core.test/collections/communes/tiles/{z}/{x}/{y}.mvt",
    sourceLayer: "communes",
    collectionId: "communes",
    geometryKind: "polygon",
    pkColumn: "id",
    popup: { titleField: "nom", fields: [{ name: "population", label: "Habitants" }] },
  });
});

// SP-25 Task 12 regression: same class of bug as the popup one above
// (SP-24 Task 16) — toFrontLayer never read symbology off the raw server
// JSON either, so a map saved with a configured symbology silently lost it
// back to empty/default on reload.
test("getMapConfig reads symbology on a vector layer", async () => {
  const symbology = {
    color: {
      field: "population",
      mode: "numeric" as const,
      classification: { method: "quantile" as const, classes: 5 },
      palette: "sequential-blue" as const,
      domain: { kind: "numeric-classed" as const, breaks: [10, 20, 30, 40, 50] },
      computedAt: "2026-08-23T00:00:00.000Z",
    },
  };
  server.use(
    http.get("https://core.test/v1/configs/by-item/77", () =>
      HttpResponse.json({
        id: "cfg-1",
        itemId: "77",
        kind: "map",
        config: {
          kind: "map",
          map: {
            basemap: { style: "https://demo/s.json" },
            view: { center: [1, 47], zoom: 8 },
            layers: [
              {
                id: "communes",
                title: "Communes",
                visible: true,
                kind: "vector",
                tilesUrl: "https://core.test/collections/communes/tiles/{z}/{x}/{y}.mvt",
                sourceLayer: "communes",
                collectionId: "communes",
                geometryKind: "polygon",
                pkColumn: "id",
                symbology,
              },
            ],
          },
        },
      }),
    ),
  );
  const cfg = await makeClient().getMapConfig("77");
  expect(cfg.layers[0]).toEqual({
    id: "communes",
    title: "Communes",
    visible: true,
    kind: "vector",
    tilesUrl: "https://core.test/collections/communes/tiles/{z}/{x}/{y}.mvt",
    sourceLayer: "communes",
    collectionId: "communes",
    geometryKind: "polygon",
    pkColumn: "id",
    symbology,
  });
});

test("getMapConfig reads popup on a feature (GeoJSON) layer", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/77", () =>
      HttpResponse.json({
        id: "cfg-1",
        itemId: "77",
        kind: "map",
        config: {
          kind: "map",
          map: {
            basemap: { style: "https://demo/s.json" },
            view: { center: [1, 47], zoom: 8 },
            layers: [
              {
                id: "a",
                title: "A",
                visible: true,
                kind: "feature",
                url: "https://fs/a",
                popup: { titleField: "nom" },
              },
            ],
          },
        },
      }),
    ),
  );
  const cfg = await makeClient().getMapConfig("77");
  expect(cfg.layers[0]).toEqual({
    id: "a",
    title: "A",
    visible: true,
    kind: "feature",
    url: "https://fs/a",
    popup: { titleField: "nom" },
  });
});

// SP-28 Task 3 regression: same class of bug as popup (SP-24 Task 16) and
// symbology (SP-25 Task 12) above — toFrontLayer never read renderAs off the
// raw server JSON either, so a point layer styled as "circle" fell back to
// MapView's default "fill" on reload and rendered nothing visible.
test("getMapConfig reads renderAs on a feature (GeoJSON) layer", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/77", () =>
      HttpResponse.json({
        id: "cfg-1",
        itemId: "77",
        kind: "map",
        config: {
          kind: "map",
          map: {
            basemap: { style: "https://demo/s.json" },
            view: { center: [1, 47], zoom: 8 },
            layers: [
              {
                id: "a",
                title: "A",
                visible: true,
                kind: "feature",
                url: "https://fs/a",
                renderAs: "circle",
              },
            ],
          },
        },
      }),
    ),
  );
  const cfg = await makeClient().getMapConfig("77");
  expect(cfg.layers[0]).toEqual({
    id: "a",
    title: "A",
    visible: true,
    kind: "feature",
    url: "https://fs/a",
    renderAs: "circle",
  });
});

test("getMapConfig reads collectionId/pkColumn on a feature (GeoJSON) layer", async () => {
  // SP-42 F-shell-carte-01 (4e occurrence du piège n°5) : toFrontLayer()
  // restaure déjà collectionId/pkColumn pour une couche vector ; la couche
  // feature les perdait au rechargement, cassant les pièces jointes/
  // cross-filter d'une couche GeoJSON qui les porte.
  server.use(
    http.get("https://core.test/v1/configs/by-item/77", () =>
      HttpResponse.json({
        id: "cfg-1",
        itemId: "77",
        kind: "map",
        config: {
          kind: "map",
          map: {
            basemap: { style: "https://demo/s.json" },
            view: { center: [1, 47], zoom: 8 },
            layers: [
              {
                id: "a",
                title: "A",
                visible: true,
                kind: "feature",
                url: "https://fs/a",
                collectionId: "communes",
                pkColumn: "id",
              },
            ],
          },
        },
      }),
    ),
  );
  const cfg = await makeClient().getMapConfig("77");
  expect(cfg.layers[0]).toEqual({
    id: "a",
    title: "A",
    visible: true,
    kind: "feature",
    url: "https://fs/a",
    collectionId: "communes",
    pkColumn: "id",
  });
});

// SP-43 Étape 2 : test caractéristique — pour chaque kind de MapLayer, un
// RawMapLayer avec TOUS ses champs optionnels renseignés doit survivre
// intégralement à toFrontLayer(). Filet contre une 5e perte de champ
// silencieuse (les 4 précédentes : popup, symbology, renderAs,
// collectionId/pkColumn — cf. les 4 tests de régression ci-dessus).
describe("toFrontLayer characteristic test — no optional field is ever dropped", () => {
  test("vector: every optional field survives", () => {
    const raw: RawMapLayer = {
      id: "v1",
      title: "V",
      visible: true,
      kind: "vector",
      tilesUrl: "https://t",
      sourceLayer: "s",
      paint: { "fill-color": "#fff" },
      collectionId: "c1",
      geometryKind: "polygon",
      pkColumn: "id",
      popup: { titleField: "nom", fields: [] },
      symbology: { kind: "categorical", field: "type", categories: [] } as never,
    };
    const out = toFrontLayer(raw) as Record<string, unknown>;
    expect(out.paint).toEqual(raw.paint);
    expect(out.collectionId).toBe(raw.collectionId);
    expect(out.geometryKind).toBe(raw.geometryKind);
    expect(out.pkColumn).toBe(raw.pkColumn);
    expect(out.popup).toEqual(raw.popup);
    expect(out.symbology).toEqual(raw.symbology);
  });

  test("feature: every optional field survives", () => {
    const raw: RawMapLayer = {
      id: "f1",
      title: "F",
      visible: true,
      kind: "feature",
      url: "https://fs/a",
      paint: { "fill-color": "#000" },
      collectionId: "c2",
      pkColumn: "fid",
      popup: { titleField: "nom", fields: [] },
      renderAs: "circle",
      cluster: { radius: 60, maxZoom: 12, label: false },
      symbology: { kind: "categorical", field: "type", categories: [] } as never,
    };
    const out = toFrontLayer(raw) as Record<string, unknown>;
    expect(out.paint).toEqual(raw.paint);
    expect(out.collectionId).toBe(raw.collectionId);
    expect(out.pkColumn).toBe(raw.pkColumn);
    expect(out.popup).toEqual(raw.popup);
    expect(out.renderAs).toBe(raw.renderAs);
    expect(out.cluster).toEqual(raw.cluster);
    expect(out.symbology).toEqual(raw.symbology);
  });

  test("P22.02: un champ du cœur propre à un autre kind survit aussi (opacity sur vector, paint sur raster/deck)", () => {
    const vec = toFrontLayer({
      id: "v",
      title: "V",
      visible: true,
      kind: "vector",
      tilesUrl: "t",
      sourceLayer: "s",
      opacity: 0.4,
    } as RawMapLayer) as Record<string, unknown>;
    expect(vec.opacity).toBe(0.4);
    const ras = toFrontLayer({
      id: "r",
      title: "R",
      visible: true,
      kind: "raster",
      tilesUrl: "t",
      paint: { "raster-contrast": 0.2 },
    } as RawMapLayer) as Record<string, unknown>;
    expect(ras.paint).toEqual({ "raster-contrast": 0.2 });
    const feat = toFrontLayer({
      id: "f",
      title: "F",
      visible: true,
      kind: "feature",
      url: "u",
      geometryKind: "line",
    } as RawMapLayer) as Record<string, unknown>;
    expect(feat.geometryKind).toBe("line");
  });

  test("raster: optional field (opacity) survives", () => {
    const raw: RawMapLayer = {
      id: "r1",
      title: "R",
      visible: true,
      kind: "raster",
      tilesUrl: "https://t",
      opacity: 0.5,
    };
    const out = toFrontLayer(raw) as Record<string, unknown>;
    expect(out.opacity).toBe(0.5);
  });

  test("deck: optional field (props) survives", () => {
    const raw: RawMapLayer = {
      id: "d1",
      title: "D",
      visible: true,
      kind: "deck",
      deckType: "heatmap",
      dataUrl: "https://d",
      props: { radius: 30 },
    };
    const out = toFrontLayer(raw) as Record<string, unknown>;
    expect(out.props).toEqual(raw.props);
  });
});

test("getMapConfig throws when the config has no map payload", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/77", () =>
      HttpResponse.json({
        id: "cfg-1",
        itemId: "77",
        kind: "app",
        config: { kind: "app", map: null },
      }),
    ),
  );
  await expect(makeClient().getMapConfig("77")).rejects.toThrow();
});

test("saveMapConfig PUTs the map config by item", async () => {
  let method = "";
  let body: any;
  server.use(
    http.put("https://core.test/v1/configs/by-item/77", async ({ request }) => {
      method = request.method;
      body = await request.json();
      return HttpResponse.json({ id: "cfg-1", itemId: "77", kind: "map", map: body.map });
    }),
  );
  const cfg = {
    basemap: { style: "s" },
    view: { center: [0, 0] as [number, number], zoom: 3 },
    layers: [],
  };
  await makeClient().saveMapConfig("77", cfg);
  expect(method).toBe("PUT");
  expect(body.kind).toBe("map");
  expect(body.map.view.zoom).toBe(3);
});

test("getMapConfig maps a tiles3d layer", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/77", () =>
      HttpResponse.json({
        id: "cfg-1",
        itemId: "77",
        kind: "map",
        config: {
          kind: "map",
          map: {
            basemap: { style: "https://demo/s.json" },
            view: { center: [1, 47], zoom: 8 },
            layers: [
              {
                id: "bldg",
                title: "Bâtiments",
                visible: true,
                kind: "tiles3d",
                url: "https://example.test/tileset.json",
                tilesUrl: null,
                sourceLayer: null,
                opacity: null,
                deckType: null,
                dataUrl: null,
                paint: null,
                props: null,
              },
            ],
          },
        },
      }),
    ),
  );
  const cfg = await makeClient().getMapConfig("77");
  expect(cfg.layers[0]).toEqual({
    id: "bldg",
    title: "Bâtiments",
    visible: true,
    kind: "tiles3d",
    url: "https://example.test/tileset.json",
  });
});

test("getMapConfig reads terrain and camera pitch/bearing", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/77", () =>
      HttpResponse.json({
        id: "cfg-1",
        itemId: "77",
        kind: "map",
        config: {
          kind: "map",
          map: {
            basemap: { style: "https://demo/s.json" },
            view: { center: [1, 47], zoom: 8, pitch: 40, bearing: 200 },
            layers: [],
            terrain: {
              tilesUrl: "https://example.test/dem/{z}/{x}/{y}.png",
              encoding: "terrarium",
              exaggeration: 1.5,
            },
          },
        },
      }),
    ),
  );
  const cfg = await makeClient().getMapConfig("77");
  expect(cfg.view.pitch).toBe(40);
  expect(cfg.view.bearing).toBe(200);
  expect(cfg.terrain).toEqual({
    tilesUrl: "https://example.test/dem/{z}/{x}/{y}.png",
    encoding: "terrarium",
    exaggeration: 1.5,
  });
});

test("getMapConfig defaults terrain to null and omits pitch/bearing when absent", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/77", () =>
      HttpResponse.json({
        id: "cfg-1",
        itemId: "77",
        kind: "map",
        config: {
          kind: "map",
          map: {
            basemap: { style: "https://demo/s.json" },
            view: { center: [1, 47], zoom: 8, pitch: null, bearing: null },
            layers: [],
            terrain: null,
          },
        },
      }),
    ),
  );
  const cfg = await makeClient().getMapConfig("77");
  expect(cfg.view.pitch).toBeUndefined();
  expect(cfg.view.bearing).toBeUndefined();
  expect(cfg.terrain).toBeNull();
});

test("saveMapConfig sends terrain nested under map, not at the top level (unlike printLayout)", async () => {
  let body: any;
  server.use(
    http.put("https://core.test/v1/configs/by-item/77", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({});
    }),
  );
  await makeClient().saveMapConfig("77", {
    basemap: { style: "s" },
    view: { center: [0, 0], zoom: 1, pitch: 30, bearing: 60 },
    layers: [],
    terrain: { tilesUrl: "https://example.test/dem/{z}/{x}/{y}.png", encoding: "terrarium" },
  });
  expect(body.map.terrain).toEqual({
    tilesUrl: "https://example.test/dem/{z}/{x}/{y}.png",
    encoding: "terrarium",
  });
  expect(body.map.view).toEqual({ center: [0, 0], zoom: 1, pitch: 30, bearing: 60 });
  expect(body.terrain).toBeUndefined();
});

test("uploadMapIcon POSTs multipart form data with the bearer token", async () => {
  let method: string | null = null;
  let auth: string | null = null;
  let contentType: string | null = null;
  server.use(
    http.post("https://core.test/v1/map-icons", ({ request }) => {
      method = request.method;
      auth = request.headers.get("authorization");
      contentType = request.headers.get("content-type");
      return HttpResponse.json(
        {
          id: "i1",
          title: "Logo",
          category: "generic",
          contentType: "image/png",
          createdAt: "2026-08-27T00:00:00Z",
        },
        { status: 201 },
      );
    }),
  );
  const created = await makeClient("abc").uploadMapIcon(
    new File(["x"], "logo.png", { type: "image/png" }),
    "Logo",
    "generic",
  );
  expect(created.id).toBe("i1");
  expect(method).toBe("POST");
  expect(auth).toBe("Bearer abc");
  // Le vrai runtime (navigateur, ou fetch Node natif hors jsdom — vérifié
  // par une sonde node:http jetable) pose bien
  // "multipart/form-data; boundary=…" quand le Content-Type n'est pas
  // fixé à la main. Dans CET environnement de test (jsdom + interception
  // MSW), le FormData de jsdom n'est pas reconnu par le dérivateur
  // automatique de boundary et l'en-tête observé retombe sur
  // "text/plain;charset=UTF-8" — mesuré, pas un défaut de l'implémentation
  // (confirmé : un Content-Type posé à la main, lui, est bien observé tel
  // quel par MSW). La régression réelle à garder — poser Content-Type à la
  // main et donc écraser le boundary que la plateforme ajoute — reste
  // détectable ici :
  expect(contentType).not.toMatch(/^application\/json/);
});

test("listMapIcons reads the tenant library back", async () => {
  const icon = {
    id: "i1",
    title: "Logo",
    category: "generic",
    contentType: "image/png",
    createdAt: "2026-08-27T00:00:00Z",
  };
  server.use(http.get("https://core.test/v1/map-icons", () => HttpResponse.json([icon])));
  expect(await makeClient("abc").listMapIcons()).toEqual([icon]);
});

test("deleteMapIcon tolerates the 204 the core returns", async () => {
  let method: string | null = null;
  server.use(
    http.delete("https://core.test/v1/map-icons/:iconId", ({ request }) => {
      method = request.method;
      return new HttpResponse(null, { status: 204 });
    }),
  );
  // request() fait `if (res.status === 204) return undefined as T`
  // (itemClient.ts:325-343) : la méthode résout sur undefined, sans lever.
  await expect(makeClient("abc").deleteMapIcon("i1")).resolves.toBeUndefined();
  expect(method).toBe("DELETE");
});

// La route du fichier est gardée par bearer token : une URL nue passée à
// `new Image().src` ne porte aucun en-tête et prendrait un 401 (constat 4.4).
test("fetchMapIconBlob attaches the bearer token and returns the bytes", async () => {
  let auth: string | null = null;
  let url: string | null = null;
  server.use(
    http.get("https://core.test/v1/map-icons/:iconId/file", ({ request }) => {
      auth = request.headers.get("authorization");
      url = request.url;
      return new HttpResponse("PNGBYTES", { headers: { "Content-Type": "image/png" } });
    }),
  );
  const blob = await makeClient("tok").fetchMapIconBlob("i1");
  expect(await blob.text()).toBe("PNGBYTES");
  expect(auth).toBe("Bearer tok");
  expect(url).toBe("https://core.test/v1/map-icons/i1/file");
});

test("fetchMapIconBlob throws on a non-ok response", async () => {
  server.use(
    http.get(
      "https://core.test/v1/map-icons/:iconId/file",
      () => new HttpResponse(null, { status: 404 }),
    ),
  );
  await expect(makeClient("tok").fetchMapIconBlob("i1")).rejects.toThrow(/404/);
});

test("getPublicAppConfig (map publique) passe les couches par toFrontLayer", async () => {
  server.use(
    http.get("https://core.test/v1/public/configs/by-item/m1", () =>
      HttpResponse.json({
        id: "cfg-1",
        itemId: "m1",
        kind: "map",
        config: {
          kind: "map",
          map: {
            basemap: { style: "https://x.test/s.json" },
            view: { center: [0, 0], zoom: 2 },
            layers: [
              { id: "l1", title: "L", visible: true, kind: "feature", url: null, paint: null },
            ],
          },
        },
      }),
    ),
  );
  const cfg = await makeClient().getPublicAppConfig("m1");
  const layer = (cfg.layout.items[0].props as { layers: Record<string, unknown>[] }).layers[0];
  expect(layer.url).toBe("");
  expect("paint" in layer).toBe(false);
});

test("getMapConfig reads printLayout from the top level of the config, not nested under map", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/77", () =>
      HttpResponse.json({
        id: "cfg-1",
        itemId: "77",
        kind: "map",
        config: {
          kind: "map",
          map: { basemap: { style: "s" }, view: { center: [0, 0], zoom: 1 }, layers: [] },
          printLayout: {
            pageSize: "a3",
            orientation: "landscape",
            showLegend: true,
          },
        },
      }),
    ),
  );
  const config = await makeClient().getMapConfig("77");
  expect(config.printLayout).toEqual({
    pageSize: "a3",
    orientation: "landscape",
    showLegend: true,
  });
});

test("saveMapConfig sends printLayout back at the top level, sibling of map", async () => {
  let body: any;
  server.use(
    http.put("https://core.test/v1/configs/by-item/77", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({});
    }),
  );
  await makeClient().saveMapConfig("77", {
    basemap: { style: "s" },
    view: { center: [0, 0], zoom: 1 },
    layers: [],
    printLayout: {
      pageSize: "a4",
      orientation: "portrait",
      showLegend: false,
    },
  });
  expect(body.printLayout).toEqual({
    pageSize: "a4",
    orientation: "portrait",
    showLegend: false,
  });
  expect(body.map).toBeDefined();
  expect(body.map.printLayout).toBeUndefined();
});

test("createTileset3DUpload posts filename/title and returns jobId", async () => {
  let body: unknown;
  server.use(
    http.post("https://core.test/v1/tileset3d/uploads", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({ jobId: "job-1" }, { status: 201 });
    }),
  );
  const result = await makeClient("abc").createTileset3DUpload({
    filename: "city.zip",
    title: "Ville",
  });
  expect(result).toEqual({ jobId: "job-1" });
  expect(body).toEqual({ filename: "city.zip", title: "Ville" });
});

test("presignTileset3DUploadPart posts to the job/part route and returns an upload URL", async () => {
  server.use(
    http.post("https://core.test/v1/tileset3d/uploads/job-1/parts/2/presign", () =>
      HttpResponse.json({ uploadUrl: "https://minio.test/part-2" }),
    ),
  );
  const result = await makeClient("abc").presignTileset3DUploadPart("job-1", 2);
  expect(result).toEqual({ uploadUrl: "https://minio.test/part-2" });
});

test("completeTileset3DUpload posts the parts list", async () => {
  let body: unknown;
  server.use(
    http.post("https://core.test/v1/tileset3d/uploads/job-1/complete", async ({ request }) => {
      body = await request.json();
      return new HttpResponse(null, { status: 204 });
    }),
  );
  await makeClient("abc").completeTileset3DUpload("job-1", [{ partNumber: 1, etag: '"abc"' }]);
  expect(body).toEqual({ parts: [{ partNumber: 1, etag: '"abc"' }] });
});

test("getTileset3DUploadJob returns the job status", async () => {
  server.use(
    http.get("https://core.test/v1/tileset3d/uploads/job-1", () =>
      HttpResponse.json({ status: "done", errorMessage: null, itemId: "item-1" }),
    ),
  );
  const result = await makeClient("abc").getTileset3DUploadJob("job-1");
  expect(result).toEqual({ status: "done", errorMessage: null, itemId: "item-1" });
});

test("listHostedTerrain3DSources lists terrain3d items via /items", async () => {
  server.use(
    http.get("https://core.test/v1/items", ({ request }) => {
      expect(new URL(request.url).searchParams.get("type")).toBe("terrain3d");
      return HttpResponse.json({ items: [{ pk: "t-1", title: "Relief du massif" }] });
    }),
  );
  const sources = await makeClient("abc").listHostedTerrain3DSources();
  expect(sources).toEqual([{ id: "t-1", title: "Relief du massif" }]);
});

test("presignTerrain3DUpload posts to the terrain3d-specific presign route", async () => {
  let body: unknown;
  server.use(
    http.post("https://core.test/v1/terrain3d/uploads/presign", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({ uploadUrl: "https://minio.test/put", key: "tenant/x/dem.tif" });
    }),
  );
  const result = await makeClient("abc").presignTerrain3DUpload("dem.tif", "image/tiff", 1234);
  expect(result).toEqual({ uploadUrl: "https://minio.test/put", key: "tenant/x/dem.tif" });
  expect(body).toEqual({ filename: "dem.tif", contentType: "image/tiff", size: 1234 });
});

test("createTerrain3DUpload posts key/filename/title and returns jobId", async () => {
  let body: unknown;
  server.use(
    http.post("https://core.test/v1/terrain3d/uploads", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({ jobId: "job-1" }, { status: 201 });
    }),
  );
  const result = await makeClient("abc").createTerrain3DUpload({
    key: "tenant/x/dem.tif",
    filename: "dem.tif",
    title: "Relief",
  });
  expect(result).toEqual({ jobId: "job-1" });
  expect(body).toEqual({ key: "tenant/x/dem.tif", filename: "dem.tif", title: "Relief" });
});

test("getTerrain3DUploadJob returns the job status", async () => {
  server.use(
    http.get("https://core.test/v1/terrain3d/uploads/job-1", () =>
      HttpResponse.json({ status: "done", errorMessage: null, itemId: "t-1" }),
    ),
  );
  const result = await makeClient("abc").getTerrain3DUploadJob("job-1");
  expect(result).toEqual({ status: "done", errorMessage: null, itemId: "t-1" });
});

test("listLayerSources includes hosted tileset3d items", async () => {
  server.use(
    http.get("https://martin.test/catalog", () => HttpResponse.json({ tiles: {} })),
    http.get("https://core.test/v1/collections", () => HttpResponse.json({ collections: [] })),
    http.get("https://core.test/v1/harvest/layers", () => HttpResponse.json({ layers: [] })),
    http.get("https://core.test/v1/items", ({ request }) => {
      expect(new URL(request.url).searchParams.get("type")).toBe("tileset3d");
      return HttpResponse.json({
        items: [
          {
            pk: "t1",
            resourceType: "tileset3d",
            title: "Ville",
            abstract: "",
            owner: "alice",
            thumbnailUrl: null,
            date: "",
            configId: null,
            isPublished: false,
          },
        ],
        total: 1,
        page: 1,
        pageSize: 200,
      });
    }),
  );
  const sources = await makeClient("abc").listLayerSources();
  const hosted = sources.find((s) => s.id === "t1");
  expect(hosted).toMatchObject({
    title: "Ville",
    service: "tileset3d",
    kind: "tiles3d",
    url: "https://core.test/v1/tileset3d/t1/tileset.json",
  });
});

test("REV-271 : getMapConfig expose la version lue ; saveMapConfig l'envoie en If-Match, ne la persiste pas et rend la nouvelle ; 412 → ApiError", async () => {
  let ifMatch: string | null = "unset";
  let body: any;
  server.use(
    http.get("https://core.test/v1/configs/by-item/77", () =>
      HttpResponse.json({
        id: "cfg-1",
        itemId: "77",
        kind: "map",
        version: 3,
        config: {
          kind: "map",
          map: { basemap: { style: "s" }, view: { center: [0, 0], zoom: 3 }, layers: [] },
        },
      }),
    ),
    http.put("https://core.test/v1/configs/by-item/77", async ({ request }) => {
      ifMatch = request.headers.get("If-Match");
      body = await request.json();
      return HttpResponse.json({ id: "cfg-1", itemId: "77", kind: "map", version: 4 });
    }),
  );
  const client = makeClient();
  const loaded = await client.getMapConfig("77");
  expect(loaded.baseVersion).toBe(3);
  expect(await client.saveMapConfig("77", loaded)).toBe(4);
  expect(ifMatch).toBe('"3"');
  expect("baseVersion" in body).toBe(false);
  expect("baseVersion" in body.map).toBe(false);
  // client sans version connue : pas d'en-tête (dernier écrivain gagne)
  await client.saveMapConfig("77", { ...loaded, baseVersion: undefined });
  expect(ifMatch).toBe("*"); // REV-383 : écrasement explicite
  server.use(
    http.put("https://core.test/v1/configs/by-item/77", () =>
      HttpResponse.json(
        { title: "Precondition Failed", detail: "stale version: the config is now at version 5" },
        { status: 412 },
      ),
    ),
  );
  await expect(client.saveMapConfig("77", loaded)).rejects.toMatchObject({ status: 412 });
});

// ARC-17 : chaque mode avancé et les effets survivent au rechargement (piège n°5).
test.each([
  { advanced: { kind: "dotDensity", field: "pop", valuePerDot: 50, color: "#dc2626" } },
  { advanced: { kind: "predominant", fields: ["a", "b", "c"] } },
  {
    advanced: {
      kind: "bivariate",
      fieldX: "x",
      fieldY: "y",
      domainX: { min: 0, max: 9 },
      domainY: { min: 1, max: 8 },
      computedAt: "2026-10-12T00:00:00.000Z",
    },
  },
  {
    advanced: {
      kind: "compare",
      fieldA: "a",
      fieldB: "b",
      maxAbs: 12,
      computedAt: "2026-10-12T00:00:00.000Z",
    },
    effects: { bloom: true, shadow: true, blend: true },
  },
])("getMapConfig round-trippe la symbologie avancée %j", async (symbology) => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/77", () =>
      HttpResponse.json({
        id: "cfg-1",
        itemId: "77",
        kind: "map",
        config: {
          kind: "map",
          map: {
            basemap: { style: "https://demo/s.json" },
            view: { center: [1, 47], zoom: 8 },
            layers: [
              {
                id: "c",
                title: "C",
                visible: true,
                kind: "vector",
                tilesUrl: "https://core.test/collections/c/tiles/{z}/{x}/{y}.mvt",
                sourceLayer: "c",
                collectionId: "c",
                geometryKind: "polygon",
                pkColumn: "id",
                symbology,
              },
            ],
          },
        },
      }),
    ),
  );
  const cfg = await makeClient().getMapConfig("77");
  expect((cfg.layers[0] as { symbology?: unknown }).symbology).toEqual(symbology);
});

// Q09 : défauts par kind de toFrontLayer (piège n°5 : chemin de lecture du sas).
test("toFrontLayer : défauts raster/deck/tiles3d quand le cœur omet les champs optionnels", () => {
  const base = { id: "l", title: "L", visible: true };
  expect(toFrontLayer({ ...base, kind: "raster", tilesUrl: null })).toEqual({
    ...base,
    kind: "raster",
    tilesUrl: "",
  });
  expect(toFrontLayer({ ...base, kind: "raster", tilesUrl: "t", opacity: 0 })).toMatchObject({
    opacity: 0,
  });
  expect(toFrontLayer({ ...base, kind: "deck" })).toEqual({
    ...base,
    kind: "deck",
    deckType: "heatmap",
    dataUrl: "",
  });
  expect(toFrontLayer({ ...base, kind: "deck", props: { r: 1 } })).toMatchObject({
    props: { r: 1 },
  });
  expect(toFrontLayer({ ...base, kind: "tiles3d" })).toEqual({ ...base, kind: "tiles3d", url: "" });
});
