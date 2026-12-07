// SPDX-License-Identifier: Apache-2.0
import { useId, useState } from "react";
import {
  useCreateSecret,
  useDeleteSecret,
  useListSecrets,
  useUpdateSecret,
} from "../../api/domains/secrets.hooks";
import { ApiError } from "../../api/ApiError";
import type { SecretPayload, SecretSummary } from "../../api/types";
import { t } from "../../i18n";
import { Button } from "../../ui/kit/Button";
import { Field } from "../../ui/kit/Field";
import { ConfirmDialog } from "../../ui/kit/ConfirmDialog";
import { usePanelTrigger } from "../../ui/kit/usePanelTrigger";
import "../../i18n/domains/automation";
import { NativeSelect } from "../../ui/kit/NativeSelect";

// Filtre d'affichage : ne montre jamais le payload déchiffré (le cœur ne le
// retourne de toute façon jamais, ConnectorSecretOut = {id,name,kind,
// createdAt,updatedAt}) — même discipline documentée par
// core/app/secrets/routes.py. GAP-43.
export function SecretParamSelect({
  value,
  onChange,
  ariaLabel,
  kindFilter,
  disabled,
}: {
  value: string;
  onChange: (name: string) => void;
  ariaLabel: string;
  kindFilter?: SecretPayload["kind"];
  // Revue finale Vague C (point 2, D55) : PipelineNodeInspector propage
  // `readOnly` jusqu'ici. Désactive aussi la création/suppression de secret
  // depuis cet inspecteur (pas seulement la sélection de valeur) — une
  // mutation globale de secret déclenchée depuis un pipeline en lecture
  // seule serait tout aussi surprenante que muter le nœud lui-même.
  disabled?: boolean;
}) {
  const secretsQuery = useListSecrets();
  const createSecret = useCreateSecret();
  const updateSecret = useUpdateSecret();
  const deleteSecret = useDeleteSecret();
  const [creating, setCreating] = useState(false);
  // REV-297 : secret en cours de remplacement (PUT) — son formulaire remplace celui de création.
  const [editing, setEditing] = useState<SecretSummary | null>(null);
  const editPanel = usePanelTrigger(editing !== null);
  const createPanel = usePanelTrigger(creating);
  const [pendingDeleteId, setPendingDeleteId] = useState<string | null>(null);
  const options = (secretsQuery.data ?? []).filter((s) => !kindFilter || s.kind === kindFilter);

  return (
    <div className="flex flex-col gap-1">
      <NativeSelect
        aria-label={ariaLabel}
        className="h-9 rounded-md border border-control bg-surface px-2 text-sm text-ink w-auto"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        disabled={disabled}
      >
        <option value="">{t("secretParamSelect.choose")}</option>
        {options.map((s) => (
          <option key={s.id} value={s.name}>
            {s.name}
          </option>
        ))}
      </NativeSelect>
      {!disabled && (
        <>
          <ul className="flex flex-col gap-1">
            {options.map((s) => (
              <li key={s.id} className="flex items-center justify-between gap-2 text-xs text-ink-2">
                <span>{s.name}</span>
                <span className="flex gap-2">
                  <button
                    type="button"
                    className="text-accent hover:underline"
                    {...(editing?.id === s.id ? editPanel.triggerProps : {})}
                    onClick={() => {
                      setCreating(false);
                      setEditing(s);
                    }}
                  >
                    {t("secretParamSelect.editButton", { name: s.name })}
                  </button>
                  <button
                    type="button"
                    className="text-danger hover:underline"
                    onClick={() => setPendingDeleteId(s.id)}
                  >
                    {t("secretParamSelect.deleteButton", { name: s.name })}
                  </button>
                </span>
              </li>
            ))}
          </ul>
          <button
            type="button"
            className="w-fit text-xs text-accent hover:underline"
            {...createPanel.triggerProps}
            onClick={() => {
              setEditing(null);
              setCreating(true);
            }}
          >
            {t("secretParamSelect.createSecretButton")}
          </button>
        </>
      )}
      {creating && (
        <div {...createPanel.panelProps}>
          <SecretCreateForm
            kindFilter={kindFilter}
            onCreated={(name) => {
              onChange(name);
              setCreating(false);
            }}
            onCancel={() => setCreating(false)}
            createSecret={(input) => createSecret.mutateAsync(input)}
          />
        </div>
      )}
      {editing && (
        <div {...editPanel.panelProps}>
          <SecretCreateForm
            key={editing.id}
            editing={editing}
            kindFilter={editing.kind as SecretPayload["kind"]}
            onCreated={() => setEditing(null)}
            onCancel={() => setEditing(null)}
            createSecret={(input) =>
              updateSecret.mutateAsync({ id: editing.id, payload: input.payload })
            }
          />
        </div>
      )}
      <ConfirmDialog
        open={pendingDeleteId !== null}
        title={t("secretParamSelect.deleteConfirmTitle")}
        message={t("secretParamSelect.deleteConfirmMessage")}
        confirmLabel={t("secretParamSelect.deleteConfirmButton")}
        pending={deleteSecret.isPending}
        onCancel={() => setPendingDeleteId(null)}
        onConfirm={() => {
          if (!pendingDeleteId) return;
          deleteSecret.mutate(pendingDeleteId, {
            onSuccess: () => setPendingDeleteId(null),
          });
        }}
      />
    </div>
  );
}

