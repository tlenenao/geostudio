// SPDX-License-Identifier: Apache-2.0
import { qk } from "@/api/queryKeys";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useItemClient as useItemClientInternal } from "../ItemClientProvider";
import type { SecretPayload } from "../types";

export function useListSecrets() {
  const client = useItemClientInternal();
  return useQuery({ queryKey: qk.secrets(), queryFn: () => client.listSecrets() });
}

export function useCreateSecret() {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: { name: string; payload: SecretPayload }) => client.createSecret(input),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: qk.secrets() }),
  });
}

export function useUpdateSecret() {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: { id: string; payload: SecretPayload }) =>
      client.updateSecret(input.id, input.payload),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: qk.secrets() }),
  });
}

export function useDeleteSecret() {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => client.deleteSecret(id),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: qk.secrets() }),
  });
}
