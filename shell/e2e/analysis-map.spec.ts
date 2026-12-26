// SPDX-License-Identifier: Apache-2.0
// Analyse spatiale liée à la carte : sélection → aperçu automatique → résultat sur la carte, et
// source de données « Analyse » qui suit un filtre. Le visiteur anonyme est couvert par
// `DataAnalysis.test.tsx` et `mapWidget.result.test.tsx` : l'authentification simulée des E2E
// fournit toujours un jeton.
import { test, expect, type Page } from "@playwright/test";
import { configRead, mockCore, mockItemDetail, type ConfigInput } from "./mocks";
import { fulfillGeoJson, fulfillTyped } from "./typedRoute";

type Posted = { tool: string; params: unknown; filters?: Record<string, string>; output: string };

type City = { id: string | number; nom: string; at: number[] };
const CITIES: City[] = [
  { id: 1, nom: "Brive", at: [1.53, 45.16] },
  { id: 2, nom: "Tulle", at: [1.77, 45.27] },
  { id: 3, nom: "Ussel", at: [2.31, 45.55] },
];
const square = ([x, y]: number[], r: number) => ({
  type: "Polygon" as const,
  coordinates: [
    [
      [x - r, y - r],
      [x + r, y - r],
      [x + r, y + r],
      [x - r, y + r],
      [x - r, y - r],
    ],
  ],
});
const tool = (name: string, label: string, properties: object, required: string[]) => ({
  name,
  label,
  help: "",
  needsOtherCollection: false,
  paramsSchema: { properties, required },
});

/** App 42 avec cette config, trois villes, et un cœur qui analyse ce qu'on lui envoie. */
async function openApp(
  page: Page,
  config: Partial<ConfigInput>,
  cities = CITIES,
): Promise<Posted[]> {
  const posted: Posted[] = [];
  await mockCore(page);
  await mockItemDetail(page, "42", { resourceType: "app", title: "Analyse" });
  await page.route("https://core.test/v1/configs/by-item/42*", (route) =>
    fulfillTyped(
      route,
      "/v1/configs/by-item/{item_id}",
      "get",
      configRead({
        id: "cfg-42",
        itemId: "42",
        kind: "app",
        version: 1,
        config: { version: 1, kind: "app", theme: {}, messages: [], ...config } as ConfigInput,
      }),
    ),
  );
  await page.route("https://core.test/v1/analysis/tools", (route) =>
    fulfillTyped(route, "/v1/analysis/tools", "get", {
      tools: [
        tool("buffer", "Tampon", { distance: { type: "number", title: "Distance" } }, ["distance"]),
        tool("isochrone", "Isochrones", { minutes: { type: "array", title: "Durées" } }, [
          "minutes",
        ]),
      ],
    }),
  );
  await page.route("https://core.test/v1/collections?*", (route) =>
    fulfillTyped(route, "/v1/collections", "get", {
      collections: [{ id: "gares", title: "Gares" }],
    }),
  );
  await page.route("https://core.test/v1/collections/gares/schema", (route) =>
    fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "gares",
      pk: "id",
      geometry: { column: "geom", type: "Point", srid: 4326 },
      fields: [{ name: "nom", type: "string" }],
    }),
  );
  await page.route("https://core.test/v1/collections/gares/items*", (route) => {
    const nom = new URL(route.request().url()).searchParams.get("nom");
    return fulfillGeoJson(route, "/v1/collections/{collection_id}/items", {
      type: "FeatureCollection",
      features: cities
        .filter((c) => !nom || c.nom === nom)
        .map((c) => ({
          type: "Feature",
          id: c.id,
          geometry: { type: "Point", coordinates: c.at },
          properties: { nom: c.nom },
        })),
    });
  });
  await page.route("https://core.test/v1/collections/gares/analysis", (route) => {
    const body = route.request().postDataJSON() as Posted;
    posted.push(body);
    const ids = body.filters?.id__in?.split(",");
    const input = cities.filter(
      (c) =>
        (!ids || ids.includes(String(c.id))) && (!body.filters?.nom || c.nom === body.filters.nom),
    );
    const bands = body.tool === "isochrone" ? [5, 10, 15] : [5];
    return fulfillTyped(route, "/v1/collections/{collection_id}/analysis", "post", {
      tool: body.tool,
      output: "ephemeral",
      srid: 4326,
      truncated: false,
      featureCollection: {
        type: "FeatureCollection",
        features: input.flatMap((c) =>
          bands.map((m) => ({
            type: "Feature",
            geometry: square(c.at, m / 100),
            properties: { nom: c.nom, contour_minutes: m },
          })),
        ),
      },
    });
  });
  await page.goto("/apps/42");
  await expect(page.locator("canvas.maplibregl-canvas").first()).toBeVisible();
  return posted;
}

