// SPDX-License-Identifier: Apache-2.0
// Q09 : découpe SSE testée directement (jusqu'ici seulement à travers le copilote).
import { expect, test } from "vitest";
import { takeSseEvents } from "./sse";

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
