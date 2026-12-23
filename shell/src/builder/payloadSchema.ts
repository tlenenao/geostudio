// SPDX-License-Identifier: Apache-2.0
// B07 (spec C0 § 1.3) : validation d'un payload d'événement/action contre le sous-ensemble plat
// accepté par le cœur (objet, propriétés scalaires, `required`, `additionalProperties: false`).
// Aucun validateur JSON Schema générique en dépendance : le cœur refuse tout schéma hors sous-ensemble.

export type PayloadSchema = {
  properties?: Record<string, { type?: string }>;
  required?: string[];
};

const CHECKS: Record<string, (v: unknown) => boolean> = {
  string: (v) => typeof v === "string",
  number: (v) => typeof v === "number" && Number.isFinite(v),
  integer: (v) => Number.isInteger(v),
  boolean: (v) => typeof v === "boolean",
};

/** `schema` nul : aucun contrat déclaré (v1, natifs C0), tout payload est accepté. */
export function validatePayload(
  schema: PayloadSchema | null | undefined,
  payload: unknown,
): boolean {
  if (!schema) return true;
  if (!payload || typeof payload !== "object" || Array.isArray(payload)) return false;
  const props = schema.properties ?? {};
  const record = payload as Record<string, unknown>;
  if ((schema.required ?? []).some((k) => !Object.hasOwn(record, k))) return false;
  // hasOwn : ni `constructor` ni `toString` hérités ne passent pour une propriété ou un type.
  return Object.entries(record).every(([k, v]) => {
    const type = Object.hasOwn(props, k) ? props[k]?.type : undefined;
    return type !== undefined && Object.hasOwn(CHECKS, type) && CHECKS[type]!(v);
  });
}
