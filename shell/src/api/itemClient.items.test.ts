// SPDX-License-Identifier: Apache-2.0
import { http, HttpResponse } from "msw";
import { server } from "../test/msw/server";
import { ApiError } from "./ApiError";
import { makeClient, makeClientWithShareToken } from "../test/itemClientTestClient";

// Les tests qui stubbent `fetch` (copilotTurn…) ne doivent pas fuir sur les suivants.
afterEach(() => vi.unstubAllGlobals());

test("request() attaches X-Share-Link-Token but no Authorization when only a share token is set", async () => {
  let auth: string | null = null;
  let shareHeader: string | null = null;
  server.use(
    http.get("https://core.test/v1/items/it1", ({ request }) => {
      auth = request.headers.get("authorization");
      shareHeader = request.headers.get("x-share-link-token");
      return HttpResponse.json({
        pk: "it1",
        resourceType: "app",
        title: "T",
        abstract: "",
        owner: "o",
        thumbnailUrl: null,
        date: "",
        configId: "c1",
        isPublished: false,
        license: "",
        language: "fr",
        permissions: {},
      });
    }),
  );
  await makeClientWithShareToken("share-tok-1").getItem("it1");
  expect(auth).toBeNull();
  expect(shareHeader).toBe("share-tok-1");
});

test("request() attaches no X-Share-Link-Token when getShareLinkToken is absent", async () => {
  let shareHeader: string | null = "not-checked";
  server.use(
    http.get("https://core.test/v1/items", ({ request }) => {
      shareHeader = request.headers.get("x-share-link-token");
      return HttpResponse.json({ items: [], total: 0, page: 1, pageSize: 12 });
    }),
  );
  await makeClient("abc").listItems({});
  expect(shareHeader).toBeNull();
});

test("createShareLink returns the raw token alongside url/expiresAt", async () => {
  server.use(
    http.post("https://core.test/v1/items/it1/share-links", () =>
      HttpResponse.json({
        url: "https://core.test/v1/share-links/tok-123",
        expiresAt: "2026-10-01",
        token: "tok-123",
      }),
    ),
  );
  const link = await makeClient("abc").createShareLink("it1", 7);
  expect(link.token).toBe("tok-123");
});

test("listItems sends the bearer token and scope", async () => {
  let auth: string | null = null;
  let url: string | null = null;
  server.use(
    http.get("https://core.test/v1/items", ({ request }) => {
      auth = request.headers.get("authorization");
      url = request.url;
      return HttpResponse.json({ items: [], total: 0, page: 1, pageSize: 12 });
    }),
  );
  await makeClient("abc").listItems({ scope: "shared", type: "app" });
  expect(auth).toBe("Bearer abc");
  expect(url).toContain("scope=shared");
  expect(url).toContain("type=app");
});

test("listItems serializes sort/owner/keywords (repeated keyword param)", async () => {
  let url: string | null = null;
  server.use(
    http.get("https://core.test/v1/items", ({ request }) => {
      url = request.url;
      return HttpResponse.json({ items: [], total: 0, page: 1, pageSize: 12 });
    }),
  );
  await makeClient("abc").listItems({
    sort: "title_asc",
    owner: "bob",
    keywords: ["a", "b"],
  });
  const params = new URL(url!).searchParams;
  expect(params.get("sort")).toBe("title_asc");
  expect(params.get("owner")).toBe("bob");
  expect(params.getAll("keyword")).toEqual(["a", "b"]);
});

test("getItemFacets requests /items/facets with q/type/scope/owner", async () => {
  let url: string | null = null;
  server.use(
    http.get("https://core.test/v1/items/facets", ({ request }) => {
      url = request.url;
      return HttpResponse.json({ owners: [], keywords: [] });
    }),
  );
  const facets = await makeClient("abc").getItemFacets({
    q: "incidents",
    type: "app",
    scope: "all",
    owner: "bob",
  });
  expect(facets).toEqual({ owners: [], keywords: [] });
  const params = new URL(url!).searchParams;
  expect(params.get("q")).toBe("incidents");
  expect(params.get("type")).toBe("app");
  expect(params.get("scope")).toBe("all");
  expect(params.get("owner")).toBe("bob");
});

