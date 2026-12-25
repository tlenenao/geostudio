// SPDX-License-Identifier: Apache-2.0

import { test, expect } from "@playwright/test";
import { mockCore, mockMe, ANALYST_ME } from "./mocks";
import { fulfillTyped } from "./typedRoute";

test("un analyste exécute une requête SQL, voit le résultat, et recharge une requête depuis l'historique", async ({
  page,
}) => {
  await mockCore(page);
  await mockMe(page, ANALYST_ME);

  let posted: unknown;
  // Host-scoped (not "**/analytics/sql"): the shell's own client-side route
  // to this very page is "/analytics/sql" — a path-only glob would also
  // intercept the browser's document navigation and break rendering (same
  // rationale as "/admin/extensions" and "/admin/collections" elsewhere in
  // this suite, see admin-extensions.spec.ts).
  await page.route("https://core.test/v1/analytics/sql", async (route) => {
    posted = await route.request().postDataJSON();
    await fulfillTyped(route, "/v1/analytics/sql", "post", {
      columns: ["nom", "surface"],
      rows: [["Parc A", 12]],
      truncated: false,
      asOf: {},
    });
  });

  await page.goto("/analytics/sql");
  // Le lien "SQL Lab" de l'ancien menu latéral a disparu avec l'ancien
  // chrome (Task 12) : la barre de domaines pointe vers ce même chemin
  // sous le libellé "Analytique". On vérifie à la place que la page
  // elle-même (inchangée) a bien rendu, via son propre titre.
  await expect(page.getByRole("heading", { name: "SQL Lab" })).toBeVisible();
  await page.getByLabel("Requête SQL").fill("select nom, surface from parcs");
  await page.getByRole("button", { name: "Exécuter" }).click();
  await expect(page.getByRole("columnheader", { name: "nom" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "Parc A" })).toBeVisible();
  await expect.poll(() => posted).toEqual({ sql: "select nom, surface from parcs" });

  await page.getByLabel("Requête SQL").fill("");
  await page
    .getByRole("button", { name: "Recharger la requête : select nom, surface from parcs" })
    .click();
  // Tâche 25 (D54a) a remplacé le <textarea> par un éditeur CodeMirror (div
  // contenteditable, role="textbox") : `toHaveValue` ne s'applique qu'à un
  // élément de formulaire réel, `toHaveText` lit le texte rendu.
  await expect(page.getByLabel("Requête SQL")).toHaveText("select nom, surface from parcs");
});

test("une erreur SQL affiche le message du serveur et conserve le texte dans l'éditeur", async ({
  page,
}) => {
  await mockCore(page);
  await mockMe(page, ANALYST_ME);
  await page.route("https://core.test/v1/analytics/sql", async (route) => {
    await route.fulfill({
      status: 400,
      json: {
        errors: [{ field: "sql", code: "sql_error", message: "Parser Error: syntax error" }],
      },
    });
  });

  await page.goto("/analytics/sql");
  await page.getByLabel("Requête SQL").fill("select * fro parcs");
  await page.getByRole("button", { name: "Exécuter" }).click();
  await expect(page.getByRole("alert")).toHaveText("Parser Error: syntax error");
  // Tâche 25 (D54a) : idem, contenteditable — `toHaveText`, pas `toHaveValue`.
  await expect(page.getByLabel("Requête SQL")).toHaveText("select * fro parcs");
});

test("un utilisateur non-analyste ne voit pas le lien SQL Lab et reçoit un message d'accès refusé", async ({
  page,
}) => {
  await mockCore(page);
  let sqlCalled = false;
  await page.route("https://core.test/v1/analytics/sql", async (route) => {
    sqlCalled = true;
    await fulfillTyped(route, "/v1/analytics/sql", "post", {
      columns: [],
      rows: [],
      truncated: false,
      asOf: {},
    });
  });

  await page.goto("/analytics/sql");
  await expect(page.getByRole("alert")).toHaveText("Accès réservé aux analystes.");
  expect(await page.getByRole("link", { name: "SQL Lab" }).count()).toBe(0);
  expect(sqlCalled).toBe(false);
});
