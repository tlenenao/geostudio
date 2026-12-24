// SPDX-License-Identifier: Apache-2.0
import "../../../i18n/domains/widgetForm";
import { evaluateExpression, type ExprContext } from "../../expr";
import { getLocale, t } from "../../../i18n";
import type { AttachmentKind, CollectionSchema, FieldDomain } from "../../../api/types";

export type FormField = {
  name: string;
  type: CollectionSchema["fields"][number]["type"];
  label: string;
  order: number;
  hidden: boolean;
  required: boolean;
  maxLength?: number;
  values?: string[];
  min?: number;
  max?: number;
  pattern?: string;
  // ARC-27 (XLSForm) : aide sous le libellé et condition CEL de pertinence (`relevant`),
  // évaluée sur les valeurs saisies ; un champ non pertinent est masqué, non validé, non envoyé.
  hint?: string;
  // AUD-115 c : traductions du libellé/de l'aide (XLSForm `label::en`), par langue de l'interface.
  labels?: Record<string, string>;
  hints?: Record<string, string>;
  visibleWhen?: string;
  // ARC-13 : choix imposés par un domaine `list` ou par les sous-types (calculé à l'affichage
  // depuis le schéma courant, jamais persisté dans la config du widget).
  options?: { value: string | number; label: string }[];
  // L8 (XLSForm `select_multiple`) : plusieurs valeurs parmi `options`, stockées en tableau.
  multiple?: boolean;
  // L8 : nature d'un champ média (reprise du schéma courant si absente de la config).
  kind?: AttachmentKind;
};

// L8 : `accept`/`capture` du sélecteur de fichier selon la nature du média. `capture` ouvre
// directement la caméra/le micro sur mobile ; un fichier générique n'en impose aucun.
export function mediaAttrs(kind: AttachmentKind | undefined): {
  accept?: string;
  capture?: "environment" | "user";
} {
  switch (kind) {
    case "image":
      return { accept: "image/*", capture: "environment" };
    case "video":
      return { accept: "video/*", capture: "environment" };
    case "audio":
      return { accept: "audio/*", capture: "user" };
    default:
      return {};
  }
}

/** Libellé/aide dans la langue active de l'interface (repli : texte source). */
export function localizeField(f: FormField): FormField {
  const locale = getLocale();
  const label = f.labels?.[locale];
  const hint = f.hints?.[locale];
  if (label === undefined && hint === undefined) return f;
  return {
    ...f,
    ...(label !== undefined ? { label } : {}),
    ...(hint !== undefined ? { hint } : {}),
  };
}

// ARC-13 : champs enrichis des domaines/sous-types du schéma courant ; le domaine du sous-type
// sélectionné l'emporte sur celui du champ. Une plage devient min/max (validés par validateField).
export function applyDomains(
  fields: FormField[],
  schema: CollectionSchema | undefined,
  values: Record<string, unknown>,
): FormField[] {
  if (!schema) return fields;
  const domains = new Map<string, FieldDomain>();
  for (const f of schema.fields) if (f.domain) domains.set(f.name, f.domain);
  const sub = schema.subtypes;
  const current = sub?.items.find((i) => String(i.value) === String(values[sub.field]));
  return fields.map((f) => {
    if (sub && f.name === sub.field) {
      return { ...f, options: sub.items.map((i) => ({ value: i.value, label: i.label })) };
    }
    const dom = current?.domains?.[f.name] ?? domains.get(f.name);
    if (!dom) return f;
    if (dom.type === "list") {
      return {
        ...f,
        options: dom.values.map((v) => ({ value: v, label: dom.labels?.[String(v)] ?? String(v) })),
      };
    }
    return {
      ...f,
      ...(dom.min !== undefined ? { min: dom.min } : {}),
      ...(dom.max !== undefined ? { max: dom.max } : {}),
    };
  });
}

export function schemaKind(
  schema: CollectionSchema | undefined,
  name: string,
): AttachmentKind | undefined {
  return schema?.fields.find((x) => x.name === name)?.kind;
}

export function fieldsFromSchema(schema: CollectionSchema): FormField[] {
  return schema.fields.map((f, i) => ({
    name: f.name,
    type: f.type,
    label: f.name,
    order: i,
    hidden: false,
    required: f.required,
    ...(f.maxLength !== undefined ? { maxLength: f.maxLength } : {}),
    ...(f.values !== undefined ? { values: f.values } : {}),
    ...(f.kind ? { kind: f.kind } : {}),
  }));
}

// ARC-27 : un champ sans `visibleWhen` est toujours pertinent ; sinon la condition CEL est évaluée
// avec chaque champ du formulaire lié à sa valeur (null si non renseigné). Un résultat qui n'est
// pas exactement `true` (faux, erreur d'opérande nul…) masque le champ, comme `relevant`.
export function isFieldVisible(
  field: FormField,
  values: Record<string, unknown>,
  allNames: string[],
): boolean {
  if (!field.visibleWhen) return true;
  const bindings: Record<string, unknown> = {};
  for (const n of allNames) bindings[n] = values[n] === undefined ? null : values[n];
  return evaluateExpression(field.visibleWhen, bindings as unknown as ExprContext) === true;
}

export function validateField(field: FormField, value: unknown): string | null {
  const empty =
    value === undefined ||
    value === null ||
    value === "" ||
    (Array.isArray(value) && !value.length);
  // Un champ attachment ne passe jamais par values/onChange
  // (AttachmentFieldInput gère son propre état via useQuery, cf. Task 11) —
  // required ne peut donc jamais être satisfait pour ce type, y compris pour
  // une config déjà enregistrée avant que l'éditeur n'exclue ce type de la
  // case « Requis » (revue finale de branche, I4). Le bloquer rendrait le
  // formulaire définitivement non soumettable.
  if (field.required && empty && field.type !== "attachment") return t("widgetForm.requiredError");
  if (empty) return null;
  if (field.type === "integer" || field.type === "number") {
    const n = Number(value);
    if (Number.isNaN(n)) return t("widgetForm.invalidNumber");
    if (field.min !== undefined && n < field.min)
      return t("widgetForm.minError", { min: field.min });
    if (field.max !== undefined && n > field.max)
      return t("widgetForm.maxError", { max: field.max });
  }
  if (field.type === "string") {
    if (field.maxLength !== undefined && String(value).length > field.maxLength) {
      return t("widgetForm.maxLengthError", { maxLength: field.maxLength });
    }
    if (field.pattern && !new RegExp(field.pattern).test(String(value)))
      return t("widgetForm.invalidFormat");
  }
  if (field.type === "enum" && field.values && !field.values.includes(String(value)))
    return t("widgetForm.invalidValue");
  return null;
}
