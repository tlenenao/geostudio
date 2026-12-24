// SPDX-License-Identifier: Apache-2.0
import { CONFIG_SCHEMA_VERSION } from "../configSchemaVersion";
import type {
  BookmarkPayload,
  ConfigRevisionInfo,
  CreateBookmarkInput,
  CreateKind,
  DirectoryUser,
  Group,
  GroupClaimMapping,
  GroupMember,
  ShareLinkInfo,
  InstanceInfo,
  Item,
  ItemClient,
  ItemFacets,
  ItemPage,
  ListItemsParams,
  MetadataCatalog,
  ResourceType,
  ResourceTypeFilter,
  Sharing,
  UpdatePatch,
} from "../types";
import { APP_KINDS } from "../appKinds";
import type { ItemClientBase } from "../base";
import type { components } from "../generated/core-schema";
import { ensureOk, parseErrorResponse } from "../base";
import { ApiError } from "../ApiError";
import { OWNER_PERMISSIONS } from "../../auth/permissions";
import { t } from "../../i18n";

type ItemsMethods = Pick<
  ItemClient,
  | "listItems"
  | "getItemFacets"
  | "getItem"
  | "getItemBySlug"
  | "getPublicItem"
  | "listPublicItems"
  | "getMetadataCatalog"
  | "getInstanceInfo"
  | "getWidgetManifests"
  | "createConfigItem"
  | "updateItem"
  | "uploadThumbnail"
  | "deleteItem"
  | "listGroups"
  | "createGroup"
  | "addGroupMember"
  | "listGroupMembers"
  | "removeGroupMember"
  | "renameGroup"
  | "deleteGroup"
  | "listGroupClaimMappings"
  | "createGroupClaimMapping"
  | "deleteGroupClaimMapping"
  | "searchUserDirectory"
  | "getSharing"
  | "setSharing"
  | "createShareLink"
  | "listShareLinks"
  | "revokeShareLink"
  | "listConfigRevisions"
  | "rollbackConfig"
  | "getConfigRevision"
  | "createBookmarkItem"
  | "getBookmarkConfig"
>;

// SHELL-09 : forme réseau dérivée du schéma (GET/POST/PATCH /groups) ; `Group` est le modèle de vue.
type GroupWire = components["schemas"]["GroupRead"];

function toGroup(g: GroupWire): Group {
  return { id: g.id, title: g.name, createdBy: g.createdBy, canManage: g.canManage };
}

const typeParam = (t: ResourceTypeFilter): string => (t === "apps" ? APP_KINDS.join(",") : t);

