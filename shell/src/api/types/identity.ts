// SPDX-License-Identifier: Apache-2.0
// Identité et administration : profil, rôles, groupes, partage, clés d'API, usage, instance, secrets, extensions.
import type { components } from "../generated/core-schema";

export type RoleSummary = components["schemas"]["RoleSummary"];

export type Me = {
  id: string;
  tenantId: string;
  tenantSlug: string;
  username: string;
  email: string | null;
  firstName: string;
  lastName: string;
  role: RoleSummary;
  privileges: string[];
  version: string;
  // GAP-65 (1/3) : GET /me sert ce profil de capacités depuis longtemps
  // (MeResponse, core/app/auth/routes.py) — doublon délibéré de GET
  // /instance (InstanceInfo, même forme exacte), gardé identique par un
  // test dédié côté cœur. getInstanceInfo()/useInstanceInfo() ne sont pas
  // retirés, cette lecture s'ajoute sans migrer leurs consommateurs.
  capabilities: InstanceInfo;
  // SEC-22 : hôte du fournisseur LLM effectif du copilote (null = aucun fournisseur réel).
  copilotProviderHost?: string | null;
};

export type Role = components["schemas"]["RoleRead"];

export type UserSummary = {
  id: string;
  username: string;
  roleSlug: string;
  email?: string | null;
  firstName?: string;
  lastName?: string;
  createdAt?: string;
  /** Horodatage ISO de l'anonymisation ; absent/null = compte actif. */
  erasedAt?: string | null;
  /** SEC-05 : horodatage ISO de la désactivation ; absent/null = compte actif. */
  disabledAt?: string | null;
};

export type PurgeReceipt = {
  id: string;
  tenantSlug: string;
  requestedByUserId: string;
  requestedAt: string;
  completedAt?: string | null;
  counts: Record<string, number>;
  status?: "pending" | "running" | "done" | "failed";
  error?: string | null;
};

export type ApiKeySummary = {
  id: string;
  name: string;
  prefix: string;
  createdAt: string;
  expiresAt: string;
  revokedAt: string | null;
  lastUsedAt: string | null;
  /** AUD-091 : null = privilèges du créateur. */
  scopes?: string[] | null;
  readOnly?: boolean;
};

/** Seule réponse qui porte le secret (`token`), affiché une seule fois. */
export type ApiKeyCreated = ApiKeySummary & { token: string };

export type LlmUsageDay = {
  day: string;
  calls: number;
  promptTokens: number;
  completionTokens: number;
};

export type LlmUsageSummary = {
  dailyLimit: number | null;
  usedToday: number;
  days: LlmUsageDay[];
};

/** AUD-149 : la clé d'API n'est jamais renvoyée (`hasApiKey`). */
export type LlmSettings = components["schemas"]["LlmSettingsRead"];

/** `apiKey` absent = conserver la clé existante. */
export type LlmSettingsWrite = components["schemas"]["LlmSettingsWrite"];
/** Marque blanche du tenant (refonte UI T13/T14). */
export type TenantBrand = components["schemas"]["TenantBrand"];

export type UsageTask = components["schemas"]["UsageTaskRead"];

export type UsageActorStat = components["schemas"]["UsageActorStatRead"];

export type UsageResourceStat = components["schemas"]["UsageResourceStatRead"];

export type UsageSummary = components["schemas"]["UsageSummaryRead"];

export type QuotaUsage = {
  itemCount: number;
  collectionCount: number;
  userCount: number;
  storageBytes: number;
  maxItems: number | null;
  maxCollections: number | null;
  maxStorageBytes: number | null;
  maxUsers: number | null;
  maxActiveRuns: number | null;
  // Z06 : budgets de débit par minute (configuration, jamais de compteur).
  rateLimits?: {
    windowSeconds: number;
    backend: string;
    tenantMultiplier: number;
    groups: { group: string; perCaller: number; perTenant: number | null }[];
  };
};

export type PrivilegeCatalogEntry = components["schemas"]["PrivilegeCatalogEntry"];

export type RoleCreateInput = components["schemas"]["RoleCreate"];

export type RolePatchInput = {
  name?: string;
  privileges?: string[];
};

export type InstanceInfo = components["schemas"]["MeCapabilities"];

export type ProbeStatus = { ok: boolean; error?: string };

export type InstanceStatus = {
  checkedAt: string;
  minioConsolePublished: boolean;
  postgres: ProbeStatus;
  s3: ProbeStatus;
  cdc: ProbeStatus & { slotActive?: boolean; configured?: boolean };
  jobs: ProbeStatus & {
    queues?: { queue: string; status: string; count: number }[];
    stalled?: number;
  };
};

// t02-013 : `GET /health` (non authentifié) expose la file de jobs ; un worker
// arrêté se lit à `oldestTodoAgeSeconds` qui grandit.
export type JobsBacklog = {
  todo: number;
  oldestTodoAgeSeconds: number | null;
  // REV-317 : ventilation par file (cœur récent) ; absente sur un cœur ancien.
  queues?: Record<string, { todo: number; oldestTodoAgeSeconds: number | null }>;
};

export type AdminToolName = "titiler" | "grafana";

// canManage : l'appelant est créateur du groupe ou administrateur des
// utilisateurs (membres, renommage, suppression) — calculé par le cœur (j13-006).
export type Group = { id: string; title: string; createdBy?: string; canManage?: boolean };

