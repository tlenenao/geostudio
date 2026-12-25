// SPDX-License-Identifier: Apache-2.0
//
// Audit d'accessibilité automatisé (axe-core), SP-57a volet 5.2 (GAP-14).
// Échantillon élargi (REV-178) : les 9 pages d'origine, une par famille de
// layout du triptyque (SP-30) + une page publique, complétées par 8 pages
// jusqu'ici hors échantillon — l'édition d'item par type non encore
// couverte (Dataset + Alertes, Rapport, Requête visuelle — Pipeline l'était
// déjà via PipelineBuilderPage) et les familles Administration restées
// hors échantillon (Extensions, Infrastructure, Rôles, Utilisateurs,
// Moissonnage — seule CollectionsAdminPage l'était). Reste un choix de
// portée assumé, pas l'exhaustivité du catalogue de routes (spec §3.2,
// REV-178) : une quarantaine de tests (pages, thèmes clair/sombre) sur >100
// routes. Chaque violation critical/serious non exclue explicitement
// ci-dessous fait échouer le test. Les violations moderate/minor ne le font
// pas (dette connue) mais ne sont jamais silencieuses : elles sont jointes
// au rapport Playwright (pièce jointe `axe-moderate-minor-<page>.json`) et
// ajoutées en annotation du test.
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { test, expect, type Page } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { fulfillTyped } from "./typedRoute";
import {
  WIDGET_ORIGIN,
  ADMIN_ME,
  ANALYST_ME,
  mockCollection,
  mockCore,
  mockFormApp,
  mockItemDetail,
  mockCopilotTurn,
  mockMe,
  configRead,
  itemRead,
} from "./mocks";

// Violations `critical`/`serious` dont la correction dépasserait le budget de
// cette tâche (spec §3.3), exclusion volontaire et documentée — chaque entrée nomme la
// règle axe-core, un extrait de sélecteur cible (sous-chaîne, pas un match
// exact — axe-core émet des sélecteurs CSS complets), et la raison. Jamais
// une désactivation globale de la règle : seules ces occurrences précises
// sont filtrées.
interface Exclusion {
  // Page où l'exclusion s'applique — omis (undefined) pour une exclusion
  // valable sur toutes les pages de l'échantillon (ex. le chrome partagé
  // StatusBar/TriptychLayout, rendu identique partout).
  page?: string;
  rule: string;
  // Sous-chaîne cherchée dans failureSummary/html du nœud (axe-core) — pas
  // un sélecteur CSS : le même token de couleur ressort sous des sélecteurs
  // différents selon la page (StatusBar, LayersPanel, …), le identifier par
  // sa valeur de couleur plutôt que par un chemin DOM particulier.
  nodeIncludes: string;
  reason: string;
}

const EXCLUSIONS: Exclusion[] = [];

async function runAxeAudit(page: Page, pageName: string) {
  const results = await new AxeBuilder({ page }).analyze();
  // UX-14 / WCAG 2.5.8 : la règle target-size (24 px) est désactivée par défaut dans axe-core,
  // elle est jouée explicitement sur chaque page de l'échantillon.
  const targets = await new AxeBuilder({ page }).withRules(["target-size"]).analyze();
  const relevant = [...results.violations, ...targets.violations].filter(
    (v) => v.impact === "critical" || v.impact === "serious",
  );
  // Violations non bloquantes (moderate/minor) : rendues visibles, pas ignorées.
  const advisory = [...results.violations, ...targets.violations].filter(
    (v) => v.impact !== "critical" && v.impact !== "serious",
  );
  if (advisory.length > 0) {
    const info = test.info();
    info.annotations.push({
      type: "axe-moderate-minor",
      description: `${pageName}: ${advisory.map((v) => `${v.id} (${v.impact}) x${v.nodes.length}`).join(", ")}`,
    });
    await info.attach(`axe-moderate-minor-${pageName}.json`, {
      body: JSON.stringify(
        advisory.map((v) => ({
          id: v.id,
          impact: v.impact,
          help: v.help,
          targets: v.nodes.map((n) => n.target),
        })),
        null,
        2,
      ),
      contentType: "application/json",
    });
  }
  const unexcluded = relevant.filter((v) => {
    const excludedForThisPage = EXCLUSIONS.filter(
      (e) => (e.page === undefined || e.page === pageName) && e.rule === v.id,
    );
    if (excludedForThisPage.length === 0) return true;
    const remainingNodes = v.nodes.filter((n) => {
      const haystack = `${n.failureSummary ?? ""} ${n.html}`;
      return !excludedForThisPage.some((e) => haystack.includes(e.nodeIncludes));
    });
    if (remainingNodes.length > 0) {
      v.nodes = remainingNodes;
      return true;
    }
    return false;
  });

  expect(
    unexcluded,
    unexcluded
      .map((v) => `${v.id} (${v.impact}): ${v.help} — ${v.nodes.map((n) => n.target).join(" | ")}`)
      .join("\n"),
  ).toEqual([]);
}

