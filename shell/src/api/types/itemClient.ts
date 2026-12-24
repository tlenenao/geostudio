// SPDX-License-Identifier: Apache-2.0
// Interface ItemClient : le sas unique du shell vers le cœur (règle d'architecture n°1).
import type { ExportJobHandler, ExportedFile } from "../base";
import type {
  AppConfig,
  BookmarkPayload,
  CreateBookmarkInput,
  CreateDatasetInput,
  DataRecord,
  DataSource,
  DatasetConfig,
  FeatureLayerSource,
  LakeFreshness,
} from "./apps";
import type {
  AlertEvaluation,
  AlertRulePayload,
  AlertRuleSummary,
  AppExportJobStatus,
  AppExportMode,
  ExportFormat,
  ExportJob,
  PipelineOpsCatalog,
  PipelinePayload,
  PipelineRun,
  PipelineWebhookToken,
  ReportRunStatus,
  ReportSchedulePayload,
} from "./automation";
import type {
  AttachmentSummary,
  CandidateTable,
  CollectKit,
  CollectionAdmin,
  CollectionCreateInput,
  CollectionIndex,
  CollectionIndexKind,
  CollectionPatchInput,
  CollectionProfile,
  CollectionRelation,
  CollectionSchema,
  CreateEmptyCollectionInput,
  FeatureVersion,
  GeoJSONFeatureInput,
  HarvestSource,
  HarvestSourceCreateInput,
  HarvestSourcePatchInput,
  HarvestSourceRecordsPage,
  MyEntry,
  QgisProjectImport,
  RelatedRecords,
  Submission,
  SldImport,
  SubmissionTokenInfo,
  XlsFormImportResult,
} from "./collections";
import type {
  AdminExtension,
  AdminToolName,
  ExtensionCreateInput,
  ExtensionManifest,
  ExtensionPatchInput,
  GeoLimit,
  GeoLimitTarget,
  InstanceStatus,
  JobsBacklog,
  SecretPayload,
  SecretSummary,
  Sharing,
  OutboundWebhook,
  WebhookDelivery,
  WebhookDeliveryStatus,
} from "./identity";
import type { IdentityClient } from "./identityClient";
import type {
  ConfigRevisionInfo,
  CreateKind,
  DependencyFixResult,
  DependencyReport,
  Impact,
  ImpactTarget,
  Item,
  ItemFacets,
  ItemPage,
  Lineage,
  ListItemsParams,
  MetadataCatalog,
  PageParams,
  RasterInfo,
  ResourceTypeFilter,
  UpdatePatch,
} from "./items";
import type { LayerSource, MapConfig, MapIconOut, TenantBasemapOut } from "./maps";
import type {
  CopilotMessage,
  CopilotSurface,
  CopilotToolSchema,
  CopilotTurnResult,
  CreatedItemRef,
  LoadedSample,
  SampleInfo,
  SavedSqlQuery,
} from "./services";

