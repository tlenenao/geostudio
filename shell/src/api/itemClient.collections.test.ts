// SPDX-License-Identifier: Apache-2.0
import { http, HttpResponse } from "msw";
import { server } from "../test/msw/server";
import { FeatureValidationError, SqlQueryError } from "./itemClient";
import { makeClient, makeClientWithShareToken } from "../test/itemClientTestClient";

// Les tests qui stubbent `fetch` (copilotTurn…) ne doivent pas fuir sur les suivants.
afterEach(() => vi.unstubAllGlobals());

test("getCollectionSchema returns the introspected fields", async () => {
  server.use(
    http.get("https://core.test/v1/collections/incidents/schema", () =>
      HttpResponse.json({
        collection: "incidents",
        pk: "id",
        geometry: { column: "geom", type: "Point", srid: 4326 },
        fields: [
          { name: "titre", type: "string", required: true, maxLength: 120 },
          { name: "gravite", type: "enum", required: true, values: ["faible", "moyenne", "haute"] },
          { name: "nb_victimes", type: "integer", required: false },
        ],
      }),
    ),
  );
  const schema = await makeClient().getCollectionSchema("incidents");
  expect(schema.geometry).toEqual({ column: "geom", type: "Point", srid: 4326 });
  expect(schema.fields).toHaveLength(3);
  expect(schema.fields[0]).toEqual({
    name: "titre",
    type: "string",
    required: true,
    maxLength: 120,
  });
});

test("getCollectionProfile appelle GET /collections/{id}/profile (REV-117)", async () => {
  server.use(
    http.get("https://core.test/v1/collections/parcs/profile", () =>
      HttpResponse.json({
        rowCount: 2,
        sampled: false,
        truncatedColumns: false,
        pending: false,
        columns: [{ name: "nom", type: "string", nonNull: 2, nulls: 0 }],
        geometry: null,
      }),
    ),
  );
  const profile = await makeClient().getCollectionProfile("parcs");
  expect(profile.rowCount).toBe(2);
  expect(profile.columns[0].name).toBe("nom");
});

test("createFeature sends a GeoJSON Feature with the bearer token and returns the new id", async () => {
  let auth: string | null = null;
  let body: unknown;
  server.use(
    http.post("https://core.test/v1/collections/incidents/items", async ({ request }) => {
      auth = request.headers.get("authorization");
      body = await request.json();
      return HttpResponse.json({ id: 42 }, { status: 201 });
    }),
  );
  const result = await makeClient("abc").createFeature("incidents", {
    type: "Feature",
    properties: { titre: "Fuite d'eau" },
    geometry: null,
  });
  expect(auth).toBe("Bearer abc");
  expect(body).toEqual({ type: "Feature", properties: { titre: "Fuite d'eau" }, geometry: null });
  expect(result).toEqual({ id: 42 });
});

test("createFeature throws FeatureValidationError with field errors on 400", async () => {
  server.use(
    http.post("https://core.test/v1/collections/incidents/items", () =>
      HttpResponse.json(
        {
          errors: [{ field: "titre", code: "missing_required", message: "'titre' is required" }],
        },
        { status: 400 },
      ),
    ),
  );
  const err = await makeClient()
    .createFeature("incidents", { type: "Feature", properties: {}, geometry: null })
    .catch((e) => e);
  expect(err).toBeInstanceOf(FeatureValidationError);
  expect((err as FeatureValidationError).errors).toEqual([
    { field: "titre", code: "missing_required", message: "'titre' is required" },
  ]);
});

test("createFeature throws a plain Error with the server message on 403", async () => {
  server.use(
    http.post("https://core.test/v1/collections/incidents/items", () =>
      HttpResponse.json({ detail: "collection is not editable" }, { status: 403 }),
    ),
  );
  await expect(
    makeClient().createFeature("incidents", { type: "Feature", properties: {}, geometry: null }),
  ).rejects.toThrow("collection is not editable");
});

test("updateFeature sends a PUT and resolves on 204", async () => {
  let body: unknown;
  server.use(
    http.put("https://core.test/v1/collections/incidents/items/7", async ({ request }) => {
      body = await request.json();
      return new HttpResponse(null, { status: 204 });
    }),
  );
  await makeClient().updateFeature("incidents", "7", {
    type: "Feature",
    properties: { titre: "Mise à jour" },
    geometry: null,
  });
  expect(body).toEqual({ type: "Feature", properties: { titre: "Mise à jour" }, geometry: null });
});

