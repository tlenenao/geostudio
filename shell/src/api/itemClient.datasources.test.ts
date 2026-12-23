// SPDX-License-Identifier: Apache-2.0
import { http, HttpResponse } from "msw";
import { server } from "../test/msw/server";
import type { DataSource } from "./types";
import { exactStatisticsSource } from "../builder/widgets/exactAggregate";
import { makeClient } from "../test/itemClientTestClient";

// Les tests qui stubbent `fetch` (copilotTurn…) ne doivent pas fuir sur les suivants.
afterEach(() => vi.unstubAllGlobals());

test("featuresUrl resolves datasetId to the dataset's collectionId once cached", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/ds-5", () =>
      HttpResponse.json({
        id: "cfg-ds5",
        itemId: "ds-5",
        kind: "dataset",
        config: {
          kind: "dataset",
          dataset: { source: "collection", collectionId: "parcs", columns: {} },
        },
      }),
    ),
  );
  const client = makeClient();
  // Cache-miss: falls back to source.layer (empty) until something warms the cache.
  expect(
    client.featuresUrl({
      id: "s1",
      type: "features",
      service: "core",
      layer: "",
      datasetId: "ds-5",
      query: {},
    }),
  ).toBe("https://core.test/v1/collections//items");
  await client.getDatasetConfig("ds-5"); // warms the cache
  expect(
    client.featuresUrl({
      id: "s1",
      type: "features",
      service: "core",
      layer: "",
      datasetId: "ds-5",
      query: {},
    }),
  ).toBe("https://core.test/v1/collections/parcs/items");
});

test("queryDataSource resolves datasetId to the dataset's collectionId before fetching features", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/ds-6", () =>
      HttpResponse.json({
        id: "cfg-ds6",
        itemId: "ds-6",
        kind: "dataset",
        config: {
          kind: "dataset",
          dataset: { source: "collection", collectionId: "parcs", columns: {} },
        },
      }),
    ),
    http.get("https://core.test/v1/collections/parcs/items", () =>
      HttpResponse.json({ features: [{ id: 1, properties: { nom: "Le Parc" } }] }),
    ),
  );
  const records = await makeClient().queryDataSource({
    id: "s1",
    type: "features",
    service: "core",
    layer: "",
    datasetId: "ds-6",
    query: {},
  });
  expect(records).toEqual([{ id: 1, properties: { nom: "Le Parc" }, geometry: undefined }]);
});

test("queryDataSourcePage returns the real total (numberMatched) beside the truncated page (P29.05)", async () => {
  server.use(
    http.get("https://core.test/v1/collections/gros/items", () =>
      HttpResponse.json({
        numberMatched: 500000,
        features: [{ id: 1, properties: { nom: "A" } }],
      }),
    ),
  );
  const page = await makeClient().queryDataSourcePage!({
    id: "s1",
    type: "features",
    service: "core",
    layer: "gros",
    query: {},
  });
  expect(page.total).toBe(500000);
  expect(page.records).toHaveLength(1);
});

test("queryDataSourcePage reports total null when the page is keyset (no numberMatched, REV-279a)", async () => {
  server.use(
    http.get("https://core.test/v1/collections/gros/items", () =>
      HttpResponse.json({ features: [{ id: 1, properties: { nom: "A" } }] }),
    ),
  );
  const page = await makeClient().queryDataSourcePage!({
    id: "s1",
    type: "features",
    service: "core",
    layer: "gros",
    query: {},
  });
  expect(page.total).toBeNull();
});

test("queryDataSourcePage flags a capped total as a lower bound (numberMatchedLowerBound)", async () => {
  server.use(
    http.get("https://core.test/v1/collections/gros/items", () =>
      HttpResponse.json({
        numberMatched: 100000,
        numberMatchedLowerBound: true,
        features: [{ id: 1, properties: { nom: "A" } }],
      }),
    ),
  );
  const page = await makeClient().queryDataSourcePage!({
    id: "s1",
    type: "features",
    service: "core",
    layer: "gros",
    query: {},
  });
  expect(page.total).toBe(100000);
  expect(page.totalIsLowerBound).toBe(true);
});

