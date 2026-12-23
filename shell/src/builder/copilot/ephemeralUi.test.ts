// SPDX-License-Identifier: Apache-2.0
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import {
  ephemeralUiSaveAs,
  COMPOSABLE_WIDGETS,
  EXCLUDED_NATIVES,
  ephemeralUiDocument,
  ephemeralUiMounts,
} from "./ephemeralUi";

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
    // Les exclus complètent exactement les natifs : aucun nom natif ne passe pour une extension.
    expect([...COMPOSABLE_WIDGETS, ...EXCLUDED_NATIVES].sort()).toEqual(Object.keys(caps).sort());
  });
});

describe("extensions de la liste blanche (ADR 0043 § 2/§ 4, B12)", () => {
  const gauge = { ...text, widget: "acme.gauge", props: {} };
  const mount = {
    extensionId: "acme.gauge",
    connectHosts: ["https://api.example.com"],
    effects: [],
    mountToken: "1.abc",
  };

  it("accepte une extension annoncée par le cœur dans extensionIds", () => {
    expect(ephemeralUiDocument({ ...doc([gauge]), extensionIds: ["acme.gauge"] })).not.toBeNull();
  });

  it.each([
    ["extension non annoncée", { ...doc([gauge]), extensionIds: ["other.ext"] }],
    // Un natif à effet ne devient pas composable parce qu'il est annoncé comme extension.
    [
      "natif à effet annoncé comme extension",
      { ...doc([{ ...text, widget: "form" }]), extensionIds: ["form"] },
    ],
    [
      "montage mal formé (fermé par défaut)",
      { ...doc([gauge]), extensionIds: ["acme.gauge"], mounts: [{ extensionId: "acme.gauge" }] },
    ],
  ])("refuse : %s", (_label, args) => {
    expect(ephemeralUiDocument(args)).toBeNull();
  });

  it("lit les montages à confirmer", () => {
    expect(ephemeralUiMounts({ mounts: [mount] })).toEqual([mount]);
    expect(ephemeralUiMounts({})).toEqual([]);
    expect(ephemeralUiMounts({ mounts: [{ ...mount, mountToken: 1 }] })).toBeNull();
  });
});

describe("ephemeralUiSaveAs (B13)", () => {
  const save = { name: "create_item", arguments: { kind: "dashboard" }, confirmToken: "t" };
  it("retient l'appel create_item signé d'un dashboard", () => {
    expect(ephemeralUiSaveAs({ saveAs: save })).toEqual(save);
  });
  it.each([
    undefined,
    { ...save, name: "create_form_app" },
    { ...save, arguments: { kind: "app" } },
    { ...save, confirmToken: 1 },
  ])("écarte une proposition absente ou mal formée (%#)", (saveAs) => {
    expect(ephemeralUiSaveAs({ saveAs })).toBeNull();
  });
});
