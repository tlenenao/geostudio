// SPDX-License-Identifier: Apache-2.0
import { test, expect, type Locator, type Page } from "@playwright/test";
import { mockCollection, mockCore, configRead, type ConfigInput } from "./mocks";
import { fulfillTyped } from "./typedRoute";

const OPS_CATALOG = {
  "reader.collection": {
    kind: "reader",
    paramsSchema: {
      properties: { collectionId: { type: "string", format: "collection-id" } },
      required: ["collectionId"],
    },
  },
  "transform.filter": {
    kind: "transform",
    paramsSchema: { properties: { expr: { type: "string" } }, required: ["expr"] },
  },
  "transform.join": {
    kind: "transform",
    paramsSchema: {
      properties: {
        withCollectionId: { type: "string", format: "collection-id" },
        on: { type: "string" },
      },
      required: ["on"],
    },
    acceptsSecondaryInput: true,
  },
  "writer.collection": {
    kind: "writer",
    paramsSchema: {
      properties: { collectionId: { type: "string", format: "collection-id" } },
      required: ["collectionId"],
    },
  },
};

// Sélectionne un nœud puis sa collection. Rejoué en bloc : sous charge le clic
// peut atterrir sur un autre nœud ou le panneau se remonter (select détaché) ;
// le libellé exact évite de matcher aussi « withCollectionId » (join).
async function pickCollection(page: Page, node: Locator, value: string) {
  await expect(async () => {
    await node.click();
    const select = page.getByLabel("collectionId", { exact: true });
    await select.selectOption(value, { timeout: 2000 });
    await expect(select).toHaveValue(value, { timeout: 1000 });
  }).toPass({ timeout: 15_000 });
}

// Le geste de glisser entre poignées React Flow est non déterministe (mousemove
// synthétiques parfois perdus) : on le rejoue tant que l'arête attendue manque.
async function connectEdge(page: Page, from: Locator, to: Locator, expected: number) {
  const edges = page.locator(".react-flow__edge");
  await expect(async () => {
    if ((await edges.count()) < expected) await from.dragTo(to);
    await expect(edges).toHaveCount(expected, { timeout: 1500 });
  }).toPass({ timeout: 15_000 });
}

async function mockPipelineFlow(page: Page) {
  await page.route("https://core.test/v1/instance", async (route) => {
    await fulfillTyped(route, "/v1/instance", "get", { readOnly: false, etlEnabled: true });
  });
  await page.route("https://core.test/v1/pipelines/ops", async (route) => {
    await fulfillTyped(route, "/v1/pipelines/ops", "get", OPS_CATALOG);
  });
  await page.route("https://core.test/v1/collections*", async (route) => {
    await fulfillTyped(route, "/v1/collections", "get", {
      collections: [
        mockCollection({
          id: "villes",
          title: "Villes",
          tableName: "villes",
          isPublic: true,
          geometryType: null,
          srid: null,
          permissions: { read: true, write: true, delete: false, share: false },
          featureCount: 10,
          owner: "alice",
        }),
        mockCollection({
          id: "villes_propres",
          title: "Villes propres",
          tableName: "villes_propres",
          isPublic: true,
          geometryType: null,
          srid: null,
          permissions: { read: true, write: true, delete: false, share: false },
          featureCount: 0,
          owner: "alice",
        }),
      ],
    });
  });
  // Config du pipeline créé par POST /configs, mémorisée puis resservie par
  // GET /configs/by-item/pipe-1 ci-dessous. Sans ce relais, la requête tombe
  // sur le handler générique `**/configs/by-item/**` de mocks.ts, qui répond
  // une config `kind: "app"` : getPipelineConfig lève alors
  // « config has no pipeline payload », React Query réessaie, et la page
  // d'édition reste indéfiniment sur « Chargement… » — jamais de bouton
  // « Exécuter ». C'était la cause du seul échec E2E réputé « préexistant,
  // cause non investiguée » de ce dépôt.
  let createdPipelineConfig: ConfigInput | null = null;
  await page.route("https://core.test/v1/configs", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    const body = await route.request().postDataJSON();
    if (body?.config?.kind !== "pipeline") return route.fallback();
    createdPipelineConfig = body.config;
    await fulfillTyped(
      route,
      "/v1/configs",
      "post",
      configRead({ id: "cfg-pipe1", kind: "pipeline", itemId: "pipe-1", config: body.config }),
      201,
    );
  });
  // Enregistrée AVANT le handler dédié du 3e test, qui la remplace pour
  // lui seul : Playwright résout les routes de la dernière enregistrée à la
  // première.
  await page.route("https://core.test/v1/configs/by-item/pipe-1", async (route) => {
    if (route.request().method() !== "GET" || createdPipelineConfig === null)
      return route.fallback();
    await fulfillTyped(
      route,
      "/v1/configs/by-item/{item_id}",
      "get",
      configRead({
        id: "cfg-pipe1",
        itemId: "pipe-1",
        kind: "pipeline",
        config: createdPipelineConfig,
      }),
    );
  });
  let runPolls = 0;
  await page.route("https://core.test/v1/pipelines/pipe-1/run", async (route) => {
    await fulfillTyped(route, "/v1/pipelines/{item_id}/run", "post", { runId: "run-1" }, 202);
  });
  await page.route("https://core.test/v1/pipelines/pipe-1/runs*", async (route) => {
    runPolls += 1;
    const status = runPolls < 2 ? "running" : "succeeded";
    await fulfillTyped(route, "/v1/pipelines/{item_id}/runs", "get", [
      {
        id: "run-1",
        status,
        startedAt: "2026-08-06T10:00:00Z",
        finishedAt: status === "succeeded" ? "2026-08-06T10:00:02Z" : null,
        error: null,
        nodeStats: {},
        attempt: 1,
        resumable: false,
      },
    ]);
  });
}

