// SPDX-License-Identifier: Apache-2.0
//
// T01 : régression visuelle (toHaveScreenshot) sur 15 pages et 10 widgets, seuil par zone.
// Une page = deux zones : le chrome (TopBar/DomainBar/StatusBar, <main> masqué, seuil strict)
// et le contenu (<main>, toiles masquées). Les toiles WebGL (carte) sont toujours masquées ;
// les toiles ECharts ont leur propre zone, plus tolérante (anticrénelage du texte sur toile).
// Hors de `npm run e2e` : les références (e2e/visual-regression.spec.ts-snapshots/) sont
// générées dans l'image Playwright épinglée (job CI shell-visual), seul environnement où les
// polices de repli et l'anticrénelage sont garantis identiques. Après un changement d'UI
// VOULU : `scripts/e2e-visual-docker.sh --update-snapshots`, puis relire les PNG du diff.
import { test, expect, type Locator, type Page } from "@playwright/test";
import { ADMIN_ME, ANALYST_ME, configRead, mockCollection, mockCore, mockMe } from "./mocks";
import { fulfillRaw, fulfillTyped } from "./typedRoute";

// Seuils par zone : `ratio` = part maximale de pixels différents ; `pixel` = écart de couleur
// (YIQ, 0-1) au-delà duquel un pixel compte comme différent. Le défaut Playwright (0.2) laisse
// passer une dérive de jeton de couleur (falsification T01 : --gs-rule #cfd8d6 -> #b0bcba
// invisible à 0.2, rouge à 0.08).
export const ZONES = {
  chrome: { ratio: 0.002, pixel: 0.08 },
  contenu: { ratio: 0.01, pixel: 0.08 },
  widget: { ratio: 0.01, pixel: 0.08 },
  graphique: { ratio: 0.03, pixel: 0.15 },
} as const;
type Zone = keyof typeof ZONES;

test.use({ viewport: { width: 1280, height: 800 } });

async function shot(target: Locator | Page, name: string, zone: Zone, mask: Locator[] = []) {
  await expect(target).toHaveScreenshot(`${name}-${zone}.png`, {
    maxDiffPixelRatio: ZONES[zone].ratio,
    threshold: ZONES[zone].pixel,
    mask,
    animations: "disabled",
    caret: "hide",
  });
}

// Déterminisme : heure figée (dates relatives), fond de carte externe coupé, et toute route
// cœur non mockée répond 404 au lieu d'un échec réseau (la bannière d'injoignabilité
// apparaîtrait sinon selon la course). Enregistrée AVANT mockCore : priorité la plus basse.
async function stabilize(page: Page) {
  await page.clock.setFixedTime(new Date("2026-06-01T10:00:00Z"));
  await page.route("https://core.test/**", (r) =>
    // hors-contrat-openapi : filet 404 de toute route non mockée, aucune réponse attendue
    fulfillRaw(r, { status: 404, json: { detail: "non mocké" } }),
  );
  await page.route("https://demotiles.maplibre.org/**", (r) => r.abort());
  await mockCore(page);
}

const ETL_INSTANCE = (page: Page) =>
  page.route("https://core.test/v1/instance", (r) =>
    fulfillTyped(r, "/v1/instance", "get", { readOnly: false, etlEnabled: true }),
  );

const PIPELINE_OPS = (page: Page) =>
  page.route("https://core.test/v1/pipelines/ops", (r) =>
    fulfillTyped(r, "/v1/pipelines/ops", "get", {
      "reader.collection": {
        kind: "reader",
        paramsSchema: { properties: { collectionId: { type: "string", format: "collection-id" } } },
      },
      "writer.collection": {
        kind: "writer",
        paramsSchema: { properties: { collectionId: { type: "string", format: "collection-id" } } },
      },
    }),
  );

interface PageCase {
  name: string;
  url: string;
  setup?: (page: Page) => Promise<unknown>;
  ready: (page: Page) => Locator;
}

