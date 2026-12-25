// SPDX-License-Identifier: Apache-2.0
import { test, expect } from "@playwright/test";
import { mockCollection, mockCore, mockItemDetail, configRead, type ConfigInput } from "./mocks";
import { fulfillTyped } from "./typedRoute";

test("create a dataset, edit a column label, then promote an app's inline source", async ({
  page,
}) => {
  await mockCore(page);

  let datasetCreated = false;
  let datasetColumns: NonNullable<ConfigInput["dataset"]>["columns"] = {};
  let promotePostedCollectionId: string | null = null;

  await page.route("https://core.test/**/collections", async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    await fulfillTyped(route, "/v1/collections", "get", {
      collections: [
        mockCollection({
          id: "parcs",
          title: "Parcs",
          tableName: "parcs",
          isPublic: true,
          permissions: { read: true, write: true, delete: false, share: false },
          featureCount: 3,
          owner: "alice",
        }),
      ],
    });
  });

  await page.route("https://core.test/**/collections/parcs/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "parcs",
      pk: "id",
      geometry: null,
      fields: [{ name: "nom", type: "string", required: true }],
    });
  });

  await page.route("https://core.test/**/configs/by-item/dataset-1", async (route) => {
    if (route.request().method() === "PUT") {
      const body = await route.request().postDataJSON();
      datasetColumns = body.dataset.columns;
      await fulfillTyped(
        route,
        "/v1/configs/by-item/{item_id}",
        "put",
        configRead({
          id: "cfg-dataset",
          itemId: "dataset-1",
          kind: "dataset",
          config: { kind: "dataset", dataset: body.dataset },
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
        config: {
          kind: "dataset",
          dataset: {
            source: "collection",
            collectionId: "parcs",
            columns: datasetColumns,
            reactsToExtent: false,
          },
        },
      }),
    );
  });

  await mockItemDetail(page, "dataset-1", {
    title: "Parcs partagés",
    configId: "cfg-dataset",
  });

  await page.route("https://core.test/**/configs", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    const body = await route.request().postDataJSON();
    if (body?.config?.kind === "dataset") {
      datasetCreated = true;
      await fulfillTyped(
        route,
        "/v1/configs",
        "post",
        configRead({
          id: "cfg-dataset",
          kind: "dataset",
          itemId: "dataset-1",
          config: body.config,
        }),
        201,
      );
      return;
    }
    return route.fallback();
  });

  // 1. Créer un Jeu de données partagé depuis le catalogue.
  await page.goto("/");
  await page.getByRole("button", { name: "Nouveau" }).click();
  const dialog = page.getByRole("dialog", { name: "Nouvel élément" });
  await dialog.getByLabel("Type").selectOption("dataset");
  await dialog.getByLabel("Collection source").selectOption("parcs");
  await dialog.getByLabel("Titre").fill("Parcs partagés");
  await dialog.getByRole("button", { name: "Créer" }).click();

  await expect(page).toHaveURL(/\/datasets\/dataset-1\/edit$/);
  expect(datasetCreated).toBe(true);

  // 2. Éditer le libellé d'une colonne et sauvegarder.
  await page.getByLabel("Libellé de nom").fill("Nom du parc");
  await page.getByRole("button", { name: "Enregistrer les colonnes" }).click();
  await expect.poll(() => datasetColumns).toMatchObject({ nom: { label: "Nom du parc" } });

  // 3. Promouvoir une source inline depuis un nouvel App.
  await page.goto("/");
  await page.getByRole("button", { name: "Nouveau" }).click();
  await dialog.getByLabel("Type").selectOption("app");
  await dialog.getByLabel("Titre").fill("Carte des parcs");
  await dialog.getByRole("button", { name: "Créer" }).click();
  await expect(page).toHaveURL(/\/apps\/9\/edit$/);

  await page.route("https://core.test/**/configs", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    const body = await route.request().postDataJSON();
    if (body?.config?.kind === "dataset") {
      promotePostedCollectionId = body.config.dataset.collectionId;
      await fulfillTyped(
        route,
        "/v1/configs",
        "post",
        configRead({
          id: "cfg-dataset-2",
          kind: "dataset",
          itemId: "dataset-2",
          config: body.config,
        }),
        201,
      );
      return;
    }
    return route.fallback();
  });

  await page.getByRole("button", { name: "Ajouter une source" }).click();
  await page.getByLabel(/Collection de la source/).fill("parcs");
  await page.getByRole("button", { name: /Promouvoir en jeu de données partagé/ }).click();

  await expect(page.getByText("Jeu de données partagé actif")).toBeVisible();
  expect(promotePostedCollectionId).toBe("parcs");
});