test("un utilisateur non-technicien construit, enregistre puis exécute un pipeline visuellement", async ({
  page,
}) => {
  await mockCore(page);
  await mockPipelineFlow(page);
  await page.goto("/");

  await page.getByRole("button", { name: "Nouveau" }).click();
  const dialog = page.getByRole("dialog", { name: "Nouvel élément" });
  await dialog.getByLabel("Type").selectOption("pipeline");
  await dialog.getByLabel("Titre").fill("Nettoyer villes");
  await dialog.getByRole("button", { name: "Créer" }).click();

  await expect(page).toHaveURL(/\/pipelines\/new$/);

  // Glisser un reader sur le canvas.
  const reader = page.getByText("reader.collection");
  const canvas = page.locator(".react-flow__pane");
  await reader.dragTo(canvas, { targetPosition: { x: 100, y: 100 } });
  await expect(page.locator(".react-flow__node")).toHaveCount(1);

  // Glisser un writer sur le canvas.
  const writer = page.getByText("writer.collection");
  await writer.dragTo(canvas, { targetPosition: { x: 400, y: 100 } });
  await expect(page.locator(".react-flow__node")).toHaveCount(2);

  // Relier reader -> writer (poignée droite du premier nœud vers la poignée
  // gauche du second — sélecteurs React Flow standard).
  const sourceHandle = page
    .locator(".react-flow__node")
    .first()
    .locator(".react-flow__handle-right");
  const targetHandle = page.locator(".react-flow__node").last().locator(".react-flow__handle-left");
  await connectEdge(page, sourceHandle, targetHandle, 1);

  // Renseigner les paramètres des deux nœuds.
  await pickCollection(page, page.locator(".react-flow__node").first(), "villes");
  await pickCollection(page, page.locator(".react-flow__node").last(), "villes_propres");

  await expect(page.getByRole("button", { name: "Enregistrer" })).toBeEnabled();
  await page.getByRole("button", { name: "Enregistrer" }).click();

  await expect(page).toHaveURL(/\/pipelines\/pipe-1\/edit$/);

  await page.getByRole("button", { name: "Exécuter" }).click();
  // SP-B10 (Vague B) a introduit jobStatusLabel : le statut brut de l'API
  // ("succeeded") est désormais toujours rendu via son libellé traduit
  // ("Terminé"), jamais affiché tel quel.
  await expect(page.locator('span:text-is("Terminé")')).toBeVisible({ timeout: 10_000 });
});

