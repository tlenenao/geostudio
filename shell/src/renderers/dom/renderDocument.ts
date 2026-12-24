// SPDX-License-Identifier: Apache-2.0
// Second renderer, DOM sans framework (ADR 0042 § 6) : rend un sous-ensemble d'un document
// `EphemeralUi` (ADR 0043 § 1) en DOM natif, à partir du seul manifeste v2. Aucune lecture ni
// écriture de données par lui-même (l'hôte fournit `data` déjà résolu et les effets déclarés),
// aucun HTML interprété (`textContent` seulement), ni React ni `builder/widgets/**` (bloc ESLint
// dédié dans `eslint.config.js`).
import type { DataRecord, WidgetItem } from "../../api/types";
import { evaluateExpression } from "../../builder/expr";
import { GRID_COLS, styleForPos } from "../../builder/grid";
import {
  isFieldVisible,
  localizeField,
  validateField,
  type FormField,
} from "../../builder/widgets/form/formLogic";
import { plural, t, type MessageKey } from "../../i18n";
import "../../i18n/domains/widgets";
import "../../i18n/domains/widgetForm";
import { formatNumber } from "../../lib/format";
import { el, status } from "./nodes";
import { renderChart, renderMap } from "./visual";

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

/** Effets exécutés par l'hôte (P05, ADR 0042 § 8) : le renderer n'a aucun accès réseau. */
export type DomEffects = {
  /** Création d'une entité dans la collection de la source `dataSourceId`. */
  writeFeatures?: (input: {
    dataSourceId: string;
    feature: { type: "Feature"; properties: Record<string, unknown>; geometry: null };
    idempotencyKey: string;
  }) => Promise<unknown>;
  openUrl?: (href: string) => void;
};

export type RenderOptions = {
  manifests: Record<string, DomManifest>;
  data: Record<string, DomSourceState>;
  locale: "fr" | "en";
  variables?: Record<string, unknown>;
  effects?: DomEffects;
  /** Grille de 12 colonnes à la position `lg` (x/y/w/h), comme `GridCanvas` : rendu de rapport.
   *  Sans elle, pile d'une colonne (export statique et intégration, ADR 0042 § 6). */
  grid?: boolean;
};

type Props = Record<string, unknown>;
// `effects` ne contient que les effets déclarés par le manifeste du widget.
type Ctx = { data?: DomSourceState; variables: Record<string, unknown>; effects: DomEffects };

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
function sourceState(
  widget: string,
  props: Props,
  ctx: Ctx,
  emptyIsMessage: boolean,
): HTMLElement | null {
  if (!ctx.data && props.dataSourceId) return status(t("common.sourceMissing"));
  if (!ctx.data) return el("p", t("common.noData"));
  // Même message et même rôle (aucun) que les widgets React (parity.test.tsx).
  if (ctx.data.error) return el("p", t(errorKey[widget] ?? "common.dataError"));
  if (emptyIsMessage && ctx.data.records.length === 0) return el("p", t("common.noData"));
  return null;
}

const errorKey: Record<string, MessageKey> = { indicator: "widgetIndicator.error" };

// `data` = la source prête quand le type en dépend (cf. `SOURCE_STATES`).
// Le premier élément porte rôle et nom ; les suivants (avis) sont ses frères dans l'hôte.
type Renderer = (
  props: Props,
  ctx: Ctx,
  data: DomSourceState,
) => HTMLElement | [HTMLElement, ...HTMLElement[]];

