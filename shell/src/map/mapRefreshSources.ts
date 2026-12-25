// SPDX-License-Identifier: Apache-2.0
import * as maplibregl from "maplibre-gl";
import type { MapConfig } from "../api/types";
import { buildLabelFeatureCollection } from "./labelSource";
import { generateDots } from "../builder/widgets/advancedSymbology";
import { MIXED_GEOMETRY_SUBLAYERS } from "./mapLayerBuild";
import "../i18n/domains/map";

// Remplit les sources d'étiquettes depuis les entités RÉELLEMENT chargées.
// Déclenché sur `idle` : querySourceFeatures ne parcourt que les tuiles
// rendables (getRenderableIds), donc l'appeler plus tôt renvoie du vide.
export function refreshLabelSources(
  map: maplibregl.Map,
  layers: MapConfig["layers"],
  // Ref-backed, par instance de MapView — voir lastLabelPayloadsRef. Passé
  // en paramètre plutôt que fermé sur une variable de portée module : deux
  // <MapView> peuvent partager un `layer.id` (deux widgets carte sur le même
  // tableau de bord affichant la même collection), et un Map de portée
  // module aurait alors partagé cette même entrée de garde entre les deux
  // instances (revue post-Task 14).
  lastLabelPayloads: Map<string, string>,
  // AUD-049 : fenêtre du lecteur temps ; une entité hors fenêtre n'a ni étiquette ni point.
  timeRange?: { from: string; to: string } | null,
) {
  refreshDotSources(map, layers, lastLabelPayloads, timeRange);
  for (const layer of layers) {
    if (!layer.visible) continue;
    if (layer.kind !== "vector" && layer.kind !== "feature") continue;
    const label = layer.symbology?.label;
    if (!label) continue;
    const sourceId = `${layer.id}__labels`;
    const source = map.getSource(sourceId) as { setData?: (d: unknown) => void } | undefined;
    if (!source?.setData) {
      // Couche d'étiquettes non posée (style pas encore chargé) : ce n'est PAS une
      // anomalie ici, addLabelLayer a déjà averti une fois. Ne pas journaliser
      // à chaque `idle`.
      continue;
    }
    // sourceLayer est OBLIGATOIRE sur une source vecteur (sinon la requête
    // renvoie zéro entité, sans erreur) et doit être ABSENT sur du GeoJSON.
    const features = timeWindowed(
      layer,
      layer.kind === "vector"
        ? map.querySourceFeatures(layer.id, { sourceLayer: layer.sourceLayer })
        : map.querySourceFeatures(layer.id),
      timeRange,
    );
    const collection = buildLabelFeatureCollection(
      features.map((f) => ({
        id: f.id,
        properties: (f.properties ?? {}) as Record<string, unknown>,
        geometry: f.geometry,
      })),
      label.template,
      { pkColumn: layer.kind === "vector" ? layer.pkColumn : undefined },
    );
    // GARDE D'IDEMPOTENCE (constat N3). Le JSON.stringify est le même travail
    // que celui que _updateWorkerData ferait de toute façon derrière setData :
    // il ne coûte donc rien de plus dans le cas « ça a changé », et il évite
    // TOUT le reste (aller-retour worker + re-tuilage + repaint + nouvel idle)
    // dans le cas « rien n'a changé », qui est le cas de tous les idle
    // consécutifs sur une carte immobile.
    const serialized = JSON.stringify(collection);
    if (lastLabelPayloads.get(sourceId) === serialized) continue;
    lastLabelPayloads.set(sourceId, serialized);
    source.setData(collection);
  }
}

// Couches `vector` à `timeField` : ne garde que les entités de la fenêtre (les `feature`
// sont déjà filtrées côté cœur par `datetime=`).
function timeWindowed<F extends { properties?: unknown }>(
  layer: MapConfig["layers"][number],
  features: F[],
  range: { from: string; to: string } | null | undefined,
): F[] {
  if (!range || layer.kind !== "vector" || !layer.timeField) return features;
  const field = layer.timeField;
  return features.filter((f) =>
    inTimeWindow(f.properties as Record<string, unknown> | null | undefined, field, range),
  );
}

