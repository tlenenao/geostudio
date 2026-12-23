// SPDX-License-Identifier: Apache-2.0
// Audit a11y du renderer DOM (ADR 0042 § 7 : « reprend le rôle et le nom déclarés et passe le même
// audit axe ») : moteur axe-core de `a11y-audit.spec.ts`, même seuil (critical/serious bloquants),
// et parcours clavier. jsdom ne calcule pas les couleurs : le contraste reste à l'E2E.
import axe from "axe-core";
import { userEvent } from "@testing-library/user-event";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { afterEach, describe, expect, it, vi } from "vitest";
import { renderDocument, type DomDocument, type DomManifest } from "./renderDocument";

// Tracés (canvas, WebGL) hors jsdom : l'audit porte sur l'arbre que le renderer construit.
vi.mock("../../builder/echartsSetup", () => ({
  echarts: { init: () => ({ setOption() {}, resize() {}, dispose() {} }) },
}));
vi.mock("./mapSurface", () => ({ mountMap: () => {} }));
vi.stubGlobal(
  "ResizeObserver",
  class {
    observe() {}
    disconnect() {}
  },
);

const CAPS = JSON.parse(
  readFileSync(
    join(__dirname, "../../../../core/app/configs/builtin_widget_capabilities.json"),
    "utf-8",
  ),
) as Record<string, Omit<DomManifest, "id" | "runtime">>;
const manifests: Record<string, DomManifest> = Object.fromEntries(
  Object.entries(CAPS).map(([id, c]) => [id, { ...c, id, runtime: { kind: "builtin" } }]),
);

const records = [
  { id: 1, properties: { nom: "Lyon", pop: 10 } },
  { id: 2, properties: { nom: "Nice", pop: 30 } },
];

// Tous les chemins de rendu : chaque widget du sous-ensemble, seuils, avis de troncature,
// états de source, emplacement hors sous-ensemble.
const items: { widget: string; props: Record<string, unknown> }[] = [
  { widget: "text", props: { text: "Ville : {{nom}}", dataSourceId: "s" } },
  {
    widget: "indicator",
    props: { label: "Pop", agg: "sum", field: "pop", dataSourceId: "s", criticalWhen: "true" },
  },
  {
    widget: "indicator",
    props: { label: "N", agg: "count", dataSourceId: "s", warningWhen: "true" },
  },
  { widget: "table", props: { dataSourceId: "t", columns: ["nom", "pop"] } },
  { widget: "list", props: { dataSourceId: "s", titleField: "nom" } },
  { widget: "list", props: { dataSourceId: "absent" } },
  { widget: "table", props: { dataSourceId: "e" } },
  { widget: "list", props: { dataSourceId: "v" } },
  { widget: "gallery", props: {} },
];
const doc: DomDocument = {
  layout: { items: items.map((it, i) => ({ id: `w${i}`, x: 0, y: i, w: 4, h: 2, ...it })) },
};
const data = {
  s: { records },
  t: { records, total: 500 },
  e: { records: [], error: true },
  v: { records: [] },
};

function mount(): HTMLElement {
  const before = document.createElement("button");
  before.textContent = "avant";
  const container = document.createElement("main");
  const after = document.createElement("button");
  after.textContent = "après";
  document.body.append(before, container, after);
  renderDocument(container, doc, { manifests, data, locale: "fr" });
  return container;
}

afterEach(() => document.body.replaceChildren());

describe("renderer DOM, accessibilité (ADR 0042 § 7)", () => {
  it("aucune violation axe critical/serious", async () => {
    mount();
    document.documentElement.lang = "fr";
    const { violations } = await axe.run(document.body);
    const blocking = violations
      .filter((v) => v.impact === "critical" || v.impact === "serious")
      .map((v) => `${v.id}: ${v.nodes.map((n) => n.html).join(" | ")}`);
    expect(blocking).toEqual([]);
  });

  it("clavier : le sous-ensemble n'ajoute aucun arrêt de tabulation ni piège", async () => {
    mount();
    const user = userEvent.setup();
    await user.tab();
    expect(document.activeElement?.textContent).toBe("avant");
    await user.tab();
    expect(document.activeElement?.textContent).toBe("après");
  });

  it("widgets à effet (P05) : aucune violation axe, ordre de tabulation des contrôles", async () => {
    const container = document.createElement("main");
    document.body.append(container);
    document.documentElement.lang = "fr";
    const fields = [
      { name: "nom", type: "string", label: "Nom", order: 0, hidden: false, required: true },
      { name: "ok", type: "boolean", label: "Vérifié", order: 1, hidden: false, required: false },
      {
        name: "etat",
        type: "enum",
        label: "État",
        order: 2,
        hidden: false,
        required: false,
        values: ["a"],
      },
    ];
    const effectful: DomDocument = {
      layout: {
        items: [
          { id: "b", x: 0, y: 0, w: 2, h: 1, widget: "button", props: { label: "Site" } },
          { id: "f", x: 0, y: 1, w: 4, h: 6, widget: "form", props: { dataSourceId: "s", fields } },
        ],
      },
    };
    renderDocument(container, effectful, {
      manifests,
      data: {},
      locale: "fr",
      effects: { openUrl: () => {}, writeFeatures: () => Promise.resolve() },
    });
    const user = userEvent.setup();
    // Résumé d'erreurs et message par champ inclus dans l'audit.
    await user.click(container.querySelector('button[type="submit"]')!);
    const { violations } = await axe.run(document.body);
    const blocking = violations
      .filter((v) => v.impact === "critical" || v.impact === "serious")
      .map((v) => `${v.id}: ${v.nodes.map((n) => n.html).join(" | ")}`);
    expect(blocking).toEqual([]);
    (document.activeElement as HTMLElement).blur();
    const order: string[] = [];
    for (let i = 0; i < 7; i++) {
      await user.tab();
      const a = document.activeElement!;
      order.push(a.getAttribute("aria-label") ?? a.textContent ?? "");
    }
    expect(order).toEqual([
      "Site",
      "Nom",
      "Nom",
      "Vérifié",
      "État",
      "Enregistrer",
      "Réinitialiser",
    ]);
  });

  it("graphique et carte (P06) : aucune violation axe, tableau ouvert compris ; un seul arrêt", async () => {
    const container = document.createElement("main");
    document.body.append(container);
    document.documentElement.lang = "fr";
    const visual: DomDocument = {
      layout: {
        items: [
          {
            id: "c",
            x: 0,
            y: 0,
            w: 4,
            h: 4,
            widget: "chart",
            props: { dataSourceId: "t", title: "Pop", categoryField: "nom", valueField: "pop" },
          },
          { id: "m", x: 0, y: 4, w: 4, h: 4, widget: "map", props: { dataSourceId: "t" } },
          { id: "e", x: 0, y: 8, w: 4, h: 2, widget: "map", props: { dataSourceId: "e" } },
        ],
      },
    };
    renderDocument(container, visual, { manifests, data, locale: "fr" });
    const user = userEvent.setup();
    await user.tab();
    expect(document.activeElement?.textContent).toBe("Voir en tableau");
    await user.keyboard("{Enter}");
    expect(container.querySelector("caption")?.textContent).toBe("Données du graphique");
    const { violations } = await axe.run(document.body);
    const blocking = violations
      .filter((v) => v.impact === "critical" || v.impact === "serious")
      .map((v) => `${v.id}: ${v.nodes.map((n) => n.html).join(" | ")}`);
    expect(blocking).toEqual([]);
    await user.tab();
    expect(document.activeElement).toBe(document.body);
  });
});