test("a features source forwards its bbox (extent / spatial cross-filter) to /items", async () => {
  let seen = "";
  server.use(
    http.get("https://core.test/v1/collections/gros/items", ({ request }) => {
      seen = new URL(request.url).searchParams.get("bbox") ?? "";
      return HttpResponse.json({ numberMatched: 0, features: [] });
    }),
  );
  await makeClient().queryDataSourcePage!({
    id: "s1",
    type: "features",
    service: "core",
    layer: "gros",
    query: { bbox: "4,45,5,46", limit: 10, offset: 20, sortby: "-nom" },
  });
  expect(seen).toBe("4,45,5,46");
});

// Revue T14 (I2) : la page features (et son total) et l'agrégat exact de l'indicateur
// appliquent la même emprise — sinon la valeur « exacte » ne porte pas le filtre de la page.
test("an indicator's page and its exact aggregate receive the same bbox", async () => {
  let pageBbox = "";
  let aggBody: Record<string, unknown> = {};
  server.use(
    http.get("https://core.test/v1/collections/gros/items", ({ request }) => {
      pageBbox = new URL(request.url).searchParams.get("bbox") ?? "";
      return HttpResponse.json({ numberMatched: 5000, features: [] });
    }),
    http.post("https://core.test/v1/collections/gros/aggregate", async ({ request }) => {
      aggBody = (await request.json()) as Record<string, unknown>;
      return HttpResponse.json({ categoryKey: "group", rows: [{ group: "Total", value: 1 }] });
    }),
  );
  const source: DataSource = {
    id: "s1",
    type: "features",
    service: "core",
    layer: "gros",
    query: { bbox: "4,45,5,46", commune: "Lyon" },
  };
  const client = makeClient();
  await client.queryDataSourcePage!(source);
  await client.queryDataSource(exactStatisticsSource(source, "sum", "pop")!);
  expect(pageBbox).toBe("4,45,5,46");
  expect(aggBody.bbox).toEqual([4, 45, 5, 46]);
  expect(aggBody.filters).toEqual({ commune: "Lyon" });
});

// I1 (revue finale v1/data) : l'emprise d'une carte dézoomée ou à cheval sur l'antiméridien
// (`map.getBounds()` non replié) est normalisée au point unique partagé par la page, le total,
// l'agrégat exact et l'export — jamais de longitude hors ±180 envoyée au cœur (400).
test("an unwrapped map extent is normalized for /items and the exact aggregate", async () => {
  const pageBboxes: string[] = [];
  const aggBboxes: unknown[] = [];
  server.use(
    http.get("https://core.test/v1/collections/gros/items", ({ request }) => {
      pageBboxes.push(new URL(request.url).searchParams.get("bbox") ?? "");
      return HttpResponse.json({ numberMatched: 0, features: [] });
    }),
    http.post("https://core.test/v1/collections/gros/aggregate", async ({ request }) => {
      aggBboxes.push(((await request.json()) as Record<string, unknown>).bbox);
      return HttpResponse.json({ categoryKey: "group", rows: [{ group: "Total", value: 1 }] });
    }),
  );
  const client = makeClient();
  for (const bbox of ["-212,-60,212,80", "170,0,190,10"]) {
    const source: DataSource = {
      id: "s1",
      type: "features",
      service: "core",
      layer: "gros",
      query: { bbox },
    };
    await client.queryDataSourcePage!(source);
    await client.queryDataSource(exactStatisticsSource(source, "sum", "pop")!);
    expect(client.featuresUrl(source)).not.toMatch(/bbox=[^&]*(212|190)/);
  }
  expect(pageBboxes).toEqual(["-180,-60,180,80", "170,0,-170,10"]);
  expect(aggBboxes).toEqual([
    [-180, -60, 180, 80],
    [170, 0, -170, 10],
  ]);
  // Un bbox projeté (`bbox-crs`) n'est pas en degrés : jamais replié.
  await client.queryDataSourcePage!({
    id: "s2",
    type: "features",
    service: "core",
    layer: "gros",
    query: {
      bbox: "650000,6800000,660000,6810000",
      "bbox-crs": "http://www.opengis.net/def/crs/EPSG/0/2154",
    },
  });
  expect(pageBboxes.at(-1)).toBe("650000,6800000,660000,6810000");
});

