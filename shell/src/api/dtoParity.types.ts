// SPDX-License-Identifier: Apache-2.0
/**
 * SHELL-09 — parité de compilation des DTO d'ItemClient avec l'OpenAPI du cœur.
 * Received<Shell, Core> : la réponse du cœur est lisible par le type manuscrit du shell.
 * Sent<Shell, Core> : le corps envoyé par le shell est accepté par le cœur.
 * Un type absent d'ici est classé dans scripts/dto-parity.json (garde : check-dto-parity.mjs).
 */
import type { components } from "./generated/core-schema";
import type {
  TenantBrand,
  AlertCondition,
  ReportPageLayout,
  AppExportJobStatus,
  CopilotMessage,
  AlertRuleSummary,
  AlertWindow,
  ApiKeyCreated,
  ApiKeySummary,
  BaseMap,
  BookmarkCrossFilterEntry,
  DatasetDimension,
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
  AlertChannel,
  AlertRulePayload,
  AnalysisRequest,
  AppConfig,
  BookmarkCrossFilterValue,
  CollectionCreateInput,
  CollectionPatchInput,
  CollectionSubtypes,
  ContentStatus,
  CopilotClientOp,
  CopilotTurnResult,
  CreateBookmarkInput,
  CrossFilterLink,
  ExportJob,
  ExportJobStatus,
  FieldDomain,
  HarvestSourceMode,
  HarvestSourceType,
  Item,
  ItemPage,
  LlmUsageDay,
  LlmUsageSummary,
  NotificationSummary,
  PipelineNodeKind,
  PipelinePayload,
  PipelineRunStatus,
  PipelineWebhookToken,
  PrintLayoutConfig,
  PurgeReceipt,
  QuotaUsage,
  RelatedRecords,
  ReportRunStatus,
  ReportSchedulePayload,
  ResourceType,
  RoutePoint,
  ShareRole,
  Theme,
  Variable,
  VariableType,
} from "./types";
import type {
  CreateEmptyCollectionInput,
  ExtensionCreateInput,
  ExtensionPatchInput,
} from "./types";

type G = components["schemas"];
type Received<_Shell, _Core extends _Shell> = true;
// baseVersion (If-Match), warnings (relus) et titre/propriétaire d'un signet ne partent jamais dans le
// corps : Omit<> ci-dessous. REV-449 : le cœur refuse tout champ inconnu (extra="forbid") ; une clé du type envoyé absente
// du schéma du cœur ferait un 422 à l'exécution, elle échoue donc ici à la compilation.
type Sent<
  _Shell extends _Core & { [K in Exclude<keyof _Shell, keyof _Core>]?: never },
  _Core,
> = true;
// Valeur scalaire (union de littéraux) : pas de clés à comparer, seulement l'inclusion.
type SentValue<_Shell extends _Core, _Core> = true;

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
export type _TenantBrand = Received<TenantBrand, G["TenantBrand"]>;
export type _TenantBrandSent = Sent<TenantBrand, G["TenantBrand"]>;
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
export type _AlertWindow = Received<AlertWindow, G["AlertWindow"]>;
export type _AlertRuleSummary = Received<AlertRuleSummary, G["AlertRuleSummary"]>;
export type _BaseMap = Received<BaseMap, G["BaseMap"]>;
export type _BookmarkCrossFilterEntry = Received<
  BookmarkCrossFilterEntry,
  G["BookmarkCrossFilterEntry"]
>;
export type _DatasetMetric = Received<DatasetMetric, G["DatasetMetric"]>;
export type _DatasetDimension = Received<DatasetDimension, G["DatasetDimension"]>;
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
export type _AlertWindowSent = Sent<AlertWindow, G["AlertWindowInput"]>;
export type _PipelineEdgeSent = Sent<PipelineEdge, G["PipelineEdge"]>;
export type _PipelineCanvasNoteSent = Sent<PipelineCanvasNote, G["PipelineCanvasNote"]>;
export type _BookmarkCrossFilterEntrySent = Sent<
  BookmarkCrossFilterEntry,
  G["BookmarkCrossFilterEntry"]
>;
export type _DatasetMetricSent = Sent<DatasetMetric, G["DatasetMetric"]>;
export type _DatasetDimensionSent = Sent<DatasetDimension, G["DatasetDimension"]>;
export type _LayerFilterClauseSent = Sent<LayerFilterClause, G["LayerFilterClause"]>;
export type _BaseMapSent = Sent<BaseMap, G["BaseMap"]>;
export type _AppExportJobStatus = Received<AppExportJobStatus, G["AppExportJobStatus"]>;
export type _CopilotMessageSent = Sent<CopilotMessage, G["CopilotMessage"]>;
export type _ReportPageLayoutSent = Sent<ReportPageLayout, G["ReportPageLayout"]>;
// REV-464 (Q06) : Literal côté cœur (types d'item, statuts de run/export/notification), jumeaux
// <Nom>Input sans défauts pour les documents de config envoyés (scripts/strip-openapi-extensions.mjs).
export type _AlertChannelSent = Sent<
  AlertChannel,
  G["AlertChannelEmail"] | G["AlertChannelWebhook"]
