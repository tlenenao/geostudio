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
  AppExportJobStatus,
  CopilotMessage,
  AlertRuleSummary,
  ApiKeyCreated,
  ApiKeySummary,
  BaseMap,
  BookmarkCrossFilterEntry,
  DatasetMetric,
  DependencyAudience,
  DependencyFix,
  DependencyFixResult,
  DependencyIssue,
  DependencyReport,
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
  ActionMessage,
  AppLayout,
  AtlasConfig,
  AttachmentSummary,
  BookmarkPayload,
  ClusterConfig,
  CollectionColumnProfile,
  CollectionProfile,
  CollectionRelation,
  DatasetColumnMeta,
  HarvestSourceCreateInput,
  HarvestSourcePatchInput,
  MapTerrainConfig,
  MapTimePlayerConfig,
  MapViewport,
  Page,
  PipelineNode,
  PopupConfig,
  PopupField,
  SecretSummary,
  TenantBasemapOut,
  WidgetItem,
} from "./types";
import type {
  AnalysisRequest,
  CollectionCreateInput,
  CollectionPatchInput,
  CreateEmptyCollectionInput,
  ExtensionCreateInput,
  ExtensionPatchInput,
} from "./types";

type G = components["schemas"];
type Received<_Shell, _Core extends _Shell> = true;
// REV-449 : le cœur refuse tout champ inconnu (extra="forbid") ; une clé du type envoyé absente
// du schéma du cœur ferait un 422 à l'exécution, elle échoue donc ici à la compilation.
type Sent<
  _Shell extends _Core & { [K in Exclude<keyof _Shell, keyof _Core>]?: never },
  _Core,
> = true;

export type _ItemFacets = Received<ItemFacets, G["ItemFacets"]>;
export type _OwnerFacet = Received<OwnerFacet, G["OwnerFacet"]>;
export type _KeywordFacet = Received<KeywordFacet, G["KeywordFacet"]>;
export type _StatusFacet = Received<StatusFacet, G["StatusFacet"]>;
// baseUpdatedAt part en en-tête If-Match (items.ts), jamais dans le corps.
export type _UpdatePatch = Sent<Omit<UpdatePatch, "baseUpdatedAt">, G["ItemUpdatePatch"]>;
export type _GroupMember = Received<GroupMember, G["GroupMemberRead"]>;
export type _GroupClaimMapping = Received<GroupClaimMapping, G["ClaimMappingRead"]>;
export type _Sharing = Received<Sharing, G["Sharing"]>;
export type _SharingSent = Sent<Sharing, G["Sharing"]>; // relu puis renvoyé tel quel (PUT)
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
// DEPS (v0.6-M) : core/app/lineage/routes.py
export type _DependencyAudience = Received<DependencyAudience, G["AudienceRead"]>;
export type _DependencyFix = Received<DependencyFix, G["FixRead"]>;
export type _DependencyIssue = Received<DependencyIssue, G["IssueRead"]>;
export type _DependencyReport = Received<DependencyReport, G["DependencyReportRead"]>;
export type _DependencyFixResult = Received<DependencyFixResult, G["FixResultRead"]>;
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
// Lot 2 (données, automatisation, documents de config)
export type _CollectionProfile = Received<CollectionProfile, G["CollectionProfileResponse"]>;
export type _CollectionColumnProfile = Received<CollectionColumnProfile, G["ColumnProfile"]>;
export type _CollectionRelation = Received<CollectionRelation, G["RelationOut"]>;
export type _AttachmentSummary = Received<AttachmentSummary, G["AttachmentRead"]>;
export type _TenantBasemapOut = Received<TenantBasemapOut, G["BasemapOut"]>;
export type _SecretSummary = Received<SecretSummary, G["ConnectorSecretOut"]>;
export type _HarvestSourceCreateInput = Sent<HarvestSourceCreateInput, G["HarvestSourceCreate"]>;
export type _HarvestSourcePatchInput = Sent<HarvestSourcePatchInput, G["HarvestSourcePatch"]>;
export type _PipelineNode = Sent<PipelineNode, G["PipelineNode"]>;
export type _BookmarkPayload = Sent<BookmarkPayload, G["BookmarkPayload"]>;
export type _DatasetColumnMeta = Sent<DatasetColumnMeta, G["DatasetColumnMeta"]>;
export type _PopupConfig = Sent<PopupConfig, G["PopupConfig"]>;
export type _PopupField = Sent<PopupField, G["PopupField"]>;
export type _ClusterConfig = Sent<ClusterConfig, G["ClusterConfig"]>;
export type _AtlasConfig = Sent<AtlasConfig, G["AtlasConfig"]>;
export type _MapTerrainConfig = Sent<MapTerrainConfig, G["MapTerrain"]>;
export type _MapTimePlayerConfig = Sent<MapTimePlayerConfig, G["MapTimePlayer"]>;
export type _MapViewport = Sent<MapViewport, G["MapView"]>;
export type _Page = Sent<Page, G["Page"]>;
export type _AppLayout = Sent<AppLayout, G["Layout"]>;
export type _WidgetItem = Sent<WidgetItem, G["LayoutItem"]>;
export type _ActionMessage = Sent<ActionMessage, G["Message"]>;
export type _AlertConditionSent = Sent<AlertCondition, G["AlertCondition"]>;
export type _PipelineEdgeSent = Sent<PipelineEdge, G["PipelineEdge"]>;
export type _PipelineCanvasNoteSent = Sent<PipelineCanvasNote, G["PipelineCanvasNote"]>;
export type _BookmarkCrossFilterEntrySent = Sent<
  BookmarkCrossFilterEntry,
  G["BookmarkCrossFilterEntry"]
>;
export type _DatasetMetricSent = Sent<DatasetMetric, G["DatasetMetric"]>;
export type _LayerFilterClauseSent = Sent<LayerFilterClause, G["LayerFilterClause"]>;
export type _BaseMapSent = Sent<BaseMap, G["BaseMap"]>;
export type _AppExportJobStatus = Received<AppExportJobStatus, G["AppExportJobStatus"]>;
export type _CopilotMessageSent = Sent<CopilotMessage, G["CopilotMessage"]>;
// REV-449 : corps de requête soumis à extra="forbid", dont le schéma publié (défauts requis) n'est
// pas encore aligné (dto-parity.json « pending ») : seules les clés de premier niveau sont gardées (valeurs non comparées).
type SentKeys<_Shell extends { [K in Exclude<keyof _Shell, keyof _Core>]?: never }, _Core> = true;
export type _AnalysisRequestSent = SentKeys<AnalysisRequest, G["AnalysisRequest"]>;
export type _CollectionCreateInputSent = SentKeys<CollectionCreateInput, G["CollectionCreate"]>;
export type _CollectionPatchInputSent = SentKeys<CollectionPatchInput, G["CollectionPatch"]>;
export type _CreateEmptyCollectionInputSent = SentKeys<
  CreateEmptyCollectionInput,
  G["EmptyCollectionCreate"]
>;
export type _ExtensionCreateInputSent = SentKeys<ExtensionCreateInput, G["ExtensionCreate"]>;
export type _ExtensionPatchInputSent = SentKeys<ExtensionPatchInput, G["ExtensionPatch"]>;