test("featuresUrl routes an arcgis-sourced dataset to /datasets/{datasetItemId}/arcgis/items", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/ds-arcgis-1", () =>
      HttpResponse.json({
        id: "cfg-arc1",
        itemId: "ds-arcgis-1",
        kind: "dataset",
        config: {
          kind: "dataset",
          dataset: { source: "arcgis", arcgisItemId: "layer-9", columns: {} },
        },
      }),
    ),
  );
  const client = makeClient();
  await client.getDatasetConfig("ds-arcgis-1"); // warms the cache
  expect(
    client.featuresUrl({
      id: "s1",
      type: "features",
      service: "core",
      layer: "",
      datasetId: "ds-arcgis-1",
      query: {},
    }),
  ).toBe("https://core.test/v1/datasets/ds-arcgis-1/arcgis/items");
});

test("featuresUrl keys the arcgis proxy URL on the dataset item id, not the arcgis layer id", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/ds-999", () =>
      HttpResponse.json({
        id: "cfg-arc999",
        itemId: "ds-999",
        kind: "dataset",
        config: {
          kind: "dataset",
          dataset: { source: "arcgis", arcgisItemId: "totally-different-layer-id", columns: {} },
        },
      }),
    ),
  );
  const client = makeClient();
  await client.getDatasetConfig("ds-999"); // warms the cache
  expect(
    client.featuresUrl({
      id: "s1",
      type: "features",
      service: "core",
      layer: "",
      datasetId: "ds-999",
      query: {},
    }),
  ).toBe("https://core.test/v1/datasets/ds-999/arcgis/items");
});

test("queryDataSource fetches features from the arcgis proxy for an arcgis-sourced dataset", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/ds-arcgis-2", () =>
      HttpResponse.json({
        id: "cfg-arc2",
        itemId: "ds-arcgis-2",
        kind: "dataset",
        config: {
          kind: "dataset",
          dataset: { source: "arcgis", arcgisItemId: "layer-10", columns: {} },
        },
      }),
    ),
    http.get("https://core.test/v1/datasets/ds-arcgis-2/arcgis/items", () =>
      HttpResponse.json({
        type: "FeatureCollection",
        features: [{ id: 1, properties: { nom: "Bât" } }],
      }),
    ),
  );
  const records = await makeClient().queryDataSource({
    id: "s1",
    type: "features",
    service: "core",
    layer: "",
    datasetId: "ds-arcgis-2",
    query: {},
  });
  expect(records).toEqual([{ id: 1, properties: { nom: "Bât" }, geometry: undefined }]);
});

test("queryDataSource posts aggregate queries to the arcgis proxy for an arcgis-sourced dataset", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/ds-arcgis-3", () =>
      HttpResponse.json({
        id: "cfg-arc3",
        itemId: "ds-arcgis-3",
        kind: "dataset",
        config: {
          kind: "dataset",
          dataset: { source: "arcgis", arcgisItemId: "layer-11", columns: {} },
        },
      }),
    ),
    http.post("https://core.test/v1/datasets/ds-arcgis-3/arcgis/aggregate", () =>
      HttpResponse.json({ categoryKey: "group", rows: [{ group: "Total", value: 4 }] }),
    ),
  );
  const records = await makeClient().queryDataSource({
    id: "s1",
    type: "statistics",
    service: "core",
    layer: "",
    datasetId: "ds-arcgis-3",
    query: { agg: "count" },
  });
  expect(records).toEqual([{ id: "Total", properties: { group: "Total", value: 4 } }]);
});

test("featuresUrl builds the core items url", () => {
  const url = makeClient().featuresUrl({
    id: "d",
    type: "features",
    service: "core",
    layer: "public.parcs",
    query: {},
  });
  expect(url).toBe("https://core.test/v1/collections/public.parcs/items");
});

test("queryDataSource maps a feature collection to records", async () => {
  server.use(
    http.get("https://core.test/v1/collections/public.parcs/items", () =>
      HttpResponse.json({
        type: "FeatureCollection",
        features: [
          {
            type: "Feature",
            id: 1,
            properties: { nom: "Parc A" },
            geometry: { type: "Point", coordinates: [1, 2] },
          },
          { type: "Feature", properties: { nom: "Parc B" }, geometry: null },
        ],
      }),
    ),
  );
  const records = await makeClient().queryDataSource({
    id: "d",
    type: "features",
    service: "core",
    layer: "public.parcs",
    query: {},
  });
  expect(records).toHaveLength(2);
  expect(records[0]).toMatchObject({ id: 1, properties: { nom: "Parc A" } });
  // Missing feature id falls back to the index.
  expect(records[1].id).toBe(1);
});

