// SPDX-License-Identifier: Apache-2.0
// Automatisation : pipelines, alertes, rapports planifiés, exports.
import type { components } from "../generated/core-schema";

export type PipelineNodeKind = "reader" | "transform" | "writer";

export type PipelineNode = {
  id: string;
  kind: PipelineNodeKind;
  op: string;
  x: number;
  y: number;
  params: Record<string, unknown>;
  title?: string | null;
};

// Wire-format alias "from" comes straight from the core's PipelineEdge
// (Pydantic Field(alias="from") — "from" is a reserved word in Python but a
// perfectly valid object-literal key in TS/JS, so no remapping is needed on
// either side of the wire (core/app/configs/schemas.py::PipelineEdge).
export type PipelineEdge = components["schemas"]["PipelineEdge"];

export type PipelineRefreshPolicy = {
  enabled: boolean;
  cron: string;
  // AUD-084 : fuseau IANA dans lequel le cron est évalué (défaut serveur : UTC).
  timezone?: string;
};

export type PipelineCanvasNote = components["schemas"]["PipelineCanvasNote"];

export type PipelinePayload = {
  nodes: PipelineNode[];
  edges: PipelineEdge[];
  refreshPolicy?: PipelineRefreshPolicy | null;
  notes?: PipelineCanvasNote[];
  parameters?: PipelineParameter[];
  retry?: PipelineRetryPolicy | null;
  baseVersion?: number; // version serveur lue (REV-271), jamais persistée
};

export type AlertCondition = components["schemas"]["AlertCondition"];
// K05 : fenêtre glissante sur un champ date/heure du dataset.
export type AlertWindow = components["schemas"]["AlertWindow"];

export type AlertChannel =
  | { kind: "webhook"; url: string; signingSecretName?: string }
  | { kind: "email"; to: string; smtpSecretName: string };

export interface AlertRulePayload {
  datasetItemId: string;
  // Untyped query bag, same convention as DataSource.query (line ~222) — every
  // widget/query-shaped field in this codebase is a Record<string, unknown>
  // read/written dynamically, not a named structured interface.
  query: Record<string, unknown>;
  condition: AlertCondition;
  refreshPolicy: PipelineRefreshPolicy; // reused verbatim, same shape as pipeline scheduling
  channels: AlertChannel[];
  messageTemplate: string;
  window?: AlertWindow | null;
  silencedUntil?: string | null; // K05 : ISO 8601 avec fuseau ; aucune notification avant
  baseVersion?: number; // version serveur lue (REV-271), jamais persistée
}

export type AlertRuleSummary = components["schemas"]["AlertRuleSummary"];

export interface AlertEvaluation {
  id: string;
  value: number | null;
  state: "pending" | "ok" | "firing" | "error";
  transitioned: boolean;
  error: string | null;
  // P20.01 : livraison de la notification (null = aucune tentative)
  notifyStatus?: "delivered" | "failed" | "silenced" | null;
  notifyError?: string | null;
  conditionMet?: boolean | null; // K05
  acknowledgedBy?: string | null; // K05 : accusé de réception de l'épisode
  acknowledgedAt?: string | null;
  createdAt: string;
}

// K04 : feuille d'un rapport rendu, prioritaire sur la printLayout de l'app visée.
export interface ReportPageLayout {
  pageSize: "a4" | "a3";
  orientation: "portrait" | "landscape";
}

export interface ReportSchedulePayload {
  // pdf/png : rendu de la vue (bookmark) ; xlsx (K04) : export sec de la collection.
  format?: "pdf" | "png" | "xlsx";
  bookmarkItemId?: string | null;
  collectionId?: string | null;
  layout?: ReportPageLayout | null;
  refreshPolicy: PipelineRefreshPolicy; // réutilisé tel quel, même forme que la planification pipeline/alerte
  channels: AlertChannel[]; // réutilisé tel quel depuis AlertRule (SP-16b)
  baseVersion?: number; // version serveur lue (REV-271), jamais persistée
}

export interface ReportRunStatus {
  id: string;
  // statut de l'export derrière le run (ExportStatus du cœur), « unknown » s'il a disparu.
  status: ExportJobStatus | "unknown";
  resultUrl: string | null;
  error: string | null;
  notifiedAt: string | null;
  createdAt: string;
}