const source = {
  id: "s1",
  type: "features" as const,
  service: "core" as const,
  layer: "gares",
  query: {},
};
const MAP_AND_PANEL: Partial<ConfigInput> = {
  dataSources: [source],
  layout: {
    type: "grid",
    items: [
      { id: "carte", widget: "map", x: 0, y: 0, w: 8, h: 8, props: { dataSourceId: "s1" } },
      { id: "panneau", widget: "analysis", x: 8, y: 0, w: 4, h: 8, props: {} },
    ],
  },
  messages: [
    {
      id: "m1",
      from: "carte",
      event: "selectionChanged",
      to: "panneau",
      action: "setSelection",
    },
    { id: "m2", from: "panneau", event: "resultComputed", to: "carte", action: "showResult" },
    { id: "m3", from: "panneau", event: "resultCleared", to: "carte", action: "clearResult" },
  ],
};

test("deux entités choisies au clavier : le tampon s'affiche seul sur la carte", async ({
  page,
}) => {
  const posted = await openApp(page, MAP_AND_PANEL);

  // Entités lues sur la carte rendue : rouvrir la liste jusqu'à ce qu'elles soient peintes.
  await expect(async () => {
    await page.getByRole("button", { name: "Entités de la vue" }).click();
    await expect(page.getByRole("checkbox", { name: "Sélectionner Ussel" })).toBeVisible({
      timeout: 500,
    });
  }).toPass({ timeout: 20_000 });
  await page.getByRole("checkbox", { name: "Sélectionner Brive" }).press("Space");
  await page.getByRole("checkbox", { name: "Sélectionner Ussel" }).press("Space");
  await expect(page.getByText("Entités sélectionnées sur la carte : 2")).toBeVisible();

  await page.getByLabel("Outil d'analyse").selectOption("buffer");
  expect(posted).toEqual([]); // la distance manque encore
  await page.getByLabel(/Distance/).fill("500");

  await expect(page.getByText("2 entité(s) en résultat.")).toBeVisible();
  await expect(page.getByText("Résultat de l'analyse")).toBeVisible(); // légende de la carte
  expect(posted.at(-1)).toMatchObject({
    tool: "buffer",
    params: { distance: 500 },
    filters: { id__in: "1,3" },
    output: "ephemeral",
  });

  await page.getByRole("button", { name: "Effacer la sélection" }).click();
  await expect(page.getByText("Résultat de l'analyse")).toBeHidden();
});

test("clé primaire texte : la sélection porte les clés exactes, pas l'id altéré de MapLibre", async ({
  page,
}) => {
  const keys = ["01001", "2A004", "6f1c-ab"];
  const posted = await openApp(
    page,
    MAP_AND_PANEL,
    CITIES.map((c, i) => ({ ...c, id: keys[i] })),
  );
  await expect(async () => {
    await page.getByRole("button", { name: "Entités de la vue" }).click();
    await expect(page.getByRole("checkbox", { name: "Sélectionner Ussel" })).toBeVisible({
      timeout: 500,
    });
  }).toPass({ timeout: 20_000 });
  for (const nom of ["Brive", "Tulle", "Ussel"])
    await page.getByRole("checkbox", { name: `Sélectionner ${nom}` }).press("Space");
  await page.getByLabel("Outil d'analyse").selectOption("buffer");
  await page.getByLabel(/Distance/).fill("500");
  await expect(page.getByText("3 entité(s) en résultat.")).toBeVisible();
  expect(posted.at(-1)?.filters?.id__in.split(",").sort()).toEqual(keys);
});

