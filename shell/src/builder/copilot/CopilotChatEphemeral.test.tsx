// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { enableMockAuth } from "../../auth/useAuth";
import { ItemClientProvider } from "../../api/ItemClientProvider";
import type { ItemClient } from "../../api/types";
import { _resetRegistry } from "../registry";
import { registerBuiltinWidgets } from "../widgets";
import { CopilotChat } from "./CopilotChat";

enableMockAuth();

beforeEach(() => {
  _resetRegistry();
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
