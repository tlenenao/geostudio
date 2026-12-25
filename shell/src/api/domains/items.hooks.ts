// SPDX-License-Identifier: Apache-2.0
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useItemClient as useItemClientInternal } from "../ItemClientProvider";
import type {
  CreateBookmarkInput,
  CreateKind,
  Item,
  ItemFacets,
  ItemPage,
  ListItemsParams,
  Sharing,
  UpdatePatch,
} from "../types";
import { qk } from "../queryKeys";

export function useItems(params: ListItemsParams, opts?: { enabled?: boolean }) {
  const client = useItemClientInternal();
  return useQuery({
    queryKey: qk.items(params),
    queryFn: () => client.listItems(params),
    placeholderData: keepPreviousData,
    enabled: opts?.enabled ?? true,
  });
}

/** Item publié et sa configuration, lus en parallèle : le cœur vérifie la publication sur chacune
 *  des deux routes. La route les demande dès qu'elle est connue, la page les relit du cache. */
export function usePublicItem(pk: string) {
  const client = useItemClientInternal();
  const itemQuery = useQuery({
    queryKey: qk.publicItem(pk),
    queryFn: () => client.getPublicItem(pk),
    retry: false,
    staleTime: 30_000, // la page se monte après la route : ne pas tout relire
  });
  const configQuery = useQuery({
    queryKey: qk.publicItemConfig(pk),
    queryFn: () => client.getPublicAppConfig(pk),
    retry: false,
    staleTime: 30_000,
  });
  return { itemQuery, configQuery };
}

export function useItemFacets(
  params: Pick<ListItemsParams, "q" | "type" | "scope" | "owner">,
  opts?: { enabled?: boolean },
) {
  const client = useItemClientInternal();
  return useQuery<ItemFacets>({
    queryKey: qk.itemFacets(params),
    queryFn: () => client.getItemFacets(params),
    placeholderData: keepPreviousData,
    enabled: opts?.enabled ?? true,
  });
}

export function useItem(pk: string, options?: { enabled?: boolean }) {
  const client = useItemClientInternal();
  return useQuery({
    queryKey: qk.item(pk),
    queryFn: () => client.getItem(pk),
    enabled: options?.enabled ?? true,
  });
}

export function useInstanceInfo() {
  const client = useItemClientInternal();
  return useQuery({
    queryKey: qk.instance(),
    // Garde défensive identique à useActiveExtensions ci-dessous : un
    // ItemClient de test qui n'implémente pas encore la méthode (mocks
    // Partial<ItemClient>) résout silencieusement à { readOnly: false }
    // plutôt que de planter la query. Une vraie panne réseau laisse `data`
    // undefined (react-query), et chaque appelant traite ça en fail-open
    // via `?.readOnly === true` — jamais un faux positif "lecture seule".
    // Même garde défensive pour etlEnabled que pour readOnly ci-dessus
    // (SP-15b) : un ItemClient de test qui ne l'implémente pas encore
    // résout silencieusement à false plutôt que de planter la query.
    queryFn: () =>
      client.getInstanceInfo?.() ??
      Promise.resolve({ readOnly: false, etlEnabled: false, exportEnabled: false }),
  });
}

// B06 (plan C0) : catalogue de manifestes, chargé une fois par AppRenderer. Client sans la
// méthode (partiel, test) -> catalogue vide ; panne -> data undefined : runtime inchangé.
export function useWidgetManifests() {
  const client = useItemClientInternal();
  return useQuery({
    queryKey: qk.widgetManifests(),
    queryFn: () => client.getWidgetManifests?.() ?? Promise.resolve({}),
  });
}

export function useCreateItem() {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: {
      kind: CreateKind;
      title: string;
      owner: string;
      templateId?: string;
      slug?: string;
      bindings?: Record<string, string>;
    }) => client.createConfigItem(input),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: qk.items() });
    },
  });
}

export function useDeleteItem() {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (pk: string) => client.deleteItem(pk),
    onMutate: async (pk: string) => {
      await queryClient.cancelQueries({ queryKey: qk.items() });
      const previous = queryClient.getQueriesData<ItemPage>({ queryKey: qk.items() });
      queryClient.setQueriesData<ItemPage>({ queryKey: qk.items() }, (old) => {
        if (!old) return old;
        const items = old.items.filter((i) => i.pk !== pk);
        // Only decrement total on the page that actually contained the item.
        const removed = old.items.length - items.length;
        return { ...old, items, total: old.total - removed };
      });
      return { previous };
    },
    onError: (_err, _pk, ctx) => {
      ctx?.previous.forEach(([key, data]) => queryClient.setQueryData(key, data));
    },
    onSettled: (_data, _err, pk) => {
      void queryClient.invalidateQueries({ queryKey: qk.items() });
      void queryClient.invalidateQueries({ queryKey: qk.item(pk) });
    },
  });
}

