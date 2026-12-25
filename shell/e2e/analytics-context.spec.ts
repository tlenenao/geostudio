// SPDX-License-Identifier: Apache-2.0
import { test, expect, type Page } from "@playwright/test";
import {
  mockCollection,
  mockCore,
  mockItemDetail,
  configRead,
  itemRead,
  type ConfigInput,
} from "./mocks";
import { fulfillGeoJson, fulfillTyped } from "./typedRoute";

// SP-14b — E2E du contexte analytique global (cross-filter, emprise, plage
// temporelle, restauration URL, non-régression). Chaque test appelle
// `mockCore(page)` puis surcharge quelques routes `page.route(...)` (mêmes
// conventions que actions.spec.ts / datasets-shared.spec.ts) et construit
// l'app via la vraie UI du builder — jamais en injectant du JSON brut.

// Décodage du paramètre ?ctx= (base64url Unicode-safe, miroir de
// lib/analyticsContextUrl.ts) — sert à distinguer le canal auto (contexte
// analytique) du canal manuel (bus d'actions) en scénario 5, et à capturer
// l'état pour le scénario 4.
function decodeCtx(rawUrl: string): {
  timeRange: unknown;
  extent: unknown;
  crossFilter: Record<string, unknown>;
} {
  const raw = new URL(rawUrl).searchParams.get("ctx");
  if (!raw) return { timeRange: null, extent: null, crossFilter: {} };
  const b64 = raw.replace(/-/g, "+").replace(/_/g, "/");
  const padded = b64 + "=".repeat((4 - (b64.length % 4)) % 4);
  const json = Buffer.from(padded, "base64").toString("utf-8");
  const parsed = JSON.parse(json);
  return {
    timeRange: parsed.timeRange ?? null,
    extent: parsed.extent ?? null,
    crossFilter: parsed.crossFilter ?? {},
  };
}

// Crée une App vide et atterrit sur l'éditeur (/apps/9/edit).
// AUD-137 : cliquer « Enregistrer » puis `page.goto` aussitôt annulait parfois le PUT en vol
// (config non sauvegardée -> /apps/9 sans la carte, 30 s de timeout). On attend la réponse.
async function saveApp(page: Page) {
  const saved = page.waitForResponse(
    (r) => r.request().method() === "PUT" && r.url().includes("/configs"),
  );
  await page.getByRole("button", { name: "Enregistrer" }).click();
  await saved;
}

async function createApp(page: Page, title: string) {
  await page.goto("/");
  await page.getByRole("button", { name: "Nouveau" }).click();
  await page.getByRole("dialog", { name: "Nouvel élément" }).getByLabel("Type").selectOption("app");
  await page.getByLabel("Titre", { exact: true }).fill(title);
  await page.getByRole("button", { name: "Créer" }).click();
  await expect(page).toHaveURL(/\/apps\/9\/edit$/);
}

// Ajoute une source features et renseigne sa collection (dernière source ajoutée).
async function addFeaturesSource(page: Page, collection: string) {
  await page.getByRole("button", { name: "Ajouter une source" }).click();
  await page
    .getByLabel(/Collection de la source/)
    .last()
    .fill(collection);
}

// Promeut la dernière source en jeu de données partagé (→ datasetId="dataset-1" côté mock).
async function promoteLastSource(page: Page, expectedActiveCount: number) {
  await page
    .getByRole("button", { name: /Promouvoir en jeu de données partagé/ })
    .last()
    .click();
  await expect(page.getByText("Jeu de données partagé actif")).toHaveCount(expectedActiveCount);
}

// -------------------------------------------------------------------------
// Scénario 1 — cross-filter automatique : un clic sur une barre du graphique
// filtre la table (même dataset), un second clic sur la même barre l'efface.
// -------------------------------------------------------------------------
test("a chart click cross-filters a table on the same dataset, second click clears it", async ({
  page,
}) => {
  await mockCore(page);

  // Collection "analytics" : catégorie + valeur numérique (barres cliquables),
  // items filtrés par `categorie` pour observer le cross-filter de bout en bout.
  await page.route("https://core.test/**/collections/analytics/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "analytics",
      pk: "id",
      geometry: null,
      fields: [
        { name: "categorie", type: "string" },
        { name: "valeur", type: "number" },
      ],
    });
  });
  await page.route("https://core.test/**/collections/analytics/items*", async (route) => {
    const cat = new URL(route.request().url()).searchParams.get("categorie");
    const all = [
      { id: 1, properties: { categorie: "Nord", valeur: 100 } },
      { id: 2, properties: { categorie: "Sud", valeur: 100 } },
    ];
    const features = cat ? all.filter((f) => f.properties.categorie === cat) : all;
    await fulfillGeoJson(route, "/v1/collections/{collection_id}/items", {
      type: "FeatureCollection",
      features,
    });
  });
  // Jeu de données partagé "dataset-1" adossé à "analytics" (timeField vide).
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

  await createApp(page, "Cross-filter");

  // Deux sources sur le même dataset : une pour le graphique, une pour la table.
  await addFeaturesSource(page, "analytics");
  await promoteLastSource(page, 1);
  await addFeaturesSource(page, "analytics");
  await promoteLastSource(page, 2);

  // Graphique lié à la source 1, catégorie = "categorie".
  await page.getByRole("button", { name: "Graphique", exact: true }).click();
  await page.getByLabel("Source de données").selectOption({ index: 1 });
  await page.getByLabel("Champ catégorie").fill("categorie");

  // Table liée à la source 2.
  await page.getByRole("button", { name: "Table", exact: true }).click();
  await page.getByLabel("Source de données").selectOption({ index: 2 });

  // Interactions automatiques ON (défaut des nouvelles apps, garanti idempotent).
  await page.getByLabel("Interactions automatiques (cross-filter)").check();
  await saveApp(page);

  // Runtime : la table montre les deux lignes.
  await page.goto("/apps/9");
  await expect(page.getByRole("cell", { name: "Nord" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "Sud" })).toBeVisible();

  const chart = page.getByTestId("echart");
  await expect(chart.locator("canvas")).toBeVisible();
  const box = await chart.boundingBox();
  if (!box) throw new Error("chart canvas has no bounding box");

  // Clic sur la première barre (catégorie "Nord") → la table refetch avec
  // categorie=Nord (assertion sur la requête sortante) et se restreint. Les deux
  // barres (valeur 100) forment une bande à mi-hauteur de la petite cellule.
  const nordBar = { x: box.width * 0.3, y: box.height * 0.42 };
  const filteredReq = page.waitForRequest(
    (r) => r.url().includes("/collections/analytics/items") && r.url().includes("categorie=Nord"),
  );
  await chart.click({ position: nordBar });
  await filteredReq;
  await expect(page.getByRole("cell", { name: "Sud" })).toBeHidden();
  await expect(page.getByRole("cell", { name: "Nord" })).toBeVisible();

  // Second clic sur la même barre → efface le cross-filter, la table remontre tout.
  await chart.click({ position: nordBar });
  await expect(page.getByRole("cell", { name: "Sud" })).toBeVisible();
});

// -------------------------------------------------------------------------
// Scénario 2 — réactivité à l'emprise : déplacer la carte refetch un dataset
// reactsToExtent après le debounce, la requête porte le bbox. Le bbox part en
// body.bbox sur le chemin statistiques et, depuis DATA-06, en `?bbox=` sur
// /items ; on observe ici une source statistiques sur le même dataset.
// -------------------------------------------------------------------------
test("map extent reactivity refetches a reactsToExtent dataset after the debounce", async ({
  page,
}) => {
  await mockCore(page);

  let savedDataset: ConfigInput["dataset"];

  // Collection "geo" listée dans le dialog de création de dataset.
  await page.route("https://core.test/**/collections", async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    await fulfillTyped(route, "/v1/collections", "get", {
      collections: [
        mockCollection({
          id: "geo",
          title: "Géo",
          tableName: "geo",
          isPublic: true,
          permissions: { read: true, write: true, delete: false, share: false },
          featureCount: 1,
        }),
      ],
    });
  });
  await page.route("https://core.test/**/collections/geo/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "geo",
      pk: "id",
      geometry: null,
      fields: [{ name: "nom", type: "string" }],
    });
  });
  await page.route("https://core.test/**/collections/geo/items*", async (route) => {
    await fulfillGeoJson(route, "/v1/collections/{collection_id}/items", {
      type: "FeatureCollection",
      features: [
        {
          id: 1,
          geometry: { type: "Point", coordinates: [2.4, 46.6] },
          properties: { nom: "P1" },
        },
      ],
    });
  });
  // Aggregate (chemin statistiques) : renvoie une ligne, peu importe le bbox.
  await page.route("https://core.test/**/collections/geo/aggregate", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/aggregate", "post", {
      pending: false,
      categoryKey: "nom",
      rows: [{ nom: "P1", count: 1 }],
    });
  });
  // Jeu de données partagé "dataset-1" : capture le PUT (reactsToExtent réglé via l'UI)
  // et le ressert au runtime.
  await page.route("https://core.test/**/configs/by-item/dataset-1", async (route) => {
    if (route.request().method() === "PUT") {
      savedDataset = (await route.request().postDataJSON()).dataset;
      await fulfillTyped(
        route,
        "/v1/configs/by-item/{item_id}",
        "put",
        configRead({
          id: "cfg-dataset",
          itemId: "dataset-1",
          kind: "dataset",
          config: { kind: "dataset", dataset: savedDataset },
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
            reactsToExtent: false,
            source: "collection",
            collectionId: "geo",
            columns: {},
            ...savedDataset,
          },
        },
      }),
    );
  });
  await mockItemDetail(page, "dataset-1", {
    title: "Géo partagé",
    configId: "cfg-dataset",
  });

  // 1. Créer le dataset (dialog) et régler reactsToExtent via DatasetEditPage.
  await page.goto("/");
  await page.getByRole("button", { name: "Nouveau" }).click();
  const dialog = page.getByRole("dialog", { name: "Nouvel élément" });
  await dialog.getByLabel("Type").selectOption("dataset");
  await dialog.getByLabel("Collection source").selectOption("geo");
  await dialog.getByLabel("Titre").fill("Géo partagé");
  await dialog.getByRole("button", { name: "Créer" }).click();
  await expect(page).toHaveURL(/\/datasets\/dataset-1\/edit$/);
  await page.getByLabel("Réagir au déplacement de la carte").check();
  await page.getByRole("button", { name: "Enregistrer les colonnes" }).click();
  await expect.poll(() => savedDataset).toMatchObject({ reactsToExtent: true });

  // 2. App : carte (source 1) + source statistiques (source 2) sur le dataset.
  await createApp(page, "Emprise");
  await addFeaturesSource(page, "geo");
  await page.getByRole("button", { name: "Carte" }).click();
  await page.getByLabel("Source de données").selectOption({ index: 1 });

  // Source 2 : promue puis basculée en "statistiques" (seul chemin qui porte le bbox).
  await addFeaturesSource(page, "geo");
  await promoteLastSource(page, 1);
  await page
    .getByLabel(/Type de la source/)
    .last()
    .selectOption("statistics");
  await page.getByLabel(/Grouper par/).fill("nom");

  await page.getByLabel("Interactions automatiques (cross-filter)").check();
  await saveApp(page);

  // 3. Runtime : déplacer la carte → aggregate refetch avec body.bbox après debounce.
  await page.goto("/apps/9");
  const canvas = page.locator("canvas.maplibregl-canvas").first();
  await expect(canvas).toBeVisible();
  const box = await canvas.boundingBox();
  if (!box) throw new Error("map canvas has no bounding box");

  const bboxReq = page.waitForRequest(
    (r) =>
      r.method() === "POST" &&
      r.url().includes("/collections/geo/aggregate") &&
      (r.postData() ?? "").includes("bbox"),
    { timeout: 10000 },
  );
  const cx = box.x + box.width / 2;
  const cy = box.y + box.height / 2;
  await page.mouse.move(cx, cy);
  await page.mouse.down();
  await page.mouse.move(cx - 140, cy - 90, { steps: 10 });
  await page.mouse.move(cx - 180, cy - 120, { steps: 6 });
  await page.mouse.up();
  await bboxReq;
});

