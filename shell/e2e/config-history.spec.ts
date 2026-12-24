// SPDX-License-Identifier: Apache-2.0
import { test, expect } from "@playwright/test";
import { mockCore } from "./mocks";

test("restaurer une version antérieure depuis le builder d'app", async ({ page }) => {
  await mockCore(page);
  await page.goto("/apps/1/edit");

  await expect(page.getByText("Historique")).toBeVisible();
  await expect(page.getByText(/Version 2/)).toBeVisible();

  // SP-B2 (Vague B, commit 78f9b4a8) a remplacé le window.confirm() natif de
  // ConfigHistoryPanel par un ConfirmDialog du kit : le premier clic ouvre la
  // boîte de dialogue (accessible), le second confirme réellement la
  // restauration.
  await page.getByRole("button", { name: "Restaurer" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Restaurer" }).click();

  // La config rechargée après rollback est celle de la version 1 : son
  // widget porte un titre différent de celui de la version courante.
  await expect(page.getByText("Titre version 1")).toBeVisible();
  // L'undo est vidé : la restauration n'est pas annulable localement.
  await expect(page.getByRole("button", { name: "Annuler" })).toBeDisabled();
});

test("F04 : comparer une version antérieure à la courante, sans la restaurer", async ({ page }) => {
  await mockCore(page);
  await page.goto("/apps/1/edit");

  await page.getByRole("button", { name: "Comparer" }).click();

  const diff = page.getByRole("region", { name: /Version 1 → version courante \(2\)/ });
  await expect(diff).toContainText("layout.items[0].props.text");
  await expect(diff).toContainText('"Titre version 1"');
  await expect(diff).toContainText('"Titre version 2"');

  await diff.getByRole("button", { name: "Fermer la comparaison" }).click();
  await expect(diff).toBeHidden();
});
