// SPDX-License-Identifier: Apache-2.0
// X04 : webhooks sortants (ADR 0027) — journal des livraisons filtrable, rejeu, rotation du
// secret de signature. La création reste à l'API (POST /v1/webhooks).
import { useState } from "react";
import {
  useReplayWebhookDelivery,
  useRotateWebhookSecret,
  useWebhookDeliveries,
  useWebhooks,
} from "../api/hooks";
import { apiErrorMessage } from "../api/apiErrorMessage";
import type { OutboundWebhook, WebhookDelivery, WebhookDeliveryStatus } from "../api/types";
import { SettingsNav } from "../shell/chrome/SettingsNav";
import { TriptychLayout } from "../shell/chrome/TriptychLayout";
import { t, type MessageKey } from "../i18n";
import { formatDateTime } from "../lib/format";
import { Badge } from "../ui/kit/Badge";
import { Banner } from "../ui/kit/Banner";
import { Button } from "../ui/kit/Button";
import { DataTable } from "../ui/kit/DataTable";
import { EmptyState } from "../ui/kit/EmptyState";
import { Input } from "../ui/kit/Input";
import { LoadingState } from "../ui/kit/LoadingState";
import { PageTitle } from "../ui/kit/PageTitle";
import "../i18n/domains/integrations";

const FILTERS: { value: WebhookDeliveryStatus | undefined; label: MessageKey }[] = [
  { value: undefined, label: "webhooks.filterAll" },
  { value: "pending", label: "webhooks.filterPending" },
  { value: "delivered", label: "webhooks.filterDelivered" },
  { value: "failed", label: "webhooks.filterFailed" },
  { value: "forbidden", label: "webhooks.filterForbidden" },
];

const STATUS_VARIANT = {
  delivered: "ok",
  pending: "warn",
  failed: "danger",
  forbidden: "danger",
} as const;

function DeliveryLog({ hook }: { hook: OutboundWebhook }) {
  const [status, setStatus] = useState<WebhookDeliveryStatus | undefined>(undefined);
  const query = useWebhookDeliveries(hook.id, status);
  const replay = useReplayWebhookDelivery(hook.id);
  return (
    <section aria-labelledby="webhook-journal" className="flex flex-col gap-2">
      <h2 id="webhook-journal" className="text-sm font-medium text-ink">
        {t("webhooks.journalHeading")}
      </h2>
      <div className="flex flex-wrap gap-1">
        {FILTERS.map((f) => (
          <Button
            key={f.label}
            type="button"
            size="sm"
            variant={status === f.value ? "default" : "outline"}
            aria-pressed={status === f.value}
            onClick={() => setStatus(f.value)}
          >
            {t(f.label)}
          </Button>
        ))}
      </div>
      {replay.isSuccess && (
        <p role="status" className="text-sm text-ink">
          {t("webhooks.replayed")}
        </p>
      )}
      {replay.isError && (
        <p role="alert" className="text-sm text-danger">
          {apiErrorMessage(replay.error, t("webhooks.replayError"))}
        </p>
      )}
      {query.isLoading && <LoadingState />}
      {query.isError && (
        <Banner variant="danger" onRetry={() => void query.refetch()}>
          {t("webhooks.journalLoadError")}
        </Banner>
      )}
      {query.data && query.data.length === 0 && (
        <p className="text-sm text-ink-2">{t("webhooks.journalEmpty")}</p>
      )}
      {query.data && query.data.length > 0 && (
        <DataTable
          rows={query.data}
          getRowId={(d: WebhookDelivery) => d.id}
          columns={[
            {
              key: "date",
              label: t("webhooks.columnDate"),
              render: (d: WebhookDelivery) => formatDateTime(d.deliveredAt ?? d.createdAt),
            },
            {
              key: "event",
              label: t("webhooks.columnEvent"),
              render: (d: WebhookDelivery) => d.eventType,
            },
            {
              key: "status",
              label: t("webhooks.columnStatus"),
              render: (d: WebhookDelivery) => (
                <Badge variant={STATUS_VARIANT[d.status as WebhookDeliveryStatus] ?? "default"}>
                  {d.status}
                </Badge>
              ),
            },
            {
              key: "attempts",
              label: t("webhooks.columnAttempts"),
              render: (d: WebhookDelivery) => d.attempts,
            },
            {
              key: "payload",
              label: t("webhooks.columnPayload"),
              render: (d: WebhookDelivery) => (
                <code className="block max-w-xs truncate text-xs text-ink-2">
                  {JSON.stringify(d.payload)}
                </code>
              ),
            },
            {
              key: "error",
              label: t("webhooks.columnError"),
              render: (d: WebhookDelivery) =>
                d.lastError ? <span className="text-xs text-danger">{d.lastError}</span> : "—",
            },
            {
              key: "actions",
              label: "",
              render: (d: WebhookDelivery) =>
                d.status === "delivered" || d.status === "failed" ? (
                  <button
                    type="button"
                    className="text-sm text-accent underline"
                    disabled={replay.isPending}
                    onClick={() => replay.mutate(d.id)}
                  >
                    {t("webhooks.replay")}
                  </button>
                ) : null,
            },
          ]}
        />
      )}
    </section>
  );
}

