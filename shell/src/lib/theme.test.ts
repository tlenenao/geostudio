// SPDX-License-Identifier: Apache-2.0
import { afterEach, expect, test, vi } from "vitest";
import resolved from "../styles/tokens/build/resolved.json";
import {
  DEFAULT_LOOK,
  LOOKS,
  TENANT_LOOK,
  applyStoredPreferences,
  isLookReady,
  loadLook,
  loadTenantLook,
  tenantLookId,
  onThemeChange,
  readPreference,
  savePreference,
} from "./theme";

const html = document.documentElement;
const ATTRS = ["data-look", "data-theme", "data-density", "data-motion"];
const CORE = "https://core.test";
const TENANT_CSS = "https://core.test/v1/looks/tenant-t1.css";
const tenantLinks = () => [...document.head.querySelectorAll("link[data-gs-tenant-look]")];
const fire = (type: "load" | "error") => tenantLinks().at(-1)!.dispatchEvent(new Event(type));

afterEach(() => {
  loadTenantLook(CORE, null); // retire la marque éventuelle (état de module)
  localStorage.clear();
  for (const a of ATTRS) html.removeAttribute(a);
});

test("LOOKS = exactement les looks générés (resolved.json), le défaut en fait partie", () => {
  expect([...LOOKS].sort()).toEqual(Object.keys(resolved).sort());
  expect(LOOKS).toContain(DEFAULT_LOOK);
});

// --- Looks non défaut : feuilles chargées à la demande ---

test("look non défaut enregistré : data-look posé seulement une fois sa feuille chargée", async () => {
  vi.resetModules(); // les feuilles déjà chargées sont un état de module
  const fresh = await import("./theme");
  localStorage.setItem("gs-look", "nordique");
  const ready = fresh.applyStoredPreferences();
  expect(html.hasAttribute("data-look")).toBe(false); // jamais un look sans ses jetons
  await ready; // main.tsx attend cette promesse avant le premier rendu : pas de flash
  expect(fresh.isLookReady("nordique")).toBe(true);
  expect(html.dataset.look).toBe("nordique");
  // Le look chargé, il s'applique désormais sans attente.
  fresh.savePreference("look", DEFAULT_LOOK);
  fresh.savePreference("look", "nordique");
  expect(html.dataset.look).toBe("nordique");
});

test("le défaut et la marque du tenant n'ont pas de feuille à charger", async () => {
  expect(isLookReady(DEFAULT_LOOK)).toBe(true);
  expect(isLookReady("tenant-t1")).toBe(true);
  await expect(loadLook(DEFAULT_LOOK)).resolves.toBe(true);
});

test("chargement plus lent qu'un choix suivant : le dernier choix gagne", async () => {
  savePreference("look", "terroir");
  savePreference("look", "geostudio");
  await Promise.all([loadLook("terroir"), loadLook("geostudio")]);
  expect(html.dataset.look).toBe("geostudio");
});

test("échec de chargement : repli silencieux sur le défaut, réglage enregistré conservé", async () => {
  vi.resetModules();
  vi.doMock("../styles/tokens/build/terroir.css", () => {
    throw new Error("404");
  });
  try {
    const fresh = await import("./theme");
    localStorage.setItem("gs-look", "terroir");
    await fresh.applyStoredPreferences();
    expect(html.hasAttribute("data-look")).toBe(false);
    expect(localStorage.getItem("gs-look")).toBe("terroir");
    expect(fresh.isLookReady("terroir")).toBe(false);
  } finally {
    vi.doUnmock("../styles/tokens/build/terroir.css");
    vi.resetModules();
  }
});

test("défauts : aucun attribut posé, rien en stockage", () => {
  void applyStoredPreferences();
  for (const a of ATTRS) expect(html.hasAttribute(a), a).toBe(false);
  expect(readPreference("theme")).toBe("auto");
  expect(readPreference("look")).toBe(DEFAULT_LOOK);
  expect(readPreference("density")).toBe("standard");
  expect(readPreference("motion")).toBe("auto");
});

test("chaque réglage est persisté et réappliqué au rechargement", () => {
  savePreference("theme", "dark");
  savePreference("density", "compact");
  savePreference("motion", "reduced");
  for (const a of ATTRS) html.removeAttribute(a); // simule un nouveau chargement
  void applyStoredPreferences();
  expect(html.dataset.theme).toBe("dark");
  expect(html.dataset.density).toBe("compact");
  expect(html.dataset.motion).toBe("reduced");
  expect(localStorage.getItem("gs-theme")).toBe("dark"); // clé historique conservée
});

test("revenir au défaut efface le stockage ET l'attribut", () => {
  savePreference("density", "spacious");
  savePreference("density", "standard");
  expect(localStorage.getItem("gs-density")).toBeNull();
  expect(html.hasAttribute("data-density")).toBe(false);
});

test("une valeur stockée inconnue (look retiré, stockage altéré) retombe au défaut", () => {
  localStorage.setItem("gs-look", "aurore");
  localStorage.setItem("gs-motion", "<script>");
  void applyStoredPreferences();
  expect(readPreference("look")).toBe(DEFAULT_LOOK);
  expect(html.hasAttribute("data-look")).toBe(false);
  expect(html.hasAttribute("data-motion")).toBe(false);
});

test("un stockage qui lève ne casse ni la lecture ni l'écriture", () => {
  const proto = Object.getPrototypeOf(localStorage);
  const { getItem, setItem } = proto;
  proto.getItem = () => {
    throw new Error("blocked");
  };
  proto.setItem = () => {
    throw new Error("blocked");
  };
  try {
    expect(readPreference("theme")).toBe("auto");
    savePreference("theme", "dark");
    expect(html.dataset.theme).toBe("dark");
  } finally {
    proto.getItem = getItem;
    proto.setItem = setItem;
  }
});

