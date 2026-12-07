// SPDX-License-Identifier: Apache-2.0
import { describe, expect, it, beforeEach } from "vitest";
import type { AppConfig } from "../../api/types";
import { _resetRegistry } from "../registry";
import { registerBuiltinWidgets } from "../widgets";
import { applyClientOp } from "./applyClientOp";

function emptyConfig(): AppConfig {
  return {
    kind: "app",
    theme: {} as AppConfig["theme"],
    dataSources: [],
    messages: [],
    layout: { type: "grid", breakpoints: {}, items: [] },
  };
}

describe("applyClientOp", () => {
  beforeEach(() => {
    _resetRegistry();
    registerBuiltinWidgets();
  });

  it("addWidget adds an item with the widget's default props/size", () => {
    const config = applyClientOp(
      { op: "addWidget", args: { type: "text" } },
      emptyConfig(),
      "page-1",
    );
    expect(config.layout.items).toHaveLength(1);
    expect(config.layout.items[0].widget).toBe("text");
    expect(config.layout.items[0].props).toEqual({ text: "Nouveau texte", dataSourceId: "" });
  });

  it("addWidget stocke un ordinal croissant par type (REV-285 h)", () => {
    const once = applyClientOp(
      { op: "addWidget", args: { type: "text" } },
      emptyConfig(),
      "page-1",
    );
    const twice = applyClientOp({ op: "addWidget", args: { type: "text" } }, once, "page-1");
    expect(twice.layout.items.map((i) => i.ordinal)).toEqual([1, 2]);
  });

  it("addWidget with an unknown type is a no-op", () => {
    const config = applyClientOp(
      { op: "addWidget", args: { type: "not-a-real-widget" } },
      emptyConfig(),
      "page-1",
    );
    expect(config.layout.items).toHaveLength(0);
  });

  it("updateWidgetProps arrondit un entier et refuse une valeur non numérique (suivi revue t12)", () => {
    const base = applyClientOp(
      { op: "addWidget", args: { type: "gallery" } },
      emptyConfig(),
      "page-1",
    );
    const id = base.layout.items[0].id;
    const upd = (props: Record<string, unknown>) =>
      applyClientOp({ op: "updateWidgetProps", args: { widgetId: id, props } }, base, "page-1")
        .layout.items[0].props;
    expect(upd({ limit: 2.5, columns: "4" })).toMatchObject({ limit: 3, columns: 4 });
    expect(upd({ limit: "abc", columns: NaN })).toMatchObject({ limit: 12, columns: 3 });
  });

  it("updateWidgetProps merges only keys present in configSchema, coerced by type", () => {
    let config = applyClientOp(
      { op: "addWidget", args: { type: "indicator" } },
      emptyConfig(),
      "page-1",
    );
    const widgetId = config.layout.items[0].id;
    config = applyClientOp(
      {
        op: "updateWidgetProps",
        args: { widgetId, props: { label: "Incidents ouverts", agg: 42, notARealProp: "x" } },
      },
      config,
      "page-1",
    );
    expect(config.layout.items[0].props).toEqual({
      dataSourceId: "",
      label: "Incidents ouverts",
      agg: "42",
      field: "",
    });
  });

  it("removeWidget removes the item by id", () => {
    let config = applyClientOp(
      { op: "addWidget", args: { type: "text" } },
      emptyConfig(),
      "page-1",
    );
    const widgetId = config.layout.items[0].id;
    config = applyClientOp({ op: "removeWidget", args: { widgetId } }, config, "page-1");
    expect(config.layout.items).toHaveLength(0);
  });

  it("addDataSource appends a new source, ignoring a duplicate id", () => {
    let config = applyClientOp(
      {
        op: "addDataSource",
        args: { id: "ds1", type: "features", service: "ogc", layer: "incidents" },
      },
      emptyConfig(),
      "page-1",
    );
    expect(config.dataSources).toEqual([
      { id: "ds1", type: "features", service: "ogc", layer: "incidents", query: {} },
    ]);
    config = applyClientOp(
      {
        op: "addDataSource",
        args: { id: "ds1", type: "features", service: "ogc", layer: "other" },
      },
      config,
      "page-1",
    );
    expect(config.dataSources).toHaveLength(1); // duplicate id ignored
  });

  it("setFilter updates an existing source's query", () => {
    let config = applyClientOp(
      {
        op: "addDataSource",
        args: { id: "ds1", type: "features", service: "ogc", layer: "incidents" },
      },
      emptyConfig(),
      "page-1",
    );
    config = applyClientOp(
      { op: "setFilter", args: { dataSourceId: "ds1", query: { status: "open" } } },
      config,
      "page-1",
    );
    expect(config.dataSources[0].query).toEqual({ status: "open" });
  });

  it("setFilter merges into the existing query instead of replacing it", () => {
    let config = applyClientOp(
      {
        op: "addDataSource",
        args: { id: "ds1", type: "statistics", service: "core", layer: "incidents" },
      },
      emptyConfig(),
      "page-1",
    );
    config = applyClientOp(
      {
        op: "setFilter",
        args: { dataSourceId: "ds1", query: { groupBy: "category", agg: "sum", field: "amount" } },
      },
      config,
      "page-1",
    );
    config = applyClientOp(
      { op: "setFilter", args: { dataSourceId: "ds1", query: { status: "active" } } },
      config,
      "page-1",
    );
    expect(config.dataSources[0].query).toEqual({
      groupBy: "category",
      agg: "sum",
      field: "amount",
      status: "active",
    });
  });

  it("an unknown op name is a no-op, never throws", () => {
    const config = emptyConfig();
    const result = applyClientOp({ op: "deleteEverything", args: {} }, config, "page-1");
    expect(result).toBe(config);
  });
});

describe("applyClientOp removeWidget messages", () => {
  beforeEach(() => {
    _resetRegistry();
    registerBuiltinWidgets();
  });
  it("prunes messages wired to the removed widget", () => {
    const c = emptyConfig();
    c.layout.items = [
      { id: "a", widget: "text", x: 0, y: 0, w: 1, h: 1, props: {} },
      { id: "b", widget: "text", x: 0, y: 0, w: 1, h: 1, props: {} },
    ];
    c.messages = [{ id: "m", from: "a", event: "e", to: "b", action: "x" }];
    const out = applyClientOp({ op: "removeWidget", args: { widgetId: "b" } }, c, "page-1");
    expect(out.messages).toEqual([]);
  });
});
