// SPDX-License-Identifier: Apache-2.0
import type {
  InstanceInfo,
  ItemClient,
  Me,
  PrivilegeCatalogEntry,
  PurgeReceipt,
  Role,
  RoleCreateInput,
  RolePatchInput,
  RoleSummary,
  UserSummary,
} from "../types";
import type { ItemClientBase } from "../base";

type IdentityMethods = Pick<
  ItemClient,
  | "getMe"
  | "getPrivilegeCatalog"
  | "listRoles"
  | "createRole"
  | "updateRole"
  | "deleteRole"
  | "listUsers"
  | "updateUserRole"
  | "eraseUser"
  | "disableUser"
  | "enableUser"
  | "requestTenantPurge"
  | "getPurgeStatus"
>;

export function createIdentityMethods(base: ItemClientBase): IdentityMethods {
  const { request } = base;
  return {
    async getMe(): Promise<Me> {
      const data = await request<{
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
        capabilities: InstanceInfo;
      }>("GET", `/me`);
      return {
        id: data.id,
        tenantId: data.tenantId,
        tenantSlug: data.tenantSlug,
        username: data.username,
        email: data.email,
        firstName: data.firstName,
        lastName: data.lastName,
        role: data.role,
        privileges: data.privileges,
        version: data.version,
        capabilities: data.capabilities,
      };
    },

    async getPrivilegeCatalog(): Promise<PrivilegeCatalogEntry[]> {
      return request<PrivilegeCatalogEntry[]>("GET", "/roles/catalog");
    },

    async listRoles(): Promise<Role[]> {
      return request<Role[]>("GET", "/roles");
    },

    async createRole(input: RoleCreateInput): Promise<Role> {
      return request<Role>("POST", "/roles", input);
    },

    async updateRole(id: string, patch: RolePatchInput): Promise<Role> {
      return request<Role>("PATCH", `/roles/${id}`, patch);
    },

    async deleteRole(id: string): Promise<void> {
      await request<void>("DELETE", `/roles/${id}`);
    },

    async listUsers(params: {
      page: number;
      pageSize: number;
      q?: string;
    }): Promise<{ users: UserSummary[]; total: number }> {
      const query = new URLSearchParams({
        page: String(params.page),
        pageSize: String(params.pageSize),
      });
      if (params.q) query.set("q", params.q);
      return request<{ users: UserSummary[]; total: number }>("GET", `/users?${query.toString()}`);
    },

    async updateUserRole(id: string, roleId: string): Promise<UserSummary> {
      return request<UserSummary>("PATCH", `/users/${id}`, { roleId });
    },

    async eraseUser(userId: string, confirmUsername: string): Promise<void> {
      await request<void>("POST", `/compliance/users/${userId}/erase`, { confirmUsername });
    },

    async disableUser(userId: string): Promise<void> {
      await request<void>("POST", `/compliance/users/${userId}/disable`);
    },

    async enableUser(userId: string): Promise<void> {
      await request<void>("POST", `/compliance/users/${userId}/enable`);
    },

    async requestTenantPurge(tenantId: string, confirmSlug: string): Promise<{ jobId: string }> {
      return request<{ jobId: string }>("POST", `/compliance/tenants/${tenantId}/purge`, {
        confirmSlug,
      });
    },

    async getPurgeStatus(purgeId: string): Promise<PurgeReceipt | null> {
      // 202 (encore en cours) et 200 (terminé) partagent le même chemin
      // "réponse ok" côté fetch (Response.ok couvre tout 2xx) : un reçu réel
      // porte "id" ; un reçu `pending`/`running` (202, REV-364 f) ou le corps
      // d'un id inconnu valent « pas encore terminé » (null).
      const data = await request<Record<string, unknown>>("GET", `/compliance/purges/${purgeId}`);
      if (!("id" in data) || data.status === "pending" || data.status === "running") return null;
      return data as unknown as PurgeReceipt;
    },
  };
}
