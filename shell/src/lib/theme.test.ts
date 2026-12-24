// SPDX-License-Identifier: Apache-2.0
import { afterEach, expect, test, vi } from "vitest";
import resolved from "../styles/tokens/build/resolved.json";
import {
  DEFAULT_LOOK,
  LOOKS,
  applyStoredPreferences,
  onThemeChange,
  readPreference,
  savePreference,
} from "./theme";

const html = document.documentElement;
const ATTRS = ["data-look", "data-theme", "data-density", "data-motion"];

afterEach(() => {
  localStorage.clear();
  for (const a of ATTRS) html.removeAttribute(a);
});

test("LOOKS = exactement les looks générés (resolved.json), le défaut en fait partie", () => {
  expect([...LOOKS].sort()).toEqual(Object.keys(resolved).sort());
  expect(LOOKS).toContain(DEFAULT_LOOK);
});

test("défauts : aucun attribut posé, rien en stockage", () => {
  applyStoredPreferences();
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
  applyStoredPreferences();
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
  applyStoredPreferences();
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
