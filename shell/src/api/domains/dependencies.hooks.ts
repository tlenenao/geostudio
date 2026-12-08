// SPDX-License-Identifier: Apache-2.0
// Hors du barrel hooks.ts : importé seulement par le code chargé en lazy() (budget du chunk initial).
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useItemClient as useItemClientInternal } from "../ItemClientProvider";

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
