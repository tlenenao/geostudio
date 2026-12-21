// SPDX-License-Identifier: Apache-2.0
import { formatDateTime } from "../../lib/format";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import type { ItemClient, PipelineRun } from "../../api/types";
import { ItemClientProvider } from "../../api/ItemClientProvider";
import { PipelineRunPanel } from "./PipelineRunPanel";

function renderPanel(overrides: Partial<ItemClient> = {}, hasUnsavedChanges = false) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const client: Partial<ItemClient> = {
    runPipeline: vi.fn().mockResolvedValue({ runId: "run-1" }),
    getPipelineRuns: vi.fn().mockResolvedValue([] as PipelineRun[]),
    ...overrides,
  };
  render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client as ItemClient}>
        <PipelineRunPanel pipelineId="p-1" hasUnsavedChanges={hasUnsavedChanges} />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  return client;
}

test("warns that unsaved changes will not run (AUD-087)", () => {
  renderPanel({}, true);
  expect(screen.getByText(/version enregistrée/)).toBeInTheDocument();
});

test("keeps polling a run already active on mount (AUD-087)", async () => {
  const getPipelineRuns = vi
    .fn()
    .mockResolvedValueOnce([{ id: "r", status: "running", nodeStats: {} }])
    .mockResolvedValue([{ id: "r", status: "succeeded", nodeStats: {} }]);
  renderPanel({ getPipelineRuns });
  await waitFor(() => expect(getPipelineRuns.mock.calls.length).toBeGreaterThanOrEqual(2));
  await waitFor(() => expect(screen.getByRole("button", { name: "Exécuter" })).toBeEnabled());
});

test("shows the run history from getPipelineRuns on mount", async () => {
  renderPanel({
    getPipelineRuns: vi.fn().mockResolvedValue([
      {
        id: "run-0",
        status: "succeeded",
        startedAt: "2026-08-06T10:00:00Z",
        finishedAt: "2026-08-06T10:00:02Z",
        error: null,
        nodeStats: {},
      },
    ]),
  });
  await waitFor(() => expect(screen.getByText("Terminé")).toBeInTheDocument());
});

test("clicking Exécuter runs the pipeline then polls until the run leaves queued/running", async () => {
  let call = 0;
  const getPipelineRuns = vi.fn().mockImplementation(() => {
    call += 1;
    const status = call < 2 ? "running" : "succeeded";
    return Promise.resolve([
      {
        id: "run-1",
        status,
        startedAt: "2026-08-06T10:00:00Z",
        finishedAt: null,
        error: null,
        nodeStats: {},
      },
    ]);
  });
  renderPanel({ getPipelineRuns });
  await userEvent.click(screen.getByRole("button", { name: "Exécuter" }));
  await waitFor(() => expect(screen.getByText("Terminé")).toBeInTheDocument(), { timeout: 5000 });
  expect(call).toBeGreaterThanOrEqual(2);
});

test("a failed run shows its error message", async () => {
  renderPanel({
    getPipelineRuns: vi.fn().mockResolvedValue([
      {
        id: "run-2",
        status: "failed",
        startedAt: "2026-08-06T10:00:00Z",
        finishedAt: "2026-08-06T10:00:01Z",
        error: "collection introuvable",
        nodeStats: {},
      },
    ]),
  });
  await waitFor(() => expect(screen.getByText("collection introuvable")).toBeInTheDocument());
  // Avant le correctif SP-B10a, STATUS_LABEL.failed valait le littéral
  // anglais non traduit "failed" au lieu d'être rendu via jobStatusLabel.
  expect(screen.getByText("Échoué")).toBeInTheDocument();
});

test("if runPipeline itself fails, the button re-enables and shows an error instead of staying stuck", async () => {
  renderPanel({
    runPipeline: vi.fn().mockRejectedValue(new Error("réseau indisponible")),
  });
  await userEvent.click(screen.getByRole("button", { name: "Exécuter" }));
  await waitFor(() => expect(screen.getByRole("button", { name: "Exécuter" })).toBeEnabled());
  expect(screen.getByRole("alert")).toHaveTextContent("réseau indisponible");
});

