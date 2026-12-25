// SPDX-License-Identifier: Apache-2.0
import { test, expect, type Page } from "@playwright/test";
import { mockCollection, mockCore, configRead, itemRead, type ConfigInput } from "./mocks";
import { fulfillTyped } from "./typedRoute";

async function mockVisualQueryFlow(page: Page) {
  await page.route("https://core.test/v1/instance", async (route) => {
    await fulfillTyped(route, "/v1/instance", "get", { readOnly: false, etlEnabled: true });
  });

  // Liste des collections pour le sélecteur "Collection de base" — réutilise
  // le schéma "incidents" déjà mocké par mockCore() (titre: string, gravite: enum).
  await page.route("https://core.test/v1/collections*", async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    await fulfillTyped(route, "/v1/collections", "get", {
      collections: [
        mockCollection({
          id: "incidents",
          title: "Incidents",
          tableName: "incidents",
          isPublic: true,
          geometryType: null,
          srid: null,
          permissions: { read: true, write: true, delete: false, share: false },
          featureCount: 3,
        }),
      ],
    });
  });

  await page.route("https://core.test/v1/collections/empty", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    await fulfillTyped(route, "/v1/collections/empty", "post", { id: "query_out" }, 201);
  });

  await page.route("https://core.test/v1/collections/query_out/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "query_out",
      pk: "id",
      geometry: null,
      fields: [{ name: "titre", type: "string", required: false }],
    });
  });

  // Stockage mutable du pipeline créé, pour la réouverture (GET /configs/by-item/pipeline-vq1).
  let storedPipeline: ConfigInput["pipeline"] = null;
  // Stockage mutable de la config dataset, pour refléter le sourcePipelineId posé par saveDatasetConfig.
  let storedDatasetConfig: NonNullable<ConfigInput["dataset"]> = {
    reactsToExtent: false,
    source: "collection",
    collectionId: "query_out",
    columns: {},
  };

  await page.route("https://core.test/v1/configs", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    const body = route.request().postDataJSON();
    if (body?.config?.kind === "pipeline") {
      storedPipeline = body.config.pipeline;
      await fulfillTyped(
        route,
        "/v1/configs",
        "post",
        configRead({
          id: "cfg-pipeline-vq",
          kind: "pipeline",
          itemId: "pipeline-vq1",
          config: body.config,
        }),
        201,
      );
      return;
    }
    return route.fallback(); // laisse mockCore() gérer "dataset" (renvoie toujours itemId "dataset-1") et les autres kinds
  });

  await page.route("https://core.test/v1/configs/by-item/dataset-1", async (route) => {
    const method = route.request().method();
    if (method === "PUT") {
      const body = route.request().postDataJSON();
      storedDatasetConfig = body.dataset;
      await fulfillTyped(
        route,
        "/v1/configs/by-item/{item_id}",
        "put",
        configRead({ id: "cfg-dataset", itemId: "dataset-1", kind: "dataset", config: body }),
      );
    } else if (method === "GET") {
      await fulfillTyped(
        route,
        "/v1/configs/by-item/{item_id}",
        "get",
        configRead({
          id: "cfg-dataset",
          itemId: "dataset-1",
          kind: "dataset",
          config: { kind: "dataset", dataset: storedDatasetConfig },
        }),
      );
    } else {
      await route.fallback();
    }
  });

  await page.route("https://core.test/v1/configs/by-item/pipeline-vq1", async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    await fulfillTyped(
      route,
      "/v1/configs/by-item/{item_id}",
      "get",
      configRead({
        id: "cfg-pipeline-vq",
        itemId: "pipeline-vq1",
        kind: "pipeline",
        config: { kind: "pipeline", pipeline: storedPipeline },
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
        title: "E2E requête visuelle",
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

  await page.route("https://core.test/v1/datasets/dataset-1/alerts", async (route) => {
    await fulfillTyped(route, "/v1/datasets/{item_id}/alerts", "get", []);
  });

  await page.route("https://core.test/v1/pipelines/pipeline-vq1/run", async (route) => {
    await fulfillTyped(route, "/v1/pipelines/{item_id}/run", "post", { runId: "run-1" }, 202);
  });

  let runPolls = 0;
  await page.route("https://core.test/v1/pipelines/pipeline-vq1/runs*", async (route) => {
    runPolls += 1;
    const status = runPolls < 2 ? "running" : "succeeded";
    await fulfillTyped(route, "/v1/pipelines/{item_id}/runs", "get", [
      {
        id: "run-1",
        status,
        startedAt: "2026-08-13T10:00:00Z",
        finishedAt: status === "succeeded" ? "2026-08-13T10:00:02Z" : null,
        error: null,
        nodeStats: {},
        attempt: 1,
        resumable: false,
      },
    ]);
  });
}

test("crée un dataset par requête visuelle avec filtre, puis le rouvre pour vérifier la requête", async ({
  page,
}) => {
  await mockCore(page);
  await mockVisualQueryFlow(page);
  await page.goto("/");

  // « Nouveau » → Pipeline → Mode visuel (UX-22).
  await page.getByRole("button", { name: "Nouveau" }).click();
  const dialog = page.getByRole("dialog", { name: "Nouvel élément" });
  await dialog.getByLabel("Type").selectOption("pipeline");
  await dialog.getByLabel("Mode visuel (sans code)").check();
  await dialog.getByLabel("Titre", { exact: true }).fill("E2E requête visuelle");
  await dialog.getByRole("button", { name: "Créer" }).click();

  await expect(page).toHaveURL(/\/pipelines\/new\/visual/);
  await page.getByLabel("Collection de base").selectOption("incidents");
  await page.getByRole("button", { name: "Ajouter un filtre" }).click();
  await page.getByLabel("Valeur du filtre 1").fill("1");
  await page.getByRole("button", { name: "Créer" }).click();

  // Le wizard poll désormais lui-même (indépendamment de `PipelineRunPanel`,
  // qui reste affiché pour l'historique/relance manuelle mais ne pilote plus
  // la redirection) : aucun clic manuel n'est nécessaire pour avancer, même
  // si le premier statut lu est "running" (mock `runPolls < 2`). L'écran
  // transitoire "Exécution de la requête…" n'est pas asserté ici : le poll
  // est maintenant assez rapide (mock local, latence réseau nulle) pour que
  // la redirection ait déjà eu lieu avant que Playwright ne l'observe.
  await expect(page).toHaveURL(/\/datasets\/dataset-1\/edit/, { timeout: 30_000 });
  await expect(page.getByRole("button", { name: "Modifier la requête" })).toBeVisible();

  await page.getByRole("button", { name: "Modifier la requête" }).click();
  await expect(page).toHaveURL(/\/pipelines\/pipeline-vq1\/visual/);
  await expect(page.getByLabel("Valeur du filtre 1")).toHaveValue("1");
});
