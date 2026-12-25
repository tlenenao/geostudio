// SPDX-License-Identifier: Apache-2.0
import { describe, expect, it, vi } from "vitest";
import type { AppConfig, WidgetItem } from "../api/types";
import {
  chooseLiveRenderer,
  chooseRenderer,
  loadDomSources,
  renderDomExport,
} from "./chooseRenderer";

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
    expect(root.style.getPropertyValue("--gs-primary")).toBe("#ff0000");
  });

  it("look propre à l'app : data-look posé sur le conteneur, palette non masquée", async () => {
    const c = { ...config(SUBSET), theme: { colors: { primary: "#ff0000" } }, look: "nordique" };
    const client = { queryDataSource: vi.fn().mockResolvedValue(records(2)) };
    const root = document.createElement("div");
    await renderDomExport(root, c as AppConfig, client);
    expect(root.dataset.look).toBe("nordique");
    expect(root.style.getPropertyValue("--gs-primary")).toBe("");
    expect(root.style.getPropertyValue("--gs-font")).toBe("var(--gs-font-ui)");
    expect(root.style.fontFamily).toBe("var(--gs-font)");
    expect(document.documentElement.hasAttribute("data-look")).toBe(false);
  });

  it("source en erreur : message d'erreur du widget, pas de rejet", async () => {
    const client = { queryDataSource: vi.fn().mockRejectedValue(new Error("boom")) };
    const root = document.createElement("div");
    await renderDomExport(root, config([{ widget: "table" }]), client);
    expect(root.textContent).toContain("Erreur");
  });
});

describe("chooseLiveRenderer (P07 : intégration légère et rapports)", () => {
  const state = (n: number, total: number | null = n) => ({ records: records(n), total });

  it("avant lecture des sources : décision structurelle seule", () => {
    expect(chooseLiveRenderer(config(SUBSET))).toBe("dom");
    expect(chooseLiveRenderer(config([...SUBSET, { widget: "chart" }]))).toBe("react");
    expect(chooseLiveRenderer({ ...config(SUBSET), interactions: "auto" })).toBe("react");
  });

  it("table : lignes lues de la source vivante, pas de la config", () => {
    const c = config([{ widget: "table" }], {}, 0);
    expect(chooseLiveRenderer(c, { s: state(10) })).toBe("dom");
    expect(chooseLiveRenderer(c, { s: state(11) })).toBe("react");
  });

  it("source tronquée par le serveur (total > lignes lues) : AppRenderer (pagination serveur)", () => {
    const c = config([{ widget: "list" }], {}, 0);
    expect(chooseLiveRenderer(c, { s: state(3, 50) })).toBe("react");
    expect(chooseLiveRenderer(c, { s: state(3, null) })).toBe("dom");
  });

  it("rafraîchissement planifié ou fraîcheur lakehouse : AppRenderer", () => {
    const c = config(SUBSET);
    c.dataSources[0] = { ...c.dataSources[0], refreshSeconds: 30 };
    expect(chooseLiveRenderer(c)).toBe("react");
    c.dataSources[0] = { ...c.dataSources[0], refreshSeconds: undefined, live: true };
    expect(chooseLiveRenderer(c)).toBe("react");
    const lake = { s: { ...state(2), lake: { pending: true } } };
    expect(chooseLiveRenderer(config(SUBSET), lake)).toBe("react");
  });
});

describe("loadDomSources", () => {
  it("préfère queryDataSourcePage (total et fraîcheur), une source en erreur ne rejette pas", async () => {
    const c = config(SUBSET);
    c.dataSources.push({ ...c.dataSources[0], id: "t" });
    const client = {
      queryDataSource: vi.fn(),
      queryDataSourcePage: vi
        .fn()
        .mockResolvedValueOnce({ records: records(2), total: 9 })
        .mockRejectedValueOnce(new Error("boom")),
    };
    const data = await loadDomSources(c, client);
    expect(client.queryDataSource).not.toHaveBeenCalled();
    expect(data.s).toEqual({ records: records(2), total: 9 });
    expect(data.t).toEqual({ records: [], error: true });
  });
});