// -------------------------------------------------------------------------
// Scénario 3 — plage temporelle : un widget date-range filtre une table liée
// à un dataset timeField.
// -------------------------------------------------------------------------
test("a date-range widget filters a timeField-bound dataset", async ({ page }) => {
  await mockCore(page);

  let savedDataset: ConfigInput["dataset"];

  await page.route("https://core.test/**/collections", async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    await fulfillTyped(route, "/v1/collections", "get", {
      collections: [
        mockCollection({
          id: "events",
          title: "Événements",
          tableName: "events",
          isPublic: true,
          geometryType: null,
          srid: null,
          permissions: { read: true, write: true, delete: false, share: false },
          featureCount: 2,
        }),
      ],
    });
  });
  await page.route("https://core.test/**/collections/events/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "events",
      pk: "id",
      geometry: null,
      fields: [
        { name: "nom", type: "string" },
        { name: "date", type: "string" },
      ],
    });
  });
  await page.route("https://core.test/**/collections/events/items*", async (route) => {
    const url = new URL(route.request().url());
    const gte = url.searchParams.get("date__gte");
    const lte = url.searchParams.get("date__lte");
    const all = [
      { id: 1, properties: { nom: "Ancien", date: "2020-05-01" } },
      { id: 2, properties: { nom: "Récent", date: "2026-06-01" } },
    ];
    const features =
      gte && lte ? all.filter((f) => f.properties.date >= gte && f.properties.date <= lte) : all;
    await fulfillGeoJson(route, "/v1/collections/{collection_id}/items", {
      type: "FeatureCollection",
      features,
    });
  });
  await page.route("https://core.test/**/configs/by-item/dataset-1", async (route) => {
    if (route.request().method() === "PUT") {
      savedDataset = (await route.request().postDataJSON()).dataset;
      await fulfillTyped(
        route,
        "/v1/configs/by-item/{item_id}",
        "put",
        configRead({
          id: "cfg-dataset",
          itemId: "dataset-1",
          kind: "dataset",
          config: { kind: "dataset", dataset: savedDataset },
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
            reactsToExtent: false,
            source: "collection",
            collectionId: "events",
            columns: {},
            ...savedDataset,
          },
        },
      }),
    );
  });
  await mockItemDetail(page, "dataset-1", {
    title: "Événements partagés",
    configId: "cfg-dataset",
  });

  await setupTimeFieldDatasetAndApp(page);

  // Runtime : la table montre les deux lignes.
  await page.goto("/apps/9");
  await expect(page.getByRole("cell", { name: "Récent" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "Ancien" })).toBeVisible();

  // Remplir la plage → la table refetch avec date__gte/date__lte.
  const rangeReq = page.waitForRequest(
    (r) =>
      r.url().includes("/collections/events/items") &&
      r.url().includes("date__gte=2026-01-01") &&
      r.url().includes("date__lte=2026-12-31"),
  );
  await page.getByLabel("Date de début").fill("2026-01-01");
  await page.getByLabel("Date de fin").fill("2026-12-31");
  await rangeReq;
  await expect(page.getByRole("cell", { name: "Ancien" })).toBeHidden();
  await expect(page.getByRole("cell", { name: "Récent" })).toBeVisible();
});

// -------------------------------------------------------------------------
// Scénario 4 — restauration de l'état analytique depuis l'URL (?ctx=).
// Réutilise le montage du scénario 3 (plage temporelle, déterministe).
// -------------------------------------------------------------------------
test("the analytics context in the URL restores on reload", async ({ page }) => {
  await mockCore(page);

  let savedDataset: ConfigInput["dataset"];

  await page.route("https://core.test/**/collections", async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    await fulfillTyped(route, "/v1/collections", "get", {
      collections: [
        mockCollection({
          id: "events",
          title: "Événements",
          tableName: "events",
          isPublic: true,
          geometryType: null,
          srid: null,
          permissions: { read: true, write: true, delete: false, share: false },
          featureCount: 2,
        }),
      ],
    });
  });
  await page.route("https://core.test/**/collections/events/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "events",
      pk: "id",
      geometry: null,
      fields: [
        { name: "nom", type: "string" },
        { name: "date", type: "string" },
      ],
    });
  });
  await page.route("https://core.test/**/collections/events/items*", async (route) => {
    const url = new URL(route.request().url());
    const gte = url.searchParams.get("date__gte");
    const lte = url.searchParams.get("date__lte");
    const all = [
      { id: 1, properties: { nom: "Ancien", date: "2020-05-01" } },
      { id: 2, properties: { nom: "Récent", date: "2026-06-01" } },
    ];
    const features =
      gte && lte ? all.filter((f) => f.properties.date >= gte && f.properties.date <= lte) : all;
    await fulfillGeoJson(route, "/v1/collections/{collection_id}/items", {
      type: "FeatureCollection",
      features,
    });
  });
  await page.route("https://core.test/**/configs/by-item/dataset-1", async (route) => {
    if (route.request().method() === "PUT") {
      savedDataset = (await route.request().postDataJSON()).dataset;
      await fulfillTyped(
        route,
        "/v1/configs/by-item/{item_id}",
        "put",
        configRead({
          id: "cfg-dataset",
          itemId: "dataset-1",
          kind: "dataset",
          config: { kind: "dataset", dataset: savedDataset },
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
            reactsToExtent: false,
            source: "collection",
            collectionId: "events",
            columns: {},
            ...savedDataset,
          },
        },
      }),
    );
  });
  await mockItemDetail(page, "dataset-1", {
    title: "Événements partagés",
    configId: "cfg-dataset",
  });

  await setupTimeFieldDatasetAndApp(page);

  await page.goto("/apps/9");
  await expect(page.getByRole("cell", { name: "Ancien" })).toBeVisible();

  // Poser la plage → ?ctx= encode le timeRange (après debounce).
  await page.getByLabel("Date de début").fill("2026-01-01");
  await page.getByLabel("Date de fin").fill("2026-12-31");
  await expect(page.getByRole("cell", { name: "Ancien" })).toBeHidden();
  await expect.poll(() => decodeCtx(page.url()).timeRange).not.toBeNull();
  const restored = page.url();
  expect(restored).toContain("ctx=");

  // Navigation fraîche sur l'URL capturée → l'état est restauré sans re-remplir.
  await page.goto(restored);
  await expect(page.getByRole("cell", { name: "Récent" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "Ancien" })).toBeHidden();
});

// -------------------------------------------------------------------------
// Scénario 5 — non-régression : une app sans interactions auto ("manual") ne
// déclenche AUCUN filtrage automatique au clic ; le câblage manuel du bus
// (chart.categorySelected → table.setFilter) continue de fonctionner. Les deux
// canaux coexistent (spec §5).
// -------------------------------------------------------------------------
test("an existing app without interactions never auto-filters on click", async ({ page }) => {
  // P27.04 : horloge pilotée — la preuve négative avance le temps (debounce
  // compris) au lieu de dormir.
  await page.clock.install();
  await mockCore(page);

  await page.route("https://core.test/**/collections/analytics/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "analytics",
      pk: "id",
      geometry: null,
      fields: [
        { name: "categorie", type: "string" },
        { name: "valeur", type: "number" },
      ],
    });
  });
  await page.route("https://core.test/**/collections/analytics/items*", async (route) => {
    const cat = new URL(route.request().url()).searchParams.get("categorie");
    const all = [
      { id: 1, properties: { categorie: "Nord", valeur: 100 } },
      { id: 2, properties: { categorie: "Sud", valeur: 100 } },
    ];
    const features = cat ? all.filter((f) => f.properties.categorie === cat) : all;
    await fulfillGeoJson(route, "/v1/collections/{collection_id}/items", {
      type: "FeatureCollection",
      features,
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

  await createApp(page, "Non-régression");

  await addFeaturesSource(page, "analytics");
  await promoteLastSource(page, 1);
  await addFeaturesSource(page, "analytics");
  await promoteLastSource(page, 2);

  await page.getByRole("button", { name: "Graphique", exact: true }).click();
  await page.getByLabel("Source de données").selectOption({ index: 1 });
  await page.getByLabel("Champ catégorie").fill("categorie");

  await page.getByRole("button", { name: "Table", exact: true }).click();
  await page.getByLabel("Source de données").selectOption({ index: 2 });

  // Câblage MANUEL chart.categorySelected → table.setFilter (comme actions.spec.ts).
  await page.getByLabel("Widget émetteur").selectOption({ label: "Graphique" });
  await page.getByLabel("Événement").selectOption("categorySelected");
  await page.getByLabel("Widget cible").selectOption({ label: "Table" });
  await page.getByLabel("Action", { exact: true }).selectOption("setFilter");
  await page.getByRole("button", { name: "Ajouter une action" }).click();
  await expect(page.getByText(/Graphique\.categorySelected → Table\.setFilter/)).toBeVisible();

  // Interactions automatiques OFF (contrairement au défaut des nouvelles apps).
  await page.getByLabel("Interactions automatiques (cross-filter)").uncheck();
  await saveApp(page);

  await page.goto("/apps/9");
  await expect(page.getByRole("cell", { name: "Nord" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "Sud" })).toBeVisible();

  const chart = page.getByTestId("echart");
  await expect(chart.locator("canvas")).toBeVisible();
  const box = await chart.boundingBox();
  if (!box) throw new Error("chart canvas has no bounding box");

  // Clic sur la barre "Nord" : le canal MANUEL filtre la table…
  const manualReq = page.waitForRequest(
    (r) => r.url().includes("/collections/analytics/items") && r.url().includes("categorie=Nord"),
  );
  await chart.click({ position: { x: box.width * 0.3, y: box.height * 0.42 } });
  await manualReq;
  await expect(page.getByRole("cell", { name: "Sud" })).toBeHidden();

  // …mais AUCUN contexte analytique n'a été écrit dans l'URL (interactions
  // "manual") : additivité (contrainte globale #1) — pas de ?ctx= du tout,
  // même vide, pour une app qui ne passe jamais en mode auto. On laisse passer
  // le délai du debounce (EXTENT_DEBOUNCE_MS = 500ms) pour s'assurer qu'aucune
  // écriture différée ne survient.
  await page.clock.fastForward(1000);
  expect(new URL(page.url()).searchParams.has("ctx")).toBe(false);
});

// Montage commun scénarios 3 & 4 : dataset timeField "date" réglé via
// DatasetEditPage, puis app dateRangeFilter + table sur ce dataset.
async function setupTimeFieldDatasetAndApp(page: Page) {
  await page.goto("/");
  await page.getByRole("button", { name: "Nouveau" }).click();
  const dialog = page.getByRole("dialog", { name: "Nouvel élément" });
  await dialog.getByLabel("Type").selectOption("dataset");
  await dialog.getByLabel("Collection source").selectOption("events");
  await dialog.getByLabel("Titre").fill("Événements partagés");
  await dialog.getByRole("button", { name: "Créer" }).click();
  await expect(page).toHaveURL(/\/datasets\/dataset-1\/edit$/);
  await page.getByLabel("Colonne temporelle").selectOption("date");
  await page.getByRole("button", { name: "Enregistrer les colonnes" }).click();

  await createApp(page, "Plage temporelle");
  await addFeaturesSource(page, "events");
  await promoteLastSource(page, 1);

  await page.getByRole("button", { name: "Plage de dates" }).click();
  await page.getByRole("button", { name: "Table", exact: true }).click();
  await page.getByLabel("Source de données").selectOption({ index: 1 });

  await page.getByLabel("Interactions automatiques (cross-filter)").check();
  await saveApp(page);
}

// -------------------------------------------------------------------------
// Scénario 6 — select multi-valeurs : cocher/décocher des valeurs filtre une
// table sur le même dataset via field__in.
// -------------------------------------------------------------------------
test("a select filter multi-value cross-filters a table via field__in", async ({ page }) => {
  await mockCore(page);

  await page.route("https://core.test/**/collections/analytics/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "analytics",
      pk: "id",
      geometry: null,
      fields: [{ name: "categorie", type: "string" }],
    });
  });
  await page.route("https://core.test/**/collections/analytics/items*", async (route) => {
    const inList = new URL(route.request().url()).searchParams.get("categorie__in");
    const all = [
      { id: 1, properties: { categorie: "Nord" } },
      { id: 2, properties: { categorie: "Sud" } },
    ];
    const features = inList
      ? all.filter((f) => inList.split(",").includes(f.properties.categorie))
      : all;
    await fulfillGeoJson(route, "/v1/collections/{collection_id}/items", {
      type: "FeatureCollection",
      features,
    });
  });
  await page.route("https://core.test/**/collections/analytics/aggregate", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/aggregate", "post", {
      pending: false,
      categoryKey: "categorie",
      rows: [
        { categorie: "Nord", value: 1 },
        { categorie: "Sud", value: 1 },
      ],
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

  await createApp(page, "Select cross-filter");
  await addFeaturesSource(page, "analytics");
  await promoteLastSource(page, 1);
  await addFeaturesSource(page, "analytics");
  await promoteLastSource(page, 2);

  await page.getByRole("button", { name: "Sélecteur" }).click();
  await page.getByLabel("Source de données").selectOption({ index: 1 });
  await page.getByLabel("Champ du sélecteur").fill("categorie");

  await page.getByRole("button", { name: "Table", exact: true }).click();
  await page.getByLabel("Source de données").selectOption({ index: 2 });

  await page.getByLabel("Interactions automatiques (cross-filter)").check();
  await saveApp(page);

  await page.goto("/apps/9");
  await expect(page.getByRole("cell", { name: "Nord" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "Sud" })).toBeVisible();

  const filteredReq = page.waitForRequest(
    (r) =>
      r.url().includes("/collections/analytics/items") && r.url().includes("categorie__in=Nord"),
  );
  await page.getByLabel("Nord").check();
  await filteredReq;
  await expect(page.getByRole("cell", { name: "Sud" })).toBeHidden();
  await expect(page.getByRole("cell", { name: "Nord" })).toBeVisible();

  await page.getByLabel("Nord").uncheck();
  await expect(page.getByRole("cell", { name: "Sud" })).toBeVisible();
});

