// SPDX-License-Identifier: Apache-2.0
// Second renderer, DOM sans framework (ADR 0042 § 6) : rend le sous-ensemble sans effet d'un
// document `EphemeralUi` (ADR 0043 § 1) en DOM natif, à partir du seul manifeste v2. Aucune lecture
// de données (l'hôte fournit `data` déjà résolu), aucun HTML interprété (`textContent` seulement),
// ni React ni `builder/widgets/**` (bloc ESLint dédié dans `eslint.config.js`).
import type { DataRecord, WidgetItem } from "../../api/types";
import { evaluateExpression } from "../../builder/expr";
import { t } from "../../i18n";
import "../../i18n/domains/widgets";
import { formatNumber } from "../../lib/format";

// ponytail: sous-ensemble structurel de `ComponentManifest` (core/app/extensions/manifest.py) ;
// à remplacer par le type de `core-schema.d.ts` dès sa régénération par le couloir A.
export type DomManifest = {
  id: string;
  label: { fr: string; en: string };
  capabilities: { effects: readonly string[] };
  a11y: { role: string; labelProp: string | null; keyboard?: boolean };
  runtime: { kind: string };
};

/** Document du sous-ensemble : une page (ou la mise en page racine), des widgets à props. */
export type DomDocument = {
  kind?: string;
  layout?: { items: WidgetItem[] } & Record<string, unknown>;
  pages?: ({ layout: { items: WidgetItem[] } & Record<string, unknown> } & Record<
    string,
    unknown
  >)[];
} & Record<string, unknown>;

export type DomSourceState = { records: DataRecord[]; total?: number | null; error?: boolean };

export type RenderOptions = {
  manifests: Record<string, DomManifest>;
  data: Record<string, DomSourceState>;
  locale: "fr" | "en";
  variables?: Record<string, unknown>;
};

type Props = Record<string, unknown>;
type Ctx = { data?: DomSourceState; variables: Record<string, unknown> };

function el<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  text?: string,
): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  return node;
}

function show(v: unknown): string {
  if (v === null || v === undefined) return "";
  return typeof v === "object" ? JSON.stringify(v) : String(v);
}

// Mêmes règles que le widget React `text` (builder/widgets/index.tsx, interpolate).
function interpolate(text: string, record: DataRecord | undefined, vars: Record<string, unknown>) {
  let out = text.replace(/\{\{\s*var:([\w.]+)\s*\}\}/g, (_, name: string) => show(vars[name]));
  if (record)
    out = out.replace(/\{\{\s*([\w.]+)\s*\}\}/g, (_, key: string) => show(record.properties[key]));
  return out;
}

// Copie de `pageAggregate` (builder/widgets/exactAggregate.ts, import interdit ici).
function aggregate(data: DomSourceState, agg: string, field: string): number | null {
  if (agg === "count") return data.total ?? data.records.length;
  const values = data.records
    .map((r) => r.properties[field])
    .filter((v) => v !== null && v !== undefined && v !== "")
    .map(Number)
    .filter((n) => Number.isFinite(n));
  if (values.length === 0) return agg === "sum" ? 0 : null;
  if (agg === "sum") return values.reduce((a, b) => a + b, 0);
  if (agg === "avg") return values.reduce((a, b) => a + b, 0) / values.length;
  if (agg === "min") return Math.min(...values);
  if (agg === "max") return Math.max(...values);
  return null;
}

/** État d'une source avant rendu : message, ou `null` si les données sont prêtes. */
function sourceState(props: Props, ctx: Ctx, emptyIsMessage: boolean): HTMLElement | null {
  if (!ctx.data && props.dataSourceId) return status(t("common.sourceMissing"));
  if (!ctx.data) return status(t("common.noData"));
  if (ctx.data.error) return status(t("common.dataError"));
  if (emptyIsMessage && ctx.data.records.length === 0) return status(t("common.noData"));
  return null;
}

function status(text: string): HTMLElement {
  const p = el("p", text);
  p.setAttribute("role", "status");
  return p;
}

// `data` = la source prête quand le type en dépend (cf. `SOURCE_STATES`).
type Renderer = (props: Props, ctx: Ctx, data: DomSourceState) => HTMLElement;

// Types qui affichent un état de source (true = « aucune donnée » si vide), comme en React.
const SOURCE_STATES: Record<string, boolean> = { indicator: false, table: true, list: true };

