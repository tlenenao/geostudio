// SPDX-License-Identifier: Apache-2.0
// Sélection multiple d'entités de la couche liée à un widget carte.
import type * as maplibregl from "maplibre-gl";
import type { MapConfig } from "../api/types";
import { highlightColor } from "./mapLayerBuild";

export const MAX_SELECTION = 1000;

export type MapSelection = {
  layerId: string;
  /** Attribut portant la clé quand elle n'est pas dans l'identifiant MapLibre. */
  pkColumn?: string;
  ids: string[];
  onChange: (ids: string[]) => void;
};

export type FeatureClickOptions = { additive: boolean; layerId?: string };

export function toggleId(ids: string[], id: string): string[] {
  return ids.includes(id) ? ids.filter((i) => i !== id) : [...ids, id];
}

export function capSelection(ids: string[]): { ids: string[]; truncated: boolean } {
  return { ids: ids.slice(0, MAX_SELECTION), truncated: ids.length > MAX_SELECTION };
}

/** La clé portée par les attributs prime : l'id MapLibre est un nombre, une clé texte y est altérée
 *  (`01001` devient 1001). Une clé entière de tuile n'existe, elle, que dans l'id (ST_AsMVT). */
export function featureIdOf(
  f: { id?: string | number; properties?: Record<string, unknown> | null },
  pkColumn: string | undefined,
): string | undefined {
  const id = (pkColumn ? f.properties?.[pkColumn] : undefined) ?? f.id;
  return id == null ? undefined : String(id);
}

/** Entités rendues de la couche dans le rectangle (pixels), une seule fois chacune. */
export function idsInBox(
  map: Pick<maplibregl.Map, "queryRenderedFeatures" | "getLayer">,
  layerId: string,
  pkColumn: string | undefined,
  box: [[number, number], [number, number]],
): string[] {
  if (!map.getLayer(layerId)) return [];
  const ids = new Set<string>();
  for (const f of map.queryRenderedFeatures(box, { layers: [layerId] })) {
    if (f.properties && "point_count" in f.properties) continue; // agrégat, pas une entité
    const id = featureIdOf(f, pkColumn);
    if (id !== undefined) ids.add(id);
  }
  return [...ids];
}

const SELECTION_LAYERS = ["__selection__line", "__selection__point"] as const;

/** Surligne la sélection en filtrant la source de la couche : aucune géométrie recopiée (celles de
 *  `queryRenderedFeatures` sont coupées aux tuiles). À appeler avec `undefined` avant de retirer
 *  la source : MapLibre refuse de retirer une source encore référencée. */
export function applySelectionHighlight(
  map: maplibregl.Map,
  layers: MapConfig["layers"],
  selection: MapSelection | undefined,
): void {
  for (const id of SELECTION_LAYERS) if (map.getLayer(id)) map.removeLayer(id);
  if (!selection || selection.ids.length === 0 || !map.getSource(selection.layerId)) return;
  const layer = layers.find((l) => l.id === selection.layerId);
  if (!layer?.visible) return;
  const idExpr = selection.pkColumn
    ? ["coalesce", ["get", selection.pkColumn], ["id"]]
    : ["coalesce", ["id"], ""];
  const match = ["in", ["to-string", idExpr], ["literal", selection.ids]];
  const common = {
    source: selection.layerId,
    ...(layer.kind === "vector" ? { "source-layer": layer.sourceLayer } : {}),
  };
  const isPoint = ["in", ["geometry-type"], ["literal", ["Point", "MultiPoint"]]];
  const color = highlightColor();
  map.addLayer({
    ...common,
    id: SELECTION_LAYERS[0],
    type: "line",
    filter: ["all", ["!", isPoint], match],
    paint: { "line-color": color, "line-width": 3 },
  } as never);
  map.addLayer({
    ...common,
    id: SELECTION_LAYERS[1],
    type: "circle",
    filter: ["all", isPoint, match],
    paint: {
      "circle-radius": 9,
      "circle-opacity": 0,
      "circle-stroke-color": color,
      "circle-stroke-width": 3,
    },
  } as never);
}
