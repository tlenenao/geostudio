import { createHmac } from "node:crypto";
import { expect, type Page } from "@playwright/test";

export const SHELL_URL = process.env.SHELL_URL ?? "http://localhost:8300";
export const CORE_URL = process.env.CORE_URL ?? "http://localhost:8200";

// Personas de rôle : créées par scripts/audit/seed-personas.sh (mode oidc).
// En mode mock, il n'existe qu'un utilisateur admin implicite (`mockuser`).
export const PERSONAS = {
  admin: { username: "audit-admin", password: "Demo1234!Audit-15" },
  creator: { username: "audit-creator", password: "Demo1234!Audit-15" },
  analyst: { username: "audit-analyst", password: "Demo1234!Audit-15" },
  reader: { username: "audit-reader", password: "Demo1234!Audit-15" },
} as const;

export type PersonaName = keyof typeof PERSONAS;

// Client public des parcours API (grant password) : créé par scripts/audit/seed-personas.sh
// sur la stack d'audit seulement. Le realm livré n'a ROPC sur aucun client (SEC-08).
export const E2E_CLIENT_ID = "geostudio-e2e";

// S05 : le cœur refuse un administrateur dont le jeton ne porte pas `amr` otp.
// seed-personas.sh enrôle pour audit-admin un OTP à ce secret (clé HMAC = ses octets).
export const AUDIT_OTP_SECRET = "geostudio-audit-admin-otp";
const OTP_PERSONAS: readonly PersonaName[] = ["admin"];

// RFC 6238 : SHA-1, 6 chiffres, pas de 30 s (politique OTP du realm).
export function totp(secret: string, now = Date.now()): string {
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(Math.floor(now / 30_000)));
  const mac = createHmac("sha1", secret).update(counter).digest();
  const off = mac[mac.length - 1] & 15;
  return ((mac.readUInt32BE(off) & 0x7fffffff) % 1_000_000).toString().padStart(6, "0");
}

// Corps du grant password d'une persona (client geostudio-e2e), code OTP compris si enrôlé.
export function passwordGrant(persona: PersonaName, extra: Record<string, string> = {}) {
  const { username, password } = PERSONAS[persona];
  const otp: Record<string, string> = OTP_PERSONAS.includes(persona)
    ? { totp: totp(AUDIT_OTP_SECRET) }
    : {};
  return new URLSearchParams({
    grant_type: "password",
    client_id: E2E_CLIENT_ID,
    username,
    password,
    ...otp,
    ...extra,
  });
}

// Le limiteur du cœur compte par minute d'horloge (`time.time() // 60`) : une rafale à cheval sur
// deux minutes voit son compteur repartir de zéro et n'atteint jamais le 429. À appeler juste avant
// la rafale : attend la minute suivante s'il reste moins de `marginMs` dans celle-ci.
export async function freshRateWindow(marginMs = 20_000): Promise<void> {
  const left = 60_000 - (Date.now() % 60_000);
  if (left < marginMs) await new Promise((r) => setTimeout(r, left + 500));
}

export async function loginOidc(page: Page, persona: PersonaName): Promise<void> {
  const { username, password } = PERSONAS[persona];
  await page.goto("/");
  await page.waitForURL(/\/realms\/geostudio\/protocol\/openid-connect\/auth/);
  await page.fill('input[name="username"]', username);
  await page.fill('input[name="password"]', password);
  // Le waiter est enregistré avant la soumission : un login qui atteint le
  // shell sans atteindre le cœur doit échouer bruyamment.
  const me = page.waitForResponse(
    (r) => r.url() === `${CORE_URL}/v1/me` && r.request().method() === "GET" && r.ok(),
    { timeout: 30_000 },
  );
  await page.click('input[type="submit"], button[type="submit"]');
  if (OTP_PERSONAS.includes(persona)) {
    await page.fill('input[name="otp"]', totp(AUDIT_OTP_SECRET));
    await page.click('input[type="submit"], button[type="submit"]');
  }
  // Retour sur l'origine du shell (jamais une URL Keycloak). Le shell garde
  // ?code=&state= dans l'URL après l'échange : on ne les exclut donc pas, la
  // preuve que le callback a abouti est la réponse 2xx de /v1/me ci-dessous.
  await page.waitForURL((url) => url.origin === new URL(SHELL_URL).origin);
  await me;
  await waitForAppReady(page);
}

// SHELL-11 : l'app est prête quand son repère <main> est rendu et qu'aucun état de
// chargement (LoadingState : role=status « Chargement… ») n'y reste — jamais un délai fixe.
export async function waitForAppReady(page: Page): Promise<void> {
  await expect(page.locator("main").first()).toBeVisible();
  await expect(
    page
      .locator("main")
      .getByRole("status")
      .filter({ hasText: /Chargement/ }),
  ).toHaveCount(0);
}

// Navigation client (pas de rechargement) : l'authentification OIDC du shell vit en
// mémoire, un `page.goto` la perd (finding j02-004). Attend l'URL puis l'app prête.
export async function spaGo(page: Page, path: string): Promise<void> {
  await page.evaluate((p) => {
    window.history.pushState({}, "", p);
    window.dispatchEvent(new PopStateEvent("popstate"));
  }, path);
  const want = new URL(path, "http://x");
  await page.waitForURL((u) => u.pathname === want.pathname && u.search === want.search);
  await waitForAppReady(page);
}

// Préfixe unique pour tout objet qu'un agent crée (traçabilité dans les logs
// et l'audit_log, jamais utilisé pour le nettoyage : c'est le reset qui nettoie).
export function stamp(agentId: string): string {
  return `aud-${agentId}-${Date.now().toString(36)}`;
}

// Capacité ETL de la stack rejouée (GET /v1/instance, public) : les parcours
// « ETL éteint » n'ont de sens que si elle est coupée.
export async function instanceFlag(key: string): Promise<boolean> {
  const r = await fetch(`${CORE_URL}/v1/instance`);
  return Boolean((await r.json())[key]);
}

export async function etlEnabled(): Promise<boolean> {
  return instanceFlag("etlEnabled");
}