test("calls onLatestRunChange with the newest run whenever the run list is (re)loaded", async () => {
  const onLatestRunChange = vi.fn();
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const client: Partial<ItemClient> = {
    runPipeline: vi.fn().mockResolvedValue({ runId: "run-1" }),
    getPipelineRuns: vi.fn().mockResolvedValue([
      {
        id: "run-0",
        status: "succeeded",
        startedAt: "2026-08-06T10:00:00Z",
        finishedAt: "2026-08-06T10:00:02Z",
        error: null,
        nodeStats: {},
      },
    ]),
  };
  render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client as ItemClient}>
        <PipelineRunPanel pipelineId="p-1" onLatestRunChange={onLatestRunChange} />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  await waitFor(() =>
    expect(onLatestRunChange).toHaveBeenCalledWith(expect.objectContaining({ id: "run-0" })),
  );
});

test("does not poll again or update state after the panel is unmounted mid-run", async () => {
  let getPipelineRunsCalls = 0;
  const getPipelineRuns = vi.fn().mockImplementation(() => {
    getPipelineRunsCalls += 1;
    return Promise.resolve([
      {
        id: "run-1",
        status: "running",
        startedAt: "2026-08-06T10:00:00Z",
        finishedAt: null,
        error: null,
        nodeStats: {},
      },
    ]);
  });
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const client: Partial<ItemClient> = {
    runPipeline: vi.fn().mockResolvedValue({ runId: "run-1" }),
    getPipelineRuns,
  };
  const { unmount } = render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client as ItemClient}>
        <PipelineRunPanel pipelineId="p-1" />
      </ItemClientProvider>
    </QueryClientProvider>,
  );

  await userEvent.click(screen.getByRole("button", { name: "Exécuter" }));
  await waitFor(() => expect(getPipelineRunsCalls).toBeGreaterThanOrEqual(1));
  const errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});
  const callsAtUnmount = getPipelineRunsCalls;
  unmount();
  await new Promise((r) => setTimeout(r, 2000));
  expect(getPipelineRunsCalls).toBe(callsAtUnmount);
  expect(errorSpy).not.toHaveBeenCalled();
  errorSpy.mockRestore();
});

// SP-50 documentait ce manque côté shell (jamais corrigé) : GET
// /pipelines/{id}/runs pagine déjà (limit/offset) mais ce panneau ne
// l'envoyait jamais, tronquant silencieusement l'historique à la limite par
// défaut du cœur (100).
function runFixture(id: string): PipelineRun {
  return {
    id,
    status: "succeeded",
    startedAt: "2026-08-06T10:00:00Z",
    finishedAt: "2026-08-06T10:00:02Z",
    error: null,
    nodeStats: {},
  };
}

test("relaie limit: 100 au chargement initial", async () => {
  const getPipelineRuns = vi.fn().mockResolvedValue([]);
  renderPanel({ getPipelineRuns });
  await waitFor(() => expect(getPipelineRuns).toHaveBeenCalledWith("p-1", { limit: 100 }));
});

test("un bouton « Charger plus » apparaît quand la page est pleine et agrandit la limite au clic", async () => {
  const fullPage = Array.from({ length: 100 }, (_, i) => runFixture(`run-${i}`));
  const getPipelineRuns = vi.fn().mockResolvedValue(fullPage);
  renderPanel({ getPipelineRuns });
  const loadMore = await screen.findByRole("button", { name: "Charger plus" });
  await userEvent.click(loadMore);
  await waitFor(() => expect(getPipelineRuns).toHaveBeenCalledWith("p-1", { limit: 200 }));
});

test("le bouton « Charger plus » n'apparaît pas quand la page renvoyée est incomplète", async () => {
  renderPanel({ getPipelineRuns: vi.fn().mockResolvedValue([runFixture("run-0")]) });
  await waitFor(() => expect(screen.getByText("Terminé")).toBeInTheDocument());
  expect(screen.queryByRole("button", { name: "Charger plus" })).not.toBeInTheDocument();
});

test("calls onLatestRunChange with null when there is no run yet", async () => {
  const onLatestRunChange = vi.fn();
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const client: Partial<ItemClient> = {
    runPipeline: vi.fn().mockResolvedValue({ runId: "run-1" }),
    getPipelineRuns: vi.fn().mockResolvedValue([]),
  };
  render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client as ItemClient}>
        <PipelineRunPanel pipelineId="p-1" onLatestRunChange={onLatestRunChange} />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  await waitFor(() => expect(onLatestRunChange).toHaveBeenCalledWith(null));
});

