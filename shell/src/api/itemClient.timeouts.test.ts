// SPDX-License-Identifier: Apache-2.0
import { afterEach, describe, expect, it, vi } from "vitest";
import { createBase } from "./base";
import {
  ANALYTICS_TIMEOUT_MS,
  PIPELINE_PREVIEW_TIMEOUT_MS,
  REFERENTIEL_TIMEOUT_MS,
  ZONAL_TIMEOUT_MS,
} from "./timeouts";
import { createDatasetsMethods } from "./domains/datasets";
import { createExportsIngestionMethods } from "./domains/exportsIngestion";
import { createPipelinesMethods } from "./domains/pipelines";
import { createRasterMethods } from "./domains/raster";

// REV-427 : chaque traitement synchrone dont la borne serveur dépasse 15 s porte son propre délai
// client (borne serveur + marge), plutôt qu'un seul gros chiffre pour tous les appels.
describe("délais client par type d'appel (REV-427)", () => {
  afterEach(() => vi.restoreAllMocks());

  type Base = ReturnType<typeof createBase>;
  type Call = (b: Base) => Promise<unknown>;
  async function timeoutOf(call: Call) {
    const spy = vi.spyOn(AbortSignal, "timeout");
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("[]", { status: 200 })));
    await call(createBase({ coreUrl: "http://core.test", getToken: () => undefined })).catch(
      () => undefined,
    );
    vi.unstubAllGlobals();
    return spy.mock.calls.map((c) => c[0]);
  }

  it.each<[string, number, Call]>([
    ["profil", ANALYTICS_TIMEOUT_MS, (b) => createDatasetsMethods(b).getCollectionProfile("c1")],
    [
      "échantillon d'agrégat",
      ANALYTICS_TIMEOUT_MS,
      (b) => createDatasetsMethods(b).sampleDataSourceField({ layer: "c1" }, "f", 10),
    ],
    [
      "aperçu de pipeline",
      PIPELINE_PREVIEW_TIMEOUT_MS,
      (b) => createPipelinesMethods(b).previewPipeline("p1", "n1"),
    ],
    [
      "calcul zonal",
      ZONAL_TIMEOUT_MS,
      (b) => createRasterMethods(b).rasterZonalStats("r1", {} as never),
    ],
    [
      "import de référentiel",
      REFERENTIEL_TIMEOUT_MS,
      (b) => createExportsIngestionMethods(b).loadFrenchCommunes!("75"),
    ],
  ])("%s : délai explicite, supérieur aux 15 s par défaut", async (_n, ms, call) => {
    expect(ms).toBeGreaterThan(15_000);
    expect(await timeoutOf(call)).toEqual([ms]);
  });

  it("un appel ordinaire garde les 15 s par défaut", async () => {
    expect(await timeoutOf((b) => b.request("GET", "/items"))).toEqual([15_000]);
  });
});
