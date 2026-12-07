// SPDX-License-Identifier: Apache-2.0
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test } from "vitest";
import { _resetRegistry, getWidget } from "../registry";
import {
  AnalyticsContextProvider,
  EMPTY_ANALYTICS_CONTEXT,
  useAnalyticsContext,
} from "../AnalyticsContext";
import { registerDateRangeFilterWidget } from "./dateRangeFilter";
import type { WidgetContext } from "../registry";
import { expectTokenizedClasses } from "../../ui/kit/testUtils";

beforeEach(() => {
  _resetRegistry();
  registerDateRangeFilterWidget();
});

function TimeRangeProbe() {
  const ctx = useAnalyticsContext();
  return <p>timeRange:{ctx.timeRange ? `${ctx.timeRange.from}..${ctx.timeRange.to}` : "none"}</p>;
}

test("registers with no events/actions (a global control, not a bus-wired source filter)", () => {
  const def = getWidget("dateRangeFilter")!;
  expect(def.events).toBeUndefined();
  expect(def.actions).toBeUndefined();
});

test("sets the time range when both dates are filled, only when interactions is auto", async () => {
  const DateRangeFilter = getWidget("dateRangeFilter")!.Component;
  render(
    <AnalyticsContextProvider interactions="auto">
      <DateRangeFilter props={{ label: "Période" }} ctx={{ mode: "runtime" } as WidgetContext} />
      <TimeRangeProbe />
    </AnalyticsContextProvider>,
  );
  await userEvent.type(screen.getByLabelText("Date de début"), "2026-01-01");
  await userEvent.type(screen.getByLabelText("Date de fin"), "2026-02-01");
  expect(await screen.findByText("timeRange:2026-01-01..2026-02-01")).toBeInTheDocument();
});

test("PropsPanel's label field has no hardcoded palette color", () => {
  const Panel = getWidget("dateRangeFilter")!.PropsPanel!;
  const { container } = render(<Panel props={{}} dataSources={[]} onChange={() => {}} />);
  // SP-B12c : pas de couleur Tailwind de palette codée en dur — un token
  // --gs-* à la place.
  expectTokenizedClasses(container);
});

test("is a no-op when interactions is manual", async () => {
  const DateRangeFilter = getWidget("dateRangeFilter")!.Component;
  render(
    <AnalyticsContextProvider interactions="manual">
      <DateRangeFilter props={{ label: "Période" }} ctx={{ mode: "runtime" } as WidgetContext} />
      <TimeRangeProbe />
    </AnalyticsContextProvider>,
  );
  await userEvent.type(screen.getByLabelText("Date de début"), "2026-01-01");
  await userEvent.type(screen.getByLabelText("Date de fin"), "2026-02-01");
  expect(screen.getByText("timeRange:none")).toBeInTheDocument();
});

test("AUD-059 : affiche la plage restaurée du contexte, la conserve si on vide un champ, refuse from > to", async () => {
  const DateRangeFilter = getWidget("dateRangeFilter")!.Component;
  render(
    <AnalyticsContextProvider
      interactions="auto"
      initialState={{
        ...EMPTY_ANALYTICS_CONTEXT,
        timeRange: { from: "2026-01-01", to: "2026-02-01" },
      }}
    >
      <DateRangeFilter props={{ label: "Période" }} ctx={{ mode: "runtime" } as WidgetContext} />
      <TimeRangeProbe />
    </AnalyticsContextProvider>,
  );
  expect(screen.getByLabelText("Date de début")).toHaveValue("2026-01-01");
  expect(screen.getByLabelText("Date de fin")).toHaveValue("2026-02-01");
  await userEvent.clear(screen.getByLabelText("Date de fin"));
  expect(screen.getByText("timeRange:2026-01-01..2026-02-01")).toBeInTheDocument();
  await userEvent.type(screen.getByLabelText("Date de fin"), "2025-12-01");
  expect(screen.getByText("timeRange:2026-01-01..2026-02-01")).toBeInTheDocument();
});

test("UX-14 : une plage prédéfinie applique le contexte en un clic", async () => {
  const DateRangeFilter = getWidget("dateRangeFilter")!.Component;
  render(
    <AnalyticsContextProvider interactions="auto">
      <DateRangeFilter props={{ label: "Période" }} ctx={{ mode: "runtime" } as WidgetContext} />
      <TimeRangeProbe />
    </AnalyticsContextProvider>,
  );
  await userEvent.click(screen.getByRole("button", { name: "Mois en cours" }));
  expect(screen.getByText(/timeRange:\d{4}-\d{2}-01\.\.\d{4}-\d{2}-\d{2}/)).toBeInTheDocument();
});
