// SPDX-License-Identifier: Apache-2.0
// B07 (spec C0 § 6) : WidgetHost branche sélection, événements et actions du manifeste
// sur le filtrage croisé et le bus existants (aucun canal nouveau).
import { act, render, screen } from "@testing-library/react";
import { useEffect } from "react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { registerWidget, _resetRegistry } from "./registry";
import { WidgetHost } from "./WidgetHost";
import type { WidgetItem } from "../api/types";
import { WidgetManifestsContext } from "./WidgetManifestsContext";
import { ActionBus } from "./ActionBus";
import { ActionBusProvider, useBusAction } from "./ActionBusContext";
import {
  AnalyticsContextProvider,
  useAnalyticsContext,
  useSetCrossFilter,
  type AnalyticsContextState,
} from "./AnalyticsContext";
import type { components } from "../api/generated/core-schema";

type ComponentManifest = components["schemas"]["ComponentManifest"];

vi.mock("../auth/useAuth", () => ({ useAuth: () => ({ username: "u" }) }));

beforeEach(() => _resetRegistry());
afterEach(() => vi.restoreAllMocks());

const item = (id: string, widget: string): WidgetItem => ({
  id,
  widget,
  x: 0,
  y: 0,
  w: 2,
  h: 2,
  props: {},
});

function manifest(
  selection: { emits: boolean; consumes: boolean },
  extra: Partial<{ events: unknown[]; actions: unknown[]; kind: string; domContract: number }> = {},
): ComponentManifest {
  return {
    id: "probe",
    props: { type: "object", properties: {} },
    runtime: { kind: extra.kind ?? "builtin", domContract: extra.domContract },
    capabilities: {
      selection,
      events: extra.events ?? [],
      actions: extra.actions ?? [],
    },
  } as unknown as ComponentManifest;
}

const seeded: AnalyticsContextState = {
  timeRange: null,
  extent: null,
  crossFilter: { ds1: { other: { field: "f", value: "v", originSourceId: "other" } } },
};

let lastCtx: AnalyticsContextState | null = null;
let emit: (() => void) | null = null;

function registerProbe() {
  registerWidget({
    type: "probe",
    label: "Probe",
    defaultProps: {},
    defaultSize: { w: 2, h: 2 },
    PropsPanel: () => <div />,
    Component: () => {
      lastCtx = useAnalyticsContext();
      const set = useSetCrossFilter();
      emit = () => set("ds1", "f", "mine", "w1");
      return <div>probe</div>;
    },
  });
}

let rootCtx: AnalyticsContextState | null = null;
function RootSpy() {
  rootCtx = useAnalyticsContext();
  return null;
}

function renderWith(m: ComponentManifest | undefined, bus?: ActionBus) {
  const host = (
    <AnalyticsContextProvider interactions="auto" initialState={seeded}>
      <RootSpy />
      <WidgetManifestsContext.Provider value={m ? { probe: m } : {}}>
        <WidgetHost item={item("w1", "probe")} mode="runtime" />
      </WidgetManifestsContext.Provider>
    </AnalyticsContextProvider>
  );
  return render(bus ? <ActionBusProvider bus={bus}>{host}</ActionBusProvider> : host);
}

test("selection.emits feeds the existing cross-filter", () => {
  registerProbe();
  renderWith(manifest({ emits: true, consumes: true }));
  act(() => emit!());
  expect(rootCtx!.crossFilter.ds1?.w1?.value).toBe("mine");
});

test("selection.emits false: the widget's selection never reaches the cross-filter", () => {
  registerProbe();
  renderWith(manifest({ emits: false, consumes: true }));
  act(() => emit!());
  expect(rootCtx!.crossFilter.ds1?.w1).toBeUndefined();
});

test("selection.consumes false: the widget does not receive the cross-filter", () => {
  registerProbe();
  renderWith(manifest({ emits: true, consumes: false }));
  expect(screen.getByText("probe")).toBeInTheDocument();
  expect(lastCtx!.crossFilter).toEqual({});
  expect(rootCtx!.crossFilter.ds1).toBeDefined();
});

test("selection.consumes true: the widget receives the cross-filter", () => {
  registerProbe();
  renderWith(manifest({ emits: true, consumes: true }));
  expect(lastCtx!.crossFilter.ds1?.other?.value).toBe("v");
});

