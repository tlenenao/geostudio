// SPDX-License-Identifier: Apache-2.0
// Suivi T6 : pendant un rechargement, les lignes du contexte précédent sont signalées (stale).
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useEffect } from "react";
import { beforeEach, expect, test, vi } from "vitest";
import { ItemClientProvider } from "../api/ItemClientProvider";
import type { DataSource, ItemClient, WidgetItem } from "../api/types";
import type { AuthState } from "../auth/useAuth";
import { DataProvider, useSetFilter } from "./DataContext";
import { _resetRegistry } from "./registry";
import { registerBuiltinWidgets } from "./widgets/index";
import { WidgetHost } from "./WidgetHost";

const authState: AuthState = {
  isLoading: false,
  isAuthenticated: true,
  username: "u",
  error: null,
  getAccessToken: () => "t",
  signIn: vi.fn(),
  signOut: vi.fn(),
};
vi.mock("../auth/useAuth", () => ({ useAuth: () => authState }));
const mounts = { n: 0 };
vi.mock("./EChart", () => ({
  EChart: () => {
    useEffect(() => {
      mounts.n += 1;
    }, []);
    return <div data-testid="echart" />;
  },
}));

beforeEach(() => {
  mounts.n = 0;
  _resetRegistry();
  registerBuiltinWidgets();
});

const sources: DataSource[] = [
  { id: "a", type: "features", service: "featureserv", layer: "la", query: {} },
];
const item = (widget: string, props: Record<string, unknown>): WidgetItem => ({
  id: `w-${widget}`,
  widget,
  x: 0,
  y: 0,
  w: 2,
  h: 2,
  props: { dataSourceId: "a", ...props },
});

function FilterA() {
  const setFilter = useSetFilter();
  return <button onClick={() => setFilter("a", { q: "x" })}>filtrer</button>;
}

function setup(widgets: WidgetItem[]) {
  let release!: () => void;
  const gate = new Promise<void>((r) => (release = r));
  const client = {
    queryDataSource: vi.fn(async (s: DataSource) => {
      if (s.query.q) await gate;
      return [{ id: 1, properties: { v: 1, c: "k" } }];
    }),
    featuresUrl: vi.fn().mockReturnValue("https://fs/x"),
  } as unknown as ItemClient;
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client}>
        <DataProvider sources={sources}>
          {widgets.map((w) => (
            <WidgetHost key={w.id} item={w} mode="runtime" navigate={() => {}} />
          ))}
          <FilterA />
        </DataProvider>
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  return release;
}

test("chart : aria-busy et mention « Mise à jour… » pendant le rechargement, retirés ensuite", async () => {
  const release = setup([item("chart", { type: "bar", categoryField: "c", valueFields: ["v"] })]);
  await screen.findByTestId("echart");
  expect(document.querySelector("[aria-busy='true']")).toBeNull();
  await userEvent.click(screen.getByText("filtrer"));
  await waitFor(() => expect(document.querySelector("[aria-busy='true']")).not.toBeNull());
  expect(screen.getByText("Mise à jour…")).toBeInTheDocument();
  release();
  await waitFor(() => expect(document.querySelector("[aria-busy='true']")).toBeNull());
});

test("indicator : ne présente pas le total de l'ancien contexte pendant le rechargement", async () => {
  const release = setup([item("indicator", { label: "Total", agg: "count" })]);
  await screen.findByText("1");
  await userEvent.click(screen.getByText("filtrer"));
  await waitFor(() => expect(screen.queryByText("1")).toBeNull());
  release();
  await screen.findByText("1");
});

test("le widget n'est monté qu'une fois à travers stale false -> true -> false", async () => {
  const release = setup([item("chart", { type: "bar", categoryField: "c", valueFields: ["v"] })]);
  await screen.findByTestId("echart");
  await userEvent.click(screen.getByText("filtrer"));
  await waitFor(() => expect(document.querySelector("[aria-busy='true']")).not.toBeNull());
  release();
  await waitFor(() => expect(document.querySelector("[aria-busy='true']")).toBeNull());
  expect(mounts.n).toBe(1);
});

test("le widget n'est monté qu'une fois quand l'avis de retard du lac apparaît", async () => {
  const client = {
    queryDataSourcePage: vi.fn(async (s: DataSource) => ({
      records: [{ id: 1, properties: { v: 1, c: "k" } }],
      total: 1,
      lake: s.query.q ? { pending: true } : undefined,
    })),
    queryDataSource: vi.fn(),
    featuresUrl: vi.fn().mockReturnValue("https://fs/x"),
  } as unknown as ItemClient;
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client}>
        <DataProvider sources={sources}>
          <WidgetHost
            item={item("chart", { type: "bar", categoryField: "c", valueFields: ["v"] })}
            mode="runtime"
            navigate={() => {}}
          />
          <FilterA />
        </DataProvider>
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  await screen.findByTestId("echart");
  expect(document.querySelector("[data-lake-notice]")).toBeNull();
  await userEvent.click(screen.getByText("filtrer"));
  await waitFor(() => expect(document.querySelector("[data-lake-notice]")).not.toBeNull());
  expect(mounts.n).toBe(1);
});
