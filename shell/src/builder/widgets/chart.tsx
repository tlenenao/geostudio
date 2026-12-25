// SPDX-License-Identifier: Apache-2.0
import { lazy, Suspense } from "react";
import { useQuery } from "@tanstack/react-query";
import { registerWidget } from "../registry";
import { DataSourceSelect } from "../DataSourceSelect";
import { useAnalyticsContext, useSetCrossFilter } from "../AnalyticsContext";
import { refreshIntervalMs } from "../dataSourceQuery";
import { useItemClient } from "../../api/ItemClientProvider";
import {
  bucketFor,
  referenceWindow,
  windowedStatisticsSource,
  type ReferenceMode,
} from "../../lib/comparisonWindow";
import {
  buildOption,
  buildCompareOption,
  resolveClickFilter,
  type ChartProps,
  type ClickParams,
  type ComparePoint,
} from "./chartOption";
import { ExplorerMenu } from "./ExplorerMenu";
import type { DataRecord, DataSource, DatasetConfig } from "../../api/types";
import type { WidgetPropsOf } from "../widgetProps";
import { SourceMissing } from "./SourceMissing";
import { DataError, errorStatusOf } from "./DataError";
import { t } from "../../i18n";
import { SampleBadge } from "./SampleBadge";
import { LoadingState } from "../../ui/kit/LoadingState";
import "../../i18n/domains/builderPanels";
import "../../i18n/domains/chart";
import { qk } from "../../api/queryKeys";
import { Textarea } from "../../ui/kit/Textarea";
import { Input } from "../../ui/kit/Input";
import { NativeSelect } from "../../ui/kit/NativeSelect";
import { Checkbox } from "../../ui/kit/Checkbox";

const EChart = lazy(() => import("../EChart").then((m) => ({ default: m.EChart })));

const CHART_TYPES: [string, string][] = [
  ["bar", t("widgetChart.typeBar")],
  ["line", t("widgetChart.typeLine")],
  ["area", t("widgetChart.typeArea")],
  ["scatter", t("widgetChart.typeScatter")],
  ["pie", t("widgetChart.typePie")],
  ["doughnut", t("widgetChart.typeDoughnut")],
  ["radar", t("widgetChart.typeRadar")],
  ["heatmap", t("widgetChart.typeHeatmap")],
  ["gauge", t("widgetChart.typeGauge")],
  ["boxplot", t("widgetChart.typeBoxplot")],
  ["sankey", t("widgetChart.typeSankey")],
  ["treemap", t("widgetChart.typeTreemap")],
  ["sunburst", t("widgetChart.typeSunburst")],
  ["funnel", t("widgetChart.typeFunnel")],
  ["histogram", t("widgetChart.typeHistogram")],
];
const AXIS_TYPES: [string, string][] = [
  ["category", t("widgetChart.axisCategory")],
  ["value", t("widgetChart.axisValue")],
  ["time", t("widgetChart.axisTime")],
  ["log", t("widgetChart.axisLog")],
];

const labelCls = "flex flex-col gap-1";

const TS_CHART_TYPES = new Set(["line", "area", "bar"]);
const TS_GRAINS: [string, string][] = [
  ["", t("widgetChart.tsResampleNone")],
  ["hour", t("dataSourcePanel.bucketHourOption")],
  ["day", t("dataSourcePanel.bucketDayOption")],
  ["week", t("dataSourcePanel.bucketWeekOption")],
  ["month", t("dataSourcePanel.bucketMonthOption")],
  ["quarter", t("dataSourcePanel.bucketQuarterOption")],
  ["year", t("dataSourcePanel.bucketYearOption")],
];
const TS_AGGS: [string, string][] = [
  ["sum", t("widgetChart.tsAggSum")],
  ["mean", t("widgetChart.tsAggMean")],
  ["min", t("widgetChart.tsAggMin")],
  ["max", t("widgetChart.tsAggMax")],
  ["last", t("widgetChart.tsAggLast")],
];

function toComparePoints(records: DataRecord[] | undefined, timeField: string): ComparePoint[] {
  return (records ?? []).map((r) => ({
    bucket: String(r.properties[timeField] ?? ""),
    value: Number(r.properties.value ?? 0),
  }));
}

