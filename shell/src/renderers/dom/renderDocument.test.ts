// SPDX-License-Identifier: Apache-2.0
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { userEvent } from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import "../../i18n/domains/widgets";
import { renderDocument, type DomDocument, type DomManifest } from "./renderDocument";

// Tracés chargés à la demande (canvas/WebGL absents de jsdom) : on observe les appels.
const charts = vi.hoisted(() => [] as { el: Element; option: Record<string, unknown> }[]);
vi.mock("../../builder/echartsSetup", () => ({
  echarts: {
    init: (el: Element) => ({
      setOption: (option: Record<string, unknown>) => charts.push({ el, option }),
      resize: () => {},
      dispose: () => {},
    }),
  },
}));
const maps = vi.hoisted(
  () => [] as { el: Element; props: Record<string, unknown>; records: unknown[] }[],
);
vi.mock("./mapSurface", () => ({
  mountMap: (el: Element, props: Record<string, unknown>, records: unknown[]) =>
    maps.push({ el, props, records }),
}));

// Manifestes natifs réels (ADR 0042 § 4) : capacités lues dans le fichier de données du cœur.
const CAPS = JSON.parse(
  readFileSync(
    join(__dirname, "../../../../core/app/configs/builtin_widget_capabilities.json"),
    "utf-8",
  ),
) as Record<string, Omit<DomManifest, "id" | "runtime">>;
const manifests: Record<string, DomManifest> = Object.fromEntries(
  Object.entries(CAPS).map(([id, c]) => [id, { ...c, id, runtime: { kind: "builtin" } }]),
);

function doc(...items: { widget: string; props: Record<string, unknown> }[]): DomDocument {
  return {
    kind: "dashboard",
    pages: [
      {
        id: "p1",
        name: "P",
        layout: {
          type: "grid",
          breakpoints: {},
          items: items.map((it, i) => ({ id: `w${i}`, x: 0, y: i, w: 4, h: 2, ...it })),
        },
      },
    ],
  };
}

const records = [
  { id: 1, properties: { nom: "Lyon", pop: 10 } },
  { id: 2, properties: { nom: "<b>Nice</b>", pop: 30 } },
];

function render(d: DomDocument, data = {}) {
  const container = document.createElement("div");
  renderDocument(container, d, { manifests, data, locale: "fr" });
  return container;
}

