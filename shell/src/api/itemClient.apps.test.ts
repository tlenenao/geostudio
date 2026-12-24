// SPDX-License-Identifier: Apache-2.0
import { http, HttpResponse } from "msw";
import { server } from "../test/msw/server";
import { makeClient } from "../test/itemClientTestClient";

// Les tests qui stubbent `fetch` (copilotTurn…) ne doivent pas fuir sur les suivants.
afterEach(() => vi.unstubAllGlobals());

test("getAppConfig reads the app config (kind/theme/layout)", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/5", () =>
      HttpResponse.json({
        id: "cfg-5",
        itemId: "5",
        kind: "app",
        config: {
          kind: "app",
          theme: { primary: "#123" },
          dataSources: [],
          messages: [],
          layout: {
            type: "grid",
            breakpoints: {},
            items: [{ id: "w1", widget: "text", x: 0, y: 0, w: 4, h: 2, props: { text: "Hi" } }],
          },
        },
      }),
    ),
  );
  const cfg = await makeClient().getAppConfig("5");
  expect(cfg.kind).toBe("app");
  expect(cfg.layout.items[0]).toMatchObject({ id: "w1", widget: "text" });
});

test("getAppConfig donne un id distinct aux messages hérités sans id (P10.01)", async () => {
  const m = { from: "f", event: "changed", action: "set" };
  server.use(
    http.get("https://core.test/v1/configs/by-item/5", () =>
      HttpResponse.json({
        config: {
          kind: "app",
          messages: [
            { ...m, id: null, to: "var:a" },
            { ...m, to: "var:b" },
            { ...m, id: "kept", to: "var:c" },
          ],
          layout: { type: "grid", breakpoints: {}, items: [] },
        },
      }),
    ),
  );
  const cfg = await makeClient().getAppConfig("5");
  expect(cfg.messages.map((x) => x.id)).toEqual(["msg-0", "msg-1", "kept"]);
});

test("getAppConfig conserve les avertissements du cœur (REV-305), absents sinon", async () => {
  const body = (warnings?: string[]) => ({
    ...(warnings ? { warnings } : {}),
    config: { kind: "app", layout: { type: "grid", breakpoints: {}, items: [] } },
  });
  server.use(
    http.get("https://core.test/v1/configs/by-item/5", () =>
      HttpResponse.json(body(["message 'm' to: unknown target 'w9'"])),
    ),
    http.get("https://core.test/v1/configs/by-item/6", () => HttpResponse.json(body([]))),
  );
  expect((await makeClient().getAppConfig("5")).warnings).toEqual([
    "message 'm' to: unknown target 'w9'",
  ]);
  expect((await makeClient().getAppConfig("6")).warnings).toBeUndefined();
});

test("getAppConfig donne un id distinct aux actions d'entrée de chapitre héritées sans id (j10-006)", async () => {
  const m = { from: "ch1", event: "enter", action: "set" };
  server.use(
    http.get("https://core.test/v1/configs/by-item/5", () =>
      HttpResponse.json({
        config: {
          kind: "app",
          pages: [
            {
              id: "ch1",
              name: "Chapitre 1",
              layout: { type: "grid", breakpoints: {}, items: [] },
              onEnter: [
                { ...m, to: "var:a" },
                { ...m, id: "kept", to: "var:b" },
                { ...m, to: "var:c" },
              ],
            },
          ],
          layout: { type: "grid", breakpoints: {}, items: [] },
        },
      }),
    ),
  );
  const cfg = await makeClient().getAppConfig("5");
  expect(cfg.pages?.[0].onEnter?.map((x) => x.id)).toEqual(["ch1-enter-0", "kept", "ch1-enter-2"]);
});

test("getAppConfig throws when the config has no layout", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/5", () =>
      HttpResponse.json({
        id: "cfg-5",
        itemId: "5",
        kind: "map",
        config: { kind: "map", layout: null },
      }),
    ),
  );
  await expect(makeClient().getAppConfig("5")).rejects.toThrow();
});