test("un utilisateur relie une seconde source sur la poignée secondaire d'un transform.join", async ({
  page,
}) => {
  await mockCore(page);
  await mockPipelineFlow(page);
  await page.goto("/");

  await page.getByRole("button", { name: "Nouveau" }).click();
  const dialog = page.getByRole("dialog", { name: "Nouvel élément" });
  await dialog.getByLabel("Type").selectOption("pipeline");
  await dialog.getByLabel("Titre").fill("Joindre deux sources");
  await dialog.getByRole("button", { name: "Créer" }).click();
  await expect(page).toHaveURL(/\/pipelines\/new$/);

  const canvas = page.locator(".react-flow__pane");
  // Les libellés de la palette (`.cursor-grab`) sont ciblés explicitement :
  // une fois un nœud déposé, son op apparaît aussi dans le nœud (titre +
  // sous-titre), ce qui rendrait `getByText` ambigu (mode strict Playwright).
  // `.last()` : dès qu'un op a été glissé une première fois, il apparaît
  // aussi dans la section « Récemment utilisés » (rendue avant les sections
  // permanentes Sources/Transforms/Écritures dans le DOM) — sans `.last()`,
  // glisser deux fois le même op (ex. reader.collection ci-dessous) viole le
  // mode strict Playwright (2 éléments `.cursor-grab` correspondants). La
  // section permanente est toujours la dernière correspondance.
  const paletteItem = (op: string) => page.locator(".cursor-grab", { hasText: op }).last();
  // Positions volontairement resserrées et étagées verticalement : l'app
  // place un nœud déposé à `event.clientX/Y` bruts (coordonnées page, non
  // relatives au pane React Flow ni compensées du pan/zoom) — au-delà d'un
  // petit décalage, le nœud atterrit hors de la zone du canvas (sous le
  // panneau d'inspection à droite), rendant ses poignées impossibles à
  // cibler. Cette disposition reste dans la zone sûre tout en gardant
  // chaque nœud vertical séparé des autres pour que les segments de
  // glisser-déposer entre poignées ne traversent pas un nœud tiers.
  // `x` volontairement ≤ 0 pour les 4 nœuds (measuré empiriquement, cf.
  // PipelineCanvas.tsx) : avec le décalage clientX/Y ci-dessus, tout nœud
  // dont le bord droit dépasse le tiers gauche du pane chevauche la
  // MiniMap ajoutée en bas à droite du canevas — seule sa poignée droite
  // (donc la portion la plus à droite du nœud) s'y retrouve alors piégée
  // (`subtree intercepts pointer events`, la MiniMap accepte pan/zoom sur
  // toute sa surface). Garder `x: 0` garde chaque nœud, poignée droite
  // comprise, largement à gauche de la MiniMap quel que soit `y` ; l'écart
  // vertical (déjà supérieur à la hauteur d'un nœud) reste seul responsable
  // de la séparation entre les 4 nœuds.
  await paletteItem("reader.collection").dragTo(canvas, { targetPosition: { x: 0, y: 210 } });
  await paletteItem("reader.collection").dragTo(canvas, { targetPosition: { x: 0, y: 50 } });
  await paletteItem("transform.join").dragTo(canvas, { targetPosition: { x: 0, y: 150 } });
  await paletteItem("writer.collection").dragTo(canvas, { targetPosition: { x: 0, y: 320 } });

  const nodes = page.locator(".react-flow__node");
  const primaryReader = nodes.nth(0);
  const secondaryReader = nodes.nth(1);
  const joinNode = nodes.nth(2);
  const writerNode = nodes.nth(3);

  // Le geste de glisser entre poignées React Flow est la seule étape non
  // déterministe (mousemove synthétiques parfois perdus : arête non créée,
  // graphe invalide, « Enregistrer » grisé — flake vu 3 fois). On rejoue le
  // geste tant que l'arête attendue n'existe pas, puis on l'asserte.
  const edges = page.locator(".react-flow__edge");
  const connect = async (from: Locator, to: Locator, expected: number) => {
    await expect(async () => {
      if ((await edges.count()) < expected) await from.dragTo(to);
      await expect(edges).toHaveCount(expected, { timeout: 1500 });
    }).toPass({ timeout: 15_000 });
  };
  // Primaire : premier reader -> entrée primaire (gauche) du join.
  await connect(
    primaryReader.locator(".react-flow__handle-right"),
    joinNode.locator(".react-flow__handle-left"),
    1,
  );
  // Secondaire : second reader -> entrée secondaire (haut) du join.
  await connect(
    secondaryReader.locator(".react-flow__handle-right"),
    joinNode.locator(".react-flow__handle-top"),
    2,
  );
  // join -> writer.
  await connect(
    joinNode.locator(".react-flow__handle-right"),
    writerNode.locator(".react-flow__handle-left"),
    3,
  );

  await pickCollection(page, primaryReader, "villes");
  await pickCollection(page, secondaryReader, "villes_propres");
  await joinNode.click();
  // Match exact : `getByLabel("on")` en sous-chaîne matcherait aussi
  // "withCollectionId" (contient "on") ainsi que les contrôles React Flow
  // ("Control Panel", "React Flow attribution", qui contiennent tous deux
  // "on" comme sous-chaîne) — mode strict Playwright sinon violé.
  await page.getByLabel("on", { exact: true }).fill("id");
  await pickCollection(page, writerNode, "villes_propres");

  await expect(page.getByRole("button", { name: "Enregistrer" })).toBeEnabled();
});

