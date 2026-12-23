// SPDX-License-Identifier: Apache-2.0
//
// F07 (V11) : le second compte ouvre sur téléphone le tableau de bord partagé tel que le cœur
// le dérive d'une carte (`core/app/starter/derive.py` : indicateurs, filtre, graphique, carte,
// tableau). Projet Playwright `mobile-touch` (iPhone 13, 390 px, tactile, chromium).
// Gestes multi-points via `Input.dispatchTouchEvent` (mêmes limites que `touch-map.spec.ts`).
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { expect, test, type CDPSession, type Page } from "@playwright/test";
import { mockCore, mockMe, mockWowStarter, READER_ME } from "./mocks";
import { fulfillMvtTile, fulfillTyped } from "./typedRoute";

const TILE = readFileSync(fileURLToPath(new URL("./fixtures/world-tile.mvt", import.meta.url)));

const w = (
  id: string,
  widget: string,
  x: number,
  y: number,
  ww: number,
  h: number,
  props = {},
) => ({
  id,
  widget,
  x,
  y,
  w: ww,
  h,
  props: { dataSourceId: "ds", ...props },
});

// Même forme que la sortie de `derive_dashboard` (positions comprises).
const DERIVED = {
  version: 1,
  kind: "dashboard",
  theme: {},
  messages: [],
  dataSources: [{ id: "ds", type: "features", service: "core", layer: "villes", query: {} }],
  layout: {
    type: "grid",
    breakpoints: {},
    items: [
      w("kpi-count", "indicator", 0, 0, 3, 2, { agg: "count", field: "", label: "Nombre" }),
      w("kpi-sum", "indicator", 3, 0, 3, 2, { agg: "sum", field: "pop", label: "Total pop" }),
      w("filter", "selectFilter", 6, 0, 3, 2, { field: "region" }),
      w("chart", "chart", 6, 2, 6, 4, {
        chartType: "bar",
        categoryField: "region",
        valueField: "",
      }),
      w("map", "map", 0, 2, 6, 6, { mapItemId: "map-1" }),
      w("table", "table", 0, 8, 12, 4),
    ],
  },
};

async function openShared(page: Page) {
  await mockCore(page);
  await mockWowStarter(page);
  await mockMe(page, READER_ME);
  const tiles = new Set<string>();
  await page.route("https://core.test/**/collections/communes/tiles/**", (route) => {
    tiles.add(new URL(route.request().url()).pathname.split("/tiles/")[1]);
    return fulfillMvtTile(route, "/v1/collections/{collection_id}/tiles/{z}/{x}/{y}.mvt", TILE);
  });
  await page.route("https://core.test/**/configs/by-item/dash-wow*", (r) =>
    fulfillTyped(r, "/v1/configs/by-item/{item_id}", "get", {
      id: "cfg-dash-wow",
      itemId: "dash-wow",
      kind: "dashboard",
      version: 1,
      config: DERIVED,
    } as never),
  );
  await page.route("https://core.test/**/collections/villes/schema", (route) =>
    fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "villes",
      pk: "id",
      geometry: { column: "geometry", type: "Point", srid: 4326 },
      fields: [
        { name: "region", type: "string" },
        { name: "pop", type: "integer" },
      ],
    }),
  );
  await page.route("https://core.test/v1/schemas/widgets", (route) =>
    fulfillTyped(route, "/v1/schemas/widgets", "get", { widgets: {}, manifests: {} }),
  );
  await page.goto("/apps/dash-wow");
  await expect(
    page.getByRole("heading", { level: 1, name: "Chantiers — tableau de bord" }),
  ).toBeVisible();
  const canvas = page.locator("canvas.maplibregl-canvas").first();
  await expect(canvas).toBeVisible();
  await expect.poll(() => tiles.size).toBeGreaterThan(0);
  return { canvas, tiles };
}

type Pt = { x: number; y: number };
async function touch(cdp: CDPSession, type: "touchStart" | "touchMove" | "touchEnd", pts: Pt[]) {
  await cdp.send("Input.dispatchTouchEvent", {
    type,
    touchPoints: type === "touchEnd" ? [] : pts.map((p, id) => ({ ...p, id })),
  });
}
async function gesture(cdp: CDPSession, from: Pt[], to: Pt[], steps = 12) {
  await touch(cdp, "touchStart", from);
  for (let k = 1; k <= steps; k++) {
    const f = k / steps;
    await touch(
      cdp,
      "touchMove",
      from.map((p, i) => ({ x: p.x + (to[i].x - p.x) * f, y: p.y + (to[i].y - p.y) * f })),
    );
  }
  await touch(cdp, "touchEnd", []);
}

