// SPDX-License-Identifier: Apache-2.0
import { act, render, screen } from "@testing-library/react";
import { useState } from "react";
import { expect, test, vi } from "vitest";
import type { ExtensionManifest, Variable } from "../../api/types";
import type { WidgetContext } from "../registry";
import {
  makeSandboxHost,
  MOUNT_TIMEOUT_MS,
  FRAME_WRITES_MAX_PER_SECOND,
  toFrameState,
} from "./SandboxHost";

// Sources déclarées par l'app (clés de l'état des sources) et définitions de variables typées.
vi.mock("../DataContext", () => ({ useDataStates: () => ({ ds: {} }) }));
const DEFS: Variable[] = [
  { id: "v1", name: "n", type: "number", initialValue: 1 },
  { id: "v2", name: "free", initialValue: null },
];
vi.mock("../VariablesContext", () => ({ useVariableDefs: () => DEFS }));
// P08 : filtrage croisé (portée de sélection déjà appliquée par WidgetHost).
const analytics = vi.hoisted(() => ({
  crossFilter: { ds: { w0: { field: "kind", value: "a", originSourceId: "w0" } } },
  setCrossFilter: vi.fn(),
  clearCrossFilter: vi.fn(),
}));
vi.mock("../AnalyticsContext", async (importActual) => ({
  ...(await importActual<typeof import("../AnalyticsContext")>()),
  useAnalyticsContext: () => ({
    timeRange: null,
    extent: null,
    crossFilter: analytics.crossFilter,
  }),
  useSetCrossFilter: () => analytics.setCrossFilter,
  useClearCrossFilter: () => analytics.clearCrossFilter,
}));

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

function setup(ctx: Partial<WidgetContext> = {}, manifest: ExtensionManifest = MANIFEST) {
  const Host = makeSandboxHost(manifest);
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

test("un état inchangé n'est pas renvoyé à la frame", () => {
  const { win, fromFrame, view, ctx, Host } = setup();
  const post = vi.spyOn(win, "postMessage");
  fromFrame({ gs: 1, type: "hello" });
  view.rerender(<Host props={{ initial: 3 }} ctx={{ ...ctx }} />);
  view.rerender(<Host props={{ initial: 3 }} ctx={{ ...ctx }} />);
  expect(post).toHaveBeenCalledTimes(1);
});

test("setVariable à valeur égale est ignoré, et le débit est plafonné", () => {
  const setVariable = vi.fn();
  const { fromFrame } = setup({ setVariable });
  fromFrame({ gs: 1, type: "setVariable", name: "n", value: 1 }); // déjà 1
  expect(setVariable).not.toHaveBeenCalled();
  for (let i = 2; i < 40; i++) fromFrame({ gs: 1, type: "setVariable", name: "n", value: i });
  expect(setVariable).toHaveBeenCalledTimes(FRAME_WRITES_MAX_PER_SECOND);
});

test("un module qui renvoie sa variable à chaque state ne provoque pas de boucle", () => {
  const writes: unknown[] = [];
  const Host = makeSandboxHost(MANIFEST);
  function Parent() {
    const [n, setN] = useState(1);
    const ctx: WidgetContext = {
      mode: "runtime",
      variables: { n, free: null },
      setVariable: (_name: string, v: unknown) => {
        writes.push(v);
        setN(v as number);
      },
    };
    return <Host props={{}} ctx={ctx} />;
  }
  render(<Parent />);
  const win = (screen.getByTitle("Jauge") as HTMLIFrameElement).contentWindow!;
  const post = vi.spyOn(win, "postMessage");
  const fromFrame = (data: unknown) =>
    window.dispatchEvent(new MessageEvent("message", { data, source: win }));
  fromFrame({ gs: 1, type: "hello" });
  // Le module renvoie la variable qu'il vient de recevoir, à chaque message reçu.
  for (let i = 0; i < 50; i++) {
    void act(() => fromFrame({ gs: 1, type: "setVariable", name: "n", value: 7 }));
  }
  expect(writes).toEqual([7]);
  expect(post.mock.calls.length).toBeLessThanOrEqual(2); // init + un state
});

test("la garde de montage est armée dès le montage de l'iframe, sans hello", () => {
  vi.useFakeTimers();
  try {
    setup();
    void act(() => vi.advanceTimersByTime(MOUNT_TIMEOUT_MS + 1));
    expect(screen.getByText("Extension indisponible")).toBeInTheDocument();
  } finally {
    vi.useRealTimers();
  }
});

test("deux instances : chacune ignore les messages de l'autre iframe", () => {
  const a = vi.fn();
  const b = vi.fn();
  const Host = makeSandboxHost(MANIFEST);
  render(
    <>
      <Host props={{}} ctx={{ mode: "runtime", variables: { n: 1 }, setVariable: a }} />
      <Host props={{}} ctx={{ mode: "runtime", variables: { n: 1 }, setVariable: b }} />
    </>,
  );
  const [fa, fb] = screen.getAllByTitle("Jauge") as HTMLIFrameElement[];
  window.dispatchEvent(
    new MessageEvent("message", {
      data: { gs: 1, type: "setVariable", name: "n", value: 5 },
      source: fa.contentWindow,
    }),
  );
  expect(a).toHaveBeenCalledOnce();
  expect(b).not.toHaveBeenCalled();
  expect(fb).toBeDefined();
});

test("l'écouteur est retiré au démontage", () => {
  const setVariable = vi.fn();
  const { win, view, fromFrame } = setup({ setVariable });
  view.unmount();
  fromFrame({ gs: 1, type: "setVariable", name: "n", value: 5 }, win);
  expect(setVariable).not.toHaveBeenCalled();
});

test("aucune URL du cœur ni resolvedSource ne part vers la frame", () => {
  const state = toFrameState(
    {},
    {
      mode: "runtime",
      data: {
        loading: false,
        error: false,
        records: [{ a: 1 }],
        total: 1,
        url: "https://core.test/v1/collections/x/items",
        resolvedSource: { id: "s", type: "features" },
        pkColumn: "id",
        collectionId: "c",
      } as never,
    },
  );
  expect(state.data).toEqual({ loading: false, error: false, records: [{ a: 1 }], total: 1 });
  expect(JSON.stringify(state)).not.toMatch(/core\.test|resolvedSource/);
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
    cssVars: {},
    mode: "runtime",
  });
});

