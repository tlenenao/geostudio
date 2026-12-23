// SPDX-License-Identifier: Apache-2.0
import type { ItemClient, WebhookDeliveryStatus } from "../types";
import type { ItemClientBase } from "../base";

type WebhooksMethods = Pick<
  ItemClient,
  "listWebhooks" | "listWebhookDeliveries" | "replayWebhookDelivery" | "rotateWebhookSecret"
>;

export function createWebhooksMethods(base: ItemClientBase): WebhooksMethods {
  const { request } = base;
  return {
    listWebhooks: () => request("GET", "/webhooks"),
    listWebhookDeliveries: (id: string, status?: WebhookDeliveryStatus) =>
      request(
        "GET",
        `/webhooks/${encodeURIComponent(id)}/deliveries${status ? `?status=${status}` : ""}`,
      ),
    replayWebhookDelivery: async (id: string, deliveryId: string) => {
      await request(
        "POST",
        `/webhooks/${encodeURIComponent(id)}/deliveries/${encodeURIComponent(deliveryId)}/replay`,
      );
    },
    rotateWebhookSecret: (id: string, input: { secretName: string; graceHours: number }) =>
      request("POST", `/webhooks/${encodeURIComponent(id)}/rotate-secret`, input),
  };
}
