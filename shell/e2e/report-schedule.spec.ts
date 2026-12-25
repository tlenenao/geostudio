// shell/e2e/report-schedule.spec.ts
// SPDX-License-Identifier: Apache-2.0
import { test, expect } from "@playwright/test";
import { mockCore, configRead, itemRead, type ConfigInput } from "./mocks";
import { fulfillTyped } from "./typedRoute";

// SP-17b — depuis "Mes vues", programmer un rapport PDF hebdomadaire sur un
// signet existant, avec un webhook comme canal ; l'historique des
// exécutions affiche un run "Terminé" avec un lien de téléchargement.
test("programmer un rapport sur un signet, voir son historique d'exécutions", async ({ page }) => {
  await mockCore(page);

  // ReportSchedule est conditionné à la capacité export (revue finale
  // SP-17b, I3) : l'entrée « Programmer un rapport » ne s'affiche que si
  // GET /instance annonce exportEnabled, et le cœur refuse la création en 403
  // sinon. Le défaut de mockCore ne porte que readOnly.
  await page.route("https://core.test/v1/instance", async (route) => {
    await fulfillTyped(route, "/v1/instance", "get", {
      readOnly: false,
      etlEnabled: false,
      exportEnabled: true,
    });
  });

  await page.route("https://core.test/**/items*", async (route) => {
    const url = new URL(route.request().url());
    if (url.searchParams.get("type") !== "bookmark") return route.fallback();
    await fulfillTyped(route, "/v1/items", "get", {
      items: [
        itemRead({
          pk: "bookmark-1",
          resourceType: "bookmark",
          title: "Récents 2026",
          abstract: "",
          owner: "mockuser",
          thumbnailUrl: null,
          date: "2026-01-01",
          configId: "cfg-bookmark",
          isPublished: false,
        }),
      ],
      total: 1,
      page: 1,
      pageSize: 12,
    });
  });

  let createdReportConfig: unknown = null;
  await page.route("https://core.test/**/configs", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    const body = route.request().postDataJSON();
    if (body?.config?.kind === "report") {
      createdReportConfig = body;
      await fulfillTyped(
        route,
        "/v1/configs",
        "post",
        configRead({ id: "cfg-report", kind: "report", itemId: "report-1", config: body.config }),
        201,
      );
      return;
    }
    return route.fallback();
  });
  await page.route("https://core.test/**/configs/by-item/report-1", async (route) => {
    await fulfillTyped(
      route,
      "/v1/configs/by-item/{item_id}",
      "get",
      configRead({
        id: "cfg-report",
        itemId: "report-1",
        kind: "report",
        config: (createdReportConfig as { config: ConfigInput } | null)?.config ?? {
          kind: "report",
          report: {
            format: "pdf",
            bookmarkItemId: "bookmark-1",
            refreshPolicy: { timezone: "UTC", enabled: true, cron: "0 8 * * MON" },
            channels: [{ kind: "webhook", url: "https://example.test/hook" }],
          },
        },
      }),
    );
  });
  await page.route("https://core.test/**/reports/report-1/runs*", async (route) => {
    await fulfillTyped(route, "/v1/reports/{item_id}/runs", "get", [
      {
        id: "run-1",
        status: "done",
        resultUrl: "https://s3.test/renders/run-1.pdf",
        error: null,
        notifiedAt: "2026-08-09T08:00:05Z",
        createdAt: "2026-08-09T08:00:00Z",
      },
    ]);
  });

  await page.goto("/bookmarks");
  await expect(page.getByText("Récents 2026")).toBeVisible();

  await page.getByRole("button", { name: "Actions" }).click();
  await page.getByRole("menuitem", { name: "Programmer un rapport" }).click();
  await expect(page).toHaveURL(/\/reports\/new$/);

  await page.getByLabel("URL du webhook").fill("https://example.test/hook");
  await page.getByRole("button", { name: "Enregistrer" }).click();
  await expect(page).toHaveURL(/\/reports\/report-1\/edit$/);

  expect(createdReportConfig).not.toBeNull();
  expect(createdReportConfig).toMatchObject({
    config: {
      kind: "report",
      report: {
        bookmarkItemId: "bookmark-1",
        channels: [{ kind: "webhook", url: "https://example.test/hook" }],
      },
    },
  });

  await expect(page.getByText("Terminé")).toBeVisible();
  await expect(page.getByRole("link", { name: "Télécharger" })).toHaveAttribute(
    "href",
    "https://s3.test/renders/run-1.pdf",
  );
});

// REV-362 : un rapport sans bookmark ne s'enregistre pas.
test("l'éditeur de rapport exige un bookmark avant d'enregistrer", async ({ page }) => {
  await mockCore(page);
  await page.route("https://core.test/v1/instance", async (route) => {
    await fulfillTyped(route, "/v1/instance", "get", {
      readOnly: false,
      etlEnabled: false,
      exportEnabled: true,
    });
  });
  await page.route("https://core.test/**/items*", async (route) => {
    const url = new URL(route.request().url());
    if (url.searchParams.get("type") !== "bookmark") return route.fallback();
    await fulfillTyped(route, "/v1/items", "get", {
      items: [
        itemRead({
          pk: "bookmark-1",
          resourceType: "bookmark",
          title: "Récents 2026",
          abstract: "",
          owner: "mockuser",
          thumbnailUrl: null,
          date: "2026-01-01",
          configId: "cfg-bookmark",
          isPublished: false,
        }),
      ],
      total: 1,
      page: 1,
      pageSize: 100,
    });
  });

  await page.goto("/reports/new");
  await page.getByLabel("URL du webhook").fill("https://example.test/hook");
  await expect(page.getByRole("button", { name: "Enregistrer" })).toBeDisabled();
  await expect(page.getByText("Choisissez un bookmark pour pouvoir enregistrer.")).toBeVisible();

  await page.getByLabel("Vue ciblée").selectOption("bookmark-1");
  await expect(page.getByRole("button", { name: "Enregistrer" })).toBeEnabled();
});
