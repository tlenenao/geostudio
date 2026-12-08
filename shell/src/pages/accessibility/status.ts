// SPDX-License-Identifier: Apache-2.0
// Part du bundle initial (StatusBar) : volontairement séparé de declaration.ts (liste des pages).
// Taux renseigné par l'audit MANUEL (action du propriétaire) ; null = non audité.
export const CONFORMITY_RATE: number | null = null;

export type RgaaStatus = "nonConforme" | "partiellementConforme" | "totalementConforme";

export function rgaaStatus(rate: number | null): RgaaStatus {
  if (rate === null || rate < 50) return "nonConforme";
  return rate < 100 ? "partiellementConforme" : "totalementConforme";
}
