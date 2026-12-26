// SPDX-License-Identifier: Apache-2.0
import { useState } from "react";
import type { DataRecord, DataSource } from "../api/types";
import type { BucketGranularity } from "../lib/comparisonWindow";
import { t } from "../i18n";
import { ANALYTICS_AGGREGATES, aggregateNeedsP, DEFAULT_PERCENTILE } from "./aggregates";
import { AnalysisSourceFields, withSourceType } from "./AnalysisSourceFields";
import { PercentileInput } from "./PercentileInput";
import { Button } from "../ui/kit/Button";
import { useDatasetConfig } from "../api/hooks";
import "../i18n/domains/builderPanels";
import { Input } from "../ui/kit/Input";
import { NativeSelect } from "../ui/kit/NativeSelect";
import { Textarea } from "../ui/kit/Textarea";

type Measure = { field?: string; agg: string; label?: string; p?: number; metric?: string };

// AUD-131 (D7) : paliers de rafraîchissement planifié ; le cœur borne à [5 s, 1 h].
const REFRESH_CHOICES = [
  [10, "dataSourcePanel.refresh10s"],
  [30, "dataSourcePanel.refresh30s"],
  [60, "dataSourcePanel.refresh1m"],
  [300, "dataSourcePanel.refresh5m"],
  [900, "dataSourcePanel.refresh15m"],
  [3600, "dataSourcePanel.refresh1h"],
] as const;

// REV-119 : ajoute une mesure référençant une métrique nommée du dataset de la source.
function MetricPicker({
  sourceId,
  datasetId,
  onPick,
}: {
  sourceId: string;
  datasetId: string;
  onPick: (key: string) => void;
}) {
  const { data } = useDatasetConfig(datasetId);
  const entries = Object.entries(data?.metrics ?? {});
  if (entries.length === 0) return null;
  return (
    <NativeSelect
      aria-label={t("dataSourcePanel.addMetricAria", { id: sourceId })}
      className="text-xs"
      value=""
      onChange={(e) => e.target.value && onPick(e.target.value)}
    >
      <option value="">{t("dataSourcePanel.addMetricOption")}</option>
      {entries.map(([key, m]) => (
        <option key={key} value={key}>
          {m.label || key}
        </option>
      ))}
    </NativeSelect>
  );
}

const BUCKET_OPTIONS: { value: BucketGranularity; label: string }[] = [
  { value: "hour", label: t("dataSourcePanel.bucketHourOption") },
  { value: "day", label: t("dataSourcePanel.bucketDayOption") },
  { value: "week", label: t("dataSourcePanel.bucketWeekOption") },
  { value: "month", label: t("dataSourcePanel.bucketMonthOption") },
  { value: "quarter", label: t("dataSourcePanel.bucketQuarterOption") },
  { value: "year", label: t("dataSourcePanel.bucketYearOption") },
];

// Le cœur refuse un bucket sans groupBy à un seul champ
// (_validate_fields: "bucket requires a single-field groupBy"). L'UI
// reflète cet invariant au lieu de laisser construire une requête que le
// serveur rejettera.
function bucketAllowed(groupBy: unknown): boolean {
  if (Array.isArray(groupBy)) return groupBy.length === 1;
  return typeof groupBy === "string" && groupBy.trim() !== "";
}

// A single field ("region") is passed through unchanged; a comma-separated
// value ("origin,destination") becomes a string[] — the multi-field tidy
// groupBy that sankey/treemap/sunburst need (SP-14f).
function parseGroupBy(raw: string): string | string[] {
  const parts = raw
    .split(",")
    .map((p) => p.trim())
    .filter(Boolean);
  return parts.length > 1 ? parts : raw;
}

function groupByDisplayValue(groupBy: unknown): string {
  return Array.isArray(groupBy) ? groupBy.join(",") : String(groupBy ?? "");
}

function StaticRecordRow({
  record,
  onChange,
  onRemove,
}: {
  record: DataRecord;
  onChange: (properties: Record<string, unknown>) => void;
  onRemove: () => void;
}) {
  const [text, setText] = useState(JSON.stringify(record.properties));
  const [error, setError] = useState<string | null>(null);
  function commit() {
    try {
      const parsed = JSON.parse(text);
      setError(null);
      onChange(parsed);
    } catch {
      setError(t("dataSourcePanel.invalidJson"));
    }
  }
  return (
    <div className="flex flex-col gap-1 rounded border border-rule p-1">
      <div className="flex items-center gap-1">
        <Textarea
          aria-label={t("dataSourcePanel.recordPropertiesAria", { id: record.id })}
          className="h-16 flex-1 p-1 font-mono text-xs"
          value={text}
          onChange={(e) => setText(e.target.value)}
          onBlur={commit}
        />
        <button
          type="button"
          aria-label={t("dataSourcePanel.removeRecordAria", { id: record.id })}
          className="text-xs text-danger"
          onClick={onRemove}
        >
          ✕
        </button>
      </div>
      {error && (
        <span role="alert" className="text-xs text-danger">
          {error}
        </span>
      )}
    </div>
  );
}