// Minimal typed subset of JSON Schema actually consumed by
// PipelineNodeInspector (builder/pipeline/PipelineNodeInspector.tsx) — not a
// general JSON Schema type, deliberately narrow to what
// core/app/pipelines/ops/schemas.py's model_json_schema() output is used for.
export type PipelineOpParamProperty = {
  type?: "string" | "number" | "integer" | "boolean" | "array" | "object";
  format?: string;
  enum?: string[];
  default?: unknown;
  items?: { type?: string };
  // dict[str, X] : `true` = valeurs libres ; {type} / {anyOf} = valeurs typées (REV-325).
  additionalProperties?: boolean | { type?: string; anyOf?: { type?: string }[] };
  description?: string;
};

export type PipelineOpEntry = {
  kind: PipelineNodeKind;
  paramsSchema: {
    properties: Record<string, PipelineOpParamProperty>;
    required?: string[];
    description?: string;
  };
  acceptsSecondaryInput?: boolean;
  /** Lot 9 : op jamais rejouée sur service réel (présente seulement flag allumé). */
  experimental?: boolean;
  /** v0.6 : op de la palette « Essentiels ». */
  essential?: boolean;
  /** DATA-15 : bornes d'exécution de l'op (clés : maxRows, timeoutSeconds, …). */
  limits?: Record<string, number>;
};

export type PipelineOpsCatalog = Record<string, PipelineOpEntry>;

export type ExportFormat = "png" | "pdf" | "svg";

export type ExportJobStatus =
  "pending" | "running" | "done" | "error" | "cancelled" | "cancel_requested";

export type ExportJob = {
  id: string;
  status: ExportJobStatus;
  resultUrl: string | null;
  error: string | null;
};

export type AppExportMode = "static" | "connected" | "standalone";

export type AppExportJobStatus = components["schemas"]["AppExportJobStatus"];

export type PipelineRunStatus =
  | "queued"
  | "running"
  | "succeeded"
  | "succeeded_with_rejects"
  | "failed"
  | "cancel_requested"
  | "cancelled"
  | "retrying";

// F1/F2 : `writer.collection` détaille son écriture, ses rejets (quarantaine
// `<cible>__rejected`) et un rapport qualité de l'entrée ; les autres ops n'ont que rowCount.
export type PipelineNodeQuality = {
  rowCount: number;
  columns: { name: string; nonNull: number; nulls: number; nullRate: number }[];
};

export type PipelineNodeStat = {
  nodeId: string;
  op: string;
  rowCount: number | null;
  inserted?: number;
  updated?: number;
  deleted?: number;
  unchanged?: number;
  rejected?: number;
  rejectedCollectionId?: string | null;
  rejectsByRule?: Record<string, number>;
  quality?: PipelineNodeQuality;
  // DATA-03 : fraîcheur du lac lu par un nœud lecteur (null = pas encore alimenté) ;
  // joinLakeAsOf = seconde entrée d'une op binaire lue au lac ; lakeLagBytes = exploitants.
  lakeAsOf?: string | null;
  joinLakeAsOf?: string | null;
  lakeLagBytes?: number | null;
};

export type PipelineRun = {
  id: string;
  status: PipelineRunStatus;
  startedAt: string | null;
  finishedAt: string | null;
  error: string | null;
  nodeStats: Record<string, PipelineNodeStat>;
  // ARC-K2 (F3/F5) : paramètres du run, tentative en cours, prochaine reprise
  // automatique, run racine repris, points de reprise disponibles (« Reprendre »).
  params?: Record<string, unknown> | null;
  attempt?: number;
  nextRetryAt?: string | null;
  resumeOf?: string | null;
  resumable?: boolean;
  // AUD-087 : nœud fautif d'un run en échec, quand il est connu.
  failedNodeId?: string | null;
};

export type PipelineParameter = {
  name: string;
  type: "string" | "number" | "integer" | "boolean" | "date";
  default?: unknown;
  required?: boolean;
};

export type PipelineRetryPolicy = {
  max: number;
  backoff?: "fixed" | "exponential";
  delaySeconds?: number;
};

// Jeton de déclenchement webhook (GAP-24, SP-53) : jamais le jeton en clair
// hors de la réponse de création (createPipelineWebhookToken) — la liste
// (listPipelineWebhookTokens) ne porte que id/createdAt/lastUsedAt.
export type PipelineWebhookToken = {
  id: string;
  createdAt: string;
  lastUsedAt: string | null;
};