// -------------------------------------------------------------------------
// Scénario 7 — slider numérique : déplacer une poignée filtre une table par
// plage (field__gte/field__lte), revenir aux bornes complètes l'efface.
// -------------------------------------------------------------------------
test("a slider filter cross-filters a table by range, resetting to full bounds clears it", async ({
  page,
}) => {
  await mockCore(page);

  await page.route("https://core.test/**/collections/mesures/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "mesures",
      pk: "id",
      geometry: null,
      fields: [{ name: "score", type: "number" }],
    });
  });
  await page.route("https://core.test/**/collections/mesures/items*", async (route) => {
    const url = new URL(route.request().url());
    const gte = url.searchParams.get("score__gte");
    const all = [
      { id: 1, properties: { score: 10 } },
      { id: 2, properties: { score: 90 } },
    ];
    const features = gte ? all.filter((f) => f.properties.score >= Number(gte)) : all;
    await fulfillGeoJson(route, "/v1/collections/{collection_id}/items", {
      type: "FeatureCollection",
      features,
    });
  });
  await page.route("https://core.test/**/collections/mesures/aggregate", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/aggregate", "post", {
      pending: false,
      categoryKey: "group",
      rows: [{ group: "Total", min: 10, max: 90 }],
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
            collectionId: "mesures",
            columns: {},
            timeField: null,
            reactsToExtent: false,
          },
        },
      }),
    );
  });

  await createApp(page, "Slider cross-filter");
  await addFeaturesSource(page, "mesures");
  await promoteLastSource(page, 1);
  await addFeaturesSource(page, "mesures");
  await promoteLastSource(page, 2);

  await page.getByRole("button", { name: "Curseur" }).click();
  await page.getByLabel("Source de données").selectOption({ index: 1 });
  await page.getByLabel("Champ du curseur").fill("score");

  await page.getByRole("button", { name: "Table", exact: true }).click();
  await page.getByLabel("Source de données").selectOption({ index: 2 });

  await page.getByLabel("Interactions automatiques (cross-filter)").check();
  await saveApp(page);

  await page.goto("/apps/9");
  await expect(page.getByRole("cell", { name: "10" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "90" })).toBeVisible();

  const minInput = page.getByRole("slider", { name: "Borne minimale" });
  await expect(minInput).toHaveAttribute("aria-valuenow", "10");
  const filteredReq = page.waitForRequest(
    (r) => r.url().includes("/collections/mesures/items") && r.url().includes("score__gte=50"),
  );
  // Slider Radix : pilotage clavier (PageUp = +10 pas) de 10 à 50.
  await minInput.focus();
  for (let i = 0; i < 4; i++) await page.keyboard.press("PageUp");
  await filteredReq;
  await expect(page.getByRole("cell", { name: "10" })).toBeHidden();
  await expect(page.getByRole("cell", { name: "90" })).toBeVisible();

  await page.keyboard.press("Home");
  await expect(page.getByRole("cell", { name: "10" })).toBeVisible();
});

// -------------------------------------------------------------------------
// Scénario 8 — indicateur : période + cross-filter affichent deux chips,
// effacer une chip ne touche pas l'autre, "Tout effacer" vide tout.
// -------------------------------------------------------------------------
test("the context indicator shows chips for active period and cross-filter, clears individually and globally", async ({
  page,
}) => {
  await mockCore(page);

  await page.route("https://core.test/**/collections/analytics/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "analytics",
      pk: "id",
      geometry: null,
      fields: [
        { name: "categorie", type: "string" },
        { name: "valeur", type: "number" },
      ],
    });
  });
  await page.route("https://core.test/**/collections/analytics/items*", async (route) => {
    await fulfillGeoJson(route, "/v1/collections/{collection_id}/items", {
      type: "FeatureCollection",
      features: [
        { id: 1, properties: { categorie: "Nord", valeur: 100 } },
        { id: 2, properties: { categorie: "Sud", valeur: 100 } },
      ],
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

  await createApp(page, "Indicateur");
  await addFeaturesSource(page, "analytics");
  await promoteLastSource(page, 1);

  await page.getByRole("button", { name: "Graphique", exact: true }).click();
  await page.getByLabel("Source de données").selectOption({ index: 1 });
  await page.getByLabel("Champ catégorie").fill("categorie");

  await page.getByRole("button", { name: "Plage de dates" }).click();

  await page.getByLabel("Interactions automatiques (cross-filter)").check();
  await saveApp(page);

  await page.goto("/apps/9");
  await page.getByLabel("Date de début").fill("2026-01-01");
  await page.getByLabel("Date de fin").fill("2026-02-01");
  await expect(page.getByText(/Période : 2026-01-01 → 2026-02-01/)).toBeVisible();
  await expect(page.getByText("Tout effacer")).toBeHidden();

  const chart = page.getByTestId("echart");
  const box = await chart.boundingBox();
  if (!box) throw new Error("chart canvas has no bounding box");
  await chart.click({ position: { x: box.width * 0.3, y: box.height * 0.42 } });
  await expect(page.getByText(/categorie : Nord/)).toBeVisible();

  await page.getByLabel("Effacer le filtre categorie").click();
  await expect(page.getByText(/categorie : Nord/)).toBeHidden();
  await expect(page.getByText(/Période :/)).toBeVisible();

  await chart.click({ position: { x: box.width * 0.3, y: box.height * 0.42 } });
  await page.getByRole("button", { name: "Tout effacer" }).click();
  await expect(page.getByText(/Période :/)).toBeHidden();
  await expect(page.getByText(/categorie : Nord/)).toBeHidden();
});

// -------------------------------------------------------------------------
// Scénario 9 — non-régression : une app en interactions "manual" n'affiche
// jamais l'indicateur et le sélecteur ne filtre jamais rien.
// -------------------------------------------------------------------------
test("interactions manual: no indicator, select/slider never cross-filter", async ({ page }) => {
  await mockCore(page);

  await page.route("https://core.test/**/collections/analytics/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "analytics",
      pk: "id",
      geometry: null,
      fields: [{ name: "categorie", type: "string" }],
    });
  });
  await page.route("https://core.test/**/collections/analytics/items*", async (route) => {
    await fulfillGeoJson(route, "/v1/collections/{collection_id}/items", {
      type: "FeatureCollection",
      features: [
        { id: 1, properties: { categorie: "Nord" } },
        { id: 2, properties: { categorie: "Sud" } },
      ],
    });
  });
  await page.route("https://core.test/**/collections/analytics/aggregate", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/aggregate", "post", {
      pending: false,
      categoryKey: "categorie",
      rows: [
        { categorie: "Nord", value: 1 },
        { categorie: "Sud", value: 1 },
      ],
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

  await createApp(page, "Manual non-regression");
  await addFeaturesSource(page, "analytics");
  await promoteLastSource(page, 1);
  await addFeaturesSource(page, "analytics");
  await promoteLastSource(page, 2);

  await page.getByRole("button", { name: "Sélecteur" }).click();
  await page.getByLabel("Source de données").selectOption({ index: 1 });
  await page.getByLabel("Champ du sélecteur").fill("categorie");
  await page.getByRole("button", { name: "Table", exact: true }).click();
  await page.getByLabel("Source de données").selectOption({ index: 2 });

  // Interactions automatiques OFF — le défaut des nouvelles apps est "auto"
  // (cf. scénario 5), donc il faut décocher explicitement pour tester "manual".
  await page.getByLabel("Interactions automatiques (cross-filter)").uncheck();
  await saveApp(page);

  await page.goto("/apps/9");
  await expect(page.getByRole("cell", { name: "Nord" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "Sud" })).toBeVisible();
  // Le sélecteur est un composant entièrement piloté par AnalyticsContext (pas
  // d'état local) : en mode "manual", setCrossFilter est un no-op, donc la case
  // ne passe jamais à cochée après le clic — on utilise .click() (pas .check(),
  // qui échouerait sur l'assertion Playwright « la case doit finir cochée »).
  await page.getByLabel("Nord").click();
  await expect(page.getByLabel("Nord")).not.toBeChecked();
  await expect(page.getByRole("cell", { name: "Sud" })).toBeVisible(); // toujours visible : pas de filtrage
  // …et rien n'a été écrit dans AnalyticsContext : aucune chip d'indicateur
  // n'apparaît pour ce filtre, preuve que le canal automatique est resté inerte.
  await expect(page.getByLabel("Effacer le filtre categorie")).toHaveCount(0);
});

