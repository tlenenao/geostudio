// SPDX-License-Identifier: Apache-2.0
import type * as maplibregl from "maplibre-gl";
import type { MapConfig } from "../api/types";
import { t } from "../i18n";
import { MapFeatureList } from "./MapFeatureList";
import { MapMeasureSketchToolbar } from "./MapMeasureSketchToolbar";
import "../i18n/domains/map";

type FeatureItem = Parameters<Parameters<typeof MapFeatureList>[0]["onSelect"]>[0];

/** P30.05 : libellés des contrôles MapLibre traduits ; F07 : gestes coopératifs compris. */
export function mapLibreLocale(): Record<string, string> {
  return {
    "Map.Title": t("mapView.localeMapTitle"),
    "AttributionControl.ToggleAttribution": t("mapView.localeToggleAttribution"),
    "AttributionControl.MapFeedback": t("mapView.localeMapFeedback"),
    "LogoControl.Title": t("mapView.localeLogoTitle"),
    "CooperativeGesturesHandler.WindowsHelpText": t("mapView.localeCooperativeWindows"),
    "CooperativeGesturesHandler.MacHelpText": t("mapView.localeCooperativeMac"),
    "CooperativeGesturesHandler.MobileHelpText": t("mapView.localeCooperativeMobile"),
  };
}

/** F07 : une seule rangée en haut à gauche — la liste d'entités et la barre de mesure étaient
 * toutes deux en `absolute left-2 top-2` et se recouvraient ; empilées, elles masqueraient la
 * moitié d'une carte de téléphone. */
export function MapTopLeftTools({
  map,
  layers,
  interactiveTools,
  onSelect,
  onToolsActiveChange,
}: {
  map: maplibregl.Map | null;
  layers: MapConfig["layers"];
  interactiveTools?: boolean;
  onSelect: (item: FeatureItem) => void;
  onToolsActiveChange: (active: boolean) => void;
}) {
  const popupLayerIds = layers.filter((l) => "popup" in l && l.popup).map((l) => l.id);
  return (
    <div className="absolute left-2 top-2 z-10 flex flex-wrap items-start gap-1">
      {map && popupLayerIds.length > 0 && (
        <MapFeatureList map={map} popupLayerIds={popupLayerIds} onSelect={onSelect} />
      )}
      {interactiveTools && map && (
        <MapMeasureSketchToolbar map={map} onActiveChange={onToolsActiveChange} />
      )}
    </div>
  );
}
