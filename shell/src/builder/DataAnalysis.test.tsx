// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { ApiError } from "../api/ApiError";
import { ItemClientProvider } from "../api/ItemClientProvider";
import type { DataSource, DataSourceState, ItemClient } from "../api/types";
import { DataProvider, useDataStates, useSetFilter } from "./DataContext";
import { ANALYSIS_DELAY_MS } from "./useAnalysisSources";

const INPUT: DataSource = {
  id: "in",
  type: "features",
  service: "core",
  layer: "c1",
  query: { statut: "ouvert", limit: 50, sortby: "+nom", bbox: "1,2,3,4" },
};
const ANALYSIS: DataSource = {
  id: "an",
  type: "analysis",
  service: "core",
  layer: "",
  query: {},
  analysis: { inputSourceId: "in", tool: "buffer", params: { distance: 5 } },
};

let state: DataSourceState;
let seen: DataSourceState[];
function Probe() {
  state = useDataStates().an;
  seen.push(state);
  const setFilter = useSetFilter();
  return (
    <>
      <button onClick={() => setFilter("in", { nom__in: "a" })}>a</button>
      <button onClick={() => setFilter("in", { nom__in: "b" })}>b</button>
    </>
  );
}

type Versions = (v: Record<string, string>) => void;

function setup(over: Record<string, unknown> = {}, sources = [INPUT, ANALYSIS]) {
  let n = 0;
  const runAnalysis = vi.fn(async (_id: string, _body: unknown, _signal?: AbortSignal) => {
    n += 1;
    return {
      tool: "buffer",
      output: "ephemeral",
      srid: 4326,
      truncated: false,
      featureCollection: {
        type: "FeatureCollection",
        features: Array.from({ length: n }, () => ({
          type: "Feature",
          properties: { n },
          geometry: { type: "Point", coordinates: [0, 0] },
        })),
      },
    };
  });
  const client = {
    queryDataSource: vi.fn().mockResolvedValue([]),
    getCollectionSchema: vi.fn().mockResolvedValue({ pk: "code", geometry: {}, fields: [] }),
    featuresUrl: vi.fn().mockReturnValue("https://core/x"),
    getAuthToken: () => "jeton",
    runAnalysis,
    ...over,
  };
  const ui = (list: DataSource[]) => (
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client as unknown as ItemClient}>
        <DataProvider sources={list}>
          <Probe />
        </DataProvider>
      </ItemClientProvider>
    </QueryClientProvider>
  );
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const view = render(ui(sources));
  return { client, runAnalysis, rerender: (list: DataSource[]) => view.rerender(ui(list)) };
}
const wait = (ms = 0) => act(() => vi.advanceTimersByTimeAsync(ms));

beforeEach(() => {
  vi.useFakeTimers();
  seen = [];
});
afterEach(() => vi.useRealTimers());

test("l'analyse porte la requête effective de l'entrée, sans pagination ni tri", async () => {
  const { runAnalysis, client } = setup();
  await wait();
  expect(runAnalysis).toHaveBeenCalledTimes(1);
  expect(runAnalysis).toHaveBeenCalledWith(
    "c1",
    {
      tool: "buffer",
      params: { distance: 5 },
      output: "ephemeral",
      limit: 5000,
      filters: { statut: "ouvert" },
      bbox: [1, 2, 3, 4],
    },
    expect.any(AbortSignal),
  );
  expect(state).toMatchObject({ loading: false, total: 1, analysis: { tool: "buffer" } });
  expect(state.records).toEqual([
    expect.objectContaining({ id: 0, properties: { n: 1 }, geometry: expect.anything() }),
  ]);
  // Aucune lecture ordinaire pour la source d'analyse, qui n'a pas de collection.
  expect(client.queryDataSource).not.toHaveBeenCalledWith(expect.objectContaining({ id: "an" }));
  expect(state.url).toBeUndefined();
});

