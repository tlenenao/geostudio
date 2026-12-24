// SPDX-License-Identifier: Apache-2.0
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useItemClient as useItemClientInternal } from "../ItemClientProvider";
import type { TenantBrand } from "../types";

const KEY = ["tenant-brand"];

export function useTenantBrand() {
  const client = useItemClientInternal();
  return useQuery({ queryKey: KEY, queryFn: () => client.getTenantBrand() });
}

export function useSaveTenantBrand() {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (brand: TenantBrand) => client.saveTenantBrand(brand),
    onSuccess: (saved) => queryClient.setQueryData(KEY, saved),
  });
}

export function useDeleteTenantBrand() {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => client.deleteTenantBrand(),
    onSuccess: () => queryClient.setQueryData(KEY, null),
  });
}
