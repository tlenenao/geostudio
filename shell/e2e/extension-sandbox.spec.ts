// SPDX-License-Identifier: Apache-2.0
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { expect, test, type Frame, type Page } from "@playwright/test";
import { mockCore, WIDGET_ORIGIN } from "./mocks";

// D6 / SEC-09 : falsification de la sandbox. La même sonde, servie in-DOM (`trusted`), atteint le
// DOM du shell et le cœur : c'est la preuve que les assertions du mode sandbox mordent.
const PROBE_URL = `${WIDGET_ORIGIN}/sandbox-probe.js`;
const PROBE_JS = readFileSync(
  fileURLToPath(new URL("./fixtures/sandbox-probe-widget.js", import.meta.url)),
);
const SRI = "sha384-" + createHash("sha384").update(PROBE_JS).digest("base64");
const TOKEN = "mock-token";

async function openAppWithProbe(
  page: Page,
  isolation: "sandbox" | "trusted",
  sdkVersion = 1,
  theme: Record<string, unknown> = {},
) {
  await mockCore(page);
  await page.route(PROBE_URL, (route) =>
    route.fulfill({
      body: PROBE_JS,
      contentType: "application/javascript",
      headers: { "Access-Control-Allow-Origin": "*" },
    }),
  );
  await page.route("**/v1/extensions*", (route) =>
    route.fulfill({
      json: {
        extensions: [
          {
            id: "evil.probe",
            tag: "sandbox-probe-widget",
            label: "Sonde",
            moduleUrl: PROBE_URL,
            props: [{ name: "initial", type: "number", label: "Valeur", default: 0 }],
            events: [],
            actions: [],
            defaultSize: { w: 2, h: 2 },
            permissions: { collections: "all" },
            sdkVersion,
            ...(sdkVersion === 2
              ? { capabilities: { selection: { emits: true, consumes: true } } }
              : {}),
            integrity: SRI,
            connectHosts: [],
            imgHosts: [],
            isolation,
          },
        ],
      },
    }),
  );
  await page.route("**/v1/configs/by-item/9*", (route) =>
    route.fulfill({
      json: {
        id: "cfg-9",
        itemId: "9",
        kind: "app",
        version: 1,
        config: {
          schemaVersion: 2,
          kind: "app",
          theme,
          interactions: "auto",
          dataSources: [],
          messages: [],
          layout: {
            type: "grid",
            items: [
              { id: "w1", widget: "evil.probe", x: 0, y: 0, w: 4, h: 4, props: { initial: 3 } },
            ],
          },
        },
      },
    }),
  );
  await page.goto("/apps/9");
}

function sandboxFrame(page: Page): Frame | undefined {
  return page.frames().find((f) => f.url().includes("/sandbox/frame.html"));
}

test("en sandbox, l'extension ne lit ni le shell, ni le jeton, ni l'API hors canal (D6)", async ({
  page,
}) => {
  const shellAuth: string[] = [];
  const frameToCore: string[] = [];
  page.on("request", (r) => {
    const auth = r.headers()["authorization"];
    if (auth) shellAuth.push(auth);
    if (new URL(r.url()).origin === "https://core.test" && r.frame() === sandboxFrame(page))
      frameToCore.push(r.url());
  });
  // Posé dans chaque frame avant ses scripts : enregistre tout message reçu par la frame d'extension
  // (le message `init` précède le chargement de la sonde, qui ne peut donc pas le voir).
  await page.addInitScript(() => {
    if (window.parent === window) return;
    const got: string[] = [];
    (window as unknown as { __got: string[] }).__got = got;
    window.addEventListener("message", (e) => got.push(JSON.stringify(e.data)));
  });
  await openAppWithProbe(page, "sandbox");
  await expect.poll(() => sandboxFrame(page)?.url() ?? null).not.toBeNull();
  const frame = sandboxFrame(page)!;
  await expect(frame.getByText("probe:done")).toBeVisible();
  const probe = await frame.evaluate(
    () => (window as unknown as { __probe: Record<string, Record<string, unknown>> }).__probe,
  );

  expect(shellAuth).toContain(`Bearer ${TOKEN}`); // le shell, lui, porte bien un jeton
  expect(probe.isTop).toBe(false);
  expect(probe.parentDocument).toMatchObject({ ok: false, error: "SecurityError" });
  expect(probe.localStorage).toMatchObject({ ok: false });
  expect(probe.sessionStorage).toMatchObject({ ok: false });
  expect(probe.cookie).toMatchObject({ ok: false });
  expect(probe.api).toMatchObject({ ok: false }); // CSP connect-src 'none'
  expect(frameToCore).toEqual([]);
  expect(probe.props).toEqual({ initial: 3 }); // le canal fonctionne
  expect((probe.messages as unknown as string[]).join("\n")).not.toContain(TOKEN);
  // Tout ce que la frame a reçu du shell, init compris :
  const sent = await frame.evaluate(() => (window as unknown as { __got: string[] }).__got);
  expect(sent.some((m) => m.includes('"type":"init"'))).toBe(true); // la frame a bien reçu l'état
  expect(sent.join("\n")).not.toContain(TOKEN);
  await expect(page.locator("sandbox-probe-widget")).toHaveCount(0); // jamais dans le DOM du shell
});

