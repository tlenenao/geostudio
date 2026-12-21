// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { _resetRegistry, getWidget, type WidgetContext } from "../registry";
import { registerSliderFilterWidget } from "./sliderFilter";
import { ItemClientProvider } from "../../api/ItemClientProvider";
import {
  AnalyticsContextProvider,
  useAnalyticsContext,
  useClearCrossFilter,
} from "../AnalyticsContext";
import type { ItemClient } from "../../api/types";
import { expectTokenizedClasses } from "../../ui/kit/testUtils";

// Radix (Checkbox/Slider du kit) appelle ResizeObserver, absent de jsdom : stub local au fichier.
vi.stubGlobal(
  "ResizeObserver",
  class {
    observe() {}
    unobserve() {}
    disconnect() {}
  },
);

beforeEach(() => {
  _resetRegistry();
  registerSliderFilterWidget();
});

function CrossFilterProbe() {
  const ctx = useAnalyticsContext();
  return <p>crossFilter:{JSON.stringify(ctx.crossFilter)}</p>;
}

function ExternalClearButton({ datasetId }: { datasetId: string }) {
  const clearCrossFilter = useClearCrossFilter();
  return <button onClick={() => clearCrossFilter(datasetId)}>Effacer (externe)</button>;
}

function renderSlider(queryDataSource = vi.fn()) {
  const client = { queryDataSource } as unknown as ItemClient;
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const SliderFilter = getWidget("sliderFilter")!.Component;
  const ctx = {
    mode: "runtime",
    widgetId: "w1",
    data: { loading: false, error: false, records: [], datasetId: "ds-1" },
  } as unknown as WidgetContext;
  render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client}>
        <AnalyticsContextProvider interactions="auto">
          <SliderFilter
            props={{ dataSourceId: "src-1", field: "score", label: "Score" }}
            ctx={ctx}
          />
          <CrossFilterProbe />
        </AnalyticsContextProvider>
      </ItemClientProvider>
    </QueryClientProvider>,
  );
}

test("shows the shared LoadingState (role=status, spinner) while the bounds query is in flight", () => {
  renderSlider(vi.fn().mockReturnValue(new Promise(() => {})));
  const status = screen.getByRole("status");
  expect(status).toHaveTextContent("Chargement…");
  expect(status.querySelector('[aria-hidden="true"]')).not.toBeNull();
});

test("shows a discreet message when not bound to a dataset source", () => {
  const queryDataSource = vi.fn();
  const client = { queryDataSource } as unknown as ItemClient;
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const SliderFilter = getWidget("sliderFilter")!.Component;
  render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client}>
        <AnalyticsContextProvider interactions="auto">
          <SliderFilter
            props={{ dataSourceId: "", field: "", label: "Filtrer" }}
            ctx={{ mode: "runtime" } as WidgetContext}
          />
        </AnalyticsContextProvider>
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  expect(screen.getByText(/Liez ce filtre/)).toBeInTheDocument();
  expect(queryDataSource).not.toHaveBeenCalled();
});

// Radix Slider ne réagit pas à `fireEvent.change` : on pilote le pouce au clavier.
async function moveBy(thumb: HTMLElement, key: string, times: number) {
  thumb.focus();
  for (let i = 0; i < times; i++) await userEvent.keyboard(key);
}

test("fetches min/max via a two-measure statistics query and renders the bounds", async () => {
  const queryDataSource = vi
    .fn()
    .mockResolvedValue([{ id: "Total", properties: { group: "Total", min: 10, max: 90 } }]);
  renderSlider(queryDataSource);
  expect(await screen.findByText("Score (10 – 90)")).toBeInTheDocument();
  expect(queryDataSource).toHaveBeenCalledWith(
    expect.objectContaining({
      type: "statistics",
      datasetId: "ds-1",
      query: {
        measures: [
          { field: "score", agg: "min", label: "min" },
          { field: "score", agg: "max", label: "max" },
        ],
      },
    }),
  );
});

test("moving the min handle sets a range cross-filter", async () => {
  const queryDataSource = vi
    .fn()
    .mockResolvedValue([{ id: "Total", properties: { group: "Total", min: 10, max: 90 } }]);
  renderSlider(queryDataSource);
  const minInput = await screen.findByRole("slider", { name: "Borne minimale" });
  await moveBy(minInput, "{PageUp}", 4); // 10 -> 50 (PageUp = 10 pas)
  expect(await screen.findByText(/"value":\{"from":"50","to":"90"\}/)).toBeInTheDocument();
});

test("moving back to the full bounds clears the filter", async () => {
  const queryDataSource = vi
    .fn()
    .mockResolvedValue([{ id: "Total", properties: { group: "Total", min: 10, max: 90 } }]);
  renderSlider(queryDataSource);
  const minInput = await screen.findByRole("slider", { name: "Borne minimale" });
  await moveBy(minInput, "{PageUp}", 4); // 10 -> 50 (PageUp = 10 pas)
  await screen.findByText(/"from":"50"/);
  await moveBy(minInput, "{PageDown}", 4); // 50 -> 10
  expect(await screen.findByText("crossFilter:{}")).toBeInTheDocument();
});

test("shows the error message (not a perpetual loading message) when the bounds query fails", async () => {
  const queryDataSource = vi.fn().mockRejectedValue(new Error("network down"));
  renderSlider(queryDataSource);
  expect(await screen.findByRole("alert")).toHaveTextContent("Impossible de charger les bornes");
  expect(screen.queryByText("Chargement…")).not.toBeInTheDocument();
});

test("SP-B12c : le panneau de propriétés n'a pas de couleur Tailwind codée en dur", () => {
  const PropsPanel = getWidget("sliderFilter")!.PropsPanel!;
  const client = { queryDataSource: vi.fn() } as unknown as ItemClient;
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const { container } = render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client}>
        <PropsPanel
          props={{ dataSourceId: "", field: "", label: "" }}
          onChange={vi.fn()}
          dataSources={[]}
        />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  // SP-B12c : pas de couleur Tailwind de palette codée en dur — un token
  // --gs-* à la place.
  expectTokenizedClasses(container);
});

test("resets the displayed range to the full bounds when the cross-filter is cleared externally", async () => {
  const queryDataSource = vi
    .fn()
    .mockResolvedValue([{ id: "Total", properties: { group: "Total", min: 10, max: 90 } }]);
  const client = { queryDataSource } as unknown as ItemClient;
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const SliderFilter = getWidget("sliderFilter")!.Component;
  const ctx = {
    mode: "runtime",
    widgetId: "w1",
    data: { loading: false, error: false, records: [], datasetId: "ds-1" },
  } as unknown as WidgetContext;
  render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client}>
        <AnalyticsContextProvider interactions="auto">
          <SliderFilter
            props={{ dataSourceId: "src-1", field: "score", label: "Score" }}
            ctx={ctx}
          />
          <ExternalClearButton datasetId="ds-1" />
          <CrossFilterProbe />
        </AnalyticsContextProvider>
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  const minInput = await screen.findByRole("slider", { name: "Borne minimale" });
  await moveBy(minInput, "{PageUp}", 4); // 10 -> 50 (PageUp = 10 pas)
  expect(await screen.findByText("Score (50 – 90)")).toBeInTheDocument();
  fireEvent.click(screen.getByText("Effacer (externe)"));
  expect(await screen.findByText("crossFilter:{}")).toBeInTheDocument();
  expect(await screen.findByText("Score (10 – 90)")).toBeInTheDocument();
});