>;
export type _AnalysisRequestSent = Sent<AnalysisRequest, G["AnalysisRequest"]>;
export type _CollectionCreateInputSent = Sent<CollectionCreateInput, G["CollectionCreate"]>;
export type _CollectionPatchInputSent = Sent<CollectionPatchInput, G["CollectionPatch"]>;
export type _CollectionSubtypesSent = Sent<CollectionSubtypes, G["Subtypes"]>;
export type _FieldDomainSent = Sent<FieldDomain, G["FieldDomain"]>;
export type _CreateBookmarkInputSent = Sent<
  Omit<CreateBookmarkInput, "title" | "owner">,
  G["BookmarkPayload"]
>;
export type _HarvestSourceModeSent = SentValue<HarvestSourceMode, G["HarvestSourceCreate"]["mode"]>;
export type _AppConfigSent = Sent<
  Omit<AppConfig, "baseVersion" | "warnings">,
  G["BuilderConfigInput"]
>;
export type _ThemeSent = Sent<Theme, NonNullable<G["BuilderConfigInput"]["theme"]>>;
export type _PipelinePayloadSent = Sent<
  Omit<PipelinePayload, "baseVersion">,
  G["PipelinePayloadInput"]
>;
export type _PrintLayoutConfigSent = Sent<PrintLayoutConfig, G["PrintLayoutInput"]>;
export type _ReportSchedulePayloadSent = Sent<
  Omit<ReportSchedulePayload, "baseVersion">,
  G["ReportSchedulePayloadInput"]
>;
// K05 : silencedUntil sérialisé en chaîne, le cœur publie AlertRulePayload-Input/-Output.
export type _AlertRulePayloadSent = Sent<
  Omit<AlertRulePayload, "baseVersion">,
  G["AlertRulePayload-InputInput"]
>;
export type _VariableSent = Sent<Variable, G["VariableInput"]>;
export type _CopilotClientOp = Received<CopilotClientOp, G["ClientOp"]>;
export type _CopilotTurnResult = Received<CopilotTurnResult, G["CopilotTurnResponse"]>;
export type _CrossFilterLink = Received<
  CrossFilterLink,
  G["DatasetCrossFilterLinkAttribute"] | G["DatasetCrossFilterLinkSpatial"]
>;
export type _NotificationSummary = Received<NotificationSummary, G["NotificationRead"]>;
export type _PipelineWebhookToken = Received<PipelineWebhookToken, G["WebhookTokenSummary"]>;
export type _PurgeReceipt = Received<PurgeReceipt, G["PurgeReceiptResponse"]>;
export type _QuotaUsage = Received<QuotaUsage, G["UsageSnapshotResponse"]>;
export type _RoutePoint = Received<RoutePoint, G["Point"]>;
export type _LlmUsageDay = Received<LlmUsageDay, G["UsageDay"]>;
export type _LlmUsageSummary = Received<LlmUsageSummary, G["UsageSummary"]>;
export type _ResourceType = Received<ResourceType, G["ItemRead"]["resourceType"]>;
export type _ContentStatus = Received<ContentStatus, G["ItemRead"]["contentStatus"]>;
export type _ShareRole = Received<ShareRole, G["GroupShare"]["role"]>;
export type _VariableType = Received<VariableType, NonNullable<G["Variable"]["type"]>>;
export type _PipelineNodeKind = Received<PipelineNodeKind, G["PipelineNode"]["kind"]>;
export type _HarvestSourceType = Received<HarvestSourceType, G["HarvestSourceCreate"]["type"]>;
export type _PipelineRunStatus = Received<PipelineRunStatus, G["RunStatus"]["status"]>;
export type _BookmarkCrossFilterValue = Received<
  BookmarkCrossFilterValue,
  G["BookmarkCrossFilterEntry"]["value"]
>;
export type _ExportJob = Received<ExportJob, G["ExportJobStatus"]>;
export type _ExportJobStatus = Received<ExportJobStatus, G["ExportJobStatus"]["status"]>;
export type _ReportRunStatus = Received<ReportRunStatus, G["ReportRunStatus"]>;
export type _Item = Received<Item, G["ItemRead"]>;
export type _ItemPage = Received<ItemPage, G["ItemPage"]>;
export type _RelatedRecords = Received<RelatedRecords, G["RelatedRecords"]>;
// REV-449 : corps de requête soumis à extra="forbid", dont le schéma publié (défauts requis) n'est
// pas encore aligné (dto-parity.json « pending ») : seules les clés de premier niveau sont gardées (valeurs non comparées).
type SentKeys<_Shell extends { [K in Exclude<keyof _Shell, keyof _Core>]?: never }, _Core> = true;
export type _CreateEmptyCollectionInputSent = SentKeys<
  CreateEmptyCollectionInput,
  G["EmptyCollectionCreate"]
>;
export type _ExtensionCreateInputSent = SentKeys<ExtensionCreateInput, G["ExtensionCreate"]>;
export type _ExtensionPatchInputSent = SentKeys<ExtensionPatchInput, G["ExtensionPatch"]>;
