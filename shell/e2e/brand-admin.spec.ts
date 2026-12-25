// SPDX-License-Identifier: Apache-2.0
// T14 (refonte UI) : éditeur de la marque blanche du tenant (/admin/brand, tenant.brand.manage),
// aperçu en direct par CSSOM, refus de contraste du cœur, look `tenant-<id>` appliqué au shell
// et proposé dans les préférences, suppression.
import AxeBuilder from "@axe-core/playwright";
import { test, expect, type Page } from "@playwright/test";
import type { components } from "../src/api/generated/core-schema";
import { ADMIN_ME, BRAND_NOT_FOUND, mockCore, mockMe } from "./mocks";
import { fulfillCss, fulfillNoContent, fulfillProblem, fulfillTyped } from "./typedRoute";

type TenantBrand = components["schemas"]["TenantBrand"];

const COBALT: TenantBrand = {
  accent: {
    100: "#dde5fb",
    300: "#7aa2f7",
    400: "#5b8af5",
    600: "#1d4ed8",
    700: "#1e3fae",
    900: "#172554",
  },
  neutral: null,
  radius: "sharp",
  shadow: "standard",
  density: "standard",
  motion: "standard",
  fontUi: "plex-sans",
  fontDisplay: "archivo",
};
// Feuille minimale servie pour le look tenant : seul l'accent change (les autres jetons restent
// ceux du look par défaut, posés sur :root:not([data-look]) — d'où le repli explicite ici).
const CSS = '[data-look="tenant-t-mock"] { --gs-accent: #1d4ed8; }';

const html = (page: Page) => page.locator("html");

async function mockBrand(page: Page, initial: TenantBrand | null) {
  const state = { brand: initial, puts: [] as unknown[] };
  await page.route("https://core.test/v1/looks/tenant-t-mock.css*", (route) =>
    state.brand
      ? fulfillCss(route, "/v1/looks/tenant-{tenant_id}.css", CSS)
      : fulfillProblem(route, BRAND_NOT_FOUND),
  );
  await page.route("https://core.test/v1/tenant/brand", async (route) => {
    const method = route.request().method();
    if (method === "PUT") {
      const body = route.request().postDataJSON() as TenantBrand;
      state.puts.push(body);
      if (body.accent[600] === "#9fc5ff")
        return fulfillProblem(route, {
          type: "about:blank",
          title: "Unprocessable Content",
          status: 422,
          code: "validation_failed",
          detail: "validation failed",
          errors: [
            {
              field: "",
              code: "value_error",
              message:
                "Value error, contraste WCAG AA insuffisant : light : --gs-accent sur " +
                "--gs-surface = 1.72:1 (< 4.5) ; dark : --gs-on-accent sur --gs-accent = 2.01:1 (< 4.5)",
            },
          ],
        });
      state.brand = body;
      return fulfillTyped(route, "/v1/tenant/brand", "put", body);
    }
    if (method === "DELETE") {
      state.brand = null;
      return fulfillNoContent(route);
    }
    return state.brand
      ? fulfillTyped(route, "/v1/tenant/brand", "get", state.brand)
      : fulfillProblem(route, BRAND_NOT_FOUND);
  });
  return state;
}

test("l'administrateur règle la marque : aperçu en direct, refus de contraste, look appliqué", async ({
  page,
}) => {
  await mockCore(page);
  await mockMe(page, ADMIN_ME);
  const state = await mockBrand(page, null);

  await page.goto("/admin/brand");
  await expect(page.getByRole("heading", { name: "Marque de l'organisation" })).toBeVisible();
  await expect(html(page)).not.toHaveAttribute("data-look", /tenant-/);
  await expect(page.getByRole("link", { name: "Marque de l'organisation" })).toHaveAttribute(
    "aria-current",
    "page",
  );

  const a11y = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
  expect(a11y.violations).toEqual([]);

  // Aperçu CSSOM : l'accent saisi atteint le sous-arbre clair, pas le document.
  const accentLight = page.getByRole("textbox", { name: "Accent (ambiance claire)", exact: true });
  await accentLight.fill("#9fc5ff");
  const preview = page.getByTestId("brand-preview-light");
  await expect
    .poll(() => preview.evaluate((el) => (el as HTMLElement).style.getPropertyValue("--gs-accent")))
    .toBe("#9fc5ff");

  // Refus du cœur : les paires fautives sont listées, traduites.
  await page.getByRole("button", { name: "Enregistrer la marque" }).click();
  const alert = page.getByRole("alert").filter({ hasText: "Contraste insuffisant" });
  await expect(alert).toContainText(
    "Clair : --gs-accent sur --gs-surface = 1.72:1 (minimum 4.5:1)",
  );
  await expect(alert).toContainText("Sombre : --gs-on-accent sur --gs-accent = 2.01:1");

  // Correction puis enregistrement : le shell charge la feuille du tenant et bascule de look.
  await accentLight.fill("#1d4ed8");
  await page.getByRole("button", { name: "Enregistrer la marque" }).click();
  // Deux zones d'état : l'avertissement « accent proche du danger » (vide ici) et l'enregistrement.
  await expect(
    page
      .getByRole("status")
      .filter({ hasText: "Marque enregistrée : elle s'applique à tout le tenant." }),
  ).toBeVisible();
  expect((state.puts.at(-1) as TenantBrand).accent[600]).toBe("#1d4ed8");
  await expect(html(page)).toHaveAttribute("data-look", "tenant-t-mock");

  // Préférences : la marque est un choix, et le défaut.
  await page.goto("/settings");
  await expect(page.getByRole("radio", { name: /Marque de l'organisation/ })).toBeChecked();
  await expect(html(page)).toHaveAttribute("data-look", "tenant-t-mock");
  await page.getByRole("radio", { name: /Nordique/ }).click();
  await expect(html(page)).toHaveAttribute("data-look", "nordique");
});

test("suppression de la marque : retour au look par défaut", async ({ page }) => {
  await mockCore(page);
  await mockMe(page, ADMIN_ME);
  await mockBrand(page, COBALT);

  await page.goto("/admin/brand");
  await expect(html(page)).toHaveAttribute("data-look", "tenant-t-mock");
  await page.getByRole("button", { name: "Supprimer la marque" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Supprimer la marque" }).click();
  await expect(html(page)).not.toHaveAttribute("data-look", /tenant-/);
  await expect(page.getByRole("button", { name: "Supprimer la marque" })).toHaveCount(0);
});

test("sans tenant.brand.manage : ni lien, ni éditeur", async ({ page }) => {
  await mockCore(page);
  await mockMe(page);
  await page.goto("/admin/brand");
  await expect(page.getByRole("alert")).toBeVisible();
  await expect(page.getByRole("button", { name: "Enregistrer la marque" })).toHaveCount(0);
  await page.goto("/settings");
  await expect(page.getByRole("link", { name: "Marque de l'organisation" })).toHaveCount(0);
});
