// SPDX-License-Identifier: Apache-2.0
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { parseFrameMessage, sandboxCsp, SANDBOX_CSS_VARS, type FrameManifest } from "./protocol";

// Le pont tourne dans l'iframe ; sous jsdom, window.parent === window : on rejoue ses entrées par
// des MessageEvent dont la source est `window`, et on lit ses sorties sur window.postMessage.
const BRIDGE = readFileSync(resolve(process.cwd(), "public/sandbox/bridge.js"), "utf-8");
const MANIFEST: FrameManifest = {
  moduleUrl: "https://ext.example.org/w.js",
  integrity: "sha384-AAAA",
  tag: "probe-bridge-widget",
  events: ["changed"],
  actions: ["reset"],
  connectHosts: [],
  imgHosts: ["https://img.example.org"],
};
const STATE = {
  props: { initial: 3 },
  variables: { n: 1 },
  mode: "runtime" as const,
  user: { name: "u" },
};

let posted: unknown[];
let stopBridges = new AbortController();
// Sous jsdom l'origine est http://localhost ; l'iframe sandbox réelle a une origine opaque.
function runBridge(origin = "null") {
  vi.spyOn(window, "origin", "get").mockReturnValue(origin);
  // Le pont ne se retire jamais (il vit autant que l'iframe) : ses écouteurs sont coupés après
  // chaque test, sinon les ponts précédents répondraient aussi aux suivants.
  const add = window.addEventListener.bind(window);
  const spy = vi
    .spyOn(window, "addEventListener")
    .mockImplementation((type: string, fn: EventListenerOrEventListenerObject) =>
      add(type, fn, { signal: stopBridges.signal }),
    );
  new Function(BRIDGE)();
  spy.mockRestore();
}
beforeEach(() => {
  posted = [];
  vi.spyOn(window, "postMessage").mockImplementation((m: unknown) => void posted.push(m));
  document.head.innerHTML = "";
  document.body.innerHTML = "";
  document.documentElement.removeAttribute("style");
  runBridge();
});
afterEach(() => {
  stopBridges.abort();
  stopBridges = new AbortController();
  vi.restoreAllMocks();
});

function fromParent(data: unknown) {
  window.dispatchEvent(new MessageEvent("message", { data, source: window }));
}

// Un tag jamais défini : un élément personnalisé enregistré l'est pour tout le fichier.
test("le pont salue le parent puis pose la CSP avant de charger le module (D6)", () => {
  expect(posted).toContainEqual({ gs: 1, type: "hello" });
  const neverDefined = { ...MANIFEST, tag: "never-defined-widget" };
  fromParent({ gs: 1, type: "init", manifest: neverDefined, state: STATE });
  const meta = document.head.querySelector('meta[http-equiv="Content-Security-Policy"]');
  expect(meta?.getAttribute("content")).toBe(sandboxCsp(neverDefined));
  const script = document.head.querySelector("script[type=module]") as HTMLScriptElement;
  expect(script.src).toBe(MANIFEST.moduleUrl);
  expect(script.integrity).toBe("sha384-AAAA");
  expect(document.head.firstElementChild).toBe(meta);
});

test("le pont sert le contrat DOM v1 à l'élément et relaie ses sorties", async () => {
  fromParent({ gs: 1, type: "init", manifest: MANIFEST, state: STATE });
  const ready = vi.fn();
  customElements.define(
    "probe-bridge-widget",
    class extends HTMLElement {
      reset = vi.fn();
      connectedCallback() {
        this.addEventListener("gs:ready", ready);
      }
    },
  );
  await vi.waitFor(() => expect(document.querySelector("probe-bridge-widget")).not.toBeNull());
  const el = document.querySelector("probe-bridge-widget") as HTMLElement & Record<string, any>;
  expect(el.props).toEqual({ initial: 3 });
  expect(el.sdkVersion).toBe(1);
  expect(ready).toHaveBeenCalledTimes(1);

  el.setVariable("n", 5);
  el.setFilter("ds-1", { type: "feu" });
  el.navigate("p2");
  el.dispatchEvent(new CustomEvent("changed", { detail: { value: 4, fn: () => 1 } }));
  expect(posted).toContainEqual({ gs: 1, type: "setVariable", name: "n", value: 5 });
  expect(posted).toContainEqual({
    gs: 1,
    type: "setFilter",
    sourceId: "ds-1",
    query: { type: "feu" },
  });
  expect(posted).toContainEqual({ gs: 1, type: "navigate", pageId: "p2" });
  expect(posted).toContainEqual({ gs: 1, type: "event", name: "changed", detail: { value: 4 } });

  fromParent({ gs: 1, type: "action", name: "reset", payload: { to: 0 } });
  fromParent({ gs: 1, type: "action", name: "notDeclared" });
  expect(el.reset).toHaveBeenCalledWith({ to: 0 });

  fromParent({ gs: 1, type: "state", state: { ...STATE, props: { initial: 9 } } });
  expect(el.props).toEqual({ initial: 9 });
  expect(ready).toHaveBeenCalledTimes(1);
});

