// SPDX-License-Identifier: Apache-2.0
// Marque blanche du tenant (T13 cœur, T14 shell) : GET/PUT/DELETE /v1/tenant/brand.
import { ApiError } from "../ApiError";
import type { ItemClient, TenantBrand } from "../types";
import type { ItemClientBase } from "../base";

type TenantBrandMethods = Pick<
  ItemClient,
  "getTenantBrand" | "saveTenantBrand" | "deleteTenantBrand"
>;

export function createTenantBrandMethods(base: ItemClientBase): TenantBrandMethods {
  const { request } = base;
  return {
    async getTenantBrand(): Promise<TenantBrand | null> {
      try {
        return await request<TenantBrand>("GET", "/tenant/brand");
      } catch (e) {
        if (e instanceof ApiError && e.status === 404) return null; // pas de marque : look par défaut
        throw e;
      }
    },

    async saveTenantBrand(brand: TenantBrand): Promise<TenantBrand> {
      return request<TenantBrand>("PUT", "/tenant/brand", brand);
    },

    async deleteTenantBrand(): Promise<void> {
      await request<void>("DELETE", "/tenant/brand");
    },
  };
}