// Pipeline pipe-1 (1 reader -> 1 writer) et ses métadonnées d'opérations : partagé
// entre l'audit clair et l'audit sombre de l'éditeur de pipeline.
async function mockPipelineEditor(page: Page) {
  await mockCore(page);
  await page.route("https://core.test/v1/instance", async (route) => {
    await fulfillTyped(route, "/v1/instance", "get", { readOnly: false, etlEnabled: true });
  });
  await page.route("https://core.test/v1/pipelines/ops", async (route) => {
    await fulfillTyped(route, "/v1/pipelines/ops", "get", {
      "reader.collection": {
        kind: "reader",
        paramsSchema: {
          properties: { collectionId: { type: "string", format: "collection-id" } },
          required: ["collectionId"],
        },
      },
      "writer.collection": {
        kind: "writer",
        paramsSchema: {
          properties: { collectionId: { type: "string", format: "collection-id" } },
          required: ["collectionId"],
        },
      },
    });
  });
  await page.route("https://core.test/v1/collections*", async (route) => {
    await fulfillTyped(route, "/v1/collections", "get", {
      collections: [mockCollection({ id: "villes", title: "Villes", tableName: "villes" })],
    });
  });
  await page.route("https://core.test/v1/configs/by-item/pipe-1", async (route) => {
    await fulfillTyped(
      route,
      "/v1/configs/by-item/{item_id}",
      "get",
      configRead({
        id: "cfg-pipe1",
        itemId: "pipe-1",
        kind: "pipeline",
        config: {
          kind: "pipeline",
          pipeline: {
            nodes: [
              {
                id: "r1",
                kind: "reader",
                op: "reader.collection",
                x: 0,
                y: 0,
                params: { collectionId: "villes" },
                title: "reader.collection",
              },
              {
                id: "w1",
                kind: "writer",
                op: "writer.collection",
                x: 300,
                y: 0,
                params: { collectionId: "villes" },
                title: "writer.collection",
              },
            ],
            edges: [{ id: "e1", from: "r1", to: "w1" }],
          },
        },
      }),
    );
  });
}

