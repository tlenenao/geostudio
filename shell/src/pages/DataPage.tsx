// SPDX-License-Identifier: Apache-2.0
// UX-01 : espace Données — jeux de données, pipelines, alertes, avec les actions qui créent
// ou interrogent des données. Chaque onglet réutilise le catalogue à type fixe.
import { Suspense, lazy } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useInstanceInfo, useMe } from "../api/hooks";
import type { ResourceType } from "../api/types";
import { t, type MessageKey } from "../i18n";
import { PageTitle } from "../ui/kit/PageTitle";
import { useOpenItem } from "../shell/useOpenItem";
import { CatalogPage } from "./CatalogPage";
import "../i18n/domains/misc";

const ReferentielLoader = lazy(() =>
  import("./ReferentielLoader").then((m) => ({ default: m.ReferentielLoader })),
);

type DataTab = "datasets" | "pipelines" | "alerts";
const TABS: { id: DataTab; type: ResourceType; label: MessageKey }[] = [
  { id: "datasets", type: "dataset", label: "dataPage.tabDatasets" },
  { id: "pipelines", type: "pipeline", label: "dataPage.tabPipelines" },
  { id: "alerts", type: "alert", label: "dataPage.tabAlerts" },
];
const ACTION = "rounded-md border border-rule px-3 py-1.5 text-sm text-ink hover:bg-sunken";

export function DataPage() {
  const [params] = useSearchParams();
  const current = TABS.find((x) => x.id === params.get("tab")) ?? TABS[0];
  const privileges = useMe().data?.privileges ?? [];
  const instance = useInstanceInfo().data;
  const etlEnabled = instance?.etlEnabled === true;
  const { onOpenItem, openError } = useOpenItem();
  const manage = privileges.includes("data.manage");
  const canPipeline = privileges.includes("automation.manage");
  return (
    <CatalogPage
      key={current.id}
      fixedType={current.type}
      hideHeading
      onOpenItem={onOpenItem}
      openError={openError ? t("routes.openItemError") : undefined}
      tabs={
        <>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <PageTitle>{t("domain.data")}</PageTitle>
            <div className="flex flex-wrap gap-2">
              {manage && (
                <button
                  type="button"
                  className={ACTION}
                  onClick={() => document.getElementById("import-file-trigger")?.click()}
                >
                  {t("dataPage.import")}
                </button>
              )}
              {canPipeline && etlEnabled && (
                <Link to="/pipelines/new" className={ACTION}>
                  {t("dataPage.newPipeline")}
                </Link>
              )}
              {privileges.includes("analytics.sql_lab.access") && (
                <Link to="/analytics/sql" className={ACTION}>
                  {t("dataPage.sqlLab")}
                </Link>
              )}
              {manage && (
                <Link to="/create#samples" className={ACTION}>
                  {t("dataPage.samples")}
                </Link>
              )}
            </div>
          </div>
          {manage && current.id === "datasets" && (
            <Suspense fallback={null}>
              <ReferentielLoader
                onLoaded={(r) =>
                  r.itemId && onOpenItem(r.itemId, (r.itemResourceType ?? "map") as ResourceType)
                }
              />
            </Suspense>
          )}
          <nav aria-label={t("dataPage.tabsLabel")} className="flex gap-1 border-b border-rule">
            {TABS.map((x) => (
              <Link
                key={x.id}
                to={x.id === "datasets" ? "/data" : `/data?tab=${x.id}`}
                aria-current={x.id === current.id ? "page" : undefined}
                className={
                  x.id === current.id
                    ? "border-b-2 border-accent px-3 py-2 text-sm font-semibold text-ink"
                    : "px-3 py-2 text-sm text-ink-2 hover:text-ink"
                }
              >
                {t(x.label)}
              </Link>
            ))}
          </nav>
          {current.id === "pipelines" && instance && !etlEnabled && (
            <p role="status" className="text-sm text-ink-2">
              {t("dataPage.etlUnavailable")}
            </p>
          )}
        </>
      }
    />
  );
}
