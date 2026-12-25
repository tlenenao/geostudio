// SPDX-License-Identifier: Apache-2.0
import { useCallback, useEffect, useRef, type RefObject } from "react";
import type * as maplibregl from "maplibre-gl";
import type { DataRecord, MapConfig } from "../api/types";
import type { ActiveMapTool } from "./MapTopLeftTools";
import {
  applySelectionHighlight,
  toggleId,
  type FeatureClickOptions,
  type MapSelection,
} from "./mapSelection";

type OnFeatureClick = (record: DataRecord, opts: FeatureClickOptions) => void;

/** Sélection de MapView : clic sur une entité et surbrillance. */
export function useMapSelection({
  mapRef,
  styleLoadedRef,
  layersRef,
  selection,
  activeTool,
  onFeatureClickRef,
}: {
  mapRef: RefObject<maplibregl.Map | null>;
  styleLoadedRef: RefObject<boolean>;
  layersRef: RefObject<MapConfig["layers"]>;
  selection: MapSelection | undefined;
  activeTool: ActiveMapTool;
  onFeatureClickRef: RefObject<OnFeatureClick | undefined>;
}) {
  const selectionRef = useRef(selection);
  const activeToolRef = useRef(activeTool);
  useEffect(() => {
    selectionRef.current = selection;
    activeToolRef.current = activeTool;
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

  return { handleFeatureClick, highlightSelection, releaseSelection };
}
