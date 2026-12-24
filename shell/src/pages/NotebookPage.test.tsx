// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, expect, test, vi } from "vitest";
import { http, HttpResponse } from "msw";
import { server } from "../test/msw/server";
import { createItemClient } from "../api/itemClient";
import { ItemClientProvider } from "../api/ItemClientProvider";
import { readNotebook } from "../lib/notebook";
import { NotebookPage } from "./NotebookPage";

// ECharts ne se rend pas dans jsdom : on expose l'option reçue.
vi.mock("../builder/EChart", () => ({
  EChart: ({ option }: { option: { series: { type: string; data: unknown[] }[] } }) => (
    <div
      data-testid="echart"
      data-type={option.series[0].type}
      data-values={JSON.stringify(option.series[0].data)}
    />
  ),
}));

beforeEach(() => localStorage.clear());

function Harness() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const client = createItemClient({ coreUrl: "https://core.test", getToken: () => "t" });
  return (
    <MemoryRouter>
      <QueryClientProvider client={queryClient}>
        <ItemClientProvider client={client}>
          <NotebookPage />
        </ItemClientProvider>
      </QueryClientProvider>
    </MemoryRouter>
  );
}

function mockSql(onPost?: (body: unknown) => void) {
  server.use(
    http.post("https://core.test/v1/analytics/sql", async ({ request }) => {
      onPost?.(await request.json());
      return HttpResponse.json({
        columns: ["nom", "surface"],
        rows: [
          ["Parc A", 12],
          ["Parc B", 30],
        ],
        truncated: false,
      });
    }),
  );
}

test("une cellule SQL s'exécute par le bac à sable et affiche son tableau", async () => {
  const posted: unknown[] = [];
  mockSql((b) => posted.push(b));
  render(<Harness />);
  await userEvent.type(screen.getByRole("textbox", { name: "Cellule 1" }), "select * from parcs");
  await userEvent.click(screen.getByRole("button", { name: "Exécuter la cellule 1" }));
  expect(await screen.findByRole("cell", { name: "Parc A" })).toBeInTheDocument();
  expect(posted).toEqual([{ sql: "select * from parcs" }]);
});

test("une cellule passe en graphique en barres puis en courbe", async () => {
  mockSql();
  render(<Harness />);
  await userEvent.type(screen.getByRole("textbox", { name: "Cellule 1" }), "select 1");
  await userEvent.click(screen.getByRole("button", { name: "Exécuter la cellule 1" }));
  await screen.findByRole("cell", { name: "Parc A" });
  await userEvent.selectOptions(
    screen.getByRole("combobox", { name: "Visualisation de la cellule 1" }),
    "bar",
  );
  const chart = await screen.findByTestId("echart");
  expect(chart).toHaveAttribute("data-type", "bar");
  expect(chart).toHaveAttribute("data-values", "[12,30]");
  expect(screen.queryByRole("cell", { name: "Parc A" })).not.toBeInTheDocument();
  await userEvent.selectOptions(
    screen.getByRole("combobox", { name: "Visualisation de la cellule 1" }),
    "line",
  );
  expect(await screen.findByTestId("echart")).toHaveAttribute("data-type", "line");
});

test("ajout et suppression de cellules, conservées pour la prochaine visite", async () => {
  render(<Harness />);
  await userEvent.click(screen.getByRole("button", { name: "Ajouter une cellule" }));
  await userEvent.type(screen.getByRole("textbox", { name: "Cellule 2" }), "select 2");
  await waitFor(() => expect(readNotebook().map((c) => c.sql)).toEqual(["", "select 2"]));
  await userEvent.click(screen.getByRole("button", { name: "Supprimer la cellule 1" }));
  await waitFor(() => expect(readNotebook().map((c) => c.sql)).toEqual(["select 2"]));
  expect(screen.getByRole("textbox", { name: "Cellule 1" })).toHaveValue("select 2");
});

test("une erreur du bac à sable s'affiche dans la cellule", async () => {
  server.use(
    http.post("https://core.test/v1/analytics/sql", () =>
      HttpResponse.json(
        { errors: [{ field: "sql", message: "Parser Error: syntax error" }] },
        { status: 400 },
      ),
    ),
  );
  render(<Harness />);
  await userEvent.type(screen.getByRole("textbox", { name: "Cellule 1" }), "selec");
  await userEvent.click(screen.getByRole("button", { name: "Exécuter la cellule 1" }));
  expect(await screen.findByText(/syntax error/)).toBeInTheDocument();
});