test("getAppConfig appends ?mode=runtime when a mode is passed", async () => {
  let requestedUrl = "";
  server.use(
    http.get("https://core.test/v1/configs/by-item/5", ({ request }) => {
      requestedUrl = request.url;
      return HttpResponse.json({
        id: "cfg-5",
        itemId: "5",
        kind: "app",
        config: {
          kind: "app",
          theme: {},
          dataSources: [],
          messages: [],
          layout: { type: "grid", breakpoints: {}, items: [] },
        },
      });
    }),
  );
  await makeClient().getAppConfig("5", "runtime");
  expect(requestedUrl).toContain("mode=runtime");
});

test("getAppConfigSchema récupère le schéma JSON depuis le cœur", async () => {
  server.use(
    http.get("https://core.test/v1/schemas/app-config", () =>
      HttpResponse.json({ title: "BuilderConfig", type: "object", properties: {} }),
    ),
  );
  const schema = await makeClient().getAppConfigSchema();
  expect(schema.type).toBe("object");
  expect(schema.properties).toBeDefined();
});

test("saveAppConfig PUTs the app config by item", async () => {
  let body: any;
  server.use(
    http.put("https://core.test/v1/configs/by-item/5", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({ id: "cfg-5", itemId: "5", kind: "app", config: body });
    }),
  );
  await makeClient().saveAppConfig("5", {
    kind: "app",
    theme: {},
    dataSources: [],
    messages: [],
    layout: { type: "grid", breakpoints: {}, items: [] },
  });
  expect(body.kind).toBe("app");
  expect(body.layout.type).toBe("grid");
});

test("saveAppConfig sends the loaded version as If-Match and returns the new one (P09.05)", async () => {
  let ifMatch: string | null = "unset";
  server.use(
    http.get("https://core.test/v1/configs/by-item/5", () =>
      HttpResponse.json({
        id: "cfg-5",
        itemId: "5",
        kind: "app",
        version: 3,
        config: { kind: "app", layout: { type: "grid", breakpoints: {}, items: [] } },
      }),
    ),
    http.put("https://core.test/v1/configs/by-item/5", async ({ request }) => {
      ifMatch = request.headers.get("If-Match");
      return HttpResponse.json({ id: "cfg-5", itemId: "5", kind: "app", version: 4 });
    }),
  );
  const client = makeClient();
  const loaded = await client.getAppConfig("5");
  expect(loaded.baseVersion).toBe(3);
  expect(await client.saveAppConfig("5", loaded)).toBe(4);
  expect(ifMatch).toBe('"3"');
  // client historique (aucune version connue) : pas d'en-tête
  await client.saveAppConfig("5", { ...loaded, baseVersion: undefined });
  expect(ifMatch).toBe("*"); // REV-383 : écrasement explicite
});

test("getAppConfig/saveAppConfig round-trip interactions", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/9", () =>
      HttpResponse.json({
        config: {
          kind: "app",
          layout: { type: "grid", breakpoints: {}, items: [] },
          interactions: "auto",
        },
      }),
    ),
  );
  const config = await makeClient().getAppConfig("9");
  expect(config.interactions).toBe("auto");

  let putBody: Record<string, unknown> | null = null;
  server.use(
    http.put("https://core.test/v1/configs/by-item/9", async ({ request }) => {
      putBody = (await request.json()) as Record<string, unknown>;
      return HttpResponse.json({});
    }),
  );
  await makeClient().saveAppConfig("9", { ...config, interactions: "manual" });
  expect(putBody!.interactions).toBe("manual");
});

test("getAppConfig passes through the pages array when present", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/5", () =>
      HttpResponse.json({
        id: "cfg-5",
        itemId: "5",
        kind: "app",
        config: {
          kind: "app",
          theme: {},
          dataSources: [],
          messages: [],
          layout: { type: "grid", breakpoints: {}, items: [] },
          pages: [
            { id: "p1", name: "Accueil", layout: { type: "grid", breakpoints: {}, items: [] } },
          ],
        },
      }),
    ),
  );
  const cfg = await makeClient().getAppConfig("5");
  expect(cfg.pages).toEqual([
    { id: "p1", name: "Accueil", layout: { type: "grid", breakpoints: {}, items: [] } },
  ]);
});

