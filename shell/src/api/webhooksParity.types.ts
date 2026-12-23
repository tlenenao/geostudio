// SPDX-License-Identifier: Apache-2.0
// SHELL-09 : parité des DTO des webhooks sortants (X04).
import type { components, operations } from "./generated/core-schema";
import type { OutboundWebhook, WebhookDelivery, WebhookDeliveryStatus } from "./types";

type G = components["schemas"];
type Received<_Shell, _Core extends _Shell> = true;
type Equal<A, B> = [A] extends [B] ? ([B] extends [A] ? true : false) : false;
type AssertTrue<_T extends true> = true;
type StatusParam = NonNullable<
  NonNullable<
    operations["list_deliveries_v1_webhooks__webhook_id__deliveries_get"]["parameters"]["query"]
  >["status"]
>;

export type _OutboundWebhook = Received<OutboundWebhook, G["WebhookRead"]>;
export type _WebhookDelivery = Received<WebhookDelivery, G["DeliveryRead"]>;
export type _WebhookDeliveryStatus = AssertTrue<Equal<WebhookDeliveryStatus, StatusParam>>;
