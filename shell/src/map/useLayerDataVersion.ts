// SPDX-License-Identifier: Apache-2.0
import { useEffect, useRef, type RefObject } from "react";
import type * as maplibregl from "maplibre-gl";
import type { MapConfig } from "../api/types";

type Layers = MapConfig["layers"];
const fromCollection = (url: string) => /\/collections\/[^/]+\/(tiles\/|items)/.test(url);

/** Couches dont l'adresse porte la version des données : toute (re)construction de source lit
 *  l'état courant. Tuiles : `_v` contourne le cache HTTP (`max-age=300`), le cœur l'ignore.
 *  deck.gl ne relit que si l'adresse change : fragment, jamais envoyé au cœur. */
export function withDataVersion(layers: Layers, version: number | undefined): Layers {
  if (!version) return layers;
  return layers.map((l) => {
    if (l.kind === "vector" && fromCollection(l.tilesUrl))
      return {
        ...l,
        tilesUrl: `${l.tilesUrl}${l.tilesUrl.includes("?") ? "&" : "?"}_v=${version}`,
      };
    if (l.kind === "deck" && fromCollection(l.dataUrl))
      return { ...l, dataUrl: `${l.dataUrl}#v=${version}` };
    return l;
  });
}

/** REV-603 : quand `version` change (saisie, événement en direct), les couches nourries par une
 *  collection se relisent en place, sans être reconstruites. `layersRef` porte des couches déjà
 *  versionnées (`withDataVersion`). */
export function useLayerDataVersion(
  mapRef: RefObject<maplibregl.Map | null>,
  layersRef: RefObject<Layers>,
  version: number | undefined,
  syncDeck: (map: maplibregl.Map) => void,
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
      if (l.kind === "feature") void (source as maplibregl.GeoJSONSource).setData(l.data ?? l.url);
      else if (l.kind === "vector" && fromCollection(l.tilesUrl))
        (source as maplibregl.VectorTileSource).setTiles([l.tilesUrl]);
    }
    if (layersRef.current.some((l) => l.kind === "deck")) syncDeck(map);
  }, [mapRef, layersRef, version, syncDeck]);
}

/** Couche locale dont les données changent sous le même id : `data` est hors de `layersKey`
 *  (`mapRelevantLayer`), la source est donc mise à jour en place. */
export function useLocalLayerData(mapRef: RefObject<maplibregl.Map | null>, layers: Layers): void {
  const seen = useRef(new Map<string, unknown>());
  useEffect(() => {
    for (const l of layers) {
      if (l.kind !== "feature") continue;
      const changed = seen.current.has(l.id) && seen.current.get(l.id) !== l.data;
      seen.current.set(l.id, l.data);
      const source = changed ? mapRef.current?.getSource(l.id) : undefined;
      if (source) void (source as maplibregl.GeoJSONSource).setData(l.data ?? l.url);
    }
  }, [mapRef, layers]);
}