// -------------------------------------------------------------------------
// Scénario 10 (SP-14d) — menu « explorer » : « Voir les entités » montre les
// lignes filtrées par le cross-filter courant, que le panneau soit ouvert
// depuis un autre widget ou depuis le widget qui a lui-même posé le filtre.
// -------------------------------------------------------------------------
test("voir les entités shows cross-filtered rows, even opened from the widget that set the filter", async ({
  page,
}) => {
  await mockCore(page);

  await page.route("https://core.test/**/collections/analytics/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "analytics",
      pk: "id",
      geometry: null,
      fields: [
        { name: "categorie", type: "string" },
        { name: "valeur", type: "number" },
      ],
    });
  });
  await page.route("https://core.test/**/collections/analytics/items*", async (route) => {
    const cat = new URL(route.request().url()).searchParams.get("categorie");
    const all = [
      { id: 1, properties: { categorie: "Nord", valeur: 100 } },
      { id: 2, properties: { categorie: "Sud", valeur: 100 } },
    ];
    const features = cat ? all.filter((f) => f.properties.categorie === cat) : all;
    await fulfillGeoJson(route, "/v1/collections/{collection_id}/items", {
      type: "FeatureCollection",
      features,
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

  await createApp(page, "Explorer");
  await addFeaturesSource(page, "analytics");
  await promoteLastSource(page, 1);
  await addFeaturesSource(page, "analytics");
  await promoteLastSource(page, 2);

  await page.getByRole("button", { name: "Graphique", exact: true }).click();
  await page.getByLabel("Source de données").selectOption({ index: 1 });
  await page.getByLabel("Champ catégorie").fill("categorie");

  await page.getByRole("button", { name: "Table", exact: true }).click();
  await page.getByLabel("Source de données").selectOption({ index: 2 });

  await page.getByLabel("Interactions automatiques (cross-filter)").check();
  await saveApp(page);

  await page.goto("/apps/9");
  const chart = page.getByTestId("echart");
  await expect(chart.locator("canvas")).toBeVisible();
  const box = await chart.boundingBox();
  if (!box) throw new Error("chart canvas has no bounding box");
  const nordBar = { x: box.width * 0.3, y: box.height * 0.42 };
  const filteredReq = page.waitForRequest(
    (r) => r.url().includes("/collections/analytics/items") && r.url().includes("categorie=Nord"),
  );
  await chart.click({ position: nordBar });
  await filteredReq;

  // Ouvrir « Voir les entités » depuis la Table (widget différent de l'origine
  // du clic) — le graphique est ajouté en premier, donc son bouton Explorer
  // est `.first()`, celui de la table `.last()`. Le tableau du tiroir est
  // rendu avant le GridCanvas dans AppRenderer (ExplorerDrawer précède
  // DataProvider/GridCanvas dans le JSX) : c'est donc toujours le premier
  // <table> du DOM tant que le tiroir est ouvert, distinct du tableau du
  // widget Table sous-jacent (également cross-filtré, d'où l'ambiguïté sans
  // ce scoping).
  const drawerTable = page.locator("table").first();
  await page.getByRole("button", { name: "Explorer" }).last().click();
  await page.getByRole("button", { name: "Voir les entités" }).click();
  await expect(drawerTable.getByRole("cell", { name: "Nord" })).toBeVisible();
  await expect(drawerTable.getByRole("cell", { name: "Sud" })).toBeHidden();
  await page.getByRole("button", { name: "Fermer le panneau" }).click();
  await expect(page.getByRole("button", { name: "Fermer le panneau" })).toBeHidden();

  // Ouvrir « Voir les entités » depuis le Graphique lui-même (l'origine du
  // clic) — reste filtré, contrairement au graphique qui s'affiche lui-même
  // sans filtre (design §4 : la requête synthétique du tiroir n'a jamais
  // l'id d'un widget réel).
  await page.getByRole("button", { name: "Explorer" }).first().click();
  await page.getByRole("button", { name: "Voir les entités" }).click();
  await expect(drawerTable.getByRole("cell", { name: "Nord" })).toBeVisible();
  await expect(drawerTable.getByRole("cell", { name: "Sud" })).toBeHidden();

  // Fermer via Échap (plutôt que la croix, déjà couvert plus haut) — l'app
  // sous-jacente et son cross-filter restent inchangés.
  await page.keyboard.press("Escape");
  await expect(page.getByRole("button", { name: "Fermer le panneau" })).toBeHidden();
  await expect(page.getByRole("cell", { name: "Nord" })).toBeVisible();
});

// -------------------------------------------------------------------------
// Scénario 11 (SP-14d) — non-régression : une app `interactions: "manual"`
// n'affiche jamais le bouton « explorer », quel que soit le widget.
// -------------------------------------------------------------------------
test("the explorer menu never appears when interactions is manual", async ({ page }) => {
  await mockCore(page);
  await page.route("https://core.test/**/collections/analytics/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "analytics",
      pk: "id",
      geometry: null,
      fields: [{ name: "categorie", type: "string" }],
    });
  });
  await page.route("https://core.test/**/collections/analytics/items*", async (route) => {
    await fulfillGeoJson(route, "/v1/collections/{collection_id}/items", {
      type: "FeatureCollection",
      features: [{ id: 1, properties: { categorie: "Nord" } }],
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

  await createApp(page, "Manuel");
  await addFeaturesSource(page, "analytics");
  await promoteLastSource(page, 1);
  await page.getByRole("button", { name: "Table", exact: true }).click();
  await page.getByLabel("Source de données").selectOption({ index: 1 });
  await page.getByLabel("Interactions automatiques (cross-filter)").uncheck();
  await saveApp(page);

  await page.goto("/apps/9");
  await expect(page.getByRole("cell", { name: "Nord" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Explorer" })).toHaveCount(0);
});

// -------------------------------------------------------------------------
// Scénario 12 (SP-14e) — KPI riche : delta affiché contre la période de
// référence quand referencePeriod + plage temporelle + dataset.timeField
// sont tous actifs.
// -------------------------------------------------------------------------
test("a KPI shows a delta badge against the reference period", async ({ page }) => {
  await mockCore(page);

  let savedDataset: ConfigInput["dataset"];

  await page.route("https://core.test/**/collections", async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    await fulfillTyped(route, "/v1/collections", "get", {
      collections: [
        mockCollection({
          id: "events",
          title: "Événements",
          tableName: "events",
          isPublic: true,
          geometryType: null,
          srid: null,
          permissions: { read: true, write: true, delete: false, share: false },
          featureCount: 2,
        }),
      ],
    });
  });
  await page.route("https://core.test/**/collections/events/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "events",
      pk: "id",
      geometry: null,
      fields: [
        { name: "nom", type: "string" },
        { name: "date", type: "string" },
      ],
    });
  });
  await page.route("https://core.test/**/collections/events/items*", async (route) => {
    await fulfillGeoJson(route, "/v1/collections/{collection_id}/items", {
      type: "FeatureCollection",
      features: [
        { id: 1, properties: { nom: "A", date: "2026-01-10" } },
        { id: 2, properties: { nom: "B", date: "2026-01-20" } },
      ],
    });
  });
  await page.route("https://core.test/**/collections/events/aggregate", async (route) => {
    const body = await route.request().postDataJSON();
    const gte = body.filters?.date__gte;
    if (gte === "2026-01-01")
      return fulfillTyped(route, "/v1/collections/{collection_id}/aggregate", "post", {
        pending: false,
        categoryKey: "group",
        rows: [{ group: "Total", value: 120 }],
      });
    if (gte === "2025-11-30")
      return fulfillTyped(route, "/v1/collections/{collection_id}/aggregate", "post", {
        pending: false,
        categoryKey: "group",
        rows: [{ group: "Total", value: 100 }],
      });
    await fulfillTyped(route, "/v1/collections/{collection_id}/aggregate", "post", {
      pending: false,
      categoryKey: "group",
      rows: [],
    });
  });
  await page.route("https://core.test/**/configs/by-item/dataset-1", async (route) => {
    if (route.request().method() === "PUT") {
      savedDataset = (await route.request().postDataJSON()).dataset;
      await fulfillTyped(
        route,
        "/v1/configs/by-item/{item_id}",
        "put",
        configRead({
          id: "cfg-dataset",
          itemId: "dataset-1",
          kind: "dataset",
          config: { kind: "dataset", dataset: savedDataset },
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
            reactsToExtent: false,
            source: "collection",
            collectionId: "events",
            columns: {},
            ...savedDataset,
          },
        },
      }),
    );
  });
  await mockItemDetail(page, "dataset-1", {
    title: "Événements partagés",
    configId: "cfg-dataset",
  });

  await page.goto("/");
  await page.getByRole("button", { name: "Nouveau" }).click();
  const dialog = page.getByRole("dialog", { name: "Nouvel élément" });
  await dialog.getByLabel("Type").selectOption("dataset");
  await dialog.getByLabel("Collection source").selectOption("events");
  await dialog.getByLabel("Titre").fill("Événements partagés");
  await dialog.getByRole("button", { name: "Créer" }).click();
  await expect(page).toHaveURL(/\/datasets\/dataset-1\/edit$/);
  await page.getByLabel("Colonne temporelle").selectOption("date");
  await page.getByRole("button", { name: "Enregistrer les colonnes" }).click();

  await createApp(page, "KPI delta");
  await addFeaturesSource(page, "events");
  await promoteLastSource(page, 1);

  await page.getByRole("button", { name: "Plage de dates" }).click();
  await page.getByRole("button", { name: "Indicateur", exact: true }).click();
  await page.getByLabel("Source de données").selectOption({ index: 1 });
  await page.getByLabel("Comparer à").selectOption("previous");

  await page.getByLabel("Interactions automatiques (cross-filter)").check();
  await saveApp(page);

  await page.goto("/apps/9");
  await page.getByLabel("Date de début").fill("2026-01-01");
  await page.getByLabel("Date de fin").fill("2026-02-01");

  await expect(page.getByText("120")).toBeVisible();
  await expect(page.getByText(/\+20 % vs période précédente/)).toBeVisible();
});

// -------------------------------------------------------------------------
// Scénario 13 (SP-14e) — seuil CEL : une pastille critique apparaît quand
// criticalWhen dépasse le seuil, absente sinon (indicateur à plat, sans
// contexte temporel).
// -------------------------------------------------------------------------
test("a KPI shows a critical pastille when criticalWhen is exceeded, none otherwise", async ({
  page,
}) => {
  await mockCore(page);

  await page.route("https://core.test/**/collections/analytics/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "analytics",
      pk: "id",
      geometry: null,
      fields: [{ name: "valeur", type: "number" }],
    });
  });
  await page.route("https://core.test/**/collections/analytics/items*", async (route) => {
    await fulfillGeoJson(route, "/v1/collections/{collection_id}/items", {
      type: "FeatureCollection",
      features: [
        { id: 1, properties: { valeur: 1 } },
        { id: 2, properties: { valeur: 1 } },
        { id: 3, properties: { valeur: 1 } },
      ],
    });
  });
  await page.route("https://core.test/**/collections/analytics/aggregate", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/aggregate", "post", {
      pending: false,
      categoryKey: "group",
      rows: [{ group: "Total", value: 3 }],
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

  await createApp(page, "Seuil CEL");
  await addFeaturesSource(page, "analytics");
  await promoteLastSource(page, 1);

  await page.getByRole("button", { name: "Indicateur", exact: true }).click();
  await page.getByLabel("Source de données").selectOption({ index: 1 });
  await page.getByLabel("Seuil critique (CEL)").fill("record.value > 2");

  await saveApp(page);

  await page.goto("/apps/9");
  await expect(page.getByText("3")).toBeVisible();
  await expect(page.getByLabel("Seuil critique atteint")).toBeVisible();
});

// -------------------------------------------------------------------------
// Scénario 14 (SP-14e) — chart en mode comparaison : 2 séries visibles
// (attribut data-chart-series du wrapper EChart, seul signal DOM fiable
// pour une légende rendue en canvas).
// -------------------------------------------------------------------------
test("chart compare-periods mode renders two aligned series", async ({ page }) => {
  await mockCore(page);

  let savedDataset: ConfigInput["dataset"];

  await page.route("https://core.test/**/collections", async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    await fulfillTyped(route, "/v1/collections", "get", {
      collections: [
        mockCollection({
          id: "events",
          title: "Événements",
          tableName: "events",
          isPublic: true,
          geometryType: null,
          srid: null,
          permissions: { read: true, write: true, delete: false, share: false },
          featureCount: 2,
        }),
      ],
    });
  });
  await page.route("https://core.test/**/collections/events/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "events",
      pk: "id",
      geometry: null,
      fields: [
        { name: "nom", type: "string" },
        { name: "date", type: "string" },
      ],
    });
  });
  await page.route("https://core.test/**/collections/events/items*", async (route) => {
    await fulfillGeoJson(route, "/v1/collections/{collection_id}/items", {
      type: "FeatureCollection",
      features: [
        { id: 1, properties: { nom: "A", date: "2026-01-01" } },
        { id: 2, properties: { nom: "B", date: "2026-01-02" } },
      ],
    });
  });
  await page.route("https://core.test/**/collections/events/aggregate", async (route) => {
    const body = await route.request().postDataJSON();
    const gte = body.filters?.date__gte;
    if (gte === "2026-01-01") {
      return fulfillTyped(route, "/v1/collections/{collection_id}/aggregate", "post", {
        pending: false,
        categoryKey: "date",
        rows: [
          { date: "2026-01-01 00:00:00", value: 5 },
          { date: "2026-01-02 00:00:00", value: 7 },
        ],
      });
    }
    if (gte === "2025-12-31") {
      return fulfillTyped(route, "/v1/collections/{collection_id}/aggregate", "post", {
        pending: false,
        categoryKey: "date",
        rows: [{ date: "2025-12-31 00:00:00", value: 3 }],
      });
    }
    await fulfillTyped(route, "/v1/collections/{collection_id}/aggregate", "post", {
      pending: false,
      categoryKey: "date",
      rows: [],
    });
  });
  await page.route("https://core.test/**/configs/by-item/dataset-1", async (route) => {
    if (route.request().method() === "PUT") {
      savedDataset = (await route.request().postDataJSON()).dataset;
      await fulfillTyped(
        route,
        "/v1/configs/by-item/{item_id}",
        "put",
        configRead({
          id: "cfg-dataset",
          itemId: "dataset-1",
          kind: "dataset",
          config: { kind: "dataset", dataset: savedDataset },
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
            reactsToExtent: false,
            source: "collection",
            collectionId: "events",
            columns: {},
            ...savedDataset,
          },
        },
      }),
    );
  });
  await mockItemDetail(page, "dataset-1", {
    title: "Événements partagés",
    configId: "cfg-dataset",
  });

  await page.goto("/");
  await page.getByRole("button", { name: "Nouveau" }).click();
  const dialog = page.getByRole("dialog", { name: "Nouvel élément" });
  await dialog.getByLabel("Type").selectOption("dataset");
  await dialog.getByLabel("Collection source").selectOption("events");
  await dialog.getByLabel("Titre").fill("Événements partagés");
  await dialog.getByRole("button", { name: "Créer" }).click();
  await expect(page).toHaveURL(/\/datasets\/dataset-1\/edit$/);
  await page.getByLabel("Colonne temporelle").selectOption("date");
  await page.getByRole("button", { name: "Enregistrer les colonnes" }).click();

  await createApp(page, "Chart compare");
  await addFeaturesSource(page, "events");
  await promoteLastSource(page, 1);

  await page.getByRole("button", { name: "Plage de dates" }).click();
  await page.getByRole("button", { name: "Graphique", exact: true }).click();
  await page.getByLabel("Source de données").selectOption({ index: 1 });
  await page.getByLabel("Type de graphique").selectOption("line");
  await page.getByLabel("Comparer les périodes").check();

  await page.getByLabel("Interactions automatiques (cross-filter)").check();
  await saveApp(page);

  await page.goto("/apps/9");
  await page.getByLabel("Date de début").fill("2026-01-01");
  await page.getByLabel("Date de fin").fill("2026-01-02");

  await expect(page.getByTestId("echart")).toHaveAttribute("data-chart-series", "2", {
    timeout: 10000,
  });
});

// -------------------------------------------------------------------------
// Scénario 15 (SP-14e) — non-régression explicite : indicateur/graphique
// sans les nouvelles props se comportent exactement comme avant, y compris
// avec une plage temporelle active.
// -------------------------------------------------------------------------
test("indicator and chart behave exactly as before without the new SP-14e props, even with an active time range", async ({
  page,
}) => {
  await mockCore(page);

  let savedDataset: ConfigInput["dataset"];

  await page.route("https://core.test/**/collections", async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    await fulfillTyped(route, "/v1/collections", "get", {
      collections: [
        mockCollection({
          id: "events",
          title: "Événements",
          tableName: "events",
          isPublic: true,
          geometryType: null,
          srid: null,
          permissions: { read: true, write: true, delete: false, share: false },
          featureCount: 2,
        }),
      ],
    });
  });
  await page.route("https://core.test/**/collections/events/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "events",
      pk: "id",
      geometry: null,
      fields: [
        { name: "nom", type: "string" },
        { name: "date", type: "string" },
      ],
    });
  });
  await page.route("https://core.test/**/collections/events/items*", async (route) => {
    await fulfillGeoJson(route, "/v1/collections/{collection_id}/items", {
      type: "FeatureCollection",
      features: [
        { id: 1, properties: { nom: "A", date: "2026-01-05" } },
        { id: 2, properties: { nom: "B", date: "2026-01-20" } },
      ],
    });
  });
  await page.route("https://core.test/**/collections/events/aggregate", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/aggregate", "post", {
      pending: false,
      categoryKey: "group",
      rows: [{ group: "Total", value: 2 }],
    });
  });
  await page.route("https://core.test/**/configs/by-item/dataset-1", async (route) => {
    if (route.request().method() === "PUT") {
      savedDataset = (await route.request().postDataJSON()).dataset;
      await fulfillTyped(
        route,
        "/v1/configs/by-item/{item_id}",
        "put",
        configRead({
          id: "cfg-dataset",
          itemId: "dataset-1",
          kind: "dataset",
          config: { kind: "dataset", dataset: savedDataset },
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
            reactsToExtent: false,
            source: "collection",
            collectionId: "events",
            columns: {},
            ...savedDataset,
          },
        },
      }),
    );
  });
  await mockItemDetail(page, "dataset-1", {
    title: "Événements partagés",
    configId: "cfg-dataset",
  });

  await page.goto("/");
  await page.getByRole("button", { name: "Nouveau" }).click();
  const dialog = page.getByRole("dialog", { name: "Nouvel élément" });
  await dialog.getByLabel("Type").selectOption("dataset");
  await dialog.getByLabel("Collection source").selectOption("events");
  await dialog.getByLabel("Titre").fill("Événements partagés");
  await dialog.getByRole("button", { name: "Créer" }).click();
  await expect(page).toHaveURL(/\/datasets\/dataset-1\/edit$/);
  await page.getByLabel("Colonne temporelle").selectOption("date");
  await page.getByRole("button", { name: "Enregistrer les colonnes" }).click();

  await createApp(page, "Non-régression KPI/Chart");
  await addFeaturesSource(page, "events");
  await promoteLastSource(page, 1);

  await page.getByRole("button", { name: "Plage de dates" }).click();
  await page.getByRole("button", { name: "Indicateur", exact: true }).click();
  await page.getByLabel("Source de données").selectOption({ index: 1 });
  await page.getByRole("button", { name: "Graphique", exact: true }).click();
  await page.getByLabel("Source de données").selectOption({ index: 1 });
  await page.getByLabel("Type de graphique").selectOption("line");

  await page.getByLabel("Interactions automatiques (cross-filter)").check();
  await saveApp(page);

  await page.goto("/apps/9");
  await page.getByLabel("Date de début").fill("2026-01-01");
  await page.getByLabel("Date de fin").fill("2026-02-01");

  await expect(page.getByText("2", { exact: true })).toBeVisible();
  await expect(page.getByTestId("echart")).toHaveAttribute("data-chart-series", "1");
});

