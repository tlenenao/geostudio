// SPDX-License-Identifier: Apache-2.0
import { http, HttpResponse } from "msw";
import { server } from "../test/msw/server";
import type { DataSource } from "./types";
import { OWNER_PERMISSIONS } from "../auth/permissions";
import { makeClient } from "../test/itemClientTestClient";

// Les tests qui stubbent `fetch` (copilotTurn…) ne doivent pas fuir sur les suivants.
afterEach(() => vi.unstubAllGlobals());

test("createDatasetItem posts a dataset payload and returns a dataset Item", async () => {
  let body: any;
  server.use(
    http.post("https://core.test/v1/configs", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({ id: "cfg-ds1", kind: "dataset", itemId: "ds-1" }, { status: 201 });
    }),
  );
  const item = await makeClient().createDatasetItem({
    title: "Parcs",
    owner: "alice",
    source: "collection",
    collectionId: "parcs",
  });
  expect(body.config.kind).toBe("dataset");
  expect(body.config.dataset).toEqual({ source: "collection", collectionId: "parcs", columns: {} });
  expect(item).toMatchObject({
    pk: "ds-1",
    resourceType: "dataset",
    title: "Parcs",
    configId: "cfg-ds1",
  });
});

test("getDatasetConfig reads the dataset payload from the by-item config", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/ds-2", () =>
      HttpResponse.json({
        id: "cfg-ds2",
        itemId: "ds-2",
        kind: "dataset",
        config: {
          kind: "dataset",
          dataset: {
            source: "collection",
            collectionId: "parcs",
            columns: { nom: { label: "Nom" } },
          },
        },
      }),
    ),
  );
  const cfg = await makeClient().getDatasetConfig("ds-2");
  expect(cfg).toEqual({
    source: "collection",
    collectionId: "parcs",
    columns: { nom: { label: "Nom" } },
    timeField: null,
    reactsToExtent: false,
    crossFilterLinks: [],
    metrics: {},
    dimensions: {}, // DATA-13 : défaut appliqué à la lecture
    filters: {},
    sourcePipelineId: null,
  });
});

test("getDatasetConfig throws when the config has no dataset payload", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/ds-3", () =>
      HttpResponse.json({ id: "cfg-ds3", itemId: "ds-3", kind: "app", config: { kind: "app" } }),
    ),
  );
  await expect(makeClient().getDatasetConfig("ds-3")).rejects.toThrow();
});

test("resolveDataset (via getDatasetConfig) refait un fetch après expiration du TTL", async () => {
  vi.useFakeTimers();
  try {
    let calls = 0;
    server.use(
      http.get("https://core.test/v1/configs/by-item/ds1", () => {
        calls += 1;
        return HttpResponse.json({
          id: "cfg",
          itemId: "ds1",
          kind: "dataset",
          config: {
            kind: "dataset",
            dataset: { source: "collection", collectionId: "communes", columns: {} },
          },
        });
      }),
    );
    const client = makeClient();
    await client.getDatasetConfig("ds1");
    expect(calls).toBe(1);
    await client.getDatasetConfig("ds1"); // encore dans le TTL
    expect(calls).toBe(1);
    vi.advanceTimersByTime(5 * 60 * 1000 + 1);
    await client.getDatasetConfig("ds1"); // TTL expiré
    expect(calls).toBe(2);
  } finally {
    vi.useRealTimers();
  }
});

test("invalidateDatasetCache force un nouveau fetch avant expiration du TTL", async () => {
  let calls = 0;
  server.use(
    http.get("https://core.test/v1/configs/by-item/ds1", () => {
      calls += 1;
      return HttpResponse.json({
        id: "cfg",
        itemId: "ds1",
        kind: "dataset",
        config: {
          kind: "dataset",
          dataset: { source: "collection", collectionId: "communes", columns: {} },
        },
      });
    }),
  );
  const client = makeClient();
  await client.getDatasetConfig("ds1");
  client.invalidateDatasetCache("ds1");
  await client.getDatasetConfig("ds1");
  expect(calls).toBe(2);
});

