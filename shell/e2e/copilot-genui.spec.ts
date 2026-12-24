// SPDX-License-Identifier: Apache-2.0
// ADR 0043 (UI générative éphémère) : les quatre cas de l'issue #281 joués de bout en bout côté
// shell (le cœur est mocké : il émet l'opération réservée `renderEphemeralUi` qu'il aurait
// produite après validation de `compose_ui`), puis l'alternance copilote -> édition visuelle ->
// copilote sans perte. Le rendu de la carte passe par AppRenderer en mode preview (§ 3).
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { test, expect, type Page } from "@playwright/test";
import { mockCopilotTurn, mockCore } from "./mocks";
import { fulfillTyped } from "./typedRoute";

const PROBE_URL = "http://localhost:4174/sandbox-probe.js";
const PROBE_JS = readFileSync(
  fileURLToPath(new URL("./fixtures/sandbox-probe-widget.js", import.meta.url)),
);
const PROBE_SRI = "sha384-" + createHash("sha384").update(PROBE_JS).digest("base64");

type Doc = Record<string, unknown>;

function ephemeralTurn(reply: string, document: Doc, extra: Record<string, unknown> = {}) {
  return {
    reply,
    clientOps: [{ op: "renderEphemeralUi", args: { uiSha256: "sha", document, ...extra } }],
  };
}

function dashboard(items: Doc[], rest: Doc = {}): Doc {
  return {
    kind: "dashboard",
    theme: {},
    dataSources: [],
    messages: [],
    ...rest,
    layout: { type: "grid", breakpoints: {}, items },
  };
}

async function enableCopilot(page: Page) {
  await mockCore(page);
  await page.route("https://core.test/v1/instance", (route) =>
    fulfillTyped(route, "/v1/instance", "get", { readOnly: false, copilotEnabled: true }),
  );
}

async function ask(page: Page, message: string) {
  await page.getByLabel("Message au copilote").fill(message);
  await page.getByRole("button", { name: "Envoyer" }).click();
}

