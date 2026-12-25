// SPDX-License-Identifier: Apache-2.0
import { qk } from "@/api/queryKeys";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useItemClient as useItemClientInternal } from "../ItemClientProvider";

export function useApiKeys() {
  const client = useItemClientInternal();
  return useQuery({ queryKey: qk.apiKeys(), queryFn: () => client.listApiKeys() });
}

export function useCreateApiKey() {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (params: { name: string; expiresInDays: number; readOnly?: boolean }) =>
      client.createApiKey(params),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: qk.apiKeys() }),
  });
}

export function useRevokeApiKey() {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => client.revokeApiKey(id),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: qk.apiKeys() }),
  });
}
