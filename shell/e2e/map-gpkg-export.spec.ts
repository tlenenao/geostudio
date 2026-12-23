// SPDX-License-Identifier: Apache-2.0
import { expect, test } from "@playwright/test";
import { mockCore } from "./mocks";

// E07 : l'éditeur de carte télécharge la carte enregistrée en GeoPackage multi-couches.
test("map editor downloads the saved map as a GeoPackage", async ({ page }) => {
  await mockCore(page);
  let calls = 0;
  await page.route("https://core.test/**/maps/77/export/gpkg", (route) => {
    calls += 1;
    return route.fulfill({
      status: 200,
      contentType: "application/geopackage+sqlite3",
      headers: {
        "Content-Disposition": 'attachment; filename="carte.gpkg"',
        "Access-Control-Expose-Headers": "Content-Disposition",
      },
      body: "SQLite format 3\u0000",
    });
  });

  await page.goto("/");
  await page.getByRole("button", { name: "Nouveau" }).click();
  const dialog = page.getByRole("dialog", { name: "Nouvel élément" });
  await dialog.getByLabel("Type").selectOption("map");
  await dialog.getByLabel("Titre").fill("Carte export");
  await dialog.getByRole("button", { name: "Créer" }).click();
  await expect(page).toHaveURL(/\/maps\/77$/);

  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Exporter en GeoPackage" }).click();
  expect((await download).suggestedFilename()).toBe("carte.gpkg");
  expect(calls).toBe(1);
});