const PAGES: PageCase[] = [
  { name: "catalogue", url: "/", ready: (p) => p.getByRole("heading", { name: "Alpha" }) },
  { name: "fiche-item", url: "/items/1", ready: (p) => p.getByRole("heading", { name: "Alpha" }) },
  {
    name: "editeur-carte",
    url: "/maps/map-1",
    ready: (p) => p.locator("canvas.maplibregl-canvas").first(),
  },
  { name: "builder-app", url: "/apps/1/edit", ready: (p) => p.getByText("Titre version 2") },
  { name: "app-execution", url: "/apps/1", ready: (p) => p.getByText("Titre version 2") },
  {
    name: "donnees",
    url: "/data",
    // Les actions d'en-tête arrivent après le titre (droits chargés) : sans cette attente,
    // la capture du chrome alternait avec et sans boutons (vu dans l'image Playwright).
    ready: (p) => p.getByRole("button", { name: "Importer un XLSForm" }),
  },
  {
    name: "creer",
    url: "/create",
    ready: (p) => p.getByRole("heading", { level: 1, name: "Créer" }),
  },
  {
    name: "sql-lab",
    url: "/analytics/sql",
    setup: (p) => mockMe(p, ANALYST_ME),
    ready: (p) => p.getByRole("heading", { name: "SQL Lab" }),
  },
  {
    name: "admin-collections",
    url: "/admin/collections",
    setup: async (p) => {
      await mockMe(p, ADMIN_ME);
      await p.route("https://core.test/v1/collections/candidates", (r) =>
        fulfillTyped(r, "/v1/collections/candidates", "get", { candidates: [] }),
      );
      await p.route("https://core.test/v1/collections*", (r) =>
        fulfillTyped(r, "/v1/collections", "get", { collections: [mockCollection()] }),
      );
    },
    ready: (p) => p.getByText("Points d'intérêt"),
  },
  {
    name: "admin-conformite",
    url: "/admin/compliance",
    setup: (p) =>
      mockMe(p, { ...ADMIN_ME, privileges: [...ADMIN_ME.privileges, "compliance.manage"] }),
    ready: (p) => p.getByText("Purger toutes les données du tenant"),
  },
  {
    name: "parametres",
    url: "/settings",
    ready: (p) => p.getByRole("link", { name: "Général →" }),
  },
  {
    name: "rapport-nouveau",
    url: "/reports/new",
    ready: (p) => p.getByRole("heading", { name: "Programmer un rapport" }),
  },
  {
    name: "requete-visuelle",
    url: "/pipelines/new/visual",
    setup: ETL_INSTANCE,
    ready: (p) => p.getByRole("heading", { name: "Nouvelle requête visuelle" }),
  },
  {
    name: "pipeline-nouveau",
    url: "/pipelines/new",
    setup: async (p) => {
      await ETL_INSTANCE(p);
      await PIPELINE_OPS(p);
    },
    ready: (p) => p.getByRole("heading", { name: "Pipeline" }),
  },
  {
    name: "declaration-accessibilite",
    url: "/accessibilite",
    ready: (p) => p.getByRole("heading", { level: 1 }),
  },
];

test.describe("régression visuelle — pages", () => {
  for (const c of PAGES) {
    test(c.name, async ({ page }) => {
      await stabilize(page);
      await c.setup?.(page);
      await page.goto(c.url);
      await expect(c.ready(page).first()).toBeVisible();
      await expect(page.getByText("Chargement…")).toHaveCount(0);
      const main = page.locator("#main-content");
      const canvases = page.locator("canvas");
      // Pages hors AppLayout (app en exécution, déclaration d'accessibilité) : pas de chrome,
      // la page entière est la zone de contenu.
      if ((await main.count()) === 0) return shot(page, c.name, "contenu", [canvases]);
      await shot(page, c.name, "chrome", [main]);
      await shot(main, c.name, "contenu", [canvases]);
    });
  }
});