test("saveAppConfig PUTs the pages array when present", async () => {
  let body: any;
  server.use(
    http.put("https://core.test/v1/configs/by-item/5", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({ id: "cfg-5", itemId: "5", kind: "app", config: body });
    }),
  );
  await makeClient().saveAppConfig("5", {
    kind: "app",
    theme: {},
    dataSources: [],
    messages: [],
    layout: { type: "grid", breakpoints: {}, items: [] },
    pages: [{ id: "p1", name: "Accueil", layout: { type: "grid", breakpoints: {}, items: [] } }],
  });
  expect(body.pages).toHaveLength(1);
  expect(body.pages[0].name).toBe("Accueil");
});

test("getAppConfig passes through the variables array when present", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/5", () =>
      HttpResponse.json({
        id: "cfg-5",
        itemId: "5",
        kind: "app",
        config: {
          kind: "app",
          theme: {},
          dataSources: [],
          messages: [],
          layout: { type: "grid", breakpoints: {}, items: [] },
          variables: [{ id: "v1", name: "message", initialValue: "salut" }],
        },
      }),
    ),
  );
  const cfg = await makeClient().getAppConfig("5");
  expect(cfg.variables).toEqual([{ id: "v1", name: "message", initialValue: "salut" }]);
});

test("saveAppConfig PUTs the variables array when present", async () => {
  let body: any;
  server.use(
    http.put("https://core.test/v1/configs/by-item/5", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({ id: "cfg-5", itemId: "5", kind: "app", config: body });
    }),
  );
  await makeClient().saveAppConfig("5", {
    kind: "app",
    theme: {},
    dataSources: [],
    messages: [],
    layout: { type: "grid", breakpoints: {}, items: [] },
    variables: [{ id: "v1", name: "message", initialValue: "salut" }],
  });
  expect(body.variables).toHaveLength(1);
  expect(body.variables[0].name).toBe("message");
});

test("createConfigItem seeds the layout from a template when templateId is given", async () => {
  let body: any = null;
  server.use(
    http.post("https://core.test/v1/configs", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({
        id: "cfg-1",
        kind: body.config.kind,
        itemId: "1",
        version: 1,
        config: body.config,
      });
    }),
  );
  await makeClient().createConfigItem({
    kind: "app",
    title: "T",
    owner: "o",
    templateId: "two-column",
  });
  expect(body.config.layout.items).toHaveLength(2);
  expect(body.config.layout.items[0].widget).toBe("text");
});

test("createConfigItem falls back to an empty layout when templateId is unknown", async () => {
  let body: any = null;
  server.use(
    http.post("https://core.test/v1/configs", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({
        id: "cfg-1",
        kind: body.config.kind,
        itemId: "1",
        version: 1,
        config: body.config,
      });
    }),
  );
  await makeClient().createConfigItem({
    kind: "app",
    title: "T",
    owner: "o",
    templateId: "does-not-exist",
  });
  expect(body.config.layout).toEqual({ type: "grid", breakpoints: {}, items: [] });
});

test("createConfigItem seeds dataSources and messages from a template that defines them", async () => {
  let body: any = null;
  server.use(
    http.post("https://core.test/v1/configs", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({
        id: "cfg-1",
        kind: body.config.kind,
        itemId: "1",
        version: 1,
        config: body.config,
      });
    }),
  );
  await makeClient().createConfigItem({
    kind: "app",
    title: "T",
    owner: "o",
    templateId: "application-de-saisie",
  });
  expect(body.config.dataSources).toHaveLength(1);
  expect(body.config.dataSources[0]).toMatchObject({ type: "features", layer: "incidents" });
  expect(body.config.messages).toHaveLength(1);
});

