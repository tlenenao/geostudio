// SPDX-License-Identifier: Apache-2.0
import { test, expect } from "@playwright/test";
import { mockCore, itemRead, configRead, type ConfigInput } from "./mocks";
import { E2E_BASEMAP_STYLE } from "./fixtures/mapStyle";
import { fulfillTyped } from "./typedRoute";

// C1 (revue finale v0.5-F) : une app publique dont le widget carte référence un
// item `map` (D13) doit afficher la carte au visiteur anonyme si — et seulement
// si — la carte elle-même est lisible en anonyme (publiée). Le mock dédié de
// GET /configs/by-item/{carte} imite le cœur pour un visiteur anonyme : il
// répond selon l'état de publication de la carte, jamais selon le jeton mock
// (le gestionnaire générique de mocks.ts répondrait pour n'importe quel id).
const MAP_CONFIG = configRead({
  id: "cfg-map-pub",
  itemId: "map-pub",
  kind: "map",
  version: 1,
  config: {
    kind: "map",
    map: {
      basemap: { style: E2E_BASEMAP_STYLE },
      view: { center: [2.35, 48.85], zoom: 5 },
      layers: [],
    },
  },
});

const APP_CONFIG: ConfigInput = {
  version: 1,
  kind: "app",
  theme: {},
  dataSources: [],
  messages: [],
  layout: {
    type: "grid",
    items: [
      { id: "w-pub", widget: "map", x: 0, y: 0, w: 6, h: 6, props: { mapItemId: "map-pub" } },
      { id: "w-priv", widget: "map", x: 6, y: 0, w: 6, h: 6, props: { mapItemId: "map-priv" } },
    ],
  },
};

test("app publique : carte référencée publiée affichée, carte privée refusée", async ({ page }) => {
  await mockCore(page);
  await page.route("https://core.test/v1/public/items/pub-app", (route) =>
    fulfillTyped(
      route,
      "/v1/public/items/{item_id}",
      "get",
      itemRead({
        pk: "pub-app",
        resourceType: "app",
        title: "App publique",
        abstract: "",
        owner: "mockuser",
        thumbnailUrl: null,
        date: "2026-01-01",
        configId: null,
        isPublished: true,
        keywords: [],
      }),
    ),
  );
  await page.route("https://core.test/v1/public/configs/by-item/pub-app", (route) =>
    fulfillTyped(
      route,
      "/v1/public/configs/by-item/{item_id}",
      "get",
      configRead({
        id: "cfg-app",
        itemId: "pub-app",
        kind: "app",
        version: 1,
        config: APP_CONFIG,
      }),
    ),
  );
  const mapReads: string[] = [];
  await page.route("https://core.test/v1/configs/by-item/map-*", (route) => {
    const id = new URL(route.request().url()).pathname.split("/").pop() ?? "";
    mapReads.push(id);
    if (id === "map-pub")
      return fulfillTyped(route, "/v1/configs/by-item/{item_id}", "get", MAP_CONFIG);
    return route.fulfill({ status: 404, json: { detail: "config not found" } });
  });

  await page.goto("/public/items/pub-app");

  await expect(page.locator("canvas.maplibregl-canvas")).toHaveCount(1);
  await expect(page.getByRole("alert").filter({ hasText: "Carte introuvable" })).toHaveCount(1);
  expect(mapReads.sort()).toEqual(expect.arrayContaining(["map-priv", "map-pub"]));
});
