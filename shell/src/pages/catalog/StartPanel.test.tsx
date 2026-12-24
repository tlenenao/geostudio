// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { MemoryRouter } from "react-router-dom";
import { expect, test, vi } from "vitest";
import { createItemClient } from "../../api/itemClient";
import { ItemClientProvider } from "../../api/ItemClientProvider";
import { server } from "../../test/msw/server";
import { StartPanel } from "./StartPanel";

const navigate = vi.fn();
vi.mock("react-router-dom", async (orig) => ({
  ...(await orig<typeof import("react-router-dom")>()),
  useNavigate: () => navigate,
}));

const ALL = ["apps.manage", "maps.manage", "data.manage"];

function renderPanel(copilotEnabled: boolean, privileges: string[] = ALL) {
  server.use(
    http.get("https://core.test/v1/me", () =>
      HttpResponse.json({ username: "u", privileges, roleId: "r", isAdmin: false }),
    ),
    http.get("https://core.test/v1/instance", () => HttpResponse.json({ copilotEnabled })),
  );
  const client = createItemClient({ coreUrl: "https://core.test", getToken: () => "t" });
  render(
    <MemoryRouter>
      <QueryClientProvider
        client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
      >
        <ItemClientProvider client={client}>
          <StartPanel />
        </ItemClientProvider>
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

test("trois chemins ; « Explorer un exemple » ouvre une app prête", async () => {
  server.use(
    http.post("https://core.test/v1/templates/tableau-de-bord-territorial/instances", () =>
      HttpResponse.json({ itemId: "ex-1", kind: "dashboard" }, { status: 201 }),
    ),
  );
  renderPanel(true);
  expect(await screen.findByRole("heading", { name: "Démarrer" })).toBeInTheDocument();
  expect(await screen.findByRole("button", { name: /Importer un fichier/ })).toBeInTheDocument();
  expect(await screen.findByRole("link", { name: /Décrire ce que je veux/ })).toHaveAttribute(
    "href",
    "/create?copilot=1",
  );
  await userEvent.click(screen.getByRole("button", { name: /Explorer un exemple/ }));
  await waitFor(() => expect(navigate).toHaveBeenCalledWith("/apps/ex-1"));
});

test("sans copilote, le troisième chemin mène aux gabarits", async () => {
  renderPanel(false);
  expect(await screen.findByRole("link", { name: /Partir d'un gabarit/ })).toHaveAttribute(
    "href",
    "/create",
  );
});

test("sans data.manage : ni « Importer » ni « Explorer un exemple »", async () => {
  renderPanel(true, ["apps.manage"]);
  expect(await screen.findByRole("link", { name: /Décrire ce que je veux/ })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Importer un fichier/ })).toBeNull();
  expect(screen.queryByRole("button", { name: /Explorer un exemple/ })).toBeNull();
});

test("maps.manage sans apps.manage : seul « Importer » (avec data.manage), aucun lien d'app", async () => {
  renderPanel(true, ["maps.manage", "data.manage"]);
  expect(await screen.findByRole("button", { name: /Importer un fichier/ })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Explorer un exemple/ })).toBeNull();
  expect(screen.queryByRole("link")).toBeNull();
});

test("aucune action permise : pas de panneau", async () => {
  renderPanel(true, ["maps.manage"]);
  await waitFor(() => expect(screen.queryByRole("heading", { name: "Démarrer" })).toBeNull());
});

test("F05 : visite guidée pas à pas, dernière étape vers la galerie de gabarits", async () => {
  renderPanel(true);
  await userEvent.click(await screen.findByRole("button", { name: "Visite guidée" }));
  const dialog = await screen.findByRole("dialog", { name: "Bienvenue dans GeoStudio" });
  expect(dialog).toHaveTextContent("Étape 1 sur 4");
  expect(screen.queryByRole("button", { name: "Précédent" })).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "Suivant" }));
  expect(await screen.findByRole("dialog", { name: "Créer" })).toHaveTextContent("Étape 2 sur 4");
  await userEvent.click(screen.getByRole("button", { name: "Précédent" }));
  expect(await screen.findByRole("dialog", { name: "Bienvenue dans GeoStudio" })).toBeTruthy();
  for (let i = 0; i < 3; i++)
    await userEvent.click(screen.getByRole("button", { name: "Suivant" }));
  expect(screen.getByRole("dialog")).toHaveTextContent("Étape 4 sur 4");
  expect(screen.queryByRole("button", { name: "Suivant" })).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "Parcourir les gabarits" }));
  expect(navigate).toHaveBeenCalledWith("/create");
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
});

test("F05 : sans apps.manage, la visite se termine sans proposer la galerie", async () => {
  renderPanel(true, ["maps.manage", "data.manage"]);
  await userEvent.click(await screen.findByRole("button", { name: "Visite guidée" }));
  for (let i = 0; i < 3; i++)
    await userEvent.click(await screen.findByRole("button", { name: "Suivant" }));
  expect(screen.queryByRole("button", { name: "Parcourir les gabarits" })).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "Terminer" }));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
});

test("F05 : apps.manage seul suffit pour proposer la galerie (même garde que le lien du panneau)", async () => {
  renderPanel(true, ["apps.manage"]);
  await userEvent.click(await screen.findByRole("button", { name: "Visite guidée" }));
  for (let i = 0; i < 3; i++)
    await userEvent.click(await screen.findByRole("button", { name: "Suivant" }));
  expect(screen.getByRole("button", { name: "Parcourir les gabarits" })).toBeTruthy();
});