test("getFeature returns the ETag and updateFeature/deleteFeature forward If-Match (ARC-04)", async () => {
  const seen: Record<string, string | null> = {};
  server.use(
    http.get("https://core.test/v1/collections/incidents/items/7", () =>
      HttpResponse.json(
        { id: 7, properties: { titre: "a" }, geometry: null },
        { headers: { ETag: '"abc"' } },
      ),
    ),
    http.put("https://core.test/v1/collections/incidents/items/7", ({ request }) => {
      seen.put = request.headers.get("If-Match");
      return new HttpResponse(null, { status: 204 });
    }),
    http.delete("https://core.test/v1/collections/incidents/items/7", ({ request }) => {
      seen.del = request.headers.get("If-Match");
      return new HttpResponse(null, { status: 204 });
    }),
  );
  const client = makeClient();
  const f = await client.getFeature!("incidents", "7");
  expect(f.etag).toBe('"abc"');
  await client.updateFeature(
    "incidents",
    "7",
    { type: "Feature", properties: {}, geometry: null },
    { ifMatch: f.etag! },
  );
  await client.deleteFeature("incidents", "7", { ifMatch: f.etag! });
  expect(seen).toEqual({ put: '"abc"', del: '"abc"' });
});

test("updateFeature throws a plain Error with the server message on 404", async () => {
  server.use(
    http.put("https://core.test/v1/collections/incidents/items/999", () =>
      HttpResponse.json({ detail: "feature not found" }, { status: 404 }),
    ),
  );
  await expect(
    makeClient().updateFeature("incidents", "999", {
      type: "Feature",
      properties: {},
      geometry: null,
    }),
  ).rejects.toThrow("feature not found");
});

test("deleteFeature sends a DELETE and resolves on 204", async () => {
  let method: string | null = null;
  server.use(
    http.delete("https://core.test/v1/collections/incidents/items/7", ({ request }) => {
      method = request.method;
      return new HttpResponse(null, { status: 204 });
    }),
  );
  await makeClient().deleteFeature("incidents", "7");
  expect(method).toBe("DELETE");
});

test("getCollectionPermission returns permissions.write", async () => {
  server.use(
    http.get("https://core.test/v1/collections/incidents", () =>
      HttpResponse.json({
        id: "incidents",
        title: "Incidents",
        permissions: { read: true, write: true, delete: false, share: true },
      }),
    ),
  );
  expect(await makeClient().getCollectionPermission("incidents")).toBe(true);
});

test("getCollectionPermission defaults to false when permissions is absent", async () => {
  server.use(
    http.get("https://core.test/v1/collections/incidents", () =>
      HttpResponse.json({ id: "incidents", title: "Incidents" }),
    ),
  );
  expect(await makeClient().getCollectionPermission("incidents")).toBe(false);
});

test("getCollection returns the full collection metadata for a single id", async () => {
  server.use(
    http.get("https://core.test/v1/collections/parcs", () =>
      HttpResponse.json({
        id: "parcs",
        title: "Parcs",
        description: "Parcs publics",
        tableName: "parcs",
        isPublic: true,
        editable: false,
        geometryType: null,
        srid: null,
        pkColumn: "id",
        permissions: { read: true, write: false, delete: false, share: true },
        featureCount: 2,
        owner: null,
      }),
    ),
  );
  const col = await makeClient(undefined).getCollection("parcs");
  expect(col).toEqual({
    id: "parcs",
    title: "Parcs",
    description: "Parcs publics",
    tableName: "parcs",
    isPublic: true,
    editable: false,
    geometryType: null,
    srid: null,
    pkColumn: "id",
    permissions: { read: true, write: false, delete: false, share: true },
    featureCount: 2,
    owner: null,
  });
});

test("getCollection propagates a 404 for a non-public or unknown collection", async () => {
  server.use(
    http.get("https://core.test/v1/collections/private-x", () =>
      HttpResponse.json({ detail: "collection not found" }, { status: 404 }),
    ),
  );
  await expect(makeClient(undefined).getCollection("private-x")).rejects.toThrow();
});

test("listCollections returns the admin collection shape including owner", async () => {
  server.use(
    http.get("https://core.test/v1/collections", () =>
      HttpResponse.json({
        collections: [
          {
            id: "incidents",
            title: "Incidents",
            description: "",
            tableName: "incidents",
            isPublic: false,
            editable: true,
            geometryType: "Point",
            srid: 4326,
            pkColumn: "id",
            permissions: { read: true, write: true, delete: false, share: true },
            featureCount: 3,
            owner: "admin",
          },
        ],
      }),
    ),
  );
  const result = await makeClient().listCollections();
  expect(result).toEqual([
    {
      id: "incidents",
      title: "Incidents",
      description: "",
      tableName: "incidents",
      isPublic: false,
      editable: true,
      geometryType: "Point",
      srid: 4326,
      pkColumn: "id",
      permissions: { read: true, write: true, delete: false, share: true },
      featureCount: 3,
      owner: "admin",
    },
  ]);
});

