// SPDX-License-Identifier: Apache-2.0
// Parcours de démarrage (v0.5-F) : routes app.starter du cœur.
import type {
  CreatedItemRef,
  ItemClient,
  LoadedSample,
  PropagationReport,
  SampleInfo,
} from "../types";
import type { ItemClientBase } from "../base";

type StarterMethods = Pick<
  ItemClient,
  "listSamples" | "loadSample" | "instantiateTemplate" | "deriveDashboard" | "propagateSharing"
>;

export function createStarterMethods(base: ItemClientBase): StarterMethods {
  const { request } = base;
  return {
    async listSamples(): Promise<SampleInfo[]> {
      return request<SampleInfo[]>("GET", "/samples");
    },
    async loadSample(sampleId: string): Promise<LoadedSample> {
      return request<LoadedSample>("POST", `/samples/${encodeURIComponent(sampleId)}/load`);
    },
    async instantiateTemplate(templateId, body): Promise<CreatedItemRef> {
      return request<CreatedItemRef>(
        "POST",
        `/templates/${encodeURIComponent(templateId)}/instances`,
        body,
      );
    },
    async deriveDashboard(mapPk, body): Promise<CreatedItemRef> {
      return request<CreatedItemRef>(
        "POST",
        `/items/${encodeURIComponent(mapPk)}/derived-dashboard`,
        body,
      );
    },
    async propagateSharing(pk, preview): Promise<PropagationReport> {
      // Re-revue v0.5-F (I-B) : `preview` = aperçu exact par le cœur (dryRun, rien n'est écrit)
      // pour le partage proposé, pas encore enregistré.
      const path = `/items/${encodeURIComponent(pk)}/sharing/propagate`;
      return preview
        ? request<PropagationReport>("POST", `${path}?dryRun=true`, preview)
        : request<PropagationReport>("POST", path);
    },
  };
}
