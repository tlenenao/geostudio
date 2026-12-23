// SPDX-License-Identifier: Apache-2.0
import { http, HttpResponse } from "msw";
import { expect, test, vi } from "vitest";
import { ApiError } from "../ApiError";
import { CoreUnreachableError } from "../CoreUnreachableError";
import { createItemClient } from "../itemClient";
import { server } from "../../test/msw/server";

const sse = (frames: string[]) =>
  new HttpResponse(frames.join(""), { headers: { "Content-Type": "text/event-stream" } });
const body = { message: "x", history: [], mcpToken: "m", currentConfig: {}, clientTools: [] };
const mk = () => createItemClient({ coreUrl: "https://core.test", getToken: () => "t" });

test("GEO-19 : les étapes arrivent avant le résultat", async () => {
  server.use(
    http.post("https://core.test/v1/copilot/turn/stream", () =>
      sse([
        ": keepalive\n\n",
        'event: step\ndata: {"tool": "search_catalog"}\n\n',
        'event: result\ndata: {"reply": "Trouvé", "clientOps": []}\n\n',
      ]),
    ),
  );
  const onStep = vi.fn();
  const result = await mk().copilotTurn(undefined, body, onStep);
  expect(onStep).toHaveBeenCalledWith("search_catalog");
  expect(result.reply).toBe("Trouvé");
});

test("REV-543 : les jetons du texte sont relayés avant le résultat", async () => {
  server.use(
    http.post("https://core.test/v1/copilot/turn/stream", () =>
      sse([
        'event: token\ndata: {"text": "Voici "}\n\n',
        'event: token\ndata: {"text": "tout."}\n\n',
        'event: result\ndata: {"reply": "Voici tout.", "clientOps": []}\n\n',
      ]),
    ),
  );
  const onToken = vi.fn();
  const result = await mk().copilotTurn(undefined, body, vi.fn(), undefined, onToken);
  expect(onToken.mock.calls).toEqual([["Voici "], ["tout."]]);
  expect(result.reply).toBe("Voici tout.");
});

test("un événement error devient une erreur avec son statut", async () => {
  server.use(
    http.post("https://core.test/v1/copilot/turn/stream", () =>
      sse(['event: error\ndata: {"status": 503, "detail": "non configuré"}\n\n']),
    ),
  );
  await expect(mk().copilotTurn(undefined, body, vi.fn())).rejects.toMatchObject({ status: 503 });
});

test("l'erreur du flux reprend le code et le Retry-After du cœur", async () => {
  server.use(
    http.post("https://core.test/v1/copilot/turn/stream", () =>
      sse([
        'event: error\ndata: {"status": 429, "detail": "quota", "code": "llm_quota_exceeded", "retryAfter": 30}\n\n',
      ]),
    ),
  );
  const err = await mk()
    .copilotTurn(undefined, body, vi.fn())
    .catch((e: unknown) => e);
  expect(err).toBeInstanceOf(ApiError);
  expect(err).toMatchObject({ status: 429, code: "llm_quota_exceeded", retryAfter: 30 });
});

test("SSE : fins de ligne \\r\\n", async () => {
  server.use(
    http.post("https://core.test/v1/copilot/turn/stream", () =>
      sse([
        'event: step\r\ndata: {"tool": "t1"}\r\n\r',
        '\nevent: result\r\ndata: {"reply": "ok", "clientOps": []}\r\n\r\n',
      ]),
    ),
  );
  const onStep = vi.fn();
  expect((await mk().copilotTurn(undefined, body, onStep)).reply).toBe("ok");
  expect(onStep).toHaveBeenCalledWith("t1");
});

test("SSE : « data: » sans espace", async () => {
  server.use(
    http.post("https://core.test/v1/copilot/turn/stream", () =>
      sse(['event:result\ndata:{"reply": "collé", "clientOps": []}\n\n']),
    ),
  );
  expect((await mk().copilotTurn(undefined, body, vi.fn())).reply).toBe("collé");
});

test("SSE : data sur plusieurs lignes", async () => {
  server.use(
    http.post("https://core.test/v1/copilot/turn/stream", () =>
      sse(['event: result\ndata: {"reply": "multi",\ndata:  "clientOps": []}\n\n']),
    ),
  );
  expect((await mk().copilotTurn(undefined, body, vi.fn())).reply).toBe("multi");
});

test("route de flux absente (404) : repli sur la route non-flux", async () => {
  server.use(
    http.post(
      "https://core.test/v1/copilot/turn/stream",
      () => new HttpResponse(null, { status: 404 }),
    ),
    http.post("https://core.test/v1/copilot/turn", () =>
      HttpResponse.json({ reply: "repli", clientOps: [] }),
    ),
  );
  const onStep = vi.fn();
  expect((await mk().copilotTurn(undefined, body, onStep)).reply).toBe("repli");
  expect(onStep).not.toHaveBeenCalled();
});

test("le signal d'annulation interrompt le flux", async () => {
  server.use(http.post("https://core.test/v1/copilot/turn/stream", () => new Promise(() => {})));
  const ac = new AbortController();
  const p = mk().copilotTurn(undefined, body, vi.fn(), ac.signal);
  ac.abort();
  const err = await p.catch((e: unknown) => e);
  expect(err).toBeInstanceOf(CoreUnreachableError);
  expect((err as CoreUnreachableError).cause).toMatchObject({ name: "AbortError" });
});