// -------------------------------------------------------------------------
// Scénario 16 (SP-14f) — entonnoir : le clic sur une étape croise-filtre une
// table sur le même dataset, comme les barres (2 valeurs égales → l'étape
// "Nord" (première ligne) reste en haut).
// -------------------------------------------------------------------------
test("a funnel click cross-filters a table on the same dataset (SP-14f)", async ({ page }) => {
  await mockCore(page);
  await page.route("https://core.test/**/collections/analytics/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "analytics",
      pk: "id",
      geometry: null,
      fields: [
        { name: "categorie", type: "string" },
        { name: "valeur", type: "number" },
      ],
    });
  });
  await page.route("https://core.test/**/collections/analytics/items*", async (route) => {
    const cat = new URL(route.request().url()).searchParams.get("categorie");
    const all = [
      { id: 1, properties: { categorie: "Nord", valeur: 100 } },
      { id: 2, properties: { categorie: "Sud", valeur: 100 } },
    ];
    const features = cat ? all.filter((f) => f.properties.categorie === cat) : all;
    await fulfillGeoJson(route, "/v1/collections/{collection_id}/items", {
      type: "FeatureCollection",
      features,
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

  await createApp(page, "Funnel cross-filter");
  await addFeaturesSource(page, "analytics");
  await promoteLastSource(page, 1);
  await addFeaturesSource(page, "analytics");
  await promoteLastSource(page, 2);

  await page.getByRole("button", { name: "Graphique", exact: true }).click();
  await page.getByLabel("Source de données").selectOption({ index: 1 });
  await page.getByLabel("Type de graphique").selectOption("funnel");
  await page.getByLabel("Champ catégorie").fill("categorie");
  await page.getByLabel("Champ valeur").fill("valeur");

  await page.getByRole("button", { name: "Table", exact: true }).click();
  await page.getByLabel("Source de données").selectOption({ index: 2 });

  await page.getByLabel("Interactions automatiques (cross-filter)").check();
  await saveApp(page);

  await page.goto("/apps/9");
  const chart = page.getByTestId("echart");
  await expect(chart.locator("canvas")).toBeVisible();
  const box = await chart.boundingBox();
  if (!box) throw new Error("chart canvas has no bounding box");

  // Funnel with 2 equal-value stages stacks them top/bottom — top band is "Nord"
  // (first stage). Measured empirically (pixel color sampling of the rendered
  // canvas): with a 6:4 widget grid cell, the chart's actual plotting area is a
  // narrow horizontal strip roughly mid-height (title/legend padding above and
  // below it), so a naive geometric quarter-height guess (0.25) misses the
  // shape entirely and lands on transparent canvas — 0.42 lands inside the
  // "Nord" trapezoid consistently (same fraction as the existing bar-chart
  // click test above, which uses the identical widget size).
  const topStage = { x: box.width * 0.5, y: box.height * 0.42 };
  const filteredReq = page.waitForRequest(
    (r) => r.url().includes("/collections/analytics/items") && r.url().includes("categorie=Nord"),
  );
  await chart.click({ position: topStage });
  await filteredReq;
  await expect(page.getByRole("cell", { name: "Sud" })).toBeHidden();
});

// -------------------------------------------------------------------------
// Scénario 17 (SP-14f) — fumée sankey/treemap/sunburst : les trois types
// rendent sans planter à partir d'une source statistiques à groupBy
// multi-champs, preuve de bout en bout (builder → /aggregate → EChart).
// Pas de clic : les positions pixel des rectangles/flux ne sont pas
// prévisibles (design note tâche 12), contrairement à un funnel/barres.
// -------------------------------------------------------------------------
test("sankey, treemap and sunburst render from a multi-field groupBy dataset (SP-14f)", async ({
  page,
}) => {
  await mockCore(page);
  await page.route("https://core.test/**/collections/flows/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "flows",
      pk: "id",
      geometry: null,
      fields: [
        { name: "origin", type: "string" },
        { name: "destination", type: "string" },
        { name: "amount", type: "number" },
      ],
    });
  });
  await page.route("https://core.test/**/collections/flows/aggregate", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/aggregate", "post", {
      pending: false,
      categoryKey: ["origin", "destination"],
      rows: [
        { origin: "Paris", destination: "Lyon", value: 10 },
        { origin: "Paris", destination: "Marseille", value: 5 },
      ],
    });
  });

  await createApp(page, "Sankey/Treemap/Sunburst smoke");
  await page.getByRole("button", { name: "Ajouter une source" }).click();
  await page
    .getByLabel(/Type de la source/)
    .last()
    .selectOption("statistics");
  await page
    .getByLabel(/Collection de la source/)
    .last()
    .fill("flows");
  await page
    .getByLabel(/Grouper par/)
    .last()
    .fill("origin,destination");
  await page
    .getByLabel(/Champ agrégé/)
    .last()
    .fill("amount");

  for (const [type, label] of [
    ["sankey", "Flux (sankey)"],
    ["treemap", "Zones hiérarchiques (treemap)"],
    ["sunburst", "Soleil hiérarchique (sunburst)"],
  ] as const) {
    await page.getByRole("button", { name: "Graphique", exact: true }).click();
    await page.getByLabel("Source de données").selectOption({ index: 1 });
    await page.getByLabel("Type de graphique").selectOption(type);
    if (type === "sankey") {
      await page.getByLabel("Champ source").fill("origin");
      await page.getByLabel("Champ cible").fill("destination");
    } else {
      await page.getByRole("button", { name: "+ Niveau" }).click();
      await page.getByLabel("Niveau 1", { exact: true }).fill("origin");
    }
    void label;
  }
  await saveApp(page);

  await page.goto("/apps/9");
  await expect(page.getByTestId("echart").locator("canvas")).toHaveCount(3);
});

// -------------------------------------------------------------------------
// Scénario 18 (SP-14f) — histogramme : rend les classes calculées côté
// serveur et ne croise-filtre jamais au clic (filtrage par plage hors du
// modèle de cross-filter à valeur unique).
//
// Preuve à charge (task 12 review round 1) : un second widget Table réel,
// sur le MÊME dataset partagé que le graphique, cross-filter activé — pas
// seulement une absence de requête réseau avec rien d'abonné. La source du
// graphique est promue (comme la table) PUIS basculée en type
// "statistiques" : elle conserve ainsi le datasetId acquis par la
// promotion (DataSourcePanel ne le réinitialise pas au changement de type),
// donc `data.datasetId` reste défini côté graphique — si resolveClickFilter
// se trompait un jour pour "histogram", `setCrossFilter` serait bien émis
// et la table (même datasetId) le verrait. Le "Champ catégorie" est
// renseigné avec un champ réel ("city") : si le garde-fou
// `chartType === "histogram" → null` disparaissait de resolveClickFilter,
// le clic tomberait dans la branche générique et produirait un filtre
// `city=<label de la barre>` — observable par la table via le mock
// `/collections/pops/items*` (même mécanisme conditionnel que le mock
// `analytics/items*` du scénario funnel ci-dessus).
// -------------------------------------------------------------------------
test("a histogram renders binned data and never cross-filters on click (SP-14f)", async ({
  page,
}) => {
  await page.clock.install();
  await mockCore(page);
  await page.route("https://core.test/**/collections/pops/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "pops",
      pk: "id",
      geometry: null,
      fields: [
        { name: "city", type: "string" },
        { name: "pop", type: "number" },
      ],
    });
  });
  await page.route("https://core.test/**/collections/pops/aggregate", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/aggregate", "post", {
      pending: false,
      categoryKey: "bucketIndex",
      rows: [
        { bucketIndex: 0, bucketStart: 0, bucketEnd: 5, count: 3 },
        { bucketIndex: 1, bucketStart: 5, bucketEnd: 10, count: 7 },
      ],
    });
  });
  await page.route("https://core.test/**/collections/pops/items*", async (route) => {
    const city = new URL(route.request().url()).searchParams.get("city");
    const all = [
      { id: 1, properties: { city: "Paris", pop: 5 } },
      { id: 2, properties: { city: "Lyon", pop: 8 } },
    ];
    const features = city ? all.filter((f) => f.properties.city === city) : all;
    await fulfillGeoJson(route, "/v1/collections/{collection_id}/items", {
      type: "FeatureCollection",
      features,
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
            collectionId: "pops",
            columns: {},
            timeField: null,
            reactsToExtent: false,
          },
        },
      }),
    );
  });

  await createApp(page, "Histogram smoke");

  // Deux sources sur le même dataset partagé "pops" : une pour l'histogramme
  // (basculée en "Statistiques" après promotion), une pour la table qui
  // consomme réellement /items.
  await addFeaturesSource(page, "pops");
  await promoteLastSource(page, 1);
  await addFeaturesSource(page, "pops");
  await promoteLastSource(page, 2);

  await page
    .getByLabel(/Type de la source/)
    .first()
    .selectOption("statistics");
  await page
    .getByLabel(/Champ agrégé/)
    .last()
    .fill("pop");
  await page
    .getByLabel(/Nombre de classes/)
    .last()
    .fill("2");

  await page.getByRole("button", { name: "Graphique", exact: true }).click();
  await page.getByLabel("Source de données").selectOption({ index: 1 });
  await page.getByLabel("Type de graphique").selectOption("histogram");
  await page.getByLabel("Champ catégorie").fill("city");

  await page.getByRole("button", { name: "Table", exact: true }).click();
  await page.getByLabel("Source de données").selectOption({ index: 2 });
  await page.getByLabel("Interactions automatiques (cross-filter)").check();
  await saveApp(page);

  await page.goto("/apps/9");
  await expect(page.getByRole("cell", { name: "Paris" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "Lyon" })).toBeVisible();

  const chart = page.getByTestId("echart");
  await expect(chart.locator("canvas")).toBeVisible();
  const box = await chart.boundingBox();
  if (!box) throw new Error("chart canvas has no bounding box");

  let sawFilteredItemsRequest = false;
  page.on("request", (r) => {
    if (r.url().includes("/collections/pops/items") && new URL(r.url()).searchParams.has("city"))
      sawFilteredItemsRequest = true;
  });
  // Click position verified empirically (not assumed), same technique as the
  // funnel scenario above: rendered this exact 2-bucket histogram (counts 3
  // and 7) in a real browser and sampled canvas pixels on a grid to map the
  // two bars. ECharts only dispatches its "click" event when the click lands
  // on an actual graphic element — a click on blank canvas never fires it at
  // all, which would make this test pass vacuously regardless of whether the
  // histogram guard in resolveClickFilter is correct. The naive geometric
  // center (x:0.5, y:0.5) actually lands in the empty gap BETWEEN the two
  // bars (confirmed by sampling: at y:0.5 the solid-fill pixels stop around
  // x:0.47 and resume around x:0.57) — it would never have exercised the
  // click handler at all. The second bucket's bar (count=7, the taller one)
  // renders as a solid fill from x:0.59–0.88 / y:0.40–0.50 of the canvas box,
  // a comfortable margin; x:0.72/y:0.45 sits well inside it.
  const secondBar = { x: box.width * 0.72, y: box.height * 0.45 };
  await chart.click({ position: secondBar });
  await page.clock.fastForward(1000); // vide tout timer différé : prouve qu'aucun refetch ne part

  // Primary assertion: the table — a real consuming widget — still shows
  // every original row (it never narrowed), not just "no request was seen".
  await expect(page.getByRole("cell", { name: "Paris" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "Lyon" })).toBeVisible();
  expect(sawFilteredItemsRequest).toBe(false);
});

