// SPDX-License-Identifier: Apache-2.0
// Q07 : client de test partagé par les fichiers itemClient.*.test.ts.
import { Blob as NodeBlob } from "node:buffer";
import { createItemClient } from "../api/itemClient";

// jsdom's Blob shim (used by this test environment) has no .text()/.arrayBuffer();
// Node's own Blob (from node:buffer) does — swap it in so exportDataSource tests
// can read the fetched blob's content. No effect in real browsers.
if (typeof (globalThis.Blob?.prototype as { text?: unknown } | undefined)?.text !== "function") {
  (globalThis as unknown as { Blob: typeof Blob }).Blob = NodeBlob as unknown as typeof Blob;
}

export function makeClient(token: string | undefined = "test-token") {
  return createItemClient({
    coreUrl: "https://core.test",
    getToken: () => token,
  });
}

export function makeClientWithShareToken(shareToken: string | undefined) {
  return createItemClient({
    coreUrl: "https://core.test",
    getToken: () => undefined,
    getShareLinkToken: () => shareToken,
  });
}
