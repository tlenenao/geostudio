// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { createItemClient } from "../api/itemClient";
import { ItemClientProvider } from "../api/ItemClientProvider";
import { server } from "../test/msw/server";
import { DeriveDashboardButton } from "./DeriveDashboardButton";

const ME = {
  id: "u1",
  username: "alice",
  firstName: "Alice",
  lastName: "Martin",
  email: null,
  tenantId: "t1",
  role: { id: "r", name: "Créateur", slug: "creator" },
  version: "0.1.0",
  tenantSlug: "demo",
};

function setup(privileges: string[] = ["apps.manage"]) {
  const queryClient = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
  queryClient.setQueryDefaults(["me"], { staleTime: Infinity });
  queryClient.setQueryData(["me"], { ...ME, privileges });
  const client = createItemClient({ coreUrl: "https://core.test", getToken: () => "t" });
  render(
    <MemoryRouter initialEntries={["/maps/m1"]}>
      <QueryClientProvider client={queryClient}>
        <ItemClientProvider client={client}>
          <Routes>
            <Route path="/maps/m1" element={<DeriveDashboardButton mapPk="m1" />} />
            <Route path="/apps/:pk/edit" element={<p>éditeur ouvert</p>} />
          </Routes>
        </ItemClientProvider>
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

it("ouvre le tableau de bord créé", async () => {
  server.use(
    http.post("https://core.test/v1/items/m1/derived-dashboard", () =>
      HttpResponse.json({ itemId: "d1", kind: "dashboard" }, { status: 201 }),
    ),
  );
  setup();
  await userEvent.click(screen.getByRole("button"));
  expect(await screen.findByText("éditeur ouvert")).toBeInTheDocument();
});

it("affiche le detail d'une erreur 422", async () => {
  server.use(
    http.post("https://core.test/v1/items/m1/derived-dashboard", () =>
      HttpResponse.json(
        {
          type: "about:blank",
          title: "x",
          status: 422,
          detail: "seule une carte peut être dérivée",
        },
        { status: 422, headers: { "content-type": "application/problem+json" } },
      ),
    ),
  );
  setup();
  await userEvent.click(screen.getByRole("button"));
  expect(await screen.findByRole("alert")).toHaveTextContent("seule une carte peut être dérivée");
});

it("affiche un message dédié quand l'erreur n'a pas de detail", async () => {
  server.use(
    http.post(
      "https://core.test/v1/items/m1/derived-dashboard",
      () => new HttpResponse(null, { status: 500 }),
    ),
  );
  setup();
  await userEvent.click(screen.getByRole("button"));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Impossible de créer le tableau de bord.",
  );
});

it("masque le bouton sans apps.manage", () => {
  setup(["maps.manage"]);
  expect(screen.queryByRole("button")).toBeNull();
});