test("getItem returns the item as-is (core owner is already a flat string)", async () => {
  const item = await makeClient().getItem("7");
  expect(item.pk).toBe("7");
  expect(item.owner).toBe("alice");
});

test("getItem missing returns 404 and throws", async () => {
  await expect(makeClient().getItem("404")).rejects.toThrow(/404/);
});

test("getMe maps camelCase fields", async () => {
  server.use(
    http.get("https://core.test/v1/me", () =>
      HttpResponse.json({
        id: "u1",
        username: "alice",
        firstName: "Alice",
        lastName: "Martin",
        role: { id: "role-1", name: "Créateur", slug: "creator" },
        privileges: ["catalog.manage", "maps.manage"],
      }),
    ),
  );
  const me = await makeClient().getMe();
  // GAP-65 (1/3) : id est désormais lu (n'était plus « dropped » comme
  // l'ancien titre de ce test l'affirmait) ; les champs absents de cette
  // réponse minimale (tenantId/email/tenantSlug/version/capabilities)
  // restent undefined — toEqual les ignore.
  expect(me).toEqual({
    id: "u1",
    username: "alice",
    firstName: "Alice",
    lastName: "Martin",
    role: { id: "role-1", name: "Créateur", slug: "creator" },
    privileges: ["catalog.manage", "maps.manage"],
  });
});

test("getMe lit id/email/tenantId/capabilities en plus des champs existants", async () => {
  server.use(
    http.get("https://core.test/v1/me", () =>
      HttpResponse.json({
        id: "u1",
        tenantId: "t1",
        tenantSlug: "acme",
        username: "alice",
        email: "alice@example.com",
        firstName: "Alice",
        lastName: "A",
        role: { id: "r1", name: "Créateur", slug: "creator" },
        privileges: ["maps.manage"],
        version: "1.2.3",
        capabilities: {
          readOnly: false,
          etlEnabled: true,
          exportEnabled: true,
          appExportEnabled: false,
          tileset3dEnabled: false,
          terrain3dEnabled: false,
          copilotEnabled: false,
          adminToolsEnabled: false,
        },
      }),
    ),
  );
  const me = await makeClient().getMe();
  expect(me.id).toBe("u1");
  expect(me.email).toBe("alice@example.com");
  expect(me.tenantId).toBe("t1");
  expect(me.capabilities.etlEnabled).toBe(true);
});

test("getMe surfaces the caller's privileges", async () => {
  server.use(
    http.get("https://core.test/v1/me", () =>
      HttpResponse.json({
        id: "u1",
        username: "alice",
        firstName: "Alice",
        lastName: "Martin",
        role: { id: "role-2", name: "Administrateur", slug: "admin" },
        privileges: ["admin.roles.manage", "admin.users.manage"],
      }),
    ),
  );
  const me = await makeClient().getMe();
  expect(me.role.slug).toBe("admin");
  expect(me.privileges).toContain("admin.roles.manage");
});

test("createConfigItem does not send owner in the request body", async () => {
  let body: unknown;
  server.use(
    http.post("https://core.test/v1/configs", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json(
        { id: "cfg-1", itemId: "99", kind: "app", version: 1, config: {} },
        { status: 201 },
      );
    }),
  );
  const item = await makeClient().createConfigItem({
    kind: "app",
    title: "My App",
    owner: "alice",
  });
  expect(body).not.toHaveProperty("owner");
  expect(item.owner).toBe("alice");
  expect(item.pk).toBe("99");
});

test("createConfigItem defaults interactions to auto for a new app", async () => {
  let posted: Record<string, unknown> | null = null;
  server.use(
    http.post("https://core.test/v1/configs", async ({ request }) => {
      posted = (await request.json()) as Record<string, unknown>;
      return HttpResponse.json({ id: "cfg-1", kind: "app", itemId: "1" }, { status: 201 });
    }),
  );
  await makeClient().createConfigItem({ kind: "app", title: "Test", owner: "alice" });
  expect((posted!.config as Record<string, unknown>).interactions).toBe("auto");
});

