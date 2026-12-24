// SPDX-License-Identifier: Apache-2.0
import { http, HttpResponse } from "msw";
import { server } from "../test/msw/server";
import { makeClient } from "../test/itemClientTestClient";

// Les tests qui stubbent `fetch` (copilotTurn…) ne doivent pas fuir sur les suivants.
afterEach(() => vi.unstubAllGlobals());

test("createPipelineItem posts a pipeline payload and returns a pipeline Item", async () => {
  let body: any;
  server.use(
    http.post("https://core.test/v1/configs", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({ id: "cfg-p1", kind: "pipeline", itemId: "p-1" }, { status: 201 });
    }),
  );
  const payload = {
    nodes: [
      {
        id: "r1",
        kind: "reader" as const,
        op: "reader.collection",
        x: 0,
        y: 0,
        params: { collectionId: "villes" },
      },
      {
        id: "w1",
        kind: "writer" as const,
        op: "writer.collection",
        x: 200,
        y: 0,
        params: { collectionId: "villes_propres" },
      },
    ],
    edges: [{ id: "e1", from: "r1", to: "w1" }],
  };
  const item = await makeClient().createPipelineItem({
    title: "Nettoyer villes",
    owner: "alice",
    pipeline: payload,
  });
  expect(body.config).toEqual({ schemaVersion: 2, kind: "pipeline", pipeline: payload });
  expect(item).toMatchObject({
    pk: "p-1",
    resourceType: "pipeline",
    title: "Nettoyer villes",
    configId: "cfg-p1",
  });
});

test("getPipelineConfig reads the pipeline payload from the by-item config", async () => {
  const payload = {
    nodes: [
      {
        id: "r1",
        kind: "reader",
        op: "reader.collection",
        x: 0,
        y: 0,
        params: { collectionId: "villes" },
      },
    ],
    edges: [],
  };
  server.use(
    http.get("https://core.test/v1/configs/by-item/p-2", () =>
      HttpResponse.json({
        id: "cfg-p2",
        itemId: "p-2",
        kind: "pipeline",
        config: { kind: "pipeline", pipeline: payload },
      }),
    ),
  );
  const cfg = await makeClient().getPipelineConfig("p-2");
  expect(cfg).toEqual(payload);
});

test("getPipelineConfig throws when the config has no pipeline payload", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/p-3", () =>
      HttpResponse.json({ id: "cfg-p3", itemId: "p-3", kind: "app", config: { kind: "app" } }),
    ),
  );
  await expect(makeClient().getPipelineConfig("p-3")).rejects.toThrow();
});

test("savePipelineConfig PUTs the pipeline payload wrapped in a kind=pipeline envelope", async () => {
  let method = "";
  let body: any;
  server.use(
    http.put("https://core.test/v1/configs/by-item/p-4", async ({ request }) => {
      method = request.method;
      body = await request.json();
      return HttpResponse.json({});
    }),
  );
  const payload = { nodes: [], edges: [] };
  await makeClient().savePipelineConfig("p-4", payload);
  expect(method).toBe("PUT");
  expect(body).toEqual({ schemaVersion: 2, kind: "pipeline", pipeline: payload });
});

test("getPipelineOps returns the op catalogue as-is", async () => {
  const catalog = {
    "reader.collection": { kind: "reader", paramsSchema: { properties: {}, required: [] } },
  };
  server.use(http.get("https://core.test/v1/pipelines/ops", () => HttpResponse.json(catalog)));
  const result = await makeClient().getPipelineOps();
  expect(result).toEqual(catalog);
});

test("runPipeline posts with no body and returns the runId", async () => {
  server.use(
    http.post("https://core.test/v1/pipelines/p-5/run", () =>
      HttpResponse.json({ runId: "run-1" }, { status: 202 }),
    ),
  );
  const result = await makeClient().runPipeline("p-5");
  expect(result).toEqual({ runId: "run-1" });
});

