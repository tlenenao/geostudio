// SPDX-License-Identifier: Apache-2.0
import { useState } from "react";
import {
  useAcknowledgeAlertRule,
  useAlertEvaluations,
  useAlertRulesForDataset,
  useCreateAlertRule,
  useEvaluateAlertRule,
  useSaveAlertRule,
} from "../api/hooks";
import { useItemClient } from "../api/ItemClientProvider";
import { isConflictError } from "../api/ApiError";
import { SaveConflictNotice } from "./SaveConflictNotice";
import type { AlertChannel, AlertRulePayload, AlertRuleSummary } from "../api/types";
import { apiErrorMessage } from "../api/apiErrorMessage";
import { t, type MessageKey } from "../i18n";
import { PipelineScheduleEditor } from "./pipeline/PipelineScheduleEditor";
import { SecretParamSelect } from "./pipeline/SecretParamSelect";
import type { PipelineRefreshPolicy } from "../api/types";
import { Button } from "../ui/kit/Button";
import { ANALYTICS_AGGREGATES, aggregateNeedsP, DEFAULT_PERCENTILE } from "./aggregates";
import { PercentileInput } from "./PercentileInput";
import { formatDateTime } from "../lib/format";
import "../i18n/domains/automation";
import { NativeSelect } from "../ui/kit/NativeSelect";
import { Input } from "../ui/kit/Input";

// GET /alerts/{id}/evaluations pagine déjà côté cœur (limit/offset, SP-50)
// mais cette ligne tronquait silencieusement l'historique à la limite par
// défaut du cœur (100) sans jamais l'envoyer ni exposer de contrôle — même
// patron que ReportRunPanel/PipelineRunPanel (limite croissante, pas
// d'offset).
const EVALUATIONS_PAGE_SIZE = 100;

// K05 : un champ datetime-local parle en heure locale sans fuseau ; le cœur exige un
// instant avec fuseau (ISO 8601).
function isoToLocalInput(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = new Date(iso);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
}

function AlertRuleRow({
  rule,
  onEdit,
}: {
  rule: AlertRuleSummary;
  onEdit: (rule: AlertRuleSummary) => void;
}) {
  const [limit, setLimit] = useState(EVALUATIONS_PAGE_SIZE);
  const evaluationsQuery = useAlertEvaluations(rule.itemId, { limit });
  const evaluateNow = useEvaluateAlertRule();
  const acknowledge = useAcknowledgeAlertRule();
  const evaluations = evaluationsQuery.data ?? [];
  const latest = evaluations[0];
  // K05 : l'accusé porte sur la dernière évaluation terminale (une `pending` peut la précéder).
  const lastDone = evaluations.find((e) => e.state !== "pending");
  const canAcknowledge = lastDone?.state === "firing" && !lastDone.acknowledgedAt;
  return (
    <div className="flex flex-col gap-1 border-t border-rule py-1 text-xs">
      <div className="flex items-center justify-between gap-2">
        <span>{rule.title}</span>
        <div className="flex items-center gap-2">
          <span className={latest?.state === "firing" ? "font-semibold text-danger" : "text-ink-2"}>
            {latest
              ? t(
                  `alertRule.state${latest.state[0].toUpperCase()}${latest.state.slice(1)}` as MessageKey,
                )
              : "—"}
          </span>
          <Button type="button" variant="outline" size="sm" onClick={() => onEdit(rule)}>
            {t("alertRule.editButton")}
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={evaluateNow.isPending}
            onClick={() => evaluateNow.mutate(rule.itemId)}
          >
            {t("alertRule.evaluateNowButton")}
          </Button>
          {canAcknowledge && (
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={acknowledge.isPending}
              onClick={() => acknowledge.mutate(rule.itemId)}
            >
              {t("alertRule.acknowledgeButton")}
            </Button>
          )}
        </div>
      </div>
      {latest && (
        <p className="text-ink-2">
          {latest.value !== null && `${t("alertRule.value", { value: latest.value })} · `}
          {formatDateTime(latest.createdAt)}
        </p>
      )}
      {latest?.error && (
        <p className="text-danger" data-testid="alert-latest-error">
          {latest.error}
        </p>
      )}
      {lastDone?.state === "firing" && lastDone.acknowledgedAt && (
        <p className="text-ink-2">
          {t("alertRule.acknowledged", { at: formatDateTime(lastDone.acknowledgedAt) })}
        </p>
      )}
      {latest?.notifyStatus === "silenced" && (
        <p className="text-ink-2">{t("alertRule.notifySilenced")}</p>
      )}
      {acknowledge.isError && (
        <p role="alert" className="text-danger">
          {apiErrorMessage(acknowledge.error, t("alertRule.acknowledgeError"))}
        </p>
      )}
      {latest?.notifyStatus === "failed" && (
        <p className="text-danger">
          {t("alertRule.notifyFailed", { reason: latest.notifyError ?? "" })}
        </p>
      )}
      {evaluateNow.isError && (
        <p role="alert" className="text-danger">
          {apiErrorMessage(evaluateNow.error, t("alertRule.evaluateError"))}
        </p>
      )}
      {evaluateNow.isSuccess && (
        <p role="status" className="text-ink-2">
          {t("alertRule.evaluateStarted")}
        </p>
      )}
      {evaluations.length >= limit && (
        <Button
          type="button"
          variant="outline"
          size="sm"
          className="self-start"
          onClick={() => setLimit((l) => l + EVALUATIONS_PAGE_SIZE)}
        >
          {t("alertRule.loadMore")}
        </Button>
      )}
    </div>
  );
}

