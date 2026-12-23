// SPDX-License-Identifier: Apache-2.0
// REV-541 : import d'un projet QGIS depuis le panneau des couches de l'éditeur de carte.
import { test, expect } from "@playwright/test";
import { mockCore } from "./mocks";
import { fulfillTyped } from "./typedRoute";

test("un projet QGIS ajoute ses couches transportables et liste les ignorées", async ({ page }) => {
  await mockCore(page);
  await page.route("https://core.test/v1/instance", async (route) => {
    await route.fulfill({ json: { readOnly: false, externalBasemapsEnabled: true } });
  });
  let sent: unknown = null;
  await page.route("https://core.test/v1/styles/qgs/import", async (route) => {
    sent = route.request().postDataJSON();
    await fulfillTyped(route, "/v1/styles/qgs/import", "post", {
      layers: [
        {
          id: "q1",
          title: "Fond OSM du projet",
          visible: true,
          kind: "raster",
          tilesUrl: "https://tile.example.org/{z}/{x}/{y}.png",
          opacity: 1,
        },
      ],
      skipped: [{ title: "Parcelles", provider: "ogr", reason: "local_source" }],
    });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Nouveau" }).click();
  const dialog = page.getByRole("dialog", { name: "Nouvel élément" });
  await dialog.getByLabel("Type").selectOption("map");
  await dialog.getByLabel("Titre").fill("Ma carte");
  await dialog.getByRole("button", { name: "Créer" }).click();
  await expect(page).toHaveURL(/\/maps\/77$/);

  await page.getByLabel("Importer un projet QGIS (.qgs, .qgz)").setInputFiles({
    name: "demo.qgs",
    mimeType: "application/xml",
    buffer: Buffer.from("<qgis/>"),
  });

  await expect(page.getByText("1 couche(s) importée(s), 1 ignorée(s).")).toBeVisible();
  await expect(page.getByText(/Parcelles : source locale au poste/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Masquer Fond OSM du projet" })).toBeVisible();
  expect(sent).toEqual({ data: Buffer.from("<qgis/>").toString("base64") });
});
