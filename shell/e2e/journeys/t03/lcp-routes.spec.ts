// V9 / SHELL-02 : LCP p75 < 2,5 s sous 4G lente + CPU ×4 (profil Lighthouse mobile), 5 chargements
// à froid par route, chacun dans un contexte neuf (cache vide). Joué chaque nuit (nightly.txt).
// Un rechargement dur d'une route authentifiée repasse par Keycloak (j02-004) : on mesure donc
// `/` après connexion, et les routes atteignables sans session (carte et app publiées).
import { test, expect, type Browser, type Page } from "@playwright/test";
import { CORE_URL, loginOidc, stamp } from "../_fixtures/env";
import { token } from "../j03/api";
import {
  apiFor,
  conditions,
  createMap,
  installVitals,
  readVitals,
  stubBasemap,
  VIEWPORT,
} from "./helpers";

const LCP_P75_MAX = 2500;
const RUNS = 5;

async function throttle(page: Page): Promise<void> {
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("Network.enable");
  await cdp.send("Network.emulateNetworkConditions", {
    offline: false,
    latency: 150,
    downloadThroughput: (1.6 * 1024 * 1024) / 8,
    uploadThroughput: (750 * 1024) / 8,
  });
  await cdp.send("Emulation.setCPUThrottlingRate", { rate: 4 });
  await cdp.send("Network.setCacheDisabled", { cacheDisabled: true });
}

async function coldLcp(browser: Browser, path: string, login: boolean): Promise<number> {
  const context = await browser.newContext({ locale: "fr-FR", viewport: VIEWPORT });
  const page = await context.newPage();
  try {
    await installVitals(page);
    await stubBasemap(page);
    if (login) await loginOidc(page, "reader");
    await throttle(page);
    await page.goto(path);
    // `/` rechargée repasse par Keycloak : <main> n'existe qu'une fois la navigation retour finie.
    // Le flux de notifications reste ouvert : « networkidle » n'arrive jamais sur `/`, d'où la borne.
    await page.locator("main").first().waitFor({ timeout: 60_000 });
    await page.waitForLoadState("networkidle", { timeout: 10_000 }).catch(() => undefined);
    await expect.poll(async () => (await readVitals(page)).lcp, { timeout: 30_000 }).not.toBeNull();
    return (await readVitals(page)).lcp as number;
  } finally {
    await context.close();
  }
}

function p75(values: number[]): number {
  const s = [...values].sort((a, b) => a - b);
  return s[Math.ceil(0.75 * s.length) - 1];
}

// `Api.send` ne pose pas d'en-tête : PATCH /v1/items exige `If-Match` (V11-1, `*` = écrasement).
async function publish(pk: string): Promise<void> {
  const r = await fetch(`${CORE_URL}/v1/items/${pk}`, {
    method: "PATCH",
    headers: {
      authorization: `Bearer ${await token("creator")}`,
      "content-type": "application/json",
      "if-match": "*",
    },
    body: JSON.stringify({ isPublished: true }),
  });
  if (r.status !== 200) throw new Error(`publish ${pk} ${r.status}`);
}

test.describe("lcp-routes (V9)", () => {
  test.setTimeout(10 * 60_000);
  let mapPk = "";
  let appPk = "";

  test.beforeAll(async () => {
    const creator = await apiFor("creator");
    mapPk = await createMap(creator, `${stamp("lcp")}-carte`, null);
    const app = await creator.send("POST", "/v1/configs", {
      title: `${stamp("lcp")}-app`,
      config: {
        version: 1,
        kind: "app",
        theme: {},
        dataSources: [],
        messages: [],
        layout: {
          type: "grid",
          breakpoints: {},
          items: [
            {
              id: "t",
              widget: "text",
              x: 0,
              y: 0,
              w: 12,
              h: 2,
              props: { text: "Tableau de bord" },
            },
          ],
        },
      },
    });
    if (app.status !== 201) throw new Error(`app ${app.status} ${JSON.stringify(app.body)}`);
    appPk = app.body.itemId;
    for (const pk of [mapPk, appPk]) await publish(pk);
  });

  // La clé (annotation « perf ») est comparée à la référence perf-baseline.json par
  // scripts/perf-report.mjs --baseline (Q15 : régression > 10 % bloquante dans la nocturne).
  // `/public/items/:id` pour la carte et l'app : anonyme, `/apps/:id` renvoie à Keycloak, et la
  // mesure porterait sur sa page de connexion.
  const cases: [label: string, key: string, path: () => string, login: boolean][] = [
    ["/", "lcp:/", () => "/", true],
    ["/public", "lcp:/public", () => "/public", false],
    ["/maps/:id (carte publiée)", "lcp:/maps/:id", () => `/public/items/${mapPk}`, false],
    ["/apps/:id (app publiée)", "lcp:/apps/:id", () => `/public/items/${appPk}`, false],
  ];

  for (const [label, key, path, login] of cases) {
    test(`lcp-routes : ${label} LCP p75 < ${LCP_P75_MAX} ms`, async ({ browser }, testInfo) => {
      const runs: number[] = [];
      for (let i = 0; i < RUNS; i++) runs.push(await coldLcp(browser, path(), login));
      const v = p75(runs);
      testInfo.annotations.push(
        conditions(browser, {
          cpu: 4,
          network: "4G lente (150 ms, 1,6 Mbit/s ↓, 750 kbit/s ↑, cache désactivé)",
          runs: RUNS,
          data: "carte sans couche et app 1 widget texte, publiées",
        }),
      );
      testInfo.annotations.push({
        type: "mesure",
        description: `${label} LCP p75=${Math.round(v)} ms (runs ${runs.map(Math.round).join("/")})`,
      });
      testInfo.annotations.push({ type: "perf", description: `${key}=${Math.round(v)}` });
      expect(v).toBeLessThan(LCP_P75_MAX);
    });
  }
});