// Types qui affichent un état de source (true = « aucune donnée » si vide), comme en React.
const SOURCE_STATES: Record<string, boolean> = {
  indicator: false,
  table: true,
  list: true,
  chart: true,
};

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
    const agg = String(props.agg ?? "count");
    const value = aggregate(data, agg, String(props.field ?? ""));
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
      // `aria-label` interdit sur un `span` sans rôle (axe aria-prohibited-attr, a11y.test.ts).
      dot.setAttribute("role", "img");
      dot.setAttribute("aria-label", level);
      line.append(dot);
    }
    root.append(line, el("span", String(props.label ?? "")));
    // V1 / #275 : comme `SampleBadge` (React) ; ici pas de bascule serveur, l'avis suffit.
    const { total } = data;
    if (agg !== "count" && total != null && total > data.records.length)
      root.append(status(t("widgetData.sampled", { count: data.records.length, total })));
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
    const { total } = ctx.data ?? {};
    if (total == null || total <= records.length) return table;
    return [table, status(t("widgetData.truncated", { count: records.length, total }))];
  },
  list: (props, _ctx, { records }) => {
    const field = String(props.titleField || Object.keys(records[0]?.properties ?? {})[0] || "");
    const ul = el("ul");
    for (const r of records) ul.append(el("li", show(r.properties[field] ?? r.id)));
    return ul;
  },
  button: (props, ctx) => {
    const button = el("button", String(props.label ?? t("widgetIndex.buttonPaletteLabel")));
    button.type = "button";
    button.addEventListener("click", () => {
      const href = String(props.href ?? "");
      if (href && isSafeHref(href)) ctx.effects.openUrl?.(href);
    });
    return button;
  },
  form: (props, ctx) => renderForm(props, ctx),
  chart: (props, _ctx, data) => renderChart(props, data),
  map: (props, ctx) => renderMap(props, ctx.data),
};

// Même liste que `isSafeHref` (builder/widgets/hero.tsx, import interdit ici) : AUD-064.
function isSafeHref(href: string): boolean {
  try {
    return ["http:", "https:", "mailto:"].includes(new URL(href, window.location.origin).protocol);
  } catch {
    return false;
  }
}

// Champs que le formulaire DOM sait saisir (création seule, sans géométrie ni média).
const FORM_TYPES = new Set(["string", "integer", "number", "boolean", "date", "datetime", "enum"]);

function formFields(props: Props): FormField[] {
  return ((props.fields as FormField[] | undefined) ?? [])
    .filter((f) => !f.hidden && f.type !== "unsupported" && f.type !== "list")
    .sort((a, b) => a.order - b.order)
    .map(localizeField);
}

// Hors sous-ensemble = emplacement étiqueté, jamais un formulaire partiel : géométrie, collecte
// mobile, « mes saisies », pièces jointes, choix multiples ou options restent dans AppRenderer.
// ponytail: domaines et sous-types du schéma courant non lus (aucun accès réseau ici) ; le cœur
// valide l'écriture. Un hôte qui les veut fournira le schéma résolu, comme `data`.
function formSupported(props: Props): boolean {
  return (
    String(props.dataSourceId ?? "") !== "" &&
    !props.geometryType &&
    props.mobile !== true &&
    props.showMyEntries !== true &&
    formFields(props).every((f) => FORM_TYPES.has(f.type) && !f.options && !f.multiple)
  );
}

// Graphique : la comparaison de périodes lit un dataset (requête de l'hôte React) ; carte : carte
// référencée, couches additionnelles, terrain, symbologie et popups restent dans AppRenderer.
const SUPPORTS: Record<string, (props: Props) => boolean> = {
  form: formSupported,
  chart: (props) => !(props.compareEnabled && ["line", "area"].includes(String(props.chartType))),
  map: (props) =>
    !props.mapItemId &&
    !(props.layers as unknown[] | undefined)?.length &&
    !props.terrain &&
    !props.symbology &&
    !props.popup,
};

function fieldControl(f: FormField): HTMLInputElement | HTMLSelectElement {
  let control: HTMLInputElement | HTMLSelectElement;
  if (f.type === "enum") {
    control = el("select");
    for (const v of ["", ...(f.values ?? [])]) {
      const option = el("option", v);
      option.value = v;
      control.append(option);
    }
  } else {
    control = el("input");
    control.type =
      f.type === "boolean"
        ? "checkbox"
        : f.type === "integer" || f.type === "number"
          ? "number"
          : f.type === "date"
            ? "date"
            : f.type === "datetime"
              ? "datetime-local"
              : "text";
  }
  control.id = `field-${f.name}`;
  control.setAttribute("aria-label", f.label);
  // D32 : `aria-required` seul, jamais la validation native (comme FieldInput).
  if (f.required) control.setAttribute("aria-required", "true");
  return control;
}

function readControl(control: HTMLInputElement | HTMLSelectElement): unknown {
  if (control instanceof HTMLInputElement && control.type === "checkbox") return control.checked;
  if (control.type === "number") return control.value === "" ? undefined : Number(control.value);
  return control.value;
}

