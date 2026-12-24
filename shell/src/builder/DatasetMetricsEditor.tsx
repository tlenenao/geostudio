// SPDX-License-Identifier: Apache-2.0
import { useState } from "react";
import type { DatasetMetric } from "../api/types";
import { t } from "../i18n";
import { Button } from "../ui/kit/Button";
import { ANALYTICS_AGGREGATES, aggregateNeedsP, DEFAULT_PERCENTILE } from "./aggregates";
import { PercentileInput } from "./PercentileInput";
import "../i18n/domains/admin";
import "../i18n/domains/misc";
import { Input } from "../ui/kit/Input";
import { NativeSelect } from "../ui/kit/NativeSelect";

// Même regex et plafond que core DatasetPayload (REV-119).
const METRIC_KEY = /^[a-z][A-Za-z0-9_]{0,63}$/;
const MAX_METRICS = 50;
const RATIO = "ratio";

// Éditeur des métriques nommées d'un dataset : clé stable + agrégat + champ.
// Pas de CEL libre (un seul moteur d'évaluation, cf. spec REV-119).
export function DatasetMetricsEditor({
  metrics,
  fieldNames,
  onChange,
}: {
  metrics: Record<string, DatasetMetric>;
  fieldNames: string[];
  onChange: (next: Record<string, DatasetMetric>) => void;
}) {
  const [newKey, setNewKey] = useState("");
  const [error, setError] = useState<string | null>(null);

  // DATA-13 : un ratio ne référence que des métriques simples (même règle que le cœur).
  const simpleKeys = Object.keys(metrics).filter((k) => metrics[k].agg !== RATIO);

  function patch(key: string, changes: Partial<DatasetMetric>) {
    onChange({ ...metrics, [key]: { ...metrics[key], ...changes } });
  }
  function add() {
    if (!METRIC_KEY.test(newKey)) return setError(t("datasetMetrics.keyInvalid"));
    if (newKey in metrics) return setError(t("datasetMetrics.keyDuplicate"));
    if (Object.keys(metrics).length >= MAX_METRICS) return setError(t("datasetMetrics.tooMany"));
    setError(null);
    onChange({ ...metrics, [newKey]: { agg: "count" } });
    setNewKey("");
  }
  function remove(key: string) {
    const next = { ...metrics };
    delete next[key];
    onChange(next);
  }

  return (
    <div className="mt-2 flex flex-col gap-2">
      <p className="text-xs font-medium text-ink-2">{t("datasetMetrics.heading")}</p>
      {Object.entries(metrics).map(([key, m]) => (
        <div key={key} className="flex flex-wrap items-center gap-1 rounded border border-rule p-2">
          <code className="text-xs">{key}</code>
          <Input
            aria-label={t("datasetMetrics.labelAria", { key })}
            placeholder={t("datasetMetrics.labelPlaceholder")}
            className="text-xs"
            value={m.label ?? ""}
            onChange={(e) => patch(key, { label: e.target.value || null })}
          />
          <NativeSelect
            aria-label={t("datasetMetrics.aggAria", { key })}
            className="text-xs"
            value={m.agg}
            onChange={(e) =>
              patch(key, {
                agg: e.target.value,
                p: aggregateNeedsP(e.target.value) ? DEFAULT_PERCENTILE : null,
                field: e.target.value === "count" || e.target.value === RATIO ? null : m.field,
                ...(m.agg === RATIO ? { numerator: null, denominator: null } : {}),
              })
            }
          >
            {ANALYTICS_AGGREGATES.map((a) => (
              <option key={a.value} value={a.value}>
                {a.label}
              </option>
            ))}
            <option value={RATIO}>{t("datasetRatio.agg")}</option>
          </NativeSelect>
          {m.agg === RATIO &&
            (["numerator", "denominator"] as const).map((side) => (
              <NativeSelect
                key={side}
                aria-label={t(`datasetRatio.${side}Aria`, { key })}
                className="text-xs"
                value={m[side] ?? ""}
                onChange={(e) => patch(key, { [side]: e.target.value || null })}
              >
                <option value="">{t("datasetRatio.termPlaceholder")}</option>
                {simpleKeys.map((k) => (
                  <option key={k} value={k}>
                    {k}
                  </option>
                ))}
              </NativeSelect>
            ))}
          {m.agg !== "count" && m.agg !== RATIO && (
            <NativeSelect
              aria-label={t("datasetMetrics.fieldAria", { key })}
              className="text-xs"
              value={m.field ?? ""}
              onChange={(e) => patch(key, { field: e.target.value || null })}
            >
              <option value="">{t("datasetMetrics.fieldPlaceholder")}</option>
              {fieldNames.map((f) => (
                <option key={f} value={f}>
                  {f}
                </option>
              ))}
            </NativeSelect>
          )}
          {aggregateNeedsP(m.agg) && (
            <PercentileInput
              label={t("datasetMetrics.percentileAria", { key })}
              value={Number(m.p ?? DEFAULT_PERCENTILE)}
              onCommit={(p) => patch(key, { p })}
            />
          )}
          <Input
            aria-label={t("datasetMetrics.formatAria", { key })}
            placeholder={t("datasetMetrics.formatPlaceholder")}
            className="text-xs w-24"
            value={m.format ?? ""}
            onChange={(e) => patch(key, { format: e.target.value || null })}
          />
          <Input
            aria-label={t("datasetMetrics.unitAria", { key })}
            placeholder={t("datasetMetrics.unitPlaceholder")}
            className="text-xs w-20"
            value={m.unit ?? ""}
            onChange={(e) => patch(key, { unit: e.target.value || null })}
          />
          <button
            type="button"
            aria-label={t("datasetMetrics.removeAria", { key })}
            className="text-xs text-danger"
            onClick={() => remove(key)}
          >
            ✕
          </button>
        </div>
      ))}
      <div className="flex items-center gap-2">
        <Input
          aria-label={t("datasetMetrics.newKeyAria")}
          placeholder={t("datasetMetrics.newKeyPlaceholder")}
          className="text-xs"
          value={newKey}
          onChange={(e) => setNewKey(e.target.value)}
        />
        <Button type="button" variant="outline" size="sm" onClick={add}>
          {t("datasetMetrics.addButton")}
        </Button>
      </div>
      {error && (
        <p role="alert" className="text-xs text-danger">
          {error}
        </p>
      )}
    </div>
  );
}
