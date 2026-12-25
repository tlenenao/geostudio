// SPDX-License-Identifier: Apache-2.0
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { expect, test } from "@playwright/test";
import { mockCore } from "./mocks";
import { fulfillTyped } from "./typedRoute";

const TILE = readFileSync(fileURLToPath(new URL("./fixtures/world-tile.mvt", import.meta.url)));

// La preuve de sortie du plan SP-25 : un auteur configure 5 classes de
// quantiles sur une couche tuilée, enregistre, recharge la page — et le
// rendu (les classes calculées, gelées dans la config sauvegardée) survit
// sans qu'aucun nouvel appel /aggregate ne soit émis. Reprend telle quelle
// la mécanique de map-popup.spec.ts (SP-24) : même fixture MVT, même route
// de tuiles, même flux de navigation que map-editor.spec.ts pour créer une
// carte et y ajouter la couche "Communes".
test("author 5 quantile classes on a tiled layer, save, reload, and the rendered colors survive with no new aggregate call", async ({
  page,
}) => {
  await mockCore(page);
  // Toute tuile demandée renvoie la même fixture (cf. map-popup.spec.ts) —
  // seul le rendu du canvas nous intéresse ici, pas le contenu des tuiles.
  await page.route("https://core.test/**/collections/communes/tiles/**", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/vnd.mapbox-vector-tile",
      body: TILE,
    }),
  );

  await page.route("https://core.test/**/collections/*/aggregate", async (route) => {
    await fulfillTyped(route, "/v1/collections/{collection_id}/aggregate", "post", {
      pending: false,
      categoryKey: "value",
      rows: [{ value: 0, min: 0, q1: 20, q2: 40, q3: 60, q4: 80, max: 100 }],
    });
  });

  // Navigation identique à map-editor.spec.ts : créer une carte, ajouter la
  // couche tuilée "Communes" depuis le LayerPicker.
  await page.goto("/");
  await page.getByRole("button", { name: "Nouveau" }).click();
  const dialog = page.getByRole("dialog", { name: "Nouvel élément" });
  await dialog.getByLabel("Type").selectOption("map");
  await dialog.getByLabel("Titre").fill("Carte symbologie");
  await dialog.getByRole("button", { name: "Créer" }).click();
  await expect(page).toHaveURL(/\/maps\/77$/);
  await expect(page.locator("canvas.maplibregl-canvas")).toBeVisible();

  await page.getByRole("button", { name: /Communes/ }).click();
  // SP-36 : couvre le cas partagé jamais testé avant ce plan — couche
  // "vector" (pas seulement "feature" comme dans
  // map-feature-layer-symbology.spec.ts). L'assertion est scopée à la ligne
  // de LayersPanel elle-même (filtrée sur son bouton "Retirer Communes",
  // unique à cette ligne) plutôt qu'un texte "Communes" nu : MapLegend.tsx
  // rend aussi un <li>{title}</li> par couche visible (légende superposée en
  // coin de carte) avec exactement le même texte — un getByText nu ne doit
  // jamais pouvoir matcher cette légende, quel que soit l'ordre du DOM entre
  // les deux (le .first() positionnel précédent en dépendait implicitement).
  const communesRow = page
    .getByRole("listitem")
    .filter({ has: page.getByRole("button", { name: "Retirer Communes" }) });
  await expect(communesRow.getByText("Communes", { exact: true })).toBeVisible();

  // Configurer la symbologie via l'UI réelle (MapSymbologyEditor.tsx).
  await page.getByLabel("Champ couleur").fill("population");
  await page.getByLabel("Type de couleur").selectOption("numeric");
  await page.getByLabel("Méthode de classification").selectOption("quantile");
  await page.getByLabel("Nombre de classes").fill("5");
  await page.getByLabel("Palette").selectOption("sequential-blue");
  await page.getByRole("button", { name: "Recalculer les classes" }).click();
  // Tâche 35 (SP-C6/D15) a ajouté une légende de symbologie sur l'éditeur de
  // carte standalone (`data-testid="map-symbology-legend-panel"`), dont la
  // dernière classe ("80.0 – 100.0") matche aussi un regex numérique nu — le
  // préfixe "Classes calculées" est propre au résumé du formulaire
  // (FieldClassificationPicker.tsx), jamais rendu par la légende.
  await expect(page.getByText(/Classes calculées.*0,0.*100,0/)).toBeVisible();

  await page.getByRole("button", { name: "Enregistrer" }).click();
  await expect(page.getByText(/échec de l'enregistrement/i)).toHaveCount(0);

  // À partir d'ici, tout nouvel appel /aggregate est un bug : le domaine et
  // les seuils calculés doivent être gelés dans la config enregistrée, pas
  // recalculés à chaque chargement.
  let aggregateCallsAfterSave = 0;
  page.on("request", (req) => {
    if (req.url().includes("/aggregate")) aggregateCallsAfterSave++;
  });

  await page.reload();
  await expect(page.locator("canvas.maplibregl-canvas")).toBeVisible();
  // Idem : préfixe "Classes calculées" pour éviter le même conflit avec la
  // légende de symbologie (Tâche 35, SP-C6/D15).
  await expect(page.getByText(/Classes calculées.*0,0.*100,0/)).toBeVisible();
  expect(aggregateCallsAfterSave).toBe(0);
});
