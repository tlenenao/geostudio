// SPDX-License-Identifier: Apache-2.0
// UX-08 (REV-474) : dans le dialogue de partage, l'état de chaque élément utilisé (cartes,
// datasets, collections) pour l'audience enregistrée, avant d'enregistrer. Lecture seule : les
// partages manquants sont proposés après l'enregistrement (ShareSuggestions), jamais accordés ici ;
// aucun retrait propagé (D13 strict).
import { useId } from "react";
import { useDependencies } from "../../api/domains/dependencies.hooks";
import { Badge } from "../../ui/kit/Badge";
import { plural, t } from "../../i18n";
import { audienceLabel, nodeKey } from "./issueText";
import "../../i18n/domains/automation";

export function ShareDependencyStatus({ itemId }: { itemId: string }) {
  const titleId = useId();
  const q = useDependencies(itemId);
  if (!q.data) return null;
  const report = q.data;
  // Seules les dépendances de rendu ont une audience contrôlée : l'amont non rendu (pipeline d'un
  // dataset, ses entrées) n'a pas d'état de partage, jamais « à jour ».
  const rendered = new Set(report.renderedDependencies.map(nodeKey));
  const upstream = report.nodes.filter(
    (n) => n.direction === "upstream" && rendered.has(nodeKey(n)),
  );
  const unavailable = report.issues.filter((i) => i.code === "unavailable_reference").length;
  if (upstream.length === 0 && unavailable === 0) return null;
  const missing = new Map<string, string[]>();
  for (const i of report.issues) {
    if (i.code !== "missing_access" || !i.dependency || !i.audience) continue;
    const k = nodeKey(i.dependency);
    const labels = missing.get(k) ?? [];
    const label = audienceLabel(i.audience);
    if (!labels.includes(label)) labels.push(label);
    missing.set(k, labels);
  }

  return (
    <section aria-labelledby={titleId} className="flex flex-col gap-1 border-t border-rule pt-2">
      <p id={titleId} className="text-xs font-medium text-ink-2">
        {t("deps.shareStatusTitle")}
      </p>
      <ul className="flex flex-col gap-1 text-sm">
        {upstream.map((n) => {
          const audiences = missing.get(nodeKey(n));
          return (
            <li key={nodeKey(n)} className="flex flex-wrap items-center gap-2">
              <span>{n.title}</span>
              {audiences ? (
                <Badge variant="warn">
                  {t("deps.shareStatusMissing", { audience: audiences.join(", ") })}
                </Badge>
              ) : (
                report.sharingChecked && <Badge variant="ok">{t("deps.shareStatusOk")}</Badge>
              )}
            </li>
          );
        })}
      </ul>
      {unavailable > 0 && (
        <p className="text-xs text-warn">
          {t(
            plural(
              unavailable,
              "deps.shareStatusUnavailableOne",
              "deps.shareStatusUnavailableMany",
            ),
            {
              n: unavailable,
            },
          )}
        </p>
      )}
      <p className="text-xs text-ink-2">
        {report.sharingChecked ? t("deps.shareStatusHint") : t("deps.sharingNotChecked")}
      </p>
    </section>
  );
}
