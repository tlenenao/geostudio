// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { expect, test, vi } from "vitest";
import { enableMockAuth } from "../../auth/useAuth";
import { ItemClientProvider } from "../../api/ItemClientProvider";
import type { AppConfig, ItemClient } from "../../api/types";
import { CreateCopilotDrawer } from "./CreateCopilotDrawer";
import { ReaderCopilotDrawer } from "./ReaderCopilotDrawer";

enableMockAuth();

function renderWith(client: Partial<ItemClient>, ui: React.ReactNode) {
  render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient()}>
        <ItemClientProvider client={client as ItemClient}>
          <Routes>
            <Route path="/" element={ui} />
            <Route path="/apps/:pk/edit" element={<p>builder ouvert</p>} />
          </Routes>
        </ItemClientProvider>
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

const info = (copilotEnabled: boolean) =>
  (async () => ({ readOnly: false, copilotEnabled })) as unknown as ItemClient["getInstanceInfo"];
const on = { getInstanceInfo: info(true) };

test("« créer » : surface create, l'écriture confirmée ouvre l'item créé", async () => {
  const copilotTurn = vi
    .fn()
    .mockResolvedValueOnce({
      reply: "Je propose.",
      clientOps: [
        {
          op: "confirmWrite",
          args: {
            name: "create_form_app",
            arguments: { title: "Signalements" },
            confirmToken: "tok",
          },
        },
      ],
    })
    .mockResolvedValueOnce({
      reply: "Créé.",
      clientOps: [{ op: "openCreatedItem", args: { itemId: "it-1", resourceType: "app" } }],
    });
  renderWith(
    { ...on, copilotTurn } as Partial<ItemClient>,
    <CreateCopilotDrawer open onOpenChange={() => undefined} />,
  );
  await userEvent.type(
    await screen.findByLabelText("Message au copilote"),
    "Une app de signalements",
  );
  await userEvent.click(screen.getByRole("button", { name: "Envoyer" }));
  await userEvent.click(await screen.findByRole("button", { name: "Confirmer" }));
  await screen.findByText("builder ouvert");
  expect(copilotTurn.mock.calls[0][1].surface).toBe("create");
});

test("lecteur : surface reader et collections des sources features", async () => {
  const copilotTurn = vi.fn().mockResolvedValue({ reply: "ok", clientOps: [] });
  const config = {
    dataSources: [
      { id: "a", type: "features", layer: "incidents", service: "", query: {} },
      { id: "b", type: "static", layer: "", service: "", query: {} },
    ],
  } as unknown as AppConfig;
  renderWith(
    { ...on, copilotTurn } as Partial<ItemClient>,
    <ReaderCopilotDrawer open onOpenChange={() => undefined} itemId="app-1" config={config} />,
  );
  await userEvent.type(await screen.findByLabelText("Message au copilote"), "combien ?");
  await userEvent.click(screen.getByRole("button", { name: "Envoyer" }));
  await waitFor(() => expect(copilotTurn).toHaveBeenCalled());
  expect(copilotTurn.mock.calls[0][0]).toBe("app-1");
  expect(copilotTurn.mock.calls[0][1].surface).toBe("reader");
  expect(copilotTurn.mock.calls[0][1].currentConfig).toEqual({ collections: ["incidents"] });
});

test("lecteur : « Enregistrer comme application » confirme le create_item signé et ouvre l'item", async () => {
  const document = {
    kind: "dashboard",
    theme: {},
    dataSources: [],
    messages: [],
    layout: {
      type: "grid",
      breakpoints: {},
      items: [{ id: "t1", widget: "text", x: 0, y: 0, w: 4, h: 2, props: { text: "Rendu" } }],
    },
  };
  const saveAs = {
    name: "create_item",
    arguments: { kind: "dashboard", title: "combien ?", config: document },
    confirmToken: "tok",
  };
  const copilotTurn = vi
    .fn()
    .mockResolvedValueOnce({
      reply: "Voici",
      clientOps: [
        { op: "renderEphemeralUi", args: { document, uiSha256: "x", extensionIds: [], saveAs } },
      ],
    })
    .mockResolvedValueOnce({
      reply: "Créé.",
      clientOps: [{ op: "openCreatedItem", args: { itemId: "d-1", resourceType: "dashboard" } }],
    });
  const config = { dataSources: [] } as unknown as AppConfig;
  renderWith(
    { ...on, copilotTurn, getMe: vi.fn().mockResolvedValue({}) } as Partial<ItemClient>,
    <ReaderCopilotDrawer open onOpenChange={() => undefined} itemId="app-1" config={config} />,
  );
  await userEvent.type(await screen.findByLabelText("Message au copilote"), "combien ?");
  await userEvent.click(screen.getByRole("button", { name: "Envoyer" }));
  await userEvent.click(await screen.findByRole("button", { name: "Enregistrer" }));
  // Confirmation humaine : rien n'est envoyé avant le clic.
  expect(copilotTurn).toHaveBeenCalledTimes(1);
  expect(screen.getByText("combien ?", { selector: "dd" })).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Confirmer" }));
  await screen.findByText("builder ouvert");
  expect(copilotTurn.mock.calls[1][1]).toMatchObject({ surface: "reader", confirmWrite: saveAs });
});

test("copilote non configuré : message d'indisponibilité, pas de chat", async () => {
  renderWith(
    { getInstanceInfo: info(false) },
    <CreateCopilotDrawer open onOpenChange={() => undefined} />,
  );
  expect(await screen.findByRole("status")).toHaveTextContent(/indisponible/);
  expect(screen.queryByLabelText("Message au copilote")).toBeNull();
});
