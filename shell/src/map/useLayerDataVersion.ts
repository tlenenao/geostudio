// SPDX-License-Identifier: Apache-2.0
import { useEffect, useRef, type RefObject } from "react";
import type * as maplibregl from "maplibre-gl";
import type { MapConfig } from "../api/types";

/** REV-603 : quand `version` change (saisie, événement en direct), les couches nourries par une
 *  collection se relisent en place, sans être reconstruites. `_v` contourne le cache HTTP des
 *  tuiles (`max-age=300`) ; le cœur l'ignore. */
export function useLayerDataVersion(
  mapRef: RefObject<maplibregl.Map | null>,
  layersRef: RefObject<MapConfig["layers"]>,
  version: number | undefined,
): void {
  const seen = useRef(version);
  useEffect(() => {
    if (seen.current === version) return;
    seen.current = version;
    const map = mapRef.current;
    if (!map) return;
    for (const l of layersRef.current) {
      const source = map.getSource(l.id);
      if (!source) continue;
      if (l.kind === "feature") void (source as maplibregl.GeoJSONSource).setData(l.url);
      else if (l.kind === "vector" && /\/collections\/[^/]+\/tiles\//.test(l.tilesUrl)) {
        const sep = l.tilesUrl.includes("?") ? "&" : "?";
        (source as maplibregl.VectorTileSource).setTiles([`${l.tilesUrl}${sep}_v=${version}`]);
      }
    }
  }, [mapRef, layersRef, version]);
}