test("listCollections relaie q en paramètre de recherche", async () => {
  server.use(
    http.get("https://core.test/v1/collections", ({ request }) => {
      const url = new URL(request.url);
      expect(url.searchParams.get("q")).toBe("commune");
      return HttpResponse.json({ collections: [] });
    }),
  );
  await makeClient().listCollections({ q: "commune" });
});

test("listCollections sans paramètre reste rétrocompatible", async () => {
  server.use(
    http.get("https://core.test/v1/collections", ({ request }) => {
      const url = new URL(request.url);
      expect(url.searchParams.has("q")).toBe(false);
      expect(url.searchParams.has("limit")).toBe(false);
      expect(url.searchParams.has("offset")).toBe(false);
      return HttpResponse.json({ collections: [] });
    }),
  );
  await makeClient().listCollections();
});

// SP-50 documentait ce manque côté shell (jamais corrigé) : le cœur pagine
// déjà GET /collections (limit/offset, réponse numberMatched/numberReturned)
// mais aucune fonction shell ne les envoyait.
test("listCollections relaie limit/offset en paramètres de requête", async () => {
  server.use(
    http.get("https://core.test/v1/collections", ({ request }) => {
      const url = new URL(request.url);
      expect(url.searchParams.get("limit")).toBe("50");
      expect(url.searchParams.get("offset")).toBe("100");
      return HttpResponse.json({ collections: [] });
    }),
  );
  await makeClient().listCollections({ limit: 50, offset: 100 });
});

test("listCandidateTables returns the candidates array as-is", async () => {
  server.use(
    http.get("https://core.test/v1/collections/candidates", () =>
      HttpResponse.json({
        candidates: [
          { tableName: "widgets", registrable: false, reason: "table has no primary key" },
          {
            tableName: "points_interet",
            registrable: true,
            geometryType: "Point",
            srid: 4326,
            columnCount: 3,
          },
        ],
      }),
    ),
  );
  const result = await makeClient().listCandidateTables();
  expect(result).toEqual([
    { tableName: "widgets", registrable: false, reason: "table has no primary key" },
    {
      tableName: "points_interet",
      registrable: true,
      geometryType: "Point",
      srid: 4326,
      columnCount: 3,
    },
  ]);
});

test("createCollection POSTs the input and returns the created collection", async () => {
  let body: unknown;
  server.use(
    http.post("https://core.test/v1/collections", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({
        id: "points_interet",
        title: "Points d'intérêt",
        description: "",
        tableName: "points_interet",
        isPublic: false,
        editable: true,
        geometryType: "Point",
        srid: 4326,
        pkColumn: "id",
        permissions: { read: true, write: true, delete: false, share: true },
        featureCount: 0,
        owner: "admin",
      });
    }),
  );
  const result = await makeClient().createCollection({
    tableName: "points_interet",
    title: "Points d'intérêt",
  });
  expect(body).toEqual({ tableName: "points_interet", title: "Points d'intérêt" });
  expect(result.id).toBe("points_interet");
});

test("updateCollection PATCHes the patch and returns the updated collection", async () => {
  let body: unknown;
  server.use(
    http.patch("https://core.test/v1/collections/incidents", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({
        id: "incidents",
        title: "Incidents (v2)",
        description: "",
        tableName: "incidents",
        isPublic: true,
        editable: true,
        geometryType: "Point",
        srid: 4326,
        pkColumn: "id",
        permissions: { read: true, write: true, delete: false, share: true },
        featureCount: 3,
        owner: "admin",
      });
    }),
  );
  const result = await makeClient().updateCollection("incidents", {
    title: "Incidents (v2)",
    isPublic: true,
  });
  expect(body).toEqual({ title: "Incidents (v2)", isPublic: true });
  expect(result.title).toBe("Incidents (v2)");
});

test("deleteCollection DELETEs the collection", async () => {
  let called = false;
  server.use(
    http.delete("https://core.test/v1/collections/incidents", () => {
      called = true;
      return new HttpResponse(null, { status: 204 });
    }),
  );
  await makeClient().deleteCollection("incidents");
  expect(called).toBe(true);
});

