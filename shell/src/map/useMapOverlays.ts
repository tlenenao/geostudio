// SPDX-License-Identifier: Apache-2.0
import { useCallback, useEffect, useRef, type RefObject } from "react";
import type * as maplibregl from "maplibre-gl";
import type { DataRecord, MapConfig, MapLayer, ThemeColors } from "../api/types";
import { applyLayers } from "./mapApplyLayers";
import type { ActiveMapTool } from "./MapTopLeftTools";
import {
  applySelectionHighlight,
  toggleId,
  type FeatureClickOptions,
  type MapSelection,
} from "./mapSelection";

type OnFeatureClick = (record: DataRecord, opts: FeatureClickOptions) => void;

const noop = () => {};

/** Par-dessus les couches de la config : résultat temporaire, puis sélection surlignée. */
export function useMapOverlays({
  mapRef,
  styleLoadedRef,
  layersRef,
  selection,
  resultLayer,
  themeColorsRef,
  activeTool,
  onFeatureClickRef,
}: {
  mapRef: RefObject<maplibregl.Map | null>;
  styleLoadedRef: RefObject<boolean>;
  layersRef: RefObject<MapConfig["layers"]>;
  selection: MapSelection | undefined;
  resultLayer: MapLayer | undefined;
  themeColorsRef: RefObject<ThemeColors | undefined>;
  activeTool: ActiveMapTool;
  onFeatureClickRef: RefObject<OnFeatureClick | undefined>;
}) {
  const selectionRef = useRef(selection);
  const activeToolRef = useRef(activeTool);
  const resultRef = useRef(resultLayer);
  const resultApplied = useRef(new Set<string>());
  const resultHandlers = useRef(new Map());
  useEffect(() => {
    selectionRef.current = selection;
    activeToolRef.current = activeTool;
    resultRef.current = resultLayer;
  });

  const handleFeatureClick = useCallback<OnFeatureClick>(
    (record, opts) => {
      onFeatureClickRef.current?.(record, opts);
      const current = selectionRef.current;
      // Un clic de mesure ne doit pas changer la sélection.
      if (opts.layerId !== current?.layerId || !current || activeToolRef.current === "measure")
        return;
      const id = String(record.id);
      current.onChange(opts.additive ? toggleId(current.ids, id) : [id]);
    },
    [onFeatureClickRef],
  );

  const highlightSelection = useCallback(
    (map: maplibregl.Map) => applySelectionHighlight(map, layersRef.current, selectionRef.current),
    [layersRef],
  );
  // Le résultat se pose à part des couches de la config : l'afficher ne les reconstruit pas (donc
  // ne redemande aucune donnée). Aucun clic : il resterait à distinguer ses entités des autres.
  const applyOverlays = useCallback(
    (map: maplibregl.Map) => {
      applyLayers(
        map,
        resultRef.current ? [resultRef.current] : [],
        resultApplied.current,
        resultHandlers.current,
        new Map(),
        noop,
        noop,
        themeColorsRef.current,
      );
      highlightSelection(map);
    },
    [highlightSelection, themeColorsRef],
  );
  // Avant une reconstruction des couches : MapLibre refuse de retirer une source référencée.
  const releaseSelection = useCallback(
    (map: maplibregl.Map) => applySelectionHighlight(map, [], undefined),
    [],
  );

  const key = selection ? JSON.stringify([selection.layerId, selection.ids]) : "";
  useEffect(() => {
    const map = mapRef.current;
    if (map && styleLoadedRef.current) highlightSelection(map);
  }, [key, mapRef, styleLoadedRef, highlightSelection]);

  useEffect(() => {
    const map = mapRef.current;
    if (map && styleLoadedRef.current) applyOverlays(map);
  }, [resultLayer, mapRef, styleLoadedRef, applyOverlays]);

  return { handleFeatureClick, applyOverlays, highlightSelection, releaseSelection };
}
