// SPDX-License-Identifier: Apache-2.0
import { http, HttpResponse } from "msw";
import { server } from "../test/msw/server";
import { makeClient } from "../test/itemClientTestClient";

// Les tests qui stubbent `fetch` (copilotTurn…) ne doivent pas fuir sur les suivants.
afterEach(() => vi.unstubAllGlobals());

test("listActiveExtensions maps the core's /extensions response to ExtensionManifest[]", async () => {
  let auth: string | null = null;
  server.use(
    http.get("https://core.test/v1/extensions", ({ request }) => {
      auth = request.headers.get("authorization");
      return HttpResponse.json({
        extensions: [
          {
            id: "acme.gauge",
            tag: "gauge-extension-widget",
            label: "Jauge (extension)",
            moduleUrl: "https://example.com/gauge.js",
            props: [{ name: "initial", type: "number", label: "Valeur initiale", default: 0 }],
            events: ["changed"],
            actions: ["reset"],
            defaultSize: { w: 2, h: 2 },
            permissions: { collections: "all" },
          },
        ],
      });
    }),
  );
  const result = await makeClient("abc").listActiveExtensions();
  expect(auth).toBe("Bearer abc");
  expect(result).toEqual([
    {
      type: "acme.gauge",
      tag: "gauge-extension-widget",
      label: "Jauge (extension)",
      moduleUrl: "https://example.com/gauge.js",
      props: [{ name: "initial", type: "number", label: "Valeur initiale", default: 0 }],
      events: ["changed"],
      actions: ["reset"],
      defaultSize: { w: 2, h: 2 },
      permissions: { collections: "all" },
    },
  ]);
});

test("listAllExtensions requests all=true and keeps the enabled flag", async () => {
  let url: string | null = null;
  server.use(
    http.get("https://core.test/v1/extensions", ({ request }) => {
      url = request.url;
      return HttpResponse.json({
        extensions: [
          {
            id: "acme.gauge",
            tag: "gauge-extension-widget",
            label: "Jauge (extension)",
            moduleUrl: "https://example.com/gauge.js",
            props: [],
            events: [],
            actions: [],
            defaultSize: { w: 2, h: 2 },
            permissions: { collections: "all" },
            enabled: false,
          },
        ],
      });
    }),
  );
  const result = await makeClient().listAllExtensions();
  expect(url).toContain("all=true");
  expect(result).toEqual([
    {
      type: "acme.gauge",
      tag: "gauge-extension-widget",
      label: "Jauge (extension)",
      moduleUrl: "https://example.com/gauge.js",
      props: [],
      events: [],
      actions: [],
      defaultSize: { w: 2, h: 2 },
      permissions: { collections: "all" },
      enabled: false,
      // ADR 0043 § 2 : absent = hors liste blanche compose_ui (fermé par défaut).
      composable: false,
    },
  ]);
});

test("setExtensionEnabled PATCHes the extension with the new enabled value", async () => {
  let body: unknown;
  server.use(
    http.patch("https://core.test/v1/extensions/acme.gauge", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({ id: "acme.gauge" });
    }),
  );
  await makeClient().setExtensionEnabled("acme.gauge", false);
  expect(body).toEqual({ enabled: false });
});

test("launchAdminTool POSTs to /admin-tools/launch/{tool} and returns the url", async () => {
  server.use(
    http.post("https://core.test/v1/admin-tools/launch/titiler", () =>
      HttpResponse.json({ url: "https://core.test/v1/admin-tools/session/titiler", token: "abc" }),
    ),
  );
  const result = await makeClient().launchAdminTool("titiler");
  expect(result).toEqual({ url: "https://core.test/v1/admin-tools/session/titiler", token: "abc" });
});

test("getPrivilegeCatalog returns the catalog as-is", async () => {
  server.use(
    http.get("https://core.test/v1/roles/catalog", () =>
      HttpResponse.json([
        {
          privilege: "admin.harvest.manage",
          domain: "admin",
          labelKey: "roles.privilege.adminHarvestManage",
        },
      ]),
    ),
  );
  const catalog = await makeClient().getPrivilegeCatalog();
  expect(catalog).toHaveLength(1);
  expect(catalog[0].privilege).toBe("admin.harvest.manage");
});

test("listRoles/createRole/updateRole/deleteRole round-trip", async () => {
  let roles = [
    {
      id: "r1",
      name: "Support",
      slug: "abc",
      isBuiltIn: false,
      privileges: ["admin.harvest.manage"],
    },
  ];
  server.use(
    http.get("https://core.test/v1/roles", () => HttpResponse.json(roles)),
    http.post("https://core.test/v1/roles", async ({ request }) => {
      const body = (await request.json()) as { name: string; privileges: string[] };
      const created = { id: "r2", slug: "def", isBuiltIn: false, ...body };
      roles = [...roles, created];
      return HttpResponse.json(created, { status: 201 });
    }),
    http.patch("https://core.test/v1/roles/r1", async ({ request }) => {
      const patch = (await request.json()) as Record<string, unknown>;
      return HttpResponse.json({ ...roles[0], ...patch });
    }),
    http.delete("https://core.test/v1/roles/r1", () => new HttpResponse(null, { status: 204 })),
  );
  const client = makeClient();
  expect(await client.listRoles()).toEqual(roles);
  const created = await client.createRole({ name: "Analyste+", privileges: ["analytics.view"] });
  expect(created.id).toBe("r2");
  const updated = await client.updateRole("r1", { name: "Support+" });
  expect(updated.name).toBe("Support+");
  await expect(client.deleteRole("r1")).resolves.toBeUndefined();
});

