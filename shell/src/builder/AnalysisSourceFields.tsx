// SPDX-License-Identifier: Apache-2.0
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useItemClient } from "../api/ItemClientProvider";
import { qk } from "../api/queryKeys";
import type { DataSource } from "../api/types";
import { t } from "../i18n";
import "../i18n/domains/builderPanels";
import "../i18n/domains/widgets";
import { Field } from "../ui/kit/Field";
import { NativeSelect } from "../ui/kit/NativeSelect";
import {
  AnalysisParamFields,
  paramsFromRaw,
  rawFromParams,
  requiredParamsFilled,
} from "./analysisParams";
import { canFeedAnalysis } from "./useAnalysisSources";

/** Change le type d'une source en gardant une forme acceptée par le cœur : `analysis` n'existe que
 *  sur ce type, qui n'a ni couche ni dataset à lui. */
export function withSourceType(
  source: DataSource,
  type: DataSource["type"],
  sources: DataSource[],
): DataSource {
  if (type !== "analysis") {
    const { analysis: _analysis, ...rest } = source;
    return { ...rest, type };
  }
  return {
    id: source.id,
    type,
    service: "core",
    layer: "",
    query: {},
    analysis: {
      inputSourceId: sources.find((s) => s.id !== source.id && canFeedAnalysis(s))?.id ?? "",
      tool: "",
      params: {},
    },
  };
}

export function AnalysisSourceFields({
  source,
  sources,
  sourceLabel,
  onChange,
}: {
  source: DataSource;
  sources: DataSource[];
  sourceLabel: (s: DataSource) => string;
  onChange: (analysis: NonNullable<DataSource["analysis"]>) => void;
}) {
  const client = useItemClient();
  const tools = useQuery({
    queryKey: qk.analysisTools(),
    queryFn: () => client.listAnalysisTools(),
  });
  const collections = useQuery({
    queryKey: qk.analysisCollections(),
    queryFn: () => client.listCollections({ limit: 200 }),
  });
  const analysis = source.analysis ?? { inputSourceId: "", tool: "", params: {} };
  // Saisie brute : reconvertir les valeurs typées à chaque frappe perdrait « 1. » ou « a, ».
  const [raw, setRaw] = useState(() => rawFromParams(analysis.params));
  // Paramètres changés ailleurs (annuler, rétablir) : la saisie repart de la config.
  const paramsKey = JSON.stringify(analysis.params);
  const [sentKey, setSentKey] = useState(paramsKey);
  if (paramsKey !== sentKey) {
    setSentKey(paramsKey);
    setRaw(rawFromParams(analysis.params));
  }
  const inputs = sources.filter((s) => s.id !== source.id && canFeedAnalysis(s));
  const orphan = !inputs.some((s) => s.id === analysis.inputSourceId);
  const tool = tools.data?.find((x) => x.name === analysis.tool);
  const incomplete =
    !analysis.tool ||
    (tool &&
      (!requiredParamsFilled(tool, raw) ||
        (tool.needsOtherCollection && !analysis.otherCollectionId)));
  const id = `analysis-source-${source.id}`;
  return (
    <div className="mt-1 flex flex-col gap-2">
      <Field label={t("dataSourcePanel.analysisInput")} htmlFor={`${id}-input`}>
        <NativeSelect
          id={`${id}-input`}
          value={orphan ? "" : analysis.inputSourceId}
          onChange={(e) => onChange({ ...analysis, inputSourceId: e.target.value })}
        >
          <option value="">{t("widgetAnalysis.choose")}</option>
          {inputs.map((s) => (
            <option key={s.id} value={s.id}>
              {sourceLabel(s)}
            </option>
          ))}
        </NativeSelect>
      </Field>
      {orphan && (
        <p role="alert" className="text-xs text-danger">
          {t("dataSourcePanel.analysisOrphan")}
        </p>
      )}
      <Field label={t("widgetAnalysis.tool")} htmlFor={`${id}-tool`} hint={tool?.help}>
        <NativeSelect
          id={`${id}-tool`}
          value={analysis.tool}
          onChange={(e) => {
            setRaw({});
            setSentKey("{}");
            onChange({ inputSourceId: analysis.inputSourceId, tool: e.target.value, params: {} });
          }}
        >
          <option value="">{t("widgetAnalysis.choose")}</option>
          {analysis.tool && !tool && <option value={analysis.tool}>{analysis.tool}</option>}
          {(tools.data ?? []).map((x) => (
            <option key={x.name} value={x.name}>
              {x.label}
            </option>
          ))}
        </NativeSelect>
      </Field>
      {tool?.needsOtherCollection && (
        <Field label={t("widgetAnalysis.other")} htmlFor={`${id}-other`}>
          <NativeSelect
            id={`${id}-other`}
            value={analysis.otherCollectionId ?? ""}
            onChange={(e) =>
              onChange({ ...analysis, otherCollectionId: e.target.value || undefined })
            }
          >
            <option value="">{t("widgetAnalysis.choose")}</option>
            {(collections.data ?? []).map((c) => (
              <option key={c.id} value={c.id}>
                {c.title}
              </option>
            ))}
          </NativeSelect>
        </Field>
      )}
      {tool && (
        <AnalysisParamFields
          tool={tool}
          raw={raw}
          idPrefix={`${id}-param`}
          onChange={(next) => {
            const params = paramsFromRaw(tool, next);
            setRaw(next);
            setSentKey(JSON.stringify(params));
            onChange({ ...analysis, params });
          }}
        />
      )}
      {incomplete && (
        <p role="status" className="text-xs text-ink-2">
          {t(
            analysis.tool
              ? "dataSourcePanel.analysisIncomplete"
              : "dataSourcePanel.analysisToolMissing",
          )}
        </p>
      )}
      <p className="text-xs text-ink-2">{t("dataSourcePanel.analysisLoginHint")}</p>
    </div>
  );
}