test("a widget without manifest keeps today's cross-filter behaviour", () => {
  registerProbe();
  renderWith(undefined);
  expect(lastCtx!.crossFilter.ds1?.other?.value).toBe("v");
  act(() => emit!());
  expect(rootCtx!.crossFilter.ds1?.w1?.value).toBe("mine");
});

function registerActor() {
  registerWidget({
    type: "probe",
    label: "Probe",
    defaultProps: {},
    defaultSize: { w: 2, h: 2 },
    PropsPanel: () => <div />,
    Component: ({ ctx }) => {
      useBusAction(ctx.bus, ctx.widgetId, "go", (p) => received.push(p));
      return <div>actor</div>;
    },
  });
}
let received: unknown[] = [];

test("WidgetHost declares the manifest's actions on the bus: an undeclared action is refused", () => {
  vi.spyOn(console, "warn").mockImplementation(() => {});
  received = [];
  registerActor();
  const bus = new ActionBus();
  bus.configure([{ id: "m", from: "src", event: "e", to: "w1", action: "go" }]);
  renderWith(manifest({ emits: false, consumes: false }, { actions: [{ name: "other" }] }), bus);
  bus.emit("src", "e", { a: 1 });
  expect(received).toEqual([]);
});

test("WidgetHost declares the manifest's actions on the bus: a declared action is delivered", () => {
  received = [];
  registerActor();
  const bus = new ActionBus();
  bus.configure([{ id: "m", from: "src", event: "e", to: "w1", action: "go" }]);
  renderWith(manifest({ emits: false, consumes: false }, { actions: [{ name: "go" }] }), bus);
  bus.emit("src", "e", { a: 1 });
  expect(received).toEqual([{ a: 1 }]);
});

test("an extension's adapted manifest is not served a typed payload", () => {
  received = [];
  registerActor();
  const bus = new ActionBus();
  bus.configure([{ id: "m", from: "src", event: "e", to: "w1", action: "go" }]);
  const typed = {
    type: "object",
    properties: { id: { type: "integer" } },
    required: ["id"],
    additionalProperties: false,
  };
  renderWith(
    manifest(
      { emits: false, consumes: false },
      { kind: "webComponent", actions: [{ name: "go", payload: typed }] },
    ),
    bus,
  );
  bus.emit("src", "e", { a: "not typed" });
  expect(received).toEqual([{ a: "not typed" }]);
});

test("P08 : une extension au contrat DOM v2 est servie son payload typé", () => {
  received = [];
  registerActor();
  const bus = new ActionBus();
  bus.configure([{ id: "m", from: "src", event: "e", to: "w1", action: "go" }]);
  const typed = {
    type: "object",
    properties: { id: { type: "integer" } },
    required: ["id"],
    additionalProperties: false,
  };
  renderWith(
    manifest(
      { emits: false, consumes: false },
      { kind: "webComponent", domContract: 2, actions: [{ name: "go", payload: typed }] },
    ),
    bus,
  );
  bus.emit("src", "e", { a: "not typed" });
  bus.emit("src", "e", { id: 7 });
  expect(received).toEqual([{ id: 7 }]);
});

test("manifests arriving after the first render do not remount the widget", () => {
  let mounts = 0;
  registerWidget({
    type: "probe",
    label: "Probe",
    defaultProps: {},
    defaultSize: { w: 2, h: 2 },
    PropsPanel: () => <div />,
    Component: () => {
      useEffect(() => {
        mounts += 1;
      }, []);
      return <div>probe</div>;
    },
  });
  const tree = (m: ComponentManifest | undefined) => (
    <AnalyticsContextProvider interactions="auto" initialState={seeded}>
      <WidgetManifestsContext.Provider value={m ? { probe: m } : {}}>
        <WidgetHost item={item("w1", "probe")} mode="runtime" />
      </WidgetManifestsContext.Provider>
    </AnalyticsContextProvider>
  );
  const { rerender } = render(tree(undefined));
  rerender(tree(manifest({ emits: true, consumes: true })));
  rerender(tree(manifest({ emits: false, consumes: false })));
  expect(mounts).toBe(1);
});
