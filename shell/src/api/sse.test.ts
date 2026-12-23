// SPDX-License-Identifier: Apache-2.0
import { expect, it } from "vitest";
import { keepStreaming } from "./sse";

it("reconnecte, attend plus longtemps après chaque erreur, et repart de zéro après un événement", async () => {
  const ac = new AbortController();
  const waits: number[] = [];
  let calls = 0;
  await keepStreaming(
    (alive) => {
      calls += 1;
      if (calls <= 2) return Promise.reject(new Error("coupé"));
      if (calls === 3) alive();
      if (calls === 4) return Promise.reject(new Error("coupé"));
      if (calls === 5) ac.abort();
      return Promise.resolve();
    },
    ac.signal,
    (ms) => {
      waits.push(ms);
      return Promise.resolve();
    },
  );
  expect(waits).toEqual([10_000, 20_000, 1_000, 10_000, 1_000]);
});
