// SPDX-License-Identifier: Apache-2.0
/**
 * SHELL-09 — parité de compilation des DTO d'ItemClient avec l'OpenAPI du cœur.
 * Received<Shell, Core> : la réponse du cœur est lisible par le type manuscrit du shell.
 * Sent<Shell, Core> : le corps envoyé par le shell est accepté par le cœur.
 * Un type absent d'ici est classé dans scripts/dto-parity.json (garde : check-dto-parity.mjs).
 */
import type { components } from "./generated/core-schema";
import type {
  AlertCondition,
  AlertRuleSummary,
  ApiKeyCreated,
  ApiKeySummary,
  BaseMap,
  BookmarkCrossFilterEntry,
  DatasetMetric,
  EmptyCollectionColumn,
  FrequencyCatalogEntry,
  GeocodeResult,
  GeoLimit,
  GroupClaimMapping,
  GroupMember,
  Impact,
  ImpactDependent,
  ItemFacets,
  KeywordFacet,
  LanguageCatalogEntry,
  LayerFilterClause,
  LicenseCatalogEntry,
  Lineage,
  LineageNode,
  LlmSettings,
  LlmSettingsWrite,
  MapIconOut,
  MetadataCatalog,
  OwnerFacet,
  PipelineCanvasNote,
  PipelineEdge,
  PipelineParameter,
  PipelineRefreshPolicy,
  PipelineRetryPolicy,
  PrivilegeCatalogEntry,
  Role,
  RoleCreateInput,
  RolePatchInput,
  SavedSqlQuery,
  ShareLinkInfo,
  Sharing,
  StatusFacet,
  UpdatePatch,
  UsageActorStat,
  UsageResourceStat,
  UsageSummary,
  UsageTask,
} from "./types";

type G = components["schemas"];
type Received<_Shell, _Core extends _Shell> = true;
type Sent<_Shell extends _Core, _Core> = true;

export type _ItemFacets = Received<ItemFacets, G["ItemFacets"]>;
export type _OwnerFacet = Received<OwnerFacet, G["OwnerFacet"]>;
export type _KeywordFacet = Received<KeywordFacet, G["KeywordFacet"]>;
export type _StatusFacet = Received<StatusFacet, G["StatusFacet"]>;
export type _UpdatePatch = Sent<UpdatePatch, G["ItemUpdatePatch"]>;
export type _GroupMember = Received<GroupMember, G["GroupMemberRead"]>;
export type _GroupClaimMapping = Received<GroupClaimMapping, G["ClaimMappingRead"]>;
export type _Sharing = Received<Sharing, G["Sharing"]>;
export type _ShareLinkInfo = Received<ShareLinkInfo, G["ShareLinkListItem"]>;
export type _GeoLimit = Received<GeoLimit, G["GeoLimitRead"]>;
export type _ApiKeySummary = Received<ApiKeySummary, G["ApiKeyRead"]>;
export type _ApiKeyCreated = Received<ApiKeyCreated, G["ApiKeyCreated"]>;
export type _Role = Received<Role, G["RoleRead"]>;
export type _RoleCreateInput = Sent<RoleCreateInput, G["RoleCreate"]>;
export type _RolePatchInput = Sent<RolePatchInput, G["RolePatch"]>;
export type _PrivilegeCatalogEntry = Received<PrivilegeCatalogEntry, G["PrivilegeCatalogEntry"]>;
export type _UsageSummary = Received<UsageSummary, G["UsageSummaryRead"]>;
export type _UsageTask = Received<UsageTask, G["UsageTaskRead"]>;
export type _UsageActorStat = Received<UsageActorStat, G["UsageActorStatRead"]>;
export type _UsageResourceStat = Received<UsageResourceStat, G["UsageResourceStatRead"]>;
export type _LlmSettings = Received<LlmSettings, G["LlmSettingsRead"]>;
export type _LlmSettingsWrite = Sent<LlmSettingsWrite, G["LlmSettingsWrite"]>;
export type _SavedSqlQuery = Received<SavedSqlQuery, G["SavedQueryRead"]>;
export type _MetadataCatalog = Received<MetadataCatalog, G["MetadataCatalog"]>;
export type _LicenseCatalogEntry = Received<LicenseCatalogEntry, G["LicenseCatalogEntry"]>;
export type _FrequencyCatalogEntry = Received<FrequencyCatalogEntry, G["FrequencyCatalogEntry"]>;
export type _LanguageCatalogEntry = Received<LanguageCatalogEntry, G["LanguageCatalogEntry"]>;
export type _Impact = Received<Impact, G["ImpactRead"]>;
export type _ImpactDependent = Received<ImpactDependent, G["DependentRead"]>;
export type _Lineage = Received<Lineage, G["LineageRead"]>;
export type _LineageNode = Received<LineageNode, G["LineageNodeRead"]>;
export type _GeocodeResult = Received<GeocodeResult, G["GeocodeResult"]>;
// Noms identiques au schéma du cœur (configs d'alerte, de pipeline, de carte).
export type _AlertCondition = Received<AlertCondition, G["AlertCondition"]>;
export type _AlertRuleSummary = Received<AlertRuleSummary, G["AlertRuleSummary"]>;
export type _BaseMap = Received<BaseMap, G["BaseMap"]>;
export type _BookmarkCrossFilterEntry = Received<
  BookmarkCrossFilterEntry,
  G["BookmarkCrossFilterEntry"]
>;
export type _DatasetMetric = Received<DatasetMetric, G["DatasetMetric"]>;
export type _EmptyCollectionColumn = Received<EmptyCollectionColumn, G["EmptyCollectionColumn"]>;
export type _LayerFilterClause = Received<LayerFilterClause, G["LayerFilterClause"]>;
export type _MapIconOut = Received<MapIconOut, G["MapIconOut"]>;
export type _PipelineCanvasNote = Received<PipelineCanvasNote, G["PipelineCanvasNote"]>;
export type _PipelineEdge = Received<PipelineEdge, G["PipelineEdge"]>;
export type _PipelineParameter = Received<PipelineParameter, G["PipelineParameter"]>;
export type _PipelineRefreshPolicy = Received<PipelineRefreshPolicy, G["PipelineRefreshPolicy"]>;
export type _PipelineRetryPolicy = Received<PipelineRetryPolicy, G["PipelineRetryPolicy"]>;
