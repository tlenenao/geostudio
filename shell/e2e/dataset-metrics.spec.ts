// SPDX-License-Identifier: Apache-2.0
import { test, expect } from "@playwright/test";
import { mockCore, configRead, itemRead } from "./mocks";
import { fulfillTyped } from "./typedRoute";

// REV-119 / GAP-25 : métriques nommées d'un dataset, créées dans l'éditeur de
// dataset puis enregistrées dans la config (PUT /configs/by-item/{id}).
test("créer une métrique nommée sur un dataset et l'enregistrer", async ({ page }) => {
  await mockCore(page);

  await page.route("https://core.test/**/collections/incidents/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "incidents",
      pk: "id",
      geometry: null,
      fields: [{ name: "montant", type: "number" }],
    });
  });
  let saved: { dataset?: { metrics?: unknown } } | null = null;
  await page.route("https://core.test/**/configs/by-item/dataset-1", async (route) => {
    if (route.request().method() === "PUT") {
      saved = route.request().postDataJSON();
      await fulfillTyped(
        route,
        "/v1/configs/by-item/{item_id}",
        "put",
        configRead({
          id: "cfg-dataset",
          itemId: "dataset-1",
          kind: "dataset",
          version: 2,
          config: route.request().postDataJSON(),
        }),
      );
      return;
    }
    await fulfillTyped(
      route,
      "/v1/configs/by-item/{item_id}",
      "get",
      configRead({
        id: "cfg-dataset",
        itemId: "dataset-1",
        kind: "dataset",
        version: 1,
        config: {
          kind: "dataset",
          dataset: {
            reactsToExtent: false,
            source: "collection",
            collectionId: "incidents",
            columns: {},
            metrics: {},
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
        title: "Incidents partagés",
        abstract: "",
        owner: "mockuser",
        thumbnailUrl: null,
        date: "2026-01-01",
        configId: "cfg-dataset",
        isPublished: false,
        keywords: [],
        permissions: { publish: false, read: true, write: true, delete: true, share: true },
      }),
    );
  });
  await page.route("https://core.test/**/datasets/dataset-1/alerts", async (route) => {
    await fulfillTyped(route, "/v1/datasets/{item_id}/alerts", "get", []);
  });

  await page.goto("/datasets/dataset-1/edit");

  await page.getByLabel("Clé de la nouvelle métrique").fill("Mauvaise-Clé");
  await page.getByRole("button", { name: "Ajouter une métrique" }).click();
  await expect(page.getByText(/Clé invalide/)).toBeVisible();

  await page.getByLabel("Clé de la nouvelle métrique").fill("recettes_total");
  await page.getByRole("button", { name: "Ajouter une métrique" }).click();
  await page.getByLabel("Agrégation de la métrique recettes_total").selectOption("sum");
  await page.getByLabel("Champ de la métrique recettes_total").selectOption("montant");
  await page.getByLabel("Libellé de la métrique recettes_total").fill("Recettes totales");
  await page.getByRole("button", { name: "Enregistrer les colonnes" }).click();

  await expect
    .poll(() => saved?.dataset?.metrics)
    .toMatchObject({
      recettes_total: { agg: "sum", field: "montant", label: "Recettes totales" },
    });
});
