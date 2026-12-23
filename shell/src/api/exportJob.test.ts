// SPDX-License-Identifier: Apache-2.0
// Q09 : sondage d'export asynchrone, branches non couvertes par base.test.ts.
import { expect, test, vi } from "vitest";
import { ExportJobError, pollExportJob } from "./exportJob";

const accepted = () => new Response(JSON.stringify({ jobId: "j1" }), { status: 202 });
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });

test("chemin hors collection : pas de onJob ; job terminé sans nom => « export »", async () => {
  const onJob = vi.fn();
  const get = vi.fn(async () => json({ status: "done", resultUrl: "https://s3/x" }));
  const file = await pollExportJob(
    accepted(),
    "/datasets/d1/arcgis/export/items",
    get,
    undefined,
    onJob,
  );
  expect(onJob).not.toHaveBeenCalled();
  expect(get).toHaveBeenCalledWith("/datasets/d1/arcgis/export/jobs/j1");
  expect(file).toEqual({ url: "https://s3/x", filename: "export" });
});

test("job échoué sans détail : message sans suffixe ; statut HTTP en erreur => ApiError", async () => {
  await expect(
    pollExportJob(accepted(), "/collections/c/export/items", async () =>
      json({ status: "failed" }),
    ),
  ).rejects.toSatisfy(
    (e: unknown) => e instanceof ExportJobError && !/ null| undefined/.test(String(e)),
  );
  await expect(
    pollExportJob(accepted(), "/collections/c/export/items", async () =>
      json({ title: "Introuvable" }, 404),
    ),
  ).rejects.toMatchObject({ status: 404 });
});

test("signal abandonné pendant la requête de statut : AbortError, même si le job est terminé", async () => {
  const ctrl = new AbortController();
  const get = vi.fn(async () => {
    ctrl.abort();
    return json({ status: "done", resultUrl: "https://s3/x" });
  });
  await expect(
    pollExportJob(accepted(), "/collections/c/export/items", get, ctrl.signal),
  ).rejects.toMatchObject({ name: "AbortError" });
});