test.describe("UI générative du copilote (#281, ADR 0043)", () => {
  test("cas 1 : comparer des territoires -> KPI, graphique et tableau dans la carte", async ({
    page,
  }) => {
    await enableCopilot(page);
    const reply = "Comparaison de la population par région, 2025 et 2026.";
    await mockCopilotTurn(page, () =>
      ephemeralTurn(
        reply,
        dashboard(
          [
            {
              id: "k1",
              widget: "indicator",
              x: 0,
              y: 0,
              w: 4,
              h: 2,
              props: { label: "Population totale", agg: "sum", field: "pop", dataSourceId: "v" },
            },
            {
              id: "c1",
              widget: "chart",
              x: 4,
              y: 0,
              w: 8,
              h: 4,
              props: { dataSourceId: "s", chartType: "bar", categoryField: "region" },
            },
            {
              id: "t1",
              widget: "table",
              x: 0,
              y: 4,
              w: 12,
              h: 4,
              props: { dataSourceId: "v", columns: ["region", "annee", "pop"] },
            },
          ],
          {
            dataSources: [
              { id: "v", type: "features", service: "core", layer: "villes", query: {} },
              {
                id: "s",
                type: "statistics",
                service: "core",
                layer: "villes",
                query: { groupBy: "region", split: "annee", agg: "sum", field: "pop" },
              },
            ],
          },
        ),
      ),
    );
    await page.goto("/apps/1/edit");
    await ask(page, "Compare la population des régions entre 2025 et 2026");

    const card = page.getByRole("region", { name: reply });
    await expect(card.getByText("Population totale")).toBeVisible();
    await expect(card.getByText("34", { exact: true })).toBeVisible();
    await expect(card.getByTestId("echart")).toHaveAttribute("data-chart-series", "2");
    await expect(card.getByRole("cell", { name: "Nord" }).first()).toBeVisible();
    // Éphémère : rien n'est ajouté au canevas tant que l'utilisateur n'insère pas (§ 3).
    await expect(page.getByRole("button", { name: /^Sélectionner / })).toHaveCount(1);
  });

  test("cas 2 : configurer une source WFS -> saisie guidée avec aperçu, formulaire à effet refusé", async ({
    page,
  }) => {
    await enableCopilot(page);
    await mockCopilotTurn(page, (message) =>
      message.includes("forcé")
        ? // Défense en profondeur (§ 2) : un `form` (natif à effet) n'est jamais rendu.
          ephemeralTurn(
            "Formulaire forgé.",
            dashboard([{ id: "f1", widget: "form", x: 0, y: 0, w: 6, h: 4, props: {} }]),
          )
        : ephemeralTurn(
            "Saisis l'adresse du service, je vérifie ses capacités.",
            dashboard(
              [
                {
                  id: "u1",
                  widget: "variableInput",
                  x: 0,
                  y: 0,
                  w: 6,
                  h: 2,
                  props: { variableId: "url", label: "Adresse du service WFS" },
                },
                {
                  id: "p1",
                  widget: "text",
                  x: 6,
                  y: 0,
                  w: 6,
                  h: 2,
                  props: { text: "Aperçu : {{var:wfsUrl}}" },
                },
              ],
              { variables: [{ id: "url", name: "wfsUrl", type: "string", initialValue: "" }] },
            ),
          ),
    );
    await page.goto("/apps/1/edit");
    await ask(page, "Aide-moi à configurer cette source WFS");

    const card = page.getByRole("region", { name: /Saisis l'adresse du service/ });
    await expect(card.getByText("Adresse du service WFS")).toBeVisible();
    // Nom accessible du champ = nom de la variable (aria-label de variableInput), pas le libellé.
    await card.getByRole("textbox", { name: "wfsUrl" }).fill("https://wfs.example.test/ows");
    await expect(card.getByText("Aperçu : https://wfs.example.test/ows")).toBeVisible();

    await ask(page, "Version avec formulaire forcé");
    await expect(page.getByText("Formulaire forgé.")).toBeVisible();
    await expect(
      page.getByText("Proposition ignorée (invalide) : renderEphemeralUi"),
    ).toBeVisible();
    await expect(page.getByRole("region", { name: "Formulaire forgé." })).toHaveCount(0);
  });

  test("cas 3 : jeux de données d'une zone -> fiches filtrables par le bus de la carte", async ({
    page,
  }) => {
    await enableCopilot(page);
    const reply = "Deux jeux de données couvrent la zone.";
    await mockCopilotTurn(page, () =>
      ephemeralTurn(
        reply,
        dashboard(
          [
            {
              id: "flt",
              widget: "filter",
              x: 0,
              y: 0,
              w: 12,
              h: 1,
              props: { field: "nom", label: "Filtrer les jeux" },
            },
            {
              id: "lst",
              widget: "list",
              x: 0,
              y: 1,
              w: 12,
              h: 4,
              props: { dataSourceId: "p", titleField: "nom" },
            },
          ],
          {
            dataSources: [
              { id: "p", type: "features", service: "core", layer: "parcs", query: {} },
            ],
            messages: [{ id: "m1", from: "flt", event: "changed", to: "lst", action: "setFilter" }],
          },
        ),
      ),
    );
    await page.goto("/apps/1/edit");
    await ask(page, "Montre-moi les jeux de données qui couvrent cette zone");

    const card = page.getByRole("region", { name: reply });
    await expect(card.getByText("Parc du Test")).toBeVisible();
    await expect(card.getByText("Bois Test")).toBeVisible();
    await card.getByLabel("Filtrer les jeux").fill("Parc du Test");
    await expect(card.getByText("Bois Test")).toBeHidden();
    await expect(card.getByText("Parc du Test")).toBeVisible();
  });

  test("cas 4 : préparer un dashboard (lecteur) -> Enregistrer -> confirmation -> app créée", async ({
    page,
  }) => {
    await enableCopilot(page);
    const document = dashboard([
      { id: "d1", widget: "text", x: 0, y: 0, w: 12, h: 2, props: { text: "Suivi mensuel" } },
    ]);
    const saveAs = {
      name: "create_item",
      arguments: { kind: "dashboard", title: "Prépare un dashboard de suivi", config: document },
      confirmToken: "signed-token",
    };
    await mockCopilotTurn(page, () =>
      ephemeralTurn("Voici une proposition de suivi.", document, { saveAs }),
    );
    // La confirmation passe par la route non diffusée (copilotTurn sans onStep).
    const confirmBodies: unknown[] = [];
    await page.route("https://core.test/v1/copilot/turn", async (route) => {
      confirmBodies.push(
        (route.request().postDataJSON() as { confirmWrite?: unknown }).confirmWrite,
      );
      await fulfillTyped(route, "/v1/copilot/turn", "post", {
        reply: "Tableau de bord créé.",
        clientOps: [{ op: "openCreatedItem", args: { itemId: "9", resourceType: "dashboard" } }],
      });
    });

    await page.goto("/apps/1");
    await page.getByRole("button", { name: "Poser une question" }).click();
    const drawer = page.getByRole("dialog", { name: "Poser une question" });
    await ask(page, "Prépare un dashboard de suivi");
    await expect(
      drawer
        .getByRole("region", { name: "Voici une proposition de suivi." })
        .getByText("Suivi mensuel"),
    ).toBeVisible();

    await drawer.getByRole("button", { name: "Enregistrer" }).click();
    const confirm = drawer.getByRole("alert");
    await expect(confirm).toContainText("create_item");
    await confirm.getByRole("button", { name: "Confirmer" }).click();

    await expect(page).toHaveURL(/\/apps\/9\/edit$/);
    // Le jeton signé et le document exact repartent tels quels (confirmWrite, § 5).
    expect(confirmBodies).toEqual([saveAs]);
  });

  test("extension tierce à connectHosts : emplacement, puis sandbox montée après confirmation (§ 4)", async ({
    page,
  }) => {
    await enableCopilot(page);
    // Confiance de l'opérateur (`trusted`) ignorée : une surface éphémère impose la sandbox (§ 3).
    await page.route(PROBE_URL, (route) =>
      // hors-contrat-openapi : module JS tiers servi à la sandbox, hors API du cœur
      route.fulfill({
        body: PROBE_JS,
        contentType: "application/javascript",
        headers: { "Access-Control-Allow-Origin": "*" },
      }),
    );
    await page.route("https://core.test/v1/extensions*", (route) =>
      fulfillTyped(route, "/v1/extensions", "get", {
        extensions: [
          {
            id: "acme.gauge",
            tag: "sandbox-probe-widget",
            label: "Jauge",
            moduleUrl: PROBE_URL,
            props: [{ name: "initial", type: "number", label: "Valeur", default: 0 }],
            events: [],
            actions: [],
            defaultSize: { w: 2, h: 2 },
            permissions: { collections: "all" },
            sdkVersion: 1,
            integrity: PROBE_SRI,
            connectHosts: ["https://api.example.com"],
            imgHosts: [],
            isolation: "trusted",
          },
        ],
      }),
    );
    const mount = {
      extensionId: "acme.gauge",
      connectHosts: ["https://api.example.com"],
      effects: ["openUrl"],
      mountToken: "signed-mount",
    };
    await mockCopilotTurn(page, () =>
      ephemeralTurn(
        "Voici la jauge.",
        dashboard([
          { id: "g1", widget: "acme.gauge", x: 0, y: 0, w: 4, h: 4, props: { initial: 3 } },
        ]),
        { extensionIds: ["acme.gauge"], mounts: [mount] },
      ),
    );
    const confirmBodies: unknown[] = [];
    await page.route("https://core.test/v1/copilot/turn", async (route) => {
      confirmBodies.push(
        (route.request().postDataJSON() as { confirmWrite?: unknown }).confirmWrite,
      );
      await fulfillTyped(route, "/v1/copilot/turn", "post", {
        reply: "",
        clientOps: [{ op: "mountExtension", args: { extensionId: "acme.gauge", uiSha256: "sha" } }],
      });
    });

    await page.goto("/apps/1");
    await page.getByRole("button", { name: "Poser une question" }).click();
    await ask(page, "Montre la jauge");
    const card = page.getByRole("region", { name: "Voici la jauge." });
    const mountButton = card.getByRole("button", { name: "Monter le composant tiers" });
    await expect(mountButton).toBeVisible();
    await expect(card.getByText("Contacte : https://api.example.com")).toBeVisible();
    await expect(card.getByText("Peut : ouvrir un lien")).toBeVisible();
    // Rien du tiers n'est monté avant le clic.
    await expect(card.locator("iframe")).toHaveCount(0);

    await mountButton.click();
    await expect(card.locator('iframe[sandbox][src*="/sandbox/frame.html"]')).toHaveCount(1);
    await expect(mountButton).toBeHidden();
    // Le jeton signé repart tel quel, lié à l'extension et au document rendu.
    expect(confirmBodies).toEqual([
      {
        name: "mountExtension",
        arguments: { extensionId: "acme.gauge", uiSha256: "sha" },
        confirmToken: "signed-mount",
      },
    ]);
  });

  test("alternance copilote -> édition visuelle -> copilote, sans perte", async ({ page }) => {
    await enableCopilot(page);
    const sentConfigs: { layout?: { items: { id: string; props: Doc }[] } }[] = [];
    await mockCopilotTurn(page, (message) =>
      message.includes("indicateur")
        ? {
            reply: "J'ai ajouté un indicateur.",
            clientOps: [{ op: "addWidget", args: { type: "indicator" } }],
          }
        : ephemeralTurn(
            "Voici une synthèse.",
            dashboard([
              { id: "g1", widget: "text", x: 0, y: 0, w: 6, h: 2, props: { text: "Synthèse" } },
            ]),
          ),
    );
    // Enregistré après mockCopilotTurn, donc consulté avant lui : relève currentConfig puis passe la main.
    await page.route("https://core.test/v1/copilot/turn/stream", async (route) => {
      const body = route.request().postDataJSON() as {
        currentConfig: (typeof sentConfigs)[number];
      };
      sentConfigs.push(body.currentConfig);
      await route.fallback();
    });
    const selectButtons = page.getByRole("button", { name: /^Sélectionner / });

    await page.goto("/apps/1/edit");
    await expect(selectButtons).toHaveCount(1);

    // 1. Copilote : surface éphémère, puis « Insérer dans l'app » (un seul setDraft).
    await ask(page, "Fais une synthèse");
    await expect(page.getByRole("region", { name: "Voici une synthèse." })).toBeVisible();
    // Libellé provisoire « Importer » (dataPage.import) du bouton d'insertion (CopilotChat, zone B).
    await page.getByRole("button", { name: "Importer", exact: true }).click();
    await expect(selectButtons).toHaveCount(2);

    // 2. Édition visuelle du widget inséré.
    await selectButtons.nth(1).click();
    await page.getByLabel("Texte du widget").fill("Synthèse retouchée");

    // 3. Copilote à nouveau : il reçoit l'état retouché et l'enrichit sans rien perdre.
    await ask(page, "Ajoute un indicateur");
    await expect(page.getByText("J'ai ajouté un indicateur.")).toBeVisible();
    await expect(selectButtons).toHaveCount(3);
    const sent = sentConfigs[1].layout?.items ?? [];
    expect(sent.map((i) => i.id)).toEqual(["w1", "g1"]);
    expect(sent[1].props.text).toBe("Synthèse retouchée");

    // L'enregistrement porte les trois apports : config d'origine, insertion retouchée, ajout.
    const [put] = await Promise.all([
      page.waitForRequest(
        (r) => r.method() === "PUT" && /\/configs\/by-item\/1(\?|$)/.test(r.url()),
      ),
      page.getByRole("button", { name: "Enregistrer" }).click(),
    ]);
    const saved = (put.postDataJSON() as { layout: { items: { widget: string; props: Doc }[] } })
      .layout.items;
    expect(saved.map((i) => i.widget)).toEqual(["text", "text", "indicator"]);
    expect(saved[1].props.text).toBe("Synthèse retouchée");
    await page.goto("/apps/1");
    await expect(page.getByText("Synthèse retouchée")).toBeVisible();
    await expect(page.getByText("Titre version 2")).toBeVisible();
  });
});
