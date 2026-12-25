// SPDX-License-Identifier: Apache-2.0
// Hôte React du renderer DOM pour les consommateurs vivants (P07, ADR 0042 § 8) : intégration
// légère (`/embed/:token`) et rendu de rapport (`?exportRender=1`, export et rapports planifiés).
// Sources lues une fois par l'ItemClient de l'hôte (le renderer ne lit rien lui-même), puis
// bascule pure `chooseLiveRenderer` : hors sous-ensemble, `fallback` (AppRenderer) inchangé.
import { useEffect, useRef, useState, type ReactNode } from "react";
import type { AppConfig } from "../api/types";
import { useItemClient } from "../api/ItemClientProvider";
import { useAppLook } from "../builder/theme";
import { trackExportTask } from "../shell/exportReady";
import {
  applyDomDocument,
  chooseLiveRenderer,
  loadDomSources,
  type ExportRenderer,
} from "../staticExport/chooseRenderer";

export function LiveDomDocument({
  config,
  fallback,
  grid = false,
}: {
  config: AppConfig;
  fallback: ReactNode;
  /** Rendu de rapport : grille de l'app (x/w/y/h) ; sinon pile d'une colonne (intégration). */
  grid?: boolean;
}) {
  const client = useItemClient();
  const ref = useRef<HTMLDivElement>(null);
  const eligible = chooseLiveRenderer(config) === "dom";
  const [choice, setChoice] = useState<ExportRenderer | null>(null);
  // Marque de l'organisation : sa feuille arrive après le rendu, comme dans AppRenderer.
  const { attrs } = useAppLook(config.look);

  useEffect(() => {
    const container = ref.current;
    if (!eligible || !container) return;
    let cancelled = false;
    // Le signal « prêt » du worker d'export attend la fin du rendu DOM.
    const release = trackExportTask();
    void loadDomSources(config, client).then(async (data) => {
      if (cancelled) return;
      const next = chooseLiveRenderer(config, data);
      if (next === "dom") await applyDomDocument(container, config, data, { grid });
      if (!cancelled) setChoice(next);
      release();
    });
    return () => {
      cancelled = true;
      release();
    };
  }, [config, client, eligible, grid]);

  // ponytail: une table qui déborde sa page n'est connue qu'après lecture ; AppRenderer relit
  // alors les sources (double lecture, cas rare).
  if (!eligible || choice === "react") return <>{fallback}</>;
  return (
    <div
      ref={ref}
      {...attrs}
      data-renderer="dom"
      aria-busy={choice === null}
      // Grille : même conteneur que GridCanvas (aucun rognage d'une page longue à la capture).
      className={
        grid ? "h-full w-full gap-1 p-1" : "flex h-full w-full flex-col gap-2 overflow-auto p-2"
      }
    />
  );
}
