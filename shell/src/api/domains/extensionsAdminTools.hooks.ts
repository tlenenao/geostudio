// SPDX-License-Identifier: Apache-2.0
import { qk } from "@/api/queryKeys";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useItemClient as useItemClientInternal } from "../ItemClientProvider";
import type {
  AdminToolName,
  ExtensionCreateInput,
  ExtensionPatchInput,
  HarvestSourceCreateInput,
  HarvestSourcePatchInput,
} from "../types";

export function useActiveExtensions() {
  const client = useItemClientInternal();
  return useQuery({
    queryKey: qk.extensions(),
    // Optionnel : un ItemClient de test qui n'implémente pas encore la
    // méthode (mocks existants de AppBuilderPage.test.tsx/AppRuntimePage.test.tsx,
    // Partial<ItemClient>) résout silencieusement à [] plutôt que de faire
    // planter la query — CoreItemClient réel l'implémente toujours.
    queryFn: () => client.listActiveExtensions?.() ?? Promise.resolve([]),
  });
}

export function useAllExtensions(options?: { enabled?: boolean }) {
  const client = useItemClientInternal();
  return useQuery({
    queryKey: qk.extensions("all"),
    // Même garde défensive que useActiveExtensions ci-dessus, pour les mêmes
    // mocks de test (Partial<ItemClient>).
    queryFn: () => client.listAllExtensions?.() ?? Promise.resolve([]),
    enabled: options?.enabled ?? true,
  });
}

export function useSetExtensionEnabled() {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, enabled }: { id: string; enabled: boolean }) =>
      client.setExtensionEnabled(id, enabled),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: qk.extensions() });
    },
  });
}

export function useCreateExtension() {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: ExtensionCreateInput) => client.createExtension(input),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: qk.extensions() });
    },
  });
}

export function useUpdateExtension() {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, patch }: { id: string; patch: ExtensionPatchInput }) =>
      client.updateExtension(id, patch),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: qk.extensions() });
    },
  });
}

export function useDeleteExtension() {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => client.deleteExtension(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: qk.extensions() });
    },
  });
}

export function useLaunchAdminTool() {
  const client = useItemClientInternal();
  return useMutation({
    mutationFn: (tool: AdminToolName) => client.launchAdminTool(tool),
  });
}

export function useInstanceStatus(options?: { enabled?: boolean }) {
  const client = useItemClientInternal();
  return useQuery({
    queryKey: ["instance-status"],
    queryFn: () => client.getInstanceStatus(),
    enabled: options?.enabled ?? true,
    refetchInterval: 30_000,
  });
}

export function useHarvestSourceRecords(id: string, options?: { limit?: number }) {
  const client = useItemClientInternal();
  return useQuery({
    // limit dans la clé : « Charger plus » déclenche un vrai fetch.
    queryKey: ["harvest-source-records", id, options?.limit],
    queryFn: () => client.listHarvestSourceRecords(id, { limit: options?.limit }),
    placeholderData: keepPreviousData,
  });
}

export function useHarvestSources(options?: { enabled?: boolean }) {
  const client = useItemClientInternal();
  return useQuery({
    queryKey: qk.harvestSources(),
    queryFn: () => client.listHarvestSources(),
    enabled: options?.enabled ?? true,
  });
}

export function useCreateHarvestSource() {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: HarvestSourceCreateInput) => client.createHarvestSource(input),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: qk.harvestSources() });
    },
  });
}

export function useUpdateHarvestSource(id: string) {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (patch: HarvestSourcePatchInput) => client.updateHarvestSource(id, patch),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: qk.harvestSources() });
    },
  });
}

export function useDeleteHarvestSource() {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => client.deleteHarvestSource(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: qk.harvestSources() });
    },
  });
}

export function useRunHarvestSource() {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => client.runHarvestSource(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: qk.harvestSources() });
    },
  });
}
