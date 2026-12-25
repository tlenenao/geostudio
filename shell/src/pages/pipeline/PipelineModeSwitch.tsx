// SPDX-License-Identifier: Apache-2.0
// UX-22 : la requête visuelle n'est plus un type d'item ; c'est un mode d'édition du pipeline.
import { Link, useLocation } from "react-router-dom";
import { useMe } from "../../api/domains/identity.hooks";
import { t } from "../../i18n";
import "../../i18n/domains/automation";

const linkClass =
  "rounded-md px-3 py-1 text-sm aria-[current=page]:bg-surface-2 aria-[current=page]:font-medium";

export function PipelineModeSwitch({
  pk,
  mode,
  visualAvailable,
}: {
  pk?: string;
  mode: "graph" | "visual";
  visualAvailable: boolean;
}) {
  const base = pk ? `/pipelines/${encodeURIComponent(pk)}` : "/pipelines/new";
  const graphHref = pk ? `${base}/edit` : base;
  // Brouillon neuf : le mode visuel écrit aussi une collection, sa route exige data.manage. Profil
  // pas encore chargé : on ne masque rien (même règle que NewItemButton).
  const privileges = useMe().data?.privileges;
  const visualAllowed = Boolean(pk) || !privileges || privileges.includes("data.manage");
  // Le titre saisi à la création du brouillon vit dans l'état de navigation : le garder.
  const { state } = useLocation();
  return (
    <nav aria-label={t("pipelineMode.label")} className="flex items-center gap-1">
      <Link
        to={graphHref}
        state={state}
        aria-current={mode === "graph" ? "page" : undefined}
        className={linkClass}
      >
        {t("pipelineMode.graph")}
      </Link>
      {!visualAllowed ? null : visualAvailable ? (
        <Link
          to={`${base}/visual`}
          state={state}
          aria-current={mode === "visual" ? "page" : undefined}
          className={linkClass}
        >
          {t("pipelineMode.visual")}
        </Link>
      ) : (
        <span className="text-xs text-ink-2">{t("pipelineMode.visualUnavailable")}</span>
      )}
    </nav>
  );
}
