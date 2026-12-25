// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { _resetRegistry, getWidget } from "../registry";
import type { WidgetContext } from "../registry";
import { ItemClientProvider } from "../../api/ItemClientProvider";
import type { ItemClient } from "../../api/types";
import { ActionBus } from "../ActionBus";
import { PREVIEW_DELAY_MS, registerAnalysisWidget } from "./analysis";

beforeEach(() => {
  _resetRegistry();
  registerAnalysisWidget();
});

const TOOLS = [
  {
    name: "buffer",
    label: "Tampon",
    help: "Zone tampon autour des entités.",
    needsOtherCollection: false,
    paramsSchema: {
      properties: { distance: { type: "number", title: "Distance" } },
      required: ["distance"],
    },
  },
  {
    name: "intersection",
    label: "Intersection",
    help: "",
    needsOtherCollection: true,
    paramsSchema: { properties: {} },
  },
];

function renderWidget(mode: WidgetContext["mode"], over: Partial<ItemClient> = {}) {
  const client = {
    listAnalysisTools: vi.fn().mockResolvedValue(TOOLS),
    listCollections: vi.fn().mockResolvedValue([{ id: "c1", title: "Villes" }]),
    runAnalysis: vi.fn().mockResolvedValue({
      tool: "buffer",
      output: "ephemeral",
      srid: 4326,
      featureCollection: { type: "FeatureCollection", features: [{}, {}] },
    }),
    ...over,
  };
  const Widget = getWidget("analysis")!.Component;
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ItemClientProvider client={client as unknown as ItemClient}>
        <Widget props={{}} ctx={{ mode } as WidgetContext} />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  return client;
}

test("exécute l'outil avec les paramètres typés puis affiche le décompte", async () => {
  const client = renderWidget("runtime");
  await screen.findByRole("option", { name: "Tampon" });
  fireEvent.change(screen.getByLabelText("Outil d'analyse"), { target: { value: "buffer" } });
  fireEvent.change(await screen.findByLabelText("Collection analysée"), {
    target: { value: "c1" },
  });
  fireEvent.change(screen.getByLabelText(/Distance/), { target: { value: "500" } });
  fireEvent.click(screen.getByRole("button", { name: "Exécuter" }));
  await screen.findByText(/2 entité\(s\) en résultat/);
  expect(client.runAnalysis).toHaveBeenCalledWith(
    "c1",
    {
      tool: "buffer",
      params: { distance: 500 },
      otherCollectionId: undefined,
      output: "ephemeral",
    },
    expect.any(AbortSignal),
  );
});

test("l'outil à deux jeux exige la seconde collection", async () => {
  renderWidget("runtime");
  await screen.findByRole("option", { name: "Intersection" });
  fireEvent.change(screen.getByLabelText("Outil d'analyse"), { target: { value: "intersection" } });
  fireEvent.change(await screen.findByLabelText("Collection analysée"), {
    target: { value: "c1" },
  });
  expect(screen.getByRole("button", { name: "Exécuter" })).toBeDisabled();
  fireEvent.change(screen.getByLabelText("Seconde collection"), { target: { value: "c1" } });
  expect(screen.getByRole("button", { name: "Exécuter" })).toBeEnabled();
});

