/* eslint-disable @typescript-eslint/no-explicit-any -- corps JSON du cœur et sondes navigateur */
// V9 : INP p75 < 200 ms sur un tableau de bord de 10 widgets, CPU ×4 (même profil que lcp-routes),
// 5 chargements, interactions réelles (tri de colonnes, clics carte/graphique, pagination, clavier).
// INP d'un chargement = pire latence d'interaction (Event Timing ; < 50 interactions, pas de p98).
// Event Timing ne rapporte pas les interactions < 16 ms : leur arrivée à la page est prouvée par
// performance.eventCounts (compte les événements distribués quelle que soit la durée) ; INP = 0 est légitime.
// Joué chaque nuit (nightly.txt).
import { test, expect, type Browser, type Page } from "@playwright/test";
import { loginOidc, stamp } from "../_fixtures/env";
import { apiFor, conditions, stubBasemap, VIEWPORT } from "./helpers";

const INP_P75_MAX = 200;
const RUNS = 5;
const WIDGETS = 10;
const MIN_INTERACTIONS = 6;
const TEMPLATE = "tableau-de-bord-territorial";
const INSTANCE_BODY = (title: string) => ({ title, withSample: true });
const createdId = (body: any): string => body.itemId ?? body.id;
const runtimePath = (pk: string) => `/apps/${pk}`;

async function installInp(page: Page): Promise<void> {
  await page.addInitScript(() => {
    const w = window as any;
    w.__inp = {} as Record<number, number>;
    new PerformanceObserver((list) => {
      for (const e of list.getEntries() as any[]) {
        if (!e.interactionId) continue;
        w.__inp[e.interactionId] = Math.max(w.__inp[e.interactionId] ?? 0, e.duration);
      }
    }).observe({ type: "event", buffered: true, durationThreshold: 16 } as any);
  });
}

const COUNTED_EVENTS = ["click", "keydown"];

async function dispatchedEvents(page: Page): Promise<number> {
  return page.evaluate(
    (types) => types.reduce((n, t) => n + ((performance as any).eventCounts.get(t) ?? 0), 0),
    COUNTED_EVENTS,
  );
}

async function readInp(page: Page): Promise<{ inp: number; observed: number }> {
  // Laisse le navigateur livrer les dernières entrées Event Timing (2 images + une tâche).
  return page.evaluate(
    () =>
      new Promise<{ inp: number; observed: number }>((resolve) =>
        requestAnimationFrame(() =>
          requestAnimationFrame(() =>
            setTimeout(() => {
              const durations = Object.values((window as any).__inp as Record<number, number>);
              resolve({ inp: Math.max(0, ...durations), observed: durations.length });
            }, 500),
          ),
        ),
      ),
  );
}

async function interact(page: Page): Promise<void> {
  const headers = page.getByRole("columnheader");
  for (let i = 0; i < Math.min(3, await headers.count()); i++) {
    await headers.nth(i).click();
  }
  const canvases = page.locator("canvas");
  for (let i = 0; i < Math.min(3, await canvases.count()); i++) {
    const box = await canvases.nth(i).boundingBox();
    if (!box) continue;
    await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
  }
  const next = page.getByRole("button", { name: /suivant/i });
  if (await next.count()) {
    await next.first().click();
  }
  for (let i = 0; i < 2; i++) {
    await page.keyboard.press("Tab");
  }
}

async function measure(
  browser: Browser,
  pk: string,
): Promise<{ inp: number; observed: number; dispatched: number }> {
  const context = await browser.newContext({ locale: "fr-FR", viewport: VIEWPORT });
  const page = await context.newPage();
  try {
    await installInp(page);
    await stubBasemap(page);
    await loginOidc(page, "creator");
    const cdp = await context.newCDPSession(page);
    await cdp.send("Emulation.setCPUThrottlingRate", { rate: 4 });
    // Navigation SPA : un rechargement dur d'une route authentifiée repasse par Keycloak (j02-004).
    await page.evaluate((p) => {
      window.history.pushState({}, "", p);
      window.dispatchEvent(new PopStateEvent("popstate"));
    }, runtimePath(pk));
    await expect(page.getByRole("columnheader").first()).toBeVisible({ timeout: 60_000 });
    await expect(page.locator("canvas").first()).toBeVisible({ timeout: 60_000 });
    await page.waitForLoadState("networkidle").catch(() => undefined);
    const before = await dispatchedEvents(page);
    await interact(page);
    const dispatched = (await dispatchedEvents(page)) - before;
    return { ...(await readInp(page)), dispatched };
  } finally {
    await context.close();
  }
}

function p75(values: number[]): number {
  const s = [...values].sort((a, b) => a - b);
  return s[Math.ceil(0.75 * s.length) - 1];
}

test.describe("inp-dashboard (V9)", () => {
  test.setTimeout(10 * 60_000);
  let pk = "";

  test.beforeAll(async () => {
    const creator = await apiFor("creator");
    const inst = await creator.send(
      "POST",
      `/v1/templates/${TEMPLATE}/instances`,
      INSTANCE_BODY(`${stamp("inp")}-gabarit`),
    );
    if (inst.status !== 201) throw new Error(`gabarit ${inst.status} ${JSON.stringify(inst.body)}`);
    const src = await creator.get(`/v1/configs/by-item/${createdId(inst.body)}`);
    if (src.status !== 200) throw new Error(`config ${src.status}`);
    const config = structuredClone(src.body.config);
    const items: any[] = config.layout.items;
    const kpi = items.find((i) => i.widget === "indicator");
    if (!kpi) throw new Error("gabarit sans indicateur");
    for (let n = items.length; n < WIDGETS; n++) {
      items.push({
        ...structuredClone(kpi),
        id: `inp-kpi-${n}`,
        x: (n % 4) * 3,
        y: 40 + Math.floor(n / 4) * 2,
      });
    }
    if (items.length !== WIDGETS) throw new Error(`${items.length} widgets, attendu ${WIDGETS}`);
    const created = await creator.send("POST", "/v1/configs", {
      title: `${stamp("inp")}-10-widgets`,
      config,
    });
    if (created.status !== 201)
      throw new Error(`app ${created.status} ${JSON.stringify(created.body)}`);
    pk = created.body.itemId;
  });

  test(`inp-dashboard : INP p75 < ${INP_P75_MAX} ms (${WIDGETS} widgets)`, async ({
    browser,
  }, testInfo) => {
    const runs: { inp: number; observed: number; dispatched: number }[] = [];
    for (let i = 0; i < RUNS; i++) runs.push(await measure(browser, pk));
    for (const r of runs)
      expect(
        r.dispatched,
        `interactions distribuées à la page (eventCounts ; ${r.observed} observées par Event Timing, INP ${r.inp} ms)`,
      ).toBeGreaterThanOrEqual(MIN_INTERACTIONS);
    const v = p75(runs.map((r) => r.inp));
    testInfo.annotations.push(
      conditions(browser, {
        cpu: 4,
        network: "non bridé",
        runs: RUNS,
        data: `gabarit ${TEMPLATE} avec échantillon, ${WIDGETS} widgets`,
      }),
    );
    testInfo.annotations.push({
      type: "mesure",
      description: `INP p75=${Math.round(v)} ms (runs ${runs.map((r) => `${Math.round(r.inp)}/${r.observed}`).join(" ")})`,
    });
    // Q15 : comparée à perf-baseline.json par scripts/perf-report.mjs --baseline.
    testInfo.annotations.push({ type: "perf", description: `inp:dashboard=${Math.round(v)}` });
    expect(v).toBeLessThan(INP_P75_MAX);
  });
});
