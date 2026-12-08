// SPDX-License-Identifier: Apache-2.0
import { lazy, Suspense } from "react";
import { useQuery } from "@tanstack/react-query";
import type { EChartsOption } from "echarts";
import { registerWidget } from "../registry";
import { DataSourceSelect } from "../DataSourceSelect";
import { ExplorerMenu } from "./ExplorerMenu";
import { useAnalyticsContext } from "../AnalyticsContext";
import { useItemClient } from "../../api/ItemClientProvider";
import { evaluateExpression } from "../expr";
import {
  bucketFor,
  referenceWindow,
  windowedStatisticsSource,
  type ReferenceMode,
} from "../../lib/comparisonWindow";
import type { DataSource, DataSourceState, DatasetConfig } from "../../api/types";
import { SourceMissing } from "./SourceMissing";
import { t } from "../../i18n";
import { formatNumber } from "../../lib/format";
import { SampleBadge, isSampled } from "./SampleBadge";
import { exactStatisticsSource, pageAggregate } from "./exactAggregate";
import { LoadingState } from "../../ui/kit/LoadingState";
import "../../i18n/domains/widgets";
import { refreshIntervalMs, useDatasets } from "../DataContext";
import { NativeSelect } from "../../ui/kit/NativeSelect";
import { qk } from "../../api/queryKeys";

const EChart = lazy(() => import("../EChart").then((m) => ({ default: m.EChart })));

type KpiComparison = {
  active: boolean;
  loading: boolean;
  hasResolvedValue: boolean;
  value: number | null;
  delta: number | null;
  deltaPct: number | null;
  sparklinePoints: { bucket: string; value: number }[];
};

// Un agrégat serveur indéfini (médiane d'un ensemble vide, écart-type d'une
// ligne unique) vaut `null` côté serveur depuis SP-23 Task 1, jamais 0 —
// `null`/`undefined` restent `null` ici plutôt que d'être coalescés à 0.
function parseAggregateValue(raw: unknown): number | null {
  if (raw === null || raw === undefined) return null;
  const n = Number(raw);
  return Number.isNaN(n) ? null : n;
}

// Shared mechanic (Task 3, spec §3): fetches the dataset config (needed to
// know `timeField`), then — only once referencePeriod/sparkline is actually
// requested AND ctx.timeRange + dataset.timeField are both active — issues
// up to 3 independent `statistics` queries (current value, reference value,
// bucketed sparkline series). Each `useQuery` call is unconditional (Rules
// of Hooks); `enabled` gates the network request, not the hook call.
function useKpiComparison(
  datasetId: string | undefined,
  originSourceId: string,
  referencePeriod: ReferenceMode | undefined,
  sparklineEnabled: boolean,
  agg: string,
  field: string,
  origin?: DataSource,
): KpiComparison {
  const client = useItemClient();
  const analyticsCtx = useAnalyticsContext();
  const wantsComparison = Boolean(referencePeriod || sparklineEnabled);

  const datasetQuery = useQuery({
    queryKey: qk.dataset(datasetId),
    queryFn: () => client.getDatasetConfig(datasetId as string),
    enabled: Boolean(wantsComparison && datasetId),
  });
  const dataset = datasetQuery.data;
  const timeRange = analyticsCtx.timeRange;
  const active = wantsComparison && Boolean(dataset?.timeField) && Boolean(timeRange);

  const valueSource: DataSource | null =
    active && referencePeriod
      ? windowedStatisticsSource(
          originSourceId,
          datasetId as string,
          dataset as DatasetConfig,
          analyticsCtx,
          timeRange as { from: string; to: string },
          { agg, field: field || undefined },
          origin,
        )
      : null;
  const valueQuery = useQuery({
    queryKey: ["kpi-value", valueSource?.id, valueSource?.query],
    queryFn: () => client.queryDataSource(valueSource as DataSource),
    enabled: Boolean(active && referencePeriod),
  });

  const referenceRange =
    active && referencePeriod
      ? referenceWindow(timeRange as { from: string; to: string }, referencePeriod)
      : null;
  const referenceSource: DataSource | null = referenceRange
    ? windowedStatisticsSource(
        originSourceId,
        datasetId as string,
        dataset as DatasetConfig,
        analyticsCtx,
        referenceRange,
        { agg, field: field || undefined },
        origin,
      )
    : null;
  const referenceQuery = useQuery({
    queryKey: ["kpi-reference", referenceSource?.id, referenceSource?.query],
    queryFn: () => client.queryDataSource(referenceSource as DataSource),
    enabled: Boolean(active && referencePeriod && referenceRange),
  });

  const bucket = active && timeRange ? bucketFor(timeRange) : "day";
  const sparklineSource: DataSource | null =
    active && sparklineEnabled
      ? windowedStatisticsSource(
          originSourceId,
          datasetId as string,
          dataset as DatasetConfig,
          analyticsCtx,
          timeRange as { from: string; to: string },
          {
            groupBy: (dataset as DatasetConfig).timeField as string,
            bucket,
            agg,
            field: field || undefined,
          },
          origin,
        )
      : null;
  const sparklineQuery = useQuery({
    queryKey: ["kpi-sparkline", sparklineSource?.id, sparklineSource?.query],
    queryFn: () => client.queryDataSource(sparklineSource as DataSource),
    enabled: Boolean(active && sparklineEnabled),
  });

  const hasResolvedValue = Boolean(referencePeriod && valueQuery.data);
  const value = hasResolvedValue
    ? parseAggregateValue(valueQuery.data?.[0]?.properties.value)
    : null;
  const reference =
    referencePeriod && referenceQuery.data
      ? parseAggregateValue(referenceQuery.data[0]?.properties.value)
      : null;
  const delta = value !== null && reference !== null ? value - reference : null;
  const deltaPct =
    delta !== null && reference !== null && reference !== 0 ? delta / reference : null;
  const sparklinePoints =
    sparklineEnabled && dataset?.timeField && sparklineQuery.data
      ? sparklineQuery.data.map((r) => ({
          bucket: String(r.properties[dataset.timeField as string] ?? ""),
          value: Number(r.properties.value ?? 0),
        }))
      : [];

  const loading =
    active &&
    ((Boolean(referencePeriod) && (valueQuery.isLoading || referenceQuery.isLoading)) ||
      (sparklineEnabled && sparklineQuery.isLoading));

  return { active, loading, hasResolvedValue, value, delta, deltaPct, sparklinePoints };
}