// ARC-17 : remplit les sources de points Dot Density depuis les polygones
// chargés (même mécanique et même garde d'idempotence que les étiquettes ;
// déterministe, donc un `idle` sur carte immobile ne repose rien).
function refreshDotSources(
  map: maplibregl.Map,
  layers: MapConfig["layers"],
  lastPayloads: Map<string, string>,
  timeRange?: { from: string; to: string } | null,
) {
  for (const layer of layers) {
    if (!layer.visible || (layer.kind !== "vector" && layer.kind !== "feature")) continue;
    const adv = layer.symbology?.advanced;
    if (adv?.kind !== "dotDensity") continue;
    const sourceId = `${layer.id}__dotsrc`;
    const source = map.getSource(sourceId) as { setData?: (d: unknown) => void } | undefined;
    if (!source?.setData) continue;
    const features = timeWindowed(
      layer,
      layer.kind === "vector"
        ? map.querySourceFeatures(layer.id, { sourceLayer: layer.sourceLayer })
        : map.querySourceFeatures(layer.id),
      timeRange,
    );
    const collection = generateDots(
      features.map((f) => ({
        id: f.id ?? (layer.kind === "vector" ? f.properties?.[layer.pkColumn ?? ""] : undefined),
        properties: (f.properties ?? {}) as Record<string, unknown>,
        geometry: f.geometry,
      })),
      adv,
    );
    const serialized = JSON.stringify(collection);
    if (lastPayloads.get(sourceId) === serialized) continue;
    lastPayloads.set(sourceId, serialized);
    source.setData(collection);
  }
}

// `data` (couche locale) est exclu aussi : jusqu'à 5 000 entités à sérialiser à chaque rendu ;
// l'id de la couche change avec le résultat.
// Projection d'une couche sur ce que MapLibre/deck.gl en consomment : `popup`
// n'est jamais lu par le moteur cartographique, seulement par le rendu React
// d'un clic déjà survenu (cf. layersKey dans MapView).
export function mapRelevantLayer(layer: MapConfig["layers"][number]) {
  if ("popup" in layer || "data" in layer) {
    const { popup: _popup, data: _data, ...rest } = layer as typeof layer & { data?: unknown };
    return rest;
  }
  return layer;
}

// REV-304 : fenêtre temporelle sur les couches `vector` déclarant un
// `timeField`, par setFilter sur les sous-couches déjà posées — jamais en
// recréant sources et couches (une tuile rechargée à chaque pas du lecteur).
// `bases` mémorise le filtre d'origine de chaque sous-couche (celui posé par
// applyLayers) pour ne jamais empiler les clauses temporelles ; MapView le
// vide chaque fois que applyLayers recrée les couches. Les valeurs MVT d'une
// date sont des chaînes ISO : la comparaison lexicographique est exacte, et
// la borne haute couvre toute la journée `to`. Étiquettes et points de densité
// (alimentés par querySourceFeatures) suivent via `inTimeWindow` (AUD-049).
/** Vrai si l'entité tombe dans la fenêtre (même sémantique que le filtre MapLibre). */
export function inTimeWindow(
  properties: Record<string, unknown> | null | undefined,
  timeField: string,
  range: { from: string; to: string } | null | undefined,
): boolean {
  if (!range) return true;
  const v = properties?.[timeField];
  if (typeof v !== "string") return false;
  return v >= range.from && v <= `${range.to}T23:59:59.999999`;
}

export function applyTimeFilters(
  map: maplibregl.Map,
  layers: MapConfig["layers"],
  range: { from: string; to: string } | null | undefined,
  bases: Map<string, maplibregl.FilterSpecification | undefined>,
): void {
  for (const layer of layers) {
    if (layer.kind !== "vector" || !layer.timeField || !layer.visible) continue;
    const roots =
      layer.geometryKind === undefined
        ? MIXED_GEOMETRY_SUBLAYERS.map((s) => `${layer.id}__${s.suffix}`)
        : [layer.id];
    // REV-304 : les cellules `__agg` sont précalculées par le cœur, sans champ
    // temporel — leurs comptes seraient ceux de toute la période. Pendant qu'une
    // fenêtre est active on les masque (un compte faux est pire qu'une absence) :
    // la couche de détail, filtrée, réapparaît en zoomant.
    const aggId = `${layer.id}__agg`;
    if (map.getLayer(aggId)) {
      if (!bases.has(aggId)) bases.set(aggId, map.getFilter(aggId) ?? undefined);
      map.setFilter(
        aggId,
        (range
          ? ["==", 1, 0]
          : (bases.get(aggId) ?? null)) as maplibregl.FilterSpecification | null,
      );
    }
    // AUD-049 : toutes les sous-couches dérivées lisent la même source MVT ; on filtre
    // aussi les effets (ombre/halo/fusion), pas seulement la couche et son contour.
    const derived = ["", "__icon", "__outline", "__fx_shadow", "__fx_bloom", "__fx_blend"];
    for (const id of roots.flatMap((r) => derived.map((d) => `${r}${d}`))) {
      if (!map.getLayer(id)) continue;
      if (!bases.has(id)) bases.set(id, map.getFilter(id) ?? undefined);
      const base = bases.get(id);
      const time = range
        ? [
            "all",
            [">=", ["get", layer.timeField], range.from],
            ["<=", ["get", layer.timeField], `${range.to}T23:59:59.999999`],
          ]
        : undefined;
      const next = time ? (base ? ["all", base, time] : time) : base;
      map.setFilter(id, (next ?? null) as maplibregl.FilterSpecification | null);
    }
  }
}
