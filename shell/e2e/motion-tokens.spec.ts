// SPDX-License-Identifier: Apache-2.0
// Refonte UI, lot 1 / T6 : l'entrée animée des dialogues lit les jetons de mouvement, et le
// mouvement réduit (OS ou data-motion="reduced") ne bloque jamais la fermeture (Radix Presence).
import { test, expect, type Page } from "@playwright/test";
import { mockCore } from "./mocks";

async function openNewItemDialog(page: Page) {
  await mockCore(page);
  await page.goto("/");
  await page.getByRole("button", { name: "Nouveau" }).click();
  return page.getByRole("dialog", { name: "Nouvel élément" });
}

const animation = (page: Page) =>
  page.getByRole("dialog", { name: "Nouvel élément" }).evaluate((el) => {
    const s = getComputedStyle(el);
    return { name: s.animationName, duration: s.animationDuration };
  });

test("le dialogue entre avec gs-enter sur la durée de base du look par défaut (Bento : 200ms) et se ferme", async ({
  page,
}) => {
  const dialog = await openNewItemDialog(page);
  await expect(dialog).toBeVisible();
  // T9 : Bento devient le défaut, sa durée de base est 200ms (GeoStudio classique : 160ms).
  expect(await animation(page)).toEqual({ name: "gs-enter", duration: "0.2s" });
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
});

test("prefers-reduced-motion : durée plancher 0.01ms, fermeture immédiate", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  const dialog = await openNewItemDialog(page);
  await expect(dialog).toBeVisible();
  expect((await animation(page)).duration).toBe("1e-05s");
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
});

test('data-motion="reduced" : même effet quel que soit l\'OS', async ({ page }) => {
  await mockCore(page);
  await page.goto("/");
  await page.evaluate(() => document.documentElement.setAttribute("data-motion", "reduced"));
  await page.getByRole("button", { name: "Nouveau" }).click();
  const dialog = page.getByRole("dialog", { name: "Nouvel élément" });
  await expect(dialog).toBeVisible();
  expect((await animation(page)).duration).toBe("1e-05s");
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
});
