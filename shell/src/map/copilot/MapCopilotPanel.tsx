// SPDX-License-Identifier: Apache-2.0
// GEO-17 : copilote de l'éditeur de carte. Surface `map_editor` sans écriture serveur —
// toute modification passe par des clientOps appliqués au brouillon.
import { useInstanceInfo, useLayerSources } from "../../api/hooks";
import { useItemClient } from "../../api/ItemClientProvider";
import type { CopilotClientOp, MapConfig, MapLayer } from "../../api/types";
import { CopilotChat } from "../../builder/copilot/CopilotChat";
import { CopilotUnavailable } from "../../builder/copilot/CopilotUnavailable";
import { computeColorDomain } from "../../builder/widgets/mapSymbology";
import { t } from "../../i18n";
import "../../i18n/domains/map";
import { toMapLayer } from "../LayerPicker";
import { applyMapClientOp } from "./applyMapClientOp";
import { MAP_CLIENT_TOOLS } from "./mapClientTools";

type Change = MapConfig | ((current: MapConfig) => MapConfig);

export function MapCopilotPanel({
  config,
  onChange,
}: {
  config: MapConfig;
  onChange: (next: Change) => void;
}) {
  const enabled = useInstanceInfo().data?.copilotEnabled === true;
  const client = useItemClient();
  const sources = useLayerSources({ enabled });
  // Le copilote ne peut pas inventer une collection : seules les sources déjà listées.
  const makeLayer = (collectionId: string): MapLayer | null => {
    const s = sources.data?.find((x) => x.kind === "vector" && x.collectionId === collectionId);
    return s ? toMapLayer(s) : null;
  };

  // Le domaine catégoriel est figé dans le document (invariant SP-25) : on le calcule
  // après coup, sur la couche telle qu'elle est alors dans le brouillon.
  async function fillDomain(layerId: string, field: string, collectionId: string) {
    try {
      const domain = await computeColorDomain(
        { field, mode: "categorical" },
        {
          runStatistics: (query) =>
            client.queryDataSource({
              id: `map-copilot-${collectionId}`,
              type: "statistics",
              service: "core",
              layer: collectionId,
              query,
            }),
          sampleField: async () => [],
        },
      );
      onChange((c) => ({
        ...c,
        layers: c.layers.map((l) =>
          l.id === layerId &&
          (l.kind === "vector" || l.kind === "feature") &&
          l.symbology?.color?.field === field
            ? {
                ...l,
                symbology: {
                  ...l.symbology,
                  color: { ...l.symbology.color, domain, computedAt: new Date().toISOString() },
                },
              }
            : l,
        ),
      }));
    } catch {
      // Domaine vide : l'éditeur de symbologie propose « recalculer ».
    }
  }

  function onClientOps(ops: CopilotClientOp[]) {
    let current = config;
    const results = ops.map((op) => {
      const next = applyMapClientOp(current, op, makeLayer);
      if (typeof next === "string") return next;
      current = next;
      if (op.op === "setLayerCategoricalStyle") {
        const layer = current.layers.find((l) => l.id === op.args.layerId);
        if (layer?.kind === "vector" && layer.collectionId)
          void fillDomain(layer.id, String(op.args.field), layer.collectionId);
      }
      return true;
    });
    onChange(current);
    return results;
  }

  if (!enabled) return <CopilotUnavailable />;
  return (
    <section aria-label={t("mapCopilot.label")} className="flex flex-col gap-2">
      <h3 className="text-sm font-medium text-ink">{t("mapCopilot.label")}</h3>
      <CopilotChat
        surface="map_editor"
        contextPayload={{
          basemap: config.basemap,
          view: config.view,
          layers: config.layers.map((l) => ({
            id: l.id,
            title: l.title,
            kind: l.kind,
            collectionId: "collectionId" in l ? l.collectionId : undefined,
          })),
        }}
        clientTools={MAP_CLIENT_TOOLS}
        opLabels={{
          addCollectionLayer: t("mapCopilot.addLayer"),
          setMapView: t("mapCopilot.setView"),
          setLayerCategoricalStyle: t("mapCopilot.style"),
        }}
        onClientOps={onClientOps}
      />
    </section>
  );
}
