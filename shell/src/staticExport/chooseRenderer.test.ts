// SPDX-License-Identifier: Apache-2.0
import { describe, expect, it, vi } from "vitest";
import type { AppConfig, WidgetItem } from "../api/types";
import { chooseRenderer, renderDomExport } from "./chooseRenderer";

const records = (n: number) =>
  Array.from({ length: n }, (_, i) => ({ id: i, properties: { nom: `v${i}` } }));

function config(
  widgets: { widget: string; props?: Record<string, unknown> }[],
  extra: Partial<AppConfig> = {},
  rows = 2,
): AppConfig {
  const items: WidgetItem[] = widgets.map((w, i) => ({
    id: `w${i}`,
    x: 0,
    y: i,
    w: 4,
    h: 2,
    props: { dataSourceId: "s", ...w.props },
    widget: w.widget,
  }));
  return {
    kind: "app",
    theme: {},
    messages: [],
    dataSources: [
      { id: "s", type: "static", service: "core", layer: "", query: { records: records(rows) } },
    ],
    layout: { type: "grid", breakpoints: {}, items },
    ...extra,
  } as unknown as AppConfig;
}

const SUBSET = [
  { widget: "text" },
  { widget: "indicator" },
  { widget: "table" },
  { widget: "list" },
];

describe("chooseRenderer (ADR 0042 § 6, export statique)", () => {
  it("tous les widgets dans le sous-ensemble, mode Statique : renderer DOM", () => {
    expect(chooseRenderer(config(SUBSET), false)).toBe("dom");
  });

  it("page unique déclarée : renderer DOM", () => {
    const c = config(SUBSET);
    const one = { ...c, pages: [{ id: "p", name: "P", onEnter: [], layout: c.layout }] };
    expect(chooseRenderer(one as AppConfig, false)).toBe("dom");
  });

  it.each(["map", "chart", "form", "button", "tabs", "inconnu"])(
    "un widget %s hors sous-ensemble : AppRenderer",
    (widget) => {
      expect(chooseRenderer(config([...SUBSET, { widget }]), false)).toBe("react");
    },
  );

  it("mode Connecté : AppRenderer (données vivantes, pagination serveur)", () => {
    expect(chooseRenderer(config(SUBSET), true)).toBe("react");
  });

  it("plusieurs pages ou mode récit : AppRenderer (navigation)", () => {
    const c = config(SUBSET);
    const page = { id: "p", name: "P", onEnter: [], layout: c.layout };
    expect(chooseRenderer({ ...c, pages: [page, { ...page, id: "q" }] }, false)).toBe("react");
    expect(chooseRenderer({ ...c, navigationMode: "story" }, false)).toBe("react");
  });

  it("variables, messages ou interactions auto : AppRenderer (comportement hors DOM)", () => {
    const c = config(SUBSET);
    const variable = { id: "v", name: "v", type: "string", default: "" };
    expect(chooseRenderer({ ...c, variables: [variable] } as unknown as AppConfig, false)).toBe(
      "react",
    );
    const message = { id: "m", source: "w2", event: "itemSelected", actions: [] };
    expect(chooseRenderer({ ...c, messages: [message] } as unknown as AppConfig, false)).toBe(
      "react",
    );
    expect(chooseRenderer({ ...c, interactions: "auto" }, false)).toBe("react");
  });

  it("table de plus de lignes que sa page : AppRenderer (pagination absente du DOM)", () => {
    expect(chooseRenderer(config([{ widget: "table" }], {}, 10), false)).toBe("dom");
    expect(chooseRenderer(config([{ widget: "table" }], {}, 11), false)).toBe("react");
    const big = config([{ widget: "table", props: { pageSize: 25 } }], {}, 25);
    expect(chooseRenderer(big, false)).toBe("dom");
  });

  it("document vide : renderer DOM (rien à rendre, rien à perdre)", () => {
    expect(chooseRenderer(config([]), false)).toBe("dom");
  });

  it.each(["false", "record.statut == 'actif'"])(
    "widget à visibleWhen %s : AppRenderer (visibilité évaluée par WidgetHost)",
    (visibleWhen) => {
      const c = config(SUBSET);
      c.layout.items[0] = { ...c.layout.items[0], visibleWhen } as WidgetItem;
      expect(chooseRenderer(c, false)).toBe("react");
    },
  );

  it.each([
    ["text", { text: { $expr: "record.nom" } }],
    ["indicator", { label: { $expr: "'Total'" } }],
    ["table", { pageSize: { $expr: "20" } }],
    ["list", { style: { color: { $expr: "'red'" } } }],
    ["indicator", { metrics: [{ agg: { $expr: "'sum'" } }] }],
  ])("liaison CEL dans les props d'un %s : AppRenderer", (widget, props) => {
    expect(chooseRenderer(config([...SUBSET, { widget, props }]), false)).toBe("react");
  });
});

describe("renderDomExport", () => {
  it("rend chaque widget par un élément gs-dom-*, sources lues par le client, thème appliqué", async () => {
    const c = { ...config(SUBSET), theme: { colors: { primary: "#ff0000" } } } as AppConfig;
    const client = { queryDataSource: vi.fn().mockResolvedValue(records(2)) };
    const root = document.createElement("div");
    await renderDomExport(root, c, client);
    expect([...root.children].map((e) => e.tagName)).toEqual([
      "GS-DOM-TEXT",
      "GS-DOM-INDICATOR",
      "GS-DOM-TABLE",
      "GS-DOM-LIST",
    ]);
    expect(client.queryDataSource).toHaveBeenCalledWith(c.dataSources[0]);
    expect(root.querySelectorAll("li")).toHaveLength(2);
    expect(root.style.getPropertyValue("--gs-color-primary")).toBe("#ff0000");
  });

  it("source en erreur : message d'erreur du widget, pas de rejet", async () => {
    const client = { queryDataSource: vi.fn().mockRejectedValue(new Error("boom")) };
    const root = document.createElement("div");
    await renderDomExport(root, config([{ widget: "table" }]), client);
    expect(root.textContent).toContain("Erreur");
  });
});