export function AlertRuleEditor({
  datasetItemId,
  owner,
}: {
  datasetItemId: string;
  owner: string;
}) {
  const rulesQuery = useAlertRulesForDataset(datasetItemId);
  const createRule = useCreateAlertRule();
  const [name, setName] = useState("");
  const [expr, setExpr] = useState("");
  const [channel, setChannel] = useState<AlertChannel>({ kind: "webhook", url: "" });
  const [agg, setAgg] = useState("count");
  const [field, setField] = useState("");
  const [p, setP] = useState(DEFAULT_PERCENTILE);
  const [refreshPolicy, setRefreshPolicy] = useState<PipelineRefreshPolicy | null>(null);
  // K05 : persistance, fenêtre glissante, silence.
  const [forEvaluations, setForEvaluations] = useState(1);
  const [windowField, setWindowField] = useState("");
  const [windowMinutes, setWindowMinutes] = useState(60);
  const [silencedUntil, setSilencedUntil] = useState("");
  const [createError, setCreateError] = useState<string | null>(null);

  const client = useItemClient();
  const saveRule = useSaveAlertRule();
  // REV-271 : règle en cours de modification (payload complet relu, version lue).
  const [editing, setEditing] = useState<{ itemId: string; payload: AlertRulePayload } | null>(
    null,
  );
  const [conflict, setConflict] = useState(false);

  function resetForm() {
    setName("");
    setExpr("");
    setChannel({ kind: "webhook", url: "" });
    setAgg("count");
    setField("");
    setP(DEFAULT_PERCENTILE);
    setRefreshPolicy(null);
    setForEvaluations(1);
    setWindowField("");
    setWindowMinutes(60);
    setSilencedUntil("");
    setEditing(null);
    setConflict(false);
  }

  async function loadForEdit(itemId: string, title: string) {
    setCreateError(null);
    try {
      const payload = await client.getAlertRuleConfig(itemId);
      setName(title);
      setExpr(payload.condition.expr);
      setChannel(payload.channels[0] ?? { kind: "webhook", url: "" });
      setAgg(String(payload.query.agg ?? "count"));
      setField(typeof payload.query.field === "string" ? payload.query.field : "");
      setP(typeof payload.query.p === "number" ? payload.query.p : DEFAULT_PERCENTILE);
      setRefreshPolicy(payload.refreshPolicy);
      setForEvaluations(payload.condition.forEvaluations ?? 1);
      setWindowField(payload.window?.field ?? "");
      setWindowMinutes(payload.window?.minutes ?? 60);
      setSilencedUntil(isoToLocalInput(payload.silencedUntil));
      setEditing({ itemId, payload });
      setConflict(false);
    } catch {
      setCreateError(t("alertRule.loadError"));
    }
  }

  // K05 : un seuil composé (plusieurs `measures`, posé par l'API ou le MCP) n'est pas
  // éditable ici : sa requête est conservée telle quelle.
  const compositeQuery = Array.isArray(editing?.payload.query.measures);

  function buildRuleFields() {
    return {
      // Champ vidé pendant la saisie = 0 : borné à 1 à l'envoi (le cœur borne le maximum).
      condition: { expr, forEvaluations: Math.max(1, Math.floor(forEvaluations) || 1) },
      window: windowField
        ? { field: windowField, minutes: Math.max(1, Math.floor(windowMinutes) || 1) }
        : null,
      silencedUntil: silencedUntil ? new Date(silencedUntil).toISOString() : null,
    };
  }

  function buildQuery(): Record<string, unknown> {
    const query: Record<string, unknown> = { agg };
    if (agg !== "count" && field) query.field = field;
    if (aggregateNeedsP(agg)) query.p = p;
    return query;
  }

  async function handleUpdate() {
    if (editing === null) return;
    setCreateError(null);
    try {
      await saveRule.mutateAsync({
        itemId: editing.itemId,
        datasetItemId,
        payload: {
          ...editing.payload, // conserve messageTemplate, canaux au-delà du premier, baseVersion
          query: compositeQuery ? editing.payload.query : buildQuery(),
          ...buildRuleFields(),
          refreshPolicy: refreshPolicy ?? editing.payload.refreshPolicy,
          channels: [channel, ...editing.payload.channels.slice(1)],
        },
      });
      resetForm();
    } catch (e) {
      if (isConflictError(e)) {
        setConflict(true);
        return;
      }
      setCreateError(t("alertRule.saveError"));
    }
  }

  async function handleCreate() {
    setCreateError(null);
    try {
      await createRule.mutateAsync({
        title: name,
        owner,
        alert: {
          datasetItemId,
          query: buildQuery(),
          ...buildRuleFields(),
          refreshPolicy: refreshPolicy ?? { enabled: true, cron: "*/15 * * * *" },
          channels: [channel],
          messageTemplate: "Alert {ruleName}: value={value} ({state})",
        },
      });
      resetForm();
    } catch {
      setCreateError(t("alertRule.createError"));
    }
  }

  return (
    <div className="flex flex-col gap-2">
      <p className="text-xs font-medium text-ink-2">{t("alertRule.heading")}</p>
      {rulesQuery.isError && (
        <p role="alert" className="text-sm text-danger">
          {t("alertRule.loadError")}
        </p>
      )}
      {(rulesQuery.data ?? []).map((rule) => (
        <AlertRuleRow
          key={rule.itemId}
          rule={rule}
          onEdit={(r) => void loadForEdit(r.itemId, r.title)}
        />
      ))}
      <div className="flex flex-col gap-2 border-t border-rule pt-2 text-xs">
        <label className="flex flex-col gap-1">
          {t("alertRule.nameLabel")}
          <Input
            value={name}
            disabled={editing !== null}
            onChange={(e) => setName(e.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1">
          {t("alertRule.conditionLabel")}
          <Input
            className="font-mono"
            placeholder="value > 100"
            value={expr}
            onChange={(e) => setExpr(e.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1">
          {t("alertRule.channelLabel")}
          <NativeSelect
            className="w-auto"
            value={channel.kind}
            onChange={(e) =>
              setChannel(
                e.target.value === "webhook"
                  ? { kind: "webhook", url: "" }
                  : { kind: "email", to: "", smtpSecretName: "" },
              )
            }
          >
            <option value="webhook">{t("alertRule.channelWebhookOption")}</option>
            <option value="email">{t("alertRule.channelEmailOption")}</option>
          </NativeSelect>
        </label>
        {channel.kind === "webhook" && (
          <>
            <label className="flex flex-col gap-1">
              {t("alertRule.webhookUrlLabel")}
              <Input
                value={channel.url}
                onChange={(e) => setChannel({ ...channel, url: e.target.value })}
              />
            </label>
            <span>{t("alertRule.signingSecretLabel")}</span>
            <SecretParamSelect
              ariaLabel={t("alertRule.signingSecretLabel")}
              kindFilter="bearer_token"
              value={channel.signingSecretName ?? ""}
              onChange={(v) => {
                const { signingSecretName: _drop, ...rest } = channel;
                setChannel(v ? { ...rest, signingSecretName: v } : rest);
              }}
            />
          </>
        )}
        {channel.kind === "email" && (
          <>
            <label className="flex flex-col gap-1">
              {t("alertRule.recipientLabel")}
              <Input
                value={channel.to}
                onChange={(e) =>
                  setChannel({
                    kind: "email",
                    to: e.target.value,
                    smtpSecretName: channel.smtpSecretName,
                  })
                }
              />
            </label>
            <SecretParamSelect
              ariaLabel="secretName"
              kindFilter="smtp"
              value={channel.smtpSecretName}
              onChange={(v) => setChannel({ kind: "email", to: channel.to, smtpSecretName: v })}
            />
          </>
        )}
        <label className="flex flex-col gap-1">
          {t("alertRule.forEvaluationsLabel")}
          <Input
            type="number"
            min={1}
            max={100}
            value={forEvaluations}
            onChange={(e) => setForEvaluations(Number(e.target.value))}
          />
        </label>
        <label className="flex flex-col gap-1">
          {t("alertRule.windowFieldLabel")}
          <Input value={windowField} onChange={(e) => setWindowField(e.target.value)} />
        </label>
        {windowField && (
          <label className="flex flex-col gap-1">
            {t("alertRule.windowMinutesLabel")}
            <Input
              type="number"
              min={1}
              value={windowMinutes}
              onChange={(e) => setWindowMinutes(Number(e.target.value))}
            />
          </label>
        )}
        <label className="flex flex-col gap-1">
          {t("alertRule.silencedUntilLabel")}
          <Input
            type="datetime-local"
            value={silencedUntil}
            onChange={(e) => setSilencedUntil(e.target.value)}
          />
        </label>
        {compositeQuery && <p className="text-ink-2">{t("alertRule.compositeQueryHint")}</p>}
        <label className="flex flex-col gap-1">
          {t("alertRule.aggregateLabel")}
          <NativeSelect className="w-auto" value={agg} onChange={(e) => setAgg(e.target.value)}>
            {ANALYTICS_AGGREGATES.map((a) => (
              <option key={a.value} value={a.value}>
                {a.label}
              </option>
            ))}
          </NativeSelect>
        </label>
        {agg !== "count" && (
          <label className="flex flex-col gap-1">
            {t("alertRule.fieldLabel")}
            <Input value={field} onChange={(e) => setField(e.target.value)} />
          </label>
        )}
        {aggregateNeedsP(agg) && (
          <PercentileInput
            label={t("alertRule.percentileLabel")}
            value={p}
            className="h-control rounded border border-control bg-surface px-2 text-xs text-ink"
            onCommit={setP}
          />
        )}
        <PipelineScheduleEditor value={refreshPolicy} onChange={setRefreshPolicy} />
        {conflict && (
          <SaveConflictNotice onReload={() => editing && void loadForEdit(editing.itemId, name)} />
        )}
        <div className="flex gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            className="self-start"
            onClick={() => void (editing ? handleUpdate() : handleCreate())}
            disabled={createRule.isPending || saveRule.isPending}
          >
            {editing ? t("alertRule.updateButton") : t("alertRule.createButton")}
          </Button>
          {editing && (
            <Button type="button" variant="outline" size="sm" onClick={resetForm}>
              {t("alertRule.cancelEditButton")}
            </Button>
          )}
        </div>
        {createError && (
          <p role="alert" className="text-danger">
            {createError}
          </p>
        )}
      </div>
    </div>
  );
}
