// SPDX-License-Identifier: Apache-2.0
// QDC-16 : captures du README, régénérées à la main (GS_SCREENSHOTS=1), jamais en CI.
import { test, expect, type Page } from "@playwright/test";
import { configRead, mockCollection, mockCore } from "./mocks";
import { fulfillRaw, fulfillTyped } from "./typedRoute";

test.skip(!process.env.GS_SCREENSHOTS, "captures du README : GS_SCREENSHOTS=1");
test.use({ viewport: { width: 1280, height: 800 } });

const SHOTS: Array<[string, string]> = [
  ["catalogue", "/"],
  ["carte", "/maps/map-1"],
  ["app", "/apps/1"],
  ["pipeline", "/pipelines/pipe-1/edit"],
];

const N = (
  id: string,
  kind: "reader" | "writer" | "transform",
  op: string,
  x: number,
  params: Record<string, unknown>,
) => ({
  id,
  kind,
  op,
  x,
  y: 40,
  params,
});

async function mockPipeline(page: Page) {
  const ops = {
    "reader.collection": {
      kind: "reader",
      paramsSchema: { properties: { collectionId: { type: "string", format: "collection-id" } } },
    },
    "transform.filter": {
      kind: "transform",
      paramsSchema: { properties: { expr: { type: "string" } } },
    },
    "writer.collection": {
      kind: "writer",
      paramsSchema: { properties: { collectionId: { type: "string", format: "collection-id" } } },
    },
  };
  const config = {
    kind: "pipeline" as const,
    pipeline: {
      nodes: [
        N("r1", "reader", "reader.collection", 0, { collectionId: "communes" }),
        N("f1", "transform", "transform.filter", 300, { expr: "population > 10000" }),
        N("w1", "writer", "writer.collection", 600, { collectionId: "communes_filtrees" }),
      ],
      edges: [
        { id: "e1", from: "r1", to: "f1" },
        { id: "e2", from: "f1", to: "w1" },
      ],
    },
  };
  await page.route("https://core.test/v1/instance", (r) =>
    fulfillTyped(r, "/v1/instance", "get", { readOnly: false, etlEnabled: true }),
  );
  await page.route("https://core.test/v1/pipelines/ops", (r) =>
    fulfillTyped(r, "/v1/pipelines/ops", "get", ops),
  );
  await page.route("https://core.test/v1/configs/by-item/pipe-1", (r) =>
    fulfillTyped(
      r,
      "/v1/configs/by-item/{item_id}",
      "get",
      configRead({ id: "cfg-pipe1", itemId: "pipe-1", kind: "pipeline", config }),
    ),
  );
  await page.route("https://core.test/v1/collections*", (r) =>
    fulfillTyped(r, "/v1/collections", "get", {
      collections: ["communes", "communes_filtrees"].map((id) =>
        mockCollection({
          id,
          title: id,
          tableName: id,
          isPublic: true,
          geometryType: null,
          srid: null,
        }),
      ),
    }),
  );
  await page.route("https://core.test/v1/pipelines/pipe-1/runs*", (r) =>
    fulfillTyped(r, "/v1/pipelines/{item_id}/runs", "get", []),
  );
}

// App crédible : indicateur, graphique, carte et tableau sur des données statiques plausibles.
const VILLES = [
  ["Lille", 236, 3.06, 50.63],
  ["Paris", 2133, 2.35, 48.86],
  ["Nantes", 320, -1.55, 47.22],
  ["Lyon", 522, 4.83, 45.76],
  ["Bordeaux", 261, -0.58, 44.84],
  ["Toulouse", 493, 1.44, 43.6],
  ["Marseille", 873, 5.37, 43.3],
] as const;

async function mockApp(page: Page) {
  await page.route("https://core.test/fixtures/villes.geojson", (r) =>
    fulfillRaw(r, {
      json: {
        type: "FeatureCollection",
        features: VILLES.map(([nom, pop, lon, lat]) => ({
          type: "Feature",
          properties: { nom, population: pop },
          geometry: { type: "Point", coordinates: [lon, lat] },
        })),
      },
    }),
  );
  const cell = (
    id: string,
    widget: string,
    x: number,
    y: number,
    w: number,
    h: number,
    props: Record<string, unknown>,
  ) => ({ id, widget, x, y, w, h, props });
  await page.route("https://core.test/v1/configs/by-item/1*", (r) =>
    fulfillTyped(
      r,
      "/v1/configs/by-item/{item_id}",
      "get",
      configRead({
        id: "cfg-1",
        itemId: "1",
        kind: "app",
        config: {
          kind: "app",
          theme: {},
          messages: [],
          dataSources: [
            {
              id: "villes",
              type: "static",
              service: "core",
              layer: "",
              query: {
                records: VILLES.map(([nom, pop], i) => ({
                  id: i + 1,
                  properties: { nom, population: pop },
                })),
              },
            },
          ],
          layout: {
            type: "grid",
            breakpoints: {},
            items: [
              cell("k1", "indicator", 0, 0, 4, 3, {
                dataSourceId: "villes",
                agg: "sum",
                field: "population",
                label: "Population cumulée (milliers)",
              }),
              cell("c1", "chart", 4, 0, 8, 6, {
                dataSourceId: "villes",
                chartType: "bar",
                categoryField: "nom",
                valueField: "population",
                title: "Population par ville (milliers)",
              }),
              cell("t1", "table", 0, 3, 4, 9, { dataSourceId: "villes" }),
              cell("m1", "map", 4, 6, 8, 6, {
                center: [2.4, 46.6],
                zoom: 3.6,
                layers: [
                  {
                    id: "villes",
                    title: "Villes",
                    visible: true,
                    kind: "feature",
                    url: "https://core.test/fixtures/villes.geojson",
                    renderAs: "circle",
                    paint: { "circle-color": "#2563eb", "circle-radius": 7 },
                  },
                ],
              }),
            ],
          },
        },
      }),
    ),
  );
}

for (const [name, url] of SHOTS) {
  test(`capture ${name}`, async ({ page }) => {
    await mockCore(page);
    if (name === "pipeline") await mockPipeline(page);
    if (name === "app") await mockApp(page);
    await page.goto(url);
    await page.waitForLoadState("networkidle");
    await expect(page.getByText("Chargement...")).toHaveCount(0);
    if (name === "pipeline")
      await expect(page.getByRole("button", { name: "Exécuter" })).toBeVisible();
    // Bannière de connectivité due aux routes cœur non mockées : retirée pour la capture.
    await page
      .getByText("Connexion au serveur perdue")
      .evaluateAll((els) => els.forEach((e) => e.remove()));
    // L'app s'arrête à y=660 : on coupe le vide du bas (la capture reste sous 300 Ko).
    const clip = name === "app" ? { x: 0, y: 0, width: 1280, height: 568 } : undefined;
    await page.screenshot({ path: `../docs/assets/screenshots/${name}.png`, clip });
  });
}
