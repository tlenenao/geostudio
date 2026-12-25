// SPDX-License-Identifier: Apache-2.0
// Parité AppRenderer (mode `preview`) / renderDocument (ADR 0042 § 6) : le même document rendu
// par les deux renderers donne le même arbre sémantique (rôles, noms, textes). Interaction hors
// sous-ensemble ignorée : un `button` de sélection (liste) est réduit à son texte.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, waitFor } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it, vi } from "vitest";
import { ItemClientProvider } from "../../api/ItemClientProvider";
import type { AppConfig, DataRecord, ItemClient, WidgetItem } from "../../api/types";
import { AppRenderer } from "../../builder/AppRenderer";
import { registerBuiltinWidgets } from "../../builder/widgets";
import { renderDocument, type DomManifest, type DomSourceState } from "./renderDocument";

// P06 : tracés hors jsdom (canvas, WebGL) remplacés des deux côtés par la même doublure ; l'arbre
// d'accessibilité (surface nommée, légende, tableau, avis) reste celui des deux renderers.
vi.mock("../../builder/echartsSetup", () => ({
  echarts: {
    init: () => ({ on() {}, setOption() {}, resize() {}, dispose() {} }),
  },
}));
vi.mock("maplibre-gl", async () => {
  const { MockMap } = await import("../../test/MockMaplibreMap");
  return { Map: MockMap, ScaleControl: class {}, setWorkerUrl: () => {} };
});
// Outils de mesure et de croquis : interaction hors sous-ensemble DOM, comme la sélection.
vi.mock("../../map/MapMeasureSketchToolbar", () => ({ MapMeasureSketchToolbar: () => null }));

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
// Morceaux différés déjà chargés : la parité ne dépend pas de la vitesse de la machine.
await Promise.all([import("../../map/MapView"), import("../../builder/widgets/MarkdownView")]);
// La case Radix mesure sa taille ; jsdom n'a pas ResizeObserver (stub local, piège 10).
vi.stubGlobal(
  "ResizeObserver",
  class {
    observe() {}
    unobserve() {}
    disconnect() {}
  },
);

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
  FORM: "form",
  SELECT: "combobox",
  OPTION: "option",
  A: "link",
};

function implicitRole(node: Element): string | undefined {
  if (node.tagName !== "INPUT") return IMPLICIT[node.tagName];
  const type = node.getAttribute("type");
  return type === "checkbox" ? "checkbox" : type === "number" ? "spinbutton" : "textbox";
}