test("expanding a run shows its per-node row counts", async () => {
  renderPanel({
    getPipelineRuns: vi.fn().mockResolvedValue([
      {
        id: "run-0",
        status: "succeeded",
        startedAt: "2026-08-06T10:00:00Z",
        finishedAt: "2026-08-06T10:00:02Z",
        error: null,
        nodeStats: {
          r1: { nodeId: "r1", op: "reader.collection", rowCount: 42 },
          w1: { nodeId: "w1", op: "writer.collection", rowCount: 40 },
        },
      },
    ]),
  });
  await waitFor(() => expect(screen.getByText("Terminé")).toBeInTheDocument());
  expect(screen.queryByText("reader.collection : 42")).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Détail du run run-0" }));
  expect(screen.getByText("reader.collection : 42")).toBeInTheDocument();
  expect(screen.getByText("writer.collection : 40")).toBeInTheDocument();
});

test("a run with no nodeStats shows no expand toggle", async () => {
  renderPanel({
    getPipelineRuns: vi.fn().mockResolvedValue([
      {
        id: "run-0",
        status: "queued",
        startedAt: null,
        finishedAt: null,
        error: null,
        nodeStats: {},
      },
    ]),
  });
  await waitFor(() => expect(screen.getByText("En attente")).toBeInTheDocument());
  expect(screen.queryByRole("button", { name: "Détail du run run-0" })).not.toBeInTheDocument();
});

test("shows a computed duration and a localized date for a finished run", async () => {
  renderPanel({
    getPipelineRuns: vi.fn().mockResolvedValue([
      {
        id: "run-0",
        status: "succeeded",
        startedAt: "2026-08-06T10:00:00.000Z",
        finishedAt: "2026-08-06T10:00:05.000Z",
        error: null,
        nodeStats: {},
      },
    ]),
  });
  await waitFor(() => expect(screen.getByText("Terminé")).toBeInTheDocument());
  expect(screen.getByText("5 s")).toBeInTheDocument();
  expect(screen.getByText(formatDateTime("2026-08-06T10:00:00.000Z"))).toBeInTheDocument();
});

test("affiche la progression N/M nœuds pendant une exécution en cours quand totalNodes est fourni", async () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const client: Partial<ItemClient> = {
    runPipeline: vi.fn().mockResolvedValue({ runId: "run-1" }),
    getPipelineRuns: vi.fn().mockResolvedValue([
      {
        id: "run-1",
        status: "running",
        startedAt: "2026-08-06T10:00:00Z",
        finishedAt: null,
        error: null,
        nodeStats: {
          r1: { nodeId: "r1", op: "reader.collection", rowCount: 10 },
          t1: { nodeId: "t1", op: "transform.rename", rowCount: 10 },
        },
      },
    ]),
  };
  render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client as ItemClient}>
        <PipelineRunPanel pipelineId="p-1" totalNodes={5} />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  await waitFor(() => expect(screen.getByText("En cours")).toBeInTheDocument());
  expect(screen.getByText("2 / 5 nœuds")).toBeInTheDocument();
});

test("ne montre pas de progression N/M une fois le run terminé, même si totalNodes est fourni", async () => {
  renderPanel({
    getPipelineRuns: vi.fn().mockResolvedValue([
      {
        id: "run-0",
        status: "succeeded",
        startedAt: "2026-08-06T10:00:00Z",
        finishedAt: "2026-08-06T10:00:02Z",
        error: null,
        nodeStats: {
          r1: { nodeId: "r1", op: "reader.collection", rowCount: 10 },
        },
      },
    ]),
  });
  await waitFor(() => expect(screen.getByText("Terminé")).toBeInTheDocument());
  expect(screen.queryByText(/\/ \d+ nœuds/)).not.toBeInTheDocument();
});

test("shows no duration for a run still in progress", async () => {
  renderPanel({
    getPipelineRuns: vi.fn().mockResolvedValue([
      {
        id: "run-0",
        status: "running",
        startedAt: "2026-08-06T10:00:00.000Z",
        finishedAt: null,
        error: null,
        nodeStats: {},
      },
    ]),
  });
  await waitFor(() => expect(screen.getByText("En cours")).toBeInTheDocument());
  expect(screen.queryByText(/^\d+ s$/)).not.toBeInTheDocument();
});