export interface ItemClient extends IdentityClient {
  /** UX-16 : communes ADMIN EXPRESS d'un département importées en collection (+ carte). */
  loadFrenchCommunes?(
    departement: string,
  ): Promise<{ collectionId: string; itemId: string | null; itemResourceType: string | null }>;
  listItems(params?: ListItemsParams): Promise<ItemPage>;
  getItemFacets(
    params?: Pick<ListItemsParams, "q" | "type" | "scope" | "owner" | "status">,
  ): Promise<ItemFacets>;
  getItem(pk: string): Promise<Item>;
  getItemBySlug(slug: string): Promise<Item>;
  // Lecture anonyme d'un item publié (GET /public/items/{id}, AUD-075).
  getPublicItem(pk: string): Promise<Item>;
  listPublicItems(params?: {
    type?: ResourceTypeFilter;
    tag?: string;
    page?: number;
    pageSize?: number;
  }): Promise<ItemPage>;
  copilotTurn(
    itemId: string | undefined,
    payload: {
      message: string;
      history: CopilotMessage[];
      mcpToken: string;
      currentConfig: Record<string, unknown>;
      clientTools: CopilotToolSchema[];
      surface?: CopilotSurface;
      // j11-012 : exécution d'un outil d'écriture après clic humain.
      // confirmToken : émis par le cœur avec la proposition, lié aux arguments (AUD-102).
      confirmWrite?: { name: string; arguments: Record<string, unknown>; confirmToken: string };
    },
    /** GEO-19 : avec `onStep`, tour diffusé en SSE (repli sur la route non-flux si absente). */
    onStep?: (tool: string) => void,
    signal?: AbortSignal,
    onToken?: (text: string) => void, // REV-543 : fragments de la réponse (flux seulement)
  ): Promise<CopilotTurnResult>;
  createConfigItem(input: {
    kind: CreateKind;
    title: string;
    owner: string;
    templateId?: string;
    slug?: string;
    /** AUD-022 : slug de source du gabarit → id de collection réelle. */
    bindings?: Record<string, string>;
  }): Promise<Item>;
  updateItem(pk: string, patch: UpdatePatch): Promise<Item>;
  uploadThumbnail(pk: string, file: File): Promise<void>;
  deleteItem(pk: string): Promise<void>;
  listLayerSources(params?: { q?: string }): Promise<LayerSource[]>;
  sampleCollectionField(collectionId: string, field: string, limit: number): Promise<number[]>;
  // Un SEUL appel : le cœur reçoit les octets (D7), sans presign → PUT → POST.
  uploadMapIcon(file: File, title: string, category: string): Promise<MapIconOut>;
  listMapIcons(): Promise<MapIconOut[]>;
  /** Optionnel : absent des clients sans cœur (export statique, desktop). */
  listTenantBasemaps?(): Promise<TenantBasemapOut[]>;
  deleteMapIcon(iconId: string): Promise<void>;
  // Blob, pas URL : la route est gardée par bearer token, qu'une balise
  // <img> ne porterait pas. Le jeton ne sort jamais d'itemClient.ts.
  fetchMapIconBlob(iconId: string): Promise<Blob>;
  /** UX-24 : SLD 1.0/1.1 -> paint MapLibre (sous-ensemble ; `skipped` liste les règles ignorées). */
  importSldPaint?(sld: string, geometryKind: "point" | "line" | "polygon"): Promise<SldImport>;
  importQgisProject?(qgs: string): Promise<QgisProjectImport>; // REV-541
  /** E07 : la carte enregistrée en GeoPackage (une table par couche de collection + styles). */
  exportMapGpkg?(itemId: string): Promise<ExportedFile>;
  listActiveExtensions(): Promise<ExtensionManifest[]>;
  listAllExtensions(): Promise<AdminExtension[]>;
  setExtensionEnabled(id: string, enabled: boolean): Promise<void>;
  createExtension(input: ExtensionCreateInput): Promise<void>;
  updateExtension(id: string, patch: ExtensionPatchInput): Promise<void>;
  deleteExtension(id: string): Promise<void>;
  getMetadataCatalog(): Promise<MetadataCatalog>;
  listCollections(params?: { q?: string } & PageParams): Promise<CollectionAdmin[]>;
  listCandidateTables(): Promise<CandidateTable[]>;
  createCollection(input: CollectionCreateInput): Promise<CollectionAdmin>;
  createEmptyCollection(input: CreateEmptyCollectionInput): Promise<{ id: string }>;
  updateCollection(id: string, patch: CollectionPatchInput): Promise<CollectionAdmin>;
  deleteCollection(id: string): Promise<void>;
  /** ARC4-F15 : dépendants (visibles) d'un item/d'une collection + compte des masqués. */
  getImpact(target: ImpactTarget): Promise<Impact>;
  /** AUD-086 : sources (amont) et consommateurs (aval) visibles d'un item. */
  getLineage(itemId: string): Promise<Lineage>;
  /** DEPS : lignage, incohérences et correctifs proposés (GET /v1/items/{id}/dependencies). */
  getDependencies(itemId: string, opts?: { audience?: "anonymous" }): Promise<DependencyReport>;
  /** DEPS : applique des correctifs encore proposés, sous les droits de l'utilisateur. */
  applyDependencyFixes(itemId: string, fixIds: string[]): Promise<DependencyFixResult>;
  listHarvestSources(): Promise<HarvestSource[]>;
  createHarvestSource(input: HarvestSourceCreateInput): Promise<HarvestSource>;
  updateHarvestSource(id: string, patch: HarvestSourcePatchInput): Promise<HarvestSource>;
  deleteHarvestSource(id: string): Promise<void>;
  runHarvestSource(id: string): Promise<void>;
  listHarvestSourceRecords(
    id: string,
    params?: { limit?: number; offset?: number },
  ): Promise<HarvestSourceRecordsPage>;
  launchAdminTool(tool: AdminToolName): Promise<{ url: string; token: string }>;
  getInstanceStatus(): Promise<InstanceStatus>;
  getJobsBacklog(): Promise<JobsBacklog | null>;
  getCollectionSharing(id: string): Promise<Sharing>;
  setCollectionSharing(id: string, sharing: Sharing): Promise<void>;
  listGeoLimits(collectionId: string): Promise<GeoLimit[]>;
  putGeoLimit(
    collectionId: string,
    targetType: GeoLimitTarget,
    targetId: string,
    geometry: Record<string, unknown>,
  ): Promise<GeoLimit>;
  deleteGeoLimit(collectionId: string, targetType: GeoLimitTarget, targetId: string): Promise<void>;
  listCollectionIndexes(collectionId: string): Promise<CollectionIndex[]>;
  createCollectionIndex(
    collectionId: string,
    input: { field: string; kind: CollectionIndexKind },
  ): Promise<CollectionIndex>;
  deleteCollectionIndex(collectionId: string, indexId: string): Promise<CollectionIndex>;
  createMapItem(input: { title: string; owner: string }): Promise<Item>;
  getMapConfig(pk: string): Promise<MapConfig>;
  saveMapConfig(pk: string, config: MapConfig): Promise<number | undefined>;
  // Historique (SP-23 ; F04 comparaison, optionnelle hors cœur). Clés par `pk`, pas par configId.
  listConfigRevisions(pk: string): Promise<ConfigRevisionInfo[]>;
  rollbackConfig(pk: string, version: number): Promise<void>;
  getConfigRevision?(pk: string, version: number): Promise<unknown>;
  createDatasetItem(input: CreateDatasetInput): Promise<Item>;
  createBookmarkItem(input: CreateBookmarkInput): Promise<Item>;
  getBookmarkConfig(pk: string): Promise<BookmarkPayload>;
  createPipelineItem(input: {
    title: string;
    owner: string;
    pipeline: PipelinePayload;
  }): Promise<Item>;
  getPipelineConfig(pk: string): Promise<PipelinePayload>;
  savePipelineConfig(pk: string, payload: PipelinePayload): Promise<number | undefined>;
  getPipelineOps(): Promise<PipelineOpsCatalog>;
  getPipelineNextRun(
    cron: string,
    tz?: string,
    itemId?: string,
  ): Promise<{ nextRun: string; scheduleSuspended?: boolean }>;
  runPipeline(pk: string, params?: Record<string, unknown>): Promise<{ runId: string }>;
  getPipelineRuns(pk: string, params?: PageParams): Promise<PipelineRun[]>;
  // t03b-009 : absent côté sidecar desktop / export statique (pas d'annulation).
  cancelPipelineRun?(pk: string, runId: string): Promise<PipelineRun>;
  // ARC-K2/F5 : reprise (défaut) ou rejeu complet (fromStart) d'un run échoué.
  retryPipelineRun?(runId: string, opts?: { fromStart?: boolean }): Promise<{ runId: string }>;
  listPipelineWebhookTokens(pk: string): Promise<PipelineWebhookToken[]>;
  createPipelineWebhookToken(pk: string): Promise<{ id: string; token: string; createdAt: string }>;
  revokePipelineWebhookToken(pk: string, tokenId: string): Promise<void>;
  previewPipeline(
    pk: string | null,
    upToNodeId: string,
    draft?: PipelinePayload,
  ): Promise<Record<string, unknown>[]>;
  // AUD-088 F2 : collection vide au schéma du flux d'un writer.collection (cœur seulement).
  createPipelineTargetCollection?(input: {
    title: string;
    pipeline: PipelinePayload;
    writerNodeId: string;
  }): Promise<{ collectionId: string }>;
  createAlertRuleItem(input: {
    title: string;
    owner: string;
    alert: AlertRulePayload;
  }): Promise<Item>;
  getAlertRuleConfig(pk: string): Promise<AlertRulePayload>;
  saveAlertRuleConfig(pk: string, payload: AlertRulePayload): Promise<number | undefined>;
  listAlertRulesForDataset(datasetItemId: string): Promise<AlertRuleSummary[]>;
  getAlertEvaluations(alertItemId: string, params?: PageParams): Promise<AlertEvaluation[]>;
  evaluateAlertRule(itemId: string): Promise<{ evaluationId: string; created: boolean }>;
  acknowledgeAlertRule(itemId: string): Promise<AlertEvaluation>;
  createReportScheduleItem(input: {
    title: string;
    owner: string;
    report: ReportSchedulePayload;
  }): Promise<Item>;
  getReportScheduleConfig(pk: string): Promise<ReportSchedulePayload>;
  saveReportScheduleConfig(pk: string, payload: ReportSchedulePayload): Promise<number | undefined>;
  getReportRuns(pk: string, params?: PageParams): Promise<ReportRunStatus[]>;
  listFeatureLayers(params?: { q?: string }): Promise<FeatureLayerSource[]>;
  getDatasetConfig(pk: string): Promise<DatasetConfig>;
  saveDatasetConfig(pk: string, config: DatasetConfig): Promise<number | undefined>;
  getAppConfig(pk: string, mode?: "runtime"): Promise<AppConfig>;
  getPublicAppConfig(pk: string): Promise<AppConfig>;
  // Retourne la nouvelle version serveur (absente si le cœur ne la renvoie pas).
  saveAppConfig(pk: string, config: AppConfig): Promise<number | undefined>;
  // GAP-38 : schéma JSON de BuilderConfig, factorisé côté cœur derrière
  // app_config_json_schema() — même source que la ressource MCP
  // schema://app-config (garanti identique par un test dédié côté cœur).
  getAppConfigSchema(): Promise<Record<string, unknown>>;
  queryDataSource(source: DataSource): Promise<DataRecord[]>;
  // P29.05 : comme queryDataSource, avec le total réel (`numberMatched`) quand
  // le cœur le donne — pour annoncer « N sur M » au lieu d'une troncature muette.
  // Optionnel : les clients sans cœur (export statique, desktop) ne l'ont pas.
  queryDataSourcePage?(source: DataSource): Promise<{
    records: DataRecord[];
    total: number | null;
    lake?: LakeFreshness;
    // SHELL-05 : `total` est un plancher (comptage plafonné côté cœur à 100 000).
    totalIsLowerBound?: boolean;
  }>;
  // Symétrique de sampleCollectionField, mais pour un hôte qui n'a qu'un
  // DataSource (pas déjà un collectionId résolu) : la couche `feature` du
  // widget carte de l'App Builder (Jenks, GAP-52 4/4). Résout collectionId
  // via resolveDataset() quand `source.datasetId` est fourni, sinon utilise
  // `source.layer` directement (même patron que queryDataSource).
  sampleDataSourceField(
    source: { layer: string; datasetId?: string },
    field: string,
    limit: number,
  ): Promise<number[]>;
  // GAP-65 (2/3) : datasetCache (interne à ItemClient, résolveDataset())
  // n'expirait jamais et n'était rafraîchi que par une écriture passant
  // par ce même ItemClient — TTL de 5 minutes + invalidation manuelle pour
  // un appelant qui saurait qu'un dataset a changé ailleurs.
  invalidateDatasetCache(pk?: string): void;
  featuresUrl(source: DataSource): string;
  exportDataSource(
    source: DataSource,
    format: string,
    signal?: AbortSignal,
    onJob?: ExportJobHandler,
  ): Promise<ExportedFile>;
  // D6 : annule un export asynchrone de données (409 si déjà terminé).
  cancelExportJob(collectionId: string, jobId: string): Promise<{ status: string }>;
  getCollectionSchema(collectionId: string): Promise<CollectionSchema>;
  getCollectionProfile(collectionId: string): Promise<CollectionProfile>;
  presignAttachmentUpload(
    collectionId: string,
    fid: string,
    // AUD-090 : `size` (= file.size) est signé dans l'URL, S3 refuse toute autre taille.
    input: { fieldKey: string; filename: string; contentType: string; size: number },
  ): Promise<{ uploadUrl: string; key: string }>;
  confirmAttachmentUpload(
    collectionId: string,
    fid: string,
    input: { key: string; fieldKey: string; filename: string; contentType: string },
    // L8 : `idempotencyKey` (UUID) rend le rejeu d'une confirmation inoffensif (reprise hors-ligne).
    opts?: { idempotencyKey?: string },
  ): Promise<AttachmentSummary>;
  listAttachments(
    collectionId: string,
    fid: string,
    fieldKey?: string,
  ): Promise<AttachmentSummary[]>;
  deleteAttachment(collectionId: string, fid: string, attachmentId: string): Promise<void>;
  attachmentFileUrl(collectionId: string, fid: string, attachmentId: string): string;
  downloadAttachment(
    collectionId: string,
    fid: string,
    attachmentId: string,
  ): Promise<{ blob: Blob; filename: string }>;
  getCollection(collectionId: string): Promise<CollectionAdmin>;
  getCollectionPermission(collectionId: string): Promise<boolean>;
  createFeature(
    collectionId: string,
    feature: GeoJSONFeatureInput,
    // L8 : `idempotencyKey` (UUID) = opId d'une saisie hors-ligne ; un rejeu renvoie le même id.
    // `offlineCreatedAt` : horodatage client (informatif, tracé dans l'audit).
    opts?: { idempotencyKey?: string; offlineCreatedAt?: string },
  ): Promise<{ id: string | number }>;
  /** `opts.ifMatch` (ARC-04) : ETag lu via `getFeature` ; périmé = ApiError 412. */
  updateFeature(
    collectionId: string,
    fid: string,
    feature: GeoJSONFeatureInput,
    opts?: { ifMatch?: string },
  ): Promise<void>;
  deleteFeature(collectionId: string, fid: string, opts?: { ifMatch?: string }): Promise<void>;
  /** Saisies créées par l'appelant (ARC-27), plus récentes d'abord. Optionnel : sans cœur. */
  listMyEntries?(collectionId: string, limit?: number): Promise<MyEntry[]>;
  /** L8 : kit de collecte (schéma, règles) ; `null` = 304, le `etag` fourni est à jour. */
  getCollectKit?(collectionId: string, etag?: string): Promise<CollectKit | null>;
  /** Import XLSForm -> collection + App de collecte mobile (ARC-27). Optionnel : sans cœur. */
  importXlsForm?(file: File): Promise<XlsFormImportResult>;
  /** Soumission publique modérée (ARC-10). Optionnels : absents d'un client sans cœur. */
  listSubmissions?(collectionId: string): Promise<Submission[]>;
  approveSubmission?(collectionId: string, submissionId: string): Promise<void>;
  rejectSubmission?(collectionId: string, submissionId: string, reason: string): Promise<void>;
  listSubmissionTokens?(collectionId: string): Promise<SubmissionTokenInfo[]>;
  /** Le jeton en clair n'est renvoyé qu'ici, une seule fois. */
  createSubmissionToken?(
    collectionId: string,
    input: { name: string; expiresInDays: number; maxSubmissions: number },
  ): Promise<SubmissionTokenInfo & { token: string }>;
  revokeSubmissionToken?(collectionId: string, tokenId: string): Promise<void>;
  /** Historique d'une entité (ARC-15), plus récent d'abord. Optionnel : absent d'un client sans cœur. */
  listFeatureHistory?(collectionId: string, fid: string): Promise<FeatureVersion[]>;
  /** Restaure l'état APRÈS d'une version (ARC-15) : écriture normale, journalisée `restore`. */
  restoreFeatureVersion?(collectionId: string, fid: string, versionId: number): Promise<void>;
  /** Relations touchant une collection (ARC-21). Optionnel : absent d'un client sans cœur. */
  listCollectionRelations?(collectionId: string): Promise<CollectionRelation[]>;
  /** Enregistrements liés à une entité selon une relation (ARC-21), sous les droits du lecteur. */
  listRelatedRecords?(
    collectionId: string,
    fid: string,
    relationId: string,
  ): Promise<RelatedRecords>;
  /** Entité + ETag courant (ARC-04). Optionnel : absent d'un client sans écriture. */
  getFeature?(
    collectionId: string,
    fid: string,
  ): Promise<{
    id: string | number;
    properties: Record<string, unknown>;
    geometry: unknown;
    etag: string | null;
  }>;
  presignUpload(
    filename: string,
    contentType: string,
    size: number,
  ): Promise<{ uploadUrl: string; key: string }>;
  uploadToPresignedUrl(url: string, file: File): Promise<void>;
  inspectUpload(input: { key: string; filename: string; layerName?: string }): Promise<{
    layers: { name: string; featureCount: number; geometryType: string }[];
    fields?: string[] | null;
  }>;
  createIngestionJob(input: {
    key: string;
    filename: string;
    collectionTitle: string;
    latField?: string;
    lonField?: string;
    layerName?: string;
    wktField?: string;
    geometryMode?: "latlon" | "wkt" | "none";
  }): Promise<{ jobId: string }>;
  getIngestionJob(jobId: string): Promise<{
    status: "pending" | "running" | "done" | "error" | "cancelled" | "cancel_requested";
    errorMessage: string | null;
    collectionId: string | null;
    itemId: string | null;
    itemResourceType?: string | null;
  }>;
  // D6 : pending -> cancelled ; running -> cancel_requested ; 409 si terminé.
  cancelIngestionJob(jobId: string): Promise<{ status: string }>;
  runAnalyticsSql(sql: string): Promise<{
    columns: string[];
    rows: unknown[][];
    truncated: boolean;
    // DATA-03 : dernier flush CDC par collection lue (null = pas encore répliquée).
    asOf?: Record<string, string | null>;
    lagBytes?: number | null;
  }>;
  // AUD-062 : requêtes SQL Lab enregistrées, privées à leur auteur.
  listSavedSqlQueries(): Promise<SavedSqlQuery[]>;
  createSavedSqlQuery(body: { name: string; sql: string }): Promise<SavedSqlQuery>;
  updateSavedSqlQuery(id: string, body: { name: string; sql: string }): Promise<SavedSqlQuery>;
  deleteSavedSqlQuery(id: string): Promise<void>;
  // v0.5-F : parcours de démarrage (jeux d'exemple, gabarits avec données, dérivation, partage).
  listSamples(): Promise<SampleInfo[]>;
  loadSample(sampleId: string): Promise<LoadedSample>;
  instantiateTemplate(
    templateId: string,
    body: { title: string; withSample: boolean; slug?: string },
  ): Promise<CreatedItemRef>;
  deriveDashboard(mapPk: string, body: { title?: string }): Promise<CreatedItemRef>;
  // ARC-26/30 : `entityId` = fiche d'une entité, `atlas` = une page par entité.
  createExport(
    itemId: string,
    format: ExportFormat,
    scope?: { entityId?: string; atlas?: boolean; ctx?: string },
  ): Promise<{ jobId: string }>;
  getExportJob(jobId: string): Promise<ExportJob>;
  cancelExport(jobId: string): Promise<ExportJob>;
  createAppExport(itemId: string, mode: AppExportMode): Promise<{ jobId: string }>;
  getAppExportJob(itemId: string, jobId: string): Promise<AppExportJobStatus>;
  createTileset3DUpload(input: { filename: string; title: string }): Promise<{ jobId: string }>;
  presignTileset3DUploadPart(jobId: string, partNumber: number): Promise<{ uploadUrl: string }>;
  completeTileset3DUpload(
    jobId: string,
    parts: { partNumber: number; etag: string }[],
  ): Promise<void>;
  getTileset3DUploadJob(jobId: string): Promise<{
    status: "pending" | "finalizing" | "done" | "error";
    errorMessage: string | null;
    itemId: string | null;
  }>;
  // Optional: absent on any ItemClient that doesn't need it (e.g. test mocks
  // cast via `as unknown as ItemClient`). Used by MapView to authenticate
  // Tile3DLayer requests against a hosted tileset's proxy route (design §4).
  getAuthToken?(): string | undefined;
  // Exposes the core API's base URL so MapView can verify a tiles3d layer's
  // URL actually belongs to our own authenticated proxy before attaching a
  // bearer token — never trust a bare "/tileset3d/" substring match, since
  // layer URLs are freeform (an author can type any external URL).
  getCoreUrl?(): string;
  // Optionnel : présent uniquement sur l'ItemClient construit par la page
  // d'embed (/embed/:token, GAP-19) — le jeton de lien de partage voyage sur
  // un en-tête dédié, jamais sur Authorization (cf. getAuthToken ci-dessus,
  // qui reste undefined dans ce cas). Absent sur tout ItemClient normal.
  getShareLinkToken?(): string | undefined;
  // P30.03 : GET d'une URL de tuile/GeoJSON ; `authenticated` n'est posé que
  // pour une URL servie par le cœur. Optionnel (mocks partiels, client desktop).
  fetchUrl?(url: string, opts?: { authenticated?: boolean }): Promise<Response>;
  listHostedTerrain3DSources(q?: string): Promise<{ id: string; title: string }[]>;
  // Dédiée, jamais presignUpload() : la générique signe dans
  // S3_UPLOADS_BUCKET alors que le worker de conversion lit le DEM brut dans
  // S3_TERRAIN3D_BUCKET (et n'y purgerait jamais l'upload brut).
  presignTerrain3DUpload(
    filename: string,
    contentType: string,
    size: number,
  ): Promise<{ uploadUrl: string; key: string }>;
  createTerrain3DUpload(input: {
    key: string;
    filename: string;
    title: string;
  }): Promise<{ jobId: string }>;
  getTerrain3DUploadJob(jobId: string): Promise<{
    status: "uploaded" | "converting" | "done" | "error";
    errorMessage: string | null;
    itemId: string | null;
  }>;
  // ARC-33 : rasters COG hébergés (domaine `raster`, tuiles sous can()).
  listHostedRasterSources(q?: string): Promise<{ id: string; title: string }[]>;
  presignRasterUpload(
    filename: string,
    contentType: string,
    size: number,
  ): Promise<{ uploadUrl: string; key: string }>;
  createRasterUpload(input: {
    key: string;
    filename: string;
    title: string;
  }): Promise<{ jobId: string }>;
  getRasterUploadJob(jobId: string): Promise<{
    status: "uploaded" | "converting" | "done" | "error";
    errorMessage: string | null;
    itemId: string | null;
  }>;
  getRasterInfo(itemId: string): Promise<RasterInfo>;
  rasterZonalStats(
    itemId: string,
    body: {
      geojson?: Record<string, unknown>;
      collectionId?: string;
      band?: number;
      stats?: string[];
    },
  ): Promise<{
    count: number;
    results: { id: string | number | null; stats: Record<string, number | null> }[];
  }>;
  // Coffre de secrets connecteur (GAP-43, SP-53) : le cœur ne rend jamais un
  // payload déchiffré — listSecrets()/createSecret() ne portent que
  // {id,name,kind,createdAt,updatedAt}, jamais le SecretPayload lui-même.
  listSecrets(): Promise<SecretSummary[]>;
  createSecret(input: { name: string; payload: SecretPayload }): Promise<SecretSummary>;
  // PUT /secrets/{id} : remplace la valeur en place (nom et kind inchangés) ; le
  // payload entier est renvoyé, le cœur ne relit jamais l'ancien.
  updateSecret(id: string, payload: SecretPayload): Promise<SecretSummary>;
  deleteSecret(id: string): Promise<void>;
  // Webhooks sortants (ADR 0027, X04) : journal des livraisons, rejeu, rotation du secret.
  listWebhooks(): Promise<OutboundWebhook[]>;
  listWebhookDeliveries(
    webhookId: string,
    status?: WebhookDeliveryStatus,
  ): Promise<WebhookDelivery[]>;
  replayWebhookDelivery(webhookId: string, deliveryId: string): Promise<void>;
  rotateWebhookSecret(
    webhookId: string,
    input: { secretName: string; graceHours: number },
  ): Promise<OutboundWebhook>;
}