test("le pont ignore les messages qui ne viennent pas du parent ou d'un autre protocole", () => {
  window.dispatchEvent(
    new MessageEvent("message", {
      data: { gs: 1, type: "init", manifest: MANIFEST, state: STATE },
    }),
  );
  fromParent({ gs: 3, type: "init", manifest: MANIFEST, state: STATE });
  expect(document.head.querySelector("script[type=module]")).toBeNull();
});

test("le parent n'accepte que les messages du protocole et les événements déclarés", () => {
  const m = { events: ["changed"] };
  expect(parseFrameMessage({ gs: 1, type: "event", name: "changed", detail: 1 }, m)).not.toBeNull();
  expect(parseFrameMessage({ gs: 1, type: "event", name: "other" }, m)).toBeNull();
  expect(parseFrameMessage({ gs: 1, type: "setVariable", name: 3, value: 1 }, m)).toBeNull();
  expect(parseFrameMessage({ gs: 1, type: "setFilter", sourceId: "a", query: [] }, m)).toBeNull();
  expect(parseFrameMessage({ gs: 1, type: "fetch", url: "/v1/me" }, m)).toBeNull();
  expect(parseFrameMessage("hello", m)).toBeNull();
});

test("la CSP de la sandbox interdit tout appel réseau non déclaré", () => {
  const csp = sandboxCsp(MANIFEST);
  expect(csp).toContain("default-src 'none'");
  expect(csp).toContain("script-src https://ext.example.org");
  expect(csp).toContain("connect-src 'none'");
  expect(csp).toContain("img-src data: blob: https://img.example.org");
});

test("hors origine opaque (frame encadrée sans sandbox), le pont ne s'exécute pas", () => {
  posted = [];
  runBridge("http://localhost:3000");
  expect(posted).toEqual([]);
});

test("un init ou un state mal formé est refusé par une erreur, sans lever", () => {
  fromParent({ gs: 1, type: "state", state: "pas un objet" });
  fromParent({ gs: 1, type: "init", manifest: { ...MANIFEST, events: "x" }, state: STATE });
  fromParent({
    gs: 1,
    type: "init",
    manifest: { ...MANIFEST, moduleUrl: "pas une url" },
    state: STATE,
  });
  fromParent({ gs: 1, type: "init", manifest: MANIFEST, state: null });
  expect(document.head.querySelector("script[type=module]")).toBeNull();
  expect(posted).toContainEqual({ gs: 1, type: "error", message: "malformed state message" });
  expect(posted).toContainEqual({ gs: 1, type: "error", message: "malformed init message" });
});

// P08 : protocole v2 (contrat DOM v2), négocié par l'enveloppe de l'init ; le salut reste en v1.
test("le pont sert le contrat DOM v2 sur un init du protocole 2 et relaie la sélection", async () => {
  const CF = { ds: { w1: { field: "kind", value: "a", originSourceId: "w1" } } };
  fromParent({
    gs: 2,
    type: "init",
    manifest: { ...MANIFEST, tag: "probe-bridge-v2" },
    state: { ...STATE, crossFilter: CF },
  });
  const ready = vi.fn();
  customElements.define(
    "probe-bridge-v2",
    class extends HTMLElement {
      reset = vi.fn();
      connectedCallback() {
        this.addEventListener("gs:ready", (e) => ready((e as CustomEvent).detail));
      }
    },
  );
  await vi.waitFor(() => expect(document.querySelector("probe-bridge-v2")).not.toBeNull());
  const el = document.querySelector("probe-bridge-v2") as HTMLElement & Record<string, any>;
  expect(el.sdkVersion).toBe(2);
  expect(el.crossFilter).toEqual(CF);
  expect(ready).toHaveBeenCalledWith({ sdkVersion: 2 });

  el.setSelection("ds", "kind", ["a", "b"]);
  el.clearSelection("ds");
  el.setVariable("n", 5);
  expect(posted).toContainEqual({
    gs: 2,
    type: "setSelection",
    datasetId: "ds",
    field: "kind",
    value: ["a", "b"],
  });
  expect(posted).toContainEqual({ gs: 2, type: "clearSelection", datasetId: "ds" });
  expect(posted).toContainEqual({ gs: 2, type: "setVariable", name: "n", value: 5 });

  // Après un init v2, un message de l'autre protocole est ignoré.
  fromParent({ gs: 1, type: "action", name: "reset", payload: { to: 1 } });
  expect(el.reset).not.toHaveBeenCalled();
  fromParent({ gs: 2, type: "action", name: "reset", payload: { to: 0 } });
  expect(el.reset).toHaveBeenCalledWith({ to: 0 });
  fromParent({ gs: 2, type: "state", state: { ...STATE, crossFilter: {} } });
  expect(el.crossFilter).toEqual({});
});