test("queryDataSource returns inline records for a static source", async () => {
  const records = await makeClient().queryDataSource({
    id: "s",
    type: "static",
    service: "",
    layer: "",
    query: { records: [{ id: "a", properties: { v: 1 } }] },
  });
  expect(records).toEqual([{ id: "a", properties: { v: 1 } }]);
});

test("queryDataSource throws when the feature request fails", async () => {
  server.use(
    http.get(
      "https://core.test/v1/collections/x/items",
      () => new HttpResponse(null, { status: 500 }),
    ),
  );
  await expect(
    makeClient().queryDataSource({
      id: "d",
      type: "features",
      service: "core",
      layer: "x",
      query: {},
    }),
  ).rejects.toThrow();
});

test("featuresUrl appends scalar query entries as sorted filter params", () => {
  const url = makeClient().featuresUrl({
    id: "d",
    type: "features",
    service: "core",
    layer: "parcs",
    query: { nom: "Parc A", limit: 10 },
  });
  expect(url).toBe("https://core.test/v1/collections/parcs/items?limit=10&nom=Parc+A");
});

test("featuresUrl omits empty/nullish query entries", () => {
  const url = makeClient().featuresUrl({
    id: "d",
    type: "features",
    service: "core",
    layer: "parcs",
    query: { nom: "", ville: undefined as unknown as string },
  });
  expect(url).toBe("https://core.test/v1/collections/parcs/items");
});

test("queryDataSource aggregates a statistics source by count per group", async () => {
  server.use(
    http.post("https://core.test/v1/collections/villes/aggregate", () =>
      HttpResponse.json({
        categoryKey: "region",
        rows: [
          { region: "Nord", value: 2 },
          { region: "Sud", value: 1 },
        ],
      }),
    ),
  );
  const records = await makeClient().queryDataSource({
    id: "s",
    type: "statistics",
    service: "core",
    layer: "villes",
    query: { groupBy: "region", agg: "count" },
  });
  expect(records).toEqual([
    { id: "Nord", properties: { region: "Nord", value: 2 } },
    { id: "Sud", properties: { region: "Sud", value: 1 } },
  ]);
});

test("queryDataSource supports sum/avg/min/max aggregations per group", async () => {
  const run = async (agg: string) => {
    server.use(
      http.post("https://core.test/v1/collections/villes/aggregate", () =>
        HttpResponse.json({
          categoryKey: "region",
          rows: [
            {
              region: "Nord",
              value: agg === "sum" ? 30 : agg === "avg" ? 15 : agg === "min" ? 10 : 20,
            },
            { region: "Sud", value: 6 },
          ],
        }),
      ),
    );
    return makeClient().queryDataSource({
      id: "s",
      type: "statistics",
      service: "core",
      layer: "villes",
      query: { groupBy: "region", agg, field: "pop" },
    });
  };
  expect(await run("sum")).toEqual([
    { id: "Nord", properties: { region: "Nord", value: 30 } },
    { id: "Sud", properties: { region: "Sud", value: 6 } },
  ]);
  expect(await run("avg")).toEqual([
    { id: "Nord", properties: { region: "Nord", value: 15 } },
    { id: "Sud", properties: { region: "Sud", value: 6 } },
  ]);
  expect(await run("min")).toEqual([
    { id: "Nord", properties: { region: "Nord", value: 10 } },
    { id: "Sud", properties: { region: "Sud", value: 6 } },
  ]);
  expect(await run("max")).toEqual([
    { id: "Nord", properties: { region: "Nord", value: 20 } },
    { id: "Sud", properties: { region: "Sud", value: 6 } },
  ]);
});

