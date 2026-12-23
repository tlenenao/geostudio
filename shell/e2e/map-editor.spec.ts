import { test, expect } from "@playwright/test";
import { mockCore } from "./mocks";

// Radix Slider : pas de `fill()` sur le pouce ; on le pilote au clavier (Home, puis PageUp = +10 pas,
// puis flèches).
async function setSlider(
  page: import("@playwright/test").Page,
  name: string | RegExp,
  { pageUps = 0, arrows = 0 }: { pageUps?: number; arrows?: number },
) {
  const slider = page.getByRole("slider", { name });
  await slider.focus();
  await page.keyboard.press("Home");
  for (let i = 0; i < pageUps; i++) await page.keyboard.press("PageUp");
  for (let i = 0; i < arrows; i++) await page.keyboard.press("ArrowRight");
}

test("create a Map → add a layer → save → canvas mounts", async ({ page }) => {
  await mockCore(page);
  await page.goto("/");

  await page.getByRole("button", { name: "Nouveau" }).click();
  const dialog = page.getByRole("dialog", { name: "Nouvel élément" });
  await dialog.getByLabel("Type").selectOption("map");
  await dialog.getByLabel("Titre").fill("Ma carte");
  await dialog.getByRole("button", { name: "Créer" }).click();

  await expect(page).toHaveURL(/\/maps\/77$/);

  // The real MapLibre canvas mounts (Chromium has WebGL).
  await expect(page.locator("canvas.maplibregl-canvas")).toBeVisible();

  // Add a layer from the picker, then save.
  await page.getByRole("button", { name: /Communes/ }).click();
  await page.getByRole("button", { name: "Enregistrer" }).click();

  // No error alert after saving.
  await expect(page.getByText(/échec de l'enregistrement/i)).toHaveCount(0);
});

test("add a 3D tileset + terrain, set the camera, save, and reload — everything round-trips", async ({
  page,
}) => {
  await mockCore(page);
  await page.route("https://example.test/tileset.json", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        asset: { version: "1.0" },
        geometricError: 500,
        root: {
          boundingVolume: { region: [0, 0, 0, 0, 0, 0] },
          geometricError: 500,
          refine: "ADD",
          children: [],
        },
      }),
    }),
  );
  await page.route("https://example.test/dem/**", (route) =>
    route.fulfill({ status: 404, body: "" }),
  );

  await page.goto("/");
  await page.getByRole("button", { name: "Nouveau" }).click();
  const dialog = page.getByRole("dialog", { name: "Nouvel élément" });
  await dialog.getByLabel("Type").selectOption("map");
  await dialog.getByLabel("Titre").fill("Carte 3D");
  await dialog.getByRole("button", { name: "Créer" }).click();
  await expect(page).toHaveURL(/\/maps\/77$/);
  await expect(page.locator("canvas.maplibregl-canvas")).toBeVisible();

  // Add a 3D Tiles layer by URL.
  await page.getByLabel("Titre du tileset 3D").fill("Bâtiments");
  await page.getByLabel("URL du tileset.json").fill("https://example.test/tileset.json");
  await page.getByRole("button", { name: "Ajouter le tileset 3D" }).click();

  // Enable terrain.
  await page.getByLabel("Activer le terrain 3D").check();
  await page.getByLabel("URL de tuiles terrain").fill("https://example.test/dem/{z}/{x}/{y}.png");

  // Set the camera.
  await setSlider(page, /Inclinaison/, { pageUps: 4, arrows: 5 });
  await setSlider(page, /Orientation \(bearing\)/, { pageUps: 9 });

  await page.getByRole("button", { name: "Enregistrer" }).click();
  await expect(page.getByText(/échec de l'enregistrement/i)).toHaveCount(0);

  await page.reload();
  await expect(page.locator("canvas.maplibregl-canvas")).toBeVisible();
  await expect(page.getByText("Bâtiments").first()).toBeVisible();
  await expect(page.getByLabel("Activer le terrain 3D")).toBeChecked();
  await expect(page.getByLabel("URL de tuiles terrain")).toHaveValue(
    "https://example.test/dem/{z}/{x}/{y}.png",
  );
  await expect(page.getByRole("slider", { name: /Inclinaison/ })).toHaveAttribute(
    "aria-valuenow",
    "45",
  );
  await expect(page.getByRole("slider", { name: /Orientation \(bearing\)/ })).toHaveAttribute(
    "aria-valuenow",
    "90",
  );
});

test("REV-207 : l'onglet actif de l'éditeur de carte survit à un rechargement (390 px)", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await mockCore(page);
  await page.goto("/maps/map-1?tab=layers");
  await expect(page.getByRole("tab", { name: "Couches", selected: true })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("tab", { name: "Couches", selected: true })).toBeVisible();
});

test("F03 : Annuler retire la couche tout juste ajoutée, Rétablir la remet", async ({ page }) => {
  await mockCore(page);
  await page.goto("/");
  await page.getByRole("button", { name: "Nouveau" }).click();
  const dialog = page.getByRole("dialog", { name: "Nouvel élément" });
  await dialog.getByLabel("Type").selectOption("map");
  await dialog.getByLabel("Titre").fill("Carte annulable");
  await dialog.getByRole("button", { name: "Créer" }).click();
  await expect(page).toHaveURL(/\/maps\/77$/);
  await expect(page.locator("canvas.maplibregl-canvas")).toBeVisible();

  const undo = page.getByRole("button", { name: "Annuler", exact: true });
  const redo = page.getByRole("button", { name: "Rétablir", exact: true });
  await expect(undo).toBeDisabled();
  await page.getByRole("button", { name: /Communes/ }).click();
  const remove = page.getByRole("button", { name: /^Retirer .*Communes/ });
  await expect(remove).toHaveCount(1);
  await undo.click();
  await expect(remove).toHaveCount(0);
  await redo.click();
  await expect(remove).toHaveCount(1);
  // Ctrl+Z hors champ de saisie : même effet que le bouton.
  await page.locator("body").click({ position: { x: 1, y: 1 } });
  await page.keyboard.press("Control+z");
  await expect(remove).toHaveCount(0);
});
