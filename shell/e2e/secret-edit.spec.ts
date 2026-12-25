// SPDX-License-Identifier: Apache-2.0
import { test, expect } from "@playwright/test";
import { mockCollection, mockCore, configRead, itemRead } from "./mocks";
import { fulfillTyped } from "./typedRoute";

// REV-297 : « Modifier » un secret (PUT /secrets/{id}) depuis le sélecteur de
// secret de l'éditeur d'alerte, et affichage du 422 motivé par le cœur.
test("modifier un secret SMTP : PUT avec le payload entier, puis refus 422 affiché", async ({
  page,
}) => {
  await mockCore(page);
  await page.route("https://core.test/**/collections", async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    await fulfillTyped(route, "/v1/collections", "get", {
      collections: [
        mockCollection({
          id: "incidents",
          title: "Incidents",
          tableName: "incidents",
          isPublic: true,
          permissions: { read: true, write: true, delete: false, share: false },
          featureCount: 3,
        }),
      ],
    });
  });
  await page.route("https://core.test/**/collections/incidents/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "incidents",
      pk: "id",
      geometry: { column: "geometry", type: "Point", srid: 4326 },
      fields: [{ name: "category", type: "string" }],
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
            collectionId: "incidents",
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
        title: "Incidents partagés",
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
  await page.route("https://core.test/**/datasets/dataset-1/alerts", async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    await fulfillTyped(route, "/v1/datasets/{item_id}/alerts", "get", []);
  });

  const summary = {
    id: "s-smtp",
    name: "smtp-prod",
    kind: "smtp",
    createdAt: "2026-10-01T00:00:00Z",
    updatedAt: "2026-10-01T00:00:00Z",
  };
  let putBody: unknown = null;
  let putAttempts = 0;
  await page.route("https://core.test/v1/secrets", async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    await fulfillTyped(route, "/v1/secrets", "get", [summary]);
  });
  await page.route("https://core.test/v1/secrets/s-smtp", async (route) => {
    if (route.request().method() !== "PUT") return route.fallback();
    putAttempts += 1;
    if (putAttempts === 1) {
      await route.fulfill({
        status: 422,
        contentType: "application/problem+json",
        json: { title: "Unprocessable", detail: "useTls=false n'est accepté que pour localhost" },
      });
      return;
    }
    putBody = route.request().postDataJSON();
    await fulfillTyped(route, "/v1/secrets/{secret_id}", "put", {
      ...summary,
      updatedAt: "2026-10-10T00:00:00Z",
    });
  });

  await page.goto("/datasets/dataset-1/edit");
  await page.getByLabel("Canal").selectOption("email");
  await page.getByRole("button", { name: "Modifier smtp-prod" }).click();
  await expect(page.getByLabel("Nom", { exact: true })).toBeDisabled();

  const form = page.locator("form", { hasText: "ressaisissez-la en entier" });
  await page.getByRole("textbox", { name: "Hôte" }).fill("smtp.example.org");
  await page.getByRole("spinbutton", { name: "Port" }).fill("587");
  await page.getByLabel("Adresse d'expédition").fill("noreply@example.org");
  await form.getByRole("button", { name: "Enregistrer" }).click();
  await expect(form.getByRole("alert")).toContainText("n'est accepté que pour localhost");

  await form.getByRole("button", { name: "Enregistrer" }).click();
  await expect(form).toHaveCount(0);
  expect(putBody).toMatchObject({
    payload: { kind: "smtp", host: "smtp.example.org", port: 587, useTls: true },
  });
});
