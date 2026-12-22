// SPDX-License-Identifier: Apache-2.0
// ADR 0043 § 2 : le shell revalide, par défense en profondeur, le document `renderEphemeralUi`
// émis par le cœur (`core/app/configs/ephemeral_ui.py`). Il ne refait pas la validation complète :
// seulement la forme rendue (dashboard d'une page) et les types de widget, imbriqués compris.
import type { AppConfig } from "../../api/types";

/** Natifs sans effet du manifeste v2 moins `map` et `swipe` (COMPOSABLE_WIDGETS du cœur, parité
 * testée contre builtin_widget_capabilities.json). Extensions : aucune tant que la liste blanche
 * du tenant (B12) n'existe pas. */
export const COMPOSABLE_WIDGETS: ReadonlySet<string> = new Set([
  "addressSearch",
  "basemapGallery",
  "chart",
  "datasetCard",
  "dateRangeFilter",
  "directions",
  "drawer",
  "featureReport",
  "filter",
  "gallery",
  "image",
  "indicator",
  "list",
  "modal",
  "nav",
  "pivot",
  "richSection",
  "selectFilter",
  "sliderFilter",
  "table",
  "tabs",
  "text",
  "timePlayer",
  "variableInput",
]);

const isObject = (v: unknown): v is Record<string, unknown> =>
  typeof v === "object" && v !== null && !Array.isArray(v);

/** Tout nœud portant `widget: string`, à toute profondeur (miroir de `widget_nodes` du cœur). */
function widgetTypes(node: unknown, out: string[] = []): string[] {
  if (Array.isArray(node)) node.forEach((v) => widgetTypes(v, out));
  else if (isObject(node)) {
    if (typeof node.widget === "string") out.push(node.widget);
    Object.values(node).forEach((v) => widgetTypes(v, out));
  }
  return out;
}

/** Document rendable, ou `null` s'il doit être écarté sans rendu. */
export function ephemeralUiDocument(args: unknown): AppConfig | null {
  const doc = isObject(args) ? args.document : undefined;
  if (!isObject(doc) || doc.kind !== "dashboard") return null;
  // `pages: []` est ce que renvoie la normalisation du cœur (model_dump) : une page implicite.
  if (doc.pages != null && !(Array.isArray(doc.pages) && doc.pages.length === 0)) return null;
  if (!isObject(doc.layout) || !Array.isArray(doc.layout.items)) return null;
  const types = widgetTypes(doc.layout);
  return types.every((t) => COMPOSABLE_WIDGETS.has(t)) ? (doc as unknown as AppConfig) : null;
}
