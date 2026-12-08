// SPDX-License-Identifier: Apache-2.0
// Kinds regroupés sous le type visible « App » (UX-09). Module sans i18n : importé par
// api/domains/items.ts, qui est dans la charge initiale (le domaine misc n'y est pas).
export const APP_KINDS = ["app", "dashboard", "site"] as const;
