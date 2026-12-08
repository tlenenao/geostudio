// SPDX-License-Identifier: Apache-2.0
import { act, render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import type { ExtensionManifest, Variable } from "../../api/types";
import type { WidgetContext } from "../registry";
import { makeSandboxHost, MOUNT_TIMEOUT_MS, toFrameState } from "./SandboxHost";

// Sources déclarées par l'app (clés de l'état des sources) et définitions de variables typées.
vi.mock("../DataContext", () => ({ useDataStates: () => ({ ds: {} }) }));
const DEFS: Variable[] = [
  { id: "v1", name: "n", type: "number", initialValue: 1 },
  { id: "v2", name: "free", initialValue: null },
];
vi.mock("../VariablesContext", () => ({ useVariableDefs: () => DEFS }));

const MANIFEST: ExtensionManifest = {
  type: "acme.gauge",
  tag: "gauge-extension-widget",
  label: "Jauge",
  moduleUrl: "https://ext.example.org/g.js",
  props: [],
  events: ["changed"],
  actions: ["reset"],
  defaultSize: { w: 2, h: 2 },
  integrity: "sha384-AAAA",
  isolation: "sandbox",
};

function setup(ctx: Partial<WidgetContext> = {}) {
  const Host = makeSandboxHost(MANIFEST);
  const full: WidgetContext = { mode: "runtime", variables: { n: 1, free: null }, ...ctx };
  const view = render(<Host props={{ initial: 3 }} ctx={full} />);
  const frame = screen.getByTitle("Jauge") as HTMLIFrameElement;
  const win = frame.contentWindow!;
  const fromFrame = (data: unknown, source: Window | null = win) =>
    window.dispatchEvent(new MessageEvent("message", { data, source }));
  return { frame, win, fromFrame, ctx: full, view, Host };
}

test("l'iframe est isolée : allow-scripts seul, origine opaque, sans référent (D6)", () => {
  const { frame } = setup();
  expect(frame.getAttribute("sandbox")).toBe("allow-scripts");
  expect(frame.getAttribute("src")).toMatch(/sandbox\/frame\.html$/);
  expect(frame.getAttribute("referrerpolicy")).toBe("no-referrer");
});

test("init n'est envoyé qu'après le salut du pont, sans aucun jeton ni fonction", () => {
  const { win, fromFrame } = setup({ navigate: () => {} });
  const post = vi.spyOn(win, "postMessage");
  fromFrame({ gs: 1, type: "hello" });
  expect(post).toHaveBeenCalledTimes(1);
  const [msg, target] = post.mock.calls[0];
  expect(target).toBe("*");
  expect(msg).toMatchObject({ gs: 1, type: "init", state: { props: { initial: 3 } } });
  expect(JSON.stringify(msg)).not.toMatch(/token|Bearer/i);
});

test("après init, un changement de contexte envoie un message state", () => {
  const { win, fromFrame, view, ctx, Host } = setup();
  const post = vi.spyOn(win, "postMessage");
  fromFrame({ gs: 1, type: "hello" });
  view.rerender(<Host props={{ initial: 4 }} ctx={ctx} />);
  expect(post).toHaveBeenCalledTimes(2);
  expect(post.mock.calls[1][0]).toMatchObject({
    gs: 1,
    type: "state",
    state: { props: { initial: 4 } },
  });
});

test("les écritures de la sandbox suivent les règles du contrat v1", () => {
  const setVariable = vi.fn();
  const setFilter = vi.fn();
  const { fromFrame } = setup({ setVariable, setFilter });
  fromFrame({ gs: 1, type: "setVariable", name: "n", value: 5 });
  fromFrame({ gs: 1, type: "setVariable", name: "inconnue", value: 5 });
  fromFrame({ gs: 1, type: "setFilter", sourceId: "ds", query: { a: 1 } });
  expect(setVariable).toHaveBeenCalledExactlyOnceWith("n", 5);
  expect(setFilter).toHaveBeenCalledWith("ds", { a: 1 });
});

test("variable de type incompatible, source ou page non déclarée : ignorés", () => {
  const setVariable = vi.fn();
  const setFilter = vi.fn();
  const navigate = vi.fn();
  const { fromFrame } = setup({
    setVariable,
    setFilter,
    navigate,
    pages: [{ id: "p1" } as never],
  });
  fromFrame({ gs: 1, type: "setVariable", name: "n", value: "cinq" });
  fromFrame({ gs: 1, type: "setVariable", name: "free", value: { any: true } });
  fromFrame({ gs: 1, type: "setFilter", sourceId: "autre", query: {} });
  fromFrame({ gs: 1, type: "navigate", pageId: "p2" });
  fromFrame({ gs: 1, type: "navigate", pageId: "p1" });
  fromFrame({ gs: 1, type: "unknown" });
  fromFrame({ gs: 2, type: "navigate", pageId: "p1" });
  expect(setVariable).toHaveBeenCalledExactlyOnceWith("free", { any: true });
  expect(setFilter).not.toHaveBeenCalled();
  expect(navigate).toHaveBeenCalledExactlyOnceWith("p1");
});

test("inerte en édition, et sourd à toute autre fenêtre que son iframe", () => {
  const setVariable = vi.fn();
  const { fromFrame } = setup({ mode: "edit", setVariable });
  fromFrame({ gs: 1, type: "setVariable", name: "n", value: 5 });
  fromFrame({ gs: 1, type: "setVariable", name: "n", value: 5 }, window);
  expect(setVariable).not.toHaveBeenCalled();
});

test("ignore une fenêtre étrangère même en runtime (seule source = son iframe)", () => {
  const setVariable = vi.fn();
  const { fromFrame } = setup({ setVariable });
  fromFrame({ gs: 1, type: "setVariable", name: "n", value: 5 }, window);
  fromFrame({ gs: 1, type: "setVariable", name: "n", value: 5 }, null);
  expect(setVariable).not.toHaveBeenCalled();
});

test("les événements déclarés remontent sur le bus, les actions descendent vers la frame", () => {
  const handlers: Record<string, (p?: unknown) => void> = {};
  const bus = {
    emit: vi.fn(),
    register: vi.fn((_id: string, name: string, h: (p?: unknown) => void) => {
      handlers[name] = h;
      return () => {};
    }),
  };
  const { win, fromFrame } = setup({ bus: bus as never, widgetId: "w1" });
  fromFrame({ gs: 1, type: "event", name: "changed", detail: { v: 1 } });
  fromFrame({ gs: 1, type: "event", name: "undeclared", detail: {} });
  expect(bus.emit).toHaveBeenCalledExactlyOnceWith("w1", "changed", { v: 1 });
  const post = vi.spyOn(win, "postMessage");
  handlers.reset({ x: 2 });
  expect(post).toHaveBeenCalledWith(
    { gs: 1, type: "action", name: "reset", payload: { x: 2 } },
    "*",
  );
});

test("un échec de chargement affiche le repli", async () => {
  const { fromFrame } = setup();
  fromFrame({ gs: 1, type: "error", message: "integrity" });
  expect(await screen.findByText("Extension indisponible")).toBeVisible();
});

test("sans « mounted » dans le délai de garde, le repli s'affiche ; « mounted » l'annule", () => {
  vi.useFakeTimers();
  try {
    const first = setup();
    first.fromFrame({ gs: 1, type: "hello" });
    first.fromFrame({ gs: 1, type: "mounted" });
    void act(() => vi.advanceTimersByTime(MOUNT_TIMEOUT_MS + 1));
    expect(screen.queryByText("Extension indisponible")).toBeNull();
    first.view.unmount();

    const second = setup();
    second.fromFrame({ gs: 1, type: "hello" });
    void act(() => vi.advanceTimersByTime(MOUNT_TIMEOUT_MS + 1));
    expect(screen.getByText("Extension indisponible")).toBeInTheDocument();
  } finally {
    vi.useRealTimers();
  }
});

test("l'état envoyé est du JSON pur", () => {
  const state = toFrameState(
    { a: 1 },
    {
      mode: "runtime",
      data: { loading: false, refetch: () => {} } as never,
      navigate: () => {},
    },
  );
  expect(state).toEqual({
    props: { a: 1 },
    data: { loading: false },
    variables: {},
    mode: "runtime",
  });
});