test("getCollectionSharing passes through the core's Sharing shape directly", async () => {
  server.use(
    http.get("https://core.test/v1/collections/incidents/sharing", () =>
      HttpResponse.json({ public: false, groups: [{ groupId: "g1", role: "editor" }] }),
    ),
  );
  const result = await makeClient().getCollectionSharing("incidents");
  expect(result).toEqual({ public: false, groups: [{ groupId: "g1", role: "editor" }] });
});

test("setCollectionSharing PUTs the sharing object as-is", async () => {
  let body: unknown;
  server.use(
    http.put("https://core.test/v1/collections/incidents/sharing", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({ public: false, groups: [] });
    }),
  );
  await makeClient().setCollectionSharing("incidents", {
    public: false,
    groups: [{ groupId: "g1", role: "viewer" }],
  });
  expect(body).toEqual({ public: false, groups: [{ groupId: "g1", role: "viewer" }] });
});

test("runAnalyticsSql posts { sql } and returns columns/rows/truncated", async () => {
  let auth: string | null = null;
  let body: unknown;
  server.use(
    http.post("https://core.test/v1/analytics/sql", async ({ request }) => {
      auth = request.headers.get("authorization");
      body = await request.json();
      return HttpResponse.json({ columns: ["nom"], rows: [["Alice"]], truncated: false });
    }),
  );
  const result = await makeClient("abc").runAnalyticsSql("select nom from personnes");
  expect(auth).toBe("Bearer abc");
  expect(body).toEqual({ sql: "select nom from personnes" });
  expect(result).toEqual({ columns: ["nom"], rows: [["Alice"]], truncated: false });
});

test("runAnalyticsSql throws SqlQueryError with the server message on 400", async () => {
  server.use(
    http.post("https://core.test/v1/analytics/sql", () =>
      HttpResponse.json(
        {
          errors: [
            {
              field: "sql",
              code: "sql_error",
              message: "Binder Error: table 'x' does not exist",
            },
          ],
        },
        { status: 400 },
      ),
    ),
  );
  const err = await makeClient()
    .runAnalyticsSql("select * from x")
    .catch((e) => e);
  expect(err).toBeInstanceOf(SqlQueryError);
  expect((err as SqlQueryError).message).toBe("Binder Error: table 'x' does not exist");
});

test("runAnalyticsSql throws an ApiError on 403 (non-analyst)", async () => {
  server.use(
    http.post("https://core.test/v1/analytics/sql", () =>
      HttpResponse.json({ detail: "analyst role required" }, { status: 403 }),
    ),
  );
  await expect(makeClient().runAnalyticsSql("select 1")).rejects.toMatchObject({
    name: "ApiError",
    status: 403,
    detail: "analyst role required",
  });
});

test("downloadAttachment sends the bearer token and returns the blob and filename", async () => {
  let auth: string | null = null;
  server.use(
    http.get(
      "https://core.test/v1/collections/col1/items/f1/attachments/att1/file",
      ({ request }) => {
        auth = request.headers.get("authorization");
        return new HttpResponse("binary-content", {
          headers: {
            "Content-Type": "image/jpeg",
            "Content-Disposition": 'attachment; filename="photo.jpg"',
          },
        });
      },
    ),
  );
  const { blob, filename } = await makeClient("tok").downloadAttachment("col1", "f1", "att1");
  expect(auth).toBe("Bearer tok");
  expect(filename).toBe("photo.jpg");
  expect(await blob.text()).toBe("binary-content");
});

test("downloadAttachment attaches X-Share-Link-Token but no Authorization when only a share token is set", async () => {
  // I2 (revue finale de branche GAP-19) : requestBlob() n'avait jamais reçu
  // le traitement du jeton invité que Task 10 a donné à request()/
  // fetchGeoJsonFeatures() — le widget Formulaire, seul consommateur
  // ItemClient de la pièce jointe, échouait silencieusement en embed
  // (401, aucun en-tête envoyé du tout).
  let auth: string | null = null;
  let shareHeader: string | null = null;
  server.use(
    http.get(
      "https://core.test/v1/collections/col1/items/f1/attachments/att1/file",
      ({ request }) => {
        auth = request.headers.get("authorization");
        shareHeader = request.headers.get("x-share-link-token");
        return new HttpResponse("binary-content", {
          headers: {
            "Content-Type": "image/jpeg",
            "Content-Disposition": 'attachment; filename="photo.jpg"',
          },
        });
      },
    ),
  );
  const { blob } = await makeClientWithShareToken("share-tok-1").downloadAttachment(
    "col1",
    "f1",
    "att1",
  );
  expect(auth).toBeNull();
  expect(shareHeader).toBe("share-tok-1");
  expect(await blob.text()).toBe("binary-content");
});

