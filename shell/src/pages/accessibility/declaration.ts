// SPDX-License-Identifier: Apache-2.0
// UX-18 : données de la déclaration d'accessibilité (RGAA 4.1). Remplies par l'audit MANUEL
// (action du propriétaire) : date, auditeur, taux, non-conformités, dérogations. Sans audit,
// la page affiche « non conforme » (règle RGAA), jamais un taux inventé.
export type RgaaStatus = "nonConforme" | "partiellementConforme" | "totalementConforme";

export function rgaaStatus(rate: number | null): RgaaStatus {
  if (rate === null || rate < 50) return "nonConforme";
  return rate < 100 ? "partiellementConforme" : "totalementConforme";
}

export const DECLARATION = {
  referential: "RGAA 4.1.2",
  auditDate: null as string | null,
  auditor: null as string | null,
  conformityRate: null as number | null,
  // Pages couvertes par l'audit AUTOMATISÉ (e2e/a11y-audit.spec.ts) ; l'échantillon de
  // l'audit manuel RGAA reste à définir par l'auditeur.
  sample: [
    "/public",
    "/public/items/:pk",
    "/",
    "/maps/:pk",
    "/apps/:pk",
    "/datasets/:pk/edit",
    "/pipelines/:pk/edit",
    "/analytics/sql",
    "/settings",
    "/collect/:token",
    "/embed/:token",
    "/accessibilite",
  ],
  nonConformities: [] as string[],
  derogations: [] as string[],
  // Seuls environnements réellement exercés : aucun lecteur d'écran ni appareil réel.
  // Identifiants traduits par la page (`a11yStatement.env<Id>`).
  environment: ["Automated", "NoManual"] as ("Automated" | "NoManual")[],
  tools: ["axe-core 4.14 (e2e/a11y-audit.spec.ts, target-size rule)"],
  // Contact d'accessibilité : à renseigner par l'exploitant de l'instance (URL ou mailto:).
  contactUrl: null as string | null,
};