describe("renderDocument (DOM sans framework, ADR 0042 § 6)", () => {
  it("rend un texte interpolé dans un custom element gs-dom-text, rôle et nom du manifeste", () => {
    const c = render(
      doc({ widget: "text", props: { text: "Ville : {{nom}}", dataSourceId: "s" } }),
      {
        s: { records },
      },
    );
    const host = c.querySelector("gs-dom-text")!;
    expect(host).not.toBeNull();
    expect(host.shadowRoot).toBeNull();
    const region = host.querySelector('[role="region"]')!;
    expect(region.getAttribute("aria-label")).toBe("Texte");
    expect(region.textContent).toBe("Ville : Lyon");
  });

  it("indicateur : agrégat, libellé de labelProp, seuil CEL", () => {
    const c = render(
      doc({
        widget: "indicator",
        props: {
          label: "Population",
          agg: "sum",
          field: "pop",
          dataSourceId: "s",
          criticalWhen: "record.value > 20",
        },
      }),
      { s: { records } },
    );
    const region = c.querySelector('gs-dom-indicator [role="region"]')!;
    expect(region.getAttribute("aria-label")).toBe("Population");
    expect(region.textContent).toContain("40");
    expect(region.querySelector('[aria-label="Seuil critique atteint"]')).not.toBeNull();
  });

  it("indicateur count : total serveur prioritaire", () => {
    const c = render(
      doc({ widget: "indicator", props: { label: "N", agg: "count", dataSourceId: "s" } }),
      {
        s: { records, total: 99 },
      },
    );
    expect(c.querySelector("gs-dom-indicator")!.textContent).toContain("99");
  });

  // V1 / #275 : 0 widget affichant un agrégat partiel sans badge. Le renderer DOM ne lit pas de
  // données (pas de bascule serveur) : la somme d'une page tronquée porte l'avis d'échantillon.
  it.each(["sum", "avg", "min", "max"])("indicateur %s sur page tronquée : badge", (agg) => {
    const c = render(
      doc({ widget: "indicator", props: { label: "P", agg, field: "pop", dataSourceId: "s" } }),
      { s: { records, total: 99 } },
    );
    const badge = c.querySelector('gs-dom-indicator [role="status"]');
    expect(badge?.textContent).toBe("Échantillon : 2 sur 99");
  });

  it("indicateur sans badge si la page est complète ou si l'agrégat est count", () => {
    const c = render(
      doc(
        { widget: "indicator", props: { label: "A", agg: "sum", field: "pop", dataSourceId: "s" } },
        { widget: "indicator", props: { label: "N", agg: "count", dataSourceId: "t" } },
      ),
      { s: { records, total: 2 }, t: { records, total: 99 } },
    );
    expect(c.querySelector('[role="status"]')).toBeNull();
  });

  it("table : en-têtes, colonne calculée, première page, texte jamais interprété en HTML", () => {
    const c = render(
      doc({
        widget: "table",
        props: {
          dataSourceId: "s",
          pageSize: 1,
          columns: ["nom", { label: "Double", expr: "record.pop * 2" }],
        },
      }),
      { s: { records: [...records].reverse() } },
    );
    const table = c.querySelector("gs-dom-table table")!;
    expect(table.getAttribute("aria-label")).toBe("Table");
    expect([...table.querySelectorAll("th")].map((th) => th.textContent)).toEqual([
      "nom",
      "Double",
    ]);
    const cells = [...table.querySelectorAll("tbody td")].map((td) => td.textContent);
    expect(cells).toEqual(["<b>Nice</b>", "60"]);
    expect(table.querySelector("b")).toBeNull();
  });

  it("liste : un élément par enregistrement, champ titre", () => {
    const c = render(doc({ widget: "list", props: { dataSourceId: "s", titleField: "nom" } }), {
      s: { records },
    });
    const ul = c.querySelector("gs-dom-list ul")!;
    expect(ul.getAttribute("aria-label")).toBe("Liste");
    expect([...ul.querySelectorAll("li")].map((li) => li.textContent)).toEqual([
      "Lyon",
      "<b>Nice</b>",
    ]);
  });

  it("états : source introuvable, erreur, aucune donnée", () => {
    const c = render(
      doc(
        { widget: "list", props: { dataSourceId: "absent" } },
        { widget: "table", props: { dataSourceId: "e" } },
        { widget: "list", props: { dataSourceId: "v" } },
      ),
      { e: { records: [], error: true }, v: { records: [] } },
    );
    const text = c.textContent!;
    expect(text).toContain("Source de données introuvable");
    expect(text).toContain("Erreur de données");
    expect(text).toContain("Aucune donnée");
  });

  it("type hors sous-ensemble, inconnu ou à effet : emplacement étiqueté, rien d'autre", () => {
    const effectful: Record<string, DomManifest> = {
      ...manifests,
      text: {
        ...manifests.text,
        capabilities: { ...manifests.text.capabilities, effects: ["openUrl"] },
      },
    };
    const container = document.createElement("div");
    renderDocument(
      container,
      doc(
        { widget: "gallery", props: {} },
        { widget: "acme.x", props: {} },
        { widget: "text", props: { text: "x" } },
      ),
      { manifests: effectful, data: {}, locale: "en" },
    );
    const notes = [...container.querySelectorAll('[role="note"]')].map((n) => n.textContent);
    expect(notes).toEqual([
      "Composant non disponible : Gallery",
      "Composant non disponible : acme.x",
      "Composant non disponible : Text",
    ]);
    expect(container.querySelector("gs-dom-text")).toBeNull();
  });

  it("rendu idempotent : remplace le contenu précédent du conteneur", () => {
    const container = document.createElement("div");
    const d = doc({ widget: "text", props: { text: "a" } });
    renderDocument(container, d, { manifests, data: {}, locale: "fr" });
    renderDocument(container, d, { manifests, data: {}, locale: "fr" });
    expect(container.querySelectorAll("gs-dom-text")).toHaveLength(1);
  });
});

