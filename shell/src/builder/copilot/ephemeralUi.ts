// SPDX-License-Identifier: Apache-2.0
// ADR 0043 § 2 : le shell revalide, par défense en profondeur, le document `renderEphemeralUi`
// émis par le cœur (`core/app/configs/ephemeral_ui.py`). Il ne refait pas la validation complète :
// seulement la forme rendue (dashboard d'une page) et les types de widget, imbriqués compris.
import type { AppConfig } from "../../api/types";

/** Natifs sans effet du manifeste v2 moins `map` et `swipe` (COMPOSABLE_WIDGETS du cœur, parité
 * testée contre builtin_widget_capabilities.json). Extensions : celles que le cœur a admises
 * (`extensionIds`, liste blanche du tenant) ; leur rendu passe toujours par la sandbox. */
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

/** Natifs exclus (à effet, `map`, `swipe`) : avec COMPOSABLE_WIDGETS, tous les natifs (parité
 * testée). Un nom natif n'est jamais accepté comme id d'extension. */
export const EXCLUDED_NATIVES: ReadonlySet<string> = new Set([
  "analysis",
  "button",
  "form",
  "hero",
  "map",
  "swipe",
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

/** Ids d'extension annoncés par le cœur, hors noms natifs (un natif n'est jamais une extension). */
function extensionIds(args: Record<string, unknown>): Set<string> {
  const ids = Array.isArray(args.extensionIds) ? args.extensionIds : [];
  return new Set(
    ids.filter(
      (id): id is string =>
        typeof id === "string" && !COMPOSABLE_WIDGETS.has(id) && !EXCLUDED_NATIVES.has(id),
    ),
  );
}

/** Document rendable, ou `null` s'il doit être écarté sans rendu. */
export function ephemeralUiDocument(args: unknown): AppConfig | null {
  if (!isObject(args) || ephemeralUiMounts(args) === null) return null;
  const doc = args.document;
  if (!isObject(doc) || doc.kind !== "dashboard") return null;
  // `pages: []` est ce que renvoie la normalisation du cœur (model_dump) : une page implicite.
  if (doc.pages != null && !(Array.isArray(doc.pages) && doc.pages.length === 0)) return null;
  if (!isObject(doc.layout) || !Array.isArray(doc.layout.items)) return null;
  const extensions = extensionIds(args);
  const types = widgetTypes(doc.layout);
  return types.every((t) => COMPOSABLE_WIDGETS.has(t) || extensions.has(t))
    ? (doc as unknown as AppConfig)
    : null;
}

/** ADR 0043 § 4 : extension qui contacte des hôtes ou déclare des effets, montée seulement après
 * un clic confirmé par le cœur (jeton signé lié à l'utilisateur, l'extension et `uiSha256`). */
export type EphemeralMount = {
  extensionId: string;
  connectHosts: string[];
  effects: string[];
  mountToken: string;
};

const isStrings = (v: unknown): v is string[] =>
  Array.isArray(v) && v.every((s) => typeof s === "string");

const isMount = (m: unknown): m is EphemeralMount =>
  isObject(m) &&
  typeof m.extensionId === "string" &&
  typeof m.mountToken === "string" &&
  isStrings(m.connectHosts) &&
  isStrings(m.effects);

/** Montages à confirmer, ou `null` si une entrée est mal formée : fermé par défaut, le document
 * entier est alors écarté (une extension à hôtes ne doit jamais être montée faute d'entrée). */
export function ephemeralUiMounts(args: unknown): EphemeralMount[] | null {
  const mounts = isObject(args) ? (args.mounts ?? []) : [];
  return Array.isArray(mounts) && mounts.every(isMount) ? mounts : null;
}

/** ADR 0043 § 5 : appel `create_item` d'un dashboard, signé par le cœur avec le document ;
 * « Enregistrer comme application » le renvoie tel quel par `confirmWrite`. */
export type EphemeralSave = {
  name: "create_item";
  arguments: Record<string, unknown>;
  confirmToken: string;
};

/** Proposition d'enregistrement, ou `null` si absente ou mal formée (pas de bouton). */
export function ephemeralUiSaveAs(args: unknown): EphemeralSave | null {
  const save = isObject(args) ? args.saveAs : null;
  return isObject(save) &&
    save.name === "create_item" &&
    isObject(save.arguments) &&
    save.arguments.kind === "dashboard" &&
    typeof save.confirmToken === "string"
    ? (save as EphemeralSave)
    : null;
}
