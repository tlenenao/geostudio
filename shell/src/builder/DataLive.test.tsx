// SPDX-License-Identifier: Apache-2.0
// Z07 / ADR 0026 : mise à jour en direct d'une source (flux SSE des versions de collection).
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import type { DataSource, ItemClient } from "../api/types";
import { ItemClientProvider } from "../api/ItemClientProvider";
import { DataProvider, useDataStates } from "./DataContext";
import { refreshIntervalMs } from "./dataSourceQuery";
import { DataSourcePanel } from "./DataSourcePanel";

function Quiet() {
  useDataStates();
  return null;
}

function setup(sources: DataSource[]) {
  let push: (v: Record<string, string | null>) => void = () => {};
  const subscribeCollectionVersions = vi.fn(
    (
      _ids: string[],
      onVersions: (v: Record<string, string | null>) => void,
      signal: AbortSignal,
    ) => {
      push = onVersions;
      return new Promise<void>((resolve) => {
        signal.addEventListener("abort", () => resolve());
      });
    },
  );
  const queryDataSource = vi.fn().mockResolvedValue([{ id: 1, properties: {} }]);
  const client = {
    queryDataSource,
    subscribeCollectionVersions,
    getCollectionSchema: vi.fn().mockResolvedValue({ pk: "id", geometry: null }),
    featuresUrl: vi.fn().mockReturnValue("https://core/x/items.json"),
  } as unknown as ItemClient;
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const view = render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client}>
        <DataProvider sources={sources}>
          <Quiet />
        </DataProvider>
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  return {
    qc,
    push: (v: Record<string, string | null>) => push(v),
    queryDataSource,
    subscribeCollectionVersions,
    view,
  };
}

const core = (id: string, layer: string, live?: boolean): DataSource => ({
  id,
  type: "features",
  service: "core",
  layer,
  query: {},
  ...(live ? { live } : {}),
});

const callsFor = (fn: ReturnType<typeof vi.fn>, id: string) =>
  fn.mock.calls.filter(([s]) => (s as DataSource).id === id).length;

test("une source en direct est relue quand la version de sa collection change, pas avant", async () => {
  const { push, queryDataSource, subscribeCollectionVersions, view } = setup([
    core("a", "parcs", true),
    core("b", "arbres", true),
    core("still", "parcs"),
  ]);
  await waitFor(() => expect(subscribeCollectionVersions).toHaveBeenCalled());
  // Un seul flux pour toutes les collections en direct de l'app.
  expect(subscribeCollectionVersions).toHaveBeenCalledTimes(1);
  expect(subscribeCollectionVersions.mock.calls[0][0]).toEqual(["arbres", "parcs"]);
  await waitFor(() => expect(queryDataSource).toHaveBeenCalledTimes(3));
  push({ parcs: "1", arbres: null }); // synchronisation initiale : rien à relire
  push({ parcs: "1", arbres: null });
  await new Promise((r) => setTimeout(r, 20));
  expect(queryDataSource).toHaveBeenCalledTimes(3);
  push({ parcs: "2", arbres: null });
  await waitFor(() => expect(callsFor(queryDataSource, "a")).toBe(2));
  expect(callsFor(queryDataSource, "b")).toBe(1);
  expect(callsFor(queryDataSource, "still")).toBe(1); // pas en direct : jamais relue
  view.unmount();
  const signal = subscribeCollectionVersions.mock.calls[0][2];
  expect(signal.aborted).toBe(true);
});

test("sans source en direct, aucun flux n'est ouvert", async () => {
  const { queryDataSource, subscribeCollectionVersions } = setup([core("a", "parcs")]);
  await waitFor(() => expect(queryDataSource).toHaveBeenCalledTimes(1));
  expect(subscribeCollectionVersions).not.toHaveBeenCalled();
});

test("une source en direct garde un sondage lent de repli (flux coupé par un proxy)", () => {
  expect(refreshIntervalMs(core("a", "parcs", true))).toBe(60_000);
  expect(refreshIntervalMs({ ...core("a", "parcs", true), refreshSeconds: 10 })).toBe(10_000);
});

test("le panneau propose « En direct » pour une collection du cœur", async () => {
  const sources: DataSource[] = [core("d1", "parcs")];
  const onChange = vi.fn();
  const { rerender } = render(<DataSourcePanel sources={sources} onChange={onChange} />);
  await userEvent.selectOptions(screen.getByLabelText("Rafraîchissement de la source d1"), "live");
  const picked = (onChange.mock.calls.at(-1)![0] as DataSource[])[0];
  expect(picked.live).toBe(true);
  expect(picked.refreshSeconds).toBeUndefined();
  rerender(<DataSourcePanel sources={[picked]} onChange={onChange} />);
  expect(screen.getByLabelText("Rafraîchissement de la source d1")).toHaveValue("live");
  await userEvent.selectOptions(screen.getByLabelText("Rafraîchissement de la source d1"), "30");
  const back = (onChange.mock.calls.at(-1)![0] as DataSource[])[0];
  expect(back.live).toBeUndefined();
  expect(back.refreshSeconds).toBe(30);
});

test("hors collection du cœur, « En direct » n'est pas proposé", () => {
  render(
    <DataSourcePanel
      sources={[{ id: "d1", type: "features", service: "featureserv", layer: "x", query: {} }]}
      onChange={vi.fn()}
    />,
  );
  expect(screen.queryByRole("option", { name: "En direct" })).toBeNull();
});

test("les lectures dérivées de la source (agrégat exact, saisies de la collection) sont périmées aussi", async () => {
  const { qc, push, subscribeCollectionVersions } = setup([core("a", "parcs", true)]);
  await waitFor(() => expect(subscribeCollectionVersions).toHaveBeenCalled());
  const keys = [
    ["indicator-exact", "a#exact"],
    ["my-entries", "parcs"],
    ["indicator-exact", "b#exact"],
  ];
  keys.forEach((k) => qc.setQueryData(k, 1));
  push({ parcs: "1" });
  push({ parcs: "2" });
  await waitFor(() =>
    expect(keys.map((k) => qc.getQueryState(k)?.isInvalidated)).toEqual([true, true, false]),
  );
});