test("les variables --gs-* résolues partent dans init, puis à chaud quand le look change", async () => {
  const root = document.documentElement;
  root.style.setProperty("--gs-accent", "#0b6e77");
  root.style.setProperty("--secret", "x"); // hors liste blanche
  const { win, fromFrame } = setup();
  const post = vi.spyOn(win, "postMessage");
  fromFrame({ gs: 1, type: "hello" });
  const init = post.mock.calls[0][0] as { state: { cssVars: Record<string, string> } };
  expect(init.state.cssVars).toEqual({ "--gs-accent": "#0b6e77" });
  await act(async () => {
    root.style.setProperty("--gs-accent", "#4fb3bc");
    root.setAttribute("data-look", "sombre");
    await Promise.resolve();
  });
  const last = post.mock.calls.at(-1)![0] as { type: string; state: { cssVars: object } };
  expect(last.type).toBe("state");
  expect(last.state.cssVars).toEqual({ "--gs-accent": "#4fb3bc" });
  root.removeAttribute("style");
  root.removeAttribute("data-look");
});

test("le look propre à la toile de l'app part aussi à chaud (data-look sur la toile)", async () => {
  const Host = makeSandboxHost(MANIFEST);
  const canvas = document.createElement("div");
  canvas.setAttribute("data-gs-app-canvas", "");
  document.body.append(canvas);
  render(<Host props={{}} ctx={{ mode: "runtime" }} />, { container: canvas });
  const win = (screen.getByTitle("Jauge") as HTMLIFrameElement).contentWindow!;
  const post = vi.spyOn(win, "postMessage");
  window.dispatchEvent(
    new MessageEvent("message", { data: { gs: 1, type: "hello" }, source: win }),
  );
  await act(async () => {
    canvas.style.setProperty("--gs-accent", "#4fb3bc");
    canvas.setAttribute("data-look", "terroir");
    await Promise.resolve();
  });
  const last = post.mock.calls.at(-1)![0] as { type: string; state: { cssVars: object } };
  expect(last.type).toBe("state");
  expect(last.state.cssVars).toEqual({ "--gs-accent": "#4fb3bc" });
  canvas.remove();
});

test("setFilter à requête égale est ignoré, et le débit est plafonné (suivi revue t14)", () => {
  const setFilter = vi.fn();
  const { fromFrame } = setup({ setFilter });
  fromFrame({ gs: 1, type: "setFilter", sourceId: "ds", query: { a: 1 } });
  fromFrame({ gs: 1, type: "setFilter", sourceId: "ds", query: { a: 1 } }); // identique
  expect(setFilter).toHaveBeenCalledTimes(1);
  for (let i = 2; i < 40; i++)
    fromFrame({ gs: 1, type: "setFilter", sourceId: "ds", query: { a: i } });
  expect(setFilter).toHaveBeenCalledTimes(FRAME_WRITES_MAX_PER_SECOND);
});

