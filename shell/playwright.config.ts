import { defineConfig, devices } from "@playwright/test";
import { quarantineGrepInvert } from "./e2e/quarantine";

// Ports surchargeables (PW_PORT, PW_WIDGET_PORT) : deux suites lancées en parallèle sur le même
// poste se disputaient 4173 (reuseExistingServer: false → « webServer was not able to start »).
// Exporté dans l'environnement pour que les workers et external-widget-server.mjs les relisent.
const PORT = Number(process.env.PW_PORT ?? 4173);
const WIDGET_PORT = Number(process.env.PW_WIDGET_PORT ?? PORT + 1);
process.env.PW_PORT = String(PORT);
process.env.PW_WIDGET_PORT = String(WIDGET_PORT);

export default defineConfig({
  testDir: "./e2e",
  // L8 : le service worker (build de prod) est bloqué par défaut — il court-circuiterait les
  // `page.route` des mocks ; seul `collect-offline.spec.ts` le réautorise.
  use: { baseURL: `http://localhost:${PORT}`, locale: "fr-FR", serviceWorkers: "block" },
  retries: 0, // QDC-07 : jamais de réessai ; instable = quarantaine datée
  grepInvert: quarantineGrepInvert("e2e"),
  // Tâche 36 (SP-C6, D16) : la suite existante n'avait aucun tableau
  // `projects` (un seul projet implicite, chromium desktop). On l'explicite
  // ici pour ajouter un second projet mobile tactile SANS dupliquer
  // l'exécution des 57+ specs existantes sous ce second projet : "chromium"
  // reprend leur périmètre à l'identique (testIgnore exclut juste le
  // nouveau spec tactile, qui a besoin de `hasTouch` pour `locator.tap()`),
  // "mobile-touch" ne matche que ce nouveau spec.
  projects: [
    {
      name: "chromium",
      // visual-regression : références liées à l'image Playwright épinglée
      // (polices de repli, anticrénelage) -> `npm run e2e:visual`, jamais ici.
      testIgnore: [
        /map-touch\.spec\.ts/,
        /touch-map\.spec\.ts/,
        /mobile-shared-dashboard\.spec\.ts/,
        /e2e\/journeys\//,
        /visual-regression\.spec\.ts/,
      ],
    },
    {
      name: "mobile-touch",
      // `devices["iPhone 13"]` pointe par défaut vers webkit
      // (`defaultBrowserType`) — non installé ici ni en CI (`ci.yml` ne fait
      // `playwright install --with-deps` que pour chromium). On garde son
      // émulation tactile/viewport mais on force chromium, seul navigateur
      // disponible.
      use: { ...devices["iPhone 13"], defaultBrowserType: "chromium", hasTouch: true },
      testMatch: /e2e\/(map-touch|touch-map|mobile-shared-dashboard)\.spec\.ts$/, // pas e2e/journeys/j12/map-touch.spec.ts (suite d'audit, config dédiée)
    },
    {
      // REV-286 (c) : émulation tablette (810 px, mode « 2 volets » du
      // triptyque) — mêmes réserves que ci-dessus sur le navigateur.
      name: "tablet-touch",
      use: { ...devices["iPad (gen 7)"], defaultBrowserType: "chromium", hasTouch: true },
      testMatch: /e2e\/touch-map\.spec\.ts$/,
    },
  ],
  webServer: [
    {
      command: `npm run build && npm run preview -- --port ${PORT} --strictPort`,
      url: `http://localhost:${PORT}`,
      reuseExistingServer: false,
      timeout: 240_000,
      env: {
        VITE_AUTH_MODE: "mock",
        VITE_CORE_URL: "https://core.test",
      },
    },
    {
      command: "node e2e/external-widget-server.mjs",
      url: `http://localhost:${WIDGET_PORT}/widget.js`,
      reuseExistingServer: false,
      timeout: 240_000,
    },
  ],
});