test("updateItem sends the patch camelCase, unchanged", async () => {
  let body: unknown;
  server.use(
    http.patch("https://core.test/v1/items/:pk", async ({ params, request }) => {
      body = await request.json();
      return HttpResponse.json({
        pk: String(params.pk),
        resourceType: "app",
        title: "Renamed",
        abstract: "",
        owner: "alice",
        thumbnailUrl: null,
        date: "",
        configId: null,
        isPublished: true,
      });
    }),
  );
  const item = await makeClient().updateItem("7", { title: "Renamed", isPublished: true });
  expect(body).toEqual({ title: "Renamed", isPublished: true });
  expect(item.title).toBe("Renamed");
});

test("uploadThumbnail POSTs multipart form data", async () => {
  let method: string | null = null;
  server.use(
    http.post("https://core.test/v1/items/:pk/thumbnail", ({ request }) => {
      method = request.method;
      return new HttpResponse(null, { status: 204 });
    }),
  );
  await makeClient().uploadThumbnail("7", new File(["x"], "thumb.png", { type: "image/png" }));
  expect(method).toBe("POST");
});

test("deleteItem tolerates a 404 as success", async () => {
  server.use(
    http.delete(
      "https://core.test/v1/configs/by-item/:pk",
      () => new HttpResponse(null, { status: 404 }),
    ),
  );
  await expect(makeClient().deleteItem("nope")).resolves.toBeUndefined();
});

test("deleteItem relaie le detail du 409 (kinds référençants) dans le message d'erreur", async () => {
  server.use(
    http.delete("https://core.test/v1/configs/by-item/:pk", () =>
      HttpResponse.json(
        { detail: "still referenced by config kind(s): app, alert" },
        { status: 409 },
      ),
    ),
  );
  await expect(makeClient().deleteItem("used")).rejects.toThrow(
    /still referenced by config kind\(s\): app, alert/,
  );
});

test("P22.04 : les appels authFetch lèvent une ApiError RFC 7807 (detail, errors, Retry-After)", async () => {
  const problem = (status: number, body: Record<string, unknown>, headers = {}) =>
    HttpResponse.json(body, {
      status,
      headers: { "Content-Type": "application/problem+json", ...headers },
    });
  server.use(
    http.get("https://core.test/v1/extensions", () =>
      problem(500, { title: "Erreur", detail: "base indisponible" }),
    ),
    http.get("https://core.test/v1/harvest/feature-layers", () =>
      problem(429, { title: "Trop", detail: "ralentis" }, { "Retry-After": "7" }),
    ),
    http.post("https://core.test/v1/collections/c1/items", () =>
      problem(422, {
        title: "Validation",
        detail: "1 champ invalide",
        errors: [{ field: "nom", code: "required", message: "requis" }],
      }),
    ),
  );
  const client = makeClient();
  await expect(client.listActiveExtensions()).rejects.toMatchObject({
    name: "ApiError",
    status: 500,
    detail: "base indisponible",
  });
  await expect(client.listFeatureLayers()).rejects.toMatchObject({
    status: 429,
    retryAfter: 7,
  });
  await expect(
    client.createFeature("c1", { type: "Feature", properties: {}, geometry: null }),
  ).rejects.toMatchObject({
    name: "FeatureValidationError",
    errors: [{ field: "nom", code: "required", message: "requis" }],
  });
});

test("listGroups maps name to title", async () => {
  const groups = await makeClient().listGroups();
  expect(groups).toEqual([
    { id: "10", title: "Équipe A" },
    { id: "11", title: "Équipe B" },
  ]);
});

test("createGroup crée un groupe (POST /groups)", async () => {
  server.use(
    http.post("https://core.test/v1/groups", async ({ request }) => {
      const body = (await request.json()) as { name: string };
      expect(body.name).toBe("Équipe SIG");
      return HttpResponse.json({ id: "g1", name: "Équipe SIG" }, { status: 201 });
    }),
  );
  const group = await makeClient().createGroup("Équipe SIG");
  expect(group).toEqual({ id: "g1", title: "Équipe SIG" });
});