test("le parent v2 valide la sélection et refuse ses messages sous le protocole 1", () => {
  const m = { events: [] };
  const sel = (value: unknown) => ({
    gs: 2,
    type: "setSelection",
    datasetId: "d",
    field: "f",
    value,
  });
  expect(parseFrameMessage(sel("a"), m, 2)).not.toBeNull();
  expect(parseFrameMessage(sel(["a", "b"]), m, 2)).not.toBeNull();
  expect(parseFrameMessage(sel({ from: "1", to: "2" }), m, 2)).not.toBeNull();
  expect(parseFrameMessage(sel(3), m, 2)).toBeNull();
  expect(parseFrameMessage(sel(["a", 1]), m, 2)).toBeNull();
  expect(parseFrameMessage(sel({ from: "1" }), m, 2)).toBeNull();
  expect(parseFrameMessage({ ...sel("a"), field: 1 }, m, 2)).toBeNull();
  expect(parseFrameMessage({ gs: 2, type: "clearSelection", datasetId: "d" }, m, 2)).not.toBeNull();
  expect(parseFrameMessage({ gs: 2, type: "clearSelection" }, m, 2)).toBeNull();
  // Contrat v1 gelé : ni l'enveloppe 2 ni la sélection n'y passent.
  expect(parseFrameMessage({ ...sel("a"), gs: 1 }, m)).toBeNull();
  expect(parseFrameMessage(sel("a"), m)).toBeNull();
  expect(parseFrameMessage({ gs: 1, type: "setVariable", name: "n", value: 1 }, m, 2)).toBeNull();
  // Le salut précède la négociation : toujours en enveloppe 1.
  expect(parseFrameMessage({ gs: 1, type: "hello" }, m, 2)).toEqual({ gs: 1, type: "hello" });
});

const cssVar = (n: string) => document.documentElement.style.getPropertyValue(n);

test("le pont pose les variables --gs-* de la liste blanche sur :root, à l'init et à chaud", () => {
  const neverDefined = { ...MANIFEST, tag: "never-defined-widget" };
  fromParent({
    gs: 1,
    type: "init",
    manifest: neverDefined,
    state: { ...STATE, cssVars: { "--gs-accent": "#0b6e77", "--gs-font": '"Inter", sans-serif' } },
  });
  expect(cssVar("--gs-accent")).toBe("#0b6e77");
  expect(cssVar("--gs-font")).toBe('"Inter", sans-serif');
  fromParent({ gs: 1, type: "state", state: { ...STATE, cssVars: { "--gs-accent": "#4fb3bc" } } });
  expect(cssVar("--gs-accent")).toBe("#4fb3bc");
});

test("la liste blanche du pont est celle du protocole ; hors liste ou valeur douteuse : ignoré", () => {
  const all = Object.fromEntries(SANDBOX_CSS_VARS.map((n) => [n, "1"]));
  fromParent({
    gs: 1,
    type: "init",
    manifest: { ...MANIFEST, tag: "never-defined-widget" },
    state: {
      ...STATE,
      cssVars: {
        ...all,
        "--evil": "red",
        "--gs-unknown": "red",
        "--gs-accent": "red; background: url(//x)",
        "--gs-ai": "url(https://x/y)",
        "--gs-ok": "a}b{",
      },
    },
  });
  for (const n of SANDBOX_CSS_VARS) {
    if (!["--gs-accent", "--gs-ai", "--gs-ok"].includes(n)) expect(cssVar(n)).toBe("1");
  }
  for (const n of ["--evil", "--gs-unknown", "--gs-accent", "--gs-ai", "--gs-ok"]) {
    expect(cssVar(n)).toBe("");
  }
});

test("un message cssVars d'une autre fenêtre que le parent est ignoré (garde d'origine)", () => {
  window.dispatchEvent(
    new MessageEvent("message", {
      data: {
        gs: 1,
        type: "init",
        manifest: { ...MANIFEST, tag: "never-defined-widget" },
        state: { ...STATE, cssVars: { "--gs-accent": "red" } },
      },
      source: null,
    }),
  );
  expect(cssVar("--gs-accent")).toBe("");
});