test("rectangle puis isochrones : trois bandes légendées sur la carte", async ({ page }) => {
  const posted = await openApp(page, MAP_AND_PANEL);
  await page.getByLabel("Outil d'analyse").selectOption("isochrone");
  await page.getByLabel(/Durées/).fill("5, 10, 15");

  const box = (await page.locator("canvas.maplibregl-canvas").first().boundingBox())!;
  // Idempotent : un nouveau rectangle remplace la sélection.
  await expect(async () => {
    const button = page.getByRole("button", { name: "Sélectionner une zone" });
    if ((await button.getAttribute("aria-pressed")) !== "true") await button.click();
    await page.mouse.move(box.x + box.width - 5, box.y + box.height - 5);
    await page.mouse.down();
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
    await page.mouse.move(box.x + 2, box.y + 2);
    await page.mouse.up();
    await expect(page.getByText("Entités sélectionnées sur la carte : 3")).toBeVisible({
      timeout: 1000,
    });
  }).toPass({ timeout: 20_000 });

  for (const band of ["5 min", "10 min", "15 min"])
    await expect(page.getByText(band, { exact: true })).toBeVisible();
  expect(posted.at(-1)).toMatchObject({
    tool: "isochrone",
    params: { minutes: ["5", "10", "15"] },
  });
  expect(posted.at(-1)?.filters?.id__in.split(",").sort()).toEqual(["1", "2", "3"]);
});

test("une source « Analyse » suit le filtre de sa source d'entrée", async ({ page }) => {
  const posted = await openApp(page, {
    dataSources: [
      source,
      {
        id: "s2",
        type: "analysis",
        service: "core",
        layer: "",
        query: {},
        analysis: { inputSourceId: "s1", tool: "buffer", params: { distance: 500 } },
      },
    ],
    layout: {
      type: "grid",
      items: [
        { id: "carte", widget: "map", x: 0, y: 0, w: 8, h: 8, props: { dataSourceId: "s2" } },
        {
          id: "filtre",
          widget: "filter",
          x: 8,
          y: 0,
          w: 4,
          h: 1,
          props: { field: "nom", label: "Gare" },
        },
        // Le filtre vise le tableau des gares (source d'entrée), jamais l'analyse.
        {
          id: "gares",
          widget: "table",
          x: 8,
          y: 1,
          w: 4,
          h: 4,
          props: { dataSourceId: "s1", columns: ["nom"] },
        },
        {
          id: "zones",
          widget: "table",
          x: 8,
          y: 5,
          w: 4,
          h: 4,
          props: { dataSourceId: "s2", columns: ["nom", "contour_minutes"] },
        },
      ],
    },
    messages: [{ id: "m1", from: "filtre", event: "changed", to: "gares", action: "setFilter" }],
  });
  const zones = page.getByRole("table").filter({ hasText: "contour_minutes" });
  await expect(zones.getByRole("cell", { name: "Ussel" })).toBeVisible();
  // Liste des couches et légende de symbologie.
  await expect(page.getByText("Résultat de l'analyse")).toHaveCount(2);
  const before = posted.length;

  await page.getByLabel("Gare").pressSequentially("Tulle", { delay: 30 });
  await expect(zones.getByRole("cell", { name: "Ussel" })).toBeHidden();
  await expect(zones.getByRole("cell", { name: "Tulle" })).toBeVisible();
  expect(posted.at(-1)?.filters).toEqual({ nom: "Tulle" });
  expect(posted.length).toBe(before + 1); // une seule relance pour toute la saisie
});

test.describe("sur téléphone", () => {
  test.use({ viewport: { width: 390, height: 664 }, hasTouch: true });
  test("les outils de la carte laissent son centre au doigt", async ({ page }) => {
    await openApp(page, MAP_AND_PANEL);
    await expect(page.getByRole("button", { name: "Sélectionner une zone" })).toBeVisible();
    const box = (await page.locator("canvas.maplibregl-canvas").first().boundingBox())!;
    const atCenter = await page.evaluate(
      ([x, y]) => document.elementFromPoint(x, y)?.tagName,
      [box.x + box.width / 2, box.y + box.height / 2],
    );
    expect(atCenter).toBe("CANVAS");
  });
});