test.each(ATTRS)(
  "onThemeChange : notifie quand %s change, puis plus après désabonnement (REV-285 e)",
  async (attr) => {
    vi.stubGlobal(
      "matchMedia",
      vi.fn().mockReturnValue({ addEventListener: () => {}, removeEventListener: () => {} }),
    );
    try {
      const cb = vi.fn();
      const off = onThemeChange(cb);
      html.setAttribute(attr, "x");
      await new Promise((r) => setTimeout(r, 0));
      expect(cb).toHaveBeenCalledTimes(1);
      off();
      html.setAttribute(attr, "y");
      await new Promise((r) => setTimeout(r, 0));
      expect(cb).toHaveBeenCalledTimes(1);
    } finally {
      vi.unstubAllGlobals();
    }
  },
);

test("onThemeChange ignore les autres attributs de <html>", async () => {
  const cb = vi.fn();
  const off = onThemeChange(cb);
  html.setAttribute("lang", "en");
  await new Promise((r) => setTimeout(r, 0));
  off();
  html.setAttribute("lang", "fr");
  expect(cb).not.toHaveBeenCalled();
});

test("onThemeChange : suit prefers-color-scheme en « auto » et se désabonne (REV-323)", () => {
  const listeners = new Set<() => void>();
  const add = vi.fn((_: string, l: () => void) => listeners.add(l));
  const remove = vi.fn((_: string, l: () => void) => listeners.delete(l));
  const mm = vi.fn().mockReturnValue({ addEventListener: add, removeEventListener: remove });
  vi.stubGlobal("matchMedia", mm);
  try {
    const cb = vi.fn();
    const off = onThemeChange(cb);
    expect(mm).toHaveBeenCalledWith("(prefers-color-scheme: dark)");
    listeners.forEach((l) => l()); // l'OS bascule clair/sombre
    expect(cb).toHaveBeenCalledTimes(1);
    off();
    expect(remove).toHaveBeenCalledWith("change", expect.any(Function));
    expect(listeners.size).toBe(0);
  } finally {
    vi.unstubAllGlobals();
  }
});

// --- Marque du tenant (T14) ---

test("marque du tenant : posée seulement une fois la feuille chargée, puis défaut du tenant", () => {
  loadTenantLook(CORE, "t1");
  expect(tenantLinks().map((l) => (l as HTMLLinkElement).href)).toEqual([TENANT_CSS]);
  expect(html.hasAttribute("data-look")).toBe(false); // pas d'attribut orphelin avant chargement
  fire("load");
  expect(tenantLookId()).toBe("t1");
  expect(html.dataset.look).toBe("tenant-t1");
  expect(readPreference("look")).toBe(TENANT_LOOK);
  expect(localStorage.getItem("gs-tenant-look")).toBe(TENANT_CSS);
  loadTenantLook(CORE, "t1"); // /me rejoué : pas de second <link>
  expect(tenantLinks()).toHaveLength(1);
});

test("marque du tenant absente (404) : aucun look tenant, le look courant reste", async () => {
  savePreference("look", "nordique");
  await loadLook("nordique");
  loadTenantLook(CORE, "t1");
  fire("error");
  expect(tenantLinks()).toHaveLength(0);
  expect(tenantLookId()).toBeNull();
  expect(html.dataset.look).toBe("nordique");
});

test("un choix explicite de l'utilisateur prime sur la marque ; la choisir efface le stockage", () => {
  loadTenantLook(CORE, "t1");
  fire("load");
  savePreference("look", DEFAULT_LOOK);
  expect(localStorage.getItem("gs-look")).toBe(DEFAULT_LOOK); // défaut du tenant ≠ DEFAULT_LOOK
  expect(html.hasAttribute("data-look")).toBe(false);
  savePreference("look", TENANT_LOOK);
  expect(localStorage.getItem("gs-look")).toBeNull();
  expect(html.dataset.look).toBe("tenant-t1");
});

test("identifiant de tenant ou URL du cœur douteux : aucune feuille demandée", () => {
  for (const id of ['x"]{}', "a/b", "", "x".repeat(65)]) {
    loadTenantLook(CORE, id);
    expect(tenantLinks(), id).toHaveLength(0);
  }
  loadTenantLook("javascript:alert(1)", "t1");
  expect(tenantLinks()).toHaveLength(0);
});

test("au démarrage, la feuille du tenant vue la dernière fois est redemandée ; stockage altéré ignoré", () => {
  localStorage.setItem("gs-tenant-look", TENANT_CSS);
  void applyStoredPreferences();
  expect(tenantLinks().map((l) => (l as HTMLLinkElement).href)).toEqual([TENANT_CSS]);
  loadTenantLook(CORE, null);
  localStorage.setItem("gs-tenant-look", "https://evil.example/x.css");
  void applyStoredPreferences();
  expect(tenantLinks()).toHaveLength(0);
});

test("rechargement après enregistrement : nouvelle feuille, l'ancienne retirée au chargement", () => {
  loadTenantLook(CORE, "t1");
  fire("load");
  loadTenantLook(CORE, "t1", true);
  expect(tenantLinks()).toHaveLength(2);
  expect((tenantLinks()[1] as HTMLLinkElement).href).toMatch(/tenant-t1\.css\?v=\d+$/);
  fire("load");
  expect(tenantLinks()).toHaveLength(1);
  expect(html.dataset.look).toBe("tenant-t1");
});