test("listHarvestSourceRecords transmet limit et offset", async () => {
  let seen = "";
  server.use(
    http.get("https://core.test/v1/harvest/sources/s-1/records", ({ request }) => {
      seen = new URL(request.url).search;
      return HttpResponse.json({ total: 0, staleCount: 0, records: [] });
    }),
  );
  await makeClient().listHarvestSourceRecords("s-1", { limit: 200, offset: 100 });
  expect(seen).toBe("?limit=200&offset=100");
});

test("cancelPipelineRun posts to the run's cancel route", async () => {
  server.use(
    http.post("https://core.test/v1/pipelines/p-5/runs/run-1/cancel", () =>
      HttpResponse.json({ id: "run-1", status: "cancel_requested" }),
    ),
  );
  const result = await makeClient().cancelPipelineRun?.("p-5", "run-1");
  expect(result?.status).toBe("cancel_requested");
});

test("getPipelineRuns returns the run history", async () => {
  const runs = [
    {
      id: "run-1",
      status: "succeeded",
      startedAt: "2026-08-06T10:00:00Z",
      finishedAt: "2026-08-06T10:00:05Z",
      error: null,
      nodeStats: {},
    },
  ];
  server.use(http.get("https://core.test/v1/pipelines/p-6/runs", () => HttpResponse.json(runs)));
  const result = await makeClient().getPipelineRuns("p-6");
  expect(result).toEqual(runs);
});

// SP-50 documentait ce manque côté shell (jamais corrigé) : GET
// /pipelines/{id}/runs pagine déjà (limit/offset) côté cœur.
test("getPipelineRuns relaie limit/offset en paramètres de requête", async () => {
  server.use(
    http.get("https://core.test/v1/pipelines/p-6/runs", ({ request }) => {
      const url = new URL(request.url);
      expect(url.searchParams.get("limit")).toBe("100");
      expect(url.searchParams.get("offset")).toBe("100");
      return HttpResponse.json([]);
    }),
  );
  await makeClient().getPipelineRuns("p-6", { limit: 100, offset: 100 });
});

test("previewPipeline posts upTo as a query param and returns the row list", async () => {
  let url = "";
  server.use(
    http.post("https://core.test/v1/pipelines/p-7/preview", ({ request }) => {
      url = request.url;
      return HttpResponse.json([{ id: 1, pop: 1200 }]);
    }),
  );
  const rows = await makeClient().previewPipeline("p-7", "r1");
  expect(url).toContain("upTo=r1");
  expect(rows).toEqual([{ id: 1, pop: 1200 }]);
});

test("listPipelineWebhookTokens calls GET /pipelines/{id}/webhook-tokens", async () => {
  const tokens = [{ id: "t1", createdAt: "2026-09-05T00:00:00Z", lastUsedAt: null }];
  server.use(
    http.get("https://core.test/v1/pipelines/p-8/webhook-tokens", () => HttpResponse.json(tokens)),
  );
  const result = await makeClient().listPipelineWebhookTokens("p-8");
  expect(result).toEqual(tokens);
});

test("createPipelineWebhookToken POST retourne le jeton en clair", async () => {
  server.use(
    http.post("https://core.test/v1/pipelines/p-9/webhook-tokens", () =>
      HttpResponse.json(
        { id: "t2", token: "clear-value", createdAt: "2026-09-05T00:00:00Z" },
        { status: 201 },
      ),
    ),
  );
  const result = await makeClient().createPipelineWebhookToken("p-9");
  expect(result).toEqual({ id: "t2", token: "clear-value", createdAt: "2026-09-05T00:00:00Z" });
});

test("revokePipelineWebhookToken calls DELETE /pipelines/{id}/webhook-tokens/{tokenId}", async () => {
  let method = "";
  server.use(
    http.delete("https://core.test/v1/pipelines/p-10/webhook-tokens/t3", ({ request }) => {
      method = request.method;
      return new HttpResponse(null, { status: 204 });
    }),
  );
  await makeClient().revokePipelineWebhookToken("p-10", "t3");
  expect(method).toBe("DELETE");
});