// -------------------------------------------------------------------------
// Scénario 19 (SP-14g) — tableau croisé : rend une grille avec totaux à
// partir d'une source statistiques à groupBy 2 champs (region, quarter),
// puis un clic sur un en-tête de LIGNE cross-filtre une table réelle sur le
// même dataset.
//
// Choix de fixture délibérés pour éviter toute ambiguïté de sélecteur :
// - Les 4 combinaisons région×trimestre sont TOUTES présentes (aucune
//   cellule à 0) : avec seulement 2 colonnes, un total de colonne égal à
//   l'unique cellule non nulle de cette colonne serait indiscernable d'une
//   cellule de donnée (`getByRole("cell", ...)` échouerait en mode strict).
//   Les 9 valeurs affichées (4 cellules + 2 totaux de ligne + 2 totaux de
//   colonne + 1 grand total) sont choisies deux à deux distinctes.
// - La table brute affiche une seule colonne calculée "label" (ex.
//   "Nord-Q1"), pas les champs bruts région/trimestre/valeur — sinon ses
//   propres cellules dupliqueraient soit les nombres du pivot, soit ses
//   propres libellés "Nord"/"Q1" entre les 2 lignes qui les partagent.
// -------------------------------------------------------------------------
test("a pivot renders row/column totals and a row-header click cross-filters a table on the same dataset (SP-14g)", async ({
  page,
}) => {
  await mockCore(page);
  await page.route("https://core.test/**/collections/sales/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "sales",
      pk: "id",
      geometry: null,
      fields: [
        { name: "region", type: "string" },
        { name: "quarter", type: "string" },
        { name: "label", type: "string" },
      ],
    });
  });
  await page.route("https://core.test/**/collections/sales/items*", async (route) => {
    const url = new URL(route.request().url());
    const region = url.searchParams.get("region");
    const quarter = url.searchParams.get("quarter");
    const all = [
      { id: 1, properties: { region: "Nord", quarter: "Q1", label: "Nord-Q1" } },
      { id: 2, properties: { region: "Nord", quarter: "Q2", label: "Nord-Q2" } },
      { id: 3, properties: { region: "Sud", quarter: "Q1", label: "Sud-Q1" } },
      { id: 4, properties: { region: "Sud", quarter: "Q2", label: "Sud-Q2" } },
    ];
    const features = all.filter(
      (f) =>
        (!region || f.properties.region === region) &&
        (!quarter || f.properties.quarter === quarter),
    );
    await fulfillGeoJson(route, "/v1/collections/{collection_id}/items", {
      type: "FeatureCollection",
      features,
    });
  });
  await page.route("https://core.test/**/collections/sales/aggregate", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/aggregate", "post", {
      pending: false,
      categoryKey: ["region", "quarter"],
      rows: [
        { region: "Nord", quarter: "Q1", value: 100 },
        { region: "Nord", quarter: "Q2", value: 23 },
        { region: "Sud", quarter: "Q1", value: 7 },
        { region: "Sud", quarter: "Q2", value: 41 },
      ],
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
            collectionId: "sales",
            columns: {},
            timeField: null,
            reactsToExtent: false,
          },
        },
      }),
    );
  });

  await createApp(page, "Pivot cross-filter");
  await addFeaturesSource(page, "sales");
  await promoteLastSource(page, 1);
  await addFeaturesSource(page, "sales");
  await promoteLastSource(page, 2);

  // Source 1 → basculée en statistiques, groupBy à 2 champs pour le pivot.
  await page
    .getByLabel(/Type de la source/)
    .first()
    .selectOption("statistics");
  await page
    .getByLabel(/Grouper par/)
    .first()
    .fill("region,quarter");
  await page
    .getByLabel(/Agrégation \(source/)
    .first()
    .selectOption("sum");
  await page
    .getByLabel(/Champ agrégé/)
    .first()
    .fill("value");

  await page.getByRole("button", { name: "Pivot" }).click();
  await page.getByLabel("Source de données").selectOption({ index: 1 });
  await page.getByLabel("Champ lignes").fill("region");
  await page.getByLabel("Champ colonnes").fill("quarter");

  // Source 2 → table brute liée au même dataset partagé, restreinte à la
  // colonne "label" pour ne jamais dupliquer un texte affiché par le pivot.
  await page.getByRole("button", { name: "Table", exact: true }).click();
  await page.getByLabel("Source de données").selectOption({ index: 2 });
  await page.getByLabel("Colonnes").fill("label");

  await page.getByLabel("Interactions automatiques (cross-filter)").check();
  await saveApp(page);

  await page.goto("/apps/9");

  // Grille rendue : cellules et totaux attendus, valeurs connues du fixture.
  // `exact: true` partout : Playwright fait un match par sous-chaîne par
  // défaut sur `name`, et "7"/"23" sont des sous-chaînes de "107"/"123".
  await expect(page.getByRole("cell", { name: "100", exact: true })).toBeVisible();
  await expect(page.getByRole("cell", { name: "23", exact: true })).toBeVisible();
  await expect(page.getByRole("cell", { name: "7", exact: true })).toBeVisible();
  await expect(page.getByRole("cell", { name: "123", exact: true })).toBeVisible(); // total de ligne Nord (100+23)
  await expect(page.getByRole("cell", { name: "107", exact: true })).toBeVisible(); // total de colonne Q1 (100+7)
  await expect(page.getByRole("cell", { name: "171", exact: true })).toBeVisible(); // grand total

  // La table montre les 4 lignes avant tout clic.
  await expect(page.getByText("Sud-Q1")).toBeVisible();
  await expect(page.getByText("Sud-Q2")).toBeVisible();

  // Clic sur l'en-tête de ligne "Nord" → la table ne montre plus que Nord.
  const filteredReq = page.waitForRequest(
    (r) => r.url().includes("/collections/sales/items") && r.url().includes("region=Nord"),
  );
  await page.getByRole("button", { name: "Nord", exact: true }).click();
  await filteredReq;
  await expect(page.getByText("Nord-Q1")).toBeVisible();
  await expect(page.getByText("Nord-Q2")).toBeVisible();
  await expect(page.getByText("Sud-Q1")).toBeHidden();
  await expect(page.getByText("Sud-Q2")).toBeHidden();
});

// -------------------------------------------------------------------------
// Scénario 20 (SP-14g) — même montage que le scénario 19, mais le clic est
// sur un en-tête de COLONNE : preuve que le filtre porte sur le champ
// colonnes (`quarter`), pas sur le champ lignes.
// -------------------------------------------------------------------------
test("a pivot column-header click cross-filters a table on the columns field (SP-14g)", async ({
  page,
}) => {
  await mockCore(page);
  await page.route("https://core.test/**/collections/sales/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "sales",
      pk: "id",
      geometry: null,
      fields: [
        { name: "region", type: "string" },
        { name: "quarter", type: "string" },
        { name: "label", type: "string" },
      ],
    });
  });
  await page.route("https://core.test/**/collections/sales/items*", async (route) => {
    const url = new URL(route.request().url());
    const region = url.searchParams.get("region");
    const quarter = url.searchParams.get("quarter");
    const all = [
      { id: 1, properties: { region: "Nord", quarter: "Q1", label: "Nord-Q1" } },
      { id: 2, properties: { region: "Nord", quarter: "Q2", label: "Nord-Q2" } },
      { id: 3, properties: { region: "Sud", quarter: "Q1", label: "Sud-Q1" } },
      { id: 4, properties: { region: "Sud", quarter: "Q2", label: "Sud-Q2" } },
    ];
    const features = all.filter(
      (f) =>
        (!region || f.properties.region === region) &&
        (!quarter || f.properties.quarter === quarter),
    );
    await fulfillGeoJson(route, "/v1/collections/{collection_id}/items", {
      type: "FeatureCollection",
      features,
    });
  });
  await page.route("https://core.test/**/collections/sales/aggregate", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/aggregate", "post", {
      pending: false,
      categoryKey: ["region", "quarter"],
      rows: [
        { region: "Nord", quarter: "Q1", value: 100 },
        { region: "Nord", quarter: "Q2", value: 23 },
        { region: "Sud", quarter: "Q1", value: 7 },
        { region: "Sud", quarter: "Q2", value: 41 },
      ],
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
            collectionId: "sales",
            columns: {},
            timeField: null,
            reactsToExtent: false,
          },
        },
      }),
    );
  });

  await createApp(page, "Pivot column cross-filter");
  await addFeaturesSource(page, "sales");
  await promoteLastSource(page, 1);
  await addFeaturesSource(page, "sales");
  await promoteLastSource(page, 2);

  await page
    .getByLabel(/Type de la source/)
    .first()
    .selectOption("statistics");
  await page
    .getByLabel(/Grouper par/)
    .first()
    .fill("region,quarter");
  await page
    .getByLabel(/Agrégation \(source/)
    .first()
    .selectOption("sum");
  await page
    .getByLabel(/Champ agrégé/)
    .first()
    .fill("value");

  await page.getByRole("button", { name: "Pivot" }).click();
  await page.getByLabel("Source de données").selectOption({ index: 1 });
  await page.getByLabel("Champ lignes").fill("region");
  await page.getByLabel("Champ colonnes").fill("quarter");

  await page.getByRole("button", { name: "Table", exact: true }).click();
  await page.getByLabel("Source de données").selectOption({ index: 2 });
  await page.getByLabel("Colonnes").fill("label");

  await page.getByLabel("Interactions automatiques (cross-filter)").check();
  await saveApp(page);

  await page.goto("/apps/9");

  // Clic sur l'en-tête de colonne "Q1" → seules les lignes du trimestre Q1
  // restent (Nord-Q1 et Sud-Q1), quelle que soit la région.
  const filteredReq = page.waitForRequest(
    (r) => r.url().includes("/collections/sales/items") && r.url().includes("quarter=Q1"),
  );
  await page.getByRole("button", { name: "Q1", exact: true }).click();
  await filteredReq;
  await expect(page.getByText("Nord-Q1")).toBeVisible();
  await expect(page.getByText("Sud-Q1")).toBeVisible();
  await expect(page.getByText("Nord-Q2")).toBeHidden();
  await expect(page.getByText("Sud-Q2")).toBeHidden();
});

// -------------------------------------------------------------------------
// Scénario 21 (SP-14g) — un pivot sans champs lignes/colonnes configurés
// affiche un message de configuration, ne plante jamais.
// -------------------------------------------------------------------------
test("an unconfigured pivot (no rows/columns fields) shows a configuration message (SP-14g)", async ({
  page,
}) => {
  await mockCore(page);
  await page.route("https://core.test/**/collections/analytics/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "analytics",
      pk: "id",
      geometry: null,
      fields: [
        { name: "categorie", type: "string" },
        { name: "valeur", type: "number" },
      ],
    });
  });
  await page.route("https://core.test/**/collections/analytics/items*", async (route) => {
    await fulfillGeoJson(route, "/v1/collections/{collection_id}/items", {
      type: "FeatureCollection",
      features: [{ id: 1, properties: { categorie: "Nord", valeur: 100 } }],
    });
  });

  await createApp(page, "Pivot unconfigured");
  await addFeaturesSource(page, "analytics");

  await page.getByRole("button", { name: "Pivot" }).click();
  await page.getByLabel("Source de données").selectOption({ index: 1 });
  await saveApp(page);

  await page.goto("/apps/9");
  await expect(page.getByText("Configurez les champs lignes et colonnes")).toBeVisible();
});

// -------------------------------------------------------------------------
// Scénario 22 (SP-14h) — couleur catégorielle : le widget Carte colore une
// couche polygonale par un champ catégoriel ; la légende affiche les valeurs
// distinctes obtenues via une requête statistics (groupBy) séparée de la
// DataSource "features" qui alimente la géométrie.
// -------------------------------------------------------------------------
test("a map with a categorical color encoding shows a legend built from a groupBy domain query (SP-14h)", async ({
  page,
}) => {
  await mockCore(page);
  await page.route("https://core.test/**/collections/communes/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "communes",
      pk: "id",
      geometry: { column: "geom", type: "Polygon", srid: 4326 },
      fields: [{ name: "region", type: "string" }],
    });
  });
  await page.route("https://core.test/**/collections/communes/items*", async (route) => {
    await fulfillGeoJson(route, "/v1/collections/{collection_id}/items", {
      type: "FeatureCollection",
      features: [
        {
          id: 1,
          geometry: {
            type: "Polygon",
            coordinates: [
              [
                [2, 46],
                [3, 46],
                [3, 47],
                [2, 47],
                [2, 46],
              ],
            ],
          },
          properties: { region: "Nord" },
        },
        {
          id: 2,
          geometry: {
            type: "Polygon",
            coordinates: [
              [
                [2, 44],
                [3, 44],
                [3, 45],
                [2, 45],
                [2, 44],
              ],
            ],
          },
          properties: { region: "Sud" },
        },
      ],
    });
  });
  await page.route("https://core.test/**/collections/communes/aggregate", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/aggregate", "post", {
      pending: false,
      categoryKey: "region",
      rows: [
        { region: "Nord", value: 1 },
        { region: "Sud", value: 1 },
      ],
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
            collectionId: "communes",
            columns: {},
            timeField: null,
            reactsToExtent: false,
          },
        },
      }),
    );
  });

  await createApp(page, "Carte catégorielle");
  await addFeaturesSource(page, "communes");
  await promoteLastSource(page, 1);

  await page.getByRole("button", { name: "Carte" }).click();
  await page.getByLabel("Source de données").selectOption({ index: 1 });
  await page.getByLabel("Champ couleur").fill("region");
  // Depuis SP-25 Task 11, le widget carte des apps ne fait plus aucune
  // requête réseau au rendu : le domaine doit être explicitement calculé et
  // gelé dans la config via ce bouton avant l'enregistrement (même geste
  // que map-symbology.spec.ts pour l'éditeur de cartes, Task 12).
  await page.getByRole("button", { name: "Recalculer les classes" }).click();
  await expect(page.getByText(/Nord, Sud/)).toBeVisible();
  await saveApp(page);

  await page.goto("/apps/9");
  await expect(page.locator("canvas.maplibregl-canvas")).toBeVisible();
  await expect(page.getByText("Nord")).toBeVisible();
  await expect(page.getByText("Sud")).toBeVisible();
});

