// Analyse spatiale liée à la carte sur vraie stack : vrai cœur, vraies tuiles, vrais outils. Le
// détail des gestes et des clés est couvert par e2e/analysis-map.spec.ts (cœur simulé).
import { expect, test } from "@playwright/test";
import { stamp } from "../_fixtures/env";
import { apiFor, type Api } from "../j04/api";
import { openRuntime } from "../j04/helpers";
import { baseApp, grid } from "../j04/seed";

const CITIES: [string, number, number][] = [
  ["Brive", 1.53, 45.16],
  ["Tulle", 1.77, 45.27],
  ["Ussel", 2.31, 45.55],
];

let creator: Api;
let colId: string;
let appId: string;
const tag = stamp("j05");

async function ok(sent: Promise<{ status: number; body: unknown }>) {
  const r = await sent;
  if (r.status >= 300) throw new Error(`${r.status} ${JSON.stringify(r.body)}`);
  // eslint-disable-next-line @typescript-eslint/no-explicit-any -- corps JSON du cœur
  return r.body as any;
}

test.beforeAll(async () => {
  test.setTimeout(180_000);
  creator = await apiFor("creator");
  const col = await ok(
    creator.send("POST", "/v1/collections/empty", {
      title: `${tag}-gares`,
      columns: [{ name: "nom", sqlType: "text" }],
      geometryType: "Point",
      srid: 4326,
    }),
  );
  colId = col.id;
  for (const [nom, x, y] of CITIES)
    await ok(
      creator.send("POST", `/v1/collections/${colId}/items`, {
        type: "Feature",
        geometry: { type: "Point", coordinates: [x, y] },
        properties: { nom },
      }),
    );
  // L'analyse lit le lac : la réplication y dépose une collection neuve en 30 s environ. D'ici là,
  // le refus se présente comme une attente, pas comme une panne.
  await expect
    .poll(
      async () => {
        const r = await creator.send("POST", `/v1/collections/${colId}/analysis`, {
          tool: "centroid",
          params: {},
          output: "ephemeral",
        });
        if (r.status === 422) expect(r.body.errors[0].code).toBe("data_not_ready");
        return r.body.featureCollection?.features.length;
      },
      { timeout: 120_000, intervals: [5_000] },
    )
    .toBe(CITIES.length);
  const app = await ok(
    creator.send("POST", "/v1/configs", {
      title: `${tag}-analyse`,
      config: baseApp({
        dataSources: [{ id: "s1", type: "features", service: "core", layer: colId, query: {} }],
        layout: grid([
          { id: "carte", widget: "map", x: 0, y: 0, w: 8, h: 8, props: { dataSourceId: "s1" } },
          { id: "panneau", widget: "analysis", x: 8, y: 0, w: 4, h: 8, props: {} },
        ]),
        messages: [
          {
            id: "m1",
            from: "carte",
            event: "selectionChanged",
            to: "panneau",
            action: "setSelection",
          },
          { id: "m2", from: "panneau", event: "resultComputed", to: "carte", action: "showResult" },
          {
            id: "m3",
            from: "panneau",
            event: "resultCleared",
            to: "carte",
            action: "clearResult",
          },
        ],
      }),
    }),
  );
  appId = app.itemId;
});

test("choisir deux gares sur la carte, voir leur tampon, l'enregistrer en collection", async ({
  page,
}) => {
  test.setTimeout(120_000);
  await openRuntime(page, `/apps/${appId}`);
  // Entités lues sur la carte rendue : rouvrir la liste jusqu'à ce qu'elles soient peintes.
  await expect(async () => {
    await page.getByRole("button", { name: "Entités de la vue" }).click();
    await expect(page.getByRole("checkbox", { name: "Sélectionner Ussel" })).toBeVisible({
      timeout: 500,
    });
  }).toPass({ timeout: 40_000 });
  await page.getByRole("checkbox", { name: "Sélectionner Brive" }).press("Space");
  await page.getByRole("checkbox", { name: "Sélectionner Ussel" }).press("Space");
  await expect(page.getByText("Entités sélectionnées sur la carte : 2")).toBeVisible();

  await page.getByLabel("Outil d'analyse").selectOption("buffer");
  await page.getByLabel(/Distance/).fill("5000");
  await expect(page.getByText("2 entité(s) en résultat.")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("Résultat de l'analyse")).toBeVisible(); // légende de la carte
  await test.info().attach("resultat", { body: await page.screenshot(), contentType: "image/png" });

  await page.getByLabel("Titre de la collection de sortie").fill(`${tag}-tampon`);
  await page.getByRole("button", { name: "Enregistrer en collection" }).click();
  await expect(page.getByText("Collection créée (2 entité(s)).")).toBeVisible({ timeout: 30_000 });
});

test("plus proche équipement, densité et regroupement répondent sur de vraies données", async () => {
  const { tools } = await ok(creator.get("/v1/analysis/tools"));
  const names = tools.map((t: { name: string }) => t.name);
  expect(names).toEqual(expect.arrayContaining(["nearest", "density", "cluster"]));
  const run = (tool: string, params: object, extra = {}) =>
    ok(
      creator.send("POST", `/v1/collections/${colId}/analysis`, {
        tool,
        params,
        output: "ephemeral",
        ...extra,
      }),
    );
  const near = await run("nearest", {}, { otherCollectionId: colId });
  expect(near.featureCollection.features).toHaveLength(3);
  // Brive et Tulle sont à 22 km l'une de l'autre, Ussel à plus de 50 km : un groupe, un isolé.
  const cluster = await run("cluster", { distance: 30_000, minPoints: 2 });
  expect(cluster.featureCollection.features).toHaveLength(3);
  const density = await run("density", { resolution: 5 });
  expect(density.featureCollection.features.length).toBeGreaterThan(0);
});
