// SPDX-License-Identifier: Apache-2.0
// Sondage du run actif (#291) : léger, tolérant aux erreurs, en pause onglet masqué.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { ItemClient, PipelineRun } from "../../api/types";
import { ItemClientProvider } from "../../api/ItemClientProvider";
import { PipelineRunPanel } from "./PipelineRunPanel";

const run = (status: string) =>
  ({
    id: "r1",
    status,
    nodeStats: {},
    startedAt: null,
    finishedAt: null,
    error: null,
  }) as unknown as PipelineRun;

function mount(getPipelineRuns: ItemClient["getPipelineRuns"]) {
  const qc = new QueryClient();
  return render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={{ getPipelineRuns } as unknown as ItemClient}>
        <PipelineRunPanel pipelineId="p-1" />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
}

const tick = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));

beforeEach(() => vi.useFakeTimers());
afterEach(() => {
  vi.restoreAllMocks();
  vi.useRealTimers();
});

test("sonde avec limit 1, puis recharge l'historique complet à la fin du run", async () => {
  const fn = vi
    .fn()
    .mockResolvedValueOnce([run("running")]) // chargement initial (limit 100)
    .mockResolvedValueOnce([run("running")]) // tick 1
    .mockResolvedValueOnce([run("succeeded")]) // tick 2 : terminal
    .mockResolvedValue([run("succeeded")]); // historique final
  mount(fn);
  await tick(0);
  await tick(1500);
  await tick(1500);
  const limits = fn.mock.calls.map((c) => (c[1] as { limit: number }).limit);
  expect(limits).toEqual([100, 1, 1, 100]);
  await tick(60_000);
  expect(fn).toHaveBeenCalledTimes(4); // plus aucun tick après l'état terminal
});

test("tolère une erreur transitoire sans afficher d'échec, avec backoff", async () => {
  const fn = vi
    .fn()
    .mockResolvedValueOnce([run("running")])
    .mockRejectedValueOnce(new Error("réseau"))
    .mockResolvedValue([run("running")]);
  const { queryByRole } = mount(fn);
  await tick(0); // chargement initial + 1er sondage immédiat (échec #1)
  expect(fn).toHaveBeenCalledTimes(2);
  await tick(2000); // < backoff 3000 ms : pas de nouvel appel
  expect(fn).toHaveBeenCalledTimes(2);
  await tick(1500); // backoff écoulé : le suivi reprend
  expect(fn).toHaveBeenCalledTimes(3);
  expect(queryByRole("alert")).toBeNull();
});

test("abandonne après des échecs consécutifs répétés, avec une alerte de chargement", async () => {
  const fn = vi
    .fn()
    .mockResolvedValueOnce([run("running")])
    .mockRejectedValue(new Error("down"));
  const { getByRole } = mount(fn);
  await tick(0);
  await tick(5 * 60_000);
  expect(fn).toHaveBeenCalledTimes(1 + 6);
  expect(getByRole("alert")).toBeInTheDocument();
});

test("n'émet aucune requête tant que l'onglet est masqué", async () => {
  const hidden = vi.spyOn(document, "hidden", "get").mockReturnValue(true);
  const fn = vi
    .fn()
    .mockResolvedValueOnce([run("running")])
    .mockResolvedValue([run("running")]);
  mount(fn);
  await tick(0);
  await tick(30_000);
  expect(fn).toHaveBeenCalledTimes(1);
  hidden.mockReturnValue(false);
  await tick(2000);
  expect(fn.mock.calls.length).toBeGreaterThan(1);
});

test("rythme lent quand le run est en attente (queued)", async () => {
  const fn = vi.fn().mockResolvedValue([run("queued")]);
  mount(fn);
  await tick(0);
  await tick(1500);
  expect(fn).toHaveBeenCalledTimes(2); // initial + 1er tick immédiat
  await tick(3000);
  expect(fn).toHaveBeenCalledTimes(2); // pas de tick à 1,5 s en queued
  await tick(2000);
  expect(fn).toHaveBeenCalledTimes(3);
});