test.describe("audit d'accessibilité (axe-core)", () => {
  test("CatalogPage (liste/recherche, layout triptyque standard)", async ({ page }) => {
    await mockCore(page);
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Alpha" })).toBeVisible();
    await runAxeAudit(page, "CatalogPage");
  });

  test("ItemDetailPage (fiche détail)", async ({ page }) => {
    await mockCore(page);
    await page.goto("/items/1");
    await expect(page.getByRole("heading", { name: "Alpha" })).toBeVisible();
    await runAxeAudit(page, "ItemDetailPage");
  });

  test("MapEditorPage (éditeur carte — widgets carte, panneaux de symbologie)", async ({
    page,
  }) => {
    await mockCore(page);
    await page.goto("/maps/map-1");
    await expect(page.locator("canvas.maplibregl-canvas").first()).toBeVisible();
    await runAxeAudit(page, "MapEditorPage");
  });

  test("AppBuilderPage (canvas builder — la surface la plus dense en contrôles interactifs)", async ({
    page,
  }) => {
    await mockCore(page);
    await page.goto("/apps/1/edit");
    await expect(page.getByText("Titre version 2")).toBeVisible();
    await runAxeAudit(page, "AppBuilderPage");
  });

  test("PipelineBuilderPage (canvas DAG, un autre type de canvas interactif)", async ({ page }) => {
    await mockPipelineEditor(page);
    await page.goto("/pipelines/pipe-1/edit");
    await expect(page.locator(".react-flow__node").first()).toBeVisible();
    await runAxeAudit(page, "PipelineBuilderPage");
  });

  test("CollectionsAdminPage (famille Administration)", async ({ page }) => {
    await mockCore(page);
    await mockMe(page, ADMIN_ME);
    await page.route("https://core.test/v1/collections/candidates", async (route) => {
      await fulfillTyped(route, "/v1/collections/candidates", "get", { candidates: [] });
    });
    await page.route("https://core.test/v1/collections*", async (route) => {
      await fulfillTyped(route, "/v1/collections", "get", { collections: [mockCollection()] });
    });
    await page.goto("/admin/collections");
    await expect(page.getByText("Points d'intérêt")).toBeVisible();
    await runAxeAudit(page, "CollectionsAdminPage");
  });

  test("SqlLabPage (famille Analytique)", async ({ page }) => {
    await mockCore(page);
    await mockMe(page, ANALYST_ME);
    await page.goto("/analytics/sql");
    await expect(page.getByRole("heading", { name: "SQL Lab" })).toBeVisible();
    await runAxeAudit(page, "SqlLabPage");
  });

  test("NotebookPage (famille Analytique, K01)", async ({ page }) => {
    await mockCore(page);
    await mockMe(page, ANALYST_ME);
    await page.goto("/analytics/notebook");
    await expect(page.getByRole("heading", { name: "Carnet de données" })).toBeVisible();
    await runAxeAudit(page, "NotebookPage");
  });

  test("DataPage (espace Données)", async ({ page }) => {
    await mockCore(page);
    await page.goto("/data");
    await expect(page.getByRole("heading", { level: 1, name: "Données" })).toBeVisible();
    await runAxeAudit(page, "DataPage");
  });

  test("CreatePage (espace Créer)", async ({ page }) => {
    await mockCore(page);
    await page.goto("/create");
    await expect(page.getByRole("heading", { level: 1, name: "Créer" })).toBeVisible();
    await runAxeAudit(page, "CreatePage");
  });

  test("SitePublicPage (page publique, hors authentification)", async ({ page }) => {
    await mockCore(page);
    // Consultation publique directe — pas de flux création+publication
    // (cf. sites-portal-shell.spec.ts) : ces deux routes, enregistrées
    // après mockCore(page), gagnent sur son propre gestionnaire par défaut
    // (non publié) pour ce seul test.
    await page.route("https://core.test/v1/public/sites/*", async (route) => {
      await fulfillTyped(
        route,
        "/v1/public/sites/{slug}",
        "get",
        itemRead({
          pk: "site-1",
          resourceType: "site",
          slug: "mon-portail",
          title: "Mon Portail",
          abstract: "",
          owner: "mockuser",
          thumbnailUrl: null,
          date: "2026-01-01",
          configId: null,
          isPublished: true,
        }),
      );
    });
    await page.route("https://core.test/v1/public/configs/by-item/site-1", async (route) => {
      await fulfillTyped(
        route,
        "/v1/public/configs/by-item/{item_id}",
        "get",
        configRead({
          id: "cfg-site",
          itemId: "site-1",
          kind: "site",
          version: 1,
          config: {
            version: 1,
            kind: "site",
            theme: {},
            dataSources: [],
            layout: {
              type: "grid",
              breakpoints: {},
              items: [
                {
                  id: "t1",
                  widget: "text",
                  x: 0,
                  y: 0,
                  w: 4,
                  h: 2,
                  props: { text: "Bienvenue sur le portail" },
                },
              ],
            },
            messages: [],
            pages: [],
          },
        }),
      );
    });
    await page.goto("/sites/mon-portail");
    await expect(page.getByText("Bienvenue sur le portail")).toBeVisible();
    await runAxeAudit(page, "SitePublicPage");
  });

  test("UsagePage (tableaux/listes denses)", async ({ page }) => {
    await mockCore(page);
    await mockMe(page, ADMIN_ME);
    await page.route("https://core.test/v1/usage/tasks**", async (route) => {
      await route.fulfill({
        json: {
          tasks: [
            {
              id: 1,
              actorId: "u-mock",
              action: "pipeline.run",
              objectType: "pipeline",
              objectId: "p1",
              createdAt: "2026-09-01T00:00:00Z",
            },
          ],
          total: 1,
          page: 1,
          pageSize: 50,
        },
      });
    });
    await page.route("https://core.test/v1/usage/summary**", async (route) => {
      await route.fulfill({
        json: { byActor: [{ actorId: "u-mock", count: 1 }], byResource: [] },
      });
    });
    await page.goto("/activity");
    await expect(page.getByText("Tâches du tenant")).toBeVisible();
    await runAxeAudit(page, "UsagePage");
  });

  // --- Échantillon élargi (REV-178) ------------------------------------

  test("DatasetEditPage (édition d'un dataset partagé, alertes incluses)", async ({ page }) => {
    await mockCore(page);
    // Host-scoped (jamais "**/items*") : le shell a lui-même une route
    // client "/items/dataset-a11y" via ItemDetailPage — même rationale que
    // "/items/1"/"/items/9" documentée dans mocks.ts.
    await page.route("https://core.test/v1/items/dataset-a11y", async (route) => {
      await fulfillTyped(
        route,
        "/v1/items/{item_id}",
        "get",
        itemRead({
          pk: "dataset-a11y",
          resourceType: "dataset",
          title: "Points d'intérêt (partagé)",
          abstract: "",
          owner: "mockuser",
          thumbnailUrl: null,
          date: "2026-01-01",
          configId: "cfg-dataset-a11y",
          isPublished: false,
          keywords: [],
          permissions: { read: true, write: true, delete: true, share: true, publish: true },
        }),
      );
    });
    await page.route("https://core.test/v1/configs/by-item/dataset-a11y", async (route) => {
      await fulfillTyped(
        route,
        "/v1/configs/by-item/{item_id}",
        "get",
        configRead({
          id: "cfg-dataset-a11y",
          itemId: "dataset-a11y",
          kind: "dataset",
          config: {
            kind: "dataset",
            // "incidents" : collection dont le schéma est déjà mocké par
            // défaut dans mockCore() (mocks.ts) — pas besoin d'un mock de
            // schéma dédié.
            dataset: {
              reactsToExtent: false,
              source: "collection",
              collectionId: "incidents",
              columns: {},
            },
          },
        }),
      );
    });
    // AlertRuleEditor (section « Alertes » de ce panneau, SP-16b) — liste
    // vide, pas de règle existante à afficher.
    await page.route("https://core.test/v1/datasets/dataset-a11y/alerts", async (route) => {
      await fulfillTyped(route, "/v1/datasets/{item_id}/alerts", "get", []);
    });
    await page.route("https://core.test/v1/metadata-catalog", async (route) => {
      await fulfillTyped(route, "/v1/metadata-catalog", "get", {
        licenses: [],
        languages: [],
        frequencies: [],
        inspireThemes: [],
      });
    });
    await page.goto("/datasets/dataset-a11y/edit");
    await expect(
      page.getByRole("heading", { name: "Jeu de données partagé — Points d'intérêt (partagé)" }),
    ).toBeVisible();
    await runAxeAudit(page, "DatasetEditPage");
  });

  test("ReportEditPage (édition d'un rapport planifié)", async ({ page }) => {
    await mockCore(page);
    await mockItemDetail(page, "report-a11y", {
      resourceType: "report",
      title: "Rapport hebdomadaire",
    });
    await page.route("https://core.test/v1/configs/by-item/report-a11y", async (route) => {
      await fulfillTyped(
        route,
        "/v1/configs/by-item/{item_id}",
        "get",
        configRead({
          id: "cfg-report-a11y",
          itemId: "report-a11y",
          kind: "report",
          config: {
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
    await page.route("https://core.test/v1/reports/report-a11y/runs*", async (route) => {
      await fulfillTyped(route, "/v1/reports/{item_id}/runs", "get", []);
    });
    await page.goto("/reports/report-a11y/edit");
    await expect(page.getByRole("heading", { name: "Modifier le rapport planifié" })).toBeVisible();
    await runAxeAudit(page, "ReportEditPage");
  });

  test("VisualQueryWizardPage (assistant Filtrer→Joindre→Résumer, brouillon)", async ({ page }) => {
    await mockCore(page);
    // P18.12 : la page est gardée par l'indisponibilité ETL, on l'active.
    await page.route("https://core.test/v1/instance", async (route) => {
      await fulfillTyped(route, "/v1/instance", "get", { readOnly: false, etlEnabled: true });
    });
    await page.goto("/pipelines/new/visual");
    await expect(page.getByRole("heading", { name: "Nouvelle requête visuelle" })).toBeVisible();
    await runAxeAudit(page, "VisualQueryWizardPage");
  });

  test("AdminExtensionsPage (famille Administration — extensions)", async ({ page }) => {
    await mockCore(page);
    await mockMe(page, ADMIN_ME);
    // Host-scoped — même rationale que admin-extensions.spec.ts : la route
    // client "/admin/extensions" collisionnerait avec un glob non scopé.
    await page.route("https://core.test/v1/extensions**", async (route) => {
      if (route.request().method() === "PATCH") {
        await route.fulfill({ json: { id: "acme.gauge", enabled: false } });
        return;
      }
      await route.fulfill({
        json: {
          extensions: [
            {
              id: "acme.gauge",
              tag: "gauge-extension-widget",
              label: "Jauge (extension)",
              moduleUrl: "https://example.com/gauge.js",
              props: [],
              events: [],
              actions: [],
              defaultSize: { w: 2, h: 2 },
              permissions: { collections: "all" },
              enabled: true,
            },
          ],
        },
      });
    });
    await page.goto("/admin/extensions");
    await expect(page.getByRole("heading", { name: "Extensions" })).toBeVisible();
    await runAxeAudit(page, "AdminExtensionsPage");
  });

  test("AdminInfrastructurePage (famille Administration — outils protégés)", async ({ page }) => {
    await mockCore(page);
    await mockMe(page, ADMIN_ME);
    await page.route("https://core.test/v1/instance", async (route) => {
      await fulfillTyped(route, "/v1/instance", "get", {
        readOnly: false,
        adminToolsEnabled: true,
      });
    });
    await page.goto("/admin/infrastructure");
    await expect(page.getByRole("heading", { name: "Outils d'infrastructure" })).toBeVisible();
    await runAxeAudit(page, "AdminInfrastructurePage");
  });

  test("RolesAdminPage (famille Administration — rôles à privilèges)", async ({ page }) => {
    await mockCore(page);
    await mockMe(page, ADMIN_ME);
    await page.route("https://core.test/v1/roles", async (route) => {
      if (route.request().method() !== "GET") return route.fallback();
      await fulfillTyped(route, "/v1/roles", "get", [
        {
          id: "role-admin",
          name: "Administrateur",
          slug: "admin",
          isBuiltIn: true,
          privileges: ["admin.roles.manage"],
        },
        {
          id: "role-1",
          name: "Support",
          slug: "support",
          isBuiltIn: false,
          privileges: ["data.view"],
        },
      ]);
    });
    await page.goto("/admin/roles");
    await expect(page.getByRole("heading", { name: "Rôles" })).toBeVisible();
    await runAxeAudit(page, "RolesAdminPage");
  });

  test("UsersAdminPage (famille Administration — utilisateurs)", async ({ page }) => {
    await mockCore(page);
    await mockMe(page, ADMIN_ME);
    await page.route("https://core.test/v1/roles", async (route) => {
      if (route.request().method() !== "GET") return route.fallback();
      await fulfillTyped(route, "/v1/roles", "get", [
        {
          id: "role-admin",
          name: "Administrateur",
          slug: "admin",
          isBuiltIn: true,
          privileges: [],
        },
        { id: "role-reader", name: "Lecteur", slug: "reader", isBuiltIn: true, privileges: [] },
      ]);
    });
    await page.route("https://core.test/v1/users**", async (route) => {
      if (route.request().method() !== "GET") return route.fallback();
      await route.fulfill({
        json: {
          users: [
            { id: "u1", username: "alice", roleSlug: "admin" },
            { id: "u2", username: "bob", roleSlug: "reader" },
          ],
          total: 2,
        },
      });
    });
    await page.goto("/admin/users");
    await expect(page.getByRole("heading", { name: "Utilisateurs" })).toBeVisible();
    await runAxeAudit(page, "UsersAdminPage");
  });

  test("HarvestSourcesAdminPage (famille Administration — moissonnage)", async ({ page }) => {
    await mockCore(page);
    await mockMe(page, ADMIN_ME);
    await page.route("https://core.test/v1/harvest/sources", async (route) => {
      if (route.request().method() !== "GET") return route.fallback();
      await fulfillTyped(route, "/v1/harvest/sources", "get", { sources: [] });
    });
    await page.goto("/admin/harvest");
    await expect(page.getByRole("heading", { name: "Moissonnage" })).toBeVisible();
    await runAxeAudit(page, "HarvestSourcesAdminPage");
  });

  test("AdminWebhooksPage (famille Administration — webhooks sortants)", async ({ page }) => {
    await mockCore(page);
    await mockMe(page, ADMIN_ME);
    await page.route("https://core.test/v1/webhooks", async (route) => {
      if (route.request().method() !== "GET") return route.fallback();
      await fulfillTyped(route, "/v1/webhooks", "get", []);
    });
    await page.goto("/admin/webhooks");
    await expect(page.getByRole("heading", { name: "Webhooks sortants" })).toBeVisible();
    await runAxeAudit(page, "AdminWebhooksPage");
  });

  // --- Tâche 7/SP-C2 (D43) : routes jusqu'ici non auditées, fixture triviale
  // (déjà mockée ailleurs par mockCore()/mocks.ts, ou réutilisant une
  // fixture d'une autre spec E2E telle quelle). -----------------------------

  test("BookmarksRoute (CatalogPage filtré sur les signets, état vide)", async ({ page }) => {
    await mockCore(page);
    await page.goto("/?tab=views");
    await expect(page.getByText("Aucune vue enregistrée pour l'instant")).toBeVisible();
    await runAxeAudit(page, "BookmarksRoute");
  });

  test("ReportsRoute (CatalogPage filtré sur les rapports, état vide)", async ({ page }) => {
    await mockCore(page);
    await page.goto("/?tab=reports");
    await expect(page.getByText("Aucun rapport pour l'instant")).toBeVisible();
    await runAxeAudit(page, "ReportsRoute");
  });

  test("PipelineNewRoute (brouillon de pipeline vierge)", async ({ page }) => {
    await mockCore(page);
    // Même patron que le test "PipelineBuilderPage" plus haut dans ce
    // fichier : /instance et /pipelines/ops doivent répondre avant que le
    // garde etlEnabled ne laisse passer le rendu (sinon spinner infini,
    // cf. le commentaire "D09" de PipelineBuilderPage.tsx).
    await page.route("https://core.test/v1/instance", async (route) => {
      await fulfillTyped(route, "/v1/instance", "get", { readOnly: false, etlEnabled: true });
    });
    await page.route("https://core.test/v1/pipelines/ops", async (route) => {
      await fulfillTyped(route, "/v1/pipelines/ops", "get", {
        "reader.collection": {
          kind: "reader",
          paramsSchema: {
            properties: { collectionId: { type: "string", format: "collection-id" } },
            required: ["collectionId"],
          },
        },
        "writer.collection": {
          kind: "writer",
          paramsSchema: {
            properties: { collectionId: { type: "string", format: "collection-id" } },
            required: ["collectionId"],
          },
        },
      });
    });
    await page.goto("/pipelines/new");
    await expect(page.getByRole("heading", { name: "Pipeline" })).toBeVisible();
    await runAxeAudit(page, "PipelineNewRoute");
  });

  test("ReportNewRoute (brouillon de rapport planifié vierge)", async ({ page }) => {
    await mockCore(page);
    // pk === null : ReportEditPage ne fait aucune requête conditionnelle à
    // un item/config existant (garde `enabled: pk !== null`) — mockCore()
    // seul suffit.
    await page.goto("/reports/new");
    await expect(page.getByRole("heading", { name: "Programmer un rapport" })).toBeVisible();
    await runAxeAudit(page, "ReportNewRoute");
  });

  test("ComplianceAdminPage (famille Administration — conformité RGPD)", async ({ page }) => {
    await mockCore(page);
    // Même profil que compliance-admin.spec.ts : compliance.manage n'est
    // porté par aucun rôle prédéfini, y compris Administrateur (SP-58) —
    // ajouté explicitement au profil admin de test.
    await mockMe(page, { ...ADMIN_ME, privileges: [...ADMIN_ME.privileges, "compliance.manage"] });
    await page.goto("/admin/compliance");
    await expect(page.getByText("Purger toutes les données du tenant")).toBeVisible();
    await runAxeAudit(page, "ComplianceAdminPage");
  });

  test("LlmGovernancePage (famille Administration — IA et consommation)", async ({ page }) => {
    await mockCore(page);
    await mockMe(page, ADMIN_ME);
    await page.route("https://core.test/v1/copilot/usage", (route) =>
      fulfillTyped(route, "/v1/copilot/usage", "get", { dailyLimit: null, usedToday: 0, days: [] }),
    );
    await page.route("https://core.test/v1/copilot/llm-settings", (route) =>
      fulfillTyped(route, "/v1/copilot/llm-settings", "get", {
        configured: false,
        hasApiKey: false,
      }),
    );
    await page.goto("/admin/copilot");
    await expect(
      page.getByRole("heading", { name: "IA : consommation et fournisseur" }),
    ).toBeVisible();
    await runAxeAudit(page, "LlmGovernancePage");
  });

  test("BrandAdminPage (famille Administration — marque de l'organisation, T14)", async ({
    page,
  }) => {
    await mockCore(page); // GET /v1/tenant/brand : 404 par défaut (pas encore de marque)
    await mockMe(page, ADMIN_ME);
    await page.goto("/admin/brand");
    await expect(page.getByRole("button", { name: "Enregistrer la marque" })).toBeVisible();
    await runAxeAudit(page, "BrandAdminPage");
  });

  test("SettingsPage (Paramètres, profil courant)", async ({ page }) => {
    await mockCore(page);
    // Seule route que mockCore() ne fournit pas par défaut pour cette page
    // (settings-page.spec.ts la mocke explicitement, elle aussi).
    await page.route("https://core.test/v1/notifications/preference", async (route) => {
      await fulfillTyped(route, "/v1/notifications/preference", "get", { value: "all" });
    });
    await page.goto("/settings");
    await expect(page.getByRole("link", { name: "Général →" })).toBeVisible();
    await runAxeAudit(page, "SettingsPage");
  });

  // ADR 0043 § 9 : carte éphémère du chat (B11) — région nommée par la réponse, focus laissé dans
  // le fil, atteignable au clavier, emplacement « extension à confirmer » = bouton nommé.
  test("Carte éphémère du copilote (surface générative, ADR 0043 § 9)", async ({ page }) => {
    await mockCore(page);
    await page.route("https://core.test/v1/instance", (route) =>
      fulfillTyped(route, "/v1/instance", "get", { readOnly: false, copilotEnabled: true }),
    );
    await page.route("https://core.test/v1/extensions*", (route) =>
      fulfillTyped(route, "/v1/extensions", "get", {
        extensions: [
          {
            id: "acme.meteo",
            tag: "acme-meteo",
            label: "Météo",
            moduleUrl: `${WIDGET_ORIGIN}/acme-meteo.js`,
            props: [],
            events: [],
            actions: [],
            defaultSize: { w: 2, h: 2 },
            permissions: { collections: "all" },
            sdkVersion: 1,
            integrity: "sha384-x",
            connectHosts: ["api.meteo.test"],
            imgHosts: [],
            isolation: "sandbox",
          },
        ],
      }),
    );
    await mockCopilotTurn(page, () => ({
      reply: "Voici la synthèse demandée.",
      clientOps: [
        {
          op: "renderEphemeralUi",
          args: {
            uiSha256: "abc",
            extensionIds: ["acme.meteo"],
            mounts: [
              {
                extensionId: "acme.meteo",
                connectHosts: ["api.meteo.test"],
                effects: [],
                mountToken: "tok",
              },
            ],
            document: {
              kind: "dashboard",
              theme: {},
              dataSources: [],
              messages: [],
              layout: {
                type: "grid",
                breakpoints: {},
                items: [
                  { id: "t1", widget: "text", x: 0, y: 0, w: 6, h: 2, props: { text: "Synthèse" } },
                  { id: "e1", widget: "acme.meteo", x: 6, y: 0, w: 6, h: 2, props: {} },
                ],
              },
            },
          },
        },
      ],
    }));
    await page.goto("/apps/1/edit");
    await page.getByLabel("Message au copilote").fill("Montre une synthèse");
    await page.getByRole("button", { name: "Envoyer" }).click();

    const card = page.getByRole("region", { name: "Voici la synthèse demandée." });
    await expect(card.getByText("Synthèse", { exact: true })).toBeVisible();
    const mount = card.getByRole("button", { name: "Monter le composant tiers" });
    await expect(mount).toHaveAccessibleDescription(/acme\.meteo/);
    const focusInCard = () => card.evaluate((el) => el.contains(document.activeElement));
    // Le focus n'est pas volé par la carte : il reste hors d'elle, dans le panneau du chat.
    expect(await focusInCard()).toBe(false);

    // Atteignable au clavier : depuis la saisie, Maj+Tab remonte jusqu'à la carte (borné).
    await page.getByLabel("Message au copilote").focus();
    for (let i = 0; i < 6 && !(await focusInCard()); i++) await page.keyboard.press("Shift+Tab");
    expect(await focusInCard()).toBe(true);
    // … et l'emplacement d'extension s'atteint en avançant dans la carte.
    await card.focus();
    await page.keyboard.press("Tab");
    await expect(mount).toBeFocused();

    await runAxeAudit(page, "CopilotEphemeralCard");
  });

  test("AppRuntimeRoute (App publiée en mode exécution, hors édition)", async ({ page }) => {
    await mockCore(page);
    // Item "1" (Alpha, resourceType app) porte déjà APP_CONFIG_V2 par
    // défaut dans mocks.ts (le même fixture que le test "AppBuilderPage"
    // plus haut, en lecture-exécution plutôt qu'en édition) — zéro mock
    // nouveau, comme anticipé par la spec.
    await page.goto("/apps/1");
    await expect(page.getByText("Titre version 2")).toBeVisible();
    await runAxeAudit(page, "AppRuntimeRoute");
  });

  test("EmbedRoute (App intégrée via un jeton de partage invité)", async ({ page }) => {
    // Repris tel quel du premier test de embed.spec.ts (pas de mockCore() :
    // EmbedPage n'authentifie jamais, elle ne parle qu'au jeton de partage).
    await page.route("**/v1/share-links/*", async (route) => {
      await route.fulfill({
        json: {
          itemId: "app-1",
          title: "App de démo",
          resourceType: "app",
          expiresAt: "2099-01-01",
        },
      });
    });
    await page.route("**/v1/configs/by-item/app-1*", async (route) => {
      await route.fulfill({
        json: {
          config: {
            kind: "app",
            theme: {},
            dataSources: [
              { id: "ds1", type: "features", service: "core", layer: "incidents", query: {} },
            ],
            messages: [],
            layout: {
              type: "grid",
              items: [
                {
                  id: "w1",
                  widget: "table",
                  x: 0,
                  y: 0,
                  w: 4,
                  h: 4,
                  props: { dataSourceId: "ds1" },
                },
              ],
            },
          },
        },
      });
    });
    await page.route("**/v1/collections/incidents/schema*", async (route) => {
      await route.fulfill({
        json: { collection: "incidents", pk: "id", geometry: null, fields: [] },
      });
    });
    await page.route("**/v1/collections/incidents/items*", async (route) => {
      await route.fulfill({
        json: { type: "FeatureCollection", features: [], numberMatched: 0, numberReturned: 0 },
      });
    });
    await page.goto("/embed/e2e-audit-embed-token");
    await expect(page.locator("body")).not.toContainText("Chargement");
    // P07 : l'audit porte sur le renderer DOM (document du sous-ensemble), pas sur AppRenderer.
    await expect(page.locator('[data-renderer="dom"] gs-dom-table')).toBeVisible();
    await runAxeAudit(page, "EmbedRoute");
  });

  test("CollectRoute (page publique de collecte, formulaire du kit)", async ({ page }) => {
    await page.route("**/v1/public/submit/e2e-audit-collect/kit", async (route) => {
      await route.fulfill({
        json: {
          version: 1,
          title: "Signalement citoyen",
          schema: {
            geometry: { column: "geom", type: "Point", srid: 4326 },
            fields: [
              { name: "nom", type: "string", required: true, label: "Votre nom" },
              { name: "photo", type: "attachment", required: false, label: "Photo", kind: "image" },
            ],
          },
          rules: [],
          geometryRequired: false,
          updatedAt: null,
          etag: "audit",
        },
      });
    });
    await page.goto("/collect/e2e-audit-collect");
    await expect(page.getByLabel(/Votre nom/)).toBeVisible();
    await runAxeAudit(page, "CollectRoute");
  });

  test("PublicItemRoute (item publié consulté en anonyme)", async ({ page }) => {
    await mockCore(page);
    // Item "8" (GALLERY_ITEM, config texte "Detail de l'article") est déjà
    // mocké par défaut dans mocks.ts pour le parcours Gallery → vignette →
    // PublicItemPage (SP-16b) — PublicItemPage n'appelle que
    // getPublicAppConfig(pk), déjà satisfait.
    await page.goto("/public/items/8");
    await expect(page.getByText("Detail de l'article")).toBeVisible();
    await runAxeAudit(page, "PublicItemRoute");
  });

  test("AccessibilityStatementPage (déclaration RGAA, consultation anonyme)", async ({ page }) => {
    await mockCore(page);
    await page.goto("/accessibilite");
    await expect(
      page.getByRole("heading", { level: 1, name: "Déclaration d'accessibilité" }),
    ).toBeVisible();
    await runAxeAudit(page, "AccessibilityStatementPage");
  });

  test("PublicNotFound (URL inconnue)", async ({ page }) => {
    await mockCore(page);
    await page.goto("/route-inexistante");
    await expect(page.getByRole("alert")).toHaveText("Page introuvable.");
    await expect(page.getByRole("main")).toBeVisible();
    await runAxeAudit(page, "PublicNotFound");
  });

  test("PublicCatalogPage (catalogue public, consultation anonyme)", async ({ page }) => {
    await mockCore(page);
    await page.route("https://core.test/v1/public/items?*", async (route) => {
      await fulfillTyped(route, "/v1/public/items", "get", {
        items: [
          itemRead({
            pk: "m1",
            resourceType: "map",
            title: "Carte ouverte",
            abstract: "Une carte",
            owner: "alice",
            thumbnailUrl: null,
            date: "",
            configId: null,
            isPublished: true,
            keywords: [],
            license: "",
            language: "fr",
            permissions: { publish: false, read: true, write: false, delete: false, share: false },
          }),
        ],
        total: 1,
        page: 1,
        pageSize: 12,
      });
    });
    await page.goto("/public");
    await expect(page.getByRole("heading", { name: "Carte ouverte" })).toBeVisible();
    await runAxeAudit(page, "PublicCatalogPage");
  });

  test("DatasetRoute (fiche dataset publique, consultation anonyme)", async ({ page }) => {
    await mockCore(page);
    // "parcs" est déjà publique par défaut dans mocks.ts (collection +
    // schema + items), réutilisée telle quelle par
    // sites-portal-dataset.spec.ts pour ce même chemin.
    await page.goto("/public/datasets/parcs");
    await expect(page.getByRole("heading", { name: "Parcs" })).toBeVisible();
    await runAxeAudit(page, "DatasetRoute");
  });

  // --- REV-284 (d) : états interactifs et pages jusqu'ici hors échantillon --

  test("AppRuntimeRoute avec Formulaire (champ requis, erreur de validation affichée)", async ({
    page,
  }) => {
    await mockFormApp(page);
    await page.goto("/apps/form-1");
    await page.getByRole("button", { name: "Envoyer" }).click();
    await expect(page.getByRole("alert").first()).toBeVisible();
    await runAxeAudit(page, "AppRuntimeRoute (formulaire en erreur)");
  });

  test("NewItemDialog (dialogue « Nouvel élément » ouvert)", async ({ page }) => {
    await mockCore(page);
    await page.goto("/");
    await page.getByRole("button", { name: "Nouveau" }).click();
    await expect(page.getByRole("dialog", { name: "Nouvel élément" })).toBeVisible();
    await runAxeAudit(page, "NewItemDialog");
  });

  test("MapEditorPage avec popup d'entité ouvert", async ({ page }) => {
    await mockCore(page);
    await page.route("https://core.test/**/collections/communes/tiles/**", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/vnd.mapbox-vector-tile",
        body: readFileSync(fileURLToPath(new URL("./fixtures/world-tile.mvt", import.meta.url))),
      });
    });
    await page.goto("/maps/map-1");
    const canvas = page.locator("canvas.maplibregl-canvas").first();
    await expect(canvas).toBeVisible();
    const box = (await canvas.boundingBox())!;
    const popup = page.getByRole("dialog", { name: "Attributs de l'entité" });
    await expect(async () => {
      await page.mouse.click(box.x + box.width / 4, box.y + box.height / 4);
      await expect(popup).toBeVisible({ timeout: 300 });
    }).toPass({ timeout: 10_000 });
    await runAxeAudit(page, "MapEditorPage (popup)");
  });

  test("VisualQueryWizardEditPage (assistant Filtrer→Joindre→Résumer, mode édition)", async ({
    page,
  }) => {
    await mockCore(page);
    await page.route("https://core.test/v1/instance", async (route) => {
      await fulfillTyped(route, "/v1/instance", "get", { readOnly: false, etlEnabled: true });
    });
    await page.route("https://core.test/v1/collections*", async (route) => {
      await fulfillTyped(route, "/v1/collections", "get", {
        collections: [
          mockCollection({ id: "villes", title: "Villes", tableName: "villes" }),
          mockCollection({
            id: "villes-out",
            title: "Villes filtrées (sortie)",
            tableName: "villes_out",
          }),
        ],
      });
    });
    await page.route("https://core.test/v1/collections/villes/schema", async (route) => {
      await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
        collection: "villes",
        pk: "id",
        geometry: null,
        fields: [{ name: "nom", type: "string" }],
      });
    });
    await page.route("https://core.test/v1/collections/villes-out/schema", async (route) => {
      await fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
        collection: "villes-out",
        pk: "id",
        geometry: null,
        fields: [{ name: "nom", type: "string" }],
      });
    });
    // Pipeline minimal décompilable par decompilePipelineToWizardState :
    // exactement 1 reader.collection -> 1 writer.dataset, un seul lien
    // direct entre les deux (aucun filtre/jointure/résumé — la fonction ne
    // les exige pas, elle boucle simplement sur les arêtes sortantes).
    await page.route("https://core.test/v1/configs/by-item/pipe-vq-1", async (route) => {
      await fulfillTyped(
        route,
        "/v1/configs/by-item/{item_id}",
        "get",
        configRead({
          id: "cfg-pipe-vq-1",
          itemId: "pipe-vq-1",
          kind: "pipeline",
          config: {
            kind: "pipeline",
            pipeline: {
              nodes: [
                {
                  id: "r1",
                  kind: "reader",
                  op: "reader.collection",
                  x: 0,
                  y: 0,
                  params: { collectionId: "villes" },
                  title: "reader.collection",
                },
                {
                  id: "w1",
                  kind: "writer",
                  op: "writer.dataset",
                  x: 300,
                  y: 0,
                  params: { collectionId: "villes-out", datasetId: "dataset-vq-1" },
                  title: "writer.dataset",
                },
              ],
              edges: [{ id: "e1", from: "r1", to: "w1" }],
            },
          },
        }),
      );
    });
    // Item du dataset de sortie — préremplit le champ Titre et le panneau
    // "browse" (type + date de modification). itemQuery(pipelinePk) n'a pas
    // besoin d'un mock dédié : le filet générique "/items/{id}" de
    // mockCore() renvoie déjà permissions.write=true pour tout id non
    // explicitement mocké.
    await page.route("https://core.test/v1/items/dataset-vq-1", async (route) => {
      await fulfillTyped(
        route,
        "/v1/items/{item_id}",
        "get",
        itemRead({
          pk: "dataset-vq-1",
          resourceType: "dataset",
          title: "Villes filtrées",
          abstract: "",
          owner: "mockuser",
          thumbnailUrl: null,
          date: "2026-01-01",
          configId: null,
          isPublished: false,
          keywords: [],
          permissions: { read: true, write: true, delete: true, share: true, publish: true },
          updatedAt: "2026-01-02T00:00:00Z",
        }),
      );
    });
    await page.goto("/pipelines/pipe-vq-1/visual");
    await expect(page.getByRole("heading", { name: "Modifier la requête" })).toBeVisible();
    await runAxeAudit(page, "VisualQueryWizardEditPage");
  });
});