test("createAlertRuleItem posts a kind=alert config and returns the item", async () => {
  let body: any;
  server.use(
    http.post("https://core.test/v1/configs", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({ id: "cfg-a1", kind: "alert", itemId: "a-1" }, { status: 201 });
    }),
  );
  const alert = {
    datasetItemId: "ds-1",
    query: { agg: "count" },
    condition: { expr: "value > 100", forEvaluations: 1 },
    refreshPolicy: { enabled: true, cron: "*/5 * * * *" },
    channels: [{ kind: "webhook" as const, url: "https://example.test/hook" }],
    messageTemplate: "Alert {ruleName}: value={value} ({state})",
  };
  const item = await makeClient().createAlertRuleItem({
    title: "High counts",
    owner: "alice",
    alert,
  });
  expect(body.config).toEqual({ schemaVersion: 2, kind: "alert", alert });
  expect(item).toMatchObject({
    pk: "a-1",
    resourceType: "alert",
    title: "High counts",
    configId: "cfg-a1",
  });
});

test("getAlertRuleConfig reads the alert payload from the by-item config", async () => {
  const alert = {
    datasetItemId: "ds-1",
    query: { agg: "count" },
    condition: { expr: "value > 100", forEvaluations: 1 },
    refreshPolicy: { enabled: true, cron: "*/5 * * * *" },
    channels: [{ kind: "webhook" as const, url: "https://example.test/hook" }],
    messageTemplate: "Alert {ruleName}: value={value} ({state})",
  };
  server.use(
    http.get("https://core.test/v1/configs/by-item/a-2", () =>
      HttpResponse.json({
        id: "cfg-a2",
        itemId: "a-2",
        kind: "alert",
        config: { kind: "alert", alert },
      }),
    ),
  );
  const cfg = await makeClient().getAlertRuleConfig("a-2");
  expect(cfg).toEqual(alert);
});

test("getAlertRuleConfig throws when the config has no alert payload", async () => {
  server.use(
    http.get("https://core.test/v1/configs/by-item/a-3", () =>
      HttpResponse.json({ id: "cfg-a3", itemId: "a-3", kind: "app", config: { kind: "app" } }),
    ),
  );
  await expect(makeClient().getAlertRuleConfig("a-3")).rejects.toThrow();
});

test("saveAlertRuleConfig PUTs the alert payload wrapped in a kind=alert envelope", async () => {
  let method = "";
  let body: any;
  server.use(
    http.put("https://core.test/v1/configs/by-item/a-4", async ({ request }) => {
      method = request.method;
      body = await request.json();
      return HttpResponse.json({});
    }),
  );
  const alert = {
    datasetItemId: "ds-1",
    query: { agg: "count" },
    condition: { expr: "value > 100", forEvaluations: 1 },
    refreshPolicy: { enabled: true, cron: "*/5 * * * *" },
    channels: [{ kind: "webhook" as const, url: "https://example.test/hook" }],
    messageTemplate: "Alert {ruleName}: value={value} ({state})",
  };
  await makeClient().saveAlertRuleConfig("a-4", alert);
  expect(method).toBe("PUT");
  expect(body).toEqual({ schemaVersion: 2, kind: "alert", alert });
});

test("listAlertRulesForDataset calls GET /datasets/{id}/alerts", async () => {
  server.use(
    http.get("https://core.test/v1/datasets/ds-1/alerts", () =>
      HttpResponse.json([{ itemId: "a-1", title: "High counts" }]),
    ),
  );
  const rules = await makeClient().listAlertRulesForDataset("ds-1");
  expect(rules).toEqual([{ itemId: "a-1", title: "High counts" }]);
});

test("getAlertEvaluations calls GET /alerts/{id}/evaluations", async () => {
  server.use(
    http.get("https://core.test/v1/alerts/a-1/evaluations", () =>
      HttpResponse.json([
        {
          id: "e1",
          value: 150,
          state: "firing",
          transitioned: true,
          error: null,
          createdAt: "2026-08-07T00:00:00Z",
        },
      ]),
    ),
  );
  const evaluations = await makeClient().getAlertEvaluations("a-1");
  expect(evaluations[0].state).toBe("firing");
});