test("listUsers/updateUserRole round-trip, avec recherche et pagination dans la query string", async () => {
  let lastUrl = "";
  const users = [
    { id: "u1", username: "alice", roleSlug: "admin" },
    { id: "u2", username: "bob", roleSlug: "reader" },
  ];
  server.use(
    http.get("https://core.test/v1/users", ({ request }) => {
      lastUrl = request.url;
      return HttpResponse.json({ users, total: 2 });
    }),
    http.patch("https://core.test/v1/users/u2", async ({ request }) => {
      const body = (await request.json()) as { roleId: string };
      return HttpResponse.json({ id: "u2", username: "bob", roleSlug: body.roleId });
    }),
  );
  const client = makeClient();
  const page = await client.listUsers({ page: 2, pageSize: 25, q: "ali" });
  expect(page).toEqual({ users, total: 2 });
  const url = new URL(lastUrl);
  expect(url.searchParams.get("page")).toBe("2");
  expect(url.searchParams.get("pageSize")).toBe("25");
  expect(url.searchParams.get("q")).toBe("ali");

  const updated = await client.updateUserRole("u2", "admin");
  expect(updated).toEqual({ id: "u2", username: "bob", roleSlug: "admin" });
});

test("listUsers omet q de la query string quand il n'est pas fourni", async () => {
  let lastUrl = "";
  server.use(
    http.get("https://core.test/v1/users", ({ request }) => {
      lastUrl = request.url;
      return HttpResponse.json({ users: [], total: 0 });
    }),
  );
  await makeClient().listUsers({ page: 1, pageSize: 50 });
  const url = new URL(lastUrl);
  expect(url.searchParams.has("q")).toBe(false);
});

test("listUsageTasks builds the query string and returns tasks+total", async () => {
  let lastUrl = "";
  server.use(
    http.get("https://core.test/v1/usage/tasks", ({ request }) => {
      lastUrl = request.url;
      return HttpResponse.json({
        tasks: [
          {
            id: 1,
            actorId: "u1",
            action: "pipeline.run",
            objectType: "pipeline",
            objectId: "p1",
            createdAt: "2026-09-01T00:00:00Z",
          },
        ],
        total: 1,
        page: 1,
        pageSize: 50,
      });
    }),
  );
  const result = await makeClient().listUsageTasks({ page: 1, pageSize: 50 });
  const url = new URL(lastUrl);
  expect(url.searchParams.get("page")).toBe("1");
  expect(url.searchParams.get("pageSize")).toBe("50");
  expect(url.searchParams.has("actorId")).toBe(false);
  expect(result.total).toBe(1);
  expect(result.tasks[0].action).toBe("pipeline.run");
});

test("listUsageTasks passes actorId when provided", async () => {
  let lastUrl = "";
  server.use(
    http.get("https://core.test/v1/usage/tasks", ({ request }) => {
      lastUrl = request.url;
      return HttpResponse.json({ tasks: [], total: 0, page: 1, pageSize: 50 });
    }),
  );
  await makeClient().listUsageTasks({ page: 1, pageSize: 50, actorId: "u2" });
  const url = new URL(lastUrl);
  expect(url.searchParams.get("actorId")).toBe("u2");
});

test("getUsageSummary sends since/until/limit as query params", async () => {
  let lastUrl = "";
  server.use(
    http.get("https://core.test/v1/usage/summary", ({ request }) => {
      lastUrl = request.url;
      return HttpResponse.json({
        byActor: [{ actorId: "u1", actorUsername: "alice", count: 3 }],
        byResource: [{ objectType: "collection", objectId: "c1", count: 2 }],
        totalActions: 3,
        windowStart: "2026-08-01T00:00:00Z",
        windowEnd: "2026-09-01T00:00:00Z",
      });
    }),
  );
  const result = await makeClient().getUsageSummary({
    since: "2026-08-01T00:00:00Z",
    until: "2026-09-01T00:00:00Z",
    limit: 10,
  });
  const url = new URL(lastUrl);
  expect(url.searchParams.get("since")).toBe("2026-08-01T00:00:00Z");
  expect(url.searchParams.get("until")).toBe("2026-09-01T00:00:00Z");
  expect(url.searchParams.get("limit")).toBe("10");
  expect(result.totalActions).toBe(3);
  expect(result.byActor[0].actorUsername).toBe("alice");
});