test("queryDataSource pivots a statistics source into one column per split value", async () => {
  server.use(
    http.post("https://core.test/v1/collections/villes/aggregate", () =>
      HttpResponse.json({
        categoryKey: "region",
        rows: [
          { region: "Nord", "2025": 10, "2026": 12 },
          { region: "Sud", "2025": 5, "2026": 0 },
        ],
      }),
    ),
  );
  const records = await makeClient().queryDataSource({
    id: "s",
    type: "statistics",
    service: "core",
    layer: "villes",
    query: { groupBy: "region", split: "annee", agg: "sum", field: "pop" },
  });
  expect(records).toEqual([
    { id: "Nord", properties: { region: "Nord", "2025": 10, "2026": 12 } },
    { id: "Sud", properties: { region: "Sud", "2025": 5, "2026": 0 } },
  ]);
});

test("queryDataSource produces one wide column per measure", async () => {
  server.use(
    http.post("https://core.test/v1/collections/villes/aggregate", () =>
      HttpResponse.json({
        categoryKey: "region",
        rows: [{ region: "Nord", Population: 30, avg_rev: 6 }],
      }),
    ),
  );
  const records = await makeClient().queryDataSource({
    id: "s",
    type: "statistics",
    service: "core",
    layer: "villes",
    query: {
      groupBy: "region",
      measures: [
        { field: "pop", agg: "sum", label: "Population" },
        { field: "rev", agg: "avg" },
      ],
    },
  });
  expect(records).toEqual([
    { id: "Nord", properties: { region: "Nord", Population: 30, avg_rev: 6 } },
  ]);
});

test("queryDataSource sends a bbox query key as body.bbox, not as a filter", async () => {
  let posted: Record<string, unknown> | null = null;
  server.use(
    http.post("https://core.test/v1/collections/villes/aggregate", async ({ request }) => {
      posted = (await request.json()) as Record<string, unknown>;
      return HttpResponse.json({ categoryKey: "region", rows: [] });
    }),
  );
  await makeClient().queryDataSource({
    id: "s",
    type: "statistics",
    service: "core",
    layer: "villes",
    query: { groupBy: "region", agg: "count", bbox: "1,2,3,4" },
  });
  expect(posted!.bbox).toEqual([1, 2, 3, 4]);
  expect(posted!.filters).toBeUndefined();
});

test("queryDataSource sends a geomIntersects query key as body.geomIntersects", async () => {
  const geom = { type: "Point", coordinates: [1, 2] };
  let posted: { geomIntersects?: unknown } | undefined;
  server.use(
    http.post("https://core.test/v1/collections/villes/aggregate", async ({ request }) => {
      posted = (await request.json()) as { geomIntersects?: unknown };
      return HttpResponse.json({ categoryKey: "group", rows: [] });
    }),
  );
  await makeClient().queryDataSource({
    id: "src-1",
    type: "statistics",
    service: "core",
    layer: "villes",
    query: { groupBy: "region", agg: "count", geomIntersects: geom },
  });
  expect(posted!.geomIntersects).toEqual(geom);
});

test("queryDataSource sends a bucket query key as body.bucket, not as a filter", async () => {
  let posted: Record<string, unknown> | null = null;
  server.use(
    http.post("https://core.test/v1/collections/villes/aggregate", async ({ request }) => {
      posted = (await request.json()) as Record<string, unknown>;
      return HttpResponse.json({ categoryKey: "annee", rows: [] });
    }),
  );
  await makeClient().queryDataSource({
    id: "s",
    type: "statistics",
    service: "core",
    layer: "villes",
    query: { groupBy: "annee", bucket: "week", agg: "count" },
  });
  expect(posted!.bucket).toBe("week");
  expect(posted!.filters).toBeUndefined();
});

test("queryDataSource sends an array groupBy as-is in the aggregate request body", async () => {
  let posted: Record<string, unknown> | null = null;
  server.use(
    http.post("https://core.test/v1/collections/villes/aggregate", async ({ request }) => {
      posted = (await request.json()) as Record<string, unknown>;
      return HttpResponse.json({ categoryKey: ["region", "annee"], rows: [] });
    }),
  );
  await makeClient().queryDataSource({
    id: "s",
    type: "statistics",
    service: "core",
    layer: "villes",
    query: { groupBy: ["region", "annee"], agg: "count" },
  });
  expect(posted!.groupBy).toEqual(["region", "annee"]);
});

