// SPDX-License-Identifier: Apache-2.0
//
// Refonte UI, T9 — garde G6 : chaque look (Bento par défaut, Nordique, Terroir, GeoStudio
// classique) × clair/sombre, sur des pages clés qui montrent le kit (catalogue : cartes, champs,
// boutons ; préférences : radios, titres ; dialogue « Nouvel élément » : Dialog, champs).
//
// Toujours (CI comprise) : le look est bien appliqué (jetons calculés = build/resolved.json,
// police du look effectivement chargée et AUCUNE police d'un autre look téléchargée), et
// axe-core ne trouve aucune violation critical/serious (contraste compris) dans aucun look.
// Les looks non défaut sont chargés à la demande (src/lib/theme.ts, LOOK_SHEETS) : leur feuille est
// attendue avant le premier rendu React (pas de flash du look par défaut), vérifié ici aussi.
//
// Captures de référence : `GS_VISUAL=1 npx playwright test e2e/looks-gallery.spec.ts` compare au
// pixel les captures stockées dans looks-gallery.spec.ts-snapshots/ (--update-snapshots pour
// les régénérer DÉLIBÉRÉMENT). Hors CI : le rendu des polices varie d'un hôte à l'autre.
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { test, expect, type Page } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { mockCore } from "./mocks";

type Tokens = Record<string, string>;
const resolved = JSON.parse(
  readFileSync(
    fileURLToPath(new URL("../src/styles/tokens/build/resolved.json", import.meta.url)),
    "utf8",
  ),
) as Record<string, { light: Tokens; dark: Tokens }>;

const LOOKS = ["bento", "nordique", "terroir", "geostudio"] as const;
const MODES = ["light", "dark"] as const;
// Fichiers de police propres à chaque look (sous-chaîne de l'URL émise par Vite).
const FONT_FILES: Record<(typeof LOOKS)[number], string[]> = {
  bento: ["inter-latin-wght"],
  nordique: ["outfit-latin-wght"],
  terroir: ["nunito-sans-latin-wght", "fraunces-latin-wght"],
  geostudio: ["archivo"],
};
const ALL_FONT_FILES = Object.values(FONT_FILES).flat();

test.use({ viewport: { width: 1280, height: 800 } });

async function openWithLook(page: Page, look: string, mode: string, path: string) {
  await page.addInitScript(
    ([l, m]) => {
      localStorage.setItem("gs-look", l);
      localStorage.setItem("gs-theme", m);
    },
    [look, mode],
  );
  // data-look au moment où React peuple #root pour la première fois : un look enregistré non
  // défaut doit déjà y être (sa feuille attendue avant le premier rendu, pas de flash).
  await page.addInitScript(() => {
    new MutationObserver((_, obs) => {
      if (!document.getElementById("root")?.firstChild) return;
      document.documentElement.dataset.lookAtFirstRender =
        document.documentElement.getAttribute("data-look") ?? "";
      obs.disconnect();
    }).observe(document, { childList: true, subtree: true });
  });
  const fonts: string[] = [];
  page.on("request", (r) => {
    if (r.resourceType() === "font") fonts.push(r.url());
  });
  await mockCore(page);
  await page.goto(path);
  return fonts;
}

