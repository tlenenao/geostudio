// SPDX-License-Identifier: Apache-2.0
// V11 sur STACK RÉELLE (OIDC) : Créer → jeu d'exemple → tableau de bord dérivé → partage
// propagé à un groupe → lecture sur mobile par le Lecteur. Budget : 15 clics côté créateur.
// Écrit dans le couloir ux (v0.5-F), NON exécuté (pas de stack réelle) : rejeu dû (backlog).
import { devices, expect, test, type Locator } from "@playwright/test";
import { apiFor, go, meId, mkGroup, openAs, TAG, type Api } from "../j13/helpers";

test.setTimeout(180_000);

let creator: Api, reader: Api;
const created: string[] = [];

test.beforeAll(async () => {
  [creator, reader] = await Promise.all([apiFor("creator"), apiFor("reader")]);
});

test.afterAll(async () => {
  for (const pk of created) await creator.send("DELETE", `/v1/items/${pk}`);
});

test("j14 : app dérivée d'un exemple, partagée, lue sur mobile en 15 clics au plus", async ({
  page,
  browser,
}) => {
  let clicks = 0;
  const step = async (locator: Locator) => {
    clicks += 1;
    await locator.click();
  };
  const groupName = `${TAG}-wow-g`;
  await mkGroup(creator, groupName, [await meId(reader)]);

  await openAs(page, "creator");
  await step(page.getByRole("link", { name: "Créer", exact: true }).first());
  // Le jeu d'exemple « Chantiers » : « Charger » (premier chargement) ou « Ouvrir » (déjà chargé).
  const sample = page.locator("li", { hasText: "Chantiers" });
  await step(sample.getByRole("button", { name: /Charger|Ouvrir/ }));
  await expect(page).toHaveURL(/\/maps\/[^/]+$/);
  created.push(page.url().split("/maps/")[1]!);

  await step(
    page.getByRole("button", { name: "Créer un tableau de bord à partir de cette carte" }),
  );
  await expect(page).toHaveURL(/\/apps\/[^/]+\/edit$/);
  const dashPk = page.url().split("/apps/")[1]!.replace("/edit", "");
  created.push(dashPk);

  await step(page.getByRole("link", { name: "Accueil" }).first());
  await step(page.getByRole("button", { name: /^Actions de .*tableau de bord/ }).first());
  await step(page.getByRole("menuitem", { name: "Partager" }));
  await step(page.getByRole("checkbox", { name: `Groupe ${groupName}` }));
  await expect(
    page.getByRole("checkbox", { name: "Partager aussi les cartes et données utilisées" }),
  ).toBeChecked();
  await step(page.getByRole("button", { name: "Enregistrer" }));
  await expect(page.getByRole("heading", { name: "Partager l'élément" })).toHaveCount(0);
  expect(clicks).toBeLessThanOrEqual(15);

  const sh = await creator.get(`/v1/items/${dashPk}/sharing`);
  expect(sh.body.groups.map((g: { role: string }) => g.role)).toEqual(["viewer"]);

  const ctx = await browser.newContext({ ...devices["Pixel 7"], locale: "fr-FR" });
  try {
    const mobile = await ctx.newPage();
    await openAs(mobile, "reader");
    await go(mobile, `/apps/${dashPk}`);
    await expect(mobile.getByRole("heading", { level: 1 })).toBeVisible();
    await expect(mobile.getByRole("button", { name: "Retour" })).toBeVisible();
  } finally {
    await ctx.close();
  }
});