test("queryDataSource builds a composite id when categoryKey is a multi-field array", async () => {
  server.use(
    http.post("https://core.test/v1/collections/villes/aggregate", () =>
      HttpResponse.json({
        categoryKey: ["region", "annee"],
        rows: [{ region: "Nord", annee: "2025", value: 10 }],
      }),
    ),
  );
  const records = await makeClient().queryDataSource({
    id: "s",
    type: "statistics",
    service: "core",
    layer: "villes",
    query: { groupBy: ["region", "annee"], agg: "sum", field: "pop" },
  });
  expect(records).toEqual([
    { id: "Nord|2025", properties: { region: "Nord", annee: "2025", value: 10 } },
  ]);
});

test("queryDataSource sends a bins query key as body.bins, not as a filter", async () => {
  let posted: Record<string, unknown> | null = null;
  server.use(
    http.post("https://core.test/v1/collections/villes/aggregate", async ({ request }) => {
      posted = (await request.json()) as Record<string, unknown>;
      return HttpResponse.json({ categoryKey: "bucketIndex", rows: [] });
    }),
  );
  await makeClient().queryDataSource({
    id: "s",
    type: "statistics",
    service: "core",
    layer: "villes",
    query: { field: "pop", bins: 5 },
  });
  expect(posted!.bins).toBe(5);
  expect(posted!.filters).toBeUndefined();
});

test("queryDataSource sends a percentile query's p as body.p, not as a filter", async () => {
  let posted: Record<string, unknown> | null = null;
  server.use(
    http.post("https://core.test/v1/collections/villes/aggregate", async ({ request }) => {
      posted = (await request.json()) as Record<string, unknown>;
      return HttpResponse.json({ categoryKey: "region", rows: [] });
    }),
  );
  await makeClient().queryDataSource({
    id: "s",
    type: "statistics",
    service: "core",
    layer: "villes",
    query: { groupBy: "region", agg: "percentile", field: "pop", p: 90 },
  });
  expect(posted!.p).toBe(90);
  expect(posted!.filters).toBeUndefined();
});

test("queryDataSource carries a per-measure p into body.measures[i].p", async () => {
  let posted: Record<string, unknown> | null = null;
  server.use(
    http.post("https://core.test/v1/collections/villes/aggregate", async ({ request }) => {
      posted = (await request.json()) as Record<string, unknown>;
      return HttpResponse.json({ categoryKey: "region", rows: [] });
    }),
  );
  await makeClient().queryDataSource({
    id: "s",
    type: "statistics",
    service: "core",
    layer: "villes",
    query: {
      groupBy: "region",
      measures: [{ field: "pop", agg: "percentile", p: 90 }],
    },
  });
  expect(posted!.measures).toEqual([{ field: "pop", agg: "percentile", label: undefined, p: 90 }]);
});

test("sampleCollectionField posts sample+field and returns bare numeric values", async () => {
  let posted: Record<string, unknown> | null = null;
  server.use(
    http.post("https://core.test/v1/collections/communes/aggregate", async ({ request }) => {
      posted = (await request.json()) as Record<string, unknown>;
      return HttpResponse.json({ categoryKey: "value", rows: [{ value: 1 }, { value: 2.5 }] });
    }),
  );
  const values = await makeClient().sampleCollectionField("communes", "population", 500);
  expect(values).toEqual([1, 2.5]);
  expect(posted).toEqual({ field: "population", sample: 500 });
});

test("featuresUrl strips reserved statistics keys but keeps filter params", () => {
  const url = makeClient().featuresUrl({
    id: "s",
    type: "statistics",
    service: "core",
    layer: "villes",
    query: { groupBy: "region", split: "annee", agg: "sum", field: "pop", annee_filtre: 2026 },
  });
  expect(url).toBe("https://core.test/v1/collections/villes/items?annee_filtre=2026");
});