// Formulaire de création (même structure et mêmes messages que `FormComponent`, form/formLogic).
function renderForm(props: Props, ctx: Ctx): HTMLElement {
  const fields = formFields(props);
  const names = fields.map((f) => f.name);
  const rows = fields.map((f) => {
    const label = el("label");
    label.append(f.label + (f.required ? " *" : ""));
    if (f.hint) label.append(el("span", f.hint));
    const control = fieldControl(f);
    const error = el("span");
    error.id = `field-${f.name}-error`;
    label.append(control);
    return { f, label, control, error };
  });
  const form = el("form");
  form.noValidate = true;
  const summarySlot = el("div");
  const submit = el("button", String(props.submitLabel || t("widgetForm.submitDefault")));
  submit.type = "submit";
  const reset = el("button", t("widgetForm.reset"));
  reset.type = "button";
  const footer = el("div");
  footer.append(submit, reset);
  const failure = el("p", t("widgetForm.saveFailed"));
  failure.setAttribute("role", "alert");
  form.append(summarySlot, ...rows.map((r) => r.label), footer);

  let values: Record<string, unknown> = {};
  let touched = new Set<string>();
  let serverErrors: Record<string, string> = {};
  let summaryNames: string[] | null = null;
  let idempotencyKey = crypto.randomUUID();

  const visible = () => rows.filter((r) => isFieldVisible(r.f, values, names));
  const errorFor = (f: FormField) =>
    (touched.has(f.name) ? validateField(f, values[f.name]) : null) ?? serverErrors[f.name] ?? null;

  function update(genericError = false): void {
    const shown = visible();
    for (const r of rows) {
      r.label.hidden = !shown.includes(r);
      const message = r.label.hidden ? null : errorFor(r.f);
      r.error.textContent = message ?? "";
      if (summaryNames?.length) r.error.removeAttribute("role");
      else r.error.setAttribute("role", "alert");
      if (message) {
        r.control.setAttribute("aria-invalid", "true");
        r.control.setAttribute("aria-describedby", r.error.id);
        r.label.append(r.error);
      } else {
        r.control.removeAttribute("aria-invalid");
        r.control.removeAttribute("aria-describedby");
        r.error.remove();
      }
    }
    const invalid = shown.filter((r) => summaryNames?.includes(r.f.name));
    summarySlot.replaceChildren();
    if (invalid.length) {
      const title = t(
        plural(invalid.length, "widgetForm.errorSummaryOne", "widgetForm.errorSummaryMany"),
        { count: invalid.length },
      );
      const box = el("div");
      box.setAttribute("role", "alert");
      box.setAttribute("aria-label", title);
      const list = el("ul");
      for (const r of invalid) {
        const a = el("a", r.f.label);
        a.href = `#${r.control.id}`;
        a.addEventListener("click", (e) => {
          e.preventDefault();
          r.control.focus();
        });
        const li = el("li");
        li.append(a);
        list.append(li);
      }
      box.append(el("p", title), list);
      summarySlot.append(box);
    }
    if (genericError) form.append(failure);
    else failure.remove();
  }

  for (const r of rows) {
    const onChange = () => {
      const v = readControl(r.control);
      values = { ...values, [r.f.name]: v };
      update(failure.isConnected);
    };
    r.control.addEventListener("input", onChange);
    r.control.addEventListener("change", onChange);
    r.control.addEventListener("blur", () => {
      touched.add(r.f.name);
      update(failure.isConnected);
    });
  }

  function resetAll(): void {
    values = {};
    touched = new Set();
    serverErrors = {};
    summaryNames = null;
    idempotencyKey = crypto.randomUUID();
    for (const r of rows) {
      if (r.control instanceof HTMLInputElement) r.control.checked = false;
      r.control.value = "";
    }
    update();
  }
  reset.addEventListener("click", resetAll);

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    void (async () => {
      const shown = visible();
      touched = new Set(shown.map((r) => r.f.name));
      const invalid = shown.filter((r) => validateField(r.f, values[r.f.name]) !== null);
      summaryNames = invalid.map((r) => r.f.name);
      update();
      if (invalid[0]) {
        invalid[0].control.focus();
        return;
      }
      serverErrors = {};
      const properties: Record<string, unknown> = {};
      for (const r of shown)
        if (values[r.f.name] !== undefined) properties[r.f.name] = values[r.f.name];
      submit.disabled = true;
      try {
        await ctx.effects.writeFeatures!({
          dataSourceId: String(props.dataSourceId),
          feature: { type: "Feature", properties, geometry: null },
          idempotencyKey,
        });
        resetAll();
      } catch (err) {
        // Erreurs par champ (forme de `FeatureValidationError.errors`), sinon message générique.
        const errors = (err as { errors?: unknown } | null)?.errors;
        const byField: Record<string, string> = {};
        if (Array.isArray(errors))
          for (const fe of errors as { field?: unknown; message?: unknown }[])
            byField[String(fe.field)] = String(fe.message);
        serverErrors = byField;
        const serverInvalid = shown.filter((r) => r.f.name in byField);
        summaryNames = serverInvalid.map((r) => r.f.name);
        const unshown = Object.keys(byField).some((k) => !shown.some((r) => r.f.name === k));
        update(!Array.isArray(errors) || unshown);
        serverInvalid[0]?.control.focus();
      } finally {
        submit.disabled = false;
      }
    })();
  });
  update();
  return form;
}

