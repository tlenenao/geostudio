// SPDX-License-Identifier: Apache-2.0
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useItemClient as useItemClientInternal } from "../ItemClientProvider";
import { useToast } from "../../ui/kit/ToastProvider";
import { t } from "../../i18n";
import type { ReportSchedulePayload } from "../types";
import { qk } from "../queryKeys";

export function useCreateReportSchedule() {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  const { showToast } = useToast();
  return useMutation({
    mutationFn: (input: { title: string; owner: string; report: ReportSchedulePayload }) =>
      client.createReportScheduleItem(input),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: qk.items() });
      showToast(t("toast.reportScheduleCreated"));
    },
  });
}

export function useReportScheduleConfig(pk: string, options?: { enabled?: boolean }) {
  const client = useItemClientInternal();
  return useQuery({
    queryKey: qk.reportSchedule(pk),
    queryFn: () => client.getReportScheduleConfig(pk),
    enabled: options?.enabled ?? true,
  });
}

export function useSaveReportSchedule(pk: string) {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  const { showToast } = useToast();
  return useMutation({
    mutationFn: (payload: ReportSchedulePayload) => client.saveReportScheduleConfig(pk, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: qk.reportSchedule(pk) });
      showToast(t("toast.reportScheduleSaved"));
    },
  });
}
