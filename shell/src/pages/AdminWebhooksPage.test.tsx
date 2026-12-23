// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { http, HttpResponse } from "msw";
import { server } from "../test/msw/server";
import { createItemClient } from "../api/itemClient";
import { ItemClientProvider } from "../api/ItemClientProvider";
import { AdminWebhooksPage } from "./AdminWebhooksPage";

// jsdom n'implémente pas window.matchMedia (piège n°10) : TriptychLayout l'appelle.
beforeEach(() =>
  vi.stubGlobal(
    "matchMedia",
    vi.fn().mockReturnValue({ matches: false, addEventListener() {}, removeEventListener() {} }),
  ),
);
afterEach(() => vi.unstubAllGlobals());

const CORE = "https://core.test/v1";
const HOOK = {
  id: "h1",
  url: "https://hook.example.test/in",
  eventTypes: ["item.created"],
  secretName: "sig",
  previousSecretName: null,
  previousSecretExpiresAt: null,
  enabled: true,
  consecutiveFailures: 0,
  disabledReason: null,
  createdAt: "2026-12-01T00:00:00+00:00",
};
const delivery = (id: string, status: string) => ({
  id,
  eventType: "item.created",
  payload: { event: "item.created", itemId: `item-${id}` },
  status,
  attempts: 3,
  lastError: status === "failed" ? "livraison échouée : 503" : null,
  nextAttemptAt: null,
  createdAt: "2026-12-02T00:00:00+00:00",
  deliveredAt: null,
});

function renderPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const client = createItemClient({ coreUrl: "https://core.test", getToken: () => "t" });
  render(
    <MemoryRouter>
      <QueryClientProvider client={queryClient}>
        <ItemClientProvider client={client}>
          <AdminWebhooksPage />
        </ItemClientProvider>
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

test("journal filtré par statut, rejeu d'une livraison échouée", async () => {
  const statuses: (string | null)[] = [];
  let replayed = "";
  server.use(
    http.get(`${CORE}/webhooks`, () => HttpResponse.json([HOOK])),
    http.get(`${CORE}/webhooks/h1/deliveries`, ({ request }) => {
      const status = new URL(request.url).searchParams.get("status");
      statuses.push(status);
      return HttpResponse.json(
        status === "failed"
          ? [delivery("e1", "failed")]
          : [delivery("e0", "delivered"), delivery("e1", "failed")],
      );
    }),
    http.post(`${CORE}/webhooks/h1/deliveries/:id/replay`, ({ params }) => {
      replayed = String(params.id);
      return HttpResponse.json({ status: "pending" }, { status: 202 });
    }),
  );
  renderPage();
  await userEvent.click(await screen.findByRole("button", { name: /hook\.example\.test/ }));
  const journal = await screen.findByRole("region", { name: "Journal des livraisons" });
  expect(await within(journal).findByText("item-e0", { exact: false })).toBeInTheDocument();

  await userEvent.click(within(journal).getByRole("button", { name: "Échouées" }));
  await waitFor(() => expect(statuses).toContain("failed"));
  await waitFor(() => expect(within(journal).queryByText("item-e0", { exact: false })).toBeNull());
  expect(within(journal).getByText("livraison échouée : 503")).toBeInTheDocument();

  await userEvent.click(within(journal).getByRole("button", { name: "Rejouer" }));
  await waitFor(() => expect(replayed).toBe("e1"));
  expect(await within(journal).findByRole("status")).toHaveTextContent("Livraison remise en file.");
});

test("rotation du secret : l'ancien secret reste affiché avec son échéance", async () => {
  let rotation: unknown = null;
  server.use(
    http.get(`${CORE}/webhooks`, () =>
      HttpResponse.json([
        rotation
          ? {
              ...HOOK,
              secretName: "sig2",
              previousSecretName: "sig",
              previousSecretExpiresAt: "2026-12-24T12:00:00+00:00",
            }
          : HOOK,
      ]),
    ),
    http.get(`${CORE}/webhooks/h1/deliveries`, () => HttpResponse.json([])),
    http.post(`${CORE}/webhooks/h1/rotate-secret`, async ({ request }) => {
      rotation = await request.json();
      return HttpResponse.json(HOOK);
    }),
  );
  renderPage();
  await userEvent.click(await screen.findByRole("button", { name: /hook\.example\.test/ }));
  const form = await screen.findByRole("region", { name: "Rotation du secret de signature" });
  await userEvent.type(within(form).getByLabelText("Nouveau secret"), "sig2");
  const grace = within(form).getByLabelText("Durée de grâce (heures)");
  await userEvent.clear(grace);
  await userEvent.type(grace, "2");
  await userEvent.click(within(form).getByRole("button", { name: "Faire tourner le secret" }));
  await waitFor(() => expect(rotation).toEqual({ secretName: "sig2", graceHours: 2 }));
  expect(await screen.findByText(/ancien secret « sig » accepté jusqu'au/)).toBeInTheDocument();
});

test("erreur de rejeu affichée (destination désactivée)", async () => {
  server.use(
    http.get(`${CORE}/webhooks`, () => HttpResponse.json([{ ...HOOK, enabled: false }])),
    http.get(`${CORE}/webhooks/h1/deliveries`, () => HttpResponse.json([delivery("e1", "failed")])),
    http.post(`${CORE}/webhooks/h1/deliveries/e1/replay`, () =>
      HttpResponse.json(
        { code: "webhook_disabled_re_enable_it_patch_enabled_true_first", detail: "disabled" },
        { status: 409 },
      ),
    ),
  );
  renderPage();
  await userEvent.click(await screen.findByRole("button", { name: /hook\.example\.test/ }));
  const journal = await screen.findByRole("region", { name: "Journal des livraisons" });
  await userEvent.click(await within(journal).findByRole("button", { name: "Rejouer" }));
  expect(await within(journal).findByRole("alert")).toBeInTheDocument();
});

test("liste vide", async () => {
  server.use(http.get(`${CORE}/webhooks`, () => HttpResponse.json([])));
  renderPage();
  expect(await screen.findByText("Aucun webhook sortant.")).toBeInTheDocument();
});
