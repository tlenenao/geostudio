// SPDX-License-Identifier: Apache-2.0
// Parité AppRenderer (mode `preview`) / renderDocument (ADR 0042 § 6) : le même document rendu
// par les deux renderers donne le même arbre sémantique (rôles, noms, textes). Interaction hors
// sous-ensemble ignorée : un `button` de sélection (liste) est réduit à son texte.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, waitFor } from "@testing-library/react";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it, vi } from "vitest";
import { ItemClientProvider } from "../../api/ItemClientProvider";
import type { AppConfig, DataRecord, ItemClient, WidgetItem } from "../../api/types";
import { AppRenderer } from "../../builder/AppRenderer";
import { registerBuiltinWidgets } from "../../builder/widgets";
import { renderDocument, type DomManifest, type DomSourceState } from "./renderDocument";

vi.mock("../../auth/useAuth", () => ({
  useAuth: () => ({ isAuthenticated: true, username: "u", getAccessToken: () => "t" }),
}));

const CAPS = JSON.parse(
  readFileSync(
    join(__dirname, "../../../../core/app/configs/builtin_widget_capabilities.json"),
    "utf-8",
  ),
) as Record<string, Omit<DomManifest, "id" | "runtime">>;
const manifests: Record<string, DomManifest> = Object.fromEntries(
  Object.entries(CAPS).map(([id, c]) => [id, { ...c, id, runtime: { kind: "builtin" } }]),
);
registerBuiltinWidgets();

type Sem = string | { role: string; name?: string; children: Sem[] };

const IMPLICIT: Record<string, string> = {
  TABLE: "table",
  THEAD: "rowgroup",
  TBODY: "rowgroup",
  TR: "row",
  TH: "columnheader",
  TD: "cell",
  UL: "list",
  LI: "listitem",
  P: "paragraph",
  BUTTON: "button",
};

/** Arbre sémantique : éléments à rôle ou à nom gardés, le reste aplati, textes fusionnés. */
function sem(node: Node): Sem[] {
  if (node.nodeType === Node.TEXT_NODE) {
    const s = node.textContent?.trim();
    return s ? [s] : [];
  }
  if (!(node instanceof Element)) return [];
  const children = merge([...node.childNodes].flatMap(sem));
  const role = node.getAttribute("role") ?? IMPLICIT[node.tagName];
  const name = node.getAttribute("aria-label") ?? undefined;
  if (role === "button" || role === "presentation" || (!role && !name)) return children;
  return [{ role: role ?? "generic", ...(name ? { name } : {}), children }];
}

function merge(items: Sem[]): Sem[] {
  const out: Sem[] = [];
  for (const it of items) {
    const last = out[out.length - 1];
    if (typeof it === "string" && typeof last === "string") out[out.length - 1] = `${last} ${it}`;
    else out.push(it);
  }
  return out;
}

/** Côté DOM : l'enveloppe nommée par le manifeste n'existe pas côté React, on la retire. */
function domSem(host: Element): Sem[] {
  const [root, ...after] = [...host.children];
  const copy = root.cloneNode(true) as Element;
  copy.removeAttribute("aria-label");
  const head =
    root.getAttribute("role") === "region" ? [...copy.childNodes].flatMap(sem) : sem(copy);
  return merge([...head, ...after.flatMap(sem)]);
}

type Source = { records: DataRecord[]; error?: boolean; total?: number | null };

async function both(items: WidgetItem[], source: Source) {
  const config = {
    kind: "app",
    theme: {},
    messages: [],
    dataSources: [{ id: "s", type: "features", service: "x", layer: "l", query: {} }],
    layout: { type: "grid", breakpoints: {}, items },
  } as unknown as AppConfig;
  const client = {
    queryDataSource: source.error
      ? vi.fn().mockRejectedValue(new Error("boom"))
      : vi.fn().mockResolvedValue(source.records),
    ...(source.total != null && {
      queryDataSourcePage: vi
        .fn()
        .mockResolvedValue({ records: source.records, total: source.total }),
    }),
    featuresUrl: vi.fn().mockReturnValue(""),
  } as unknown as ItemClient;
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const { container, unmount } = render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client}>
        <AppRenderer config={config} mode="preview" />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  await waitFor(() => expect(container.querySelectorAll("[data-col]")).toHaveLength(items.length));
  await waitFor(() => expect(container.querySelector('[aria-busy="true"]')).toBeNull());
  // Chargement React terminé quand aucun indicateur de chargement ne reste.
  await waitFor(() => expect(container.textContent).not.toMatch(/Chargement/));
  // Écart connu côté React (zone B, builder/widgets/indicator.tsx) : la pastille de seuil porte
  // `aria-label` sans rôle (axe aria-prohibited-attr) ; le renderer DOM la déclare `img`. Retirer
  // cette normalisation quand le widget React aura `role="img"`.
  for (const dot of container.querySelectorAll("span[aria-label]:not([role])"))
    dot.setAttribute("role", "img");
  const react = [...container.querySelectorAll("[data-col]")].map((cell) => sem(cell));
  unmount();

  const dom = document.createElement("div");
  const state: DomSourceState = { records: source.records, total: source.total ?? null };
  if (source.error) state.error = true;
  renderDocument(dom, { layout: { items } }, { manifests, data: { s: state }, locale: "fr" });
  return { react, dom: [...dom.children].map(domSem), hosts: [...dom.children] };
}