test("un auteur planifie un pipeline existant sans écrire de cron à la main", async ({ page }) => {
  await mockCore(page);
  await mockPipelineFlow(page);

  let savedConfig: ConfigInput = {
    kind: "pipeline",
    pipeline: {
      nodes: [
        {
          id: "r1",
          kind: "reader",
          op: "reader.collection",
          x: 0,
          y: 0,
          params: { collectionId: "villes" },
          title: "reader.collection",
        },
        {
          id: "w1",
          kind: "writer",
          op: "writer.collection",
          x: 300,
          y: 0,
          params: { collectionId: "villes_propres" },
          title: "writer.collection",
        },
      ],
      edges: [{ id: "e1", from: "r1", to: "w1" }],
    },
  };
  await page.route("https://core.test/v1/configs/by-item/pipe-1", async (route) => {
    const method = route.request().method();
    if (method === "GET") {
      await fulfillTyped(
        route,
        "/v1/configs/by-item/{item_id}",
        "get",
        configRead({ id: "cfg-pipe1", itemId: "pipe-1", kind: "pipeline", config: savedConfig }),
      );
    } else if (method === "PUT") {
      savedConfig = await route.request().postDataJSON();
      await fulfillTyped(
        route,
        "/v1/configs/by-item/{item_id}",
        "put",
        configRead({ id: "cfg-pipe1", itemId: "pipe-1", kind: "pipeline", config: savedConfig }),
      );
    } else {
      await route.fallback();
    }
  });

  await page.goto("/pipelines/pipe-1/edit");
  await expect(page.locator(".react-flow__node").first()).toBeVisible();

  await page.getByLabel("Planification automatique").check();
  await page.getByLabel("Mode de planification").selectOption("daily");
  await page.getByLabel("Heure d'exécution").fill("02:00");

  await expect(page.getByRole("button", { name: "Enregistrer" })).toBeEnabled();
  await page.getByRole("button", { name: "Enregistrer" }).click();

  await page.reload();
  await expect(page.locator(".react-flow__node").first()).toBeVisible();
  await expect(page.getByLabel("Planification automatique")).toBeChecked();
  await expect(page.getByLabel("Mode de planification")).toHaveValue("daily");
  await expect(page.getByLabel("Heure d'exécution")).toHaveValue("02:00");
});