test("createBookmarkItem posts a bookmark payload and returns a bookmark Item", async () => {
  server.use(
    http.post("https://core.test/v1/configs", async ({ request }) => {
      const body = (await request.json()) as { title: string; config: unknown };
      expect(body.config).toEqual({
        schemaVersion: 2,
        kind: "bookmark",
        bookmark: {
          appId: "app-1",
          pageId: "page-1",
          timeRange: { from: "2026-01-01", to: "2026-02-01" },
          extent: null,
          crossFilter: {},
        },
      });
      return HttpResponse.json(
        { id: "cfg-bookmark", kind: "bookmark", itemId: "bookmark-1" },
        { status: 201 },
      );
    }),
  );
  const item = await makeClient().createBookmarkItem({
    title: "Ma vue",
    owner: "alice",
    appId: "app-1",
    pageId: "page-1",
    timeRange: { from: "2026-01-01", to: "2026-02-01" },
    extent: null,
    crossFilter: {},
  });
  expect(item).toEqual({
    pk: "bookmark-1",
    resourceType: "bookmark",
    title: "Ma vue",
    abstract: "",
    owner: "alice",
    thumbnailUrl: null,
    date: "",
    configId: "cfg-bookmark",
    isPublished: false,
    permissions: OWNER_PERMISSIONS,
    license: "",
    language: "fr",
  });
});

test("getBookmarkConfig reads the bookmark payload from the by-item config", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/bookmark-1", () =>
      HttpResponse.json({
        id: "cfg-bookmark",
        itemId: "bookmark-1",
        kind: "bookmark",
        config: {
          version: 1,
          kind: "bookmark",
          bookmark: {
            appId: "app-1",
            pageId: "page-1",
            timeRange: { from: "2026-01-01", to: "2026-02-01" },
            extent: null,
            crossFilter: {},
          },
        },
      }),
    ),
  );
  const payload = await makeClient().getBookmarkConfig("bookmark-1");
  expect(payload).toEqual({
    appId: "app-1",
    pageId: "page-1",
    timeRange: { from: "2026-01-01", to: "2026-02-01" },
    extent: null,
    crossFilter: {},
  });
});

test("getBookmarkConfig throws when the config has no bookmark payload", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/bookmark-2", () =>
      HttpResponse.json({
        id: "cfg-x",
        itemId: "bookmark-2",
        kind: "bookmark",
        config: { version: 1, kind: "bookmark" },
      }),
    ),
  );
  await expect(makeClient().getBookmarkConfig("bookmark-2")).rejects.toThrow();
});

test("saveDatasetConfig PUTs the dataset config by item", async () => {
  let method = "";
  let body: any;
  server.use(
    http.put("https://core.test/v1/configs/by-item/ds-4", async ({ request }) => {
      method = request.method;
      body = await request.json();
      return HttpResponse.json({
        id: "cfg-ds4",
        itemId: "ds-4",
        kind: "dataset",
        dataset: body.dataset,
      });
    }),
  );
  await makeClient().saveDatasetConfig("ds-4", {
    source: "collection",
    collectionId: "parcs",
    columns: {},
  });
  expect(method).toBe("PUT");
  expect(body.kind).toBe("dataset");
  expect(body.dataset.collectionId).toBe("parcs");
});

test("getDatasetConfig/saveDatasetConfig round-trip timeField/reactsToExtent", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/ds-1", () =>
      HttpResponse.json({
        config: {
          dataset: {
            source: "collection",
            collectionId: "parcs",
            columns: {},
            timeField: "date_releve",
            reactsToExtent: true,
          },
        },
      }),
    ),
  );
  const config = await makeClient().getDatasetConfig("ds-1");
  expect(config.timeField).toBe("date_releve");
  expect(config.reactsToExtent).toBe(true);

  let putBody: Record<string, unknown> | null = null;
  server.use(
    http.put("https://core.test/v1/configs/by-item/ds-1", async ({ request }) => {
      putBody = (await request.json()) as Record<string, unknown>;
      return HttpResponse.json({});
    }),
  );
  await makeClient().saveDatasetConfig("ds-1", { ...config, reactsToExtent: false });
  expect((putBody!.dataset as Record<string, unknown>).reactsToExtent).toBe(false);
});

test("getDatasetConfig includes crossFilterLinks from the wire response", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/ds-1", () =>
      HttpResponse.json({
        id: "cfg-ds1",
        itemId: "ds-1",
        kind: "dataset",
        config: {
          version: 1,
          kind: "dataset",
          dataset: {
            source: "collection",
            collectionId: "parcs",
            columns: {},
            crossFilterLinks: [
              {
                targetDatasetId: "ds-2",
                mode: "attribute",
                sourceField: "commune",
                targetField: "nom",
              },
            ],
          },
        },
      }),
    ),
  );
  const config = await makeClient().getDatasetConfig("ds-1");
  expect(config.crossFilterLinks).toEqual([
    { targetDatasetId: "ds-2", mode: "attribute", sourceField: "commune", targetField: "nom" },
  ]);
});