// P05 (ADR 0042 § 8) : widgets à effet, rendus seulement si l'hôte fournit chaque effet déclaré.
describe("renderDocument, grille (rendu de rapport)", () => {
  const twoSideBySide: DomDocument = {
    layout: {
      items: [
        { id: "b", widget: "text", x: 6, y: 0, w: 6, h: 2, props: { text: "B" } },
        { id: "a", widget: "text", x: 0, y: 0, w: 6, h: 3, props: { text: "A" } },
      ],
    },
  };

  it("grid : 12 colonnes, x/w/y/h de chaque widget respectés, ordre de lecture y puis x", () => {
    const c = document.createElement("div");
    renderDocument(c, twoSideBySide, { manifests, data: {}, locale: "fr", grid: true });
    expect(c.style.display).toBe("grid");
    expect(c.style.gridTemplateColumns).toBe("repeat(12, 1fr)");
    const [a, b] = [...c.children] as HTMLElement[];
    expect(a.textContent).toBe("A");
    expect(a.style.gridColumn).toBe("1 / span 6");
    expect(a.style.gridRow).toBe("1 / span 3");
    expect(b.style.gridColumn).toBe("7 / span 6");
    expect(b.style.gridRow).toBe("1 / span 2");
  });

  it("sans grid (export statique, intégration) : pile d'une colonne, aucun placement", () => {
    const c = render(twoSideBySide);
    expect(c.style.display).toBe("");
    expect((c.children[0] as HTMLElement).style.gridColumn).toBe("");
  });
});

