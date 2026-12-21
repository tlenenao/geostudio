// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { expect, test } from "vitest";
import { createItemClient } from "../api/itemClient";
import { ItemClientProvider } from "../api/ItemClientProvider";
import { server } from "../test/msw/server";
import { CreatePage } from "./CreatePage";

function renderPage(privileges: string[]) {
  server.use(
    http.get("https://core.test/v1/me", () =>
      HttpResponse.json({ username: "u", privileges, roleId: "r", isAdmin: false }),
    ),
    http.get("https://core.test/v1/instance", () => HttpResponse.json({ copilotEnabled: false })),
    http.get("https://core.test/v1/samples", () =>
      HttpResponse.json([
        {
          id: "incidents",
          title: "Signalements (exemple fictif)",
          description: "d",
          geometryType: "Point",
          featureCount: 240,
          loaded: false,
        },
      ]),
    ),
  );
  const client = createItemClient({ coreUrl: "https://core.test", getToken: () => "t" });
  render(
    <MemoryRouter initialEntries={["/create"]}>
      <QueryClientProvider
        client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
      >
        <ItemClientProvider client={client}>
          <Routes>
            <Route path="/create" element={<CreatePage />} />
            <Route path="/apps/:pk/edit" element={<p>builder ouvert</p>} />
            <Route path="/maps/:pk" element={<p>carte ouverte</p>} />
          </Routes>
        </ItemClientProvider>
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

test("un gabarit vedette s'instancie avec ses données et ouvre le builder", async () => {
  let body: unknown = null;
  server.use(
    http.post("https://core.test/v1/templates/suivi-de-chantier/instances", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({ itemId: "a9", kind: "app" }, { status: 201 });
    }),
  );
  renderPage(["maps.manage", "apps.manage", "data.manage"]);
  const cards = await screen.findAllByRole("button", { name: /Avec des données d'exemple/ });
  expect(cards).toHaveLength(5);
  await userEvent.click(
    screen.getByRole("button", { name: /Suivi de chantier.*Avec des données d'exemple/ }),
  );
  await waitFor(() => expect(screen.getByText("builder ouvert")).toBeInTheDocument());
  expect(body).toMatchObject({ withSample: true });
});

test("charger un jeu d'exemple dont la carte a été supprimée reste sur la page", async () => {
  server.use(
    http.post("https://core.test/v1/samples/incidents/load", () =>
      HttpResponse.json({ sampleId: "incidents", collectionId: "c1", mapItemId: null }),
    ),
  );
  renderPage(["data.manage"]);
  await userEvent.click(await screen.findByRole("button", { name: "Charger" }));
  await waitFor(() => expect(screen.queryByText("carte ouverte")).toBeNull());
  expect(screen.getByRole("heading", { level: 1, name: "Créer" })).toBeInTheDocument();
});

test("sans data.manage, ni gabarits avec données ni jeux d'exemple", async () => {
  renderPage(["maps.manage"]);
  expect(await screen.findByRole("heading", { level: 1, name: "Créer" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Avec des données d'exemple/ })).toBeNull();
  expect(screen.queryByRole("heading", { name: "Données d'exemple" })).toBeNull();
});
