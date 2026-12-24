// SPDX-License-Identifier: Apache-2.0
// #337 (WCAG 1.4.10 Reflow / 2.4.11 Focus non masqué) : 320×180 CSS px = 1280×720 à 400 % de
// zoom. Le Dialog du kit, centré par translation sans plafond de hauteur, débordait en haut et en
// bas de la fenêtre : champ focalisé de la palette hors écran, bas du dialogue inatteignable.
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Locator, type Page } from "@playwright/test";
import { ADMIN_ME, mockCore, mockMe } from "./mocks";

const VIEWPORT = { width: 320, height: 180 };

async function expectInViewport(page: Page, locator: Locator) {
  const box = await locator.boundingBox();
  expect(box).not.toBeNull();
  const vp = page.viewportSize()!;
  expect(box!.y).toBeGreaterThanOrEqual(0);
  expect(box!.x).toBeGreaterThanOrEqual(0);
  expect(box!.y + box!.height).toBeLessThanOrEqual(vp.height);
  expect(box!.x + box!.width).toBeLessThanOrEqual(vp.width);
}

test("palette Ctrl+K à 400 % : champ focalisé visible, dialogue borné et défilant, axe", async ({
  page,
}) => {
  await mockCore(page);
  await mockMe(page, ADMIN_ME);
  await page.goto("/");
  // Le raccourci n'est écouté qu'une fois AppLayout monté (cf. global-search.spec.ts).
  await expect(page.getByRole("button", { name: /^Rechercher/ })).toBeVisible();
  await page.setViewportSize(VIEWPORT);
  await page.keyboard.press("Control+k");

  const dialog = page.getByRole("dialog");
  const combo = dialog.getByRole("combobox", { name: /Rechercher/ });
  await expect(combo).toBeFocused();
  // Géométrie mesurée une fois l'entrée animée (gs-enter, courbe à dépassement) terminée : en
  // cours d'animation la boîte déborde de quelques dixièmes de pixel (x = -0,2 mesuré sous charge).
  await page.waitForFunction(() =>
    document.getAnimations().every((a) => a.playState !== "running"),
  );
  await expectInViewport(page, combo);
  // Le dialogue tient dans la fenêtre : rien n'est clippé hors écran.
  await expectInViewport(page, dialog);

  // Le bas du dialogue (dernier filtre) est atteignable en défilant le dialogue lui-même.
  const lastFilter = dialog
    .getByRole("group", { name: "Filtrer les résultats" })
    .getByRole("button")
    .last();
  await lastFilter.scrollIntoViewIfNeeded();
  await expectInViewport(page, lastFilter);

  const results = await new AxeBuilder({ page }).include("[role=dialog]").analyze();
  const blocking = results.violations.filter(
    (v) => v.impact === "critical" || v.impact === "serious",
  );
  expect(blocking, JSON.stringify(blocking, null, 2)).toEqual([]);
});