export function createItemsMethods(base: ItemClientBase): ItemsMethods {
  const { request, coreUrl, authFetch } = base;
  return {
    async listItems(params: ListItemsParams = {}): Promise<ItemPage> {
      const q = new URLSearchParams();
      if (params.q) q.set("q", params.q);
      if (params.type) q.set("type", typeParam(params.type));
      if (params.scope) q.set("scope", params.scope);
      q.set("page", String(params.page ?? 1));
      q.set("pageSize", String(params.pageSize ?? 12));
      if (params.sort) q.set("sort", params.sort);
      if (params.owner) q.set("owner", params.owner);
      for (const keyword of params.keywords ?? []) q.append("keyword", keyword);
      if (params.bbox) q.set("bbox", params.bbox);
      if (params.status) q.set("status", params.status);
      return request<ItemPage>("GET", `/items?${q.toString()}`);
    },

    async getItemFacets(
      params: Pick<ListItemsParams, "q" | "type" | "scope" | "owner" | "status"> = {},
    ): Promise<ItemFacets> {
      const q = new URLSearchParams();
      if (params.q) q.set("q", params.q);
      if (params.type) q.set("type", typeParam(params.type));
      if (params.scope) q.set("scope", params.scope);
      if (params.owner) q.set("owner", params.owner);
      if (params.status) q.set("status", params.status);
      return request<ItemFacets>("GET", `/items/facets?${q.toString()}`);
    },

    async getItem(pk: string): Promise<Item> {
      return request<Item>("GET", `/items/${pk}`);
    },

    async getMetadataCatalog(): Promise<MetadataCatalog> {
      return request<MetadataCatalog>("GET", "/metadata-catalog");
    },

    async getPublicItem(pk: string): Promise<Item> {
      return request<Item>("GET", `/public/items/${encodeURIComponent(pk)}`);
    },

    async getItemBySlug(slug: string): Promise<Item> {
      return request<Item>("GET", `/public/sites/${encodeURIComponent(slug)}`);
    },

    async listPublicItems(
      params: { type?: ResourceTypeFilter; tag?: string; page?: number; pageSize?: number } = {},
    ): Promise<ItemPage> {
      const q = new URLSearchParams();
      if (params.type) q.set("type", typeParam(params.type));
      if (params.tag) q.set("tag", params.tag);
      q.set("page", String(params.page ?? 1));
      q.set("pageSize", String(params.pageSize ?? 12));
      return request<ItemPage>("GET", `/public/items?${q.toString()}`);
    },

    async getInstanceInfo(): Promise<InstanceInfo> {
      return request<InstanceInfo>("GET", "/instance");
    },

    // B06 (plan C0) : manifestes v2, natifs + extensions du tenant (méthode optionnelle).
    async getWidgetManifests() {
      type Manifests = Record<string, components["schemas"]["ComponentManifest"]>;
      const body = await request<{ manifests?: Manifests }>("GET", "/schemas/widgets");
      return body.manifests ?? {};
    },

    async createConfigItem(input: {
      kind: CreateKind;
      title: string;
      owner: string;
      templateId?: string;
      slug?: string;
      bindings?: Record<string, string>;
    }): Promise<Item> {
      // t03-006 : gabarits chargés à la création seulement (hors charge initiale).
      const { bindDataSources, getTemplate } = await import("../../builder/templates");
      const template = input.templateId ? getTemplate(input.templateId) : undefined;
      const firstPageLayout = template?.pages?.[0]?.layout;
      const config = {
        schemaVersion: CONFIG_SCHEMA_VERSION,
        kind: input.kind,
        theme: template?.theme ?? {},
        dataSources: bindDataSources(template?.dataSources ?? [], input.bindings ?? {}),
        layout: firstPageLayout ?? template?.layout ?? { type: "grid", breakpoints: {}, items: [] },
        messages: template?.messages ?? [],
        pages: template?.pages ?? [],
        navigationMode: template?.navigationMode ?? "tabs",
        interactions: "auto",
        ...(template?.printLayout ? { printLayout: template.printLayout } : {}),
      };
      const payload: Record<string, unknown> = { title: input.title, config };
      if (input.slug) payload.slug = input.slug;
      const data = await request<{ id: string | number; kind: string; itemId: string | null }>(
        "POST",
        `/configs`,
        payload,
      );
      if (!data.itemId) {
        throw new Error("createConfigItem: core returned no itemId");
      }
      return {
        pk: String(data.itemId),
        resourceType: data.kind as ResourceType,
        slug: input.slug,
        title: input.title,
        abstract: "",
        owner: input.owner,
        thumbnailUrl: null,
        date: "",
        configId: String(data.id),
        isPublished: false,
        license: "",
        language: "fr",
        // On vient de créer cet objet : on en est le propriétaire.
        permissions: OWNER_PERMISSIONS,
      };
    },

    async updateItem(pk: string, patch: UpdatePatch): Promise<Item> {
      const { baseUpdatedAt, ...body } = patch;
      return request<Item>(
        "PATCH",
        `/items/${pk}`,
        body,
        undefined,
        { "If-Match": baseUpdatedAt ? `"${baseUpdatedAt}"` : "*" }, // REV-383 : obligatoire
      );
    },

    async uploadThumbnail(pk: string, file: File): Promise<void> {
      const form = new FormData();
      form.append("file", file);
      const res = await authFetch(`${coreUrl}/items/${pk}/thumbnail`, {
        method: "POST",
        body: form,
      });
      await ensureOk(res);
    },

    async deleteItem(pk: string): Promise<void> {
      const res = await authFetch(`${coreUrl}/configs/by-item/${pk}`, { method: "DELETE" });
      if (!res.ok && res.status !== 404) throw await parseErrorResponse(res);
    },

    async listGroups(q?: string): Promise<Group[]> {
      const data = await request<GroupWire[]>(
        "GET",
        q ? `/groups?q=${encodeURIComponent(q)}` : `/groups`,
      );
      return data.map(toGroup);
    },

    async createGroup(name: string): Promise<Group> {
      return toGroup(await request<GroupWire>("POST", `/groups`, { name }));
    },

    async listGroupMembers(groupId: string): Promise<GroupMember[]> {
      return request<GroupMember[]>("GET", `/groups/${groupId}/members`);
    },

    async removeGroupMember(groupId: string, userId: string): Promise<void> {
      await request<void>("DELETE", `/groups/${groupId}/members/${userId}`);
    },

    async renameGroup(groupId: string, name: string): Promise<Group> {
      return toGroup(await request<GroupWire>("PATCH", `/groups/${groupId}`, { name }));
    },

    async deleteGroup(groupId: string): Promise<void> {
      await request<void>("DELETE", `/groups/${groupId}`);
    },

    async listGroupClaimMappings(): Promise<GroupClaimMapping[]> {
      return request<GroupClaimMapping[]>("GET", `/groups/claim-mappings`);
    },

    async createGroupClaimMapping(groupId: string, claimValue: string): Promise<GroupClaimMapping> {
      return request<GroupClaimMapping>("POST", `/groups/claim-mappings`, { groupId, claimValue });
    },

    async deleteGroupClaimMapping(mappingId: string): Promise<void> {
      await request<void>("DELETE", `/groups/claim-mappings/${mappingId}`);
    },

    async searchUserDirectory(q: string): Promise<DirectoryUser[]> {
      return request<DirectoryUser[]>("GET", `/users/directory?q=${encodeURIComponent(q)}`);
    },

    async addGroupMember(groupId: string, userId: string): Promise<void> {
      try {
        await request<void>("POST", `/groups/${groupId}/members`, { userId });
      } catch (err) {
        // SP-B5 : request() jette désormais une ApiError typée — son
        // .message porte le `detail` RFC 7807 réel du cœur (ex. "group or
        // user not found"), qui ne contient plus la sous-chaîne "404"
        // qu'un ancien Error générique portait. .status se lit directement.
        if (err instanceof ApiError && err.status === 404) {
          throw new Error(t("errors.groupMemberForbidden"), { cause: err });
        }
        throw err;
      }
    },

    async getSharing(pk: string): Promise<Sharing> {
      return request<Sharing>("GET", `/items/${pk}/sharing`);
    },

    async setSharing(pk: string, sharing: Sharing): Promise<void> {
      await request<void>("PUT", `/items/${pk}/sharing`, sharing);
    },

    async createShareLink(
      itemId: string,
      ttlDays: number,
      allowedOrigins?: string[],
    ): Promise<{ url: string; expiresAt: string; token: string }> {
      return request<{ url: string; expiresAt: string; token: string }>(
        "POST",
        `/items/${itemId}/share-links`,
        { ttlDays, allowedOrigins: allowedOrigins ?? [] },
      );
    },

    async listShareLinks(itemId: string): Promise<ShareLinkInfo[]> {
      return request<ShareLinkInfo[]>("GET", `/items/${itemId}/share-links`);
    },

    async revokeShareLink(itemId: string, linkId: string): Promise<void> {
      await request<void>("DELETE", `/items/${itemId}/share-links/${linkId}`);
    },

    async listConfigRevisions(pk: string): Promise<ConfigRevisionInfo[]> {
      const { id } = await request<{ id: string }>("GET", `/configs/by-item/${pk}`);
      const rows = await request<{ version: number; created_at: string }[]>(
        "GET",
        `/configs/${id}/revisions`,
      );
      return rows.map((r) => ({ version: r.version, createdAt: r.created_at }));
    },
    async rollbackConfig(pk: string, version: number): Promise<void> {
      const { id } = await request<{ id: string }>("GET", `/configs/by-item/${pk}`);
      await request<unknown>("POST", `/configs/${id}/rollback`, { version });
      // REV-271 : le cache dataset (5 min) porte l'ancien contenu ET l'ancienne
      // version — sans cette invalidation `onRestored` relirait l'état d'avant.
      base.invalidateDatasetCache(pk);
    },

    async getConfigRevision(pk: string, version: number): Promise<unknown> {
      const { id } = await request<{ id: string }>("GET", `/configs/by-item/${pk}`);
      const r = await request<{ config: unknown }>("GET", `/configs/${id}/revisions/${version}`);
      return r.config;
    },

    async createBookmarkItem(input: CreateBookmarkInput): Promise<Item> {
      const bookmark: BookmarkPayload = {
        appId: input.appId,
        pageId: input.pageId,
        timeRange: input.timeRange,
        extent: input.extent,
        crossFilter: input.crossFilter,
      };
      const config = { schemaVersion: CONFIG_SCHEMA_VERSION, kind: "bookmark", bookmark };
      const data = await request<{ id: string | number; kind: string; itemId: string | null }>(
        "POST",
        `/configs`,
        { title: input.title, config },
      );
      if (!data.itemId) throw new Error("createBookmarkItem: core returned no itemId");
      return {
        pk: String(data.itemId),
        resourceType: "bookmark",
        title: input.title,
        abstract: "",
        owner: input.owner,
        thumbnailUrl: null,
        date: "",
        configId: String(data.id),
        isPublished: false,
        license: "",
        language: "fr",
        // On vient de créer cet objet : on en est le propriétaire.
        permissions: OWNER_PERMISSIONS,
      };
    },

    async getBookmarkConfig(pk: string): Promise<BookmarkPayload> {
      const data = await request<{ config?: { bookmark?: BookmarkPayload } }>(
        "GET",
        `/configs/by-item/${pk}`,
      );
      if (!data.config?.bookmark)
        throw new Error("getBookmarkConfig: config has no bookmark payload");
      return data.config.bookmark;
    },
  };
}