// --- Widgets : une app en exécution, un widget par ligne de la grille (data-row). ---
const VILLES = [
  ["Lille", "Nord", "moyenne", 236],
  ["Paris", "Nord", "grande", 2133],
  ["Nantes", "Ouest", "moyenne", 320],
  ["Lyon", "Est", "grande", 522],
  ["Bordeaux", "Ouest", "moyenne", 261],
  ["Marseille", "Sud", "grande", 873],
] as const;

const WIDGETS: Array<{ widget: string; h: number; props: Record<string, unknown>; zone: Zone }> = [
  { widget: "text", h: 1, props: { text: "Bilan des villes" }, zone: "widget" },
  { widget: "button", h: 1, props: { label: "Voir le détail", href: "" }, zone: "widget" },
  {
    widget: "hero",
    h: 3,
    props: { title: "Observatoire", subtitle: "Population urbaine", align: "left" },
    zone: "widget",
  },
  {
    widget: "richSection",
    h: 2,
    props: { markdown: "## Méthode\n\nDonnées **INSEE** arrondies au millier." },
    zone: "widget",
  },
  { widget: "list", h: 4, props: { dataSourceId: "villes", titleField: "nom" }, zone: "widget" },
  { widget: "table", h: 5, props: { dataSourceId: "villes", pageSize: 10 }, zone: "widget" },
  {
    widget: "indicator",
    h: 2,
    props: { dataSourceId: "villes", agg: "sum", field: "population", label: "Population" },
    zone: "widget",
  },
  {
    widget: "chart",
    h: 5,
    props: {
      dataSourceId: "villes",
      chartType: "bar",
      categoryField: "nom",
      valueField: "population",
      title: "Population par ville",
    },
    zone: "graphique",
  },
  {
    widget: "pivot",
    h: 4,
    props: {
      dataSourceId: "villes",
      encodings: { rows: "region", columns: "taille" },
      title: "Régions",
    },
    zone: "widget",
  },
  {
    widget: "tabs",
    h: 2,
    props: {
      tabs: [
        { id: "t1", label: "Synthèse", items: [] },
        { id: "t2", label: "Détail", items: [] },
      ],
    },
    zone: "widget",
  },
];

async function mockWidgetsApp(page: Page) {
  let y = 0;
  const items = WIDGETS.map((w, i) => {
    const item = { id: `w${i}`, widget: w.widget, x: 0, y, w: 12, h: w.h, props: w.props };
    y += w.h;
    return item;
  });
  await page.route("https://core.test/v1/configs/by-item/1*", (r) =>
    fulfillTyped(
      r,
      "/v1/configs/by-item/{item_id}",
      "get",
      configRead({
        id: "cfg-1",
        itemId: "1",
        kind: "app",
        config: {
          kind: "app",
          theme: {},
          messages: [],
          dataSources: [
            {
              id: "villes",
              type: "static",
              service: "core",
              layer: "",
              query: {
                records: VILLES.map(([nom, region, taille, population], i) => ({
                  id: i + 1,
                  properties: { nom, region, taille, population },
                })),
              },
            },
          ],
          layout: { type: "grid", breakpoints: {}, items },
        },
      }),
    ),
  );
  return items;
}

test.describe("régression visuelle — widgets", () => {
  test.use({ viewport: { width: 1280, height: 2400 } });

  test("10 widgets en exécution", async ({ page }) => {
    await stabilize(page);
    const items = await mockWidgetsApp(page);
    await page.goto("/apps/1");
    await expect(page.getByText("Bilan des villes")).toBeVisible();
    await expect(page.getByText("Chargement…")).toHaveCount(0);
    for (const [i, w] of WIDGETS.entries()) {
      const cell = page.locator(`[data-row="${items[i].y}"]`).first();
      await expect(cell).toBeVisible();
      await shot(cell, `widget-${w.widget}`, w.zone);
    }
  });
});