test("createEmptyCollection posts to /collections/empty and returns the created id", async () => {
  let body: unknown;
  server.use(
    http.post("https://core.test/v1/collections/empty", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({ id: "query_abc123" }, { status: 201 });
    }),
  );
  const result = await makeClient().createEmptyCollection({
    title: "Ma requête",
    columns: [{ name: "commune", sqlType: "text" }],
    geometryType: null,
    srid: null,
  });
  expect(body).toEqual({
    title: "Ma requête",
    columns: [{ name: "commune", sqlType: "text" }],
    geometryType: null,
    srid: null,
  });
  expect(result).toEqual({ id: "query_abc123" });
});

test("presignAttachmentUpload appelle la route presign avec le bon corps", async () => {
  server.use(
    http.post(
      "https://core.test/v1/collections/col1/items/f1/attachments/presign",
      async ({ request }) => {
        const body = await request.json();
        expect(body).toEqual({
          fieldKey: "photos",
          filename: "a.jpg",
          contentType: "image/jpeg",
          size: 7,
        });
        return HttpResponse.json({ uploadUrl: "https://minio/x", key: "t/col1/f1/x-a.jpg" });
      },
    ),
  );
  const client = makeClient();
  const res = await client.presignAttachmentUpload("col1", "f1", {
    fieldKey: "photos",
    filename: "a.jpg",
    contentType: "image/jpeg",
    size: 7,
  });
  expect(res.key).toBe("t/col1/f1/x-a.jpg");
});

test("attachmentFileUrl construit l'URL du proxy-read", () => {
  const client = makeClient();
  expect(client.attachmentFileUrl("col1", "f1", "att1")).toBe(
    "https://core.test/v1/collections/col1/items/f1/attachments/att1/file",
  );
});

// Q09 : kit de collecte (ETag/304, erreur) et pièces jointes (Idempotency-Key, filtre par champ).
test("getCollectKit : If-None-Match avec l'ETag, 304 => null, erreur => ApiError", async () => {
  const seen: (string | null)[] = [];
  let status = 200;
  server.use(
    http.get("https://core.test/v1/collections/c%201/collect-kit", ({ request }) => {
      seen.push(request.headers.get("If-None-Match"));
      if (status === 304) return new HttpResponse(null, { status: 304 });
      if (status === 403) return HttpResponse.json({ title: "Interdit" }, { status: 403 });
      return HttpResponse.json({ version: 1, etag: "e1" });
    }),
  );
  const client = makeClient("tok");
  expect(await client.getCollectKit!("c 1")).toMatchObject({ etag: "e1" });
  status = 304;
  expect(await client.getCollectKit!("c 1", "e1")).toBeNull();
  status = 403;
  await expect(client.getCollectKit!("c 1")).rejects.toMatchObject({ status: 403 });
  expect(seen).toEqual([null, '"e1"', null]);
});

test("pièces jointes : confirmation idempotente, liste filtrée par champ, suppression", async () => {
  const calls: string[] = [];
  server.use(
    http.post("https://core.test/v1/collections/c/items/f/attachments", ({ request }) => {
      calls.push(`confirm ${request.headers.get("Idempotency-Key")}`);
      return HttpResponse.json({ id: "a1" });
    }),
    http.get("https://core.test/v1/collections/c/items/f/attachments", ({ request }) => {
      calls.push(`list ${new URL(request.url).searchParams.get("fieldKey")}`);
      return HttpResponse.json({ attachments: [{ id: "a1" }] });
    }),
    http.delete("https://core.test/v1/collections/c/items/f/attachments/a1", () => {
      calls.push("delete");
      return new HttpResponse(null, { status: 204 });
    }),
  );
  const client = makeClient("tok");
  const input = { key: "k", fieldKey: "photo", filename: "p.jpg", contentType: "image/jpeg" };
  await client.confirmAttachmentUpload("c", "f", input, { idempotencyKey: "op-1" });
  await client.confirmAttachmentUpload("c", "f", input);
  expect(await client.listAttachments("c", "f", "pho to")).toEqual([{ id: "a1" }]);
  await client.listAttachments("c", "f");
  await client.deleteAttachment("c", "f", "a1");
  expect(calls).toEqual(["confirm op-1", "confirm null", "list pho to", "list null", "delete"]);
  expect(client.attachmentFileUrl("c", "f", "a1")).toBe(
    "https://core.test/v1/collections/c/items/f/attachments/a1/file",
  );
});
