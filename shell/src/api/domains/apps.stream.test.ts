// SPDX-License-Identifier: Apache-2.0
import { http, HttpResponse } from "msw";
import { expect, test, vi } from "vitest";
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

test("un événement error devient une erreur avec son statut", async () => {
  server.use(
    http.post("https://core.test/v1/copilot/turn/stream", () =>
      sse(['event: error\ndata: {"status": 503, "detail": "non configuré"}\n\n']),
    ),
  );
  await expect(mk().copilotTurn(undefined, body, vi.fn())).rejects.toMatchObject({ status: 503 });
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
  await expect(p).rejects.toBeDefined();
});
