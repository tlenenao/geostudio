// SPDX-License-Identifier: Apache-2.0
import { expect, test } from "@playwright/test";
import { mockCore, configRead } from "./mocks";
import { E2E_BASEMAP_STYLE } from "./fixtures/mapStyle";
import { fulfillTyped } from "./typedRoute";

// SHELL-01 : deck.gl vit dans le chunk `mapDeckOverlay`, chargé à la demande. Preuve en navigateur
// qu'une couche deck déclenche bien ce chargement et que l'overlay lit ses données.
test("une couche deck heatmap charge l'overlay deck et ses données", async ({ page }) => {
  await mockCore(page);
  await page.route("https://external.test/heat.json", (route) =>
    route.fulfill({ json: [{ position: [2.3, 46.6], weight: 1 }] }),
  );
  await page.route("https://core.test/v1/configs/by-item/77", (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    return fulfillTyped(
      route,
      "/v1/configs/by-item/{item_id}",
      "get",
      configRead({
        id: "cfg-1",
        itemId: "77",
        kind: "map",
        config: {
          kind: "map",
          map: {
            basemap: { style: E2E_BASEMAP_STYLE },
            view: { center: [2, 46], zoom: 5 },
            layers: [
              {
                id: "heat",
                title: "Chaleur",
                visible: true,
                kind: "deck",
                deckType: "heatmap",
                dataUrl: "https://external.test/heat.json",
              },
            ],
          },
        },
      }),
    );
  });

  const overlayChunk = page.waitForRequest(/mapDeckOverlay/);
  const data = page.waitForRequest("https://external.test/heat.json");
  await page.goto("/maps/77");
  await expect(page.locator("canvas.maplibregl-canvas")).toBeVisible();
  await overlayChunk;
  await data;
});
