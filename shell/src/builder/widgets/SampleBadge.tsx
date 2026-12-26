// SPDX-License-Identifier: Apache-2.0
import { t } from "../../i18n";
import type { DataSourceState } from "../../api/types";
import "../../i18n/domains/widgets";
import { truncatedText } from "../analysisParams";

type SampleData = Pick<DataSourceState, "records" | "total" | "resolvedSource" | "analysis">;

// AUD-002 : une source `features` ne renvoie qu'une page (100 par défaut, 1000 au plus
// côté cœur). Tout calcul client sur ses lignes est un échantillon dès que
// numberMatched (`total`) le dépasse ; `statistics` est agrégée par le serveur.
export function isSampled(data: SampleData): boolean {
  if (data.analysis) return data.analysis.truncated;
  return (
    data.resolvedSource?.type !== "statistics" &&
    data.total != null &&
    data.total > data.records.length
  );
}

export function SampleBadge({ data }: { data: SampleData }) {
  if (!isSampled(data)) return null;
  return (
    <p role="status" className="text-xs text-muted">
      {data.analysis
        ? data.analysis.tool === "isochrone"
          ? truncatedText("isochrone")
          : t("widgetData.sampledUnknownTotal", { count: data.records.length })
        : t("widgetData.sampled", { count: data.records.length, total: data.total ?? 0 })}
    </p>
  );
}