test("createConfigItem seeds pages and navigationMode from a story template", async () => {
  let body: any = null;
  server.use(
    http.post("https://core.test/v1/configs", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({
        id: "cfg-1",
        kind: body.config.kind,
        itemId: "1",
        version: 1,
        config: body.config,
      });
    }),
  );
  await makeClient().createConfigItem({
    kind: "app",
    title: "T",
    owner: "o",
    templateId: "story-cartographique",
  });
  expect(body.config.navigationMode).toBe("story");
  expect(body.config.pages).toHaveLength(3);
  expect(body.config.pages[0].onEnter[0].action).toBe("flyTo");
  // layout top-level reflète la première page (le cœur l'exige pour app/dashboard)
  expect(body.config.layout.items.length).toBeGreaterThan(0);
});

test("getPublicAppConfig reads the wrapped ConfigRead shape (config.layout, not top-level)", async () => {
  server.use(
    http.get("https://core.test/v1/public/configs/by-item/s1", () =>
      HttpResponse.json({
        id: "cfg-1",
        itemId: "s1",
        kind: "site",
        version: 1,
        config: {
          kind: "site",
          theme: {},
          dataSources: [],
          messages: [],
          pages: [],
          layout: {
            type: "grid",
            breakpoints: {},
            items: [
              { id: "w1", widget: "text", x: 0, y: 0, w: 4, h: 2, props: { text: "Bienvenue" } },
            ],
          },
        },
      }),
    ),
  );
  const cfg = await makeClient().getPublicAppConfig("s1");
  expect(cfg.layout).toBeDefined();
  expect(cfg.layout.items[0]).toMatchObject({ id: "w1", widget: "text" });
});

test("getPublicAppConfig throws when the config has no layout", async () => {
  server.use(
    http.get("https://core.test/v1/public/configs/by-item/s1", () =>
      HttpResponse.json({
        id: "cfg-1",
        itemId: "s1",
        kind: "site",
        config: { kind: "site", layout: null },
      }),
    ),
  );
  await expect(makeClient().getPublicAppConfig("s1")).rejects.toThrow();
});

test("getPublicAppConfig (AUD-075) synthétise un AppConfig carte pour un item map publié", async () => {
  server.use(
    http.get("https://core.test/v1/public/configs/by-item/m1", () =>
      HttpResponse.json({
        id: "cfg-m",
        itemId: "m1",
        kind: "map",
        version: 1,
        config: {
          kind: "map",
          map: {
            basemap: { style: "https://style.test/s.json" },
            view: { center: [2.1, 48.8], zoom: 9 },
            layers: [
              {
                id: "l1",
                title: "Communes",
                visible: true,
                kind: "feature",
                url: "https://core.test/v1/x",
              },
            ],
          },
        },
      }),
    ),
  );
  const cfg = await makeClient().getPublicAppConfig("m1");
  const w = cfg.layout.items[0];
  expect(w.widget).toBe("map");
  expect(w.props).toMatchObject({
    basemapStyle: "https://style.test/s.json",
    center: [2.1, 48.8],
    zoom: 9,
  });
  expect((w.props as { layers: unknown[] }).layers).toHaveLength(1);
});

test("getPublicAppConfig (AUD-075) synthétise carte+table pour un item dataset publié", async () => {
  server.use(
    http.get("https://core.test/v1/public/configs/by-item/d1", () =>
      HttpResponse.json({
        id: "cfg-d",
        itemId: "d1",
        kind: "dataset",
        version: 1,
        config: { kind: "dataset", dataset: { source: "collection", collectionId: "col-9" } },
      }),
    ),
  );
  const cfg = await makeClient().getPublicAppConfig("d1");
  expect(cfg.dataSources[0]).toMatchObject({ type: "features", layer: "col-9" });
  expect(cfg.layout.items.map((i) => i.widget)).toEqual(["map", "table"]);
});

