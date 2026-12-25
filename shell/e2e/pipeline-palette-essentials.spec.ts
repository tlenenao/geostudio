// SPDX-License-Identifier: Apache-2.0
import { test, expect } from "@playwright/test";
import { mockCore } from "./mocks";
import { fulfillTyped } from "./typedRoute";

const CATALOG = {
  "reader.collection": {
    kind: "reader",
    essential: true,
    paramsSchema: {
      properties: { collectionId: { type: "string", format: "collection-id" } },
      required: ["collectionId"],
    },
  },
  "transform.filter": {
    kind: "transform",
    essential: true,
    paramsSchema: { properties: {}, required: [] },
  },
  "transform.triangulate": {
    kind: "transform",
    essential: false,
    paramsSchema: { properties: {}, required: [] },
  },
};

test("la palette s'ouvre sur les Essentiels et déplie tout le catalogue", async ({ page }) => {
  await mockCore(page);
  await page.route("https://core.test/v1/instance", (r) =>
    fulfillTyped(r, "/v1/instance", "get", { readOnly: false, etlEnabled: true }),
  );
  await page.route("https://core.test/v1/pipelines/ops", (r) =>
    fulfillTyped(r, "/v1/pipelines/ops", "get", CATALOG),
  );
  await page.goto("/pipelines/new");
  await expect(page.getByRole("heading", { name: "Essentiels" })).toBeVisible();
  await expect(page.getByRole("button", { name: "transform.triangulate" })).toHaveCount(0);
  await page.getByRole("button", { name: /Toutes les opérations/ }).click();
  await expect(page.getByRole("button", { name: "transform.triangulate" })).toBeVisible();
});