test("le débit des événements vers le bus est plafonné par instance (suivi revue t14)", () => {
  const bus = { emit: vi.fn(), register: vi.fn(() => () => {}) };
  const { fromFrame } = setup({ bus: bus as never, widgetId: "w1" });
  for (let i = 0; i < 40; i++) fromFrame({ gs: 1, type: "event", name: "changed", detail: { i } });
  expect(bus.emit).toHaveBeenCalledTimes(FRAME_WRITES_MAX_PER_SECOND);
});

// P08 : protocole v2 (contrat DOM v2) pour une extension `sdkVersion: 2`.
const V2: ExtensionManifest = { ...MANIFEST, sdkVersion: 2 };

test("v1 gelé : ni enveloppe 2 ni filtrage croisé dans l'init", () => {
  const { win, fromFrame } = setup();
  const post = vi.spyOn(win, "postMessage");
  fromFrame({ gs: 1, type: "hello" });
  const msg = post.mock.calls[0][0] as { gs: number; state: Record<string, unknown> };
  expect(msg.gs).toBe(1);
  expect(msg.state).not.toHaveProperty("crossFilter");
});

test("v2 : init en enveloppe 2 avec le filtrage croisé, actions en enveloppe 2", () => {
  const handlers: Record<string, (p?: unknown) => void> = {};
  const bus = {
    emit: vi.fn(),
    register: vi.fn((_id: string, name: string, h: (p?: unknown) => void) => {
      handlers[name] = h;
      return () => {};
    }),
  };
  const { win, fromFrame } = setup({ bus: bus as never, widgetId: "w1" }, V2);
  const post = vi.spyOn(win, "postMessage");
  fromFrame({ gs: 1, type: "hello" });
  expect(post.mock.calls[0][0]).toMatchObject({
    gs: 2,
    type: "init",
    state: { crossFilter: analytics.crossFilter },
  });
  handlers.reset({ to: 0 });
  expect(post.mock.calls.at(-1)![0]).toEqual({
    gs: 2,
    type: "action",
    name: "reset",
    payload: { to: 0 },
  });
});

test("v2 : la sélection de la frame atteint le filtrage croisé, origine = le widget", () => {
  analytics.setCrossFilter.mockClear();
  analytics.clearCrossFilter.mockClear();
  const { fromFrame } = setup({ widgetId: "w1" }, V2);
  fromFrame({ gs: 2, type: "setSelection", datasetId: "ds", field: "kind", value: "b" });
  fromFrame({ gs: 2, type: "clearSelection", datasetId: "ds" });
  // Enveloppe 1 après négociation v2 : ignorée.
  fromFrame({ gs: 1, type: "setSelection", datasetId: "ds", field: "kind", value: "c" });
  expect(analytics.setCrossFilter).toHaveBeenCalledTimes(1);
  expect(analytics.setCrossFilter).toHaveBeenCalledWith("ds", "kind", "b", "w1");
  expect(analytics.clearCrossFilter).toHaveBeenCalledWith("ds", "w1");
});

test("v2 : sélection inerte en édition, et refusée à une extension v1", () => {
  analytics.setCrossFilter.mockClear();
  const edit = setup({ widgetId: "w1", mode: "edit" }, V2);
  edit.fromFrame({ gs: 2, type: "setSelection", datasetId: "ds", field: "kind", value: "b" });
  edit.view.unmount();
  const v1 = setup({ widgetId: "w1" });
  v1.fromFrame({ gs: 2, type: "setSelection", datasetId: "ds", field: "kind", value: "b" });
  v1.fromFrame({ gs: 1, type: "setSelection", datasetId: "ds", field: "kind", value: "b" });
  expect(analytics.setCrossFilter).not.toHaveBeenCalled();
});

test("v2 : le débit de la sélection est plafonné par instance", () => {
  analytics.setCrossFilter.mockClear();
  const { fromFrame } = setup({ widgetId: "w1" }, V2);
  for (let i = 0; i < FRAME_WRITES_MAX_PER_SECOND + 5; i++) {
    fromFrame({ gs: 2, type: "setSelection", datasetId: "ds", field: "kind", value: `v${i}` });
  }
  expect(analytics.setCrossFilter).toHaveBeenCalledTimes(FRAME_WRITES_MAX_PER_SECOND);
});
