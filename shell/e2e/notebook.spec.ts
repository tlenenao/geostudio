// SPDX-License-Identifier: Apache-2.0

import { test, expect } from "@playwright/test";
import { mockCore, mockMe, ANALYST_ME } from "./mocks";
import { fulfillTyped } from "./typedRoute";

test("K01 : un analyste exécute une cellule du carnet, la trace en barres et la retrouve au rechargement", async ({
  page,
}) => {
  await mockCore(page);
  await mockMe(page, ANALYST_ME);
  // Host-scoped : un glob de chemin seul intercepterait aussi la navigation
  // vers /analytics/notebook (cf. sql-lab.spec.ts).
  await page.route("https://core.test/v1/analytics/sql", async (route) => {
    await fulfillTyped(route, "/v1/analytics/sql", "post", {
      columns: ["nom", "surface"],
      rows: [
        ["Parc A", 12],
        ["Parc B", 30],
      ],
      truncated: false,
      asOf: {},
    });
  });

  await page.goto("/analytics/notebook");
  await expect(page.getByRole("heading", { name: "Carnet de données" })).toBeVisible();
  await page
    .getByRole("textbox", { name: "Cellule 1", exact: true })
    .fill("select nom, surface from parcs");
  await page.getByRole("button", { name: "Exécuter la cellule 1" }).click();
  await expect(page.getByRole("cell", { name: "Parc A" })).toBeVisible();

  await page.getByRole("combobox", { name: "Visualisation de la cellule 1" }).selectOption("bar");
  await expect(page.getByTestId("echart")).toHaveAttribute("data-chart-type", "bar");

  await page.reload();
  await expect(page.getByRole("textbox", { name: "Cellule 1", exact: true })).toHaveValue(
    "select nom, surface from parcs",
  );
  await expect(page.getByRole("combobox", { name: "Visualisation de la cellule 1" })).toHaveValue(
    "bar",
  );
});