test("une erreur serveur est annoncée", async () => {
  renderWidget("runtime", { runAnalysis: vi.fn().mockRejectedValue(new Error("refusé")) });
  await screen.findByRole("option", { name: "Tampon" });
  fireEvent.change(screen.getByLabelText("Outil d'analyse"), { target: { value: "buffer" } });
  fireEvent.change(await screen.findByLabelText("Collection analysée"), {
    target: { value: "c1" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Exécuter" }));
  await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("refusé"));
});

test("statistiques raster : le raster se choisit dans la liste des COG hébergés", async () => {
  const zonal = {
    name: "zonalStats",
    label: "Statistiques raster par zone",
    help: "",
    needsOtherCollection: false,
    paramsSchema: {
      properties: {
        rasterItemId: { type: "string", title: "Raster" },
        stats: { type: "array", title: "Statistiques" },
      },
      required: ["rasterItemId"],
    },
  };
  const client = renderWidget("runtime", {
    listAnalysisTools: vi.fn().mockResolvedValue([zonal]),
    listHostedRasterSources: vi.fn().mockResolvedValue([{ id: "r1", title: "MNT" }]),
  });
  await screen.findByRole("option", { name: "Statistiques raster par zone" });
  fireEvent.change(screen.getByLabelText("Outil d'analyse"), { target: { value: "zonalStats" } });
  fireEvent.change(await screen.findByLabelText("Collection analysée"), {
    target: { value: "c1" },
  });
  await screen.findByRole("option", { name: "MNT" });
  fireEvent.change(screen.getByLabelText(/^Raster/), { target: { value: "r1" } });
  fireEvent.change(screen.getByLabelText("Statistiques"), { target: { value: "count, mean" } });
  fireEvent.click(screen.getByRole("button", { name: "Exécuter" }));
  await waitFor(() =>
    expect(client.runAnalysis).toHaveBeenCalledWith(
      "c1",
      {
        tool: "zonalStats",
        params: { rasterItemId: "r1", stats: ["count", "mean"] },
        otherCollectionId: undefined,
        output: "ephemeral",
      },
      expect.any(AbortSignal),
    ),
  );
});

test("en mode edit : aucun appel réseau", () => {
  const client = renderWidget("edit");
  expect(client.listAnalysisTools).not.toHaveBeenCalled();
  expect(screen.queryByLabelText("Outil d'analyse")).toBeNull();
});

// --- Carte reliée : sélection et aperçu automatique -------------------------------------------

type Deferred = {
  resolve: (n: number) => void;
  signal: AbortSignal;
  body: Record<string, unknown>;
};

async function renderLinked(over: Partial<ItemClient> = {}) {
  const bus = new ActionBus();
  bus.configure([
    { id: "1", from: "map", event: "selectionChanged", to: "an", action: "setSelection" },
    { id: "2", from: "an", event: "resultComputed", to: "map", action: "showResult" },
    { id: "3", from: "an", event: "resultCleared", to: "map", action: "clearResult" },
  ]);
  const shown = vi.fn();
  const cleared = vi.fn();
  bus.register("map", "showResult", shown);
  bus.register("map", "clearResult", cleared);
  const calls: Deferred[] = [];
  const runAnalysis = vi.fn(
    (_id: string, body: unknown, signal?: AbortSignal) =>
      new Promise((resolve, reject) => {
        signal?.addEventListener("abort", () => reject(new DOMException("annulé", "AbortError")));
        calls.push({
          signal: signal!,
          body: body as Record<string, unknown>,
          resolve: (n) =>
            resolve({
              tool: "buffer",
              output: "ephemeral",
              srid: 4326,
              truncated: false,
              rowCount: n,
              featureCollection: { type: "FeatureCollection", features: Array(n).fill({}) },
            }),
        });
      }),
  );
  const client = {
    listAnalysisTools: vi.fn().mockResolvedValue(TOOLS),
    listCollections: vi.fn().mockResolvedValue([{ id: "c1", title: "Villes" }]),
    runAnalysis,
    ...over,
  };
  const Widget = getWidget("analysis")!.Component;
  const view = render(
    <QueryClientProvider client={new QueryClient()}>
      <ItemClientProvider client={client as unknown as ItemClient}>
        <Widget props={{}} ctx={{ mode: "runtime", bus, widgetId: "an" } as WidgetContext} />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  await screen.findByRole("option", { name: "Tampon" });
  await screen.findByRole("option", { name: "Villes" });
  vi.useFakeTimers();
  const select = (ids: string[], extra: Record<string, unknown> = {}) =>
    act(() =>
      bus.emit("map", "selectionChanged", { collectionId: "c1", pkColumn: "code", ids, ...extra }),
    );
  const wait = (ms = PREVIEW_DELAY_MS) => act(() => vi.advanceTimersByTimeAsync(ms));
  const answer = (i: number, n: number) => act(async () => calls[i].resolve(n));
  return { view, bus, shown, cleared, calls, runAnalysis, select, wait, answer };
}

function chooseBuffer(distance = "500") {
  fireEvent.change(screen.getByLabelText("Outil d'analyse"), { target: { value: "buffer" } });
  if (distance)
    fireEvent.change(screen.getByLabelText(/Distance/), { target: { value: distance } });
}

describe("carte reliée", () => {
  afterEach(() => vi.useRealTimers());

  test("une sélection choisit la collection et lance l'aperçu une fois après 400 ms", async () => {
    const h = await renderLinked();
    chooseBuffer();
    h.select(["1"]);
    await h.wait(200);
    h.select(["1", "a,b"]);
    await h.wait(PREVIEW_DELAY_MS - 1);
    expect(h.calls).toHaveLength(0);
    await h.wait(1);
    expect(h.calls).toHaveLength(1);
    expect(h.runAnalysis.mock.calls[0][0]).toBe("c1");
    // La virgule d'un identifiant est échappée (contrat `__in` du cœur).
    expect(h.calls[0].body).toMatchObject({
      tool: "buffer",
      output: "ephemeral",
      params: { distance: 500 },
      filters: { code__in: "1,a\\,b" },
    });
    expect(screen.getByText(/Entités sélectionnées sur la carte : 2/)).toBeInTheDocument();
    await h.answer(0, 3);
    expect(h.shown).toHaveBeenCalledWith(
      expect.objectContaining({ tool: "buffer", params: { distance: 500 }, truncated: false }),
    );
    expect(screen.getByText(/3 entité\(s\) en résultat/)).toBeInTheDocument();
  });

  test("sans sélection, ou sans paramètre requis, rien ne part tout seul", async () => {
    const h = await renderLinked();
    chooseBuffer();
    fireEvent.change(screen.getByLabelText("Collection analysée"), { target: { value: "c1" } });
    await h.wait(2000);
    expect(h.calls).toHaveLength(0);
    chooseBuffer("");
    h.select(["1"]);
    await h.wait(2000);
    expect(h.calls).toHaveLength(0);
  });

  test("une nouvelle sélection annule l'aperçu en cours ; seule la dernière réponse compte", async () => {
    const h = await renderLinked();
    chooseBuffer();
    h.select(["1"]);
    await h.wait();
    h.select(["2"]);
    expect(h.calls[0].signal.aborted).toBe(true);
    await h.wait();
    await h.answer(1, 5);
    await h.answer(0, 1);
    expect(h.shown).toHaveBeenCalledTimes(1);
    expect(screen.getByText(/5 entité/)).toBeInTheDocument();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  test("vider la sélection, changer d'outil ou une erreur retirent le résultat de la carte", async () => {
    const h = await renderLinked();
    chooseBuffer();
    h.select(["1"]);
    await h.wait();
    await h.answer(0, 1);
    h.select([]);
    expect(h.cleared).toHaveBeenCalledTimes(1);
    expect(screen.queryByText(/en résultat/)).toBeNull();
    h.select(["2"]);
    await h.wait();
    await h.answer(1, 1);
    fireEvent.change(screen.getByLabelText("Outil d'analyse"), { target: { value: "" } });
    expect(h.cleared).toHaveBeenCalledTimes(2);
    chooseBuffer();
    await h.wait();
    await h.answer(2, 1);
    h.runAnalysis.mockRejectedValueOnce(new Error("trop de données"));
    h.select(["3"]);
    await h.wait();
    expect(screen.getByRole("alert")).toHaveTextContent("trop de données");
    expect(h.cleared).toHaveBeenCalledTimes(3);
  });

  test("« Analyser toute la collection » abandonne la sélection", async () => {
    const h = await renderLinked();
    chooseBuffer();
    h.select(["1"], { truncated: true });
    expect(screen.getByText(/limite atteinte/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Analyser toute la collection" }));
    await h.wait(2000);
    expect(h.calls).toHaveLength(0);
    fireEvent.click(screen.getByRole("button", { name: "Exécuter" }));
    expect(h.calls[0].body.filters).toBeUndefined();
  });

  test("l'enregistrement garde le filtre et n'est pas annulé par un aperçu", async () => {
    const h = await renderLinked();
    chooseBuffer();
    h.select(["1"]);
    await h.wait();
    await h.answer(0, 1);
    fireEvent.change(screen.getByLabelText("Titre de la collection de sortie"), {
      target: { value: "Zones" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Enregistrer/ }));
    expect(h.calls[1].body).toMatchObject({
      output: "collection",
      title: "Zones",
      filters: { code__in: "1" },
    });
    h.select(["2"]);
    await h.wait();
    await h.answer(1, 7);
    expect(screen.getByText(/7/)).toBeInTheDocument();
  });

  test("réglage modifié après l'aperçu : l'enregistrement attend une nouvelle exécution", async () => {
    const h = await renderLinked();
    chooseBuffer();
    fireEvent.change(screen.getByLabelText("Collection analysée"), { target: { value: "c1" } });
    fireEvent.click(screen.getByRole("button", { name: "Exécuter" }));
    await h.answer(0, 1);
    fireEvent.change(screen.getByLabelText("Titre de la collection de sortie"), {
      target: { value: "Zones" },
    });
    const save = screen.getByRole("button", { name: /Enregistrer/ });
    expect(save).toBeEnabled();
    fireEvent.change(screen.getByLabelText(/Distance/), { target: { value: "900" } });
    expect(save).toBeDisabled();
    expect(screen.getByText(/Les réglages ont changé/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Exécuter" }));
    await h.answer(1, 1);
    expect(save).toBeEnabled();
  });

  test("le démontage retire de la carte le résultat affiché", async () => {
    const h = await renderLinked();
    chooseBuffer();
    h.select(["1"]);
    await h.wait();
    await h.answer(0, 1);
    h.cleared.mockClear();
    h.view.unmount();
    expect(h.cleared).toHaveBeenCalledTimes(1);
  });

  test("le démontage annule la requête et n'émet rien", async () => {
    const h = await renderLinked();
    chooseBuffer();
    h.select(["1"]);
    await h.wait();
    h.view.unmount();
    expect(h.calls[0].signal.aborted).toBe(true);
    await h.answer(0, 1);
    expect(h.shown).not.toHaveBeenCalled();
    expect(h.cleared).not.toHaveBeenCalled();
  });
});