const records: DataRecord[] = [
  { id: 1, properties: { nom: "Lyon", pop: 10 } },
  { id: 2, properties: { nom: "Nice", pop: 30 } },
];

function items(...ws: { widget: string; props: Record<string, unknown> }[]): WidgetItem[] {
  return ws.map((w, i) => ({ id: `w${i}`, x: 0, y: i, w: 4, h: 2, ...w }));
}

// Sous-ensemble du renderer DOM : un cas par type, plus les états de source.
const ALL = items(
  { widget: "text", props: { text: "Ville : {{nom}}", dataSourceId: "s" } },
  { widget: "text", props: { text: "Sans source" } },
  {
    widget: "indicator",
    props: { label: "Population", agg: "sum", field: "pop", dataSourceId: "s" },
  },
  {
    widget: "indicator",
    props: {
      label: "Max",
      agg: "max",
      field: "pop",
      dataSourceId: "s",
      criticalWhen: "record.value > 20",
    },
  },
  { widget: "indicator", props: { label: "Nombre", agg: "count", dataSourceId: "s" } },
  { widget: "table", props: { dataSourceId: "s", columns: [], pageSize: 10 } },
  {
    widget: "table",
    props: {
      dataSourceId: "s",
      columns: ["nom", { label: "Double", expr: "record.pop * 2" }],
      pageSize: 10,
    },
  },
  { widget: "list", props: { dataSourceId: "s", titleField: "nom" } },
  { widget: "list", props: { dataSourceId: "s" } },
  { widget: "table", props: { dataSourceId: "absente" } },
  { widget: "list", props: { dataSourceId: "absente" } },
);

describe("parité AppRenderer / renderDocument (arbre sémantique)", () => {
  it("données présentes : même arbre pour chaque widget du sous-ensemble", async () => {
    const { react, dom } = await both(ALL, { records });
    expect(dom).toEqual(react);
  });

  it("source vide : mêmes messages", async () => {
    const { react, dom } = await both(ALL, { records: [] });
    expect(dom).toEqual(react);
  });

  it("source en erreur : mêmes messages", async () => {
    const { react, dom } = await both(ALL, { records: [], error: true });
    expect(dom).toEqual(react);
  });

  it("total serveur au-delà des lignes chargées : même avis de troncature", async () => {
    const ws = items({ widget: "table", props: { dataSourceId: "s", pageSize: 10 } });
    const { react, dom } = await both(ws, { records, total: 50 });
    expect(dom).toEqual(react);
  });

  it("le renderer DOM porte le rôle et le nom déclarés par le manifeste", async () => {
    const { hosts } = await both(ALL, { records });
    ALL.forEach((item, i) => {
      const root = hosts[i].firstElementChild!;
      const m = manifests[item.widget];
      if (item.props.dataSourceId === "absente") expect(root.getAttribute("role")).toBe("region");
      else expect(root.getAttribute("role")).toBe(m.a11y.role);
      const named = m.a11y.labelProp ? String(item.props[m.a11y.labelProp] ?? "") : "";
      expect(root.getAttribute("aria-label")).toBe(named || m.label.fr);
    });
  });
});

describe("30 natifs : rendu DOM ou emplacement étiqueté, jamais autre chose", () => {
  const SUBSET = ["text", "indicator", "table", "list"];

  it("les 30 natifs sont couverts par le fichier de capacités", () => {
    expect(Object.keys(manifests)).toHaveLength(30);
  });

  it.each(Object.keys(CAPS))("%s", (type) => {
    const dom = document.createElement("div");
    renderDocument(
      dom,
      { layout: { items: items({ widget: type, props: {} }) } },
      { manifests, data: {}, locale: "fr" },
    );
    const supported = SUBSET.includes(type) && manifests[type].capabilities.effects.length === 0;
    if (supported) {
      expect(dom.firstElementChild!.tagName).toBe(`GS-DOM-${type.toUpperCase()}`);
    } else {
      expect(dom.children).toHaveLength(1);
      const note = dom.firstElementChild!;
      expect(note.getAttribute("role")).toBe("note");
      expect(note.textContent).toBe(`Composant non disponible : ${manifests[type].label.fr}`);
    }
  });
});
