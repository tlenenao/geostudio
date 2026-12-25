// SPDX-License-Identifier: Apache-2.0
// DEPS (v0.6-M, D13b) : panneau des dépendances de la page d'item, correctifs confirmés, graphe au
// clavier, suggestions après l'enregistrement d'un partage.
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import type { components } from "../src/api/generated/core-schema";
import { mockCore, mockItemDetail } from "./mocks";
import { fulfillNoContent, fulfillTyped } from "./typedRoute";

const TARGET = { type: "item", id: "1", title: "Alpha", resourceType: "app" } as const;
const MAP = { type: "item", id: "m1", title: "Carte chantiers", resourceType: "map" } as const;
const COL = {
  type: "collection",
  id: "chantiers",
  title: "Chantiers",
  resourceType: "collection",
} as const;
type Issue = components["schemas"]["IssueRead"];
const PUBLISH_MAP = {
  id: "missing_access:item:m1:anonymous",
  code: "missing_access",
  consumer: { type: "item", id: "1" },
  dependency: MAP,
  ref: null,
  audience: { type: "anonymous" },
  ownerName: "alice",
  fix: {
    id: "grant:item:m1:anonymous",
    kind: "grant",
    broader: false,
    allowed: true,
    reason: null,
  },
} satisfies Issue;
const BROKEN: Issue = {
  id: "unavailable_reference:1:zz",
  code: "unavailable_reference",
  consumer: { type: "item", id: "1" },
  dependency: null,
  ref: "zz",
  audience: null,
  ownerName: null,
  fix: {
    id: "unref:item:1:zz",
    kind: "remove_reference",
    broader: false,
    allowed: true,
    reason: null,
  },
};
const EMPTY_APP = {
  version: 1,
  kind: "app",
  theme: {},
  dataSources: [],
  messages: [],
  layout: { type: "grid", breakpoints: {}, items: [] },
};

async function mockDependencies(page: Page, initial: Issue[], skipAll = false) {
  const state = { issues: initial, posted: [] as string[][] };
  await page.route("https://core.test/v1/items/1/dependencies", (r) =>
    fulfillTyped(r, "/v1/items/{item_id}/dependencies", "get", {
      target: TARGET,
      nodes: [
        { ...MAP, direction: "upstream" },
        { ...COL, direction: "upstream" },
      ],
      edges: [
        { from: { type: "item", id: "1" }, to: { type: "item", id: "m1" } },
        { from: { type: "item", id: "m1" }, to: { type: "collection", id: "chantiers" } },
      ],
      hiddenCount: 0,
      sharingChecked: true,
      renderedDependencies: [],
      truncated: false,
      issues: state.issues,
    }),
  );
  await page.route("https://core.test/v1/items/1/dependencies/fixes", async (r) => {
    const { fixIds } = r.request().postDataJSON() as { fixIds: string[] };
    state.posted.push(fixIds);
    state.issues = [];
    await fulfillTyped(
      r,
      "/v1/items/{item_id}/dependencies/fixes",
      "post",
      skipAll
        ? {
            applied: [],
            skipped: fixIds.map((fixId) => ({ fixId, reason: "not_offered" as const })),
          }
        : { applied: fixIds, skipped: [] },
    );
  });
  return state;
}

test.beforeEach(async ({ page }) => {
  await mockCore(page);
  await mockItemDetail(page, "1", { resourceType: "app", title: "Alpha" });
  await page.route("**/configs/by-item/1*", (r) =>
    r.fulfill({ json: { id: "cfg-1", itemId: "1", kind: "app", config: EMPTY_APP } }),
  );
});

test("corrige toutes les incohérences après confirmation", async ({ page }) => {
  const state = await mockDependencies(page, [PUBLISH_MAP, BROKEN]);
  await page.goto("/items/1");
  const panel = page.getByRole("region", { name: "Dépendances" });
  await expect(
    panel.getByText("« Carte chantiers » n'est pas visible pour les visiteurs anonymes."),
  ).toBeVisible();
  // Aucune correction n'est envoyée tant que l'utilisateur n'a pas confirmé.
  expect(state.posted).toHaveLength(0);
  // Audit axe de l'état peuplé (incohérences listées), pas seulement de l'état vide final.
  const populatedAxe = await new AxeBuilder({ page })
    .include("section[aria-labelledby]:has(> h2)")
    .analyze();
  expect(populatedAxe.violations).toEqual([]);
  await panel.getByRole("button", { name: "Tout corriger (2)" }).click();
  expect(state.posted).toHaveLength(0);
  const dialog = page.getByRole("alertdialog");
  await expect(dialog.getByText("Publier « Carte chantiers » (visiteurs anonymes)")).toBeVisible();
  await expect(dialog.getByText(/Retirer la référence zz/)).toBeVisible();
  await dialog.getByRole("button", { name: "Appliquer" }).click();
  await expect(panel.getByText("Aucune incohérence de dépendances.")).toBeVisible();
  expect(state.posted).toHaveLength(1);
  expect(state.posted).toEqual([["grant:item:m1:anonymous", "unref:item:1:zz"]]);
  // Audit borné au panneau : les violations connues du chrome sont gérées par les exclusions de
  // a11y-audit.spec.ts, pas ici.
  const axe = await new AxeBuilder({ page })
    .include("section[aria-labelledby]:has(> h2)")
    .analyze();
  expect(axe.violations).toEqual([]);
});

