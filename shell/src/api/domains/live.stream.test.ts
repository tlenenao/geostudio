// SPDX-License-Identifier: Apache-2.0
import { expect, it, vi } from "vitest";
import { createLiveMethods } from "./live";
import type { ItemClientBase } from "../base";

it("ouvre un seul flux pour les collections demandées et décode les versions", async () => {
  const enc = new TextEncoder();
  const chunks = [
    'retry: 5000\n\nevent: changes\ndata: {"versions": {"a": "1", "b": null}}\n\n: ping\n\n',
    'event: changes\ndata: {"versions": {"a": "2", "b": null}}\n\n',
  ];
  const body = new ReadableStream<Uint8Array>({
    start(c) {
      chunks.forEach((s) => {
        c.enqueue(enc.encode(s));
      });
      c.close();
    },
  });
  const authFetch = vi.fn().mockResolvedValue(new Response(body, { status: 200 }));
  const base = { coreUrl: "http://core/v1", authFetch } as unknown as ItemClientBase;
  const seen: Record<string, string | null>[] = [];
  await createLiveMethods(base).subscribeCollectionVersions(
    ["a", "b"],
    (v) => seen.push(v),
    new AbortController().signal,
  );
  expect(authFetch.mock.calls[0][0]).toBe("http://core/v1/live/collections?ids=a&ids=b");
  expect(seen).toEqual([
    { a: "1", b: null },
    { a: "2", b: null },
  ]);
});
