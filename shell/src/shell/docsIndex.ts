// SPDX-License-Identifier: Apache-2.0
// F02 : index des guides utilisateur (docs/guides), cherchable depuis la palette.
// Les guides vivent dans le dépôt (AUD-118) ; titres traduits par clé i18n,
// garde docsIndex.test.ts : un guide par fichier, titre FR = titre H1 du fichier.
// i18n-ok-file: noms de fichiers des guides (identifiants), pas du texte affiché.
export const HELP_URL = "https://github.com/tlenenao/geostudio/tree/main/docs/guides";

export const GUIDE_FILES = [
  "2026-07-13-ecrire-un-widget-web-component",
  "administration-et-roles",
  "applications-no-code",
  "copilote-reponses-interactives",
  "demarrage",
  "deploiement",
  "ecrire-un-traducteur-genui",
  "importer-et-cartographier",
  "limites-et-validation",
  "mcp-outils",
  "mcp",
  "montee-de-version",
  "notes-de-version-1.0",
  "pipelines",
  "televersements",
  "webhooks-signature",
] as const;

// Clé <domaine>.<intention> (garde i18n/index.test.ts) : nom de fichier en camelCase.
export const guideTitleKey = (file: string) =>
  `guides.${file
    .split(/[^a-zA-Z0-9]+/)
    .map((w, i) => (i === 0 ? w : w.charAt(0).toUpperCase() + w.slice(1)))
    .join("")}`;
export const guideUrl = (file: string) => `${HELP_URL.replace("/tree/", "/blob/")}/${file}.md`;
