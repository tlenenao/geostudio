import { createHmac } from "node:crypto";
import { test, expect } from "@playwright/test";

// RFC 4648 base32 -> octets, puis RFC 6238 (TOTP, HMAC-SHA1, 30 s, 6 chiffres) : sans dépendance.
function totp(secretBase32: string, now = Date.now()): string {
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  let bits = "";
  for (const c of secretBase32.replace(/[\s=]/g, "").toUpperCase()) {
    bits += alphabet.indexOf(c).toString(2).padStart(5, "0");
  }
  const key = Buffer.from(bits.match(/.{8}/g)!.map((b) => parseInt(b, 2)));
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(Math.floor(now / 30_000)));
  const h = createHmac("sha1", key).update(counter).digest();
  const o = h[h.length - 1] & 0x0f;
  const code = (h.readUInt32BE(o) & 0x7fffffff) % 1_000_000;
  return String(code).padStart(6, "0");
}

// Porte V4 : instance installée à froid par scripts/ci/cold-install.sh (proxy TLS local,
// certificats internes Caddy). Login OIDC réel via Traefik, puis création d'une carte par l'API
// derrière /api (même origine : pas de contournement CORS). Ignoré hors de ce script.
const USER = process.env.COLD_ADMIN_USER ?? "";
const PASSWORD = process.env.COLD_ADMIN_PASSWORD ?? "";

test.use({ ignoreHTTPSErrors: true });
test.setTimeout(180_000);

test("installation à froid : connexion OIDC réelle puis création d'une carte", async ({ page }) => {
  test.skip(!USER || !PASSWORD, "piloté par scripts/ci/cold-install.sh");
  const me = page.waitForResponse((r) => /\/api\/v1\/me$/.test(r.url()) && r.ok(), {
    timeout: 150_000,
  });
  const submit = 'input[type="submit"], button[type="submit"]';
  await page.goto("/");
  await page.waitForURL(/\/realms\/geostudio\/protocol\/openid-connect\/auth/);
  await page.fill('input[name="username"]', USER);
  await page.fill('input[name="password"]', PASSWORD);
  await page.click(submit);
  // SEC-08 : le compte de l'installeur porte geostudio-admin, donc Keycloak impose l'enrôlement
  // du TOTP à la première connexion. On le fait ici : cela prouve aussi que la porte OTP tient.
  await page.waitForSelector("#kc-totp-secret-key, #totp", { timeout: 60_000 });
  const unscannable = page.getByRole("link", { name: /scan|scanner/i });
  if (await unscannable.count()) await unscannable.first().click();
  const secret = (await page.locator("#kc-totp-secret-key").innerText()).trim();
  await page.fill("#totp", totp(secret));
  if (await page.locator("#userLabel").count()) await page.fill("#userLabel", "cold-install");
  await page.click(submit);
  // R07 (premier rejeu réel) : le compte de l'installeur n'a ni prénom ni nom, Keycloak
  // (VERIFY_PROFILE) les exige ensuite. Un humain remplit ce formulaire : la porte aussi.
  const firstName = page.locator("#firstName");
  const password = page.locator('input[name="password"]');
  await Promise.race([
    password.waitFor({ timeout: 60_000 }),
    firstName.waitFor({ timeout: 60_000 }),
  ]);
  if (await firstName.isVisible()) {
    await firstName.fill("Cold");
    await page.fill("#lastName", "Install");
    await page.click(submit);
  }
  // S05 : le jeton de la connexion d'enrôlement ne prouve pas l'OTP (`amr` vide, vérifié sur
  // Keycloak 26.8.2) : le cœur le refuse (second_factor_required) et le shell force une
  // connexion complète. Le code OTP se saisit dans une nouvelle fenêtre de 30 s (pas de réemploi).
  await page.waitForSelector('input[name="password"]', { timeout: 60_000 });
  const username = page.locator('input[name="username"]');
  if ((await username.count()) && (await username.isEditable())) await username.fill(USER);
  await page.fill('input[name="password"]', PASSWORD);
  await page.click(submit);
  await page.waitForSelector('input[name="otp"]', { timeout: 60_000 });
  await page.waitForTimeout(31_000 - (Date.now() % 30_000));
  await page.fill('input[name="otp"]', totp(secret));
  await page.click(submit);
  const authorization = (await me).request().headers().authorization ?? "";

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
