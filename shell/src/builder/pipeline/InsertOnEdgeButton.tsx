// SPDX-License-Identifier: Apache-2.0
import { useState } from "react";
import { BaseEdge, EdgeLabelRenderer, getBezierPath, type EdgeProps } from "@xyflow/react";
import type { PipelineOpsCatalog } from "../../api/types";
import { usePanelTrigger } from "../../ui/kit/usePanelTrigger";
import { t } from "../../i18n";
import "../../i18n/domains/automation";

export type InsertEdgeData = {
  role?: string;
  onInsert: (edgeId: string, op: string) => void;
  opsCatalog: PipelineOpsCatalog;
  readOnly?: boolean;
};

// Les types d'arête/nœud doivent être stables (module scope) : un composant
// recréé à chaque rendu remonte à chaque changement de sélection et perd son
// état (menu « + » ouvert, focus).
export function InsertOnEdgeButton({ id, sourceX, sourceY, targetX, targetY, data }: EdgeProps) {
  const { role, onInsert, opsCatalog, readOnly } = data as unknown as InsertEdgeData;
  const [open, setOpen] = useState(false);
  const insertMenu = usePanelTrigger(open);
  const [edgePath, labelX, labelY] = getBezierPath({ sourceX, sourceY, targetX, targetY });
  const insertableTransforms = Object.entries(opsCatalog)
    .filter(([, entry]) => entry.kind === "transform")
    .map(([op]) => op)
    .sort();
  return (
    <>
      <BaseEdge
        id={id}
        path={edgePath}
        style={role === "secondary" ? { strokeDasharray: "4 4" } : undefined}
      />
      <EdgeLabelRenderer>
        <div
          style={{
            position: "absolute",
            transform: `translate(-50%, -50%) translate(${labelX}px,${labelY}px)`,
            pointerEvents: "all",
          }}
          // Un clic sur « + » n'est pas une sélection de l'arête (le portail
          // fait remonter l'événement React jusqu'au wrapper de l'arête).
          role="presentation"
          onClick={(e) => e.stopPropagation()}
        >
          <button
            type="button"
            aria-label={t("pipelineCanvas.insertStepAria")}
            aria-expanded={insertMenu.triggerProps["aria-expanded"]}
            aria-controls={insertMenu.triggerProps["aria-controls"]}
            className="h-6 w-6 rounded-full border border-rule bg-surface text-xs leading-none text-ink hover:bg-sunken"
            onClick={() => setOpen((o) => !o)}
            disabled={readOnly}
          >
            +
          </button>
          {open && !readOnly && (
            // role="menu" conservé (plus spécifique que role="region" du
            // hook générique) — seul l'id du panneau est câblé ici, cf.
            // consigne explicite du brief pour ce site.
            <ul
              id={insertMenu.panelId}
              role="menu"
              className="absolute z-10 mt-1 rounded border border-rule bg-surface text-xs shadow"
            >
              {insertableTransforms.map((op) => (
                <li key={op}>
                  <button
                    type="button"
                    role="menuitem"
                    className="block w-full whitespace-nowrap px-2 py-1 text-left hover:bg-sunken"
                    onClick={() => {
                      onInsert(id, op);
                      setOpen(false);
                    }}
                  >
                    {op}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </EdgeLabelRenderer>
    </>
  );
}