// Sous-ensemble initial (ADR 0042 § 6). `root` porte le rôle et le nom déclarés par le manifeste.
const RENDERERS: Record<string, Renderer> = {
  text: (props, ctx) => {
    const root = el("div");
    root.append(
      el("p", interpolate(String(props.text ?? ""), ctx.data?.records[0], ctx.variables)),
    );
    return root;
  },
  indicator: (props, ctx, data) => {
    const root = el("div");
    const value = aggregate(data, String(props.agg ?? "count"), String(props.field ?? ""));
    const line = el("div");
    line.append(el("span", formatNumber(value, 6)));
    const critical = String(props.criticalWhen ?? "");
    const warning = String(props.warningWhen ?? "");
    const exprCtx = { vars: ctx.variables, user: { name: "" }, record: { value } };
    const level =
      critical && evaluateExpression(critical, exprCtx)
        ? t("widgetIndicator.criticalReached")
        : warning && evaluateExpression(warning, exprCtx)
          ? t("widgetIndicator.warningReached")
          : null;
    if (level) {
      const dot = el("span");
      dot.setAttribute("aria-label", level);
      line.append(dot);
    }
    root.append(line, el("span", String(props.label ?? "")));
    return root;
  },
  table: (props, ctx, { records }) => {
    type Col = string | { label: string; expr: string };
    const raw = (props.columns as Col[] | undefined) ?? [];
    const columns: Col[] = raw.length ? raw : Object.keys(records[0]?.properties ?? {});
    const table = el("table");
    const headRow = el("tr");
    for (const c of columns) headRow.append(el("th", typeof c === "string" ? c : c.label));
    table.append(el("thead"));
    table.tHead!.append(headRow);
    const body = el("tbody");
    const pageSize = Number(props.pageSize) || 10;
    for (const r of records.slice(0, pageSize)) {
      const row = el("tr");
      for (const c of columns) {
        const v =
          typeof c === "string"
            ? r.properties[c]
            : evaluateExpression(c.expr, {
                vars: ctx.variables,
                record: r.properties,
                user: { name: "" },
              });
        row.append(el("td", show(v)));
      }
      body.append(row);
    }
    table.append(body);
    return table;
  },
  list: (props, _ctx, { records }) => {
    const field = String(props.titleField || Object.keys(records[0]?.properties ?? {})[0] || "");
    const ul = el("ul");
    for (const r of records) ul.append(el("li", show(r.properties[field] ?? r.id)));
    return ul;
  },
};

function defineHost(tag: string): void {
  if (!customElements.get(tag)) customElements.define(tag, class extends HTMLElement {});
}

function renderItem(item: WidgetItem, opts: RenderOptions): HTMLElement {
  const manifest = opts.manifests[item.widget];
  const render = RENDERERS[item.widget];
  // Échec fermé : rendu seulement si natif connu, à `effects: []`, et dans le sous-ensemble.
  if (
    !render ||
    !manifest ||
    manifest.runtime.kind !== "builtin" ||
    manifest.capabilities.effects.length > 0
  ) {
    const note = el(
      "div",
      t("domRenderer.unavailable", { label: manifest?.label[opts.locale] ?? item.widget }),
    );
    note.setAttribute("role", "note");
    return note;
  }
  const props = item.props ?? {};
  const dsId = String(props.dataSourceId ?? "");
  const ctx: Ctx = { data: dsId ? opts.data[dsId] : undefined, variables: opts.variables ?? {} };
  const state =
    item.widget in SOURCE_STATES ? sourceState(props, ctx, SOURCE_STATES[item.widget]) : null;
  let root: HTMLElement;
  if (state) {
    // Un message d'état n'est ni une table ni une liste : région nommée.
    root = el("div");
    root.append(state);
    root.setAttribute("role", "region");
  } else {
    root = render(props, ctx, ctx.data ?? { records: [] });
    root.setAttribute("role", manifest.a11y.role);
  }
  const labelProp = manifest.a11y.labelProp;
  const named = labelProp ? String(props[labelProp] ?? "") : "";
  root.setAttribute("aria-label", named || manifest.label[opts.locale]);
  const tag = `gs-dom-${item.widget.toLowerCase()}`;
  defineHost(tag);
  const host = document.createElement(tag);
  host.append(root);
  return host;
}

/** Rend `doc` dans `container` (contenu précédent remplacé). */
export function renderDocument(container: Element, doc: DomDocument, opts: RenderOptions): void {
  const items = doc.pages?.[0]?.layout.items ?? doc.layout?.items ?? [];
  const ordered = [...items].sort((a, b) => a.y - b.y || a.x - b.x);
  container.replaceChildren(...ordered.map((item) => renderItem(item, opts)));
}