async function expectNoSeriousAxe(page: Page) {
  // axe lit la couleur rendue : pendant l'entrée d'un tiroir ou d'un dialogue (fondu), elle est
  // mélangée au fond (#287980 mesuré en CI pour un bouton dont aucun jeton n'a cette valeur).
  // On attend donc la fin des animations finies avant de mesurer le contraste.
  await page.evaluate(() =>
    Promise.all(
      document
        .getAnimations()
        .filter((a) => a.effect?.getComputedTiming().iterations !== Infinity)
        .map((a) => a.finished.catch(() => undefined)),
    ),
  );
  const results = await new AxeBuilder({ page }).analyze();
  const serious = results.violations.filter(
    (v) => v.impact === "critical" || v.impact === "serious",
  );
  expect(
    serious,
    serious.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(" | ")}`).join("\n"),
  ).toEqual([]);
}

for (const look of LOOKS)
  for (const mode of MODES)
    test.describe(`look ${look} / ${mode}`, () => {
      const tokens = resolved[look][mode];

      test("catalogue : jetons et police du look, rien d'un autre look, axe sans violation grave", async ({
        page,
      }) => {
        const fonts = await openWithLook(page, look, mode, "/");
        await expect(page.getByRole("button", { name: "Nouveau" })).toBeVisible();
        const shown = look === "bento" ? "" : look;
        await expect(page.locator("html")).toHaveAttribute("data-look-at-first-render", shown);
        const computed = await page.evaluate(() => {
          const s = getComputedStyle(document.documentElement);
          return {
            accent: s.getPropertyValue("--gs-accent").trim(),
            background: s.getPropertyValue("--gs-background").trim(),
            radius: s.getPropertyValue("--gs-card-radius").trim(),
          };
        });
        expect(computed).toEqual({
          accent: tokens["--gs-accent"],
          background: tokens["--gs-background"],
          radius: tokens["--gs-card-radius"],
        });
        await page.evaluate(() => document.fonts.ready);
        await expect
          .poll(() => fonts.filter((u) => FONT_FILES[look].some((f) => u.includes(f))).length)
          .toBeGreaterThan(0);
        const foreign = ALL_FONT_FILES.filter((f) => !FONT_FILES[look].includes(f));
        expect(fonts.filter((u) => foreign.some((f) => u.includes(f)))).toEqual([]);
        await expectNoSeriousAxe(page);
        await test.info().attach(`${look}-${mode}-catalogue.png`, {
          body: await page.screenshot(),
          contentType: "image/png",
        });
        if (process.env.GS_VISUAL)
          await expect(page).toHaveScreenshot(`${look}-${mode}-catalogue.png`);
      });

      test("préférences et dialogue : axe sans violation grave", async ({ page }) => {
        await openWithLook(page, look, mode, "/settings");
        await expect(page.getByRole("radiogroup", { name: "Look" })).toBeVisible();
        await expectNoSeriousAxe(page);
        await test.info().attach(`${look}-${mode}-preferences.png`, {
          body: await page.screenshot(),
          contentType: "image/png",
        });
        if (process.env.GS_VISUAL)
          await expect(page).toHaveScreenshot(`${look}-${mode}-preferences.png`);

        await page.goto("/");
        await page.getByRole("button", { name: "Nouveau" }).click();
        const dialog = page.getByRole("dialog", { name: "Nouvel élément" });
        await expect(dialog).toBeVisible();
        // « Nouvel élément » est un Drawer (sans rayon) : son ombre est celle du look.
        await expect(dialog).toHaveCSS("box-shadow", /px/);
        await expectNoSeriousAxe(page);
        if (process.env.GS_VISUAL)
          await expect(page).toHaveScreenshot(`${look}-${mode}-dialogue.png`, {
            animations: "disabled",
          });
      });
    });

test("le look par défaut est Bento, sans attribut ni stockage", async ({ page }) => {
  await mockCore(page);
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Nouveau" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.hasAttribute("data-look"))).toBe(false);
  expect(
    await page.evaluate(() =>
      getComputedStyle(document.documentElement).getPropertyValue("--gs-accent").trim(),
    ),
  ).toBe(resolved.bento.light["--gs-accent"]);
});

test("changer de look dans les préférences restyle la page sans rechargement", async ({ page }) => {
  await mockCore(page);
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto("/settings");
  await page
    .getByRole("radiogroup", { name: "Look" })
    .getByRole("radio", { name: "Terroir" })
    .click();
  await expect(page.locator("html")).toHaveAttribute("data-look", "terroir");
  await expect
    .poll(() =>
      page.evaluate(() =>
        getComputedStyle(document.documentElement).getPropertyValue("--gs-accent").trim(),
      ),
    )
    .toBe(resolved.terroir.light["--gs-accent"]);
});

test("feuille d'un look enregistré introuvable : repli silencieux sur Bento, réglage conservé", async ({
  page,
}) => {
  await page.addInitScript(() => localStorage.setItem("gs-look", "terroir"));
  await page.route(/\/assets\/terroir-[\w-]+\.css$/, (r) => r.abort());
  await mockCore(page);
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Nouveau" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.hasAttribute("data-look"))).toBe(false);
  expect(
    await page.evaluate(() =>
      getComputedStyle(document.documentElement).getPropertyValue("--gs-accent").trim(),
    ),
  ).toBe(resolved.bento.light["--gs-accent"]);
  expect(await page.evaluate(() => localStorage.getItem("gs-look"))).toBe("terroir");
});