export function useUpdateItem(pk: string) {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (patch: UpdatePatch) => client.updateItem(pk, patch),
    onMutate: async (patch: UpdatePatch) => {
      await queryClient.cancelQueries({ queryKey: qk.item(pk) });
      await queryClient.cancelQueries({ queryKey: qk.items() });
      const prevItem = queryClient.getQueryData<Item>(qk.item(pk));
      const prevLists = queryClient.getQueriesData<ItemPage>({ queryKey: qk.items() });
      const merge = (i: Item): Item => ({
        ...i,
        ...(patch.title !== undefined ? { title: patch.title } : {}),
        ...(patch.abstract !== undefined ? { abstract: patch.abstract } : {}),
      });
      queryClient.setQueryData<Item>(qk.item(pk), (old) => (old ? merge(old) : old));
      queryClient.setQueriesData<ItemPage>({ queryKey: qk.items() }, (old) =>
        old ? { ...old, items: old.items.map((i) => (i.pk === pk ? merge(i) : i)) } : old,
      );
      return { prevItem, prevLists };
    },
    onError: (_err, _patch, ctx) => {
      if (ctx) {
        queryClient.setQueryData(qk.item(pk), ctx.prevItem);
        ctx.prevLists.forEach(([key, data]) => queryClient.setQueryData(key, data));
      }
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: qk.item(pk) });
      void queryClient.invalidateQueries({ queryKey: qk.items() });
    },
  });
}

export function useUploadThumbnail(pk: string) {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (file: File) => client.uploadThumbnail(pk, file),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: qk.item(pk) });
      void queryClient.invalidateQueries({ queryKey: qk.items() });
    },
  });
}

export function useGroups(options?: { enabled?: boolean; q?: string }) {
  const client = useItemClientInternal();
  return useQuery({
    queryKey: qk.groups(options?.q ?? ""),
    queryFn: () => client.listGroups(options?.q),
    enabled: options?.enabled ?? true,
  });
}

export function useCreateGroup() {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (name: string) => client.createGroup(name),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: qk.groups() });
    },
  });
}

export function useAddGroupMember() {
  const client = useItemClientInternal();
  return useMutation({
    mutationFn: ({ groupId, userId }: { groupId: string; userId: string }) =>
      client.addGroupMember(groupId, userId),
  });
}

export function useGroupMembers(groupId: string, options?: { enabled?: boolean }) {
  const client = useItemClientInternal();
  return useQuery({
    queryKey: qk.groupMembers(groupId),
    queryFn: () => client.listGroupMembers(groupId),
    enabled: options?.enabled ?? true,
  });
}

export function useRemoveGroupMember(groupId: string) {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (userId: string) => client.removeGroupMember(groupId, userId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: qk.groupMembers(groupId) });
    },
  });
}

export function useRenameGroup(groupId: string) {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (name: string) => client.renameGroup(groupId, name),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: qk.groups() });
    },
  });
}

export function useDeleteGroup(groupId: string) {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => client.deleteGroup(groupId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: qk.groups() });
      void queryClient.invalidateQueries({ queryKey: qk.sharing() });
    },
  });
}

export function useGroupClaimMappings() {
  const client = useItemClientInternal();
  return useQuery({
    queryKey: qk.groupClaimMappings(),
    queryFn: () => client.listGroupClaimMappings(),
  });
}

export function useCreateGroupClaimMapping() {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (v: { groupId: string; claimValue: string }) =>
      client.createGroupClaimMapping(v.groupId, v.claimValue),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: qk.groupClaimMappings() }),
  });
}

export function useDeleteGroupClaimMapping() {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (mappingId: string) => client.deleteGroupClaimMapping(mappingId),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: qk.groupClaimMappings() }),
  });
}

/** Annuaire restreint (j13-005) : actif dès 2 caractères saisis. */
export function useUserDirectory(q: string) {
  const client = useItemClientInternal();
  return useQuery({
    queryKey: qk.userDirectory(q),
    queryFn: () => client.searchUserDirectory(q),
    enabled: q.trim().length >= 2,
  });
}

export function useSharing(pk: string, options?: { enabled?: boolean }) {
  const client = useItemClientInternal();
  return useQuery({
    queryKey: qk.sharing(pk),
    queryFn: () => client.getSharing(pk),
    enabled: options?.enabled ?? true,
  });
}

export function useSetSharing(pk: string) {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (sharing: Sharing) => client.setSharing(pk, sharing),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: qk.sharing(pk) });
      void queryClient.invalidateQueries({ queryKey: qk.dependencies() });
      void queryClient.invalidateQueries({ queryKey: qk.items() });
    },
  });
}

export function useShareLinks(itemId: string, options?: { enabled?: boolean }) {
  const client = useItemClientInternal();
  return useQuery({
    queryKey: qk.shareLinks(itemId),
    queryFn: () => client.listShareLinks(itemId),
    enabled: options?.enabled ?? true,
  });
}

export function useCreateShareLink(itemId: string) {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (v: { ttlDays: number; allowedOrigins?: string[] }) =>
      client.createShareLink(itemId, v.ttlDays, v.allowedOrigins),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: qk.shareLinks(itemId) });
    },
  });
}

export function useRevokeShareLink(itemId: string) {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (linkId: string) => client.revokeShareLink(itemId, linkId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: qk.shareLinks(itemId) });
    },
  });
}

export function useCreateBookmark() {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: CreateBookmarkInput) => client.createBookmarkItem(input),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: qk.items() });
    },
  });
}

export function useMetadataCatalog() {
  const client = useItemClientInternal();
  return useQuery({
    queryKey: qk.metadataCatalog(),
    queryFn: () => client.getMetadataCatalog(),
    staleTime: Infinity, // catalogue statique côté cœur, jamais invalidé
  });
}
