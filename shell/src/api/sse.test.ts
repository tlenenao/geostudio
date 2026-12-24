// SPDX-License-Identifier: Apache-2.0
// Q09 : découpe SSE testée directement (jusqu'ici seulement à travers le copilote).
import { expect, it, test } from "vitest";
import { keepStreaming, takeSseEvents } from "./sse";

test("événements complets, \\r\\n, data multi-lignes, commentaires et champs inconnus ignorés", () => {
  const { events, rest } = takeSseEvents(
    ": ping\r\nevent: op\r\ndata: a\r\ndata:b\r\nid: 7\r\n\r\ndata\n\nevent: vide\n\ndata: en cours",
  );
  expect(events).toEqual([
    { event: "op", data: "a\nb" },
    { event: "message", data: "" },
  ]);
  expect(rest).toBe("data: en cours");
});

test("tampon vide : rien, reste vide", () => {
  expect(takeSseEvents("")).toEqual({ events: [], rest: "" });
});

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

it("coupure provoquée par l'abandon : sortie immédiate, sans attente de reconnexion", async () => {
  const ac = new AbortController();
  const waits: number[] = [];
  let calls = 0;
  await keepStreaming(
    () => {
      calls += 1;
      ac.abort(); // le fetch abandonné rejette : ce n'est pas une panne à temporiser
      return Promise.reject(new DOMException("aborted", "AbortError"));
    },
    ac.signal,
    (ms) => {
      waits.push(ms);
      return Promise.resolve();
    },
  );
  expect(calls).toBe(1);
  expect(waits).toEqual([]);
});