function RotationForm({ hook }: { hook: OutboundWebhook }) {
  const rotate = useRotateWebhookSecret(hook.id);
  const [secretName, setSecretName] = useState("");
  const [graceHours, setGraceHours] = useState("24");
  const grace = Number(graceHours);
  const valid = secretName.trim() !== "" && Number.isInteger(grace) && grace >= 0 && grace <= 168;
  return (
    <section aria-labelledby="webhook-rotation" className="flex flex-col gap-2">
      <h2 id="webhook-rotation" className="text-sm font-medium text-ink">
        {t("webhooks.rotationHeading")}
      </h2>
      <p className="text-xs text-ink-2">{t("webhooks.rotationHelp")}</p>
      <form
        className="flex flex-wrap items-end gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          rotate.mutate(
            { secretName: secretName.trim(), graceHours: grace },
            { onSuccess: () => setSecretName("") },
          );
        }}
      >
        <label className="flex flex-col gap-1 text-sm text-ink">
          {t("webhooks.newSecret")}
          <Input value={secretName} onChange={(e) => setSecretName(e.target.value)} />
        </label>
        <label className="flex flex-col gap-1 text-sm text-ink">
          {t("webhooks.graceHours")}
          <Input
            type="number"
            min={0}
            max={168}
            value={graceHours}
            onChange={(e) => setGraceHours(e.target.value)}
          />
        </label>
        <Button type="submit" size="sm" disabled={!valid || rotate.isPending}>
          {t("webhooks.rotate")}
        </Button>
      </form>
      {rotate.isSuccess && (
        <p role="status" className="text-sm text-ink">
          {t("webhooks.rotated")}
        </p>
      )}
      {rotate.isError && (
        <p role="alert" className="text-sm text-danger">
          {apiErrorMessage(rotate.error, t("webhooks.rotateError"))}
        </p>
      )}
    </section>
  );
}

export function AdminWebhooksPage() {
  const query = useWebhooks();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const selected = query.data?.find((h) => h.id === selectedId) ?? null;
  return (
    <div className="-m-6 flex flex-1 flex-col overflow-hidden">
      <TriptychLayout
        browse={{ id: "back", label: t("domain.catalog"), content: <SettingsNav /> }}
        work={{
          id: "webhooks",
          label: t("webhooks.title"),
          content: (
            <div className="flex h-full flex-col gap-4 overflow-y-auto p-4">
              <PageTitle>{t("webhooks.title")}</PageTitle>
              {query.isLoading && <LoadingState />}
              {query.isError && (
                <Banner variant="danger" onRetry={() => void query.refetch()}>
                  {t("webhooks.loadError")}
                </Banner>
              )}
              {query.data && query.data.length === 0 && <EmptyState title={t("webhooks.empty")} />}
              <ul className="flex flex-col gap-2">
                {query.data?.map((hook) => (
                  <li
                    key={hook.id}
                    className="flex flex-col gap-1 rounded-md border border-rule p-2"
                  >
                    <Button
                      type="button"
                      variant={hook.id === selectedId ? "default" : "ghost"}
                      size="sm"
                      className="self-start"
                      aria-pressed={hook.id === selectedId}
                      onClick={() => setSelectedId(hook.id)}
                    >
                      {hook.url}
                    </Button>
                    <span className="text-xs text-ink-2">
                      {hook.eventTypes.join(", ")} ·{" "}
                      {t("webhooks.secretLine", { name: hook.secretName })}
                      {hook.previousSecretName && hook.previousSecretExpiresAt && (
                        <>
                          {" · "}
                          {t("webhooks.previousSecretLine", {
                            name: hook.previousSecretName,
                            date: formatDateTime(hook.previousSecretExpiresAt),
                          })}
                        </>
                      )}
                    </span>
                    {!hook.enabled && (
                      <span className="text-xs text-danger">
                        {t("webhooks.disabled", { reason: hook.disabledReason ?? "—" })}
                      </span>
                    )}
                  </li>
                ))}
              </ul>
              {selected && <DeliveryLog key={selected.id} hook={selected} />}
            </div>
          ),
        }}
        inspect={{
          id: "detail",
          label: t("webhooks.rotationHeading"),
          content: (
            <div className="p-3">
              {selected && <RotationForm key={selected.id} hook={selected} />}
            </div>
          ),
        }}
      />
    </div>
  );
}