test("getUsageSummary with no params sends no query string", async () => {
  let lastUrl = "";
  server.use(
    http.get("https://core.test/v1/usage/summary", ({ request }) => {
      lastUrl = request.url;
      return HttpResponse.json({
        byActor: [],
        byResource: [],
        totalActions: 0,
        windowStart: "2026-08-01T00:00:00Z",
        windowEnd: "2026-09-01T00:00:00Z",
      });
    }),
  );
  await makeClient().getUsageSummary();
  const url = new URL(lastUrl);
  expect(url.search).toBe("");
});

// Coffre de secrets connecteur (GAP-43, SP-53) — patron MSW identique aux
// tests createAlertRuleItem/getAlertRuleConfig ci-dessus, pas de "mockFetch"
// dans ce dépôt (piège CLAUDE.md n°3, le texte littéral de la spec suppose
// un helper qui n'existe pas ici).
test("listSecrets calls GET /secrets", async () => {
  server.use(
    http.get("https://core.test/v1/secrets", () =>
      HttpResponse.json([
        { id: "s1", name: "arcgis-key", kind: "api_key", createdAt: "t", updatedAt: "t" },
      ]),
    ),
  );
  const result = await makeClient().listSecrets();
  expect(result).toEqual([
    { id: "s1", name: "arcgis-key", kind: "api_key", createdAt: "t", updatedAt: "t" },
  ]);
});

test("createSecret posts the payload and returns the summary (no ciphertext echoed back)", async () => {
  let body: any;
  server.use(
    http.post("https://core.test/v1/secrets", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json(
        { id: "s2", name: "n", kind: "bearer_token", createdAt: "t", updatedAt: "t" },
        { status: 201 },
      );
    }),
  );
  const result = await makeClient().createSecret({
    name: "n",
    payload: { kind: "bearer_token", token: "x" },
  });
  expect(body).toEqual({ name: "n", payload: { kind: "bearer_token", token: "x" } });
  expect(result).toEqual({
    id: "s2",
    name: "n",
    kind: "bearer_token",
    createdAt: "t",
    updatedAt: "t",
  });
});

test("updateSecret envoie PUT /secrets/{id} avec le payload entier (REV-297)", async () => {
  let body: any;
  let method = "";
  server.use(
    http.put("https://core.test/v1/secrets/s1", async ({ request }) => {
      method = request.method;
      body = await request.json();
      return HttpResponse.json({
        id: "s1",
        name: "n",
        kind: "bearer_token",
        createdAt: "t",
        updatedAt: "t2",
      });
    }),
  );
  const result = await makeClient().updateSecret("s1", { kind: "bearer_token", token: "y" });
  expect(method).toBe("PUT");
  expect(body).toEqual({ payload: { kind: "bearer_token", token: "y" } });
  expect(result.updatedAt).toBe("t2");
});

test("deleteSecret calls DELETE /secrets/{id}", async () => {
  let method = "";
  server.use(
    http.delete("https://core.test/v1/secrets/s1", ({ request }) => {
      method = request.method;
      return new HttpResponse(null, { status: 204 });
    }),
  );
  await makeClient().deleteSecret("s1");
  expect(method).toBe("DELETE");
});

// Q09 : replis des réponses partielles (extensions, sources moissonnées, /health) et pagination.
test("extensions et sources moissonnées : réponse sans liste => tableau vide", async () => {
  server.use(
    http.get("https://core.test/v1/extensions", () => HttpResponse.json({})),
    http.get("https://core.test/v1/harvest/sources", () => HttpResponse.json({})),
  );
  const client = makeClient("tok");
  expect(await client.listActiveExtensions()).toEqual([]);
  expect(await client.listAllExtensions()).toEqual([]);
  expect(await client.listHarvestSources()).toEqual([]);
});

test("getJobsBacklog : /health non versionné ; KO ou champ absent => null", async () => {
  let reply: () => Response = () => HttpResponse.json({ jobsBacklog: { pending: 3 } });
  server.use(http.get("https://core.test/health", () => reply()));
  const client = makeClient("tok");
  expect(await client.getJobsBacklog()).toEqual({ pending: 3 });
  reply = () => HttpResponse.json({});
  expect(await client.getJobsBacklog()).toBeNull();
  reply = () => new HttpResponse(null, { status: 503 });
  expect(await client.getJobsBacklog()).toBeNull();
});

test("listHarvestSourceRecords : limit/offset seulement s'ils sont fournis", async () => {
  const urls: string[] = [];
  server.use(
    http.get("https://core.test/v1/harvest/sources/s1/records", ({ request }) => {
      urls.push(new URL(request.url).search);
      return HttpResponse.json({ records: [], total: 0 });
    }),
  );
  const client = makeClient("tok");
  await client.listHarvestSourceRecords("s1");
  await client.listHarvestSourceRecords("s1", { limit: 0, offset: 20 });
  expect(urls).toEqual(["", "?limit=0&offset=20"]);
});