// SP-50 documentait ce manque côté shell (jamais corrigé) : GET
// /alerts/{id}/evaluations pagine déjà (limit/offset) côté cœur.
test("getAlertEvaluations relaie limit/offset en paramètres de requête", async () => {
  server.use(
    http.get("https://core.test/v1/alerts/a-1/evaluations", ({ request }) => {
      const url = new URL(request.url);
      expect(url.searchParams.get("limit")).toBe("50");
      expect(url.searchParams.get("offset")).toBe("50");
      return HttpResponse.json([]);
    }),
  );
  await makeClient().getAlertEvaluations("a-1", { limit: 50, offset: 50 });
});

test("evaluateAlertRule calls POST /alerts/{id}/evaluate", async () => {
  let method: string | undefined;
  server.use(
    http.post("https://core.test/v1/alerts/a-1/evaluate", ({ request }) => {
      method = request.method;
      return HttpResponse.json({ evaluationId: "e1" }, { status: 202 });
    }),
  );
  const result = await makeClient().evaluateAlertRule("a-1");
  expect(method).toBe("POST");
  expect(result).toEqual({ evaluationId: "e1" });
});

test("acknowledgeAlertRule calls POST /alerts/{id}/acknowledge (K05)", async () => {
  server.use(
    http.post("https://core.test/v1/alerts/a-1/acknowledge", () =>
      HttpResponse.json({ id: "e1", state: "firing", acknowledgedBy: "u" }),
    ),
  );
  const result = await makeClient().acknowledgeAlertRule("a-1");
  expect(result).toMatchObject({ id: "e1", acknowledgedBy: "u" });
});

test("getReportRuns calls GET /reports/{id}/runs", async () => {
  const runs = [
    {
      id: "run-1",
      status: "done",
      createdAt: "2026-09-01T00:00:00Z",
      resultUrl: "https://minio.test/report.pdf",
      error: null,
    },
  ];
  server.use(http.get("https://core.test/v1/reports/r-1/runs", () => HttpResponse.json(runs)));
  const result = await makeClient().getReportRuns("r-1");
  expect(result).toEqual(runs);
});

// SP-50 documentait ce manque côté shell (jamais corrigé) : GET
// /reports/{id}/runs pagine déjà (limit/offset) côté cœur.
test("getReportRuns relaie limit/offset en paramètres de requête", async () => {
  server.use(
    http.get("https://core.test/v1/reports/r-1/runs", ({ request }) => {
      const url = new URL(request.url);
      expect(url.searchParams.get("limit")).toBe("25");
      expect(url.searchParams.get("offset")).toBe("75");
      return HttpResponse.json([]);
    }),
  );
  await makeClient().getReportRuns("r-1", { limit: 25, offset: 75 });
});

test("createExport POSTs itemId and format", async () => {
  let body: any;
  let method = "";
  server.use(
    http.post("https://core.test/v1/export", async ({ request }) => {
      method = request.method;
      body = await request.json();
      return HttpResponse.json({ jobId: "job-1" }, { status: 202 });
    }),
  );
  const result = await makeClient().createExport("pk-1", "pdf");
  expect(result).toEqual({ jobId: "job-1" });
  expect(method).toBe("POST");
  expect(body).toEqual({ itemId: "pk-1", format: "pdf" });
});

test("getExportJob GETs the job status by id", async () => {
  server.use(
    http.get("https://core.test/v1/export/jobs/job-1", () =>
      HttpResponse.json({
        id: "job-1",
        status: "done",
        resultUrl: "https://minio.test/x.pdf",
        error: null,
      }),
    ),
  );
  const job = await makeClient().getExportJob("job-1");
  expect(job).toEqual({
    id: "job-1",
    status: "done",
    resultUrl: "https://minio.test/x.pdf",
    error: null,
  });
});

test("cancelExport POSTs the cancel route and returns the job status (ARC-16)", async () => {
  server.use(
    http.post("https://core.test/v1/export/jobs/job-1/cancel", () =>
      HttpResponse.json({ id: "job-1", status: "cancel_requested", resultUrl: null, error: null }),
    ),
  );
  const job = await makeClient().cancelExport("job-1");
  expect(job.status).toBe("cancel_requested");
});

