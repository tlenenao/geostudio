// SPDX-License-Identifier: Apache-2.0
// SHELL-06 : filtrer la source A ne doit pas re-rendre un widget lié à la source B.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { ItemClientProvider } from "../api/ItemClientProvider";
import type { DataSource, DataSourceState, ItemClient, WidgetItem } from "../api/types";
import type { AuthState } from "../auth/useAuth";
import { DataProvider, sameDataSourceState, useSetFilter } from "./DataContext";
import { _resetRegistry, registerWidget } from "./registry";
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

const renders: Record<string, number> = {};
beforeEach(() => {
  _resetRegistry();
  for (const k of Object.keys(renders)) delete renders[k];
  registerWidget({
    type: "probe",
    label: "Probe",
    defaultProps: {},
    defaultSize: { w: 2, h: 2 },
    PropsPanel: () => null,
    Component: ({ props, ctx }) => {
      const id = String(props.dataSourceId);
      renders[id] = (renders[id] ?? 0) + 1;
      return <p>{`${id}:${ctx.data?.records.length ?? "-"}`}</p>;
    },
  });
});

const sources: DataSource[] = [
  { id: "a", type: "features", service: "featureserv", layer: "la", query: {} },
  { id: "b", type: "features", service: "featureserv", layer: "lb", query: {} },
];
const item = (id: string): WidgetItem => ({
  id,
  widget: "probe",
  x: 0,
  y: 0,
  w: 2,
  h: 2,
  props: { dataSourceId: id },
});

function FilterA() {
  const setFilter = useSetFilter();
  return <button onClick={() => setFilter("a", { q: "x" })}>filtrer A</button>;
}

test("filtrer la source A ne re-rend pas le widget lié à B", async () => {
  const client = {
    queryDataSource: vi.fn(async (s: DataSource) =>
      s.id === "a" && s.query.q ? [] : [{ id: 1, properties: {} }],
    ),
    featuresUrl: vi.fn().mockReturnValue("https://fs/x"),
  } as unknown as ItemClient;
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client}>
        <DataProvider sources={sources}>
          <WidgetHost item={item("a")} mode="runtime" navigate={() => {}} />
          <WidgetHost item={item("b")} mode="runtime" navigate={() => {}} />
          <FilterA />
        </DataProvider>
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  await waitFor(() => expect(screen.getByText("b:1")).toBeInTheDocument());
  await waitFor(() => expect(screen.getByText("a:1")).toBeInTheDocument());
  const before = renders.b;
  await userEvent.click(screen.getByText("filtrer A"));
  await waitFor(() => expect(screen.getByText("a:0")).toBeInTheDocument());
  expect(renders.b).toBe(before);
});

test("sameDataSourceState compare resolvedSource par valeur et le reste par identité", () => {
  const records: never[] = [];
  const s: DataSourceState = {
    loading: false,
    error: false,
    records,
    resolvedSource: sources[0],
  };
  expect(sameDataSourceState(s, { ...s, resolvedSource: { ...sources[0] } })).toBe(true);
  expect(sameDataSourceState(s, { ...s, records: [] })).toBe(false);
});

test("sameDataSourceState voit chaque champ : aucun changement d'état n'est masqué", () => {
  const base: DataSourceState = { loading: false, error: false, records: [], total: 1 };
  expect(sameDataSourceState(base, { ...base })).toBe(true);
  const variants: Partial<DataSourceState>[] = [
    { loading: true },
    { error: true },
    { total: 2 },
    { total: null },
    { lake: { asOf: null, pending: true } },
    { layer: "x" },
    { url: "u" },
    { datasetId: "d" },
    { pkColumn: "pk" },
    { collectionId: "c" },
    { hasGeometry: true },
    { resolvedSource: sources[0] },
  ];
  for (const v of variants) {
    expect(sameDataSourceState(base, { ...base, ...v }), JSON.stringify(v)).toBe(false);
  }
});
