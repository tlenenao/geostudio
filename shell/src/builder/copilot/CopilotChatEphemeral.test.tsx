// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { enableMockAuth } from "../../auth/useAuth";
import { ItemClientProvider } from "../../api/ItemClientProvider";
import type { ExtensionManifest, ItemClient } from "../../api/types";
import { _resetRegisteredExtensions } from "../extensions/useRegisterExtensions";
import { _resetRegistry } from "../registry";
import { registerBuiltinWidgets } from "../widgets";
import { CopilotChat } from "./CopilotChat";

enableMockAuth();

beforeEach(() => {
  _resetRegistry();
  _resetRegisteredExtensions();
  registerBuiltinWidgets();
});

const dashboard = (widget: string) => ({
  kind: "dashboard",
  theme: {},
  dataSources: [],
  messages: [],
  layout: {
    type: "grid",
    breakpoints: {},
    items: [{ id: "t1", widget, x: 0, y: 0, w: 4, h: 2, props: { text: "Réponse rendue" } }],
  },
});

async function ask(document: unknown) {
  const copilotTurn = vi.fn().mockResolvedValue({
    reply: "Voici les indicateurs",
    clientOps: [{ op: "renderEphemeralUi", args: { document, uiSha256: "x", extensionIds: [] } }],
  });
  const onClientOps = vi.fn();
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const client = { copilotTurn, getMe: vi.fn().mockResolvedValue({}) } as unknown as ItemClient;
  render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client}>
        <CopilotChat
          surface="reader"
          contextPayload={{}}
          clientTools={[]}
          opLabels={{}}
          onClientOps={onClientOps}
        />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  await userEvent.type(screen.getByLabelText("Message au copilote"), "montre");
  await userEvent.click(screen.getByRole("button", { name: "Envoyer" }));
  await screen.findByText("Voici les indicateurs");
  return onClientOps;
}

describe("CopilotChat — rendu éphémère (ADR 0043 § 3, B11)", () => {
  it("rend le document validé par AppRenderer en preview, dans une région nommée par la réponse", async () => {
    const onClientOps = await ask(dashboard("text"));
    const region = screen.getByRole("region", { name: "Voici les indicateurs" });
    expect(within(region).getByText("Réponse rendue")).toBeInTheDocument();
    // preview : aucune poignée d'édition
    expect(within(region).queryByRole("button", { name: /supprimer|dupliquer/i })).toBeNull();
    expect(onClientOps).not.toHaveBeenCalled();
  });

  it("refuse un widget non composable : rien n'est rendu, proposition annoncée ignorée", async () => {
    await ask(dashboard("form"));
    expect(screen.queryByRole("region", { name: "Voici les indicateurs" })).toBeNull();
    expect(
      screen.getByText("Proposition ignorée (invalide) : renderEphemeralUi"),
    ).toBeInTheDocument();
  });
});

describe("CopilotChat — extension composable (ADR 0043 § 3/§ 4, B12)", () => {
  const gaugeDoc = {
    ...dashboard("text"),
    layout: {
      type: "grid",
      breakpoints: {},
      items: [{ id: "g1", widget: "acme.gauge", x: 0, y: 0, w: 4, h: 2, props: {} }],
    },
  };
  const manifest: ExtensionManifest = {
    type: "acme.gauge",
    tag: "acme-gauge-b12",
    label: "Jauge",
    props: [],
    defaultSize: { w: 2, h: 2 },
    moduleUrl: "https://ext.example.org/g.js",
    integrity: "sha384-AAAA",
    // Confiance de l'opérateur : ignorée dans une surface éphémère (sandbox imposée).
    isolation: "trusted",
  };
  const mount = {
    extensionId: "acme.gauge",
    connectHosts: ["https://api.example.com"],
    effects: [],
    mountToken: "1.tok",
  };

  async function askGauge(confirmOps: unknown[]) {
    const copilotTurn = vi
      .fn()
      .mockResolvedValueOnce({
        reply: "Voici la jauge",
        clientOps: [
          {
            op: "renderEphemeralUi",
            args: {
              document: gaugeDoc,
              uiSha256: "sha",
              extensionIds: ["acme.gauge"],
              mounts: [mount],
            },
          },
        ],
      })
      .mockResolvedValueOnce({ reply: "", clientOps: confirmOps });
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const client = {
      copilotTurn,
      getMe: vi.fn().mockResolvedValue({}),
      listActiveExtensions: vi.fn().mockResolvedValue([manifest]),
    } as unknown as ItemClient;
    const view = render(
      <QueryClientProvider client={qc}>
        <ItemClientProvider client={client}>
          <CopilotChat
            surface="reader"
            contextPayload={{}}
            clientTools={[]}
            opLabels={{}}
            onClientOps={vi.fn()}
          />
        </ItemClientProvider>
      </QueryClientProvider>,
    );
    await userEvent.type(screen.getByLabelText("Message au copilote"), "jauge");
    await userEvent.click(screen.getByRole("button", { name: "Envoyer" }));
    const region = await screen.findByRole("region", { name: "Voici la jauge" });
    return { copilotTurn, region, view };
  }

  it("n'est montée, en sandbox, qu'après le clic confirmé par le cœur", async () => {
    const { copilotTurn, region, view } = await askGauge([
      { op: "mountExtension", args: { extensionId: "acme.gauge", uiSha256: "sha" } },
    ]);
    const confirm = await within(region).findByRole("button", { name: "Confirmer" });
    expect(within(region).getByText("https://api.example.com")).toBeInTheDocument();
    expect(view.container.querySelector("iframe")).toBeNull();
    await userEvent.click(confirm);
    expect(copilotTurn).toHaveBeenLastCalledWith(
      undefined,
      expect.objectContaining({
        surface: "reader",
        confirmWrite: {
          name: "mountExtension",
          arguments: { extensionId: "acme.gauge", uiSha256: "sha" },
          confirmToken: "1.tok",
        },
      }),
    );
    await waitFor(() => expect(view.container.querySelector("iframe[sandbox]")).not.toBeNull());
    expect(within(region).queryByRole("button", { name: "Confirmer" })).toBeNull();
  });

  it("reste un emplacement si le cœur ne confirme pas le montage", async () => {
    const { region, view } = await askGauge([]);
    await userEvent.click(await within(region).findByRole("button", { name: "Confirmer" }));
    expect(await screen.findByText("Échec de la requête au copilote.")).toBeInTheDocument();
    expect(view.container.querySelector("iframe")).toBeNull();
    expect(within(region).getByRole("button", { name: "Confirmer" })).toBeInTheDocument();
  });
});
