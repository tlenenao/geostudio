// SPDX-License-Identifier: Apache-2.0
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { afterEach, expect, test } from "vitest";
import { activateLocale } from "../../i18n";
import { _resetRegistry, listWidgets } from "../registry";
import { registerBuiltinWidgets } from "./index";

// B04 (spec C0 § 3) : le fichier de capacités du cœur décrit les 30 natifs ; il doit égaler le
// registre React (événements, actions, taille, libellés fr/en issus des catalogues, lus seulement).
type Named = { name: string };
type Caps = {
  label: { fr: string; en: string };
  defaultSize: { w: number; h: number };
  capabilities: { events: Named[]; actions: Named[] };
};
const JSON_PATH = resolve(process.cwd(), "../core/app/configs/builtin_widget_capabilities.json");
const caps = JSON.parse(readFileSync(JSON_PATH, "utf-8")) as Record<string, Caps>;
const names = (xs: readonly { name: string }[] | readonly string[]) =>
  xs.map((x) => (typeof x === "string" ? x : x.name)).sort();

function registered() {
  _resetRegistry();
  registerBuiltinWidgets();
  return listWidgets();
}

afterEach(async () => {
  await activateLocale("fr");
  _resetRegistry();
});

test("événements, actions et taille par défaut égalent le registre", () => {
  for (const w of registered()) {
    const c = caps[w.type];
    expect(c, w.type).toBeDefined();
    expect(names(c.capabilities.events), `${w.type} events`).toEqual(names(w.events ?? []));
    expect(names(c.capabilities.actions), `${w.type} actions`).toEqual(names(w.actions ?? []));
    expect(c.defaultSize, `${w.type} defaultSize`).toEqual(w.defaultSize);
  }
});

test("libellés fr et en égalent ceux du registre", async () => {
  for (const w of registered()) expect(caps[w.type].label.fr, w.type).toBe(w.label);
  await activateLocale("en");
  for (const w of registered()) expect(caps[w.type].label.en, w.type).toBe(w.label);
});