test("un filtre relance après 400 ms, l'ancien résultat reste ; y revenir n'appelle pas le réseau", async () => {
  const { runAnalysis } = setup();
  await wait();
  fireEvent.click(screen.getByText("b"));
  await wait(200);
  fireEvent.click(screen.getByText("a"));
  await wait(ANALYSIS_DELAY_MS - 1);
  expect(runAnalysis).toHaveBeenCalledTimes(1);
  expect(state).toMatchObject({ stale: true, loading: false });
  seen = [];
  await wait(1);
  await wait();
  expect(runAnalysis).toHaveBeenCalledTimes(2);
  expect(runAnalysis.mock.calls[1][1]).toMatchObject({
    filters: { statut: "ouvert", nom__in: "a" },
  });
  expect(state.records).toHaveLength(2);
  expect(state.stale).toBe(false);
  expect(seen.every((s) => !s.loading && s.records.length > 0)).toBe(true);
  fireEvent.click(screen.getByText("b"));
  await wait(ANALYSIS_DELAY_MS);
  await wait();
  expect(runAnalysis).toHaveBeenCalledTimes(3);
  fireEvent.click(screen.getByText("a"));
  await wait(ANALYSIS_DELAY_MS);
  await wait();
  expect(runAnalysis).toHaveBeenCalledTimes(3);
  expect(state.records).toHaveLength(2);
});

test("un état inchangé garde son identité entre deux rendus", async () => {
  const { rerender } = setup();
  await wait();
  const before = state;
  rerender([INPUT, ANALYSIS]);
  expect(state).toBe(before);
});

test("visiteur anonyme : aucun appel, connexion demandée", async () => {
  const { runAnalysis } = setup({ getAuthToken: () => undefined });
  await wait(1000);
  expect(runAnalysis).not.toHaveBeenCalled();
  expect(state).toMatchObject({ needsLogin: true, loading: false, error: true });
});

test("entrée supprimée ou refusée par le cœur : erreur, jamais un chargement sans fin", async () => {
  const { runAnalysis, rerender } = setup();
  rerender([ANALYSIS]);
  await wait(1000);
  expect(state).toMatchObject({ error: true, loading: false });
  expect(runAnalysis).toHaveBeenCalledTimes(1);
  runAnalysis.mockRejectedValue(new ApiError(403));
  rerender([{ ...INPUT, layer: "c2" }, ANALYSIS]);
  await wait(ANALYSIS_DELAY_MS);
  await wait();
  expect(state).toMatchObject({ error: true, errorStatus: 403 });
});

test("dataset en entrée : collection et filtre du dataset appliqués", async () => {
  const getDatasetConfig = vi
    .fn()
    .mockResolvedValue({ source: "collection", collectionId: "c9", filters: { actif: "true" } });
  const { runAnalysis } = setup({ getDatasetConfig }, [
    { ...INPUT, layer: "", datasetId: "d1", query: {} },
    ANALYSIS,
  ]);
  expect(state.loading).toBe(true);
  await wait();
  await wait(ANALYSIS_DELAY_MS);
  await wait();
  expect(runAnalysis).toHaveBeenCalledTimes(1);
  expect(runAnalysis.mock.calls[0][0]).toBe("c9");
  expect(runAnalysis.mock.calls[0][1]).toMatchObject({ filters: { actif: "true" } });
});

test("entrée en direct : une nouvelle version de sa collection relance l'analyse", async () => {
  let push: Versions = () => {};
  const subscribeCollectionVersions = vi.fn((_ids: string[], on: Versions, signal: AbortSignal) => {
    push = on;
    return new Promise<void>((r) => signal.addEventListener("abort", () => r()));
  });
  const { runAnalysis } = setup({ subscribeCollectionVersions }, [
    { ...INPUT, live: true },
    ANALYSIS,
  ]);
  await wait();
  await act(async () => push({ c1: "1" }));
  expect(runAnalysis).toHaveBeenCalledTimes(1);
  await act(async () => push({ c1: "2" }));
  await wait();
  expect(runAnalysis).toHaveBeenCalledTimes(2);
});