test("getPublicAppConfig (AUD-075) refuse un dataset arcgis (pas de collection locale)", async () => {
  server.use(
    http.get("https://core.test/v1/public/configs/by-item/d2", () =>
      HttpResponse.json({
        id: "cfg-d2",
        itemId: "d2",
        kind: "dataset",
        config: { kind: "dataset", dataset: { source: "arcgis", arcgisItemId: "x" } },
      }),
    ),
  );
  await expect(makeClient().getPublicAppConfig("d2")).rejects.toThrow();
});

test("getAppConfig reads printLayout", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/5", () =>
      HttpResponse.json({
        config: {
          kind: "app",
          theme: {},
          dataSources: [],
          messages: [],
          layout: { type: "grid", breakpoints: {}, items: [] },
          printLayout: { pageSize: "a4", orientation: "portrait", title: "Rapport" },
        },
      }),
    ),
  );
  const config = await makeClient().getAppConfig("5");
  expect(config.printLayout).toEqual({ pageSize: "a4", orientation: "portrait", title: "Rapport" });
});

test("saveAppConfig round-trips printLayout without dropping it", async () => {
  let body: any;
  server.use(
    http.put("https://core.test/v1/configs/by-item/5", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({});
    }),
  );
  await makeClient().saveAppConfig("5", {
    kind: "app",
    theme: {},
    dataSources: [],
    messages: [],
    layout: { type: "grid", breakpoints: {}, items: [] },
    printLayout: { pageSize: "a3", orientation: "landscape" },
  });
  expect(body.printLayout).toEqual({ pageSize: "a3", orientation: "landscape" });
});

test("copilotTurn accepts an undefined itemId and a non-AppConfig currentConfig", async () => {
  const client = makeClient("abc");
  const fetchMock = vi
    .fn()
    .mockResolvedValue(
      new Response(JSON.stringify({ reply: "ok", clientOps: [] }), { status: 200 }),
    );
  vi.stubGlobal("fetch", fetchMock);

  const result = await client.copilotTurn(undefined, {
    message: "bonjour",
    history: [],
    mcpToken: "token",
    currentConfig: { sql: "SELECT 1" },
    clientTools: [],
    surface: "sql_lab",
  });

  expect(result).toEqual({ reply: "ok", clientOps: [] });
  const [, init] = fetchMock.mock.calls[0];
  const body = JSON.parse(init.body as string);
  expect(body.itemId).toBeUndefined();
  expect(body.surface).toBe("sql_lab");
  expect(body.currentConfig).toEqual({ sql: "SELECT 1" });
});

// B06 (plan C0) : le catalogue de manifestes passe par ItemClient (règle 1).
test("getWidgetManifests() reads the manifests of GET /v1/schemas/widgets", async () => {
  const manifest = { id: "chart", manifestVersion: 2 };
  server.use(
    http.get("https://core.test/v1/schemas/widgets", () =>
      HttpResponse.json({ widgets: { chart: {} }, manifests: { chart: manifest } }),
    ),
  );
  expect(await makeClient().getWidgetManifests?.()).toEqual({ chart: manifest });
});

test("look de l'app : relu (authentifié et public) et renvoyé à l'enregistrement", async () => {
  const config = {
    kind: "app",
    layout: { type: "grid", breakpoints: {}, items: [] },
    look: "terroir",
  };
  server.use(
    http.get("https://core.test/v1/configs/by-item/9", () => HttpResponse.json({ config })),
    http.get("https://core.test/v1/public/configs/by-item/9", () => HttpResponse.json({ config })),
  );
  const read = await makeClient().getAppConfig("9");
  expect(read.look).toBe("terroir");
  expect((await makeClient().getPublicAppConfig("9")).look).toBe("terroir");

  let putBody: Record<string, unknown> | null = null;
  server.use(
    http.put("https://core.test/v1/configs/by-item/9", async ({ request }) => {
      putBody = (await request.json()) as Record<string, unknown>;
      return HttpResponse.json({});
    }),
  );
  await makeClient().saveAppConfig("9", { ...read, look: "nordique" });
  expect(putBody!.look).toBe("nordique");
});
