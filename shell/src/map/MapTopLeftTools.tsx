// SPDX-License-Identifier: Apache-2.0
import { lazy, Suspense, useCallback, useEffect, useState } from "react";
import type * as maplibregl from "maplibre-gl";
import type { MapConfig } from "../api/types";
import { t } from "../i18n";
import { MapFeatureList } from "./MapFeatureList";
import type { MapSelection } from "./mapSelection";
import "../i18n/domains/map";

// Chargés à la demande : la plupart des cartes n'ont ni mesure ni sélection.
const MapMeasureSketchToolbar = lazy(() =>
  import("./MapMeasureSketchToolbar").then((m) => ({ default: m.MapMeasureSketchToolbar })),
);
const MapSelectionTool = lazy(() =>
  import("./MapSelectionTool").then((m) => ({ default: m.MapSelectionTool })),
);

type FeatureItem = Parameters<Parameters<typeof MapFeatureList>[0]["onSelect"]>[0];

/** Outil qui capte les gestes sur la carte ; un seul à la fois. */
export type ActiveMapTool = "measure" | "select" | null;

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
  selection,
  onSelect,
  onToolChange,
}: {
  map: maplibregl.Map | null;
  layers: MapConfig["layers"];
  interactiveTools?: boolean;
  selection?: MapSelection;
  onSelect: (item: FeatureItem) => void;
  onToolChange: (tool: ActiveMapTool) => void;
}) {
  const popupLayerIds = layers
    .filter((l) => ("popup" in l && l.popup) || l.id === selection?.layerId)
    .map((l) => l.id);
  const [requested, setTool] = useState<ActiveMapTool>(null);
  const tool = requested === "select" && !selection ? null : requested;
  useEffect(() => onToolChange(tool), [tool, onToolChange]);
  const setMeasuring = useCallback(
    (active: boolean) => setTool((prev) => (active ? "measure" : prev === "measure" ? null : prev)),
    [],
  );
  const setSelecting = useCallback(
    (active: boolean) => setTool((prev) => (active ? "select" : prev === "select" ? null : prev)),
    [],
  );
  return (
    <div className="pointer-events-none absolute left-2 top-2 z-10 flex flex-wrap items-start gap-1 *:pointer-events-auto">
      {map && popupLayerIds.length > 0 && (
        <MapFeatureList
          map={map}
          popupLayerIds={popupLayerIds}
          onSelect={onSelect}
          selection={selection}
        />
      )}
      {interactiveTools && map && (
        <Suspense fallback={null}>
          <MapMeasureSketchToolbar
            map={map}
            onActiveChange={setMeasuring}
            suspended={tool === "select"}
          />
        </Suspense>
      )}
      {selection && map && (
        <Suspense fallback={null}>
          <MapSelectionTool
            map={map}
            selection={selection}
            active={tool === "select"}
            onActiveChange={setSelecting}
          />
        </Suspense>
      )}
    </div>
  );
}
