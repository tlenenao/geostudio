// SPDX-License-Identifier: Apache-2.0
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import "../../i18n/domains/widgets";
import { renderDocument, type DomDocument, type DomManifest } from "./renderDocument";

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
        { widget: "map", props: {} },
        { widget: "acme.x", props: {} },
        { widget: "text", props: { text: "x" } },
      ),
      { manifests: effectful, data: {}, locale: "en" },
    );
    const notes = [...container.querySelectorAll('[role="note"]')].map((n) => n.textContent);
    expect(notes).toEqual([
      "Composant non disponible : Map",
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
