// SPDX-License-Identifier: Apache-2.0
// Surface MapLibre du renderer DOM (P06, ADR 0042 § 8), chargée à la demande : mêmes options
// que `MapView` (fond, vue, libellés des contrôles), entités dessinées depuis les enregistrements
// déjà résolus par l'hôte (source GeoJSON en mémoire, jamais une URL de collection : le renderer
// ne lit aucune donnée lui-même).
import "maplibre-gl/dist/maplibre-gl.css";
import "../../map/maplibreWorkerSetup";
import * as maplibregl from "maplibre-gl";
import type { DataRecord } from "../../api/types";
import { t } from "../../i18n";
import "../../i18n/domains/map";
import { BLANK_BASEMAP, resolveBasemapStyle } from "../../map/basemaps";
import { addTypedLayer, layerTypeFor } from "../../map/mapLayerBuild";

function kindOf(geometry: unknown): "point" | "line" | "polygon" {
  const type = (geometry as { type?: string } | null)?.type ?? "";
  return type.endsWith("Point") ? "point" : type.endsWith("LineString") ? "line" : "polygon";
}

export function mountMap(
  container: HTMLElement,
  props: Record<string, unknown>,
  records: DataRecord[],
): maplibregl.Map {
  // Sans fond choisi : le fond vierge, sans réseau (l'hôte ne dit pas si les fonds externes
  // sont permis, AUD-122).
  const map = new maplibregl.Map({
    container,
    style: resolveBasemapStyle(String(props.basemapStyle || BLANK_BASEMAP.style)),
    locale: {
      "Map.Title": t("mapView.localeMapTitle"),
      "AttributionControl.ToggleAttribution": t("mapView.localeToggleAttribution"),
      "AttributionControl.MapFeedback": t("mapView.localeMapFeedback"),
      "LogoControl.Title": t("mapView.localeLogoTitle"),
    },
    center: (props.center as [number, number] | undefined) ?? [2.4, 46.6],
    zoom: Number(props.zoom ?? 5),
    pitch: Number(props.cameraPitch ?? 0),
    bearing: Number(props.cameraBearing ?? 0),
  });
  const features = records
    .filter((r) => r.geometry)
    .map((r) => ({
      type: "Feature" as const,
      id: r.id,
      properties: r.properties,
      geometry: r.geometry as GeoJSON.Geometry,
    }));
  if (features.length)
    map.on("load", () => {
      map.addSource("ds", { type: "geojson", data: { type: "FeatureCollection", features } });
      // Sans symbologie (hors sous-ensemble sinon) : peinture par défaut, comme `MapView`.
      addTypedLayer(map, {
        id: "ds",
        type: layerTypeFor(kindOf(features[0].geometry)),
        source: "ds",
        paint: {},
      });
    });
  return map;
}
