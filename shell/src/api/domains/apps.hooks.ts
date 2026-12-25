// SPDX-License-Identifier: Apache-2.0
import { qk } from "@/api/queryKeys";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useItemClient as useItemClientInternal } from "../ItemClientProvider";
import { useToast } from "../../ui/kit/ToastProvider";
import { t } from "../../i18n";
import type { AppConfig } from "../types";

export function useAppConfig(pk: string, options?: { enabled?: boolean; mode?: "runtime" }) {
  const client = useItemClientInternal();
  return useQuery({
    queryKey: qk.app(pk, options?.mode),
    queryFn: () => client.getAppConfig(pk, options?.mode),
    enabled: options?.enabled ?? true,
  });
}

export function useSaveApp(pk: string) {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  const { showToast } = useToast();
  return useMutation({
    mutationFn: (config: AppConfig) => client.saveAppConfig(pk, config),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: qk.app(pk) });
      showToast(t("toast.appSaved"));
    },
  });
}