test("addGroupMember pose un message clair sur un 404", async () => {
  server.use(
    http.post("https://core.test/v1/groups/g1/members", () =>
      HttpResponse.json({ detail: "group or user not found" }, { status: 404 }),
    ),
  );
  await expect(makeClient().addGroupMember("g1", "u2")).rejects.toThrow(
    /groupe.*n'existe pas.*créateur/i,
  );
});

test("addGroupMember réussit (204) sans lever", async () => {
  server.use(
    http.post(
      "https://core.test/v1/groups/g1/members",
      () => new HttpResponse(null, { status: 204 }),
    ),
  );
  await expect(makeClient().addGroupMember("g1", "u2")).resolves.toBeUndefined();
});

test("getSharing passes through the core's Sharing shape directly", async () => {
  const sharing = await makeClient().getSharing("7");
  expect(sharing).toEqual({ public: true, groups: [{ groupId: "10", role: "editor" }] });
});

test("setSharing PUTs the sharing object as-is", async () => {
  let body: unknown;
  server.use(
    http.put("https://core.test/v1/items/:pk/sharing", async ({ request }) => {
      body = await request.json();
      return new HttpResponse(null, { status: 204 });
    }),
  );
  await makeClient().setSharing("7", {
    public: false,
    groups: [{ groupId: "10", role: "viewer" }],
  });
  expect(body).toEqual({ public: false, groups: [{ groupId: "10", role: "viewer" }] });
});

test("createShareLink crée un lien avec une échéance", async () => {
  server.use(
    http.post("https://core.test/v1/items/it1/share-links", async ({ request }) => {
      const body = (await request.json()) as { ttlDays: number };
      expect(body.ttlDays).toBe(30);
      return HttpResponse.json(
        { url: "https://core.test/share-links/eyJ...", expiresAt: "2026-10-05T00:00:00" },
        { status: 201 },
      );
    }),
  );
  const link = await makeClient().createShareLink("it1", 30);
  expect(link.url).toContain("/share-links/");
  expect(link.expiresAt).toBe("2026-10-05T00:00:00");
});

test("listShareLinks retourne la liste avec son statut", async () => {
  server.use(
    http.get("https://core.test/v1/items/it1/share-links", () =>
      HttpResponse.json([
        { id: "sl1", expiresAt: "2026-10-05T00:00:00", revoked: false },
        { id: "sl2", expiresAt: "2026-09-10T00:00:00", revoked: true },
      ]),
    ),
  );
  const links = await makeClient().listShareLinks("it1");
  expect(links).toEqual([
    { id: "sl1", expiresAt: "2026-10-05T00:00:00", revoked: false },
    { id: "sl2", expiresAt: "2026-09-10T00:00:00", revoked: true },
  ]);
});

test("revokeShareLink DELETE le lien indiqué", async () => {
  let deletedPath = "";
  server.use(
    http.delete("https://core.test/v1/items/it1/share-links/:linkId", ({ params }) => {
      deletedPath = String(params.linkId);
      return new HttpResponse(null, { status: 204 });
    }),
  );
  await makeClient().revokeShareLink("it1", "sl1");
  expect(deletedPath).toBe("sl1");
});

test("getItemBySlug requests /public/sites/{slug} and returns the item", async () => {
  let url: string | null = null;
  server.use(
    http.get("https://core.test/v1/public/sites/mon-portail", ({ request }) => {
      url = request.url;
      return HttpResponse.json({
        pk: "s1",
        resourceType: "site",
        slug: "mon-portail",
        title: "Portail",
        abstract: "",
        owner: "alice",
        thumbnailUrl: null,
        date: "",
        configId: "cfg-1",
        isPublished: true,
      });
    }),
  );
  const item = await makeClient().getItemBySlug("mon-portail");
  expect(url).toBe("https://core.test/v1/public/sites/mon-portail");
  expect(item.slug).toBe("mon-portail");
  expect(item.pk).toBe("s1");
});