test("un run avec lignes rejetées affiche la quarantaine et le rapport qualité (F2)", async ({
  page,
}) => {
  await mockCore(page);
  await mockPipelineFlow(page);
  const config: ConfigInput = {
    kind: "pipeline",
    pipeline: {
      nodes: [
        {
          id: "r1",
          kind: "reader",
          op: "reader.collection",
          x: 0,
          y: 0,
          params: { collectionId: "villes" },
        },
        {
          id: "w1",
          kind: "writer",
          op: "writer.collection",
          x: 300,
          y: 0,
          params: { collectionId: "villes_propres" },
        },
      ],
      edges: [{ id: "e1", from: "r1", to: "w1" }],
    },
  };
  await page.route("https://core.test/v1/configs/by-item/pipe-1", async (route) => {
    await fulfillTyped(
      route,
      "/v1/configs/by-item/{item_id}",
      "get",
      configRead({ id: "cfg-pipe1", itemId: "pipe-1", kind: "pipeline", config }),
    );
  });
  await page.route("https://core.test/v1/pipelines/pipe-1/runs*", async (route) => {
    await fulfillTyped(route, "/v1/pipelines/{item_id}/runs", "get", [
      {
        id: "run-rej",
        attempt: 1,
        resumable: false,
        status: "succeeded_with_rejects",
        startedAt: "2026-10-13T10:00:00Z",
        finishedAt: "2026-10-13T10:00:02Z",
        error: null,
        nodeStats: {
          w1: {
            nodeId: "w1",
            op: "writer.collection",
            rowCount: 43,
            inserted: 43,
            updated: 0,
            deleted: 0,
            unchanged: 0,
            rejected: 7,
            rejectedCollectionId: "villes_propres__rejected",
            rejectsByRule: { name_ok: 7 },
            quality: {
              rowCount: 50,
              columns: [{ name: "name", nonNull: 43, nulls: 7, nullRate: 0.14 }],
            },
          },
        },
      },
    ]);
  });

  await page.goto("/pipelines/pipe-1/edit");
  await expect(page.locator('span:text-is("Terminé avec rejets")')).toBeVisible();
  await page.getByRole("button", { name: /Détail du run run-rej/ }).click();
  await expect(page.getByText(/7 lignes rejetées \(name_ok : 7\)/)).toBeVisible();
  await expect(page.getByText(/collection villes_propres__rejected/)).toBeVisible();
  await expect(page.getByText(/name : 14,0 % de valeurs nulles/)).toBeAttached();
});

test("un auteur édite paginatorConfig et multipartFields d'un httpCall en JSON (REV-325)", async ({
  page,
}) => {
  await mockCore(page);
  await mockPipelineFlow(page);
  // Surcharge locale du catalogue (dernière route enregistrée = première résolue).
  await page.route("https://core.test/v1/pipelines/ops", async (route) => {
    await fulfillTyped(route, "/v1/pipelines/ops", "get", {
      ...OPS_CATALOG,
      "transform.httpCall": {
        kind: "transform",
        paramsSchema: {
          properties: {
            multipartFields: { type: "array", items: {} },
            paginatorConfig: { type: "object", additionalProperties: true },
          },
          required: [],
        },
      },
    });
  });
  await page.goto("/pipelines/new");

  const canvas = page.locator(".react-flow__pane");
  await page.getByText("transform.httpCall").dragTo(canvas, { targetPosition: { x: 100, y: 100 } });
  const node = page.locator(".react-flow__node");
  await expect(node).toHaveCount(1);

  const cfg = page.getByRole("textbox", { name: /^paginatorConfig/ });
  await node.dispatchEvent("click");
  await expect(cfg).toBeVisible({ timeout: 10_000 });
  await cfg.fill('{"limit": 50');
  await cfg.blur();
  await expect(page.getByRole("alert").filter({ hasText: "un objet est attendu" })).toBeVisible();
  await cfg.fill('{"limit": 50}');
  await cfg.blur();
  await expect(page.getByRole("alert").filter({ hasText: "un objet est attendu" })).toHaveCount(0);
  await expect(page.getByRole("textbox", { name: /^multipartFields/ })).toHaveValue("[]");
});
