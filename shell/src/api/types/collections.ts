// SPDX-License-Identifier: Apache-2.0
// Collections : schéma, profils, relations, pièces jointes, saisies, administration, moissonnage.
import type { ItemPermissions } from "../../auth/permissions";
import type { components } from "../generated/core-schema";

// GEO-08 : dérivés du schéma généré (IndexRead : kind/status sont des Literal côté cœur).
export type CollectionIndex = components["schemas"]["IndexRead"];
export type QgisProjectImport = components["schemas"]["QgsImportResult"];
export type SldImport = components["schemas"]["SldImportResult"];

export type CollectionIndexKind = CollectionIndex["kind"];

export type CollectionFieldType =
  | "string"
  | "integer"
  | "number"
  | "boolean"
  | "date"
  | "datetime"
  | "enum"
  | "list"
  | "attachment"
  | "unsupported";

// ARC-13 : domaine d'attribut (liste de valeurs admises ou plage bornée incluse).
export type FieldDomain =
  | { type: "list"; values: (string | number)[]; labels?: Record<string, string> }
  | { type: "range"; min?: number; max?: number };

export type CollectionSubtypes = {
  field: string;
  items: {
    value: string | number;
    label: string;
    defaults?: Record<string, unknown>;
    domains?: Record<string, FieldDomain>;
  }[];
};

export type AttachmentKind = "image" | "audio" | "video" | "file";

export type CollectionSchemaField = {
  name: string;
  type: CollectionFieldType;
  required: boolean;
  maxLength?: number;
  values?: string[];
  itemType?: CollectionFieldType;
  label?: string;
  domain?: FieldDomain;
  // L8 : nature d'un champ média (`type: "attachment"`), pilote accept/capture du formulaire.
  kind?: AttachmentKind;
};

export type CollectionSchema = {
  collection: string;
  pk: string;
  geometry: { column: string; type: string | null; srid: number; required?: boolean } | null;
  fields: CollectionSchemaField[];
  subtypes?: CollectionSubtypes;
  offline?: false; // ADR 0038 option 5 : présent seulement si la collecte hors ligne est interdite.
};

// L8 : kit de collecte hors ligne (privé ou public ; le public n'a ni `collection` ni `pk`).
export type CollectRule = {
  id: string;
  kind: "constraint" | "calculation";
  field?: string;
  expression: string;
  message?: string;
};

export type CollectKit = {
  version: number;
  title: string;
  schema: Omit<CollectionSchema, "collection" | "pk"> & Partial<CollectionSchema>;
  rules: CollectRule[];
  geometryRequired: boolean;
  updatedAt: string | null;
  etag: string;
  collectionId?: string;
};

// REV-117 : profil exploratoire d'une collection (GET /collections/{id}/profile).
export type CollectionColumnProfile = components["schemas"]["ColumnProfile"];

export type CollectionProfile = {
  rowCount: number;
  sampled: boolean;
  truncatedColumns: boolean;
  columns: CollectionColumnProfile[];
  geometry?: {
    column: string;
    bbox?: number[] | null;
    types: { type: string; count: number }[];
  } | null;
  asOf?: string | null;
  pending: boolean;
};

export type FeatureSnapshot = {
  properties: Record<string, unknown>;
  geometry: unknown;
};

export type FeatureVersion = {
  id: number;
  fid: string;
  op: "create" | "update" | "delete" | "restore";
  at: string;
  actor: { id: string; username: string } | null;
  before: FeatureSnapshot | null;
  after: FeatureSnapshot | null;
};

export type CollectionRelation = {
  id: string;
  name: string;
  cardinality: "one_to_one" | "one_to_many" | "many_to_many";
  parentCollectionId: string;
  childCollectionId: string;
  onDelete: "restrict" | "cascade";
};

export type RelatedRecords = {
  relation: CollectionRelation;
  direction: "children" | "parents";
  collectionId: string;
  features: { id: string | number; properties: Record<string, unknown> }[];
  numberReturned: number;
  numberMatched: number | null;
};

export type AttachmentSummary = components["schemas"]["AttachmentRead"];

export type EmptyCollectionColumn = { name: string; sqlType: string };

