// SPDX-License-Identifier: Apache-2.0
// QDC-16 : captures du README, régénérées à la main (GS_SCREENSHOTS=1), jamais en CI.
import { test, expect, type Page } from "@playwright/test";
import { mockCollection, mockCore } from "./mocks";

test.skip(!process.env.GS_SCREENSHOTS, "captures du README : GS_SCREENSHOTS=1");
test.use({ viewport: { width: 1280, height: 800 } });

const SHOTS: Array<[string, string]> = [
  ["catalogue", "/"],
  ["carte", "/maps/map-1"],
  ["app", "/apps/1"],
  ["pipeline", "/pipelines/pipe-1/edit"],
];

const N = (id: string, kind: string, op: string, x: number, params: object) => ({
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
    kind: "pipeline",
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
    r.fulfill({ json: { readOnly: false, etlEnabled: true } }),
  );
  await page.route("https://core.test/v1/pipelines/ops", (r) => r.fulfill({ json: ops }));
  await page.route("https://core.test/v1/configs/by-item/pipe-1", (r) =>
    r.fulfill({ json: { id: "cfg-pipe1", itemId: "pipe-1", kind: "pipeline", config } }),
  );
  await page.route("https://core.test/v1/collections*", (r) =>
    r.fulfill({
      json: {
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
      },
    }),
  );
  await page.route("https://core.test/v1/pipelines/pipe-1/runs*", (r) => r.fulfill({ json: [] }));
}

for (const [name, url] of SHOTS) {
  test(`capture ${name}`, async ({ page }) => {
    await mockCore(page);
    if (name === "pipeline") await mockPipeline(page);
    await page.goto(url);
    await page.waitForLoadState("networkidle");
    await expect(page.getByText("Chargement...")).toHaveCount(0);
    if (name === "pipeline")
      await expect(page.getByRole("button", { name: "Exécuter" })).toBeVisible();
    // Bannière de connectivité due aux routes cœur non mockées : retirée pour la capture.
    await page
      .getByText("Connexion au serveur perdue")
      .evaluateAll((els) => els.forEach((e) => e.remove()));
    await page.screenshot({ path: `../docs/assets/screenshots/${name}.png` });
  });
}