test("getItemBySlug propagates a 404 as a rejection", async () => {
  server.use(
    http.get(
      "https://core.test/v1/public/sites/nexiste-pas",
      () => new HttpResponse(null, { status: 404 }),
    ),
  );
  await expect(makeClient().getItemBySlug("nexiste-pas")).rejects.toThrow();
});

test("getPublicItem (AUD-075) lit /public/items/{id} sans passer par /items", async () => {
  server.use(
    http.get("https://core.test/v1/public/items/p1", () =>
      HttpResponse.json({ pk: "p1", title: "Publié" }),
    ),
  );
  expect(await makeClient().getPublicItem("p1")).toMatchObject({ pk: "p1" });
});

test("createConfigItem transmits the slug in the POST body when given", async () => {
  let body: any;
  server.use(
    http.post("https://core.test/v1/configs", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({
        id: "cfg-1",
        itemId: "s1",
        kind: "site",
        version: 1,
        config: body.config,
      });
    }),
  );
  const item = await makeClient().createConfigItem({
    kind: "site",
    title: "Portail",
    owner: "alice",
    slug: "mon-portail",
  });
  expect(body.slug).toBe("mon-portail");
  expect(body.config.kind).toBe("site");
  expect(item.slug).toBe("mon-portail");
});

test("createConfigItem omits slug from the POST body when not given", async () => {
  let body: any;
  server.use(
    http.post("https://core.test/v1/configs", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({
        id: "cfg-1",
        itemId: "1",
        kind: "app",
        version: 1,
        config: body.config,
      });
    }),
  );
  await makeClient().createConfigItem({ kind: "app", title: "T", owner: "o" });
  expect(body).not.toHaveProperty("slug");
});

test("listPublicItems calls GET /public/items with type/tag/page/pageSize", async () => {
  let url: string | null = null;
  server.use(
    http.get("https://core.test/v1/public/items", ({ request }) => {
      url = request.url;
      return HttpResponse.json({ items: [], total: 0, page: 1, pageSize: 6 });
    }),
  );
  await makeClient().listPublicItems({ type: "app", tag: "risques", page: 1, pageSize: 6 });
  expect(url).toContain("type=app");
  expect(url).toContain("tag=risques");
  expect(url).toContain("page=1");
  expect(url).toContain("pageSize=6");
});

test("listPublicItems round-trips keywords from the response", async () => {
  server.use(
    http.get("https://core.test/v1/public/items", () =>
      HttpResponse.json({
        items: [
          {
            pk: "8",
            resourceType: "app",
            title: "Carte des risques",
            abstract: "",
            owner: "alice",
            thumbnailUrl: null,
            date: "2026-01-01",
            configId: null,
            isPublished: true,
            keywords: ["risques"],
          },
        ],
        total: 1,
        page: 1,
        pageSize: 12,
      }),
    ),
  );
  const page = await makeClient().listPublicItems();
  expect(page.items[0].keywords).toEqual(["risques"]);
});

test("listConfigRevisions résout la config par item puis lit ses révisions", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/app-1", () =>
      HttpResponse.json({ id: "cfg-1", itemId: "app-1", kind: "app", config: { kind: "app" } }),
    ),
    http.get("https://core.test/v1/configs/cfg-1/revisions", () =>
      HttpResponse.json([
        { version: 1, created_at: "2026-08-01T10:00:00" },
        { version: 2, created_at: "2026-08-02T11:00:00" },
      ]),
    ),
  );
  const client = makeClient();
  expect(await client.listConfigRevisions("app-1")).toEqual([
    { version: 1, createdAt: "2026-08-01T10:00:00" },
    { version: 2, createdAt: "2026-08-02T11:00:00" },
  ]);
});

test("rollbackConfig poste la version demandée sur la config résolue", async () => {
  let posted: { version: number } | null = null;
  server.use(
    http.get("https://core.test/v1/configs/by-item/app-1", () =>
      HttpResponse.json({ id: "cfg-1", itemId: "app-1", kind: "app", config: { kind: "app" } }),
    ),
    http.post("https://core.test/v1/configs/cfg-1/rollback", async ({ request }) => {
      posted = (await request.json()) as { version: number };
      return HttpResponse.json({});
    }),
  );
  const client = makeClient();
  await client.rollbackConfig("app-1", 3);
  expect(posted).toEqual({ version: 3 });
});

