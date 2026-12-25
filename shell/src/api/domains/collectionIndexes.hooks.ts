// SPDX-License-Identifier: Apache-2.0
// GEO-08 : index d'attribut déclaratifs. Non réexporté par `api/hooks` : son seul consommateur
// (onglet Index de l'éditeur de collection) l'importe directement, hors charge initiale (SHELL-02).
import { qk } from "@/api/queryKeys";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useItemClient as useItemClientInternal } from "../ItemClientProvider";
import type { CollectionIndexKind } from "../types";

const INDEX_BUSY = new Set(["pending", "building", "dropping"]);

export function useCollectionIndexes(collectionId: string) {
  const client = useItemClientInternal();
  return useQuery({
    queryKey: qk.collectionIndexes(collectionId),
    queryFn: () => client.listCollectionIndexes(collectionId),
    retry: false, // 403 = pas administrateur de collections : section masquée
    // Sondage tant qu'une construction/suppression est en cours ; react-query l'arrête au démontage.
    refetchInterval: (q) => (q.state.data?.some((i) => INDEX_BUSY.has(i.status)) ? 3000 : false),
  });
}

export function useCreateCollectionIndex(collectionId: string) {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: { field: string; kind: CollectionIndexKind }) =>
      client.createCollectionIndex(collectionId, input),
    onSuccess: () =>
      void queryClient.invalidateQueries({ queryKey: qk.collectionIndexes(collectionId) }),
  });
}

export function useDeleteCollectionIndex(collectionId: string) {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (indexId: string) => client.deleteCollectionIndex(collectionId, indexId),
    onSuccess: () =>
      void queryClient.invalidateQueries({ queryKey: qk.collectionIndexes(collectionId) }),
  });
}
