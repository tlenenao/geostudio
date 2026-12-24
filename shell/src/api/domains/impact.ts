// SPDX-License-Identifier: Apache-2.0
import type {
  DependencyFixResult,
  DependencyReport,
  Impact,
  ImpactTarget,
  ItemClient,
  Lineage,
} from "../types";
import type { ItemClientBase } from "../base";

type ImpactMethods = Pick<
  ItemClient,
  "getImpact" | "getLineage" | "getDependencies" | "applyDependencyFixes"
>;

const depsPath = (id: string) => `/items/${encodeURIComponent(id)}/dependencies`;

export function createImpactMethods(base: ItemClientBase): ImpactMethods {
  const { request } = base;
  return {
    async getImpact(target: ImpactTarget): Promise<Impact> {
      const root = target.type === "collection" ? "collections" : "items";
      return request<Impact>("GET", `/${root}/${encodeURIComponent(target.id)}/impact`);
    },
    async getLineage(itemId: string): Promise<Lineage> {
      return request<Lineage>("GET", `/items/${encodeURIComponent(itemId)}/lineage`);
    },
    async getDependencies(
      itemId: string,
      opts?: { audience?: "anonymous" },
    ): Promise<DependencyReport> {
      // REV-500 : audience anonyme simulée (« et si je publiais ? »), lecture seule.
      const query = opts?.audience ? `?audience=${opts.audience}` : "";
      return request<DependencyReport>("GET", `${depsPath(itemId)}${query}`);
    },
    async applyDependencyFixes(itemId: string, fixIds: string[]): Promise<DependencyFixResult> {
      return request<DependencyFixResult>("POST", `${depsPath(itemId)}/fixes`, { fixIds });
    },
  };
}
