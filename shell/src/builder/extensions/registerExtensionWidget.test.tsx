// SPDX-License-Identifier: Apache-2.0
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { beforeEach, expect, test, vi } from "vitest";
import { _resetRegistry, getWidget } from "../registry";
import type { WidgetContext } from "../registry";
import { registerExtensionWidget } from "./registerExtensionWidget";
import { EphemeralSurfaceContext } from "./ephemeralSurface";
import { _resetModuleCache } from "./moduleCache";
import type { ExtensionManifest } from "../../api/types";

const manifest: ExtensionManifest = {
  type: "acme.gauge",
  tag: "test-lazy-ready-widget",
  label: "Jauge (extension)",
  props: [{ name: "initial", type: "number", label: "Valeur initiale", default: 7 }],
  events: ["changed"],
  actions: ["reset"],
  defaultSize: { w: 3, h: 2 },
  moduleUrl: "./__fixtures__/dummyLazyWidget.ts",
  // Mode in-DOM (origine de confiance) : les tests ci-dessous chargent le module dans le DOM.
  isolation: "trusted",
};

beforeEach(() => {
  _resetRegistry();
  _resetModuleCache();
});

test("registers a WidgetDefinition with the manifest's identity and defaults", () => {
  registerExtensionWidget(manifest);
  const def = getWidget("acme.gauge")!;
  expect(def.label).toBe("Jauge (extension)");
  expect(def.defaultProps).toEqual({ initial: 7 });
  expect(def.defaultSize).toEqual({ w: 3, h: 2 });
  expect(def.events).toEqual(["changed"]);
  expect(def.actions).toEqual(["reset"]);
});

test("exposes the manifest's props as the widget's configSchema", () => {
  // Sans configSchema, applyClientOp (copilote SP-20) résout `configSchema
  // ?? []` en allowlist vide et jette silencieusement tout patch de prop
  // visant un widget tiers, pendant que le panneau annonce « Widget
  // modifié ». Le manifeste porte déjà exactement la forme attendue.
  registerExtensionWidget(manifest);
  expect(getWidget("acme.gauge")!.configSchema).toEqual(manifest.props);
});

test("the generated props panel edits props through onChange", async () => {
  registerExtensionWidget(manifest);
  const Panel = getWidget("acme.gauge")!.PropsPanel;
  const onChange = vi.fn();
  // Panel is a plain controlled component: onChange must feed back into
  // props (as the real PropsPanel does) or React's controlled-value reset
  // fights every keystroke (cf. generatedPropsPanel.test.tsx, SP-8a).
  function Wrapper() {
    const [props, setProps] = useState<Record<string, unknown>>({ initial: 7 });
    return (
      <Panel
        props={props}
        dataSources={[]}
        onChange={(p) => {
          setProps(p);
          onChange(p);
        }}
      />
    );
  }
  render(<Wrapper />);
  await userEvent.clear(screen.getByLabelText("Valeur initiale"));
  await userEvent.type(screen.getByLabelText("Valeur initiale"), "9");
  expect(onChange).toHaveBeenLastCalledWith({ initial: 9 });
});

test("the generated Component lazily mounts the custom element", async () => {
  registerExtensionWidget(manifest);
  const Component = getWidget("acme.gauge")!.Component;
  const { container } = render(
    <Component props={{ initial: 9 }} ctx={{ mode: "runtime" } as WidgetContext} />,
  );
  await waitFor(() => expect(container.querySelector("test-lazy-ready-widget")).not.toBeNull());
});

test("D6 : sans isolation (ou inconnue) = sandbox iframe ; trusted = chemin in-DOM", async () => {
  const { isolation: _drop, ...noIsolation } = manifest;
  void _drop;
  for (const [type, extra] of [
    ["acme.absent", {}],
    ["acme.unknown", { isolation: "bogus" }],
  ] as const) {
    registerExtensionWidget({ ...noIsolation, ...extra, type } as ExtensionManifest);
    const Sandboxed = getWidget(type)!.Component;
    const { container, unmount } = render(
      <Sandboxed props={{}} ctx={{ mode: "runtime" } as WidgetContext} />,
    );
    await waitFor(() => expect(container.querySelector("iframe[sandbox]")).not.toBeNull());
    unmount();
  }

  registerExtensionWidget({ ...manifest, type: "acme.trusted", tag: "test-never-defined-x" });
  const Trusted = getWidget("acme.trusted")!.Component;
  const { container } = render(<Trusted props={{}} ctx={{ mode: "runtime" } as WidgetContext} />);
  expect(screen.getByText("Chargement…")).toBeInTheDocument();
  expect(container.querySelector("iframe")).toBeNull();
});

test("ADR 0043 § 3/§ 4 : surface éphémère = sandbox même pour trusted, montage soumis à gate", async () => {
  registerExtensionWidget({ ...manifest, type: "acme.trusted", tag: "test-never-defined-y" });
  const Trusted = getWidget("acme.trusted")!.Component;
  const ctx = { mode: "preview" } as WidgetContext;
  let gated = true;
  const surface = { gate: () => (gated ? <p>à confirmer</p> : null) };
  const { container, rerender } = render(
    <EphemeralSurfaceContext.Provider value={surface}>
      <Trusted props={{}} ctx={ctx} />
    </EphemeralSurfaceContext.Provider>,
  );
  expect(screen.getByText("à confirmer")).toBeInTheDocument();
  expect(container.querySelector("iframe")).toBeNull();
  gated = false;
  rerender(
    <EphemeralSurfaceContext.Provider value={{ ...surface }}>
      <Trusted props={{}} ctx={ctx} />
    </EphemeralSurfaceContext.Provider>,
  );
  await waitFor(() => expect(container.querySelector("iframe[sandbox]")).not.toBeNull());
  expect(screen.queryByText("Chargement…")).toBeNull();
});