test("REV-271 : getPipelineConfig expose la version, savePipelineConfig l'envoie en If-Match sans la persister ; previewPipeline ne l'envoie pas", async () => {
  let ifMatch: string | null = "unset";
  let putBody: any;
  let previewBody: any;
  const graph = { nodes: [], edges: [] };
  server.use(
    http.get("https://core.test/v1/configs/by-item/p-71", () =>
      HttpResponse.json({
        id: "cfg-p71",
        itemId: "p-71",
        kind: "pipeline",
        version: 6,
        config: { kind: "pipeline", pipeline: graph },
      }),
    ),
    http.put("https://core.test/v1/configs/by-item/p-71", async ({ request }) => {
      ifMatch = request.headers.get("If-Match");
      putBody = await request.json();
      return HttpResponse.json({ id: "cfg-p71", itemId: "p-71", kind: "pipeline", version: 7 });
    }),
    http.post("https://core.test/v1/pipelines/p-71/preview", async ({ request }) => {
      previewBody = await request.json();
      return HttpResponse.json([]);
    }),
  );
  const client = makeClient();
  const loaded = await client.getPipelineConfig("p-71");
  expect(loaded.baseVersion).toBe(6);
  expect(await client.savePipelineConfig("p-71", loaded)).toBe(7);
  expect(ifMatch).toBe('"6"');
  expect(putBody).toEqual({ schemaVersion: 2, kind: "pipeline", pipeline: graph });
  await client.previewPipeline("p-71", "n1", loaded);
  expect(previewBody).toEqual({ pipeline: graph });
  await client.savePipelineConfig("p-71", { ...loaded, baseVersion: undefined });
  expect(ifMatch).toBe("*"); // REV-383 : écrasement explicite
});

test("REV-271 : getReportScheduleConfig expose la version, saveReportScheduleConfig l'envoie en If-Match sans la persister", async () => {
  let ifMatch: string | null = "unset";
  let body: any;
  const report = {
    bookmarkItemId: "bm-1",
    refreshPolicy: { enabled: true, cron: "0 8 * * MON" },
    channels: [],
  };
  server.use(
    http.get("https://core.test/v1/configs/by-item/r-71", () =>
      HttpResponse.json({
        id: "cfg-r71",
        itemId: "r-71",
        kind: "report",
        version: 2,
        config: { kind: "report", report },
      }),
    ),
    http.put("https://core.test/v1/configs/by-item/r-71", async ({ request }) => {
      ifMatch = request.headers.get("If-Match");
      body = await request.json();
      return HttpResponse.json({ id: "cfg-r71", itemId: "r-71", kind: "report", version: 3 });
    }),
  );
  const client = makeClient();
  const loaded = await client.getReportScheduleConfig("r-71");
  expect(loaded.baseVersion).toBe(2);
  expect(await client.saveReportScheduleConfig("r-71", loaded)).toBe(3);
  expect(ifMatch).toBe('"2"');
  expect(body).toEqual({ schemaVersion: 2, kind: "report", report });
  await client.saveReportScheduleConfig("r-71", { ...loaded, baseVersion: undefined });
  expect(ifMatch).toBe("*"); // REV-383 : écrasement explicite
});

test("REV-271 : getAlertRuleConfig expose la version, saveAlertRuleConfig l'envoie en If-Match sans la persister", async () => {
  let ifMatch: string | null = "unset";
  let body: any;
  const alert = {
    datasetItemId: "ds-1",
    query: { agg: "count" },
    condition: { expr: "value > 100", forEvaluations: 1 },
    refreshPolicy: { enabled: true, cron: "*/5 * * * *" },
    channels: [{ kind: "webhook" as const, url: "https://example.test/hook" }],
    messageTemplate: "Alert {ruleName}",
  };
  server.use(
    http.get("https://core.test/v1/configs/by-item/a-71", () =>
      HttpResponse.json({
        id: "cfg-a71",
        itemId: "a-71",
        kind: "alert",
        version: 5,
        config: { kind: "alert", alert },
      }),
    ),
    http.put("https://core.test/v1/configs/by-item/a-71", async ({ request }) => {
      ifMatch = request.headers.get("If-Match");
      body = await request.json();
      return HttpResponse.json({ id: "cfg-a71", itemId: "a-71", kind: "alert", version: 6 });
    }),
  );
  const client = makeClient();
  const loaded = await client.getAlertRuleConfig("a-71");
  expect(loaded.baseVersion).toBe(5);
  expect(await client.saveAlertRuleConfig("a-71", loaded)).toBe(6);
  expect(ifMatch).toBe('"5"');
  expect(body).toEqual({ schemaVersion: 2, kind: "alert", alert });
});

