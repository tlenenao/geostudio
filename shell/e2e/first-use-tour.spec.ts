// SPDX-License-Identifier: Apache-2.0
// F05 (V11) : la visite guidée part du panneau « Démarrer » du catalogue vide et mène à la galerie.
import { expect, test } from "@playwright/test";
import { CREATOR_ME, mockCore, mockMe, mockWowStarter } from "./mocks";

test("visite guidée : du catalogue vide à la galerie de gabarits", async ({ page }) => {
  await mockCore(page);
  await mockWowStarter(page);
  await mockMe(page, CREATOR_ME);

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Démarrer" })).toBeVisible();
  await page.getByRole("button", { name: "Visite guidée" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("Étape 1 sur 4");
  for (let i = 0; i < 3; i++) await dialog.getByRole("button", { name: "Suivant" }).click();
  await expect(dialog).toContainText("Étape 4 sur 4");
  await dialog.getByRole("button", { name: "Parcourir les gabarits" }).click();

  await expect(page).toHaveURL(/\/create$/);
  await expect(dialog).toBeHidden();
  await expect(page.getByRole("heading", { level: 2, name: "Modèles d'App" })).toBeVisible();
});
