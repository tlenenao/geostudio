// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { expect, test, vi } from "vitest";
import { ItemClientProvider } from "../api/ItemClientProvider";
import type { DataSource, ItemClient } from "../api/types";
import { DataSourcePanel } from "./DataSourcePanel";

const features = (id: string, over: Partial<DataSource> = {}): DataSource => ({
  id,
  type: "features",
  service: "core",
  layer: id,
  query: {},
  ...over,
});

let current: DataSource[];
let restore: (sources: DataSource[]) => void;
function setup(initial: DataSource[]) {
  const client = {
    listAnalysisTools: vi.fn().mockResolvedValue([
      {
        name: "buffer",
        label: "Tampon",
        help: "",
        needsOtherCollection: false,
        paramsSchema: {
          properties: { distance: { type: "number", title: "Distance" } },
          required: ["distance"],
        },
      },
    ]),
    listCollections: vi.fn().mockResolvedValue([]),
  } as unknown as ItemClient;
  function Host() {
    const [sources, setSources] = useState(initial);
    current = sources;
    restore = setSources;
    return <DataSourcePanel sources={sources} onChange={setSources} />;
  }
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ItemClientProvider client={client}>
        <Host />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
}

test("choisir « Analyse » donne la forme attendue par le cœur, puis se règle au formulaire", async () => {
  setup([
    features("villes"),
    features("arcgis", { service: "arcgis" }),
    { ...features("stats"), type: "statistics" },
    features("x", { datasetId: "d1", live: true, query: { limit: 5 } }),
  ]);
  fireEvent.change(screen.getByLabelText("Type de la source x"), { target: { value: "analysis" } });
  expect(current[3]).toEqual({
    id: "x",
    type: "analysis",
    service: "core",
    layer: "",
    query: {},
    analysis: { inputSourceId: "villes", tool: "", params: {} },
  });
  // Seules les sources « features » du cœur peuvent nourrir une analyse.
  const input = screen.getByLabelText("Source à analyser");
  expect([...input.querySelectorAll("option")].map((o) => o.value)).toEqual(["", "villes"]);
  await screen.findByRole("option", { name: "Tampon" });
  fireEvent.change(screen.getByLabelText("Outil d'analyse"), { target: { value: "buffer" } });
  expect(screen.getByText(/paramètres obligatoires/)).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText(/Distance/), { target: { value: "250" } });
  expect(current[3].analysis).toEqual({
    inputSourceId: "villes",
    tool: "buffer",
    params: { distance: 250 },
  });
  expect(screen.queryByText(/paramètres obligatoires/)).toBeNull();
  fireEvent.change(screen.getByLabelText("Type de la source x"), { target: { value: "features" } });
  expect(current[3]).not.toHaveProperty("analysis");
});

test("supprimer l'entrée ou changer son type signale la source orpheline", () => {
  const analysis: DataSource = {
    ...features("an"),
    type: "analysis",
    layer: "",
    analysis: { inputSourceId: "villes", tool: "buffer", params: { distance: 1 } },
  };
  setup([features("villes"), analysis]);
  expect(screen.queryByRole("alert")).toBeNull();
  fireEvent.change(screen.getByLabelText("Type de la source villes"), {
    target: { value: "statistics" },
  });
  expect(screen.getByRole("alert")).toHaveTextContent(/ne pourra pas être enregistrée/);
  fireEvent.change(screen.getByLabelText("Type de la source villes"), {
    target: { value: "features" },
  });
  expect(screen.queryByRole("alert")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Retirer villes" }));
  expect(screen.getByRole("alert")).toBeInTheDocument();
});

test("annuler rend sa valeur au champ ; une saisie en cours n'est pas réécrite", async () => {
  setup([
    features("villes"),
    {
      ...features("an"),
      type: "analysis",
      layer: "",
      analysis: { inputSourceId: "villes", tool: "buffer", params: { distance: 100 } },
    },
  ]);
  const before = current;
  const input = await screen.findByLabelText(/Distance/);
  fireEvent.change(input, { target: { value: "250.0" } });
  expect(input).toHaveValue(250);
  expect((input as HTMLInputElement).value).toBe("250.0");
  act(() => restore(before));
  expect(input).toHaveValue(100);
});
