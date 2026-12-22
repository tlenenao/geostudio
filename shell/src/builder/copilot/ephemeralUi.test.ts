// SPDX-License-Identifier: Apache-2.0
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { COMPOSABLE_WIDGETS, ephemeralUiDocument } from "./ephemeralUi";

const doc = (items: unknown[], extra: Record<string, unknown> = {}) => ({
  document: {
    kind: "dashboard",
    theme: {},
    dataSources: [],
    messages: [],
    layout: { type: "grid", breakpoints: {}, items },
    ...extra,
  },
  uiSha256: "x",
});
const text = { id: "t1", widget: "text", x: 0, y: 0, w: 4, h: 2, props: { text: "Salut" } };

describe("ephemeralUiDocument (ADR 0043 § 2 : revalidation des types par le shell)", () => {
  it("accepte un dashboard d'une page fait de natifs composables", () => {
    expect(ephemeralUiDocument(doc([text]))?.layout?.items).toHaveLength(1);
  });

  it("accepte la forme normalisée par le cœur (pages vide, charges nulles)", () => {
    expect(ephemeralUiDocument(doc([text], { pages: [], map: null, itemId: null }))).not.toBeNull();
  });

  it.each([
    ["natif à effet", doc([{ ...text, widget: "form" }])],
    ["carte", doc([{ ...text, widget: "map" }])],
    ["type inconnu (extension)", doc([{ ...text, widget: "ext.evil" }])],
    [
      "natif à effet imbriqué dans une modale",
      doc([{ ...text, widget: "modal", props: { items: [{ ...text, widget: "button" }] } }]),
    ],
    ["kind app", doc([text], { kind: "app" })],
    ["plusieurs pages", doc([text], { pages: [{ id: "p" }] })],
    ["sans layout", { document: { kind: "dashboard" } }],
    ["document absent", { uiSha256: "x" }],
    ["args non objet", "nope"],
  ])("refuse : %s", (_label, args) => {
    expect(ephemeralUiDocument(args)).toBeNull();
  });

  it("égale les natifs sans effet du fichier de capacités du cœur, moins map et swipe", () => {
    const caps = JSON.parse(
      readFileSync(
        resolve(process.cwd(), "../core/app/configs/builtin_widget_capabilities.json"),
        "utf-8",
      ),
    ) as Record<string, { capabilities: { effects: unknown[] } }>;
    const expected = Object.entries(caps)
      .filter(
        ([type, c]) => c.capabilities.effects.length === 0 && !["map", "swipe"].includes(type),
      )
      .map(([type]) => type)
      .sort();
    expect([...COMPOSABLE_WIDGETS].sort()).toEqual(expected);
  });
});