const KIND_LABELS: Record<SecretPayload["kind"], string> = {
  api_key: t("secretParamSelect.kindApiKey"),
  bearer_token: t("secretParamSelect.kindBearerToken"),
  basic_auth: t("secretParamSelect.kindBasicAuth"),
  oauth2_client_credentials: t("secretParamSelect.kindOAuth2"),
  postgres_dsn: t("secretParamSelect.kindPostgresDsn"),
  smtp: t("secretParamSelect.kindSmtp"),
  snowflake_dsn: t("secretParamSelect.kindSnowflakeDsn"),
  bigquery_dsn: t("secretParamSelect.kindBigqueryDsn"),
  mssql_dsn: t("secretParamSelect.kindMssqlDsn"),
  oracle_dsn: t("secretParamSelect.kindOracleDsn"),
  databricks_dsn: t("secretParamSelect.kindDatabricksDsn"),
  s3_credentials: t("secretParamSelect.kindS3Credentials"),
  azure_blob_credentials: t("secretParamSelect.kindAzureBlobCredentials"),
  gcs_credentials: t("secretParamSelect.kindGcsCredentials"),
  oauth2_client: t("secretParamSelect.kindOAuth2Client"),
  mongodb_uri: t("secretParamSelect.kindMongodbUri"),
};

const BUCKET_PLACEHOLDER_KEYS = {
  s3_credentials: "secretParamSelect.bucketUrlPlaceholderS3",
  azure_blob_credentials: "secretParamSelect.bucketUrlPlaceholderAz",
  gcs_credentials: "secretParamSelect.bucketUrlPlaceholderGs",
} as const;

// Kinds d'entrepôt retirés (CORE-07) : lisibles, jamais créables (422 côté cœur).
const DEPRECATED_KINDS = ["snowflake_dsn", "bigquery_dsn", "databricks_dsn"];
const ALL_KINDS = (Object.keys(KIND_LABELS) as SecretPayload["kind"][]).filter(
  (k) => !DEPRECATED_KINDS.includes(k),
);