describe("renderDocument, widgets à effet", () => {
  const FIELDS = [
    { name: "nom", type: "string", label: "Nom", order: 0, hidden: false, required: true },
    {
      name: "pop",
      type: "integer",
      label: "Pop",
      order: 1,
      hidden: false,
      required: false,
      min: 0,
    },
    { name: "ok", type: "boolean", label: "Vérifié", order: 2, hidden: false, required: false },
    {
      name: "motif",
      type: "string",
      label: "Motif",
      order: 3,
      hidden: false,
      required: false,
      visibleWhen: "ok == true",
    },
    { name: "secret", type: "string", label: "Caché", order: 4, hidden: true, required: false },
  ];
  const form = {
    widget: "form",
    props: { dataSourceId: "s", fields: FIELDS, submitLabel: "Créer" },
  };

  function mount(d: DomDocument, effects: Record<string, unknown>) {
    const container = document.createElement("div");
    document.body.replaceChildren(container);
    renderDocument(container, d, { manifests, data: {}, locale: "fr", effects });
    return container;
  }

  it("sans l'effet déclaré fourni par l'hôte : emplacement étiqueté (échec fermé)", () => {
    const c = mount(doc(form, { widget: "button", props: { label: "Go" } }), {
      openUrl: vi.fn(),
    });
    const notes = [...c.querySelectorAll('[role="note"]')].map((n) => n.textContent);
    expect(notes).toEqual(["Composant non disponible : Formulaire"]);
    expect(c.querySelector("gs-dom-button button")?.textContent).toBe("Go");
  });

  it("formulaire hors sous-ensemble DOM (géométrie, pièce jointe, mobile) : emplacement étiqueté", () => {
    const writeFeatures = vi.fn();
    const c = mount(
      doc(
        { widget: "form", props: { dataSourceId: "s", fields: FIELDS, geometryType: "Point" } },
        {
          widget: "form",
          props: {
            dataSourceId: "s",
            fields: [{ name: "f", type: "attachment", label: "F", order: 0, hidden: false }],
          },
        },
        { widget: "form", props: { dataSourceId: "s", fields: FIELDS, mobile: true } },
        { widget: "form", props: { fields: FIELDS } },
      ),
      { writeFeatures },
    );
    expect(c.querySelectorAll('[role="note"]')).toHaveLength(4);
    expect(c.querySelector("form")).toBeNull();
  });

  it("bouton : ouvre seulement une URL sûre, par l'effet de l'hôte", async () => {
    const openUrl = vi.fn();
    const c = mount(
      doc(
        { widget: "button", props: { label: "Site", href: "https://ex.org" } },
        { widget: "button", props: { label: "Piège", href: "javascript:alert(1)" } },
      ),
      { openUrl },
    );
    const [ok, bad] = [...c.querySelectorAll("button")];
    expect(ok.getAttribute("aria-label")).toBe("Site");
    const user = userEvent.setup();
    await user.click(ok);
    await user.click(bad);
    expect(openUrl.mock.calls).toEqual([["https://ex.org"]]);
  });

  it("un effet fourni par l'hôte mais non déclaré par le manifeste n'est jamais servi", async () => {
    const openUrl = vi.fn();
    const container = document.createElement("div");
    document.body.replaceChildren(container);
    const undeclared = {
      ...manifests,
      button: {
        ...manifests.button,
        capabilities: { ...manifests.button.capabilities, effects: [] },
      },
    };
    renderDocument(
      container,
      doc({ widget: "button", props: { label: "Site", href: "https://ex.org" } }),
      {
        manifests: undeclared,
        data: {},
        locale: "fr",
        effects: { openUrl },
      },
    );
    await userEvent.setup().click(container.querySelector("button")!);
    expect(openUrl).not.toHaveBeenCalled();
  });

  it("formulaire : champs, pertinence, validation, envoi par l'effet puis remise à zéro", async () => {
    const writeFeatures = vi.fn().mockResolvedValue(undefined);
    const c = mount(doc(form), { writeFeatures });
    const f = c.querySelector("gs-dom-form form")!;
    expect(f.getAttribute("role")).toBe("form");
    expect(f.getAttribute("aria-label")).toBe("Formulaire");
    expect(c.querySelector("#field-secret")).toBeNull();
    const motif = c.querySelector("#field-motif")!.closest("label")!;
    expect(motif.hidden).toBe(true);
    const user = userEvent.setup();

    await user.click(c.querySelector('button[type="submit"]')!);
    expect(writeFeatures).not.toHaveBeenCalled();
    const alert = c.querySelector('[role="alert"]')!;
    expect(alert.getAttribute("aria-label")).toBe("1 champ à corriger");
    expect(document.activeElement?.id).toBe("field-nom");
    expect(c.querySelector("#field-nom")!.getAttribute("aria-invalid")).toBe("true");

    await user.type(c.querySelector("#field-nom")!, "Lyon");
    await user.type(c.querySelector("#field-pop")!, "12");
    await user.click(c.querySelector("#field-ok")!);
    expect(motif.hidden).toBe(false);
    await user.click(c.querySelector('button[type="submit"]')!);
    expect(writeFeatures).toHaveBeenCalledTimes(1);
    const [input] = writeFeatures.mock.calls[0] as [Record<string, unknown>];
    expect(input).toMatchObject({
      dataSourceId: "s",
      feature: { type: "Feature", properties: { nom: "Lyon", pop: 12, ok: true }, geometry: null },
    });
    expect(typeof input.idempotencyKey).toBe("string");
    await vi.waitFor(() =>
      expect((c.querySelector("#field-nom") as HTMLInputElement).value).toBe(""),
    );
    expect(c.querySelector('[role="alert"]')).toBeNull();
  });

  it("formulaire : erreurs serveur par champ, sinon message générique ; clé conservée", async () => {
    const writeFeatures = vi
      .fn()
      .mockRejectedValueOnce({ errors: [{ field: "nom", message: "déjà pris" }] })
      .mockRejectedValueOnce(new Error("boom"));
    const c = mount(doc(form), { writeFeatures });
    const user = userEvent.setup();
    await user.type(c.querySelector("#field-nom")!, "Lyon");
    await user.click(c.querySelector('button[type="submit"]')!);
    await vi.waitFor(() => expect(c.textContent).toContain("déjà pris"));
    expect(document.activeElement?.id).toBe("field-nom");
    await user.click(c.querySelector('button[type="submit"]')!);
    await vi.waitFor(() => expect(c.textContent).toContain("Échec de l'enregistrement."));
    const keys = writeFeatures.mock.calls.map(
      (call) => (call[0] as { idempotencyKey: string }).idempotencyKey,
    );
    expect(keys[0]).toBe(keys[1]);
  });
});

