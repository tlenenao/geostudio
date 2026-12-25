// SPDX-License-Identifier: Apache-2.0
import { useEffect, type RefObject } from "react";
import type * as maplibregl from "maplibre-gl";
import type { MapConfig, ThemeColors } from "../api/types";
import { onThemeChange } from "../lib/theme";
import { BLANK_BACKGROUND_ID, BLANK_BASEMAP, blankBackgroundColor } from "./basemaps";
import { aggregateDefaultColor, HIGHLIGHT_ID, highlightColor } from "./mapLayerBuild";

/** REV-285 (e) : bascule clair/sombre -> setPaintProperty en place (ni carte, ni sources, ni
 *  couches recréées). Une couleur fixée par la symbologie ou par themeColors.primary n'est pas
 *  dérivée du thème : on n'y touche pas. */
export function useMapThemeSync({
  mapRef,
  styleLoadedRef,
  layersRef,
  themeColorsRef,
  basemapStyleRef,
  highlightSelection,
}: {
  mapRef: RefObject<maplibregl.Map | null>;
  styleLoadedRef: RefObject<boolean>;
  layersRef: RefObject<MapConfig["layers"]>;
  themeColorsRef: RefObject<ThemeColors | undefined>;
  basemapStyleRef: RefObject<string>;
  highlightSelection: (map: maplibregl.Map) => void;
}): void {
  useEffect(
    () =>
      onThemeChange(() => {
        const map = mapRef.current;
        if (!map || !styleLoadedRef.current) return;
        // AUD-126 : le fond vierge souverain suit le thème (jeton --gs-map-land).
        if (map.getLayer(BLANK_BACKGROUND_ID) && basemapStyleRef.current === BLANK_BASEMAP.style) {
          map.setPaintProperty(BLANK_BACKGROUND_ID, "background-color", blankBackgroundColor());
        }
        if (map.getLayer(HIGHLIGHT_ID)) {
          map.setPaintProperty(HIGHLIGHT_ID, "line-color", highlightColor());
        }
        highlightSelection(map);
        if (themeColorsRef.current?.primary) return;
        for (const l of layersRef.current) {
          if (l.kind === "vector" && map.getLayer(`${l.id}__agg`)) {
            map.setPaintProperty(`${l.id}__agg`, "circle-color", aggregateDefaultColor());
          }
        }
      }),
    [mapRef, styleLoadedRef, layersRef, themeColorsRef, basemapStyleRef, highlightSelection],
  );
}
