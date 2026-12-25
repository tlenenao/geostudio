// SPDX-License-Identifier: Apache-2.0

import { test, expect, type Page } from "@playwright/test";
import { mockCollection, mockCore, configRead, itemRead } from "./mocks";
import { fulfillGeoJson, fulfillTyped } from "./typedRoute";

// Mêmes conventions que analytics-context.spec.ts (SP-14b/14d) : construit
// l'app via la vraie UI du builder, jamais en injectant du JSON brut.

async function createApp(page: Page, title: string) {
  await page.goto("/");
  await page.getByRole("button", { name: "Nouveau" }).click();
  await page.getByRole("dialog", { name: "Nouvel élément" }).getByLabel("Type").selectOption("app");
  await page.getByLabel("Titre", { exact: true }).fill(title);
  await page.getByRole("button", { name: "Créer" }).click();
  await expect(page).toHaveURL(/\/apps\/9\/edit$/);
}

async function addFeaturesSource(page: Page, collection: string) {
  await page.getByRole("button", { name: "Ajouter une source" }).click();
  await page
    .getByLabel(/Collection de la source/)
    .last()
    .fill(collection);
}

async function promoteLastSource(page: Page, expectedActiveCount: number) {
  await page
    .getByRole("button", { name: /Promouvoir en jeu de données partagé/ })
    .last()
    .click();
  await expect(page.getByText("Jeu de données partagé actif")).toHaveCount(expectedActiveCount);
}

test("exporter un widget table en CSV depuis une app en mode runtime", async ({ page }) => {
  await mockCore(page);

  await page.route("https://core.test/**/collections/analytics/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "analytics",
      pk: "id",
      geometry: { column: "geometry", type: "Point", srid: 4326 },
      fields: [{ name: "region", type: "string" }],
    });
  });
  await page.route("https://core.test/**/collections/analytics/items*", async (route) => {
    await fulfillGeoJson(route, "/v1/collections/{collection_id}/items", {
      type: "FeatureCollection",
      features: [{ id: 1, properties: { region: "Nord" } }],
    });
  });
  await page.route("https://core.test/**/configs/by-item/dataset-1", async (route) => {
    await fulfillTyped(
      route,
      "/v1/configs/by-item/{item_id}",
      "get",
      configRead({
        id: "cfg-dataset",
        itemId: "dataset-1",
        kind: "dataset",
        config: {
          kind: "dataset",
          dataset: {
            source: "collection",
            collectionId: "analytics",
            columns: {},
            timeField: null,
            reactsToExtent: false,
          },
        },
      }),
    );
  });
  await page.route("https://core.test/**/collections/analytics/export/items*", async (route) => {
    const url = new URL(route.request().url());
    expect(url.searchParams.get("format")).toBe("csv");
    await route.fulfill({
      status: 200,
      headers: {
        "Content-Type": "text/csv",
        "Content-Disposition": 'attachment; filename="analytics.csv"',
        "Access-Control-Expose-Headers": "Content-Disposition",
      },
      body: "region\nNord\n",
    });
  });

  await createApp(page, "Export table");
  await addFeaturesSource(page, "analytics");
  await promoteLastSource(page, 1);
  await page.getByRole("button", { name: "Table", exact: true }).click();
  await page.getByLabel("Source de données").selectOption({ index: 1 });
  await page.getByRole("button", { name: "Enregistrer" }).click();

  await page.goto("/apps/9");
  await expect(page.getByRole("cell", { name: "Nord" })).toBeVisible();

  // UX-14 : cible du menu ⋮ du widget ≥ 24 × 24 px (WCAG 2.5.8).
  const box = await page.getByRole("button", { name: "Explorer" }).first().boundingBox();
  expect(box!.width).toBeGreaterThanOrEqual(24);
  expect(box!.height).toBeGreaterThanOrEqual(24);

  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: "Explorer" }).click();
  await page.getByRole("button", { name: "Exporter en CSV" }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toBe("analytics.csv");
});

test("exporter depuis DatasetEditPage en XLSX", async ({ page }) => {
  await mockCore(page);

  await page.route("https://core.test/**/collections", async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    await fulfillTyped(route, "/v1/collections", "get", {
      collections: [
        mockCollection({
          id: "villes",
          title: "Villes",
          tableName: "villes",
          isPublic: true,
          permissions: { read: true, write: true, delete: false, share: false },
          featureCount: 1,
        }),
      ],
    });
  });
  await page.route("https://core.test/**/collections/villes/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "villes",
      pk: "id",
      geometry: { column: "geometry", type: "Point", srid: 4326 },
      fields: [{ name: "nom", type: "string" }],
    });
  });
  await page.route("https://core.test/**/configs/by-item/dataset-1", async (route) => {
    await fulfillTyped(
      route,
      "/v1/configs/by-item/{item_id}",
      "get",
      configRead({
        id: "cfg-dataset",
        itemId: "dataset-1",
        kind: "dataset",
        config: {
          kind: "dataset",
          dataset: {
            reactsToExtent: false,
            source: "collection",
            collectionId: "villes",
            columns: {},
          },
        },
      }),
    );
  });
  await page.route("https://core.test/v1/items/dataset-1", async (route) => {
    await fulfillTyped(
      route,
      "/v1/items/{item_id}",
      "get",
      itemRead({
        pk: "dataset-1",
        resourceType: "dataset",
        title: "Villes partagées",
        abstract: "",
        owner: "mockuser",
        thumbnailUrl: null,
        date: "2026-01-01",
        configId: "cfg-dataset",
        isPublished: false,
        keywords: [],
      }),
    );
  });
  await page.route("https://core.test/**/collections/villes/export/items*", async (route) => {
    const url = new URL(route.request().url());
    expect(url.searchParams.get("format")).toBe("xlsx");
    await route.fulfill({
      status: 200,
      headers: {
        "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "Content-Disposition": 'attachment; filename="villes.xlsx"',
        "Access-Control-Expose-Headers": "Content-Disposition",
      },
      body: Buffer.from("fake-xlsx-bytes"),
    });
  });

  await page.goto("/");
  await page.getByRole("button", { name: "Nouveau" }).click();
  const dialog = page.getByRole("dialog", { name: "Nouvel élément" });
  await dialog.getByLabel("Type").selectOption("dataset");
  await dialog.getByLabel("Collection source").selectOption("villes");
  await dialog.getByLabel("Titre").fill("Villes partagées");
  await dialog.getByRole("button", { name: "Créer" }).click();
  await expect(page).toHaveURL(/\/datasets\/dataset-1\/edit$/);

  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: "Exporter en XLSX" }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toBe("villes.xlsx");
});
