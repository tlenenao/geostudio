// SPDX-License-Identifier: Apache-2.0
// ARC-25 : widget « Analyse » — exécute un outil d'analyse spatiale (op de pipeline) sur une
// collection via POST /v1/collections/{id}/analysis (mêmes portes que /aggregate : droits,
// champs masqués, limites géographiques). Résultat éphémère en lecture, ou collection créée.
// Relié à une carte par le bus : `setSelection` limite l'analyse aux entités choisies et lance un
// aperçu automatique ; `resultComputed`/`resultCleared` l'affichent ou le retirent.
import { useCallback, useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { registerWidget, type WidgetContext } from "../registry";
import { useBusAction } from "../ActionBusContext";
import {
  AnalysisParamFields,
  paramsFromRaw,
  requiredParamsFilled,
  truncatedText,
} from "../analysisParams";
import { useItemClient } from "../../api/ItemClientProvider";
import { qk } from "../../api/queryKeys";
import type { AnalysisRequest, AnalysisResult } from "../../api/types";
import { escapeInValue } from "../../lib/analyticsPatch";
import { Button } from "../../ui/kit/Button";
import { Input } from "../../ui/kit/Input";
import { NativeSelect } from "../../ui/kit/NativeSelect";
import { Field } from "../../ui/kit/Field";
import { t } from "../../i18n";
import "../../i18n/domains/widgets";

/** Délai sans changement avant un aperçu automatique. */
export const PREVIEW_DELAY_MS = 400;

type Selection = { collectionId: string; pkColumn: string; ids: string[]; truncated: boolean };

function selectionFromPayload(payload: unknown): Selection | null {
  const p = payload as Partial<Record<keyof Selection, unknown>> | null | undefined;
  if (typeof p?.collectionId !== "string" || typeof p.pkColumn !== "string") return null;
  if (!Array.isArray(p.ids) || p.ids.length === 0) return null;
  return {
    collectionId: p.collectionId,
    pkColumn: p.pkColumn,
    ids: p.ids.map(String),
    truncated: p.truncated === true,
  };
}

function AnalysisPanel({ ctx }: { ctx: WidgetContext }) {
  const client = useItemClient();
  const { bus, widgetId } = ctx;
  const tools = useQuery({
    queryKey: qk.analysisTools(),
    queryFn: () => client.listAnalysisTools(),
  });
  const collections = useQuery({
    queryKey: qk.analysisCollections(),
    queryFn: () => client.listCollections({ limit: 200 }),
  });
  const [toolName, setToolName] = useState("");
  const [sourceId, setSourceId] = useState("");
  const [otherId, setOtherId] = useState("");
  const [raw, setRaw] = useState<Record<string, string>>({});
  const [title, setTitle] = useState("");
  const [selection, setSelection] = useState<Selection | null>(null);
  const [result, setResult] = useState<AnalysisResult | null>(null);
  const [saved, setSaved] = useState<AnalysisResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  // Requête du résultat affiché : seule elle peut être enregistrée.
  const [shownKey, setShownKey] = useState("");
  const [running, setRunning] = useState(false);
  const [saving, setSaving] = useState(false);
  // Une seule exécution éphémère à la fois : la suivante annule la précédente.
  const current = useRef<AbortController | null>(null);
  const shown = useRef(false); // un résultat à retirer de la carte

  const tool = tools.data?.find((x) => x.name === toolName);
  const complete = Boolean(tool && sourceId) && (!tool?.needsOtherCollection || Boolean(otherId));
  const ready = complete && !running && !saving;

  const body: Omit<AnalysisRequest, "output"> | null = tool
    ? {
        tool: tool.name,
        params: paramsFromRaw(tool, raw),
        otherCollectionId: tool.needsOtherCollection ? otherId : undefined,
        filters: selection
          ? { [`${selection.pkColumn}__in`]: selection.ids.map(escapeInValue).join(",") }
          : undefined,
      }
    : null;

  const cancel = useCallback(() => {
    current.current?.abort();
    current.current = null;
    setRunning(false);
  }, []);
  const clear = useCallback(() => {
    cancel();
    setResult(null);
    setSaved(null);
    setError(null);
    if (shown.current) bus?.emit(widgetId ?? "", "resultCleared", {});
    shown.current = false;
  }, [bus, widgetId, cancel]);

  const preview = useCallback(
    async (collectionId: string, request: Omit<AnalysisRequest, "output">) => {
      current.current?.abort();
      const controller = new AbortController();
      current.current = controller;
      setRunning(true);
      setError(null);
      setSaved(null);
      try {
        const next = await client.runAnalysis(
          collectionId,
          { ...request, output: "ephemeral" },
          controller.signal,
        );
        if (controller.signal.aborted) return;
        setResult(next);
        setShownKey(JSON.stringify([collectionId, request]));
        shown.current = true;
        bus?.emit(widgetId ?? "", "resultComputed", {
          tool: request.tool,
          params: request.params,
          featureCollection: next.featureCollection,
          truncated: next.truncated ?? false,
        });
      } catch (e) {
        if (controller.signal.aborted) return;
        clear();
        setError(e instanceof Error ? e.message : t("widgetAnalysis.failed"));
      } finally {
        if (current.current === controller) {
          current.current = null;
          setRunning(false);
        }
      }
    },
    [client, bus, widgetId, clear],
  );

  const outdated = shownKey !== JSON.stringify([sourceId, body]);

  // Aperçu automatique : seulement avec une sélection et des paramètres complets.
  const auto = selection && complete && tool && requiredParamsFilled(tool, raw) ? body : null;
  const autoKey = auto ? JSON.stringify([sourceId, auto]) : null;
  useEffect(() => {
    if (!autoKey) return;
    const [collectionId, request] = JSON.parse(autoKey) as [string, typeof body & object];
    const timer = setTimeout(() => void preview(collectionId, request), PREVIEW_DELAY_MS);
    return () => {
      clearTimeout(timer);
      cancel(); // réponse devenue sans objet
    };
  }, [autoKey, preview, cancel]);
  // Démontage (onglet, modale) : la requête s'arrête et la carte ne garde pas le résultat.
  const latestClear = useRef(clear);
  useEffect(() => {
    latestClear.current = clear;
  });
  useEffect(() => () => latestClear.current(), []);

  useBusAction(bus, widgetId, "setSelection", (payload) => {
    const next = selectionFromPayload(payload);
    if (!next) {
      if (selection) leaveSelection();
      return;
    }
    if (next.collectionId !== sourceId && result) clear();
    setSelection(next);
    setSourceId(next.collectionId);
  });
  function leaveSelection() {
    setSelection(null);
    clear();
  }

  async function save() {
    if (!body) return;
    setSaving(true);
    setError(null);
    setSaved(null);
    try {
      setSaved(
        await client.runAnalysis(sourceId, { ...body, output: "collection", title: title.trim() }),
      );
      setTitle(""); // un second clic ne recrée pas la même collection
    } catch (e) {
      setError(e instanceof Error ? e.message : t("widgetAnalysis.failed"));
    } finally {
      setSaving(false);
    }
  }

  const known = collections.data ?? [];
  const collectionOptions = known.map((c) => (
    <option key={c.id} value={c.id}>
      {c.title}
    </option>
  ));

  return (
    <form
      className="flex flex-col gap-2 text-sm"
      onSubmit={(e) => {
        e.preventDefault();
        if (body) void preview(sourceId, body);
      }}
    >
      <Field label={t("widgetAnalysis.tool")} htmlFor="analysis-tool" hint={tool?.help}>
        <NativeSelect
          id="analysis-tool"
          value={toolName}
          onChange={(e) => {
            setToolName(e.target.value);
            setRaw({});
            clear();
          }}
        >
          <option value="">{t("widgetAnalysis.choose")}</option>
          {(tools.data ?? []).map((x) => (
            <option key={x.name} value={x.name}>
              {x.label}
            </option>
          ))}
        </NativeSelect>
      </Field>
      <Field label={t("widgetAnalysis.source")} htmlFor="analysis-source">
        <NativeSelect
          id="analysis-source"
          value={sourceId}
          onChange={(e) => {
            leaveSelection(); // sélection et résultat d'une autre collection n'ont plus de sens
            setSourceId(e.target.value);
          }}
        >
          <option value="">{t("widgetAnalysis.choose")}</option>
          {/* Collection reçue de la carte, hors des 200 premières listées. */}
          {sourceId && !known.some((c) => c.id === sourceId) && (
            <option value={sourceId}>{sourceId}</option>
          )}
          {collectionOptions}
        </NativeSelect>
      </Field>
      {selection && (
        <div className="flex flex-wrap items-center gap-2 rounded-md bg-raised px-2 py-1 text-xs">
          <span>
            {t("widgetAnalysis.selectionCount", { count: selection.ids.length })}
            {selection.truncated ? ` ${t("widgetAnalysis.selectionTruncated")}` : ""}
          </span>
          <Button type="button" size="sm" variant="outline" onClick={leaveSelection}>
            {t("widgetAnalysis.wholeCollection")}
          </Button>
        </div>
      )}
      {tool?.needsOtherCollection && (
        <Field label={t("widgetAnalysis.other")} htmlFor="analysis-other">
          <NativeSelect
            id="analysis-other"
            value={otherId}
            onChange={(e) => setOtherId(e.target.value)}
          >
            <option value="">{t("widgetAnalysis.choose")}</option>
            {collectionOptions}
          </NativeSelect>
        </Field>
      )}
      {tool && <AnalysisParamFields tool={tool} raw={raw} onChange={setRaw} />}
      <div className="flex items-center gap-2">
        <Button type="submit" size="sm" disabled={!ready}>
          {t("widgetAnalysis.run")}
        </Button>
        {running && (
          <span role="status" className="text-xs text-ink-2">
            {t("widgetAnalysis.running")}
          </span>
        )}
      </div>
      {error && (
        <p role="alert" className="text-xs text-danger">
          {error}
        </p>
      )}
      {result && (
        <div className="flex flex-col gap-2">
          <p role="status">
            {t("widgetAnalysis.resultCount", {
              count: String(result.featureCollection?.features.length ?? 0),
            })}
            {result.truncated ? ` ${truncatedText(result.tool)}` : ""}
          </p>
          <div className="flex items-end gap-2">
            <Field label={t("widgetAnalysis.saveTitle")} htmlFor="analysis-title">
              <Input id="analysis-title" value={title} onChange={(e) => setTitle(e.target.value)} />
            </Field>
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={!ready || outdated || title.trim() === ""}
              onClick={() => void save()}
            >
              {t("widgetAnalysis.save")}
            </Button>
          </div>
          {outdated && <p className="text-xs text-ink-2">{t("widgetAnalysis.outdated")}</p>}
        </div>
      )}
      {saved && (
        <p role="status">{t("widgetAnalysis.saved", { count: String(saved.rowCount ?? 0) })}</p>
      )}
    </form>
  );
}

export function registerAnalysisWidget(): void {
  registerWidget({
    type: "analysis",
    label: t("widgetAnalysis.paletteLabel"),
    defaultProps: {},
    defaultSize: { w: 6, h: 6 },
    events: ["resultComputed", "resultCleared"],
    actions: ["setSelection"],
    configSchema: [],
    PropsPanel: () => <p className="text-xs">{t("widgetAnalysis.propsHint")}</p>,
    Component: ({ ctx }) =>
      // En édition, aucun appel réseau : simple repère visuel.
      ctx.mode === "edit" ? (
        <p className="text-sm text-text">{t("widgetAnalysis.editHint")}</p>
      ) : (
        <AnalysisPanel ctx={ctx} />
      ),
  });
}