export type CreateEmptyCollectionInput = {
  title: string;
  columns: EmptyCollectionColumn[];
  geometryType: string | null;
  srid: number | null;
};

export type FieldError = { field: string; code: string; message: string };

export type GeoJSONFeatureInput = {
  type: "Feature";
  properties: Record<string, unknown>;
  geometry: unknown | null;
};

export interface Submission {
  id: string;
  status: "pending" | "approved" | "rejected";
  properties: Record<string, unknown>;
  geometry: unknown;
  attachment: { filename: string; contentType: string; byteSize: number } | null;
  createdAt: string | null;
}

/** Saisie de l'appelant (« mes saisies », ARC-27). */
export interface MyEntry {
  fid: string;
  at: string;
  properties: Record<string, unknown>;
}

export interface XlsFormReportItem {
  code: "not_ported" | "approximated" | "renamed" | "ignored";
  message: string;
  row: number | null;
  name: string | null;
}

export interface XlsFormImportResult {
  collectionId: string;
  itemId: string;
  title: string;
  report: XlsFormReportItem[];
}

export interface SubmissionTokenInfo {
  id: string;
  name: string;
  prefix: string;
  expiresAt: string | null;
  maxSubmissions: number;
  submissionCount: number;
  revokedAt: string | null;
}

export type CollectionAdmin = {
  id: string;
  title: string;
  description: string;
  tableName: string;
  isPublic: boolean;
  editable: boolean;
  geometryType: string | null;
  srid: number | null;
  pkColumn: string;
  permissions: ItemPermissions;
  featureCount: number | null;
  owner: string | null;
  attachmentFields: { key: string; label: string }[];
  sensitiveFields: string[];
  license: string;
  licenseUri: string;
  producer: string;
  contact: string;
  updateFrequency: string;
  lineage: string;
  language: string;
  version: string;
  temporalStart: string | null;
  temporalEnd: string | null;
  keywords?: string[];
  inspireTheme?: string;
};

export type CandidateTable =
  | {
      tableName: string;
      registrable: true;
      geometryType: string | null;
      srid: number | null;
      columnCount: number;
    }
  | { tableName: string; registrable: false; reason: string };

export type CollectionCreateInput = {
  tableName: string;
  title?: string;
  description?: string;
  isPublic?: boolean;
};

export type CollectionPatchInput = {
  title?: string;
  description?: string;
  isPublic?: boolean;
  editable?: boolean;
  attachmentFields?: { key: string; label: string }[];
  sensitiveFields?: string[];
  license?: string;
  licenseUri?: string;
  producer?: string;
  contact?: string;
  updateFrequency?: string;
  lineage?: string;
  language?: string;
  version?: string;
  temporalStart?: string | null;
  temporalEnd?: string | null;
  keywords?: string[];
  inspireTheme?: string;
};

export type HarvestSourceType =
  "stac" | "arcgis" | "wms" | "wfs" | "wmts" | "csw" | "ogc-records" | "ckan" | "udata";

export type HarvestSourceMode = "reference" | "copy";

export type HarvestSourceStatus = "running" | "ok" | "error" | null;

export type HarvestSource = {
  id: string;
  type: HarvestSourceType;
  url: string;
  mode: HarvestSourceMode;
  enabled: boolean;
  intervalMinutes: number | null;
  lastRunAt: string | null;
  lastStatus: HarvestSourceStatus;
  lastError: string | null;
  recordCount?: number;
  staleCount?: number;
};

export type HarvestSourceCreateInput = {
  type: HarvestSourceType;
  url: string;
  mode: HarvestSourceMode;
  enabled: boolean;
  intervalMinutes?: number;
};

export type HarvestSourcePatchInput = {
  url?: string;
  mode?: HarvestSourceMode;
  enabled?: boolean;
  intervalMinutes?: number | null;
};

export type HarvestSourceRecord = {
  id: string;
  externalId: string;
  itemId: string | null;
  collectionId: string | null;
  state: "ok" | "stale";
  harvestedAt: string | null;
  externalUrl: string | null;
};

export type HarvestSourceRecordsPage = {
  total: number;
  staleCount: number;
  records: HarvestSourceRecord[];
};