/** Décalage vertical cumulé de tous les conteneurs défilants (page comprise). */
function scrollOffset(page: Page) {
  return page.evaluate(() => {
    let sum = window.scrollY;
    for (const el of document.querySelectorAll<HTMLElement>("*")) sum += el.scrollTop;
    return sum;
  });
}

test.describe("tableau de bord partagé ouvert sur téléphone (F07, V11)", () => {
  test("les widgets s'empilent pleine largeur, sans défilement horizontal", async ({ page }) => {
    await openShared(page);
    await expect(page.getByText("Nombre")).toBeVisible();
    const vw = page.viewportSize()!.width;
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBeLessThanOrEqual(1);
    for (const id of ["kpi-count", "kpi-sum", "filter", "chart", "map", "table"]) {
      const box = (await page.locator(`[data-widget-id="${id}"]`).boundingBox())!;
      expect(box, id).not.toBeNull();
      expect(box.x, id).toBeGreaterThanOrEqual(0);
      expect(box.x + box.width, id).toBeLessThanOrEqual(vw + 1);
      expect(box.width, id).toBeGreaterThan(vw * 0.75);
    }
  });

  test("un doigt sur la carte fait défiler le tableau de bord, pas la carte", async ({ page }) => {
    const { canvas } = await openShared(page);
    await canvas.scrollIntoViewIfNeeded();
    const box = (await canvas.boundingBox())!;
    const before = await scrollOffset(page);
    const cdp = await page.context().newCDPSession(page);
    const cx = box.x + box.width / 2;
    const cy = box.y + box.height / 2;
    await gesture(cdp, [{ x: cx, y: cy + 80 }], [{ x: cx, y: cy - 80 }]);
    await expect.poll(() => scrollOffset(page)).toBeGreaterThan(before + 40);
    // MapLibre explique le geste attendu, en français.
    await expect(page.getByText("Utilisez deux doigts pour déplacer la carte")).toBeAttached();
  });

  test("deux doigts pincent la carte (zoom)", async ({ page }) => {
    const { canvas, tiles } = await openShared(page);
    await canvas.scrollIntoViewIfNeeded();
    const box = (await canvas.boundingBox())!;
    const zooms = () => new Set([...tiles].map((t) => t.split("/")[0]));
    const before = zooms();
    const cdp = await page.context().newCDPSession(page);
    const cx = box.x + box.width / 2;
    const cy = box.y + box.height / 2;
    await expect(async () => {
      await gesture(
        cdp,
        [
          { x: cx - 20, y: cy },
          { x: cx + 20, y: cy },
        ],
        [
          { x: cx - box.width / 3, y: cy },
          { x: cx + box.width / 3, y: cy },
        ],
        16,
      );
      await expect
        .poll(() => [...zooms()].some((z) => !before.has(z)), { timeout: 4000 })
        .toBe(true);
    }).toPass({ timeout: 24_000 });
  });

  test("un tap sur une entité ouvre son popup", async ({ page }) => {
    const { canvas } = await openShared(page);
    await canvas.scrollIntoViewIfNeeded();
    const box = (await canvas.boundingBox())!;
    const popup = page.getByRole("dialog", { name: "Attributs de l'entité" });
    // Fixture tuilée à zoom 0 dans un cadre 382×252 : une entité couvre ce point, hors des
    // commandes (relevé au clic souris sur une grille 9×9) ; on retape le temps du rendu.
    const hit = { x: box.width / 10, y: box.height / 2 };
    await expect(async () => {
      await canvas.tap({ position: hit });
      await expect(popup).toBeVisible({ timeout: 300 });
    }).toPass({ timeout: 15_000 });
  });

  test("la liste d'entités et la barre de mesure ne se recouvrent pas", async ({ page }) => {
    await openShared(page);
    const list = (await page.getByRole("button", { name: "Entités de la vue" }).boundingBox())!;
    const tools = (await page.getByRole("button", { name: "Mesurer" }).boundingBox())!;
    const overlap =
      list.x < tools.x + tools.width &&
      tools.x < list.x + list.width &&
      list.y < tools.y + tools.height &&
      tools.y < list.y + list.height;
    expect(overlap).toBe(false);
    // …et laissent le centre de la carte au doigt (pincement, tap).
    const box = (await page.locator("canvas.maplibregl-canvas").first().boundingBox())!;
    const atCenter = await page.evaluate(
      ([x, y]) => document.elementFromPoint(x, y)?.tagName,
      [box.x + box.width / 2, box.y + box.height / 2],
    );
    expect(atCenter).toBe("CANVAS");
  });
});
