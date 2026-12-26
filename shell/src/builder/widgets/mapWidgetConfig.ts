// SPDX-License-Identifier: Apache-2.0
// D13 : le widget carte référence un item `map` (props.mapItemId). Les réglages inline
// (fond, terrain, vue, couches) ne sont plus produits par le builder ; ils restent lus pour
// une config importée ou écrite par un agent avant conversion (cf. migration 0251).
import type {
  DataRecord,
  MapConfig,
  MapLayer,
  MapTerrainConfig,
  WidgetItem,
} from "../../api/types";

// Même liste que `INLINE_MAP_KEYS` de core/app/configs/map_widgets.py.
export const INLINE_MAP_KEYS = [
  "basemapStyle",
  "terrain",
  "center",
  "zoom",
  "cameraPitch",
  "cameraBearing",
  "layers",
] as const;

export function hasInlineMapSettings(props: Record<string, unknown>): boolean {
  return INLINE_MAP_KEYS.some((k) => {
    const v = props[k];
    return v !== undefined && v !== null && v !== "" && !(Array.isArray(v) && v.length === 0);
  });
}

export function inlineMapConfig(props: Record<string, unknown>, fallbackStyle: string): MapConfig {
  return {
    basemap: { style: String(props.basemapStyle ?? fallbackStyle) },
    terrain: (props.terrain as MapTerrainConfig | null | undefined) ?? null,
    view: {
      center: (props.center as [number, number] | undefined) ?? [2.4, 46.6],
      zoom: Number(props.zoom ?? 5),
      pitch: Number(props.cameraPitch ?? 0),
      bearing: Number(props.cameraBearing ?? 0),
    },
    layers: (props.layers as MapLayer[] | undefined) ?? [],
  };
}

function collectionOf(layer: MapLayer): string | undefined {
  return (layer as { collectionId?: string }).collectionId;
}

export function composeWidgetMapConfig(base: MapConfig, overlay: MapLayer | null): MapConfig {
  if (!overlay) return base;
  const replaced = collectionOf(overlay);
  return {
    ...base,
    layers: [...base.layers.filter((l) => !replaced || collectionOf(l) !== replaced), overlay],
  };
}

export function legendLayersOf(
  items: WidgetItem[],
  mapConfigs: Record<string, MapConfig | undefined>,
): MapLayer[] {
  return items
    .filter((item) => item.widget === "map")
    .flatMap((item) => {
      const ref = item.props.mapItemId;
      if (typeof ref === "string" && ref) return mapConfigs[ref]?.layers ?? [];
      return (item.props.layers as MapLayer[] | undefined) ?? [];
    })
    .filter((layer) => layer.visible);
}

/** Ids des items carte référencés (`props.mapItemId`) par les widgets carte d'une config,
 *  pages et widgets imbriqués compris, sans doublon — miroir de `map_item_ids`
 *  (core/app/configs/map_widgets.py). */
export function mapItemIdsOf(node: unknown, found: string[] = []): string[] {
  if (Array.isArray(node)) {
    node.forEach((child) => mapItemIdsOf(child, found));
  } else if (node && typeof node === "object") {
    const obj = node as Record<string, unknown>;
    const ref = (obj.props as Record<string, unknown> | undefined)?.mapItemId;
    if (obj.widget === "map" && typeof ref === "string" && ref && !found.includes(ref)) {
      found.push(ref);
    }
    Object.values(obj).forEach((child) => mapItemIdsOf(child, found));
  }
  return found;
}

/** Clés primaires texte : MapLibre ne garde qu'un identifiant numérique (`01001` devient 1001), donc
 *  la couche se nourrit des enregistrements déjà chargés, clé brute en attribut. `null` pour des
 *  clés numériques : la carte lit alors l'adresse. */
export function textKeyedData(
  records: DataRecord[] | undefined,
  pkColumn: string | undefined,
): GeoJSON.FeatureCollection | null {
  if (!pkColumn || !records?.some((r) => String(Number(r.id)) !== String(r.id))) return null;
  return {
    type: "FeatureCollection",
    features: records
      .filter((r) => r.geometry)
      .map((r) => ({
        type: "Feature",
        id: r.id,
        properties: { ...r.properties, [pkColumn]: r.id },
        geometry: r.geometry as GeoJSON.Geometry,
      })),
  };
}
