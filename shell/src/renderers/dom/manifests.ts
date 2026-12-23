// SPDX-License-Identifier: Apache-2.0
// Manifestes natifs du sous-ensemble DOM embarqués dans le bundle (ADR 0042 § 6, consommateur
// export statique) : l'image de build ne copie que `shell/`, le fichier du cœur
// (`core/app/configs/builtin_widget_capabilities.json`) n'y est pas lisible. Égalité avec ce
// fichier testée par `manifests.test.ts`.
import type { DomManifest } from "./renderDocument";

const builtin = (
  id: string,
  fr: string,
  en: string,
  role: string,
  labelProp: string | null,
  keyboard: boolean,
  effects: string[] = [],
): DomManifest => ({
  id,
  label: { fr, en },
  capabilities: { effects },
  a11y: { role, labelProp, keyboard },
  runtime: { kind: "builtin" },
});

export const DOM_MANIFESTS: Record<string, DomManifest> = {
  text: builtin("text", "Texte", "Text", "region", null, false),
  indicator: builtin("indicator", "Indicateur", "Indicator", "region", "label", false),
  table: builtin("table", "Table", "Table", "table", null, true),
  list: builtin("list", "Liste", "List", "list", null, true),
  // P06 : graphique et carte, hors export statique (`chooseRenderer`).
  chart: builtin("chart", "Graphique", "Chart", "region", "title", false),
  map: builtin("map", "Carte", "Map", "region", null, false),
  // À effet (P05) : l'export statique les laisse à AppRenderer (`chooseRenderer`).
  button: builtin("button", "Bouton", "Button", "button", "label", true, ["openUrl"]),
  form: builtin("form", "Formulaire", "Form", "form", null, true, ["writeFeatures"]),
};