test("getDatasetConfig defaults crossFilterLinks to an empty array when absent from the wire", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/ds-1", () =>
      HttpResponse.json({
        id: "cfg-ds1",
        itemId: "ds-1",
        kind: "dataset",
        config: {
          version: 1,
          kind: "dataset",
          dataset: { source: "collection", collectionId: "parcs", columns: {} },
        },
      }),
    ),
  );
  const config = await makeClient().getDatasetConfig("ds-1");
  expect(config.crossFilterLinks).toEqual([]);
});

test("saveDatasetConfig sends crossFilterLinks as-is and caches it for later reads", async () => {
  let posted: unknown;
  server.use(
    http.put("https://core.test/v1/configs/by-item/ds-1", async ({ request }) => {
      posted = await request.json();
      return HttpResponse.json(undefined, { status: 204 });
    }),
  );
  await makeClient().saveDatasetConfig("ds-1", {
    source: "collection",
    collectionId: "parcs",
    columns: {},
    crossFilterLinks: [{ targetDatasetId: "ds-2", mode: "spatial", precision: "bbox" }],
  });
  expect((posted as { dataset: { crossFilterLinks: unknown } }).dataset.crossFilterLinks).toEqual([
    { targetDatasetId: "ds-2", mode: "spatial", precision: "bbox" },
  ]);
});

test("getDatasetConfig returns an arcgis-shaped DatasetConfig for an arcgis-sourced dataset", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/ds-arcgis-4", () =>
      HttpResponse.json({
        id: "cfg-arc4",
        itemId: "ds-arcgis-4",
        kind: "dataset",
        config: {
          kind: "dataset",
          dataset: { source: "arcgis", arcgisItemId: "layer-12", columns: {} },
        },
      }),
    ),
  );
  const config = await makeClient().getDatasetConfig("ds-arcgis-4");
  expect(config).toMatchObject({ source: "arcgis", arcgisItemId: "layer-12" });
});

test("createDatasetItem with source=arcgis posts an arcgis dataset payload", async () => {
  let postBody: Record<string, unknown> | null = null;
  server.use(
    http.post("https://core.test/v1/configs", async ({ request }) => {
      postBody = (await request.json()) as Record<string, unknown>;
      return HttpResponse.json({ id: "cfg-9", kind: "dataset", itemId: "ds-9" });
    }),
  );
  const item = await makeClient().createDatasetItem({
    title: "Bâtiments (live)",
    owner: "alice",
    source: "arcgis",
    arcgisItemId: "layer-13",
  });
  expect(item.pk).toBe("ds-9");
  const config = postBody!.config as Record<string, unknown>;
  expect(config.dataset).toEqual({ source: "arcgis", arcgisItemId: "layer-13", columns: {} });
});

test("listFeatureLayers fetches /harvest/feature-layers", async () => {
  server.use(
    http.get("https://core.test/v1/harvest/feature-layers", () =>
      HttpResponse.json({ layers: [{ id: "layer-1", title: "Bâtiments" }] }),
    ),
  );
  const layers = await makeClient().listFeatureLayers();
  expect(layers).toEqual([{ id: "layer-1", title: "Bâtiments" }]);
});

test("REV-271 : getDatasetConfig expose la version, saveDatasetConfig l'envoie en If-Match et la met en cache ; rollbackConfig invalide le cache", async () => {
  let reads = 0;
  let ifMatch: string | null = "unset";
  server.use(
    http.get("https://core.test/v1/configs/by-item/ds-71", () => {
      reads += 1;
      return HttpResponse.json({
        id: "cfg-ds71",
        itemId: "ds-71",
        kind: "dataset",
        version: reads,
        config: { kind: "dataset", dataset: { source: "collection", collectionId: "parcs" } },
      });
    }),
    http.put("https://core.test/v1/configs/by-item/ds-71", async ({ request }) => {
      ifMatch = request.headers.get("If-Match");
      return HttpResponse.json({ id: "cfg-ds71", itemId: "ds-71", kind: "dataset", version: 10 });
    }),
    http.post("https://core.test/v1/configs/cfg-ds71/rollback", () =>
      HttpResponse.json({ id: "cfg-ds71", itemId: "ds-71", kind: "dataset", version: 11 }),
    ),
  );
  const client = makeClient();
  const loaded = await client.getDatasetConfig("ds-71");
  expect(loaded.baseVersion).toBe(1);
  expect(await client.saveDatasetConfig("ds-71", loaded)).toBe(10);
  expect(ifMatch).toBe('"1"');
  // la lecture suivante (cache) voit la version écrite, pas l'ancienne
  expect((await client.getDatasetConfig("ds-71")).baseVersion).toBe(10);
  expect(reads).toBe(1);
  // rollbackConfig relit by-item (reads=2) puis invalide le cache dataset
  await client.rollbackConfig("ds-71", 1);
  expect((await client.getDatasetConfig("ds-71")).baseVersion).toBe(3);
  // le corps PUT ne contient jamais baseVersion
  let body: any;
  server.use(
    http.put("https://core.test/v1/configs/by-item/ds-71", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({ version: 12 });
    }),
  );
  await client.saveDatasetConfig("ds-71", loaded);
  expect("baseVersion" in body.dataset).toBe(false);
});

