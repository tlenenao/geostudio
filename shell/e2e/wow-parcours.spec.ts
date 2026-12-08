// SPDX-License-Identifier: Apache-2.0
// V11 : premier écran → carte d'exemple → tableau de bord dérivé → partage (+ suggestion) → lecture
// sur mobile par un second compte. Budget : 15 clics côté créateur (compteur honnête : chaque
// `click()` du créateur passe par `step`, aucune navigation par URL ne remplace un clic).
import { devices, expect, test, type Browser, type Locator, type Page } from "@playwright/test";
import { CREATOR_ME, mockCore, mockMe, mockWowStarter, READER_ME } from "./mocks";

const BUDGET = 15;

/** Partage depuis le catalogue puis lecture mobile : commun aux deux chemins du parcours. */
async function shareThenReadOnMobile(
  page: Page,
  browser: Browser,
  step: (l: Locator) => Promise<void>,
  clicks: () => number,
) {
  const shared = { value: false };
  const fixed = { count: 0 };
  await mockWowStarter(page, { shared, fixed });
  await step(page.getByRole("link", { name: "Accueil" }).first());
  await expect(page.getByRole("heading", { name: "Chantiers — tableau de bord" })).toBeVisible();
  await step(page.getByRole("button", { name: /^Actions/ }).first());
  await step(page.getByRole("menuitem", { name: "Partager" }));
  await step(page.getByRole("checkbox", { name: /Équipe terrain/ }));
  await step(page.getByRole("button", { name: "Enregistrer" }));
  await expect.poll(() => shared.value).toBe(true);
  // DEPS : la carte illisible par le groupe est proposée (cochée), appliquée en un clic.
  await expect(page.getByRole("checkbox", { name: /Partager « Chantiers »/ })).toBeChecked();
  await step(page.getByRole("button", { name: "Appliquer (1)" }));
  await expect.poll(() => fixed.count).toBe(1);
  console.log(`wow-parcours : ${clicks()} clics`);
  expect(clicks()).toBeLessThanOrEqual(BUDGET);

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
}

function counter() {
  let clicks = 0;
  return {
    clicks: () => clicks,
    step: async (locator: Locator) => {
      clicks += 1;
      await locator.click();
    },
  };
}

test("parcours wow : app partagée lue sur mobile en 15 clics au plus", async ({
  page,
  browser,
}) => {
  const { step, clicks } = counter();
  await mockCore(page);
  await mockWowStarter(page);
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
  await shareThenReadOnMobile(page, browser, step, clicks);
});

test("parcours wow par gabarit : app partagée lue sur mobile en 15 clics au plus", async ({
  page,
  browser,
}) => {
  const { step, clicks } = counter();
  await mockCore(page);
  await mockWowStarter(page);
  await mockMe(page, CREATOR_ME);

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Démarrer" })).toBeVisible();
  await step(page.getByRole("link", { name: "Créer", exact: true }).first());
  await step(page.getByRole("button", { name: /— avec des données d'exemple/i }).first());
  await expect(page).toHaveURL(/\/apps\/dash-wow\/edit$/);
  await shareThenReadOnMobile(page, browser, step, clicks);
});
