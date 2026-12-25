// SPDX-License-Identifier: Apache-2.0
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useItemClient as useItemClientInternal } from "../ItemClientProvider";
import { qk } from "../queryKeys";

export function useSamples(enabled = true) {
  const client = useItemClientInternal();
  return useQuery({ queryKey: qk.samples(), queryFn: () => client.listSamples(), enabled });
}

export function useLoadSample() {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (sampleId: string) => client.loadSample(sampleId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: qk.samples() });
      void queryClient.invalidateQueries({ queryKey: qk.items() });
    },
  });
}

export function useInstantiateTemplate() {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: {
      templateId: string;
      title: string;
      withSample: boolean;
      slug?: string;
    }) =>
      client.instantiateTemplate(input.templateId, {
        title: input.title,
        withSample: input.withSample,
        ...(input.slug ? { slug: input.slug } : {}),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: qk.samples() });
      void queryClient.invalidateQueries({ queryKey: qk.items() });
    },
  });
}

export function useDeriveDashboard() {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: { mapPk: string; title?: string }) =>
      client.deriveDashboard(input.mapPk, input.title ? { title: input.title } : {}),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: qk.items() }),
  });
}