export function DataSourcePanel({
  sources,
  onChange,
  onPromote,
  sourceLabel = (s) => s.layer || s.id,
  promotingId,
}: {
  sources: DataSource[];
  onChange: (sources: DataSource[]) => void;
  onPromote?: (id: string) => void;
  promotingId?: string | null;
  sourceLabel?: (s: DataSource) => string;
}) {
  function add() {
    onChange([
      ...sources,
      { id: crypto.randomUUID(), type: "features", service: "core", layer: "", query: {} },
    ]);
  }
  function remove(id: string) {
    onChange(sources.filter((s) => s.id !== id));
  }
  function patch(id: string, changes: Partial<DataSource>) {
    onChange(sources.map((s) => (s.id === id ? { ...s, ...changes } : s)));
  }
  function patchQuery(id: string, changes: Record<string, unknown>) {
    const s = sources.find((x) => x.id === id);
    patch(id, { query: { ...(s?.query ?? {}), ...changes } });
  }
  function measuresOf(s: DataSource): Measure[] {
    return Array.isArray(s.query.measures) ? (s.query.measures as Measure[]) : [];
  }
  function setMeasures(s: DataSource, measures: Measure[]) {
    patchQuery(s.id, { measures });
  }

  return (
    <div className="flex flex-col gap-2">
      <ul className="flex flex-col gap-2">
        {sources.map((s) => (
          <li key={s.id} className="rounded border border-rule p-2 text-sm">
            <div className="flex items-center justify-between">
              <NativeSelect
                aria-label={t("dataSourcePanel.typeAria", { id: s.id })}
                className="text-xs"
                value={s.type}
                onChange={(e) => {
                  const next = withSourceType(s, e.target.value as DataSource["type"], sources);
                  onChange(sources.map((x) => (x.id === s.id ? next : x)));
                }}
              >
                <option value="features">{t("dataSourcePanel.typeFeaturesOption")}</option>
                <option value="statistics">{t("dataSourcePanel.typeStatisticsOption")}</option>
                <option value="static">{t("dataSourcePanel.typeStaticOption")}</option>
                <option value="analysis">{t("dataSourcePanel.typeAnalysisOption")}</option>
              </NativeSelect>
              <button
                type="button"
                aria-label={t("dataSourcePanel.removeSourceAria", { label: sourceLabel(s) })}
                className="text-xs text-danger"
                onClick={() => remove(s.id)}
              >
                ✕
              </button>
            </div>
            {(s.type === "features" || s.type === "statistics") && (
              <Input
                aria-label={t("dataSourcePanel.collectionAria", { id: s.id })}
                placeholder={t("dataSourcePanel.collectionPlaceholder")}
                className="mt-1 text-xs"
                value={s.layer}
                onChange={(e) => patch(s.id, { layer: e.target.value })}
              />
            )}
            {s.type === "analysis" && (
              <AnalysisSourceFields
                source={s}
                sources={sources}
                sourceLabel={sourceLabel}
                onChange={(analysis) => patch(s.id, { analysis })}
              />
            )}
            {s.type !== "static" && (
              <NativeSelect
                aria-label={t("dataSourcePanel.refreshAria", { id: s.id })}
                className="mt-1 text-xs"
                value={s.live ? "live" : String(s.refreshSeconds ?? "")}
                onChange={(e) =>
                  patch(
                    s.id,
                    e.target.value === "live"
                      ? { live: true, refreshSeconds: undefined }
                      : {
                          live: undefined,
                          refreshSeconds: e.target.value ? Number(e.target.value) : undefined,
                        },
                  )
                }
              >
                <option value="">{t("dataSourcePanel.refreshNever")}</option>
                {s.service === "core" && s.type !== "analysis" && (
                  // Z07 / ADR 0026 : flux SSE des versions de la collection du cœur.
                  <option value="live">{t("dataSourcePanel.refreshLive")}</option>
                )}
                {REFRESH_CHOICES.map(([seconds, key]) => (
                  <option key={seconds} value={seconds}>
                    {t(key)}
                  </option>
                ))}
              </NativeSelect>
            )}
            {s.type === "features" &&
              onPromote &&
              (s.datasetId ? (
                <p className="mt-1 text-xs text-ok">{t("dataSourcePanel.sharedDatasetActive")}</p>
              ) : (
                <button
                  type="button"
                  aria-label={t("dataSourcePanel.promoteAria", { id: s.id })}
                  className="mt-1 rounded border border-rule px-2 py-0.5 text-xs hover:bg-sunken disabled:opacity-50"
                  disabled={!s.layer || promotingId === s.id}
                  onClick={() => onPromote(s.id)}
                >
                  {promotingId === s.id
                    ? t("dataSourcePanel.promotingLabel")
                    : t("dataSourcePanel.promoteButton")}
                </button>
              ))}
            {s.type === "statistics" && (
              <div className="mt-1 flex flex-col gap-1">
                <Input
                  aria-label={t("dataSourcePanel.groupByAria", { id: s.id })}
                  placeholder={t("dataSourcePanel.groupByPlaceholder")}
                  className="text-xs"
                  value={groupByDisplayValue(s.query.groupBy)}
                  onChange={(e) => {
                    const groupBy = parseGroupBy(e.target.value);
                    // Un bucket devenu invalide (groupBy élargi à plusieurs champs) doit
                    // être effacé ici même : c'est le seul select qui pourrait sinon le
                    // faire, et il est justement désactivé quand bucketAllowed est faux.
                    patchQuery(s.id, {
                      groupBy,
                      bucket: bucketAllowed(groupBy) ? s.query.bucket : undefined,
                    });
                  }}
                />
                <Input
                  aria-label={t("dataSourcePanel.splitAria", { id: s.id })}
                  placeholder={t("dataSourcePanel.splitPlaceholder")}
                  className="text-xs"
                  value={String(s.query.split ?? "")}
                  onChange={(e) => patchQuery(s.id, { split: e.target.value })}
                />
                <NativeSelect
                  aria-label={t("dataSourcePanel.bucketAria", { id: s.id })}
                  className="text-xs"
                  disabled={!bucketAllowed(s.query.groupBy)}
                  value={String(s.query.bucket ?? "")}
                  onChange={(e) => patchQuery(s.id, { bucket: e.target.value || undefined })}
                >
                  <option value="">{t("dataSourcePanel.bucketNoneOption")}</option>
                  {BUCKET_OPTIONS.map((b) => (
                    <option key={b.value} value={b.value}>
                      {b.label}
                    </option>
                  ))}
                </NativeSelect>
                <div className="flex gap-1">
                  <NativeSelect
                    aria-label={t("dataSourcePanel.aggAria", { id: s.id })}
                    className="text-xs"
                    value={String(s.query.agg ?? "count")}
                    onChange={(e) =>
                      patchQuery(s.id, {
                        agg: e.target.value,
                        p: aggregateNeedsP(e.target.value) ? DEFAULT_PERCENTILE : undefined,
                      })
                    }
                  >
                    {ANALYTICS_AGGREGATES.map((a) => (
                      <option key={a.value} value={a.value}>
                        {a.label}
                      </option>
                    ))}
                  </NativeSelect>
                  <Input
                    aria-label={t("dataSourcePanel.fieldAria", { id: s.id })}
                    placeholder={t("dataSourcePanel.fieldPlaceholder")}
                    className="text-xs"
                    value={String(s.query.field ?? "")}
                    onChange={(e) => patchQuery(s.id, { field: e.target.value })}
                  />
                </div>
                {aggregateNeedsP(String(s.query.agg ?? "count")) && (
                  <PercentileInput
                    label={t("dataSourcePanel.percentileLabel", { id: s.id })}
                    value={Number(s.query.p ?? DEFAULT_PERCENTILE)}
                    className="text-xs"
                    placeholder={t("dataSourcePanel.percentilePlaceholder")}
                    onCommit={(p) => patchQuery(s.id, { p })}
                  />
                )}
                <Input
                  aria-label={t("dataSourcePanel.binsAria", { id: s.id })}
                  type="number"
                  min={1}
                  max={100}
                  placeholder={t("dataSourcePanel.binsPlaceholder")}
                  className="text-xs"
                  value={String(s.query.bins ?? "")}
                  onChange={(e) =>
                    patchQuery(s.id, { bins: e.target.value ? Number(e.target.value) : undefined })
                  }
                />
                {measuresOf(s).length > 0 && (
                  <ul className="flex flex-col gap-1">
                    {measuresOf(s).map((m, mi) => (
                      <li key={mi} className="flex items-center gap-1">
                        {m.metric ? (
                          <span className="text-xs">
                            {t("dataSourcePanel.metricMeasure", { key: m.metric })}
                          </span>
                        ) : (
                          <>
                            <NativeSelect
                              aria-label={t("dataSourcePanel.measureAggAria", {
                                n: mi + 1,
                                id: s.id,
                              })}
                              className="text-xs"
                              value={m.agg}
                              onChange={(e) =>
                                setMeasures(
                                  s,
                                  measuresOf(s).map((x, i) =>
                                    i === mi
                                      ? {
                                          ...x,
                                          agg: e.target.value,
                                          p: aggregateNeedsP(e.target.value)
                                            ? DEFAULT_PERCENTILE
                                            : undefined,
                                        }
                                      : x,
                                  ),
                                )
                              }
                            >
                              {ANALYTICS_AGGREGATES.map((a) => (
                                <option key={a.value} value={a.value}>
                                  {a.label}
                                </option>
                              ))}
                            </NativeSelect>
                            <Input
                              aria-label={t("dataSourcePanel.measureFieldAria", {
                                n: mi + 1,
                                id: s.id,
                              })}
                              placeholder={t("dataSourcePanel.fieldPlaceholder")}
                              className="text-xs"
                              value={String(m.field ?? "")}
                              onChange={(e) =>
                                setMeasures(
                                  s,
                                  measuresOf(s).map((x, i) =>
                                    i === mi ? { ...x, field: e.target.value } : x,
                                  ),
                                )
                              }
                            />
                            {aggregateNeedsP(m.agg) && (
                              <PercentileInput
                                label={t("dataSourcePanel.measurePercentileLabel", {
                                  n: mi + 1,
                                  id: s.id,
                                })}
                                value={Number(m.p ?? DEFAULT_PERCENTILE)}
                                className="text-xs"
                                placeholder={t("dataSourcePanel.measurePercentilePlaceholder")}
                                onCommit={(p) =>
                                  setMeasures(
                                    s,
                                    measuresOf(s).map((x, i) => (i === mi ? { ...x, p } : x)),
                                  )
                                }
                              />
                            )}
                          </>
                        )}
                        <button
                          type="button"
                          aria-label={t("dataSourcePanel.removeMeasureAria", {
                            n: mi + 1,
                            id: s.id,
                          })}
                          className="text-xs text-danger"
                          onClick={() =>
                            setMeasures(
                              s,
                              measuresOf(s).filter((_, i) => i !== mi),
                            )
                          }
                        >
                          ✕
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
                <button
                  type="button"
                  aria-label={t("dataSourcePanel.addMeasureAria", { id: s.id })}
                  className="rounded border border-rule px-2 py-0.5 text-xs hover:bg-sunken"
                  onClick={() => setMeasures(s, [...measuresOf(s), { agg: "sum", field: "" }])}
                >
                  {t("dataSourcePanel.addMeasureButton")}
                </button>
                {s.datasetId && (
                  <MetricPicker
                    sourceId={s.id}
                    datasetId={s.datasetId}
                    onPick={(key) =>
                      setMeasures(s, [...measuresOf(s), { agg: "count", metric: key }])
                    }
                  />
                )}
              </div>
            )}
            {s.type === "static" && (
              <div className="mt-1 flex flex-col gap-1">
                {(Array.isArray(s.query.records) ? (s.query.records as DataRecord[]) : []).map(
                  (r) => (
                    <StaticRecordRow
                      key={r.id}
                      record={r}
                      onChange={(properties) =>
                        patchQuery(s.id, {
                          records: (s.query.records as DataRecord[]).map((x) =>
                            x.id === r.id ? { ...x, properties } : x,
                          ),
                        })
                      }
                      onRemove={() =>
                        patchQuery(s.id, {
                          records: (s.query.records as DataRecord[]).filter((x) => x.id !== r.id),
                        })
                      }
                    />
                  ),
                )}
                <button
                  type="button"
                  className="rounded border border-rule px-2 py-0.5 text-xs hover:bg-sunken"
                  onClick={() =>
                    patchQuery(s.id, {
                      records: [
                        ...(Array.isArray(s.query.records)
                          ? (s.query.records as DataRecord[])
                          : []),
                        { id: crypto.randomUUID(), properties: {} },
                      ],
                    })
                  }
                >
                  {t("dataSourcePanel.addRecordButton")}
                </button>
              </div>
            )}
          </li>
        ))}
        {sources.length === 0 && (
          <li className="text-xs text-ink-2">{t("dataSourcePanel.emptySources")}</li>
        )}
      </ul>
      <Button type="button" size="sm" variant="outline" onClick={add}>
        {t("dataSourcePanel.addSourceButton")}
      </Button>
    </div>
  );
}
