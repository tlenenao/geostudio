// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import type { ReactNode } from "react";
import { server } from "../test/msw/server";
import { createItemClient } from "../api/itemClient";
import { ItemClientProvider } from "../api/ItemClientProvider";
import { CollectionIndexesSection } from "./CollectionIndexesSection";

const URL = "https://core.test/v1/collections/c1/indexes";
const FIELDS = [
  { name: "nom", type: "string", required: false },
  { name: "n", type: "integer", required: false },
] as const;

function Harness({ children }: { children: ReactNode }) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  const client = createItemClient({ coreUrl: "https://core.test", getToken: () => "t" });
  return (
    <QueryClientProvider client={queryClient}>
      <ItemClientProvider client={client}>{children}</ItemClientProvider>
    </QueryClientProvider>
  );
}

const ready = {
  id: "i1",
  field: "nom",
  kind: "trgm",
  status: "ready",
  error: null,
  createdAt: "2026-12-06T00:00:00Z",
};

const renderSection = () =>
  render(
    <Harness>
      <CollectionIndexesSection collectionId="c1" fields={[...FIELDS]} />
    </Harness>,
  );

test("renders nothing without the admin privilege (403)", async () => {
  let served = false;
  server.use(
    http.get(URL, () => {
      served = true;
      return new HttpResponse("{}", { status: 403 });
    }),
  );
  const { container } = renderSection();
  await waitFor(() => expect(served).toBe(true));
  // la requête a été consommée : on laisse la réponse 403 se propager avant d'asserter le vide
  await waitFor(() => expect(container).toBeEmptyDOMElement());
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
});

test("a server error is reported instead of silently hiding the section", async () => {
  server.use(
    http.get(
      URL,
      () =>
        new HttpResponse('{"detail":"boom"}', {
          status: 500,
          headers: { "content-type": "application/problem+json" },
        }),
    ),
  );
  renderSection();
  expect(await screen.findByRole("alert")).toHaveTextContent("Chargement des index impossible.");
});

test("lists indexes with their status and declares a new one", async () => {
  let posted: unknown = null;
  server.use(
    http.get(URL, () => HttpResponse.json({ indexes: [ready] })),
    http.post(URL, async ({ request }) => {
      posted = await request.json();
      return HttpResponse.json(
        { ...ready, id: "i2", field: "n", kind: "btree", status: "pending" },
        { status: 202 },
      );
    }),
  );
  renderSection();
  expect(await screen.findByRole("rowheader", { name: "nom" })).toBeInTheDocument();
  expect(screen.getByText("Prêt")).toBeInTheDocument();
  await userEvent.selectOptions(screen.getByLabelText("Champ"), "n");
  await userEvent.click(screen.getByRole("button", { name: "Créer l'index" }));
  await waitFor(() => expect(posted).toEqual({ field: "n", kind: "btree" }));
});

test("trigram kind is only offered for text fields", async () => {
  server.use(http.get(URL, () => HttpResponse.json({ indexes: [] })));
  renderSection();
  await userEvent.selectOptions(await screen.findByLabelText("Champ"), "n");
  expect(screen.getByRole("option", { name: "Recherche de texte (trigramme)" })).toBeDisabled();
});

test("deleting an index asks for confirmation then calls DELETE", async () => {
  let deleted = false;
  server.use(
    http.get(URL, () => HttpResponse.json({ indexes: [ready] })),
    http.delete(`${URL}/i1`, () => {
      deleted = true;
      return HttpResponse.json({ ...ready, status: "dropping" }, { status: 202 });
    }),
  );
  renderSection();
  await userEvent.click(await screen.findByRole("button", { name: "Supprimer l'index nom" }));
  expect(deleted).toBe(false);
  await userEvent.click(screen.getByRole("button", { name: "Supprimer" }));
  await waitFor(() => expect(deleted).toBe(true));
});

test("shows the core error detail when creation is refused", async () => {
  server.use(
    http.get(URL, () => HttpResponse.json({ indexes: [] })),
    http.post(URL, () =>
      HttpResponse.json(
        { title: "Conflict", detail: "8 index maximum par collection" },
        { status: 409, headers: { "content-type": "application/problem+json" } },
      ),
    ),
  );
  renderSection();
  await userEvent.selectOptions(await screen.findByLabelText("Champ"), "n");
  await userEvent.click(screen.getByRole("button", { name: "Créer l'index" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("8 index maximum par collection");
});

test("polls while an index is building", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  let calls = 0;
  server.use(
    http.get(URL, () => {
      calls += 1;
      return HttpResponse.json({
        indexes: [{ ...ready, status: calls > 1 ? "ready" : "building" }],
      });
    }),
  );
  renderSection();
  expect(await screen.findByText("Construction…")).toBeInTheDocument();
  await vi.advanceTimersByTimeAsync(3100);
  expect(await screen.findByText("Prêt")).toBeInTheDocument();
  vi.useRealTimers();
});