// -------------------------------------------------------------------------
// Scénario 23 (SP-14h) — couleur + taille numériques : le widget Carte
// dimensionne et colore une couche ponctuelle par deux champs numériques ;
// la légende affiche les bornes des deux domaines (deux requêtes
// statistics distinctes, une par champ).
// -------------------------------------------------------------------------
test("a map with numeric color and size encodings shows a legend with both domains' bounds (SP-14h)", async ({
  page,
}) => {
  await mockCore(page);
  await page.route("https://core.test/**/collections/points/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "points",
      pk: "id",
      geometry: { column: "geom", type: "Point", srid: 4326 },
      fields: [
        { name: "valeur", type: "number" },
        { name: "montant", type: "number" },
      ],
    });
  });
  await page.route("https://core.test/**/collections/points/items*", async (route) => {
    await fulfillGeoJson(route, "/v1/collections/{collection_id}/items", {
      type: "FeatureCollection",
      features: [
        {
          id: 1,
          geometry: { type: "Point", coordinates: [2.3, 46.5] },
          properties: { valeur: 10, montant: 2 },
        },
        {
          id: 2,
          geometry: { type: "Point", coordinates: [2.5, 46.7] },
          properties: { valeur: 90, montant: 18 },
        },
      ],
    });
  });
  await page.route("https://core.test/**/collections/points/aggregate", async (route) => {
    const body = route.request().postDataJSON() as { measures?: { field: string }[] };
    const field = body.measures?.[0]?.field;
    if (field === "valeur") {
      await fulfillTyped(route, "/v1/collections/{collection_id}/aggregate", "post", {
        pending: false,
        categoryKey: "valeur",
        rows: [{ min: 10, max: 90 }],
      });
      return;
    }
    await fulfillTyped(route, "/v1/collections/{collection_id}/aggregate", "post", {
      pending: false,
      categoryKey: "montant",
      rows: [{ min: 2, max: 18 }],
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
            collectionId: "points",
            columns: {},
            timeField: null,
            reactsToExtent: false,
          },
        },
      }),
    );
  });

  await createApp(page, "Carte numérique");
  await addFeaturesSource(page, "points");
  await promoteLastSource(page, 1);

  await page.getByRole("button", { name: "Carte" }).click();
  await page.getByLabel("Source de données").selectOption({ index: 1 });
  await page.getByLabel("Champ couleur").fill("valeur");
  await page.getByLabel("Type de couleur").selectOption("numeric");
  // Depuis SP-25 Task 11, chaque domaine (couleur, taille) doit être
  // explicitement recalculé et gelé dans la config — le rendu ne déclenche
  // plus aucune requête réseau (même geste que map-symbology.spec.ts).
  await page.getByRole("button", { name: "Recalculer les classes" }).click();
  // Ancré sur le libellé du panneau d'auteur (`MapSymbologyEditor`), pas
  // sur "10 – 90" seul : l'aperçu live de l'app dans le builder rend déjà
  // le widget (donc parfois sa légende) à côté du panneau, ce qui rendrait
  // un texte aussi générique ambigu (mode strict Playwright, 2 éléments).
  await expect(page.getByText(/Classes calculées le .* : 10 – 90/)).toBeVisible();
  await page.getByLabel("Champ taille").fill("montant");
  await page.getByRole("button", { name: "Recalculer la taille" }).click();
  await expect(page.getByText(/Taille calculée le .* : 2 – 18/)).toBeVisible();
  await saveApp(page);

  await page.goto("/apps/9");
  await expect(page.locator("canvas.maplibregl-canvas")).toBeVisible();
  await expect(page.getByText("10 – 90")).toBeVisible();
  await expect(page.getByText("2 – 18")).toBeVisible();
});

// -------------------------------------------------------------------------
// Scénario 24 (SP-14h) — non-régression : un clic sur une entité stylée
// déclenche toujours le cross-filter par pk (comportement pk existant,
// inchangé par la symbologie). Fixture : une entité (id=1) en polygone
// couvrant tout le viewport par défaut (center [2.4,46.6], zoom 5), une
// seconde (id=2) placée hors champ (jamais rendue à l'écran) — n'importe
// quel clic sur le canvas ne peut donc toucher que id=1, sans dépendre
// d'un calcul précis de projection Web Mercator.
// -------------------------------------------------------------------------
test("a click on a styled map feature still cross-filters a sibling table by pk (SP-14h)", async ({
  page,
}) => {
  // La boucle de clic ci-dessous a sa propre échéance de 30 s, APRÈS une préparation
  // longue (app, deux sources, carte WebGL) : avec le budget par défaut (30 s pour
  // tout le test), le budget global expirait pendant la boucle sous charge CI.
  test.setTimeout(90_000);
  await mockCore(page);
  await page.route("https://core.test/**/collections/zones/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "zones",
      pk: "id",
      geometry: { column: "geom", type: "Polygon", srid: 4326 },
      fields: [{ name: "region", type: "string" }],
    });
  });
  await page.route("https://core.test/**/collections/zones/items*", async (route) => {
    const url = new URL(route.request().url());
    const id = url.searchParams.get("id");
    const all = [
      {
        id: 1,
        geometry: {
          type: "Polygon",
          coordinates: [
            [
              [-20, 30],
              [30, 30],
              [30, 65],
              [-20, 65],
              [-20, 30],
            ],
          ],
        },
        properties: { region: "Nord" },
      },
      {
        id: 2,
        geometry: {
          type: "Polygon",
          coordinates: [
            [
              [170, -80],
              [175, -80],
              [175, -75],
              [170, -75],
              [170, -80],
            ],
          ],
        },
        properties: { region: "Sud" },
      },
    ];
    const features = id ? all.filter((f) => String(f.id) === id) : all;
    await fulfillGeoJson(route, "/v1/collections/{collection_id}/items", {
      type: "FeatureCollection",
      features,
    });
  });
  await page.route("https://core.test/**/collections/zones/aggregate", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/aggregate", "post", {
      pending: false,
      categoryKey: "region",
      rows: [
        { region: "Nord", value: 1 },
        { region: "Sud", value: 1 },
      ],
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
            collectionId: "zones",
            columns: {},
            timeField: null,
            reactsToExtent: false,
          },
        },
      }),
    );
  });

  await createApp(page, "Carte cross-filter");
  await addFeaturesSource(page, "zones");
  await promoteLastSource(page, 1);
  await addFeaturesSource(page, "zones");
  await promoteLastSource(page, 2);

  await page.getByRole("button", { name: "Carte" }).click();
  await page.getByLabel("Source de données").selectOption({ index: 1 });
  await page.getByLabel("Champ couleur").fill("region");
  // Depuis SP-25 Task 11, le fill-color n'est rendu que si le domaine a été
  // explicitement calculé — sans ce clic, la couche polygonale ne peint
  // aucune feature (paint dégénéré), donc le clic de cross-filter ci-dessous
  // ne toucherait jamais rien.
  await page.getByRole("button", { name: "Recalculer les classes" }).click();
  await expect(page.getByText(/Nord, Sud/)).toBeVisible();

  await page.getByRole("button", { name: "Table", exact: true }).click();
  await page.getByLabel("Source de données").selectOption({ index: 2 });
  await page.getByLabel("Colonnes").fill("region");

  await page.getByLabel("Interactions automatiques (cross-filter)").check();
  await saveApp(page);

  await page.goto("/apps/9");
  await expect(page.getByRole("cell", { name: "Nord" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "Sud" })).toBeVisible();

  const canvas = page.locator("canvas.maplibregl-canvas").first();
  await expect(canvas).toBeVisible();
  const box = await canvas.boundingBox();
  if (!box) throw new Error("map canvas has no bounding box");

  // La géométrie de la couche (GeoJSON fetché puis peint par MapLibre) arrive
  // après le premier paint du canvas WebGL. MapLibre ne déclenche "click" que
  // si une feature est effectivement peinte sous le curseur : un clic "manqué"
  // ne produit aucun effet, donc retenter le même clic est idempotent.
  // REV-291 a : le signal observable est l'effet du clic (requête filtrée),
  // attendu jusqu'à une ÉCHÉANCE en temps (et non 10 tentatives de 1 s, qui
  // s'épuisaient sous charge machine) ; deux frames avant chaque tentative
  // laissent finir le paint en cours.
  const deadline = Date.now() + 30_000;
  let filtered = false;
  while (!filtered && Date.now() < deadline) {
    const attemptReq = page
      .waitForRequest(
        (r) => r.url().includes("/collections/zones/items") && r.url().includes("id=1"),
        { timeout: 1500 },
      )
      .then(() => true)
      .catch(() => false);
    await page.evaluate(
      () => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))),
    );
    await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
    filtered = await attemptReq;
  }
  if (!filtered)
    throw new Error("clicking the map canvas never triggered the pk cross-filter request");
  await expect(page.getByRole("cell", { name: "Nord" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "Sud" })).toBeHidden();
});

// -------------------------------------------------------------------------
// Scénario 25 (SP-14h) — non-régression : sans encodings configurés, le
// widget Carte se comporte exactement comme avant (aucune requête statistics
// de domaine n'est émise).
// -------------------------------------------------------------------------
test("a map with no encodings configured issues no domain query (SP-14h)", async ({ page }) => {
  await mockCore(page);
  let aggregateCalls = 0;
  await page.route("https://core.test/**/collections/parcelles/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "parcelles",
      pk: "id",
      geometry: { column: "geom", type: "Polygon", srid: 4326 },
      fields: [{ name: "region", type: "string" }],
    });
  });
  await page.route("https://core.test/**/collections/parcelles/items*", async (route) => {
    await fulfillGeoJson(route, "/v1/collections/{collection_id}/items", {
      type: "FeatureCollection",
      features: [
        {
          id: 1,
          geometry: {
            type: "Polygon",
            coordinates: [
              [
                [2, 46],
                [3, 46],
                [3, 47],
                [2, 47],
                [2, 46],
              ],
            ],
          },
          properties: { region: "Nord" },
        },
      ],
    });
  });
  await page.route("https://core.test/**/collections/parcelles/aggregate", async (route) => {
    aggregateCalls++;
    await fulfillTyped(route, "/v1/collections/{collection_id}/aggregate", "post", {
      pending: false,
      categoryKey: "region",
      rows: [],
    });
  });
  // AUD-137 : sans ce mock, le jeu de données promu répondait 404 ; sous charge les retries de
  // React Query s'épuisaient avant l'assertion et la carte cédait la place à « Erreur de données ».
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
            collectionId: "parcelles",
            columns: {},
            timeField: null,
            reactsToExtent: false,
          },
        },
      }),
    );
  });

  await createApp(page, "Carte sans symbologie");
  await addFeaturesSource(page, "parcelles");
  await promoteLastSource(page, 1);

  await page.getByRole("button", { name: "Carte" }).click();
  await page.getByLabel("Source de données").selectOption({ index: 1 });
  await saveApp(page);

  const itemsReq = page.waitForRequest((r) => r.url().includes("/collections/parcelles/items"));
  await page.goto("/apps/9");
  await itemsReq;
  await expect(page.locator("canvas.maplibregl-canvas")).toBeVisible();
  expect(aggregateCalls).toBe(0);
});