// P33 (critère de clôture) : même audit en thème sombre — l'absence de fond/encre
// globaux rendait les éditeurs illisibles (1,1:1) sans qu'aucun audit clair ne le voie.
test.describe("audit d'accessibilité (axe-core), thème sombre", () => {
  test.beforeEach(async ({ page }) => {
    await page.emulateMedia({ colorScheme: "dark" });
  });

  test("CatalogPage", async ({ page }) => {
    await mockCore(page);
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Alpha" })).toBeVisible();
    await runAxeAudit(page, "CatalogPage");
  });

  test("PipelineBuilderPage (éditeur de pipeline)", async ({ page }) => {
    await mockPipelineEditor(page);
    await page.goto("/pipelines/pipe-1/edit");
    await expect(page.locator(".react-flow__node").first()).toBeVisible();
    await runAxeAudit(page, "PipelineBuilderPage");
  });

  test("ReportNewRoute (/reports/new)", async ({ page }) => {
    await mockCore(page);
    await page.goto("/reports/new");
    await expect(page.getByRole("heading", { name: "Programmer un rapport" })).toBeVisible();
    await runAxeAudit(page, "ReportNewRoute");
  });

  test("DatasetRoute (route publique, hors AppLayout)", async ({ page }) => {
    await mockCore(page);
    await page.goto("/public/datasets/parcs");
    await expect(page.getByRole("heading", { name: "Parcs" })).toBeVisible();
    await runAxeAudit(page, "DatasetRoute");
  });
});