/** Arbre sémantique : éléments à rôle ou à nom gardés, le reste aplati, textes fusionnés. */
function sem(node: Node): Sem[] {
  if (node.nodeType === Node.TEXT_NODE) {
    const s = node.textContent?.trim();
    return s ? [s] : [];
  }
  if (!(node instanceof Element)) return [];
  // Hors de l'arbre d'accessibilité (champ non pertinent, entrée miroir d'une case Radix).
  if (node.hasAttribute("hidden") || node.getAttribute("aria-hidden") === "true") return [];
  const children = merge([...node.childNodes].flatMap(sem));
  const role = node.getAttribute("role") ?? implicitRole(node);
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

type Act = (root: HTMLElement) => Promise<void>;

async function both(items: WidgetItem[], source: Source, act?: Act) {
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
    // La carte React dessine la source par URL (légende, avis) ; le DOM, par ses lignes.
    featuresUrl: vi.fn().mockReturnValue("https://core.test/collections/l/items"),
    // Formulaire : sans schéma (pas de domaines), écriture permise, instance en écriture.
    getCollectionSchema: vi.fn().mockRejectedValue(new Error("absent")),
    getCollectionPermission: vi.fn().mockResolvedValue(true),
    getInstanceInfo: vi.fn().mockResolvedValue({ readOnly: false }),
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
  if (act) await act(container);
  const react = [...container.querySelectorAll("[data-col]")].map((cell) => sem(cell));
  unmount();

  const dom = document.createElement("div");
  const state: DomSourceState = { records: source.records, total: source.total ?? null };
  if (source.error) state.error = true;
  document.body.append(dom);
  renderDocument(
    dom,
    { layout: { items } },
    {
      manifests,
      data: { s: state },
      locale: "fr",
      effects: { writeFeatures: vi.fn(), openUrl: vi.fn() },
    },
  );
  if (act) await act(dom);
  dom.remove();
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

// P05 (ADR 0042 § 8) : widgets à effet sous la même porte de parité.
const FIELDS = [
  { name: "nom", type: "string", label: "Nom", order: 0, hidden: false, required: true },
  { name: "pop", type: "integer", label: "Pop", order: 1, hidden: false, required: false },
  { name: "ok", type: "boolean", label: "Vérifié", order: 2, hidden: false, required: false },
  { name: "jour", type: "date", label: "Jour", order: 3, hidden: false, required: false },
  {
    name: "etat",
    type: "enum",
    label: "État",
    order: 4,
    hidden: false,
    required: true,
    values: ["a", "b"],
    hint: "Choisir",
  },
  {
    name: "motif",
    type: "string",
    label: "Motif",
    order: 5,
    hidden: false,
    required: false,
    visibleWhen: "ok == true",
  },
];
const EFFECTFUL = items(
  { widget: "button", props: { label: "Site", href: "https://ex.org" } },
  { widget: "form", props: { dataSourceId: "s", fields: FIELDS, submitLabel: "Créer" } },
);

describe("parité des widgets à effet (formulaire, bouton)", () => {
  it("rendu initial : même arbre", async () => {
    const { react, dom } = await both(EFFECTFUL, { records });
    expect(dom).toEqual(react);
  });

  it("envoi d'un formulaire invalide : même résumé, mêmes erreurs par champ", async () => {
    const submit: Act = async (root) => {
      const user = userEvent.setup();
      await user.click(root.querySelector('button[type="submit"]')!);
      await waitFor(() => expect(root.querySelector('[role="alert"]')).not.toBeNull());
    };
    const { react, dom } = await both(EFFECTFUL, { records }, submit);
    expect(dom).toEqual(react);
  });

  it("le renderer DOM porte le rôle et le nom déclarés par le manifeste", async () => {
    const { hosts } = await both(EFFECTFUL, { records });
    expect(hosts.map((h) => h.firstElementChild!.getAttribute("role"))).toEqual(["button", "form"]);
    expect(hosts.map((h) => h.firstElementChild!.getAttribute("aria-label"))).toEqual([
      "Site",
      "Formulaire",
    ]);
  });
});

// P06 (ADR 0042 § 8) : graphique et carte sous la même porte de parité.
const VISUAL = items(
  {
    widget: "chart",
    props: { dataSourceId: "s", title: "Pop", categoryField: "nom", valueField: "pop" },
  },
  { widget: "chart", props: { dataSourceId: "s", chartType: "pie", categoryField: "nom" } },
  { widget: "chart", props: { dataSourceId: "s", chartType: "gauge", valueField: "pop" } },
  { widget: "map", props: { dataSourceId: "s" } },
  { widget: "map", props: { center: [4.8, 45.7], zoom: 9 } },
);
const geoRecords: DataRecord[] = records.map((r, i) => ({
  ...r,
  geometry: { type: "Point", coordinates: [4 + i, 45] },
}));
// Le graphique React est chargé à la demande : attendre ses surfaces.
const surfaces: Act = async (root) => {
  await waitFor(() => expect(root.querySelectorAll('[role="img"]')).toHaveLength(3));
};

describe("parité du graphique et de la carte", () => {
  it("données présentes : même arbre (surface nommée, bascule du tableau, légende)", async () => {
    const { react, dom } = await both(VISUAL, { records: geoRecords }, surfaces);
    expect(dom).toEqual(react);
  });

  it("tableau du graphique ouvert : mêmes en-têtes et mêmes lignes", async () => {
    const open: Act = async (root) => {
      await surfaces(root);
      const user = userEvent.setup();
      for (const b of root.querySelectorAll("button[aria-controls]")) await user.click(b);
      await waitFor(() => expect(root.querySelector("caption")).not.toBeNull());
    };
    const { react, dom } = await both(VISUAL, { records: geoRecords }, open);
    expect(dom).toEqual(react);
  });

  it("échantillon (total serveur au-delà des lignes) : même avis", async () => {
    const { react, dom } = await both(VISUAL, { records: geoRecords, total: 50 }, surfaces);
    expect(dom).toEqual(react);
  });

  it("source vide ou en erreur : mêmes messages", async () => {
    const ws = items(
      { widget: "chart", props: { dataSourceId: "s", categoryField: "nom" } },
      { widget: "map", props: { dataSourceId: "s" } },
    );
    for (const source of [{ records: [] }, { records: [], error: true }]) {
      const { react, dom } = await both(ws, source);
      expect(dom).toEqual(react);
    }
  });
});

describe("30 natifs : rendu DOM ou emplacement étiqueté, jamais autre chose", () => {
  const SUBSET = ["text", "indicator", "table", "list", "button", "form", "chart", "map"];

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
    // Sans effet fourni par l'hôte : seuls les natifs sans effet sont rendus.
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
