// SPDX-License-Identifier: Apache-2.0
// Look propre à chaque app publiée : choisi par l'auteur dans les réglages de l'app, posé sur la
// seule toile (aperçu fidèle en édition, puis à l'exécution) ; l'interface autour garde le look
// de l'utilisateur.
import { test, expect } from "@playwright/test";
import { mockCore } from "./mocks";

test("look d'app : choisi dans le builder, appliqué à la toile publiée, l'interface garde celui de l'utilisateur", async ({
  page,
}) => {
  await page.addInitScript(() => localStorage.setItem("gs-look", "nordique"));
  await mockCore(page);
  await page.goto("/");
  const html = page.locator("html");
  await expect(html).toHaveAttribute("data-look", "nordique");

  await page.getByRole("button", { name: "Nouveau" }).click();
  await page.getByRole("dialog", { name: "Nouvel élément" }).getByLabel("Type").selectOption("app");
  await page.getByLabel("Titre", { exact: true }).fill("App au look Terroir");
  await page.getByRole("button", { name: "Créer" }).click();
  await expect(page).toHaveURL(/\/apps\/9\/edit$/);
  await page.getByRole("button", { name: "Bouton" }).click();

  await page.getByLabel(/Look de l'app/).selectOption("terroir");
  const canvas = page.locator("[data-gs-app-canvas]");
  await expect(canvas).toHaveAttribute("data-look", "terroir"); // aperçu fidèle en édition
  await expect(html).toHaveAttribute("data-look", "nordique");
  // Sous un look, palette et police viennent du look : les champs du thème d'auteur disparaissent.
  await expect(page.getByLabel("Couleur primaire", { exact: true })).toHaveCount(0);

  await page.getByRole("button", { name: "Enregistrer" }).click();
  await page.goto("/apps/9");
  await expect(page.getByRole("button", { name: "Bouton" })).toBeVisible();
  await expect(canvas).toHaveAttribute("data-look", "terroir");
  await expect(html).toHaveAttribute("data-look", "nordique");
  await expect(canvas).toHaveCSS("font-family", /Nunito Sans/);
  await expect(page.locator("body")).toHaveCSS("font-family", /Outfit/);
});
