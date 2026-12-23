// SPDX-License-Identifier: Apache-2.0
import { afterEach, expect, test, vi } from "vitest";
import { registerServiceWorker } from "./registerSw";

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

function fakeSw(opts: { controller: boolean; waiting?: boolean }) {
  const waiting = { postMessage: vi.fn() };
  const reg = {
    waiting: opts.waiting ? waiting : null,
    installing: null as unknown,
    listeners: {} as Record<string, () => void>,
    addEventListener(n: string, h: () => void) {
      this.listeners[n] = h;
    },
  };
  const swListeners: Record<string, () => void> = {};
  const container = {
    controller: opts.controller ? {} : null,
    register: vi.fn().mockResolvedValue(reg),
    addEventListener: (n: string, h: () => void) => void (swListeners[n] = h),
  };
  vi.stubGlobal("navigator", { serviceWorker: container });
  return { container, reg, waiting, swListeners };
}
const flush = () => new Promise((r) => setTimeout(r, 0));

test("hors build de production : rien n'est enregistré", () => {
  const { container } = fakeSw({ controller: false });
  vi.stubEnv("PROD", false);
  registerServiceWorker(vi.fn());
  expect(container.register).not.toHaveBeenCalled();
});

test("1re installation (pas de contrôleur) : enregistré, aucune annonce de mise à jour", async () => {
  const { container, reg } = fakeSw({ controller: false, waiting: true });
  vi.stubEnv("PROD", true);
  const onUpdate = vi.fn();
  registerServiceWorker(onUpdate);
  await flush();
  expect(container.register).toHaveBeenCalledWith("/sw.js");
  expect(reg.waiting).toBeTruthy();
  expect(onUpdate).not.toHaveBeenCalled();
});

test("mise à jour en attente : annoncée ; apply() demande SKIP_WAITING et recharge au changement de contrôleur", async () => {
  const { waiting, swListeners } = fakeSw({ controller: true, waiting: true });
  vi.stubEnv("PROD", true);
  const reload = vi.fn();
  vi.stubGlobal("window", { location: { reload }, addEventListener: vi.fn() });
  let apply!: () => void;
  registerServiceWorker((fn) => (apply = fn));
  await flush();
  expect(apply).toBeTypeOf("function");
  expect(waiting.postMessage).not.toHaveBeenCalled(); // jamais automatique
  apply();
  expect(waiting.postMessage).toHaveBeenCalledWith({ type: "SKIP_WAITING" });
  swListeners.controllerchange();
  expect(reload).toHaveBeenCalled();
});

// Q09 : branches updatefound/statechange, page pas encore chargée, refus d'enregistrement.
test("updatefound : annonce seulement l'installation achevée alors qu'un contrôleur existe", async () => {
  const { reg } = fakeSw({ controller: true });
  vi.stubEnv("PROD", true);
  const onUpdate = vi.fn();
  registerServiceWorker(onUpdate);
  await flush();
  const worker = {
    state: "installing",
    handler: () => {},
    addEventListener(_n: string, h: () => void) {
      this.handler = h;
    },
  };
  reg.installing = worker;
  reg.listeners.updatefound();
  worker.handler(); // encore « installing »
  expect(onUpdate).not.toHaveBeenCalled();
  worker.state = "installed";
  worker.handler();
  expect(onUpdate).toHaveBeenCalledTimes(1);
  reg.installing = null;
  reg.listeners.updatefound(); // aucun worker en installation : rien
  expect(onUpdate).toHaveBeenCalledTimes(1);
});

test("page pas encore chargée : enregistré au load ; un refus d'enregistrement est silencieux", async () => {
  const { container } = fakeSw({ controller: false });
  container.register.mockRejectedValue(new Error("insecure"));
  vi.stubEnv("PROD", true);
  vi.spyOn(document, "readyState", "get").mockReturnValue("loading");
  registerServiceWorker(vi.fn());
  expect(container.register).not.toHaveBeenCalled();
  window.dispatchEvent(new Event("load"));
  await flush();
  expect(container.register).toHaveBeenCalledWith("/sw.js");
  vi.restoreAllMocks();
});

test("navigateur sans service worker : rien n'est tenté", () => {
  vi.stubGlobal("navigator", {});
  vi.stubEnv("PROD", true);
  expect(() => registerServiceWorker(vi.fn())).not.toThrow();
});

test("F08 : un onglet resté ouvert revérifie la version quand il redevient visible", async () => {
  const { reg } = fakeSw({ controller: true });
  const update = vi.fn().mockResolvedValue(undefined);
  Object.assign(reg, { update });
  vi.stubEnv("PROD", true);
  const docListeners: Record<string, () => void> = {};
  vi.stubGlobal("document", {
    readyState: "complete",
    visibilityState: "hidden",
    addEventListener: (n: string, h: () => void) => void (docListeners[n] = h),
  });
  registerServiceWorker(vi.fn());
  await flush();
  docListeners.visibilitychange();
  expect(update).not.toHaveBeenCalled(); // caché : rien
  (document as { visibilityState: string }).visibilityState = "visible";
  docListeners.visibilitychange();
  expect(update).toHaveBeenCalledTimes(1);
});