// ARC-24 (ADR 0022) : mapping administré valeur de claim IdP -> groupe du cœur.
export type GroupClaimMapping = components["schemas"]["ClaimMappingRead"];

export type GroupMember = components["schemas"]["GroupMemberRead"];

export type DirectoryUser = { id: string; username: string; email: string | null };

export type ShareLinkInfo = {
  id: string;
  expiresAt: string;
  revoked: boolean;
  createdAt?: string;
  createdBy?: string;
  // SEC-17 : sites autorisés à encadrer /embed/:token ([] ou absent = partout) ; auteur seulement.
  allowedOrigins?: string[];
};

export type ShareRole = "viewer" | "editor" | "manager";

export type GeoLimitTarget = "role" | "group";

export type GeoLimit = components["schemas"]["GeoLimitRead"];

export type Sharing = {
  public: boolean;
  groups: { groupId: string; role: ShareRole; name?: string | null; expiresAt?: string | null }[];
};

export type SecretSummary = components["schemas"]["ConnectorSecretOut"];

export type OutboundWebhook = components["schemas"]["WebhookRead"];
export type WebhookDelivery = components["schemas"]["DeliveryRead"];
export type WebhookDeliveryStatus = "pending" | "delivered" | "failed" | "forbidden";

export type SecretPayload =
  // REV-294 : les 4 kinds REST portent `baseUrl` (le secret n'est envoyé qu'à cette URL).
  | { kind: "api_key"; location: "header" | "query"; key: string; value: string; baseUrl?: string }
  | { kind: "bearer_token"; token: string; baseUrl?: string }
  | { kind: "basic_auth"; username: string; password: string; baseUrl?: string }
  | {
      kind: "oauth2_client_credentials";
      tokenUrl: string;
      clientId: string;
      clientSecret: string;
      baseUrl?: string;
    }
  | { kind: "postgres_dsn"; dsn: string }
  | {
      kind: "smtp";
      host: string;
      port: number;
      username: string;
      password: string;
      useTls: boolean;
      fromAddress: string;
    }
  | { kind: "snowflake_dsn"; dsn: string }
  | { kind: "bigquery_dsn"; dsn: string }
  | { kind: "mssql_dsn"; dsn: string }
  | { kind: "oracle_dsn"; dsn: string }
  | { kind: "databricks_dsn"; dsn: string }
  | {
      kind: "s3_credentials";
      awsAccessKeyId: string;
      awsSecretAccessKey: string;
      endpointUrl?: string;
      bucketUrl: string;
    }
  | { kind: "azure_blob_credentials"; accountName: string; accountKey: string; bucketUrl: string }
  | { kind: "gcs_credentials"; serviceAccountInfo: Record<string, unknown>; bucketUrl: string }
  | { kind: "mongodb_uri"; uri: string };

// Écho documenté de WcWidgetManifest (shell/src/builder/wc/manifest.ts) — même
// forme, dupliquée ici plutôt qu'importée : api/ ne dépend jamais de builder/.
// Si WcWidgetManifest change de forme, répercuter le changement ici aussi.
export type ExtensionManifest = {
  type: string;
  tag: string;
  label: string;
  props: Array<{
    name: string;
    type: "string" | "number" | "boolean" | "dataSource";
    label: string;
    default: unknown;
  }>;
  events?: string[];
  actions?: string[];
  defaultSize: { w: number; h: number };
  permissions?: { collections: string[] | "all" };
  moduleUrl: string;
  /** L10 (AUD-110) : version du contrat DOM du SDK (v1 = préversion, D5). */
  sdkVersion?: number;
  /** L10 (AUD-109) : SRI du module (sha384-…), vérifié par le navigateur avant exécution. */
  integrity?: string | null;
  /** Origines https déclarées ajoutées à la CSP (connect-src / img-src). */
  connectHosts?: string[];
  imgHosts?: string[];
  /** D6 : mode d'exécution effectif (sandbox par défaut ; trusted = origine autorisée par l'opérateur). */
  isolation?: "sandbox" | "trusted";
  /** P08 : capacités du contrat DOM v2 (`sdkVersion: 2` seulement). */
  capabilities?: components["schemas"]["ExtensionCapabilities"] | null;
};

/** Manifeste complet accepté par `POST /extensions` (validé côté cœur, `ExtensionCreate`). */
export type ExtensionCreateInput = {
  id: string;
  tag: string;
  label: string;
  moduleUrl: string;
  defaultSize: { w: number; h: number };
  props?: ExtensionManifest["props"];
  events?: string[] | null;
  actions?: string[] | null;
  permissions?: { collections: string[] | "all" };
  sdkVersion?: number;
  integrity: string;
  connectHosts?: string[];
  imgHosts?: string[];
  /** D6 : mode d'exécution effectif (sandbox par défaut ; trusted = origine autorisée par l'opérateur). */
  isolation?: "sandbox" | "trusted";
  /** P08 : capacités du contrat DOM v2 (`sdkVersion: 2` seulement). */
  capabilities?: components["schemas"]["ExtensionCapabilities"] | null;
};

/** `PATCH /extensions/{id}` : tout champ du manifeste sauf l'identifiant. */
// `composable` : liste blanche `compose_ui` du tenant (ADR 0043 § 2), modifiable seulement.
export type ExtensionPatchInput = Partial<Omit<ExtensionCreateInput, "id">> & {
  composable?: boolean;
};

export type AdminExtension = ExtensionManifest & { enabled: boolean; composable: boolean };