// SP-23 Task 7b : pour une source `type: "statistics"`, le serveur a déjà
// agrégé — compter les lignes de la réponse (typiquement 1) n'a aucun sens.
// Le comptage/somme côté client ne s'applique qu'aux sources `features`/
// `static`, dont chaque ligne est une feature brute.
function resolveFlatValue(
  data: Pick<DataSourceState, "records" | "resolvedSource" | "total">,
  agg: string,
  field: string,
): number | null {
  if (data.resolvedSource?.type === "statistics") {
    const measures = data.resolvedSource.query?.measures;
    if (Array.isArray(measures) && measures.length > 0) {
      // Mesures explicites à libellés personnalisés (DataSourcePanel) : rien
      // ne garantit une clé `value` dans la ligne, et deviner laquelle des
      // mesures afficher serait arbitraire — tiret honnête plutôt qu'une
      // valeur devinée.
      return null;
    }
    // Chemin mesure unique (agg+field du panneau de l'indicateur) : le cœur
    // émet toujours le libellé littéral "value"
    // (AggregateMeasure(field=…, agg=…, label="value"), core/app/analytics/
    // aggregate.py). Une source groupée renvoie plusieurs lignes ; on prend
    // la première, comme le fait déjà useKpiComparison ci-dessus pour le
    // chemin de comparaison — un indicateur sur une source groupée affiche
    // donc le premier groupe.
    return parseAggregateValue(data.records[0]?.properties.value);
  }
  // count : numberMatched du cœur est exact (filtres compris) ; la page ne l'est pas.
  if (agg === "count") return data.total ?? data.records.length;
  // DATA-06 : sum/avg/min/max d'une page — exacts seulement si la page est complète ;
  // sinon le Component bascule sur l'agrégat serveur (exactStatisticsSource).
  return pageAggregate(data.records, agg, field);
}

function displayValue(value: number | null | undefined): string {
  return value === null || value === undefined || Number.isNaN(value)
    ? "—"
    : formatNumber(value, 6);
}

function deltaLabel(delta: number, deltaPct: number | null, mode: ReferenceMode): string {
  const refLabel =
    mode === "previous" ? t("widgetIndicator.refPrevious") : t("widgetIndicator.refSameLastYear");
  const sign = delta >= 0 ? "+" : "";
  const magnitude =
    deltaPct !== null
      ? `${sign}${Math.round(deltaPct * 100)} %`
      : `${sign}${formatNumber(delta, 6)}`;
  return t("widgetIndicator.deltaLabel", { magnitude, refLabel });
}

