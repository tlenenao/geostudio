import { expect, test } from "@playwright/test";
import { CORE_URL } from "../_fixtures/env";
import { apiFor } from "../j09b/helpers";

// REV-274 (a) / j09-016 : CORE_ADMIN_TOOLS_ENABLED derrière Traefik, parcours NAVIGATEUR de bout
// en bout (lancement -> redirection 302 du cœur -> cookie posé par le navigateur -> TiTiler).
// j08b couvre le même contrat en HTTP brut (fetch) ; ici c'est le navigateur qui suit la chaîne.
// Passerelle : Traefik en HTTPS sur localhost (certificat auto-signé de la stack d'audit).
const GATEWAY = process.env.ADMIN_GATEWAY_URL ?? "https://localhost";

test.use({ ignoreHTTPSErrors: true });

test("le navigateur POSTe le jeton de lancement : cookie __Host-gs_admin_session durci, TiTiler servi", async ({
  browser,
}) => {
  const admin = await apiFor("admin");
  const launch = await admin.send("POST", "/v1/admin-tools/launch/titiler");
  expect(launch.status).toBe(200);
  expect(launch.body.url).toMatch(/\/v1\/admin-tools\/session\/titiler$/);

  const context = await browser.newContext({ ignoreHTTPSErrors: true });
  const page = await context.newPage();
  // REV-442 : même geste que le shell, formulaire POST (jeton hors URL).
  await page.setContent(
    `<form method="post" action="${launch.body.url}"><input name="token" value="${launch.body.token}"></form>`,
  );
  await Promise.all([
    page.waitForURL(/\/admin\/titiler\//),
    page.locator("form").evaluate((f: HTMLFormElement) => f.submit()),
  ]);
  await expect(page).toHaveURL(new RegExp(`^${GATEWAY}/admin/titiler/`));

  const cookie = (await context.cookies()).find((c) => c.name === "__Host-gs_admin_session");
  expect(cookie, "cookie __Host-gs_admin_session posé").toBeTruthy();
  expect(cookie!.httpOnly).toBe(true);
  expect(cookie!.secure).toBe(true);
  expect(cookie!.sameSite).toBe("Strict");
  expect(cookie!.path).toBe("/");

  const catalog = await context.request.get(`${GATEWAY}/admin/titiler/catalog`);
  expect(catalog.status()).toBe(200);
  await context.close();
});

test("sans cookie la passerelle refuse (forwardAuth 403) ; jeton falsifié refusé (401)", async ({
  playwright,
}) => {
  const anon = await playwright.request.newContext({ ignoreHTTPSErrors: true });
  expect((await anon.get(`${GATEWAY}/admin/titiler/catalog`, { maxRedirects: 0 })).status()).toBe(
    403,
  );
  const forged = await anon.post(`${CORE_URL}/v1/admin-tools/session/titiler`, {
    form: { token: "falsifie" },
    maxRedirects: 0,
  });
  expect(forged.status()).toBe(401);
  await anon.dispose();
});
