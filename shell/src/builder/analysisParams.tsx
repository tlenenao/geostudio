// SPDX-License-Identifier: Apache-2.0
// Paramètres d'un outil d'analyse, partagés par le widget Analyse et l'éditeur de sources.
import { useQuery } from "@tanstack/react-query";
import { useItemClient } from "../api/ItemClientProvider";
import { qk } from "../api/queryKeys";
import type { AnalysisTool } from "../api/types";
import { t } from "../i18n";
import "../i18n/domains/widgets";
import { Field } from "../ui/kit/Field";
import { Input } from "../ui/kit/Input";
import { NativeSelect } from "../ui/kit/NativeSelect";

/** Pourquoi un résultat est partiel : l'aperçu d'un isochrone est limité par ses origines, celui
 *  des autres outils par le nombre d'entités rendues. */
export const truncatedText = (tool: string) =>
  t(tool === "isochrone" ? "widgetAnalysis.truncatedIsochrone" : "widgetAnalysis.truncated");

type ParamSpec = NonNullable<AnalysisTool["paramsSchema"]["properties"]>[string];

function paramType(spec: ParamSpec): string {
  if (spec.type) return spec.type;
  return spec.anyOf?.find((a) => a.type && a.type !== "null")?.type ?? "string";
}

// Convertit la saisie texte d'un paramètre vers la valeur typée attendue par le schéma.
function coerce(spec: ParamSpec, raw: string): unknown {
  if (raw.trim() === "") return undefined; // le cœur applique sa valeur par défaut
  const type = paramType(spec);
  if (type === "number" || type === "integer") return Number(raw);
  if (type === "boolean") return raw === "true";
  if (type === "array")
    return raw
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
  return raw;
}

export function paramsFromRaw(
  tool: AnalysisTool,
  raw: Record<string, string>,
): Record<string, unknown> {
  const params: Record<string, unknown> = {};
  for (const [name, spec] of Object.entries(tool.paramsSchema.properties ?? {})) {
    const v = coerce(spec, raw[name] ?? "");
    if (v !== undefined) params[name] = v;
  }
  return params;
}

/** Inverse de `paramsFromRaw`, pour rouvrir des paramètres enregistrés. */
export function rawFromParams(params: Record<string, unknown>): Record<string, string> {
  return Object.fromEntries(
    Object.entries(params).map(([k, v]) => [k, Array.isArray(v) ? v.join(", ") : String(v)]),
  );
}

export function requiredParamsFilled(tool: AnalysisTool, raw: Record<string, string>): boolean {
  return (tool.paramsSchema.required ?? []).every((name) => (raw[name] ?? "").trim() !== "");
}

export function AnalysisParamFields({
  tool,
  raw,
  onChange,
  idPrefix = "analysis-param",
}: {
  tool: AnalysisTool;
  raw: Record<string, string>;
  onChange: (raw: Record<string, string>) => void;
  idPrefix?: string;
}) {
  const client = useItemClient();
  const props = tool.paramsSchema.properties ?? {};
  const required = new Set(tool.paramsSchema.required ?? []);
  // Outil raster (zonalStats) : choix du raster dans la liste des COG hébergés, pas un id à saisir.
  const rasters = useQuery({
    queryKey: qk.analysisRasters(),
    queryFn: () => client.listHostedRasterSources(),
    enabled: "rasterItemId" in props,
  });
  return (
    <>
      {Object.entries(props).map(([name, spec]) => {
        const id = `${idPrefix}-${name}`;
        const label = `${spec.title ?? name}${required.has(name) ? " *" : ""}`;
        const type = paramType(spec);
        const value = raw[name] ?? "";
        const set = (v: string) => onChange({ ...raw, [name]: v });
        return (
          <Field key={name} label={label} htmlFor={id} hint={spec.description}>
            {name === "rasterItemId" ? (
              <NativeSelect id={id} value={value} onChange={(e) => set(e.target.value)}>
                <option value="">{t("widgetAnalysis.choose")}</option>
                {(rasters.data ?? []).map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.title}
                  </option>
                ))}
              </NativeSelect>
            ) : spec.enum || type === "boolean" ? (
              <NativeSelect id={id} value={value} onChange={(e) => set(e.target.value)}>
                <option value="">{t("widgetAnalysis.default")}</option>
                {(spec.enum ?? ["true", "false"]).map((v) => (
                  <option key={v} value={v}>
                    {v}
                  </option>
                ))}
              </NativeSelect>
            ) : (
              <Input
                id={id}
                type={type === "number" || type === "integer" ? "number" : "text"}
                value={value}
                onChange={(e) => set(e.target.value)}
              />
            )}
          </Field>
        );
      })}
    </>
  );
}