test("rollbackConfig propage l'erreur quand le serveur refuse la version", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/app-1", () =>
      HttpResponse.json({ id: "cfg-1", itemId: "app-1", kind: "app", config: { kind: "app" } }),
    ),
    http.post(
      "https://core.test/v1/configs/cfg-1/rollback",
      () => new HttpResponse(null, { status: 422 }),
    ),
  );
  const client = makeClient();
  await expect(client.rollbackConfig("app-1", 1)).rejects.toThrow();
});

test("F04 : getConfigRevision lit le contenu d'une version de la config résolue", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/app-1", () =>
      HttpResponse.json({ id: "cfg-1", itemId: "app-1", kind: "app", config: { kind: "app" } }),
    ),
    http.get("https://core.test/v1/configs/cfg-1/revisions/2", () =>
      HttpResponse.json({ id: "cfg-1", version: 2, config: { kind: "app", title: "v2" } }),
    ),
  );
  const client = makeClient();
  expect(await client.getConfigRevision?.("app-1", 2)).toEqual({ kind: "app", title: "v2" });
});

test("getAuthToken exposes the client's current token", () => {
  const client = makeClient("secret-token");
  expect(client.getAuthToken?.()).toBe("secret-token");
});

test("getCoreUrl exposes the client's configured core API origin, versioned under /v1", () => {
  // SP-57b : nouveau contrat — createBase() ajoute /v1 une seule fois à la
  // source (pas une régression, cf. spec §2.4/plan Task 6 Step 1).
  const client = makeClient("secret-token");
  expect(client.getCoreUrl?.()).toBe("https://core.test/v1");
});

test("REV-317 : updateItem envoie baseUpdatedAt en If-Match (hors corps) ; sans lui, `*` (REV-383) ; 412 -> ApiError", async () => {
  let ifMatch: string | null = "unset";
  let body: any;
  server.use(
    http.patch("https://core.test/v1/items/i-1", async ({ request }) => {
      ifMatch = request.headers.get("If-Match");
      body = await request.json();
      if (ifMatch === '"old"')
        return HttpResponse.json({ detail: "stale version" }, { status: 412 });
      return HttpResponse.json({ pk: "i-1", title: "T" });
    }),
  );
  const client = makeClient();
  await client.updateItem("i-1", { title: "T", baseUpdatedAt: "2026-01-01T00:00:00" });
  expect(ifMatch).toBe('"2026-01-01T00:00:00"');
  expect(body).toEqual({ title: "T" });
  await client.updateItem("i-1", { title: "T" });
  expect(ifMatch).toBe("*"); // REV-383 : écrasement explicite
  await expect(client.updateItem("i-1", { baseUpdatedAt: "old" })).rejects.toMatchObject({
    status: 412,
  });
});

// Re-revue T10-12 m4 : les jumelles qui reconstruisent ou relaient l'ApiError gardent `code`/quota.
test.each([
  ["uploadMapIcon", "https://core.test/v1/map-icons"],
  ["importXlsForm", "https://core.test/v1/xlsform/import"],
])("%s keeps the problem+json code and quota", async (method, url) => {
  server.use(
    http.post(url, () =>
      HttpResponse.json(
        {
          type: "quota-exceeded",
          title: "Quota",
          status: 413,
          detail: "quota dépassé",
          code: "quota_exceeded",
          quota: "storage",
          current: 2,
          limit: 1,
        },
        { status: 413, headers: { "Content-Type": "application/problem+json" } },
      ),
    ),
  );
  const client = makeClient("abc") as unknown as Record<
    string,
    (...a: unknown[]) => Promise<unknown>
  >;
  const file = new File(["x"], "f.png", { type: "image/png" });
  const error = await client[method](file, "Logo", "generic").catch((e: unknown) => e);
  expect(error).toBeInstanceOf(ApiError);
  expect((error as ApiError).code).toBe("quota_exceeded");
  expect((error as ApiError).quota).toEqual({ kind: "storage", current: 2, limit: 1 });
});