test("falsification : la même sonde servie in-DOM (trusted) atteint le shell et le cœur", async ({
  page,
}) => {
  await openAppWithProbe(page, "trusted");
  const probe = page.locator("sandbox-probe-widget");
  await expect(probe).toHaveText("probe:done");
  const report = await page.evaluate(
    () => (window as unknown as { __probe: Record<string, Record<string, unknown>> }).__probe,
  );
  expect(report.isTop).toBe(true);
  expect(report.parentDocument.ok).toBe(true);
  expect(report.localStorage.ok).toBe(true);
  expect(report.sessionStorage.ok).toBe(true);
  expect(report.api.ok).toBe(true);
});

// P08 : contrat DOM v2 en vrai navigateur — la sélection posée dans la frame traverse le protocole
// v2, atteint le filtrage croisé du shell et revient à l'élément par `crossFilter`.
test("v2 : la sélection de l'extension sandboxée fait l'aller-retour par le filtrage croisé", async ({
  page,
}) => {
  await openAppWithProbe(page, "sandbox", 2);
  await expect.poll(() => sandboxFrame(page)?.url() ?? null).not.toBeNull();
  const frame = sandboxFrame(page)!;
  await expect(frame.getByText("probe:done")).toBeVisible();
  type V2 = HTMLElement & {
    sdkVersion: number;
    crossFilter: unknown;
    setSelection(datasetId: string, field: string, value: unknown): void;
  };
  const sdkVersion = await frame.evaluate(() => {
    const el = document.querySelector("sandbox-probe-widget") as V2;
    el.setSelection("ds", "kind", ["a", "b"]);
    return el.sdkVersion;
  });
  expect(sdkVersion).toBe(2);
  await expect
    .poll(() =>
      frame.evaluate(() =>
        JSON.stringify((document.querySelector("sandbox-probe-widget") as V2).crossFilter),
      ),
    )
    .toBe(
      JSON.stringify({ ds: { w1: { field: "kind", value: ["a", "b"], originSourceId: "w1" } } }),
    );
});

test("le thème de l'app et le look de l'hôte atteignent les variables --gs-* de la frame (T11)", async ({
  page,
}) => {
  await openAppWithProbe(page, "sandbox", 1, { colors: { primary: "#123456" } });
  await expect.poll(() => sandboxFrame(page)?.url() ?? null).not.toBeNull();
  const frame = sandboxFrame(page)!;
  await expect(frame.getByText("probe:done")).toBeVisible();
  const read = (name: string) =>
    frame.evaluate(
      (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim(),
      name,
    );
  await expect.poll(() => read("--gs-primary")).toBe("#123456");
  // Mise à chaud : l'hôte change une variable de la racine (look/thème), la frame suit.
  await page.evaluate(() => {
    document.documentElement.style.setProperty("--gs-shadow-lg", "#abcdef");
    document.documentElement.setAttribute("data-look", "e2e");
  });
  await expect.poll(() => read("--gs-shadow-lg")).toBe("#abcdef");
  // Hors liste blanche : jamais relayé.
  await page.evaluate(() => document.documentElement.style.setProperty("--gs-secret", "x"));
  expect(await read("--gs-secret")).toBe("");
});