test("exportDataSource posts the aggregate body and extracts the filename for a statistics source", async () => {
  let posted: unknown;
  server.use(
    http.post("https://core.test/v1/collections/parcs/export", async ({ request }) => {
      posted = await request.json();
      const url = new URL(request.url);
      expect(url.searchParams.get("format")).toBe("csv");
      return new HttpResponse("region,count\nNord,3\n", {
        headers: {
          "Content-Type": "text/csv",
          "Content-Disposition": 'attachment; filename="parcs-20260807-120000.csv"',
        },
      });
    }),
  );
  const source: DataSource = {
    id: "s1",
    type: "statistics",
    service: "core",
    layer: "parcs",
    query: { groupBy: "region", agg: "count" },
  };
  const { blob, filename } = await makeClient("tok").exportDataSource(source, "csv");
  expect(filename).toBe("parcs-20260807-120000.csv");
  expect(await blob?.text()).toBe("region,count\nNord,3\n");
  expect(posted).toEqual({ groupBy: "region", agg: "count" });
});

test("exportDataSource GETs the items-export route for a non-statistics source", async () => {
  server.use(
    http.get("https://core.test/v1/collections/parcs/export/items", ({ request }) => {
      const url = new URL(request.url);
      expect(url.searchParams.get("format")).toBe("geojson");
      // DATA-06 (jumelle de /items) : l'export porte l'emprise de la source.
      expect(url.searchParams.get("bbox")).toBe("4,45,5,46");
      return new HttpResponse('{"type":"FeatureCollection","features":[]}', {
        headers: {
          "Content-Type": "application/geo+json",
          "Content-Disposition": 'attachment; filename="parcs.geojson"',
        },
      });
    }),
  );
  const source: DataSource = {
    id: "s1",
    type: "features",
    service: "core",
    layer: "parcs",
    query: { bbox: "4,45,5,46" },
  };
  const { filename } = await makeClient("tok").exportDataSource(source, "geojson");
  expect(filename).toBe("parcs.geojson");
});

test("exportDataSource dispatches to the arcgis export route for an arcgis-sourced dataset", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/ds1", () =>
      HttpResponse.json({
        config: { dataset: { source: "arcgis", arcgisItemId: "ext1", columns: {} } },
      }),
    ),
    http.post(
      "https://core.test/v1/datasets/ds1/arcgis/export",
      () =>
        new HttpResponse("a,b\n1,2\n", {
          headers: {
            "Content-Type": "text/csv",
            "Content-Disposition": 'attachment; filename="x.csv"',
          },
        }),
    ),
  );
  const source: DataSource = {
    id: "s1",
    type: "statistics",
    service: "core",
    layer: "",
    datasetId: "ds1",
    query: {},
  };
  const { filename } = await makeClient("tok").exportDataSource(source, "csv");
  expect(filename).toBe("x.csv");
});

test("exportDataSource falls back to a generic filename when Content-Disposition is missing", async () => {
  server.use(
    http.get(
      "https://core.test/v1/collections/parcs/export/items",
      () => new HttpResponse("[]", { headers: { "Content-Type": "application/geo+json" } }),
    ),
  );
  const source: DataSource = {
    id: "s1",
    type: "features",
    service: "core",
    layer: "parcs",
    query: { bbox: "4,45,5,46" },
  };
  const { filename } = await makeClient("tok").exportDataSource(source, "geojson");
  expect(filename).toBe("export");
});

test("sampleDataSourceField résout collectionId via resolveDataset puis échantillonne", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/ds1", () =>
      HttpResponse.json({
        id: "cfg-ds1",
        itemId: "ds1",
        kind: "dataset",
        config: {
          kind: "dataset",
          dataset: { source: "collection", collectionId: "communes", columns: {} },
        },
      }),
    ),
    http.post("https://core.test/v1/collections/communes/aggregate", () =>
      HttpResponse.json({ categoryKey: "value", rows: [{ value: 1 }, { value: 2 }] }),
    ),
  );
  const values = await makeClient().sampleDataSourceField(
    { layer: "", datasetId: "ds1" },
    "pop",
    50,
  );
  expect(values).toEqual([1, 2]);
});

test("sampleDataSourceField utilise directement layer quand datasetId est absent", async () => {
  server.use(
    http.post("https://core.test/v1/collections/communes/aggregate", () =>
      HttpResponse.json({ categoryKey: "value", rows: [{ value: 3 }] }),
    ),
  );
  const values = await makeClient().sampleDataSourceField({ layer: "communes" }, "pop", 50);
  expect(values).toEqual([3]);
});

