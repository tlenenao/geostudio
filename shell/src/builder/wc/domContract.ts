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
