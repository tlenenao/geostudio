// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { http, HttpResponse } from "msw";
import { server } from "../../test/msw/server";
import { createItemClient } from "../../api/itemClient";
import { ItemClientProvider } from "../../api/ItemClientProvider";
import { StatusBar } from "./StatusBar";

function renderBar() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const client = createItemClient({ coreUrl: "https://core.test", getToken: () => "t" });
  return render(
    <QueryClientProvider client={queryClient}>
      <ItemClientProvider client={client}>
        <MemoryRouter>
          <StatusBar />
        </MemoryRouter>
      </ItemClientProvider>
    </QueryClientProvider>,
  );
}

test("affiche la version et le tenant depuis /me", async () => {
  server.use(
    http.get("https://core.test/v1/me", () =>
      HttpResponse.json({
        id: "u1",
        username: "alice",
        firstName: "",
        lastName: "",
        role: { id: "role-reader", name: "Lecteur", slug: "reader" },
        privileges: [],
        version: "0.1.0",
        tenantSlug: "correze",
      }),
    ),
  );
  renderBar();
  expect(await screen.findByText("v0.1.0 · correze")).toBeInTheDocument();
});

test("UX-18 : lien vers la déclaration d'accessibilité avec l'état", async () => {
  renderBar();
  expect(await screen.findByRole("link", { name: /Accessibilité : non conforme/ })).toHaveAttribute(
    "href",
    "/accessibilite",
  );
});
