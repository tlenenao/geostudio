// SPDX-License-Identifier: Apache-2.0
// UX-18 : données de la déclaration d'accessibilité (RGAA 4.1). Remplies par l'audit MANUEL
// (action du propriétaire) : date, auditeur, taux, non-conformités, dérogations. Sans audit,
// la page affiche « non conforme » (règle RGAA), jamais un taux inventé.
import { CONFORMITY_RATE } from "./status";

export { rgaaStatus, type RgaaStatus } from "./status";

export const DECLARATION = {
  referential: "RGAA 4.1.2",
  auditDate: null as string | null,
  auditor: null as string | null,
  conformityRate: CONFORMITY_RATE,
  // Pages couvertes par l'audit AUTOMATISÉ (e2e/a11y-audit.spec.ts) ; l'échantillon de
  // l'audit manuel RGAA reste à définir par l'auditeur.
  sample: [
    "/",
    "/items/:pk",
    "/maps/:pk",
    "/apps/:pk",
    "/apps/:pk/edit",
    "/pipelines/new",
    "/pipelines/:pk/edit",
    "/datasets/:pk/edit",
    "/pipelines/new/visual",
    "/pipelines/:pk/visual",
    "/reports/new",
    "/reports/:pk/edit",
    "/activity",
    "/create",
    "/data",
    "/analytics/sql",
    "/sites/:slug",
    "/settings",
    "/admin/collections",
    "/admin/extensions",
    "/admin/infrastructure",
    "/admin/roles",
    "/admin/users",
    "/admin/harvest",
    "/admin/webhooks",
    "/admin/compliance",
    "/admin/copilot",
    "/admin/brand",
    "/collect/:token",
    "/embed/:token",
    "/public",
    "/public/items/:pk",
    "/public/datasets/:pk",
    "/accessibilite",
  ],
  nonConformities: [] as string[],
  derogations: [] as string[],
  // Seuls environnements réellement exercés : aucun lecteur d'écran ni appareil réel.
  // "Automated"/"NoManual" sont traduits par la page (`a11yStatement.env<Id>`) ; l'auditeur
  // remplace "NoManual" par ses combinaisons réelles, en clair (ex. « NVDA 2024.4 + Firefox 128
  // (Windows 11) »). Procédure : docs/runbooks/2026-12-23-audit-rgaa-manuel.md.
  environment: ["Automated", "NoManual"] as string[],
  tools: ["axe-core 4.14 (e2e/a11y-audit.spec.ts, target-size rule)"],
  // Contact d'accessibilité : à renseigner par l'exploitant de l'instance (URL ou mailto:).
  contactUrl: null as string | null,
};