// P06 (ADR 0042 § 8) : graphique et carte, sans React.
describe("renderDocument, graphique et carte", () => {
  it("graphique : surface nommée, tracé ECharts de l'option du widget, tableau à la demande", async () => {
    vi.stubGlobal(
      "ResizeObserver",
      class {
        observe() {}
        disconnect() {}
      },
    );
    charts.length = 0;
    const container = render(
      doc({
        widget: "chart",
        props: { dataSourceId: "s", title: "Pop", categoryField: "nom", valueField: "pop" },
      }),
      { s: { records } },
    );
    const root = container.querySelector("gs-dom-chart")!.firstElementChild!;
    expect(root.getAttribute("role")).toBe("region");
    expect(root.getAttribute("aria-label")).toBe("Pop");
    const surface = root.querySelector('[role="img"]')!;
    expect(surface.getAttribute("aria-label")).toBe("Graphique de type bar, 1 séries");
    await vi.waitFor(() => expect(charts).toHaveLength(1));
    expect(charts[0].el).toBe(surface);
    expect(charts[0].option.aria).toEqual({ enabled: true, decal: { show: true } });
    const toggle = root.querySelector("button")!;
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    const panel = container.querySelector(`#${toggle.getAttribute("aria-controls")}`)!;
    expect(panel.hasAttribute("hidden")).toBe(true);
    await userEvent.setup().click(toggle);
    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    expect(toggle.textContent).toBe("Masquer le tableau");
    const cells = [...panel.querySelectorAll("th, td")].map((c) => c.textContent);
    expect(cells).toContain("Lyon");
    expect(cells).toContain("30");
    // Le libellé HTML d'une catégorie reste du texte.
    expect(panel.querySelector("b")).toBeNull();
    vi.unstubAllGlobals();
  });

  it("graphique : états de source et comparaison de périodes hors sous-ensemble", () => {
    const container = render(
      doc(
        { widget: "chart", props: { dataSourceId: "v" } },
        { widget: "chart", props: { dataSourceId: "e" } },
        { widget: "chart", props: { dataSourceId: "s", chartType: "line", compareEnabled: true } },
      ),
      { v: { records: [] }, e: { records: [], error: true }, s: { records } },
    );
    expect([...container.children].map((c) => c.textContent)).toEqual([
      "Aucune donnée",
      "Erreur de données",
      "Composant non disponible : Graphique",
    ]);
  });

  it("carte : surface montée avec les enregistrements de l'hôte, légende, avis d'échantillon", async () => {
    maps.length = 0;
    const geo = [
      { id: 1, properties: { nom: "Lyon" }, geometry: { type: "Point", coordinates: [4.8, 45.7] } },
    ];
    const container = render(doc({ widget: "map", props: { dataSourceId: "s", zoom: 7 } }), {
      s: { records: geo, total: 40 },
    });
    const root = container.querySelector("gs-dom-map")!.firstElementChild!;
    expect(root.getAttribute("role")).toBe("region");
    expect(root.getAttribute("aria-label")).toBe("Carte");
    expect([...root.querySelectorAll("li")].map((l) => l.textContent)).toEqual(["Données"]);
    expect(root.querySelector('[role="status"]')!.textContent).toBe("Échantillon : 1 sur 40");
    await vi.waitFor(() => expect(maps).toHaveLength(1));
    expect(maps[0].el.parentElement).toBe(root);
    expect(maps[0].records).toEqual(geo);
    expect(maps[0].props.zoom).toBe(7);
  });

  it("carte : erreur de source, et carte référencée, couches, symbologie ou popup hors sous-ensemble", () => {
    const container = render(
      doc(
        { widget: "map", props: { dataSourceId: "e" } },
        { widget: "map", props: { mapItemId: "m1" } },
        { widget: "map", props: { layers: [{ id: "l" }] } },
        { widget: "map", props: { symbology: { color: {} } } },
        { widget: "map", props: { popup: { fields: [] } } },
        { widget: "map", props: { terrain: { exaggeration: 1 } } },
      ),
      { e: { records: [], error: true } },
    );
    const texts = [...container.children].map((c) => c.textContent);
    expect(texts[0]).toBe("Erreur de données");
    expect(texts.slice(1)).toEqual(Array(5).fill("Composant non disponible : Carte"));
  });
});