test("le graphe se parcourt au clavier et ouvre un item", async ({ page }) => {
  await mockDependencies(page, []);
  await mockItemDetail(page, "m1", { resourceType: "map", title: "Carte chantiers" });
  await page.route("**/configs/by-item/m1*", (r) =>
    r.fulfill({
      json: {
        id: "cfg-m1",
        itemId: "m1",
        kind: "map",
        config: { version: 1, kind: "map", center: [0, 0], zoom: 2, layers: [] },
      },
    }),
  );
  await page.route("https://core.test/v1/items/m1/dependencies", (r) =>
    fulfillTyped(r, "/v1/items/{item_id}/dependencies", "get", {
      target: MAP,
      nodes: [],
      edges: [],
      hiddenCount: 0,
      sharingChecked: true,
      renderedDependencies: [],
      truncated: false,
      issues: [],
    }),
  );
  await page.goto("/items/1?deps=graph");
  const node = page.getByRole("link", { name: "Carte chantiers" });
  await node.focus();
  await expect(node).toHaveAccessibleDescription(/Utilise : Chantiers\..*Utilisé par : Alpha\./);
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/items\/m1$/);
});

test("propose le partage des dépendances après l'enregistrement d'un partage", async ({ page }) => {
  const grant: Issue = {
    ...PUBLISH_MAP,
    id: "missing_access:item:m1:group:g1",
    audience: { type: "group", id: "g1", name: "Terrain" },
    fix: { ...PUBLISH_MAP.fix, id: "grant:item:m1:group:g1" },
  };
  const state = await mockDependencies(page, [grant]);
  await page.route("https://core.test/v1/items/1/sharing", (r) =>
    r.request().method() === "PUT"
      ? fulfillNoContent(r)
      : fulfillTyped(r, "/v1/items/{item_id}/sharing", "get", { public: false, groups: [] }),
  );
  await page.route("https://core.test/v1/groups*", (r) =>
    fulfillTyped(r, "/v1/groups", "get", [
      { id: "g1", name: "Terrain", canManage: true, createdBy: "u1" },
    ]),
  );
  await page.goto("/items/1?panel=share");
  await page.getByRole("button", { name: "Enregistrer" }).click();
  const box = page.getByRole("checkbox", {
    name: "Partager « Carte chantiers » en lecture avec le groupe « Terrain »",
  });
  await expect(box).toBeChecked();
  await page.getByRole("button", { name: "Appliquer (1)" }).click();
  await expect.poll(() => state.posted).toEqual([["grant:item:m1:group:g1"]]);
});

test("annonce un correctif ignoré au lieu de fermer le partage en silence", async ({ page }) => {
  const grant: Issue = {
    ...PUBLISH_MAP,
    id: "missing_access:item:m1:group:g1",
    audience: { type: "group", id: "g1", name: "Terrain" },
    fix: { ...PUBLISH_MAP.fix, id: "grant:item:m1:group:g1" },
  };
  await mockDependencies(page, [grant], true);
  await page.route("https://core.test/v1/items/1/sharing", (r) =>
    r.request().method() === "PUT"
      ? fulfillNoContent(r)
      : fulfillTyped(r, "/v1/items/{item_id}/sharing", "get", { public: false, groups: [] }),
  );
  await page.route("https://core.test/v1/groups*", (r) =>
    fulfillTyped(r, "/v1/groups", "get", [
      { id: "g1", name: "Terrain", canManage: true, createdBy: "u1" },
    ]),
  );
  await page.goto("/items/1?panel=share");
  await page.getByRole("button", { name: "Enregistrer" }).click();
  await page.getByRole("button", { name: "Appliquer (1)" }).click();
  await expect(page.getByText("1 ignoré (droits ou état changés).")).toBeVisible();
  await page.getByRole("button", { name: "Fermer" }).click();
  await expect(
    page.getByRole("heading", { name: "Pour que ces personnes voient tout" }),
  ).toHaveCount(0);
});