export function registerChartWidget(): void {
  registerWidget({
    type: "chart",
    label: t("widgetChart.paletteLabel"),
    defaultProps: {
      dataSourceId: "",
      chartType: "bar",
      categoryField: "",
      valueField: "",
      stack: false,
      legend: true,
      zoom: false,
      xAxisType: "category",
      yAxisType: "value",
      yAxisFormat: "",
      yAxisUnit: "",
      title: "",
      advancedOption: "",
      compareEnabled: false,
      comparePeriod: "previous",
      tsResample: "",
      tsResampleAgg: "sum",
      tsWindow: 0,
      tsWindowAgg: "mean",
      tsAnomalyZ: 0,
    },
    configSchema: [
      { name: "dataSourceId", type: "dataSource", label: t("widgetChart.dataSource"), default: "" },
      { name: "chartType", type: "string", label: t("widgetChart.chartType"), default: "bar" },
      { name: "categoryField", type: "string", label: t("widgetChart.categoryField"), default: "" },
      { name: "valueField", type: "string", label: t("widgetChart.valueField"), default: "" },
      { name: "stack", type: "boolean", label: t("widgetChart.stackConfig"), default: false },
      { name: "legend", type: "boolean", label: t("widgetChart.legendConfig"), default: true },
      { name: "zoom", type: "boolean", label: t("widgetChart.zoomConfig"), default: false },
      { name: "xAxisType", type: "string", label: t("widgetChart.xAxisType"), default: "category" },
      { name: "yAxisType", type: "string", label: t("widgetChart.yAxisType"), default: "value" },
      {
        name: "yAxisFormat",
        type: "string",
        label: t("widgetChart.yAxisFormatConfig"),
        default: "",
      },
      { name: "yAxisUnit", type: "string", label: t("widgetChart.yAxisUnitConfig"), default: "" },
      { name: "title", type: "string", label: t("widgetChart.title"), default: "" },
      {
        name: "advancedOption",
        type: "string",
        label: t("widgetChart.advancedOption"),
        default: "",
      },
      {
        name: "compareEnabled",
        type: "boolean",
        label: t("widgetChart.compareConfig"),
        default: false,
      },
      {
        name: "comparePeriod",
        type: "string",
        label: t("widgetChart.comparePeriodConfig"),
        default: "previous",
      },
      { name: "tsResample", type: "string", label: t("widgetChart.tsResampleLabel"), default: "" },
      {
        name: "tsResampleAgg",
        type: "string",
        label: t("widgetChart.tsResampleAggLabel"),
        default: "sum",
      },
      { name: "tsWindow", type: "number", label: t("widgetChart.tsWindowLabel"), default: 0 },
      {
        name: "tsWindowAgg",
        type: "string",
        label: t("widgetChart.tsWindowAggLabel"),
        default: "mean",
      },
      { name: "tsAnomalyZ", type: "number", label: t("widgetChart.tsAnomalyLabel"), default: 0 },
    ],
    defaultSize: { w: 6, h: 4 },
    events: ["categorySelected"],
    PropsPanel: ({ props, onChange, dataSources }) => {
      const set = (patch: Record<string, unknown>) => onChange({ ...props, ...patch });
      const ts = props as WidgetPropsOf<"chart">; // K02 : props typées (SHELL-10)
      const chartType = String(props.chartType ?? "bar");
      const showCompare = chartType === "line" || chartType === "area";
      const showCategoryValue =
        chartType !== "sankey" && chartType !== "treemap" && chartType !== "sunburst";
      const showSankeyEncodings = chartType === "sankey";
      const showHierarchyEncodings = chartType === "treemap" || chartType === "sunburst";
      const encodings = (props.encodings as ChartProps["encodings"]) ?? {};
      const setEncodings = (patch: Record<string, unknown>) =>
        set({ encodings: { ...encodings, ...patch } });
      const levels = encodings.levels ?? [];
      return (
        <div className="flex flex-col gap-2 text-sm">
          <DataSourceSelect
            value={String(props.dataSourceId ?? "")}
            dataSources={dataSources}
            onChange={(id) => set({ dataSourceId: id })}
          />
          <label className={labelCls}>
            {t("widgetChart.chartType")}
            <NativeSelect value={chartType} onChange={(e) => set({ chartType: e.target.value })}>
              {CHART_TYPES.map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                </option>
              ))}
            </NativeSelect>
          </label>
          {showCategoryValue && (
            <>
              <label className={labelCls}>
                {t("widgetChart.categoryFieldLabel")}
                <Input
                  value={String(props.categoryField ?? "")}
                  onChange={(e) => set({ categoryField: e.target.value })}
                />
              </label>
              <label className={labelCls}>
                {t("widgetChart.valueFieldLabel")}
                <Input
                  value={String(props.valueField ?? "")}
                  onChange={(e) => set({ valueField: e.target.value })}
                />
              </label>
            </>
          )}
          {showSankeyEncodings && (
            <>
              <label className={labelCls}>
                {t("widgetChart.sourceField")}
                <Input
                  value={String(encodings.source ?? "")}
                  onChange={(e) => setEncodings({ source: e.target.value })}
                />
              </label>
              <label className={labelCls}>
                {t("widgetChart.targetField")}
                <Input
                  value={String(encodings.target ?? "")}
                  onChange={(e) => setEncodings({ target: e.target.value })}
                />
              </label>
            </>
          )}
          {showHierarchyEncodings && (
            <div className={labelCls}>
              <span>{t("widgetChart.levelsLabel")}</span>
              {levels.map((lvl, i) => (
                <div key={i} className="flex items-center gap-1">
                  <Input
                    aria-label={t("widgetChart.levelN", { n: i + 1 })}
                    value={lvl}
                    onChange={(e) =>
                      setEncodings({ levels: levels.map((l, j) => (j === i ? e.target.value : l)) })
                    }
                  />
                  <button
                    type="button"
                    aria-label={t("widgetChart.removeLevel", { n: i + 1 })}
                    className="text-xs text-danger"
                    onClick={() => setEncodings({ levels: levels.filter((_, j) => j !== i) })}
                  >
                    ✕
                  </button>
                </div>
              ))}
              {levels.length < 3 && (
                <button
                  type="button"
                  className="rounded border border-rule px-2 py-0.5 text-xs hover:bg-sunken"
                  onClick={() => setEncodings({ levels: [...levels, ""] })}
                >
                  {t("widgetChart.addLevel")}
                </button>
              )}
            </div>
          )}
          {showCompare && (
            <>
              <label className="flex items-center gap-2">
                <Checkbox
                  checked={Boolean(props.compareEnabled)}
                  onCheckedChange={(checked) => set({ compareEnabled: checked })}
                />
                {t("widgetChart.compareToggle")}
              </label>
              <label className={labelCls}>
                {t("widgetChart.referencePeriodLabel")}
                <NativeSelect
                  value={String(props.comparePeriod ?? "previous")}
                  onChange={(e) => set({ comparePeriod: e.target.value })}
                >
                  <option value="previous">{t("widgetChart.periodPrevious")}</option>
                  <option value="sameLastYear">{t("widgetChart.periodSameLastYear")}</option>
                </NativeSelect>
              </label>
            </>
          )}
          {TS_CHART_TYPES.has(chartType) && (
            <fieldset className="flex flex-col gap-2 rounded border border-rule p-2">
              <legend className="px-1 text-xs font-medium">{t("widgetChart.tsSection")}</legend>
              <label className={labelCls}>
                {t("widgetChart.tsResampleLabel")}
                <NativeSelect
                  value={ts.tsResample ?? ""}
                  onChange={(e) => set({ tsResample: e.target.value })}
                >
                  {TS_GRAINS.map(([v, l]) => (
                    <option key={v} value={v}>
                      {l}
                    </option>
                  ))}
                </NativeSelect>
              </label>
              <label className={labelCls}>
                {t("widgetChart.tsResampleAggLabel")}
                <NativeSelect
                  value={ts.tsResampleAgg ?? "sum"}
                  onChange={(e) => set({ tsResampleAgg: e.target.value })}
                >
                  {TS_AGGS.map(([v, l]) => (
                    <option key={v} value={v}>
                      {l}
                    </option>
                  ))}
                </NativeSelect>
              </label>
              <label className={labelCls}>
                {t("widgetChart.tsWindowLabel")}
                <Input
                  type="number"
                  min={0}
                  step={1}
                  value={ts.tsWindow ?? 0}
                  onChange={(e) =>
                    set({ tsWindow: Math.max(0, Math.floor(Number(e.target.value) || 0)) })
                  }
                />
              </label>
              <label className={labelCls}>
                {t("widgetChart.tsWindowAggLabel")}
                <NativeSelect
                  value={ts.tsWindowAgg ?? "mean"}
                  onChange={(e) => set({ tsWindowAgg: e.target.value })}
                >
                  {TS_AGGS.filter(([v]) => v !== "last").map(([v, l]) => (
                    <option key={v} value={v}>
                      {l}
                    </option>
                  ))}
                </NativeSelect>
              </label>
              <label className={labelCls}>
                {t("widgetChart.tsAnomalyLabel")}
                <Input
                  type="number"
                  min={0}
                  step={0.5}
                  value={ts.tsAnomalyZ ?? 0}
                  onChange={(e) => set({ tsAnomalyZ: Math.max(0, Number(e.target.value) || 0) })}
                />
              </label>
            </fieldset>
          )}
          <label className={labelCls}>
            {t("widgetChart.xAxisType")}
            <NativeSelect
              value={String(props.xAxisType ?? "category")}
              onChange={(e) => set({ xAxisType: e.target.value })}
            >
              {AXIS_TYPES.map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                </option>
              ))}
            </NativeSelect>
          </label>
          <label className={labelCls}>
            {t("widgetChart.yAxisType")}
            <NativeSelect
              value={String(props.yAxisType ?? "value")}
              onChange={(e) => set({ yAxisType: e.target.value })}
            >
              {AXIS_TYPES.map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                </option>
              ))}
            </NativeSelect>
          </label>
          <label className={labelCls}>
            {t("widgetChart.yAxisUnitLabel")}
            <Input
              value={String(props.yAxisUnit ?? "")}
              onChange={(e) => set({ yAxisUnit: e.target.value })}
            />
          </label>
          <label className={labelCls}>
            {t("widgetChart.titleAria")}
            <Input
              value={String(props.title ?? "")}
              onChange={(e) => set({ title: e.target.value })}
            />
          </label>
          <label className="flex items-center gap-2">
            <Checkbox
              checked={Boolean(props.stack)}
              onCheckedChange={(checked) => set({ stack: checked })}
            />
            {t("widgetChart.stackToggle")}
          </label>
          <label className="flex items-center gap-2">
            <Checkbox
              checked={props.legend !== false}
              onCheckedChange={(checked) => set({ legend: checked })}
            />
            {t("widgetChart.legendToggle")}
          </label>
          <label className="flex items-center gap-2">
            <Checkbox
              checked={Boolean(props.zoom)}
              onCheckedChange={(checked) => set({ zoom: checked })}
            />
            {t("widgetChart.zoomToggle")}
          </label>
          <label className={labelCls}>
            {t("widgetChart.advancedOption")}
            <Textarea
              className="p-2 font-mono text-xs"
              rows={4}
              placeholder='{"color":["#f00"]}' /* gs-raw-color-ok: exemple JSON dans un placeholder */
              value={String(props.advancedOption ?? "")}
              onChange={(e) => set({ advancedOption: e.target.value })}
            />
          </label>
        </div>
      );
    },
    Component: ({ props, ctx }) => {
      const setCrossFilter = useSetCrossFilter();
      const analyticsCtx = useAnalyticsContext();
      const client = useItemClient();
      const data = ctx.data;
      const datasetId = data?.datasetId;
      const chartType = String(props.chartType ?? "bar");
      const originSourceId = String(props.dataSourceId ?? "");
      const compareRequested =
        Boolean(props.compareEnabled) && (chartType === "line" || chartType === "area");
      const comparePeriod = (props.comparePeriod as ReferenceMode | undefined) ?? "previous";
      const valueField = String(props.valueField ?? "");
      const agg = valueField ? "sum" : "count";

      const datasetQuery = useQuery({
        queryKey: qk.dataset(datasetId),
        queryFn: () => client.getDatasetConfig(datasetId as string),
        enabled: Boolean(compareRequested && datasetId),
      });
      const dataset = datasetQuery.data;
      const timeRange = analyticsCtx.timeRange;
      const compareActive = compareRequested && Boolean(dataset?.timeField) && Boolean(timeRange);
      const bucket = compareActive && timeRange ? bucketFor(timeRange) : "day";
      const referenceRange =
        compareActive && timeRange ? referenceWindow(timeRange, comparePeriod) : null;

      // Cache-key deviation from the naive ["chart-compare-current", datasetId,
      // timeRange, ...] form (see Task 5 brief): resolve the DataSource FIRST via
      // windowedStatisticsSource, then key the query on [label, source?.id,
      // source?.query] — mirrors indicator.tsx's useKpiComparison and
      // DataContext.tsx's own ["datasource", s.id, merged.query] idiom. This
      // folds the widget's own source id (`originSourceId`) and the fully
      // resolved, cross-filter-patched query into the key, so two chart widgets
      // on the same dataset+metric can't collide in the TanStack Query cache.
      const currentSource: DataSource | null =
        compareActive && timeRange
          ? windowedStatisticsSource(
              originSourceId,
              datasetId as string,
              dataset as DatasetConfig,
              analyticsCtx,
              timeRange,
              {
                groupBy: (dataset as DatasetConfig).timeField as string,
                bucket,
                agg,
                field: valueField || undefined,
              },
              data?.resolvedSource,
            )
          : null;
      const currentQuery = useQuery({
        queryKey: ["chart-compare-current", currentSource?.id, currentSource?.query],
        queryFn: () => client.queryDataSource(currentSource as DataSource),
        enabled: Boolean(compareActive && currentSource),
        refetchInterval: refreshIntervalMs(data?.resolvedSource),
      });
      const referenceSource: DataSource | null =
        compareActive && referenceRange
          ? windowedStatisticsSource(
              originSourceId,
              datasetId as string,
              dataset as DatasetConfig,
              analyticsCtx,
              referenceRange,
              {
                groupBy: (dataset as DatasetConfig).timeField as string,
                bucket,
                agg,
                field: valueField || undefined,
              },
              data?.resolvedSource,
            )
          : null;
      const referenceQuery = useQuery({
        queryKey: ["chart-compare-reference", referenceSource?.id, referenceSource?.query],
        queryFn: () => client.queryDataSource(referenceSource as DataSource),
        enabled: Boolean(compareActive && referenceSource),
        refetchInterval: refreshIntervalMs(data?.resolvedSource),
      });

      if (compareActive) {
        if (currentQuery.isLoading || referenceQuery.isLoading) return <LoadingState />;
        if (currentQuery.isError || referenceQuery.isError)
          return <DataError status={errorStatusOf(currentQuery.error ?? referenceQuery.error)} />;
        const timeField = (dataset as DatasetConfig).timeField as string;
        const option = buildCompareOption(
          props as unknown as ChartProps,
          toComparePoints(currentQuery.data, timeField),
          toComparePoints(referenceQuery.data, timeField),
          bucket,
        );
        return (
          <div className="relative h-full">
            <ExplorerMenu
              datasetId={datasetId}
              dataSourceId={originSourceId}
              resolvedSource={data?.resolvedSource}
              hasGeometry={data?.hasGeometry}
            />
            <Suspense
              fallback={
                <div className="text-xs text-ink-2">{t("widgetChart.loadingFallback")}</div>
              }
            >
              <EChart option={option} />
            </Suspense>
          </div>
        );
      }

      if (!data && props.dataSourceId) return <SourceMissing />;
      if (!data || data.loading) return <LoadingState />;
      if (data.error) return <DataError status={data.errorStatus} needsLogin={data.needsLogin} />;
      if (data.records.length === 0)
        return <p className="text-xs text-muted">{t("common.noData")}</p>;
      const option = buildOption(props as unknown as ChartProps, data.records);
      function handleClick(params: ClickParams) {
        const resolved = resolveClickFilter(chartType, props as unknown as ChartProps, params);
        if (!resolved) return;
        ctx.bus?.emit(ctx.widgetId ?? "", "categorySelected", { [resolved.field]: resolved.value });
        if (data?.datasetId)
          setCrossFilter(data.datasetId, resolved.field, resolved.value, originSourceId);
      }
      return (
        <div className="relative h-full">
          <ExplorerMenu
            datasetId={data.datasetId}
            dataSourceId={originSourceId}
            resolvedSource={data.resolvedSource}
            hasGeometry={data.hasGeometry}
          />
          <Suspense
            fallback={<div className="text-xs text-ink-2">{t("widgetChart.loadingFallback")}</div>}
          >
            <EChart option={option} onClick={handleClick} />
          </Suspense>
          <SampleBadge data={data} />
        </div>
      );
    },
  });
}