// Un formulaire minimal par variante, pas un générateur JSON Schema complet —
// les variantes de SecretPayload sont fixes et connues (design SP-53 §1 ;
// 13 depuis Vague 2 : bigquery_dsn/mssql_dsn/oracle_dsn/s3_credentials/
// azure_blob_credentials/gcs_credentials en plus des 7 précédentes).
function SecretCreateForm({
  kindFilter,
  editing,
  onCreated,
  onCancel,
  createSecret,
}: {
  kindFilter?: SecretPayload["kind"];
  // Mode remplacement (REV-297) : nom et type figés, valeur ressaisie en entier
  // (le cœur ne relit jamais l'ancienne) ; `createSecret` porte alors le PUT.
  editing?: SecretSummary;
  onCreated: (name: string) => void;
  onCancel: () => void;
  createSecret: (input: { name: string; payload: SecretPayload }) => Promise<{ name: string }>;
}) {
  const [name, setName] = useState(editing?.name ?? "");
  const bucketHelpId = useId();
  const baseUrlId = useId();
  const [baseUrlError, setBaseUrlError] = useState<string | null>(null);
  const tlsHelpId = useId();
  const [kind, setKind] = useState<SecretPayload["kind"]>(kindFilter ?? ALL_KINDS[0]);
  const [fields, setFields] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);

  function field(key: string) {
    return fields[key] ?? "";
  }
  function setFieldValue(key: string, value: string) {
    setFields((prev) => ({ ...prev, [key]: value }));
  }

  const baseUrl = () => field("baseUrl").trim() || undefined;
  const isRestKind =
    kind === "api_key" ||
    kind === "bearer_token" ||
    kind === "basic_auth" ||
    kind === "oauth2_client_credentials" ||
    kind === "oauth2_client";

  function buildPayload(): SecretPayload | null {
    switch (kind) {
      case "api_key":
        return {
          kind,
          location: field("location") === "query" ? "query" : "header",
          key: field("key"),
          value: field("value"),
          baseUrl: baseUrl(),
        };
      case "bearer_token":
        return { kind, token: field("token"), baseUrl: baseUrl() };
      case "basic_auth":
        return {
          kind,
          username: field("username"),
          password: field("password"),
          baseUrl: baseUrl(),
        };
      case "oauth2_client_credentials":
        return {
          kind,
          tokenUrl: field("tokenUrl"),
          clientId: field("clientId"),
          clientSecret: field("clientSecret"),
          baseUrl: baseUrl(),
        };
      case "oauth2_client": {
        const grantType =
          field("grantType") === "refresh_token" ? "refresh_token" : "client_credentials";
        return {
          kind,
          grantType,
          tokenUrl: field("tokenUrl"),
          clientId: field("clientId"),
          clientSecret: field("clientSecret"),
          refreshToken: grantType === "refresh_token" ? field("refreshToken") : undefined,
          scope: field("scope").trim() || undefined,
          baseUrl: baseUrl(),
        };
      }
      case "mongodb_uri":
        return { kind, uri: field("uri") };
      case "postgres_dsn":
      case "snowflake_dsn":
      case "bigquery_dsn":
      case "mssql_dsn":
      case "oracle_dsn":
      case "databricks_dsn":
        return { kind, dsn: field("dsn") };
      case "s3_credentials":
        return {
          kind,
          awsAccessKeyId: field("awsAccessKeyId"),
          awsSecretAccessKey: field("awsSecretAccessKey"),
          endpointUrl: field("endpointUrl") || undefined,
          bucketUrl: field("bucketUrl"),
        };
      case "azure_blob_credentials":
        return {
          kind,
          accountName: field("accountName"),
          accountKey: field("accountKey"),
          bucketUrl: field("bucketUrl"),
        };
      case "gcs_credentials": {
        const parsed = JSON.parse(field("serviceAccountInfo") || "{}") as Record<string, unknown>;
        return { kind, serviceAccountInfo: parsed, bucketUrl: field("bucketUrl") };
      }
      case "smtp":
        return {
          kind,
          host: field("host"),
          port: Number(field("port") || "0"),
          username: field("username"),
          password: field("password"),
          useTls: field("useTls") !== "false", // coché par défaut (« false » seulement si décoché)
          fromAddress: field("fromAddress"),
        };
      default:
        return null;
    }
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    // REV-294 : un secret REST sans baseUrl échouerait à l'exécution du pipeline.
    if (isRestKind && !baseUrl()) {
      setBaseUrlError(t("secretParamSelect.baseUrlRequired"));
      return;
    }
    setBaseUrlError(null);
    let payload: SecretPayload | null;
    try {
      payload = buildPayload();
    } catch {
      setError(t("secretParamSelect.serviceAccountInfoInvalid"));
      return;
    }
    if (!name || !payload) return;
    try {
      const created = await createSecret({ name, payload });
      onCreated(created.name);
    } catch (err) {
      // Le cœur motive ses refus (ex. 422 SMTP useTls=false vers un hôte distant) : on l'affiche.
      setError(
        err instanceof ApiError && err.detail
          ? err.detail
          : t(editing ? "secretParamSelect.updateFailed" : "secretParamSelect.createFailed"),
      );
    }
  }

  return (
    <form
      onSubmit={(e) => void submit(e)}
      className="flex flex-col gap-2 rounded border border-rule bg-sunken p-2 text-ink"
    >
      <label className="flex flex-col gap-1 text-xs">
        {t("secretParamSelect.nameLabel")}
        <input
          placeholder={t("secretParamSelect.namePlaceholder")}
          className="h-9 rounded border border-control bg-surface px-2 text-ink"
          value={name}
          disabled={editing !== undefined}
          onChange={(e) => setName(e.target.value)}
        />
      </label>
      {editing && <p className="text-xs text-ink-2">{t("secretParamSelect.editHint")}</p>}
      {!kindFilter && (
        <label className="flex flex-col gap-1 text-xs">
          {t("secretParamSelect.typeAria")}
          <NativeSelect
            className="h-9 rounded border border-control bg-surface px-2 text-ink w-auto"
            value={kind}
            onChange={(e) => setKind(e.target.value as SecretPayload["kind"])}
          >
            {ALL_KINDS.map((k) => (
              <option key={k} value={k}>
                {KIND_LABELS[k]}
              </option>
            ))}
          </NativeSelect>
        </label>
      )}
      {kind === "api_key" && (
        <>
          <label className="flex flex-col gap-1 text-xs">
            {t("secretParamSelect.locationLabel")}
            <NativeSelect
              className="h-9 rounded border border-control bg-surface px-2 text-ink w-auto"
              value={field("location") || "header"}
              onChange={(e) => setFieldValue("location", e.target.value)}
            >
              <option value="header">{t("secretParamSelect.locationHeaderOption")}</option>
              <option value="query">{t("secretParamSelect.locationQueryOption")}</option>
            </NativeSelect>
          </label>
          <label className="flex flex-col gap-1 text-xs">
            {t("secretParamSelect.keyLabel")}
            <input
              placeholder={t("secretParamSelect.keyPlaceholder")}
              className="h-9 rounded border border-control bg-surface px-2 text-ink"
              value={field("key")}
              onChange={(e) => setFieldValue("key", e.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1 text-xs">
            {t("secretParamSelect.valueLabel")}
            <input
              placeholder={t("secretParamSelect.valuePlaceholder")}
              type="password"
              className="h-9 rounded border border-control bg-surface px-2 text-ink"
              value={field("value")}
              onChange={(e) => setFieldValue("value", e.target.value)}
            />
          </label>
        </>
      )}
      {kind === "bearer_token" && (
        <label className="flex flex-col gap-1 text-xs">
          {t("secretParamSelect.tokenLabel")}
          <input
            placeholder={t("secretParamSelect.tokenPlaceholder")}
            type="password"
            className="h-9 rounded border border-control bg-surface px-2 text-ink"
            value={field("token")}
            onChange={(e) => setFieldValue("token", e.target.value)}
          />
        </label>
      )}
      {kind === "basic_auth" && (
        <>
          <label className="flex flex-col gap-1 text-xs">
            {t("secretParamSelect.usernameLabel")}
            <input
              placeholder={t("secretParamSelect.usernamePlaceholder")}
              className="h-9 rounded border border-control bg-surface px-2 text-ink"
              value={field("username")}
              onChange={(e) => setFieldValue("username", e.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1 text-xs">
            {t("secretParamSelect.passwordLabel")}
            <input
              placeholder={t("secretParamSelect.passwordPlaceholder")}
              type="password"
              className="h-9 rounded border border-control bg-surface px-2 text-ink"
              value={field("password")}
              onChange={(e) => setFieldValue("password", e.target.value)}
            />
          </label>
        </>
      )}
      {kind === "oauth2_client" && (
        <label className="flex flex-col gap-1 text-xs">
          {t("secretParamSelect.grantTypeLabel")}
          <NativeSelect
            className="h-9 rounded border border-control bg-surface px-2 text-ink w-auto"
            value={field("grantType") || "client_credentials"}
            onChange={(e) => setFieldValue("grantType", e.target.value)}
          >
            <option value="client_credentials">
              {t("secretParamSelect.grantClientCredentialsOption")}
            </option>
            <option value="refresh_token">{t("secretParamSelect.grantRefreshTokenOption")}</option>
          </NativeSelect>
        </label>
      )}
      {(kind === "oauth2_client_credentials" || kind === "oauth2_client") && (
        <>
          <label className="flex flex-col gap-1 text-xs">
            {t("secretParamSelect.tokenUrlLabel")}
            <input
              placeholder={t("secretParamSelect.tokenUrlPlaceholder")}
              className="h-9 rounded border border-control bg-surface px-2 text-ink"
              value={field("tokenUrl")}
              onChange={(e) => setFieldValue("tokenUrl", e.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1 text-xs">
            {t("secretParamSelect.clientIdLabel")}
            <input
              placeholder={t("secretParamSelect.clientIdPlaceholder")}
              className="h-9 rounded border border-control bg-surface px-2 text-ink"
              value={field("clientId")}
              onChange={(e) => setFieldValue("clientId", e.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1 text-xs">
            {t("secretParamSelect.clientSecretLabel")}
            <input
              placeholder={t("secretParamSelect.clientSecretPlaceholder")}
              type="password"
              className="h-9 rounded border border-control bg-surface px-2 text-ink"
              value={field("clientSecret")}
              onChange={(e) => setFieldValue("clientSecret", e.target.value)}
            />
          </label>
        </>
      )}
      {kind === "oauth2_client" && (
        <>
          {field("grantType") === "refresh_token" && (
            <label className="flex flex-col gap-1 text-xs">
              {t("secretParamSelect.refreshTokenLabel")}
              <input
                type="password"
                required
                className="h-9 rounded border border-control bg-surface px-2 text-ink"
                value={field("refreshToken")}
                onChange={(e) => setFieldValue("refreshToken", e.target.value)}
              />
            </label>
          )}
          <label className="flex flex-col gap-1 text-xs">
            {t("secretParamSelect.scopeLabel")}
            <input
              placeholder={t("secretParamSelect.scopePlaceholder")}
              className="h-9 rounded border border-control bg-surface px-2 text-ink"
              value={field("scope")}
              onChange={(e) => setFieldValue("scope", e.target.value)}
            />
          </label>
        </>
      )}
      {kind === "mongodb_uri" && (
        <label className="flex flex-col gap-1 text-xs">
          {t("secretParamSelect.mongodbUriLabel")}
          <input
            placeholder={t("secretParamSelect.mongodbUriPlaceholder")}
            type="password"
            className="h-9 rounded border border-control bg-surface px-2 text-ink"
            value={field("uri")}
            onChange={(e) => setFieldValue("uri", e.target.value)}
          />
        </label>
      )}
      {(kind === "postgres_dsn" ||
        kind === "snowflake_dsn" ||
        kind === "bigquery_dsn" ||
        kind === "mssql_dsn" ||
        kind === "oracle_dsn" ||
        kind === "databricks_dsn") && (
        <label className="flex flex-col gap-1 text-xs">
          {t("secretParamSelect.dsnLabel")}
          <input
            placeholder={t("secretParamSelect.dsnPlaceholder")}
            type="password"
            className="h-9 rounded border border-control bg-surface px-2 text-ink"
            value={field("dsn")}
            onChange={(e) => setFieldValue("dsn", e.target.value)}
          />
        </label>
      )}
      {kind === "s3_credentials" && (
        <>
          <label className="flex flex-col gap-1 text-xs">
            {t("secretParamSelect.awsAccessKeyIdLabel")}
            <input
              placeholder={t("secretParamSelect.awsAccessKeyIdPlaceholder")}
              className="h-9 rounded border border-control bg-surface px-2 text-ink"
              value={field("awsAccessKeyId")}
              onChange={(e) => setFieldValue("awsAccessKeyId", e.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1 text-xs">
            {t("secretParamSelect.awsSecretAccessKeyLabel")}
            <input
              placeholder={t("secretParamSelect.awsSecretAccessKeyPlaceholder")}
              type="password"
              className="h-9 rounded border border-control bg-surface px-2 text-ink"
              value={field("awsSecretAccessKey")}
              onChange={(e) => setFieldValue("awsSecretAccessKey", e.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1 text-xs">
            {t("secretParamSelect.endpointUrlLabel")}
            <input
              placeholder={t("secretParamSelect.endpointUrlPlaceholder")}
              className="h-9 rounded border border-control bg-surface px-2 text-ink"
              value={field("endpointUrl")}
              onChange={(e) => setFieldValue("endpointUrl", e.target.value)}
            />
          </label>
        </>
      )}
      {kind === "azure_blob_credentials" && (
        <>
          <label className="flex flex-col gap-1 text-xs">
            {t("secretParamSelect.accountNameLabel")}
            <input
              placeholder={t("secretParamSelect.accountNamePlaceholder")}
              className="h-9 rounded border border-control bg-surface px-2 text-ink"
              value={field("accountName")}
              onChange={(e) => setFieldValue("accountName", e.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1 text-xs">
            {t("secretParamSelect.accountKeyLabel")}
            <input
              placeholder={t("secretParamSelect.accountKeyPlaceholder")}
              type="password"
              className="h-9 rounded border border-control bg-surface px-2 text-ink"
              value={field("accountKey")}
              onChange={(e) => setFieldValue("accountKey", e.target.value)}
            />
          </label>
        </>
      )}
      {kind === "gcs_credentials" && (
        <label className="flex flex-col gap-1 text-xs">
          {t("secretParamSelect.serviceAccountInfoLabel")}
          <textarea
            placeholder={t("secretParamSelect.serviceAccountInfoPlaceholder")}
            className="h-24 rounded border border-control bg-surface px-2 py-1 text-ink"
            value={field("serviceAccountInfo")}
            onChange={(e) => setFieldValue("serviceAccountInfo", e.target.value)}
          />
        </label>
      )}
      {(kind === "s3_credentials" ||
        kind === "azure_blob_credentials" ||
        kind === "gcs_credentials") && (
        <div className="flex flex-col gap-1 text-xs">
          <label className="flex flex-col gap-1">
            {t("secretParamSelect.bucketUrlLabel")}
            <input
              placeholder={t(BUCKET_PLACEHOLDER_KEYS[kind])}
              required
              aria-describedby={bucketHelpId}
              className="h-9 rounded border border-control bg-surface px-2 text-ink"
              value={field("bucketUrl")}
              onChange={(e) => setFieldValue("bucketUrl", e.target.value)}
            />
          </label>
          <span id={bucketHelpId} className="text-ink-2">
            {t("secretParamSelect.bucketUrlHelp")}
          </span>
        </div>
      )}
      {isRestKind && (
        <Field
          label={t("secretParamSelect.baseUrlLabel")}
          htmlFor={baseUrlId}
          error={baseUrlError ?? undefined}
          hint={t("secretParamSelect.baseUrlHelp")}
        >
          <input
            id={baseUrlId}
            placeholder={t("secretParamSelect.baseUrlPlaceholder")}
            className="h-9 rounded border border-control bg-surface px-2 text-ink"
            value={field("baseUrl")}
            onChange={(e) => setFieldValue("baseUrl", e.target.value)}
          />
        </Field>
      )}
      {kind === "smtp" && (
        <>
          <label className="flex flex-col gap-1 text-xs">
            {t("secretParamSelect.hostLabel")}
            <input
              placeholder={t("secretParamSelect.hostPlaceholder")}
              className="h-9 rounded border border-control bg-surface px-2 text-ink"
              value={field("host")}
              onChange={(e) => setFieldValue("host", e.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1 text-xs">
            {t("secretParamSelect.portLabel")}
            <input
              placeholder={t("secretParamSelect.portPlaceholder")}
              type="number"
              className="h-9 rounded border border-control bg-surface px-2 text-ink"
              value={field("port")}
              onChange={(e) => setFieldValue("port", e.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1 text-xs">
            {t("secretParamSelect.usernameLabel")}
            <input
              placeholder={t("secretParamSelect.usernamePlaceholder")}
              className="h-9 rounded border border-control bg-surface px-2 text-ink"
              value={field("username")}
              onChange={(e) => setFieldValue("username", e.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1 text-xs">
            {t("secretParamSelect.passwordLabel")}
            <input
              placeholder={t("secretParamSelect.passwordPlaceholder")}
              type="password"
              className="h-9 rounded border border-control bg-surface px-2 text-ink"
              value={field("password")}
              onChange={(e) => setFieldValue("password", e.target.value)}
            />
          </label>
          <label className="flex items-center gap-2 text-xs">
            <input
              type="checkbox"
              checked={field("useTls") !== "false"}
              aria-describedby={tlsHelpId}
              onChange={(e) => setFieldValue("useTls", e.target.checked ? "true" : "false")}
            />
            {t("secretParamSelect.useTlsLabel")}
          </label>
          <span id={tlsHelpId} className="text-xs text-ink-2">
            {t("secretParamSelect.useTlsHelp")}
          </span>
          <label className="flex flex-col gap-1 text-xs">
            {t("secretParamSelect.fromAddressLabel")}
            <input
              placeholder={t("secretParamSelect.fromAddressPlaceholder")}
              className="h-9 rounded border border-control bg-surface px-2 text-ink"
              value={field("fromAddress")}
              onChange={(e) => setFieldValue("fromAddress", e.target.value)}
            />
          </label>
        </>
      )}
      {error && (
        <p role="alert" className="text-xs text-danger">
          {error}
        </p>
      )}
      <div className="flex justify-end gap-2">
        <Button type="button" variant="outline" size="sm" onClick={onCancel}>
          {t("secretParamSelect.cancelButton")}
        </Button>
        <Button type="submit" size="sm">
          {t(editing ? "secretParamSelect.saveButton" : "secretParamSelect.createButton")}
        </Button>
      </div>
    </form>
  );
}
