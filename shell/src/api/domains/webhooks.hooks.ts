// SPDX-License-Identifier: Apache-2.0
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useItemClient as useItemClientInternal } from "../ItemClientProvider";
import { qk } from "../queryKeys";
import type { WebhookDeliveryStatus } from "../types";

export function useWebhooks() {
  const client = useItemClientInternal();
  return useQuery({ queryKey: qk.webhooks(), queryFn: () => client.listWebhooks() });
}

export function useWebhookDeliveries(webhookId: string, status?: WebhookDeliveryStatus) {
  const client = useItemClientInternal();
  return useQuery({
    queryKey: qk.webhookDeliveries(webhookId, status ?? "all"),
    queryFn: () => client.listWebhookDeliveries(webhookId, status),
  });
}

export function useReplayWebhookDelivery(webhookId: string) {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (deliveryId: string) => client.replayWebhookDelivery(webhookId, deliveryId),
    onSuccess: () =>
      void queryClient.invalidateQueries({ queryKey: qk.webhookDeliveries(webhookId) }),
  });
}

export function useRotateWebhookSecret(webhookId: string) {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: { secretName: string; graceHours: number }) =>
      client.rotateWebhookSecret(webhookId, input),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: qk.webhooks() }),
  });
}
