// SPDX-License-Identifier: Apache-2.0
// GEO-17 : copilote de l'éditeur de carte. Surface `map_editor` sans écriture serveur —
// toute modification passe par des clientOps appliqués au brouillon.
import { useRef, useState } from "react";
import { useQueries } from "@tanstack/react-query";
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
import { qk } from "../../api/queryKeys";

type Change = MapConfig | ((current: MapConfig) => MapConfig);

export function MapCopilotPanel({
  config,
  onChange,
}: {
  config: MapConfig;
  // `record: false` : écriture hors historique (le domaine calculé fusionne dans l'entrée de l'op).
  onChange: (next: Change, opts?: { record?: boolean }) => void;
}) {
  const enabled = useInstanceInfo().data?.copilotEnabled === true;
  const client = useItemClient();
  const sources = useLayerSources({ enabled });
  // Le copilote ne peut pas inventer une collection : seules les sources déjà listées.
  // Dernier brouillon rendu : les ops du tour s'appliquent dessus (édition manuelle/undo comprise).
  const latest = useRef(config);
  latest.current = config;
  const [domainFailure, setDomainFailure] = useState<string | null>(null);
  // Schémas des collections déjà sur la carte : valident le champ avant l'op (lecture synchrone).
  const collectionIds = [
    ...new Set(
      config.layers.flatMap((l) => (l.kind === "vector" && l.collectionId ? [l.collectionId] : [])),
    ),
  ];
  const schemas = useQueries({
    queries: collectionIds.map((id) => ({
      queryKey: qk.collectionSchema(id),
      queryFn: () => client.getCollectionSchema(id),
      enabled,
      staleTime: 60_000,
    })),
  });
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
      onChange(
        (c) => ({
          ...c,
          layers: c.layers.map((l) =>
            l.id === layerId &&
            (l.kind === "vector" || l.kind === "feature") &&
            l.symbology?.color?.mode === "categorical" &&
            l.symbology.color.field === field &&
            l.symbology.color.domain?.kind === "categorical" &&
            l.symbology.color.domain.values.length === 0 &&
            l.symbology.color.computedAt === ""
              ? {
                  ...l,
                  symbology: {
                    ...l.symbology,
                    color: { ...l.symbology.color, domain, computedAt: new Date().toISOString() },
                  },
                }
              : l,
          ),
        }),
        { record: false },
      );
    } catch {
      // Le style est posé sans couleurs : on le dit (l'éditeur de symbologie propose « recalculer »).
      setDomainFailure(field);
    }
  }

  function applyAll(base: MapConfig, ops: CopilotClientOp[]) {
    let current = base;
    const results = ops.map((op) => {
      if (op.op === "setLayerCategoricalStyle") {
        const layer = current.layers.find((l) => l.id === op.args.layerId);
        const i = layer?.kind === "vector" ? collectionIds.indexOf(layer.collectionId ?? "") : -1;
        const fields = i >= 0 ? schemas[i]?.data?.fields : undefined;
        // REV-469 : schéma pas encore chargé = champ invérifiable, l'op est refusée.
        if (i >= 0 && !fields) return t("mapCopilot.schemaPending");
        if (fields && !fields.some((f) => f.name === op.args.field))
          return t("mapCopilot.unknownField", { field: String(op.args.field) });
      }
      const next = applyMapClientOp(current, op, makeLayer);
      if (typeof next === "string") return next;
      current = next;
      return true as const;
    });
    return { current, results };
  }

  function onClientOps(ops: CopilotClientOp[]) {
    setDomainFailure(null);
    const { current, results } = applyAll(latest.current, ops);
    // Updater fonctionnel : une édition faite pendant l'attente du LLM n'est pas écrasée.
    onChange((prev) => applyAll(prev, ops).current);
    ops.forEach((op, i) => {
      if (op.op !== "setLayerCategoricalStyle" || results[i] !== true) return;
      const layer = current.layers.find((l) => l.id === op.args.layerId);
      if (layer?.kind === "vector" && layer.collectionId)
        void fillDomain(layer.id, String(op.args.field), layer.collectionId);
    });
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
      {domainFailure && (
        <p role="status" className="text-xs text-danger">
          {t("mapCopilot.domainFailed", { field: domainFailure })}
        </p>
      )}
    </section>
  );
}