test("getDatasetConfig lit metrics et queryDataSource résout une mesure {metric} (REV-119)", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/ds-m", () =>
      HttpResponse.json({
        id: "cfg-m",
        itemId: "ds-m",
        kind: "dataset",
        config: {
          version: 1,
          kind: "dataset",
          dataset: {
            source: "collection",
            collectionId: "villes",
            columns: {},
            metrics: { rec: { field: "montant", agg: "sum", label: "Recettes" } },
          },
        },
      }),
    ),
  );
  const client = makeClient();
  expect((await client.getDatasetConfig("ds-m")).metrics).toEqual({
    rec: { field: "montant", agg: "sum", label: "Recettes" },
  });
  let posted: Record<string, unknown> | undefined;
  server.use(
    http.post("https://core.test/v1/collections/villes/aggregate", async ({ request }) => {
      posted = (await request.json()) as Record<string, unknown>;
      return HttpResponse.json({ categoryKey: "group", rows: [{ group: "Total", rec: 5 }] });
    }),
  );
  await client.queryDataSource({
    id: "s",
    type: "statistics",
    service: "core",
    layer: "",
    datasetId: "ds-m",
    query: { measures: [{ metric: "rec" }] },
  });
  expect(posted!.measures).toEqual([{ field: "montant", agg: "sum", label: "rec" }]);
});

test("exportDataSource résout une mesure {metric} du dataset pour un export statistics (REV-119)", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/ds-me", () =>
      HttpResponse.json({
        id: "cfg-me",
        itemId: "ds-me",
        kind: "dataset",
        config: {
          version: 1,
          kind: "dataset",
          dataset: {
            source: "collection",
            collectionId: "villes",
            columns: {},
            metrics: { rec: { field: "montant", agg: "sum" } },
          },
        },
      }),
    ),
  );
  let posted: Record<string, unknown> | undefined;
  server.use(
    http.post("https://core.test/v1/collections/villes/export", async ({ request }) => {
      posted = (await request.json()) as Record<string, unknown>;
      return new HttpResponse("a\n", {
        headers: {
          "Content-Type": "text/csv",
          "Content-Disposition": 'attachment; filename="v.csv"',
        },
      });
    }),
  );
  await makeClient("tok").exportDataSource(
    {
      id: "s",
      type: "statistics",
      service: "core",
      layer: "",
      datasetId: "ds-me",
      query: { measures: [{ metric: "rec" }] },
    },
    "csv",
  );
  expect(posted!.measures).toEqual([{ field: "montant", agg: "sum", label: "rec" }]);
});

// Q09 : branches du corps d'agrégat (bbox invalide jamais envoyé, options numériques, mesures
// partielles, ids de groupes multi-champs avec valeur absente).
test("aggregate : bbox malformé abandonné, options numériques et mesures normalisées", async () => {
  const bodies: Record<string, unknown>[] = [];
  server.use(
    http.post("https://core.test/v1/collections/c/aggregate", async ({ request }) => {
      bodies.push((await request.json()) as Record<string, unknown>);
      return HttpResponse.json({ categoryKey: ["a", "b"], rows: [{ a: "x" }, { b: 2 }] });
    }),
  );
  const client = makeClient();
  const stats = (query: Record<string, unknown>): DataSource => ({
    id: "s",
    type: "statistics",
    service: "core",
    layer: "c",
    query,
  });
  for (const bbox of ["1,2,3", "a,b,c,d"]) {
    await client.queryDataSource(stats({ bbox, groupBy: ["a", "b"] }));
  }
  const rows = await client.queryDataSource(
    stats({
      groupBy: ["a", "b"],
      bins: "5",
      sample: "10",
      p: 0,
      measures: [{ agg: "count" }, { field: "pop", agg: "pct", label: "P", p: 0.9 }],
      vide: "",
      objet: { x: 1 },
    }),
  );
  expect(bodies[0].bbox).toBeUndefined();
  expect(bodies[1].bbox).toBeUndefined();
  expect(bodies[2]).toMatchObject({ bins: 5, sample: 10, p: 0 });
  expect(bodies[2].measures).toEqual([
    { agg: "count" },
    { field: "pop", agg: "pct", label: "P", p: 0.9 },
  ]);
  expect(bodies[2].filters).toBeUndefined();
  expect(rows.map((r) => (r as { id: string }).id)).toEqual(["x|", "|2"]);
});
