// SPDX-License-Identifier: Apache-2.0
// UX-22 : la requête visuelle n'est plus un type d'item ; c'est un mode d'édition du pipeline.
import { Link } from "react-router-dom";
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
  return (
    <nav aria-label={t("pipelineMode.label")} className="flex items-center gap-1">
      <Link
        to={graphHref}
        aria-current={mode === "graph" ? "page" : undefined}
        className={linkClass}
      >
        {t("pipelineMode.graph")}
      </Link>
      {visualAvailable ? (
        <Link
          to={`${base}/visual`}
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
