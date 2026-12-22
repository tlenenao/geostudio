// SPDX-License-Identifier: Apache-2.0
import { describe, expect, it } from "vitest";
import type { AppConfig, DataSource, WidgetItem } from "../../api/types";
import { insertEphemeralUi } from "./insertEphemeralUi";

const src = (id: string, layer = "c1"): DataSource =>
  ({ id, type: "features", service: "core", layer, query: {} }) as DataSource;
const item = (id: string, y = 0, extra: Partial<WidgetItem> = {}): WidgetItem => ({
  id,
  widget: "text",
  x: 0,
  y,
  w: 4,
  h: 2,
  props: {},
  ...extra,
});
const cfg = (items: WidgetItem[], dataSources: DataSource[] = []): AppConfig => ({
  kind: "app",
  theme: {} as AppConfig["theme"],
  dataSources,
  messages: [],
  layout: { type: "grid", breakpoints: {}, items },
});
const doc = (items: WidgetItem[], dataSources: DataSource[] = []): AppConfig => ({
  ...cfg(items, dataSources),
  kind: "dashboard",
});

describe("insertEphemeralUi", () => {
  it("empile les widgets sous ceux de la page et ajoute les sources", () => {
    const out = insertEphemeralUi(
      cfg([item("a", 0, { ordinal: 1 })]),
      doc([item("e1", 0, { layouts: { sm: { x: 0, y: 9, w: 1, h: 1 } } })], [src("s1")]),
      "page-1",
    );
    expect(out?.layout.items.map((i) => [i.id, i.y, i.ordinal, i.layouts])).toEqual([
      ["a", 0, 1, undefined],
      ["e1", 2, 2, undefined],
    ]);
    expect(out?.dataSources.map((s) => s.id)).toEqual(["s1"]);
  });

  it("insère dans la page active d'une app multipage", () => {
    const base: AppConfig = {
      ...cfg([item("a")]),
      pages: [
        { id: "p1", name: "1", layout: cfg([item("a")]).layout },
        { id: "p2", name: "2", layout: cfg([]).layout },
      ],
    };
    const out = insertEphemeralUi(base, doc([item("e1")]), "p2");
    expect(out?.pages?.[1].layout.items.map((i) => i.id)).toEqual(["e1"]);
    expect(out?.pages?.[0].layout.items.map((i) => i.id)).toEqual(["a"]);
  });

  it("partage une source identique, refuse une source homonyme différente", () => {
    expect(
      insertEphemeralUi(cfg([], [src("s1")]), doc([item("e1")], [src("s1")]), "page-1")
        ?.dataSources,
    ).toHaveLength(1);
    expect(
      insertEphemeralUi(cfg([], [src("s1")]), doc([item("e1")], [src("s1", "c2")]), "page-1"),
    ).toBeNull();
  });

  it("refuse un id de widget déjà présent, imbriqué compris", () => {
    expect(insertEphemeralUi(cfg([item("a")]), doc([item("a")]), "page-1")).toBeNull();
    const nested = item("tabs1", 0, {
      widget: "tabs",
      props: { tabs: [{ items: [item("a")] }] },
    });
    expect(insertEphemeralUi(cfg([item("a")]), doc([nested]), "page-1")).toBeNull();
  });
});