test("DATA-13 : ratio et dimensions survivent au rechargement et partent résolus dans l'agrégat", async () => {
  const dataset = {
    source: "collection",
    collectionId: "villes",
    columns: {},
    metrics: {
      pop: { field: "pop", agg: "sum" },
      surf: { field: "surface", agg: "sum" },
      densite: { agg: "ratio", numerator: "pop", denominator: "surf" },
    },
    dimensions: { mois: { field: "jour", bucket: "month" } },
  };
  server.use(
    http.get("https://core.test/v1/configs/by-item/ds-r", () =>
      HttpResponse.json({
        id: "cfg-r",
        itemId: "ds-r",
        kind: "dataset",
        config: { version: 1, kind: "dataset", dataset },
      }),
    ),
  );
  const client = makeClient();
  const cfg = await client.getDatasetConfig("ds-r");
  expect(cfg.dimensions).toEqual(dataset.dimensions);
  expect(cfg.metrics?.densite).toEqual(dataset.metrics.densite);
  let posted: Record<string, unknown> | undefined;
  server.use(
    http.post("https://core.test/v1/collections/villes/aggregate", async ({ request }) => {
      posted = (await request.json()) as Record<string, unknown>;
      return HttpResponse.json({ categoryKey: "jour", rows: [] });
    }),
  );
  await client.queryDataSource({
    id: "s",
    type: "statistics",
    service: "core",
    layer: "",
    datasetId: "ds-r",
    query: { dimensions: ["mois"], measures: [{ metric: "densite" }] },
  });
  expect(posted).toMatchObject({
    groupBy: "jour",
    bucket: "month",
    measures: [
      {
        agg: "ratio",
        label: "densite",
        numerator: { field: "pop", agg: "sum" },
        denominator: { field: "surface", agg: "sum" },
      },
    ],
  });
  expect(posted!.filters).toBeUndefined();
});

test("DATA-13 : le filtre du dataset survit au rechargement et s'applique à l'agrégat, /items et l'export", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/ds-f", () =>
      HttpResponse.json({
        id: "cfg-f",
        itemId: "ds-f",
        kind: "dataset",
        config: {
          version: 1,
          kind: "dataset",
          dataset: {
            source: "collection",
            collectionId: "villes",
            columns: {},
            filters: { statut: "ouvert" },
          },
        },
      }),
    ),
  );
  const client = makeClient("tok");
  expect((await client.getDatasetConfig("ds-f")).filters).toEqual({ statut: "ouvert" });
  let posted: Record<string, unknown> | undefined;
  let exported: URL | undefined;
  server.use(
    http.post("https://core.test/v1/collections/villes/aggregate", async ({ request }) => {
      posted = (await request.json()) as Record<string, unknown>;
      return HttpResponse.json({ categoryKey: "group", rows: [] });
    }),
    http.get("https://core.test/v1/collections/villes/export/items", ({ request }) => {
      exported = new URL(request.url);
      return new HttpResponse("a\n", {
        headers: {
          "Content-Type": "text/csv",
          "Content-Disposition": 'attachment; filename="v.csv"',
        },
      });
    }),
  );
  const stats: DataSource = {
    id: "s",
    type: "statistics",
    service: "core",
    layer: "",
    datasetId: "ds-f",
    query: { statut: "clos" },
  };
  await client.queryDataSource(stats);
  expect((posted!.filters as Record<string, string>).statut).toBe("ouvert");
  const feats: DataSource = { ...stats, type: "features" };
  expect(new URL(client.featuresUrl(feats)).searchParams.get("statut")).toBe("ouvert");
  await client.exportDataSource(feats, "csv");
  expect(exported!.searchParams.get("statut")).toBe("ouvert");
});
