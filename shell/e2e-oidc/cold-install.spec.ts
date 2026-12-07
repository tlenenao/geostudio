import { test, expect } from "@playwright/test";

// Porte V4 : instance installée à froid par scripts/ci/cold-install.sh (proxy TLS local,
// certificats internes Caddy). Login OIDC réel via Traefik, puis création d'une carte par l'API
// derrière /api (même origine : pas de contournement CORS). Ignoré hors de ce script.
const USER = process.env.COLD_ADMIN_USER ?? "";
const PASSWORD = process.env.COLD_ADMIN_PASSWORD ?? "";

test.use({ ignoreHTTPSErrors: true });
test.setTimeout(180_000);

test("installation à froid : connexion OIDC réelle puis création d'une carte", async ({ page }) => {
  test.skip(!USER || !PASSWORD, "piloté par scripts/ci/cold-install.sh");
  const bearer = page.waitForRequest(
    (r) => /\/api\/v1\//.test(r.url()) && Boolean(r.headers().authorization),
    { timeout: 90_000 },
  );
  const me = page.waitForResponse((r) => /\/api\/v1\/me$/.test(r.url()) && r.ok(), {
    timeout: 90_000,
  });
  await page.goto("/");
  await page.waitForURL(/\/realms\/geostudio\/protocol\/openid-connect\/auth/);
  await page.fill('input[name="username"]', USER);
  await page.fill('input[name="password"]', PASSWORD);
  await page.click('input[type="submit"], button[type="submit"]');
  const authorization = (await bearer).headers().authorization;
  await me;

  const created = await page.request.post("/api/v1/configs", {
    headers: { authorization },
    data: {
      title: `cold-install-${Date.now()}`,
      config: {
        kind: "map",
        map: {
          basemap: { style: "https://demotiles.maplibre.org/style.json" },
          view: { center: [2.55, 46.275], zoom: 8 },
        },
      },
    },
  });
  expect(created.status()).toBe(201);
  const { itemId } = await created.json();
  const read = await page.request.get(`/api/v1/items/${itemId}`, { headers: { authorization } });
  expect(read.ok()).toBe(true);
});
