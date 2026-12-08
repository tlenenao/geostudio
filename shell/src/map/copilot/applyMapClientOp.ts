// SPDX-License-Identifier: Apache-2.0
import type { CopilotClientOp, MapConfig, MapLayer } from "../../api/types";
import { t } from "../../i18n";
import "../../i18n/domains/map";

// Renvoie la config suivante, ou un message d'erreur lisible si l'op est refusée.
// Le style catégoriel part avec un domaine vide (convention de l'éditeur de symbologie,
// « à recalculer ») : MapCopilotPanel le remplit ensuite, de façon asynchrone.
export function applyMapClientOp(
  config: MapConfig,
  op: CopilotClientOp,
  makeLayer: (collectionId: string) => MapLayer | null,
): MapConfig | string {
  const args = op.args;
  if (op.op === "addCollectionLayer") {
    const id = String(args.collectionId ?? "");
    if (config.layers.some((l) => "collectionId" in l && l.collectionId === id)) return config;
    const layer = makeLayer(id);
    return layer
      ? { ...config, layers: [...config.layers, layer] }
      : t("mapCopilot.unknownCollection", { id });
  }
  if (op.op === "setMapView") {
    const center = args.center as unknown;
    const zoom = Math.min(22, Math.max(0, Number(args.zoom)));
    if (
      !Array.isArray(center) ||
      center.length !== 2 ||
      !center.every((n) => typeof n === "number" && Number.isFinite(n)) ||
      !Number.isFinite(zoom)
    )
      return t("mapCopilot.invalidView");
    return { ...config, view: { ...config.view, center: center as [number, number], zoom } };
  }
  if (op.op === "setLayerCategoricalStyle") {
    const layerId = String(args.layerId ?? "");
    const field = String(args.field ?? "");
    const layer = config.layers.find((l) => l.id === layerId);
    if (!layer) return t("mapCopilot.unknownLayer", { id: layerId });
    if (layer.kind !== "vector" && layer.kind !== "feature")
      return t("mapCopilot.layerNotStylable", { id: layerId });
    if (!field) return t("mapCopilot.missingField");
    const symbology = {
      ...layer.symbology,
      color: {
        field,
        mode: "categorical" as const,
        palette: "categorical-a" as const,
        domain: { kind: "categorical" as const, values: [] },
        computedAt: "",
      },
    };
    return {
      ...config,
      layers: config.layers.map((l) => (l.id === layerId ? { ...layer, symbology } : l)),
    };
  }
  return t("mapCopilot.unknownOp", { op: op.op });
}
