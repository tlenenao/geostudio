// SPDX-License-Identifier: Apache-2.0
import "./expr"; // inscrit le moteur CEL (exprEvaluator)
import { render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { registerWidget, _resetRegistry } from "./registry";
import { WidgetHost } from "./WidgetHost";
import type { WidgetItem } from "../api/types";
import type { AuthState } from "../auth/useAuth";
import { expectTokenizedClasses } from "../ui/kit/testUtils";
import { WidgetManifestsContext } from "./WidgetManifestsContext";
import type { components } from "../api/generated/core-schema";

type ComponentManifest = components["schemas"]["ComponentManifest"];

const authState: AuthState = {
  isLoading: false,
  isAuthenticated: true,
  username: "tanguy",
  error: null,
  getAccessToken: () => "t",
  signIn: vi.fn(),
  signOut: vi.fn(),
};
vi.mock("../auth/useAuth", () => ({ useAuth: () => authState }));

beforeEach(() => _resetRegistry());
afterEach(() => vi.restoreAllMocks());

const item = (widget: string, props = {}): WidgetItem => ({
  id: "x",
  widget,
  x: 0,
  y: 0,
  w: 2,
  h: 2,
  props,
});

test("renders the registered widget", () => {
  registerWidget({
    type: "ok",
    label: "Ok",
    defaultProps: {},
    defaultSize: { w: 2, h: 2 },
    PropsPanel: () => <div />,
    Component: ({ props }) => <div>ok-{String(props.n)}</div>,
  });
  render(<WidgetHost item={item("ok", { n: 7 })} mode="runtime" />);
  expect(screen.getByText("ok-7")).toBeInTheDocument();
});

test("shows a fallback for an unknown widget type", () => {
  const { container } = render(<WidgetHost item={item("nope")} mode="runtime" />);
  expect(screen.getByText(/widget inconnu/i)).toBeInTheDocument();
  // SP-B12c : pas de couleur Tailwind de palette codée en dur — un token
  // --gs-* à la place.
  expectTokenizedClasses(container);
});

test("isolates a widget that throws during render", () => {
  vi.spyOn(console, "error").mockImplementation(() => {});
  registerWidget({
    type: "boom",
    label: "Boom",
    defaultProps: {},
    defaultSize: { w: 2, h: 2 },
    PropsPanel: () => <div />,
    Component: () => {
      throw new Error("boom");
    },
  });
  const { container } = render(<WidgetHost item={item("boom")} mode="runtime" />);
  expect(screen.getByText(/erreur du widget/i)).toBeInTheDocument();
  // SP-B12c : pas de couleur Tailwind de palette codée en dur — un token
  // --gs-* à la place.
  expectTokenizedClasses(container);
});

test("hides a widget in runtime mode when visibleWhen evaluates to false", () => {
  registerWidget({
    type: "ok",
    label: "Ok",
    defaultProps: {},
    defaultSize: { w: 2, h: 2 },
    PropsPanel: () => <div />,
    Component: () => <div>visible-content</div>,
  });
  render(<WidgetHost item={{ ...item("ok"), visibleWhen: "1 == 2" }} mode="runtime" />);
  expect(screen.queryByText("visible-content")).not.toBeInTheDocument();
});

test("shows a widget in runtime mode when visibleWhen evaluates to true", () => {
  registerWidget({
    type: "ok",
    label: "Ok",
    defaultProps: {},
    defaultSize: { w: 2, h: 2 },
    PropsPanel: () => <div />,
    Component: () => <div>visible-content</div>,
  });
  render(<WidgetHost item={{ ...item("ok"), visibleWhen: "1 == 1" }} mode="runtime" />);
  expect(screen.getByText("visible-content")).toBeInTheDocument();
});

test("always shows a widget in edit mode regardless of visibleWhen", () => {
  registerWidget({
    type: "ok",
    label: "Ok",
    defaultProps: {},
    defaultSize: { w: 2, h: 2 },
    PropsPanel: () => <div />,
    Component: () => <div>visible-content</div>,
  });
  render(<WidgetHost item={{ ...item("ok"), visibleWhen: "1 == 2" }} mode="edit" />);
  expect(screen.getByText("visible-content")).toBeInTheDocument();
});

test("shows a widget when visibleWhen is absent", () => {
  registerWidget({
    type: "ok",
    label: "Ok",
    defaultProps: {},
    defaultSize: { w: 2, h: 2 },
    PropsPanel: () => <div />,
    Component: () => <div>visible-content</div>,
  });
  render(<WidgetHost item={item("ok")} mode="runtime" />);
  expect(screen.getByText("visible-content")).toBeInTheDocument();
});

test("resolves an { $expr } prop value before passing it to the widget", () => {
  registerWidget({
    type: "probe",
    label: "Probe",
    defaultProps: {},
    defaultSize: { w: 2, h: 2 },
    PropsPanel: () => <div />,
    Component: ({ props }) => <div>value:{String(props.label)}</div>,
  });
  render(<WidgetHost item={item("probe", { label: { $expr: "1 + 1" } })} mode="runtime" />);
  expect(screen.getByText("value:2")).toBeInTheDocument();
});

test("leaves a plain (non-$expr) prop value unchanged", () => {
  registerWidget({
    type: "probe",
    label: "Probe",
    defaultProps: {},
    defaultSize: { w: 2, h: 2 },
    PropsPanel: () => <div />,
    Component: ({ props }) => <div>value:{String(props.label)}</div>,
  });
  render(<WidgetHost item={item("probe", { label: "static" })} mode="runtime" />);
  expect(screen.getByText("value:static")).toBeInTheDocument();
});

test("resolves { $expr } props in edit mode too, unlike visibleWhen", () => {
  registerWidget({
    type: "probe",
    label: "Probe",
    defaultProps: {},
    defaultSize: { w: 2, h: 2 },
    PropsPanel: () => <div />,
    Component: ({ props }) => <div>value:{String(props.label)}</div>,
  });
  render(<WidgetHost item={item("probe", { label: { $expr: "1 + 1" } })} mode="edit" />);
  expect(screen.getByText("value:2")).toBeInTheDocument();
});

test("threads the breakpoint prop into the widget context", () => {
  registerWidget({
    type: "probe",
    label: "Probe",
    defaultProps: {},
    defaultSize: { w: 2, h: 2 },
    PropsPanel: () => <div />,
    Component: ({ ctx }) => <div>bp:{ctx.breakpoint ?? "none"}</div>,
  });
  render(<WidgetHost item={item("probe")} mode="runtime" breakpoint="md" />);
  expect(screen.getByText("bp:md")).toBeInTheDocument();
});

test("omits the breakpoint from the widget context when not provided", () => {
  registerWidget({
    type: "probe",
    label: "Probe",
    defaultProps: {},
    defaultSize: { w: 2, h: 2 },
    PropsPanel: () => <div />,
    Component: ({ ctx }) => <div>bp:{ctx.breakpoint ?? "none"}</div>,
  });
  render(<WidgetHost item={item("probe")} mode="runtime" />);
  expect(screen.getByText("bp:none")).toBeInTheDocument();
});

test("passes theme through to the widget's Component via ctx", () => {
  const receivedThemes: (unknown | undefined)[] = [];
  registerWidget({
    type: "theme-ctx-probe",
    label: "Probe",
    defaultProps: {},
    defaultSize: { w: 1, h: 1 },
    PropsPanel: () => null,
    Component: ({ ctx }) => {
      receivedThemes.push(ctx.theme);
      return null;
    },
  });
  render(
    <WidgetHost
      item={{ id: "1", widget: "theme-ctx-probe", x: 0, y: 0, w: 1, h: 1, props: {} }}
      mode="runtime"
      theme={{ colors: { primary: "#2563eb" } }}
    />,
  );
  expect(receivedThemes).toEqual([{ colors: { primary: "#2563eb" } }]);
});

// B06 (spec C0 § 6) : une prop `x-bindable: false` du manifeste n'est jamais évaluée.
function manifestWith(properties: Record<string, unknown>): ComponentManifest {
  return { id: "probe", props: { type: "object", properties } } as unknown as ComponentManifest;
}

function registerProbe() {
  registerWidget({
    type: "probe",
    label: "Probe",
    defaultProps: {},
    defaultSize: { w: 2, h: 2 },
    PropsPanel: () => <div />,
    Component: ({ props }) => (
      <div>
        mapItemId:{JSON.stringify(props.mapItemId)} label:{String(props.label)}
      </div>
    ),
  });
}

test("passes an x-bindable:false prop raw, without evaluating its $expr", () => {
  registerProbe();
  render(
    <WidgetManifestsContext.Provider
      value={{ probe: manifestWith({ mapItemId: { "x-bindable": false }, label: {} }) }}
    >
      <WidgetHost
        item={item("probe", { mapItemId: { $expr: "1 + 1" }, label: { $expr: "1 + 1" } })}
        mode="runtime"
      />
    </WidgetManifestsContext.Provider>,
  );
  expect(screen.getByText('mapItemId:{"$expr":"1 + 1"} label:2')).toBeInTheDocument();
});

test("still evaluates $expr props when the widget has no manifest", () => {
  registerProbe();
  render(<WidgetHost item={item("probe", { mapItemId: { $expr: "1 + 1" } })} mode="runtime" />);
  expect(screen.getByText(/mapItemId:2/)).toBeInTheDocument();
});
