// SPDX-License-Identifier: Apache-2.0
// Méthodes d'ItemClient : identité, administration, notifications, clés d'API, usage,
// services transverses (géocodage, itinéraire, analyse, copilote), groupes et partage.
import type { components } from "../generated/core-schema";
import type {
  ApiKeyCreated,
  ApiKeySummary,
  DirectoryUser,
  Group,
  GroupClaimMapping,
  GroupMember,
  InstanceInfo,
  LlmSettings,
  LlmSettingsWrite,
  LlmUsageSummary,
  Me,
  PrivilegeCatalogEntry,
  PurgeReceipt,
  QuotaUsage,
  Role,
  RoleCreateInput,
  RolePatchInput,
  ShareLinkInfo,
  Sharing,
  TenantBrand,
  UsageSummary,
  UsageTask,
  UserSummary,
} from "./identity";
import type {
  AnalysisRequest,
  AnalysisResult,
  AnalysisTool,
  GeocodeResult,
  NotificationPreferenceValue,
  NotificationSummary,
  RouteCosting,
  RoutePoint,
  RouteResult,
} from "./services";

export interface IdentityClient {
  getMe(): Promise<Me>;
  getPrivilegeCatalog(): Promise<PrivilegeCatalogEntry[]>;
  listRoles(): Promise<Role[]>;
  createRole(input: RoleCreateInput): Promise<Role>;
  updateRole(id: string, patch: RolePatchInput): Promise<Role>;
  deleteRole(id: string): Promise<void>;
  listUsers(params: {
    page: number;
    pageSize: number;
    q?: string;
  }): Promise<{ users: UserSummary[]; total: number }>;
  updateUserRole(id: string, roleId: string): Promise<UserSummary>;
  eraseUser(userId: string, confirmUsername: string): Promise<void>;
  disableUser(userId: string): Promise<void>;
  enableUser(userId: string): Promise<void>;
  requestTenantPurge(tenantId: string, confirmSlug: string): Promise<{ jobId: string }>;
  getPurgeStatus(purgeId: string): Promise<PurgeReceipt | null>;
  listNotifications(params: {
    page: number;
    pageSize: number;
  }): Promise<{ notifications: NotificationSummary[]; total: number }>;
  getUnreadNotificationCount(): Promise<number>;
  /** Flux SSE du compte de non-lues ; se résout à la fermeture du flux (reconnexion à l'appelant). */
  subscribeNotifications(onUnread: (count: number) => void, signal: AbortSignal): Promise<void>;
  /** Z07 / ADR 0026 : flux SSE des versions des collections (un seul flux par app) ; se résout à
   * la fermeture du flux. Absent des clients partiels : la source garde son sondage de repli. */
  subscribeCollectionVersions?(
    collectionIds: string[],
    onVersions: (versions: Record<string, string | null>) => void,
    signal: AbortSignal,
  ): Promise<void>;
  markNotificationRead(id: string): Promise<NotificationSummary>;
  markAllNotificationsRead(): Promise<void>;
  getNotificationPreference(): Promise<NotificationPreferenceValue>;
  updateNotificationPreference(
    value: NotificationPreferenceValue,
  ): Promise<NotificationPreferenceValue>;
  listApiKeys(): Promise<ApiKeySummary[]>;
  createApiKey(params: {
    name: string;
    expiresInDays: number;
    readOnly?: boolean;
  }): Promise<ApiKeyCreated>;
  revokeApiKey(id: string): Promise<ApiKeySummary>;
  getLlmUsage(): Promise<LlmUsageSummary>;
  getLlmSettings(): Promise<LlmSettings>;
  putLlmSettings(body: LlmSettingsWrite): Promise<LlmSettings>;
  deleteLlmSettings(): Promise<void>;
  getTenantBrand(): Promise<TenantBrand | null>; // T14 : null = pas de marque (404)
  saveTenantBrand(brand: TenantBrand): Promise<TenantBrand>;
  deleteTenantBrand(): Promise<void>;
  listUsageTasks(params: {
    page: number;
    pageSize: number;
    actorId?: string;
  }): Promise<{ tasks: UsageTask[]; total: number }>;
  getUsageSummary(params?: {
    since?: string;
    until?: string;
    limit?: number;
  }): Promise<UsageSummary>;
  // REV-102 : recherche d'adresse (BAN via le cœur).
  geocode(q: string, limit?: number): Promise<GeocodeResult[]>;
  // ARC-34 : itinéraire (routage Valhalla via le cœur).
  computeRoute(points: RoutePoint[], costing?: RouteCosting): Promise<RouteResult>;
  // ARC-25 : widget « Analyse ».
  listAnalysisTools(): Promise<AnalysisTool[]>;
  runAnalysis(
    collectionId: string,
    body: AnalysisRequest,
    signal?: AbortSignal,
  ): Promise<AnalysisResult>;
  getInstanceInfo(): Promise<InstanceInfo>;
  getWidgetManifests?(): Promise<Record<string, components["schemas"]["ComponentManifest"]>>;
  getQuotaUsage(): Promise<QuotaUsage>;
  listGroups(q?: string): Promise<Group[]>;
  // GAP-42/65 : POST /groups + POST /groups/{id}/members existaient et
  // étaient testés côté cœur, mais aucune UI/MCP ne les exposait —
  // ShareForm.tsx ne pouvait qu'afficher des groupes déjà créés hors
  // produit. addGroupMember réserve le succès au créateur du groupe
  // (404 côté cœur si non — comportement délibéré, message clair ici plutôt que masqué).
  createGroup(name: string): Promise<Group>;
  addGroupMember(groupId: string, userId: string): Promise<void>;
  // j13-004 : gestion d'un groupe par son créateur (ou un administrateur).
  listGroupMembers(groupId: string): Promise<GroupMember[]>;
  removeGroupMember(groupId: string, userId: string): Promise<void>;
  renameGroup(groupId: string, name: string): Promise<Group>;
  deleteGroup(groupId: string): Promise<void>;
  listGroupClaimMappings(): Promise<GroupClaimMapping[]>;
  createGroupClaimMapping(groupId: string, claimValue: string): Promise<GroupClaimMapping>;
  deleteGroupClaimMapping(mappingId: string): Promise<void>;
  // j13-005 : annuaire restreint (catalog.manage) pour ajouter un membre.
  searchUserDirectory(q: string): Promise<DirectoryUser[]>;
  getSharing(pk: string): Promise<Sharing>;
  setSharing(pk: string, sharing: Sharing): Promise<void>;
  // GAP-12 (chantier 4.23) : lien de partage à échéance, révocable — distinct
  // du partage groupe/rôle plat ci-dessus (présenté à un tiers externe).
  createShareLink(
    itemId: string,
    ttlDays: number,
    allowedOrigins?: string[],
  ): Promise<{ url: string; expiresAt: string; token: string }>;
  listShareLinks(itemId: string): Promise<ShareLinkInfo[]>;
  revokeShareLink(itemId: string, linkId: string): Promise<void>;
}