// -------------------------------------------------------------------------
// Scénario 15 (SP-14n) — cross-filter inter-datasets : un lien spatial/bbox
// déclaré sur le dataset "Communes" vers "Incidents" fait qu'un clic sur une
// commune (Table) filtre l'indicateur (statistics) du dataset "Incidents"
// par le bbox de sa géométrie — sans lien direct entre les deux sources.
//
// Note d'implémentation (écart avec la transcription littérale du plan) :
// « Promouvoir en jeu de données partagé » (AppBuilderPage.promoteSource) crée
// TOUJOURS un nouvel item dataset (POST /configs) — il ne réutilise jamais un
// dataset existant pour la même collection. Pré-créer "Incidents"/"Communes"
// via le dialogue « Nouveau » AVANT de construire l'app (comme le plan
// l'écrivait littéralement) produit donc deux datasets orphelins : l'app
// finit par référencer deux AUTRES datasets (créés par la promotion), sans
// aucun rapport avec ceux sur lesquels le lien a été déclaré — le lien ne se
// résout jamais. On construit donc l'app d'abord (la promotion crée
// dataset-1 pour "communes" et dataset-2 pour "incidents-pts", dans cet
// ordre), on l'enregistre, puis on déclare le lien spatial/bbox sur
// dataset-1 (Communes, l'origine du clic) vers dataset-2 (Incidents, la
// cible) via `/datasets/dataset-1/edit` — même UI (`DatasetEditPage` +
// `CrossFilterLinkEditor`, Task 9), juste dans le bon ordre pour que le lien
// porte sur les datasets réellement utilisés par l'app.
// -------------------------------------------------------------------------
test("a spatial cross-filter link propagates a bbox from one dataset's Table click to another dataset's KPI", async ({
  page,
}) => {
  await mockCore(page);

  let nextDatasetId = 0;
  const savedDatasets = new Map<string, NonNullable<ConfigInput["dataset"]>>();
  function titleFor(itemId: string): string {
    const collectionId = savedDatasets.get(itemId)?.collectionId;
    return collectionId === "incidents-pts" ? "Incidents partagés" : "Communes partagées";
  }
  await page.route("https://core.test/**/configs", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    const body = await route.request().postDataJSON();
    if (body.config?.kind !== "dataset") return route.fallback();
    nextDatasetId += 1;
    const itemId = `dataset-${nextDatasetId}`;
    savedDatasets.set(itemId, body.config.dataset);
    await fulfillTyped(
      route,
      "/v1/configs",
      "post",
      configRead({ id: `cfg-${itemId}`, kind: "dataset", itemId, config: body.config }),
      201,
    );
  });
  await page.route("https://core.test/**/configs/by-item/dataset-*", async (route) => {
    const itemId = new URL(route.request().url()).pathname.split("/").pop()!;
    if (route.request().method() === "PUT") {
      savedDatasets.set(itemId, (await route.request().postDataJSON()).dataset);
      await fulfillTyped(
        route,
        "/v1/configs/by-item/{item_id}",
        "put",
        configRead({
          id: `cfg-${itemId}`,
          itemId,
          kind: "dataset",
          config: { kind: "dataset", dataset: savedDatasets.get(itemId) },
        }),
      );
      return;
    }
    await fulfillTyped(
      route,
      "/v1/configs/by-item/{item_id}",
      "get",
      configRead({
        id: `cfg-${itemId}`,
        itemId,
        kind: "dataset",
        config: { kind: "dataset", dataset: savedDatasets.get(itemId) },
      }),
    );
  });
  await page.route("https://core.test/**/items*", async (route) => {
    const url = new URL(route.request().url());
    if (url.searchParams.get("type") !== "dataset") return route.fallback();
    const items = [...savedDatasets.keys()].map((id) =>
      itemRead({
        pk: id,
        resourceType: "dataset",
        title: titleFor(id),
        abstract: "",
        owner: "mockuser",
        thumbnailUrl: null,
        date: "2026-01-01",
        configId: `cfg-${id}`,
        isPublished: false,
      }),
    );
    await fulfillTyped(route, "/v1/items", "get", {
      items,
      total: items.length,
      page: 1,
      pageSize: 100,
    });
  });
  await page.route("https://core.test/v1/items/dataset-*", async (route) => {
    const id = route.request().url().split("/").pop()!;
    await fulfillTyped(
      route,
      "/v1/items/{item_id}",
      "get",
      itemRead({
        pk: id,
        resourceType: "dataset",
        title: titleFor(id),
        abstract: "",
        owner: "mockuser",
        thumbnailUrl: null,
        date: "2026-01-01",
        configId: `cfg-${id}`,
        isPublished: false,
        keywords: [],
        permissions: { publish: false, read: true, write: true, delete: true, share: true },
      }),
    );
  });

  await page.route("https://core.test/**/collections/incidents-pts/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "incidents-pts",
      pk: "id",
      geometry: { column: "geom", type: "Point", srid: 4326 },
      fields: [{ name: "titre", type: "string" }],
    });
  });
  await page.route("https://core.test/**/collections/communes/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "communes",
      pk: "id",
      geometry: { column: "geom", type: "Polygon", srid: 4326 },
      fields: [{ name: "nom", type: "string" }],
    });
  });
  await page.route("https://core.test/**/collections/communes/items*", async (route) => {
    await fulfillGeoJson(route, "/v1/collections/{collection_id}/items", {
      type: "FeatureCollection",
      features: [
        {
          id: 1,
          properties: { nom: "Brive" },
          geometry: {
            type: "Polygon",
            coordinates: [
              [
                [1.0, 45.0],
                [2.0, 45.0],
                [2.0, 46.0],
                [1.0, 46.0],
                [1.0, 45.0],
              ],
            ],
          },
        },
      ],
    });
  });
  // L'indicateur (statistics) sur "incidents-pts" : 5 sans filtre, 2 dès que
  // le bbox posé par le lien correspond à l'emprise de Brive.
  await page.route("https://core.test/**/collections/incidents-pts/aggregate", async (route) => {
    const body = await route.request().postDataJSON();
    const count = body.bbox ? 2 : 5;
    await fulfillTyped(route, "/v1/collections/{collection_id}/aggregate", "post", {
      pending: false,
      categoryKey: "group",
      rows: [{ group: "Total", value: count }],
    });
  });

  // 1. App : Table sur "Communes" (source 1, promue en dataset-1), Indicateur
  //    (statistics) sur "Incidents" (source 2, promue en dataset-2).
  await createApp(page, "Cross-filter inter-datasets");
  await addFeaturesSource(page, "communes");
  await promoteLastSource(page, 1);
  await addFeaturesSource(page, "incidents-pts");
  await promoteLastSource(page, 2);
  await page
    .getByLabel(/Type de la source/)
    .last()
    .selectOption("statistics");

  await page.getByRole("button", { name: "Table", exact: true }).click();
  await page.getByLabel("Source de données").selectOption({ index: 1 });
  await page.getByRole("button", { name: "Indicateur", exact: true }).click();
  await page.getByLabel("Source de données").selectOption({ index: 2 });
  // L'indicateur affiche `records.length` par défaut (agrégation "Nombre",
  // qui compte les lignes de résultat — toujours 1 ici, une seule ligne
  // "Total") : il faut sommer la colonne `value` que le mock d'agrégat
  // renvoie pour observer réellement 5 puis 2.
  await page.getByLabel(/^Agrégation(?! \(source)/).selectOption("sum");
  await page.getByLabel(/^Champ agrégé \(pour la somme\)/).fill("value");

  await page.getByLabel("Interactions automatiques (cross-filter)").check();
  await saveApp(page);

  // 2. Déclarer, sur le dataset "Communes" (dataset-1, l'origine du clic
  //    Table), un lien spatial/bbox vers "Incidents" (dataset-2, la cible).
  await page.goto("/datasets/dataset-1/edit");
  await page.getByRole("button", { name: "Ajouter un lien" }).click();
  await page.getByLabel("Jeu de données cible").selectOption("dataset-2");
  await page.getByLabel("Mode du lien").selectOption("spatial");
  await expect(page.getByLabel("Précision spatiale du lien")).toHaveValue("bbox");
  await page.getByRole("button", { name: "Enregistrer les colonnes" }).click();
  await expect
    .poll(() => savedDatasets.get("dataset-1"))
    .toMatchObject({
      crossFilterLinks: [{ targetDatasetId: "dataset-2", mode: "spatial", precision: "bbox" }],
    });

  // 3. Runtime : la KPI montre 5 (non filtrée) ; cliquer la ligne "Brive" de
  //    la Table communes filtre la KPI incidents à 2 via bbox propagé.
  await page.goto("/apps/9");
  await expect(page.getByText("5")).toBeVisible();

  const filteredReq = page.waitForRequest(
    (r) =>
      r.method() === "POST" &&
      r.url().includes("/collections/incidents-pts/aggregate") &&
      (r.postData() ?? "").includes("bbox"),
  );
  await page.getByRole("cell", { name: "Brive" }).click();
  await filteredReq;
  // exact: true — une fois le cross-filter actif, l'indicateur analytics
  // context affiche aussi "→ dataset-2" (chip de propagation), un match
  // substring ambigu avec la valeur "2" de la KPI.
  await expect(page.getByText("2", { exact: true })).toBeVisible();
});

// -------------------------------------------------------------------------
// REV-104 — lecteur temporel : Lecture pousse une fenêtre glissante dans le
// contexte global ; la table liée au dataset timeField refetch à chaque pas.
// -------------------------------------------------------------------------
test("a time player steps a sliding window through a timeField-bound dataset", async ({ page }) => {
  await mockCore(page);
  let savedDataset: ConfigInput["dataset"];
  await page.route("https://core.test/**/collections", async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    await fulfillTyped(route, "/v1/collections", "get", {
      collections: [
        mockCollection({
          id: "events",
          title: "Événements",
          tableName: "events",
          isPublic: true,
          geometryType: null,
          srid: null,
          permissions: { read: true, write: true, delete: false, share: false },
          featureCount: 2,
        }),
      ],
    });
  });
  await page.route("https://core.test/**/collections/events/schema", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "events",
      pk: "id",
      geometry: null,
      fields: [
        { name: "nom", type: "string" },
        { name: "date", type: "string" },
      ],
    });
  });
  await page.route("https://core.test/**/collections/events/items*", async (route) => {
    const url = new URL(route.request().url());
    const gte = url.searchParams.get("date__gte");
    const lte = url.searchParams.get("date__lte");
    const all = [
      { id: 1, properties: { nom: "Ancien", date: "2020-05-01" } },
      { id: 2, properties: { nom: "Récent", date: "2026-06-01" } },
    ];
    const features =
      gte && lte ? all.filter((f) => f.properties.date >= gte && f.properties.date <= lte) : all;
    await fulfillGeoJson(route, "/v1/collections/{collection_id}/items", {
      type: "FeatureCollection",
      features,
    });
  });
  await page.route("https://core.test/**/configs/by-item/dataset-1", async (route) => {
    if (route.request().method() === "PUT") {
      savedDataset = (await route.request().postDataJSON()).dataset;
      await fulfillTyped(
        route,
        "/v1/configs/by-item/{item_id}",
        "put",
        configRead({
          id: "cfg-dataset",
          itemId: "dataset-1",
          kind: "dataset",
          config: { kind: "dataset", dataset: savedDataset },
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
            reactsToExtent: false,
            source: "collection",
            collectionId: "events",
            columns: {},
            ...savedDataset,
          },
        },
      }),
    );
  });
  await mockItemDetail(page, "dataset-1", {
    title: "Événements partagés",
    configId: "cfg-dataset",
  });

  // Montage : dataset timeField "date", puis app Lecteur temporel + table.
  await page.goto("/");
  await page.getByRole("button", { name: "Nouveau" }).click();
  const dialog = page.getByRole("dialog", { name: "Nouvel élément" });
  await dialog.getByLabel("Type").selectOption("dataset");
  await dialog.getByLabel("Collection source").selectOption("events");
  await dialog.getByLabel("Titre").fill("Événements partagés");
  await dialog.getByRole("button", { name: "Créer" }).click();
  await expect(page).toHaveURL(/\/datasets\/dataset-1\/edit$/);
  await page.getByLabel("Colonne temporelle").selectOption("date");
  await page.getByRole("button", { name: "Enregistrer les colonnes" }).click();

  await createApp(page, "Lecteur temporel");
  await addFeaturesSource(page, "events");
  await promoteLastSource(page, 1);

  await page.getByRole("button", { name: "Lecteur temporel" }).click();
  await page.getByLabel("Début de l'animation").fill("2026-06-01");
  await page.getByLabel("Fin de l'animation").fill("2026-06-30");
  await page.getByLabel("Intervalle (ms)").fill("3000");
  await page.getByRole("button", { name: "Table", exact: true }).click();
  await page.getByLabel("Source de données").selectOption({ index: 1 });
  await page.getByLabel("Interactions automatiques (cross-filter)").check();
  await saveApp(page);

  await page.goto("/apps/9");
  await expect(page.getByRole("cell", { name: "Ancien" })).toBeVisible();

  // 1re fenêtre (fenêtre de 7 jours par défaut) : 2026-06-01..2026-06-07.
  const first = page.waitForRequest(
    (r) =>
      r.url().includes("/collections/events/items") &&
      r.url().includes("date__gte=2026-06-01") &&
      r.url().includes("date__lte=2026-06-07"),
  );
  await page.getByRole("button", { name: "Lecture" }).click();
  await first;
  await expect(page.getByRole("cell", { name: "Récent" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "Ancien" })).toBeHidden();

  // 2e pas (+1 jour) : 2026-06-02..2026-06-08, "Récent" sort de la fenêtre.
  await page.waitForRequest(
    (r) =>
      r.url().includes("/collections/events/items") &&
      r.url().includes("date__gte=2026-06-02") &&
      r.url().includes("date__lte=2026-06-08"),
  );
  await expect(page.getByRole("cell", { name: "Récent" })).toBeHidden();
  await page.getByRole("button", { name: "Pause" }).click();
});