/** Types rendus par ce renderer (les autres deviennent un emplacement étiqueté). */
export const DOM_SUBSET: readonly string[] = Object.keys(RENDERERS);

function defineHost(tag: string): void {
  if (!customElements.get(tag)) customElements.define(tag, class extends HTMLElement {});
}

function renderItem(item: WidgetItem, opts: RenderOptions): HTMLElement {
  const manifest = opts.manifests[item.widget];
  const render = RENDERERS[item.widget];
  const props = item.props ?? {};
  const provided = (opts.effects ?? {}) as Record<string, unknown>;
  // Échec fermé : rendu seulement si natif connu, dans le sous-ensemble (props comprises), et si
  // l'hôte fournit chacun des effets que le manifeste déclare (P05, ADR 0042 § 8).
  if (
    !render ||
    !manifest ||
    manifest.runtime.kind !== "builtin" ||
    !manifest.capabilities.effects.every((e) => typeof provided[e] === "function") ||
    SUPPORTS[item.widget]?.(props) === false
  ) {
    const note = el(
      "div",
      t("domRenderer.unavailable", { label: manifest?.label[opts.locale] ?? item.widget }),
    );
    note.setAttribute("role", "note");
    return note;
  }
  const dsId = String(props.dataSourceId ?? "");
  // Le widget ne reçoit que les effets déclarés par son manifeste.
  const effects = Object.fromEntries(
    manifest.capabilities.effects.map((e) => [e, provided[e]]),
  ) as DomEffects;
  const ctx: Ctx = {
    data: dsId ? opts.data[dsId] : undefined,
    variables: opts.variables ?? {},
    effects,
  };
  const state =
    item.widget in SOURCE_STATES
      ? sourceState(item.widget, props, ctx, SOURCE_STATES[item.widget])
      : null;
  let root: HTMLElement;
  let after: HTMLElement[] = [];
  if (state) {
    // Un message d'état n'est ni une table ni une liste : région nommée.
    root = el("div");
    root.append(state);
    root.setAttribute("role", "region");
  } else {
    [root, ...after] = [render(props, ctx, ctx.data ?? { records: [] })].flat();
    root.setAttribute("role", manifest.a11y.role);
  }
  const labelProp = manifest.a11y.labelProp;
  const named = labelProp ? String(props[labelProp] ?? "") : "";
  root.setAttribute("aria-label", named || manifest.label[opts.locale]);
  const tag = `gs-dom-${item.widget.toLowerCase()}`;
  defineHost(tag);
  const host = document.createElement(tag);
  host.append(root, ...after);
  return host;
}

/** Rend `doc` dans `container` (contenu précédent remplacé). */
export function renderDocument(container: Element, doc: DomDocument, opts: RenderOptions): void {
  const items = doc.pages?.[0]?.layout.items ?? doc.layout?.items ?? [];
  const ordered = [...items].sort((a, b) => a.y - b.y || a.x - b.x);
  const hosts = ordered.map((item) => {
    const host = renderItem(item, opts);
    if (opts.grid)
      Object.assign(host.style, styleForPos(item), { minWidth: "0", overflow: "hidden" });
    return host;
  });
  if (opts.grid && container instanceof HTMLElement)
    Object.assign(container.style, {
      display: "grid",
      gridTemplateColumns: `repeat(${GRID_COLS}, 1fr)`,
      gridAutoRows: "40px",
    });
  container.replaceChildren(...hosts);
}
