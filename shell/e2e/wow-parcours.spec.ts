// SPDX-License-Identifier: Apache-2.0
// V11 : premier écran → carte d'exemple → tableau de bord dérivé → partage propagé → lecture
// sur mobile par un second compte. Budget : 15 clics côté créateur (compteur honnête : chaque
// `click()` du créateur passe par `step`, aucune navigation par URL ne remplace un clic).
import { devices, expect, test, type Locator } from "@playwright/test";
import { CREATOR_ME, mockCore, mockMe, mockWowStarter, READER_ME } from "./mocks";

const BUDGET = 15;

test("parcours wow : app partagée lue sur mobile en 15 clics au plus", async ({
  page,
  browser,
}) => {
  let clicks = 0;
  const step = async (locator: Locator) => {
    clicks += 1;
    await locator.click();
  };
  const shared = { value: false };
  await mockCore(page);
  await mockWowStarter(page, { shared });
  await mockMe(page, CREATOR_ME);

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Démarrer" })).toBeVisible();
  await step(page.getByRole("link", { name: "Créer", exact: true }).first());
  await step(page.getByRole("button", { name: "Charger" }));
  await expect(page).toHaveURL(/\/maps\/map-chantiers$/);

  await step(
    page.getByRole("button", { name: "Créer un tableau de bord à partir de cette carte" }),
  );
  await expect(page).toHaveURL(/\/apps\/dash-wow\/edit$/);

  // Retour au catalogue puis partage depuis la ligne du tableau de bord.
  await step(page.getByRole("link", { name: "Accueil" }).first());
  await expect(page.getByRole("heading", { name: "Chantiers — tableau de bord" })).toBeVisible();
  await step(page.getByRole("button", { name: /^Actions/ }).first());
  await step(page.getByRole("menuitem", { name: "Partager" }));
  await step(page.getByRole("checkbox", { name: /Équipe terrain/ }));
  await expect(
    page.getByRole("checkbox", { name: "Partager aussi les cartes et données utilisées" }),
  ).toBeChecked();
  await step(page.getByRole("button", { name: "Enregistrer" }));
  await expect.poll(() => shared.value).toBe(true);
  console.log(`wow-parcours : ${clicks} clics`);
  expect(clicks).toBeLessThanOrEqual(BUDGET);

  // Second compte (Lecteur), sur mobile.
  const reader = await browser.newContext({ ...devices["Pixel 7"], locale: "fr-FR" });
  try {
    const rp = await reader.newPage();
    await mockCore(rp);
    await mockWowStarter(rp);
    await mockMe(rp, READER_ME);
    await rp.goto("/apps/dash-wow");
    await expect(
      rp.getByRole("heading", { level: 1, name: "Chantiers — tableau de bord" }),
    ).toBeVisible();
    await expect(rp.getByRole("button", { name: "Retour" })).toBeVisible();
    await expect(rp.getByText("Chantiers en cours")).toBeVisible();
  } finally {
    await reader.close();
  }
});
