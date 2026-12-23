// SPDX-License-Identifier: Apache-2.0
/** Contrat DOM v1 du SDK d'extensions, GELÉ (GEO-20, ADR 0031) : ce que l'hôte pose sur l'élément,
 *  in-DOM (WcHost) comme en sandbox (public/sandbox/bridge.js). Toute évolution est additive ;
 *  un retrait ou un changement de sens ouvre un contrat v2 (`sdkVersion: 2`). */
export const DOM_CONTRACT_V1 = {
  properties: [
    "props",
    "data",
    "user",
    "navigate",
    "variables",
    "theme",
    "mode",
    "breakpoint",
    "sdkVersion",
    "setVariable",
    "setFilter",
  ] as const,
  events: ["gs:ready"] as const,
};

/** Contrat DOM v2 (P08, ADR 0042 § 8), servi à une extension `sdkVersion: 2` en parallèle du v1
 *  gelé : v1 + sélection (lecture du filtrage croisé, écriture de la sélection du widget). Les
 *  payloads typés n'ajoutent rien au DOM : ils sont validés par le bus contre le manifeste. */
export const DOM_CONTRACT_V2 = {
  properties: [
    ...DOM_CONTRACT_V1.properties,
    "crossFilter",
    "setSelection",
    "clearSelection",
  ] as const,
  events: DOM_CONTRACT_V1.events,
};
