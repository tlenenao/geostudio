// SPDX-License-Identifier: Apache-2.0
// F02 : recherche globale unifiée dans la palette (Ctrl+K) — items, collections,
// utilisateurs (admin.users.manage), documentation — avec filtre par type.
import { expect, test } from "@playwright/test";
import { ADMIN_ME, mockCore, mockMe } from "./mocks";
import { fulfillTyped } from "./typedRoute";

test.beforeEach(async ({ page }) => {
  await mockCore(page);
  await mockMe(page, ADMIN_ME);
  await page.route("https://core.test/v1/users?*", async (route) => {
    const q = new URL(route.request().url()).searchParams.get("q") ?? "";
    const users = [{ id: "u1", username: "alice", roleSlug: "admin" }].filter((u) =>
      u.username.includes(q),
    );
    await fulfillTyped(route, "/v1/users", "get", { users, total: users.length });
  });
  await page.goto("/");
  // Le raccourci n'est écouté qu'une fois AppLayout monté (RequireAuth async) : sans cette
  // attente, Ctrl+K pouvait partir avant le listener et la palette ne s'ouvrait jamais.
  await expect(page.getByRole("button", { name: /^Rechercher/ })).toBeVisible();
  await page.keyboard.press("Control+k");
  await expect(page.getByRole("combobox", { name: /Rechercher/ })).toBeVisible();
});

test("trouve une collection et l'ouvre", async ({ page }) => {
  await page.getByRole("combobox", { name: /Rechercher/ }).fill("commu");
  const group = page.getByRole("group", { name: "Collections" });
  await group.getByRole("option", { name: "Communes" }).click();
  await expect(page).toHaveURL(/\/public\/datasets\/communes$/);
});

test("filtre Utilisateurs : ouvre l'administration filtrée sur le compte", async ({ page }) => {
  await page.getByRole("button", { name: "Utilisateurs" }).click();
  await page.getByRole("combobox", { name: /Rechercher/ }).fill("alice");
  await page.getByRole("option", { name: "alice" }).click();
  await expect(page).toHaveURL(/\/admin\/users\?q=alice$/);
});

test("filtre Documentation : liste les guides", async ({ page }) => {
  await page.getByRole("button", { name: "Documentation" }).click();
  await page.getByRole("combobox", { name: /Rechercher/ }).fill("démarrer");
  await expect(page.getByRole("option", { name: "Démarrer avec GeoStudio" })).toBeVisible();
  await expect(page.getByRole("group", { name: "Collections" })).toHaveCount(0);
});