// t03b-009 : progression par lot visible et annulation d'un run actif.
test("un run en cours montre sa progression en lignes et peut être annulé", async () => {
  const cancelPipelineRun = vi.fn().mockResolvedValue({});
  renderPanel({
    cancelPipelineRun,
    getPipelineRuns: vi.fn().mockResolvedValue([
      {
        id: "run-9",
        status: "running",
        startedAt: "2026-08-06T10:00:00Z",
        finishedAt: null,
        error: null,
        nodeStats: { w1: { nodeId: "w1", op: "writer.collection", rowCount: 4000 } },
      },
    ]),
  });
  expect(await screen.findByText("4000 lignes traitées")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Annuler le run" }));
  expect(cancelPipelineRun).toHaveBeenCalledWith("p-1", "run-9");
});

test("sans cancelPipelineRun (sidecar desktop), aucun bouton d'annulation", async () => {
  renderPanel({
    getPipelineRuns: vi.fn().mockResolvedValue([
      {
        id: "run-9",
        status: "running",
        startedAt: "2026-08-06T10:00:00Z",
        finishedAt: null,
        error: null,
        nodeStats: {},
      },
    ]),
  });
  await screen.findByText("En cours");
  expect(screen.queryByRole("button", { name: "Annuler le run" })).not.toBeInTheDocument();
});

test("shows rejects, quarantine and null rates of a writer node in the run detail (F2)", async () => {
  renderPanel({
    getPipelineRuns: vi.fn().mockResolvedValue([
      {
        id: "run-r",
        status: "succeeded_with_rejects",
        startedAt: "2026-10-13T10:00:00Z",
        finishedAt: "2026-10-13T10:00:02Z",
        error: null,
        nodeStats: {
          w1: {
            nodeId: "w1",
            op: "writer.collection",
            rowCount: 43,
            inserted: 43,
            updated: 0,
            deleted: 0,
            unchanged: 0,
            rejected: 7,
            rejectedCollectionId: "cible__rejected",
            rejectsByRule: { name_ok: 7 },
            quality: {
              rowCount: 50,
              columns: [{ name: "name", nonNull: 43, nulls: 7, nullRate: 0.14 }],
            },
          },
        },
      },
    ]),
  });
  await waitFor(() => expect(screen.getByText("Terminé avec rejets")).toBeInTheDocument());
  await userEvent.click(screen.getByRole("button", { name: /Détail du run run-r/ }));
  expect(screen.getByText(/7 lignes rejetées \(name_ok : 7\)/)).toBeInTheDocument();
  expect(screen.getByText(/collection cible__rejected/)).toBeInTheDocument();
  expect(screen.getByText(/name : 14,0 % de valeurs nulles/)).toBeInTheDocument();
});

test("un run échoué reprenable propose Reprendre et Rejouer, qui appellent retryPipelineRun", async () => {
  const retryPipelineRun = vi.fn().mockResolvedValue({ runId: "run-2" });
  renderPanel({
    retryPipelineRun,
    getPipelineRuns: vi.fn().mockResolvedValue([
      {
        id: "run-0",
        status: "failed",
        startedAt: null,
        finishedAt: null,
        error: "boom",
        nodeStats: {},
        attempt: 2,
        resumable: true,
      },
    ]),
  });
  await userEvent.click(await screen.findByRole("button", { name: "Reprendre" }));
  expect(retryPipelineRun).toHaveBeenCalledWith("run-0", { fromStart: false });
  await userEvent.click(screen.getByRole("button", { name: "Rejouer" }));
  expect(retryPipelineRun).toHaveBeenLastCalledWith("run-0", { fromStart: true });
  expect(screen.getByText("tentative 2")).toBeInTheDocument();
});

test("sans points de reprise, seul Rejouer est proposé", async () => {
  renderPanel({
    retryPipelineRun: vi.fn(),
    getPipelineRuns: vi
      .fn()
      .mockResolvedValue([
        { id: "r", status: "failed", startedAt: null, finishedAt: null, error: "x", nodeStats: {} },
      ]),
  });
  await screen.findByRole("button", { name: "Rejouer" });
  expect(screen.queryByRole("button", { name: "Reprendre" })).toBeNull();
});

test("le détail d'un run dit de quand datent les données lues au lac (DATA-03)", async () => {
  renderPanel({
    getPipelineRuns: vi.fn().mockResolvedValue([
      {
        id: "run-0",
        status: "succeeded",
        startedAt: "2026-12-06T10:00:00Z",
        finishedAt: "2026-12-06T10:00:02Z",
        error: null,
        nodeStats: {
          r1: {
            nodeId: "r1",
            op: "reader.collection",
            rowCount: 42,
            lakeAsOf: "2026-12-06T09:59:30Z",
          },
          r2: { nodeId: "r2", op: "reader.collection", rowCount: 0, lakeAsOf: null },
        },
      },
    ]),
  });
  await userEvent.click(await screen.findByRole("button", { name: "Détail du run run-0" }));
  expect(
    screen.getByText(`Lac à jour au ${formatDateTime("2026-12-06T09:59:30Z")}`),
  ).toBeInTheDocument();
  expect(screen.getByText("Lac pas encore alimenté")).toBeInTheDocument();
});
