// SPDX-License-Identifier: Apache-2.0
import * as maplibregl from "maplibre-gl";
import type { MapConfig } from "../api/types";

export const TERRAIN_SOURCE_ID = "__terrain__";

export type DeckLayer = Extract<MapConfig["layers"][number], { kind: "deck" }>;
export type Tiles3DMapLayer = Extract<MapConfig["layers"][number], { kind: "tiles3d" }>;

/** SHELL-01 : vrai si la carte a besoin de deck.gl (couche deck ou tiles3d visible). */
export function needsDeck(layers: MapConfig["layers"]): boolean {
  return layers.some((l) => l.visible && (l.kind === "deck" || l.kind === "tiles3d"));
}

// Identity of a *tileset*, not of a layer: re-pointing the same layer id at a
// different tileset URL must invalidate the "already loaded" bookkeeping used
// by the export-readiness gate below.
export function tilesetKey(layer: Tiles3DMapLayer) {
  return `${layer.id}\n${layer.url}`;
}

// Full teardown-then-rebuild on every apply, mirroring applyLayers' pattern
// for the MapLibre-native layer array — simpler than diffing, and the only
// way to pick up a changed tilesUrl (MapLibre raster-dem sources are
// immutable once created).
// P30.01 (t03-012) : deck.gl interleaved attache un device luma au contexte WebGL
// de MapLibre et ne détruit jamais son CanvasContext ; l'écouteur `matchMedia`
// de résolution (DPR) qu'il pose reste alors accroché globalement et retient le
// canvas, donc tout le DOM détaché de l'éditeur (~380 nœuds par ouverture).
// ponytail: accès à `gl.luma` (détail interne de luma.gl 9) ; à retirer si
// deck.gl détruit lui-même ce contexte à `MapboxOverlay.onRemove`.
// REV-293 : en `vite dev`, StrictMode double-monte MapView ; une croissance
// résiduelle y a été mesurée (cf. .superpowers/sdd/backlogB-L5a-293-mesure.txt),
// absente du build de production (e2e/map-editor-leak.spec.ts). Acceptée :
// chaque montage a sa propre carte, la libération n'est appelée qu'une fois
// par carte — une garde d'idempotence (WeakSet) n'y changerait rien.
export function releaseLumaCanvasObserver(map: maplibregl.Map): void {
  try {
    const gl = map.getCanvas().getContext("webgl2") as {
      luma?: { device?: { canvasContext?: { destroy?: () => void } } };
    } | null;
    gl?.luma?.device?.canvasContext?.destroy?.();
  } catch {
    // Libération best-effort : un échec ne doit jamais empêcher map.remove().
  }
}

export function applyTerrain(
  map: maplibregl.Map,
  terrain: MapConfig["terrain"] | null | undefined,
) {
  map.setTerrain(null);
  if (map.getSource(TERRAIN_SOURCE_ID)) map.removeSource(TERRAIN_SOURCE_ID);
  // A blank URL is the transient state right after the author ticks "Activer
  // le terrain 3D" (TerrainPanel emits tilesUrl: "" first). Building a
  // raster-dem source on it fires doomed tile requests for nothing.
  if (!terrain || !terrain.tilesUrl.trim()) return;
  map.addSource(TERRAIN_SOURCE_ID, {
    type: "raster-dem",
    tiles: [terrain.tilesUrl],
    tileSize: 256,
    encoding: terrain.encoding,
  });
  map.setTerrain({ source: TERRAIN_SOURCE_ID, exaggeration: terrain.exaggeration ?? 1 });
}