test("runPipeline envoie les paramètres et retryPipelineRun cible la route de reprise", async () => {
  let runBody: unknown = null;
  let retryBody: unknown = null;
  server.use(
    http.post("https://core.test/v1/pipelines/p-5/run", async ({ request }) => {
      runBody = await request.json();
      return HttpResponse.json({ runId: "run-9" }, { status: 202 });
    }),
    http.post("https://core.test/v1/pipelines/runs/run-1/retry", async ({ request }) => {
      retryBody = await request.json();
      return HttpResponse.json({ runId: "run-10" }, { status: 202 });
    }),
  );
  await makeClient().runPipeline("p-5", { minPop: 5 });
  expect(runBody).toEqual({ params: { minPop: 5 } });
  const r = await makeClient().retryPipelineRun?.("run-1", { fromStart: true });
  expect(retryBody).toEqual({ fromStart: true });
  expect(r).toEqual({ runId: "run-10" });
});

// Q09 : branches restantes du domaine pipelines (création sans itemId, prochaine exécution,
// reprise par défaut, aperçu d'un brouillon jamais enregistré).
test("createPipelineItem : le cœur ne renvoie pas d'itemId => erreur explicite", async () => {
  server.use(
    http.post("https://core.test/v1/configs", () =>
      HttpResponse.json({ id: 1, kind: "pipeline", itemId: null }, { status: 201 }),
    ),
  );
  await expect(
    makeClient("tok").createPipelineItem({
      title: "P",
      owner: "o",
      pipeline: { nodes: [], edges: [] } as never,
    }),
  ).rejects.toThrow(/no itemId/);
});

test("getPipelineNextRun : tz et itemId optionnels, encodés", async () => {
  const urls: string[] = [];
  server.use(
    http.get("https://core.test/v1/pipelines/next-run", ({ request }) => {
      urls.push(new URL(request.url).search);
      return HttpResponse.json({ nextRun: "2026-01-01T00:00:00Z" });
    }),
  );
  const client = makeClient("tok");
  await client.getPipelineNextRun("0 * * * *");
  await client.getPipelineNextRun("0 * * * *", "Europe/Paris", "p 1");
  expect(urls).toEqual([
    "?cron=0%20*%20*%20*%20*",
    "?cron=0%20*%20*%20*%20*&tz=Europe%2FParis&itemId=p%201",
  ]);
});

test("retryPipelineRun : reprise au point d'échec par défaut ; aperçu d'un brouillon sans item", async () => {
  const bodies: unknown[] = [];
  const paths: string[] = [];
  server.use(
    http.post("https://core.test/v1/pipelines/runs/r1/retry", async ({ request }) => {
      bodies.push(await request.json());
      return HttpResponse.json({ runId: "r2" });
    }),
    http.post("https://core.test/v1/pipelines/preview", ({ request }) => {
      paths.push(new URL(request.url).pathname + new URL(request.url).search);
      return HttpResponse.json([]);
    }),
  );
  const client = makeClient("tok");
  await client.retryPipelineRun!("r1");
  await client.retryPipelineRun!("r1", { fromStart: true });
  expect(bodies).toEqual([{ fromStart: false }, { fromStart: true }]);
  await client.previewPipeline(null, "n 1");
  expect(paths).toEqual(["/v1/pipelines/preview?upTo=n%201"]);
});
