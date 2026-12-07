import { test, expect } from "@playwright/test";
import { etlEnabled } from "../_fixtures/env";
import { openAs, spaGoto } from "./helpers";

// Expérience utilisateur quand la capacité ETL est coupée (etlEnabled=false, stack d'audit).
// Navigation par le routeur SPA (history.pushState) : un rechargement complet perd la
// destination après la reconnexion OIDC (défaut j02-004).

test.describe("j06 ETL désactivé — shell (créateur)", () => {
  test.beforeAll(async () => {
    test.skip(
      await etlEnabled(),
      "stack avec CORE_ETL_ENABLED=true : parcours « ETL éteint » sans objet",
    );
  });
  test.beforeEach(async ({ page }) => {
    await openAs(page, "creator");
  });

  // UX-01 : plus aucun espace n'est verrouillé par la capacité ETL ; l'indisponibilité se lit
  // à la création (ci-dessous). Si une navigation signalant l'ETL éteint revient, la tester ici.
  test("aucun espace de la barre n'est verrouillé quand l'ETL est éteint", async ({ page }) => {
    const nav = page.getByRole("navigation", { name: "Domaines" });
    await expect(nav.getByRole("link", { name: "Créer" })).toBeVisible();
    await expect(nav.locator("[aria-disabled=true]")).toHaveCount(0);
  });

  test("/pipelines/new affiche l'indisponibilité, sans canevas ni palette", async ({ page }) => {
    await spaGoto(page, "/pipelines/new");
    await expect(page.getByRole("status")).toContainText(
      "Fonction indisponible sur cette instance",
    );
    await expect(page.getByRole("button", { name: "Exécuter" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Enregistrer" })).toHaveCount(0);
  });

  test("/pipelines/:pk/edit sur un id inconnu : « Pipeline introuvable »", async ({ page }) => {
    await spaGoto(page, "/pipelines/inconnu/edit");
    await expect(page.getByText("Pipeline introuvable.")).toBeVisible();
  });

  test("le formulaire « Nouvel élément » verrouille Pipeline et n'offre plus la requête visuelle", async ({
    page,
  }) => {
    await page.getByRole("button", { name: "Nouveau" }).click();
    const type = page.getByRole("dialog").getByLabel("Type");
    await expect(type.locator("option", { hasText: /pipeline/i })).toBeDisabled();
    expect((await type.locator("option").allInnerTexts()).join("|")).not.toMatch(
      /requête visuelle/i,
    );
  });

  test("requête visuelle : formulaire affiché mais « Créer » reste désactivé", async ({ page }) => {
    await spaGoto(page, "/datasets/visual-query/new");
    await expect(page.getByRole("heading", { name: "Nouvelle requête visuelle" })).toBeVisible();
    await page.getByLabel("Titre", { exact: true }).fill("aud-j06 requête");
    await expect(page.getByRole("button", { name: "Créer" })).toBeDisabled();
    await expect(page.getByText("Fonction indisponible sur cette instance")).toBeVisible();
  });

  test("requête visuelle inconnue : « Requête introuvable »", async ({ page }) => {
    await spaGoto(page, "/datasets/visual-query/inconnue/edit");
    await expect(page.getByText("Requête introuvable.")).toBeVisible();
  });

  // Finding j06-009 : le message final expose le nom d'une variable d'environnement serveur.
  test("j06-009 : le message d'indisponibilité ne cite pas CORE_ETL_ENABLED", async ({ page }) => {
    await spaGoto(page, "/pipelines/new");
    await expect(page.getByRole("status")).toContainText("Fonction indisponible");
    await expect(page.getByRole("status")).not.toContainText("CORE_ETL_ENABLED");
  });
});

test.describe("j06 ETL désactivé — shell (lecteur)", () => {
  test.beforeEach(async ({ page }) => {
    await openAs(page, "reader");
  });

  test("l'espace Créer est absent de la navigation (privilège manquant)", async ({ page }) => {
    await expect(
      page.getByRole("navigation", { name: "Domaines" }).getByText("Créer", { exact: true }),
    ).toHaveCount(0);
  });

  test("/pipelines/new n'expose aucun éditeur au lecteur", async ({ page }) => {
    await spaGoto(page, "/pipelines/new");
    await expect(page.getByRole("status")).toBeVisible();
    await expect(page.getByRole("button", { name: "Enregistrer" })).toHaveCount(0);
  });
});
