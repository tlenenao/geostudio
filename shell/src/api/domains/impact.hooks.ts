// SPDX-License-Identifier: Apache-2.0
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useItemClient as useItemClientInternal } from "../ItemClientProvider";
import type { ImpactTarget } from "../types";

/** Vue d'impact (ARC4-F15) ; toujours rafraîchie à l'ouverture d'un dialogue de suppression. */
export function useImpact(target: ImpactTarget | null) {
  const client = useItemClientInternal();
  return useQuery({
    queryKey: ["impact", target?.type, target?.id],
    queryFn: () => client.getImpact(target as ImpactTarget),
    enabled: target !== null,
    staleTime: 0,
    gcTime: 0,
    retry: false,
  });
}

/** AUD-086 : lignée amont/aval d'un item. */
export function useLineage(itemId: string) {
  const client = useItemClientInternal();
  return useQuery({
    queryKey: ["lineage", itemId],
    queryFn: () => client.getLineage(itemId),
    retry: false,
  });
}

/** DEPS : analyse des dépendances d'un item (remplace useLineage sur la page d'item). */
export function useDependencies(itemId: string) {
  const client = useItemClientInternal();
  return useQuery({
    queryKey: ["dependencies", itemId],
    queryFn: () => client.getDependencies(itemId),
    retry: false,
  });
}

/** DEPS : correctifs confirmés ; le partage, l'item et sa config peuvent avoir changé. */
export function useApplyDependencyFixes(itemId: string) {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (fixIds: string[]) => client.applyDependencyFixes(itemId, fixIds),
    onSettled: () => {
      for (const key of [
        "dependencies",
        "lineage",
        "sharing",
        "collection-sharing",
        "item",
        "app",
        "map",
        "pipeline",
        "dataset",
      ])
        void queryClient.invalidateQueries({ queryKey: [key] });
    },
  });
}