function thresholdLevel(
  criticalWhen: string,
  warningWhen: string,
  exprCtx: {
    vars: Record<string, unknown>;
    user: { name: string };
    record: Record<string, unknown>;
  },
): "critical" | "warning" | null {
  if (criticalWhen && evaluateExpression(criticalWhen, exprCtx)) return "critical";
  if (warningWhen && evaluateExpression(warningWhen, exprCtx)) return "warning";
  return null;
}

function sparklineOption(points: { bucket: string; value: number }[]): EChartsOption {
  return {
    grid: { left: 0, right: 0, top: 4, bottom: 0 },
    xAxis: { type: "category", show: false, data: points.map((p) => p.bucket) },
    yAxis: { type: "value", show: false },
    series: [
      {
        type: "line",
        data: points.map((p) => p.value),
        showSymbol: false,
        lineStyle: { width: 1.5 },
      },
    ],
  } as EChartsOption;
}

export function registerIndicatorWidget(): void {
  registerWidget({
    type: "indicator",
    label: t("widgetIndicator.paletteLabel"),
    defaultProps: { dataSourceId: "", label: "Indicateur", agg: "count", field: "" },
    defaultSize: { w: 2, h: 2 },
    configSchema: [
      {
        name: "dataSourceId",
        type: "dataSource",
        label: t("widgetIndicator.dataSourceConfig"),
        default: "",
      },
      {
        name: "label",
        type: "string",
        label: t("widgetIndicator.labelConfig"),
        default: "Indicateur",
      },
      { name: "agg", type: "string", label: t("widgetIndicator.aggConfig"), default: "count" },
      { name: "field", type: "string", label: t("widgetIndicator.fieldConfig"), default: "" },
    ],
    PropsPanel: ({ props, onChange, dataSources }) => (
      <div className="flex flex-col gap-2 text-sm">
        <DataSourceSelect
          value={String(props.dataSourceId ?? "")}
          dataSources={dataSources}
          onChange={(id) => onChange({ ...props, dataSourceId: id })}
        />
        <label className="flex flex-col gap-1">
          {t("widgetIndicator.labelAria")}
          <input
            className="h-9 rounded-md border border-rule px-2"
            value={String(props.label ?? "")}
            onChange={(e) => onChange({ ...props, label: e.target.value })}
          />
        </label>
        <label className="flex flex-col gap-1">
          {t("widgetIndicator.aggConfig")}
          <NativeSelect
            className="h-9 rounded-md border border-rule px-2 w-auto"
            value={String(props.agg ?? "count")}
            onChange={(e) => onChange({ ...props, agg: e.target.value })}
          >
            <option value="count">{t("widgetIndicator.aggCount")}</option>
            <option value="sum">{t("widgetIndicator.aggSum")}</option>
          </NativeSelect>
        </label>
        <label className="flex flex-col gap-1">
          {t("widgetIndicator.fieldLabel")}
          <input
            className="h-9 rounded-md border border-rule px-2"
            value={String(props.field ?? "")}
            onChange={(e) => onChange({ ...props, field: e.target.value })}
          />
        </label>
        <label className="flex flex-col gap-1">
          {t("widgetIndicator.compareToLabel")}
          <NativeSelect
            className="h-9 rounded-md border border-rule px-2 w-auto"
            value={String(props.referencePeriod ?? "")}
            onChange={(e) => onChange({ ...props, referencePeriod: e.target.value || undefined })}
          >
            <option value="">{t("widgetIndicator.compareNone")}</option>
            <option value="previous">{t("widgetIndicator.periodPrevious")}</option>
            <option value="sameLastYear">{t("widgetIndicator.periodSameLastYear")}</option>
          </NativeSelect>
        </label>
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            checked={Boolean(props.sparkline)}
            onChange={(e) => onChange({ ...props, sparkline: e.target.checked })}
          />
          {t("widgetIndicator.sparklineToggle")}
        </label>
        <label className="flex flex-col gap-1">
          {t("widgetIndicator.criticalThreshold")}
          <input
            className="h-9 rounded-md border border-rule px-2"
            value={String(props.criticalWhen ?? "")}
            onChange={(e) => onChange({ ...props, criticalWhen: e.target.value })}
          />
        </label>
        <label className="flex flex-col gap-1">
          {t("widgetIndicator.warningThreshold")}
          <input
            className="h-9 rounded-md border border-rule px-2"
            value={String(props.warningWhen ?? "")}
            onChange={(e) => onChange({ ...props, warningWhen: e.target.value })}
          />
        </label>
      </div>
    ),
    Component: ({ props, ctx }) => {
      const data = ctx.data;
      const agg = String(props.agg ?? "count");
      const field = String(props.field ?? "");
      const referencePeriod = (props.referencePeriod as ReferenceMode | undefined) || undefined;
      const sparklineEnabled = Boolean(props.sparkline);
      const criticalWhen = String(props.criticalWhen ?? "");
      const warningWhen = String(props.warningWhen ?? "");

      const comparison = useKpiComparison(
        data?.datasetId,
        String(props.dataSourceId ?? ""),
        referencePeriod,
        sparklineEnabled,
        agg,
        field,
        data?.resolvedSource,
      );
      // AUD-002 (décision B) : page échantillonnée → agrégat exact du serveur quand la
      // requête de la page se traduit en POST /aggregate ; sinon page + SampleBadge.
      const client = useItemClient();
      const exactSource =
        data && !data.loading && isSampled(data)
          ? exactStatisticsSource(data.resolvedSource, agg, field)
          : null;
      const exactQuery = useQuery({
        queryKey: [
          "indicator-exact",
          exactSource?.id,
          exactSource?.layer,
          exactSource?.datasetId,
          exactSource?.query,
        ],
        queryFn: () => client.queryDataSource(exactSource as DataSource),
        enabled: Boolean(exactSource),
        refetchInterval: refreshIntervalMs(exactSource ?? undefined), // I2 : suit la source
      });
      const exact = Boolean(exactSource) && !exactQuery.isError;
      // m3 : un dataset ArcGIS ne renvoie pas de total (`exceededTransferLimit`) — la valeur
      // calculée sur la page peut être partielle ; le cœur, lui, renvoie toujours numberMatched.
      const datasets = useDatasets();
      const totalUnknown =
        data?.resolvedSource?.type === "features" &&
        data.total == null &&
        Boolean(data.datasetId && datasets[data.datasetId]?.source === "arcgis");

      if (!data && props.dataSourceId) return <SourceMissing />;
      // Lignes/total d'un contexte précédent (placeholder) : jamais présentés comme définitifs.
      if (
        !data ||
        data.loading ||
        data.stale ||
        comparison.loading ||
        (exact && exactQuery.isLoading)
      )
        return <LoadingState />;
      if (data.error) return <p className="text-xs text-danger">{t("widgetIndicator.error")}</p>;

      const flatValue = exact
        ? parseAggregateValue(exactQuery.data?.[0]?.properties.value)
        : resolveFlatValue(data, agg, field);
      const value =
        comparison.active && referencePeriod && comparison.hasResolvedValue
          ? comparison.value
          : flatValue;

      const badge =
        comparison.active && referencePeriod && comparison.delta !== null
          ? deltaLabel(comparison.delta, comparison.deltaPct, referencePeriod)
          : null;

      const level =
        criticalWhen || warningWhen
          ? thresholdLevel(criticalWhen, warningWhen, {
              vars: ctx.variables ?? {},
              user: ctx.user ?? { name: "" },
              record: { value, delta: comparison.delta, deltaPct: comparison.deltaPct },
            })
          : null;

      return (
        <div className="relative flex h-full flex-col items-center justify-center gap-1">
          <ExplorerMenu
            datasetId={data.datasetId}
            dataSourceId={String(props.dataSourceId ?? "")}
            resolvedSource={data.resolvedSource}
            hasGeometry={data.hasGeometry}
          />
          <div className="flex items-center gap-1">
            <span className="text-2xl font-semibold text-[var(--gs-color-text)]">
              {displayValue(value)}
            </span>
            {level && (
              <span
                aria-label={
                  level === "critical"
                    ? t("widgetIndicator.criticalReached")
                    : t("widgetIndicator.warningReached")
                }
                className={`h-2.5 w-2.5 rounded-full ${level === "critical" ? "bg-danger" : "bg-warn"}`}
              />
            )}
          </div>
          <span className="text-xs text-[var(--gs-color-muted)]">{String(props.label ?? "")}</span>
          {badge && <span className="text-xs text-[var(--gs-color-muted)]">{badge}</span>}
          {agg !== "count" && !exact && <SampleBadge data={data} />}
          {totalUnknown && (
            <p role="status" className="text-xs text-[var(--gs-color-muted)]">
              {t("widgetData.sampledUnknownTotal", { count: data.records.length })}
            </p>
          )}
          {sparklineEnabled && comparison.active && comparison.sparklinePoints.length > 0 && (
            <div className="h-8 w-full">
              <Suspense fallback={null}>
                <EChart option={sparklineOption(comparison.sparklinePoints)} />
              </Suspense>
            </div>
          )}
        </div>
      );
    },
  });
}
