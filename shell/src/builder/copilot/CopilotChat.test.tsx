// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { enableMockAuth } from "../../auth/useAuth";
import { ItemClientProvider } from "../../api/ItemClientProvider";
import type { ItemClient } from "../../api/types";
import { CopilotChat } from "./CopilotChat";

enableMockAuth();

describe("CopilotChat", () => {
  it("calls copilotTurn with the given surface and context payload, no itemId", async () => {
    const copilotTurn = vi.fn().mockResolvedValue({ reply: "ok", clientOps: [] });
    const onClientOps = vi.fn();
    render(
      <ItemClientProvider client={{ copilotTurn } as unknown as ItemClient}>
        <CopilotChat
          surface="sql_lab"
          contextPayload={{ sql: "SELECT 1" }}
          clientTools={[]}
          opLabels={{}}
          onClientOps={onClientOps}
        />
      </ItemClientProvider>,
    );

    await userEvent.type(screen.getByLabelText("Message au copilote"), "écris une requête");
    await userEvent.click(screen.getByRole("button", { name: "Envoyer" }));

    await waitFor(() => expect(copilotTurn).toHaveBeenCalled());
    const [itemId, payload] = copilotTurn.mock.calls[0];
    expect(itemId).toBeUndefined();
    expect(payload.surface).toBe("sql_lab");
    expect(payload.currentConfig).toEqual({ sql: "SELECT 1" });
    expect(onClientOps).not.toHaveBeenCalled();
  });

  it("forwards clientOps to onClientOps without applying them itself", async () => {
    const copilotTurn = vi.fn().mockResolvedValue({
      reply: "voici",
      clientOps: [{ op: "applySqlDraft", args: { sql: "SELECT 1" } }],
    });
    const onClientOps = vi.fn();
    render(
      <ItemClientProvider client={{ copilotTurn } as unknown as ItemClient}>
        <CopilotChat
          surface="sql_lab"
          contextPayload={{ sql: "" }}
          clientTools={[]}
          opLabels={{ applySqlDraft: "Brouillon SQL inséré" }}
          onClientOps={onClientOps}
        />
      </ItemClientProvider>,
    );

    await userEvent.type(screen.getByLabelText("Message au copilote"), "écris une requête");
    await userEvent.click(screen.getByRole("button", { name: "Envoyer" }));

    await waitFor(() =>
      expect(onClientOps).toHaveBeenCalledWith([
        { op: "applySqlDraft", args: { sql: "SELECT 1" } },
      ]),
    );
    expect(screen.getByText("Brouillon SQL inséré")).toBeVisible();
  });

  // B10 (ADR 0043 § 2) : l'opération réservée émise par le cœur n'est jamais remise à
  // l'applier de la surface (pas une édition de config) ; son rendu est celui du chat.
  it("never forwards the reserved renderEphemeralUi op to onClientOps", async () => {
    const copilotTurn = vi.fn().mockResolvedValue({
      reply: "voici",
      clientOps: [
        { op: "renderEphemeralUi", args: { document: { kind: "dashboard" }, uiSha256: "x" } },
        { op: "addWidget", args: { type: "text" } },
      ],
    });
    const onClientOps = vi.fn();
    render(
      <ItemClientProvider client={{ copilotTurn } as unknown as ItemClient}>
        <CopilotChat
          surface="app_builder"
          contextPayload={{}}
          clientTools={[]}
          opLabels={{}}
          onClientOps={onClientOps}
        />
      </ItemClientProvider>,
    );

    await userEvent.type(screen.getByLabelText("Message au copilote"), "montre");
    await userEvent.click(screen.getByRole("button", { name: "Envoyer" }));

    await waitFor(() =>
      expect(onClientOps).toHaveBeenCalledWith([{ op: "addWidget", args: { type: "text" } }]),
    );
  });

  // M1 (revue finale de branche GAP-17) : le libellé de succès était calculé
  // AVANT d'appeler onClientOps — l'UI annonçait « Brouillon SQL inséré. »
  // même quand l'applier abandonnait silencieusement l'op (SQL vide,
  // filtres tous invalides, métrique non conforme).
  it("does not claim success when the applier reports the op was dropped", async () => {
    const copilotTurn = vi.fn().mockResolvedValue({
      reply: "voici",
      clientOps: [{ op: "applySqlDraft", args: { sql: "   " } }],
    });
    render(
      <ItemClientProvider client={{ copilotTurn } as unknown as ItemClient}>
        <CopilotChat
          surface="sql_lab"
          contextPayload={{ sql: "" }}
          clientTools={[]}
          opLabels={{ applySqlDraft: "Brouillon SQL inséré" }}
          onClientOps={() => [false]}
        />
      </ItemClientProvider>,
    );

    await userEvent.type(screen.getByLabelText("Message au copilote"), "écris une requête");
    await userEvent.click(screen.getByRole("button", { name: "Envoyer" }));

    expect(await screen.findByText("Proposition ignorée (invalide) : applySqlDraft")).toBeVisible();
    expect(screen.queryByText("Brouillon SQL inséré")).not.toBeInTheDocument();
  });

  // Un appelant qui ne renvoie rien (CopilotPanel/builder d'App, qui édite
  // via setDraft) garde exactement son comportement : tout est annoncé
  // comme appliqué.
  it("keeps labelling every op when the applier returns nothing", async () => {
    const copilotTurn = vi.fn().mockResolvedValue({
      reply: "voici",
      clientOps: [{ op: "applySqlDraft", args: { sql: "SELECT 1" } }],
    });
    render(
      <ItemClientProvider client={{ copilotTurn } as unknown as ItemClient}>
        <CopilotChat
          surface="sql_lab"
          contextPayload={{ sql: "" }}
          clientTools={[]}
          opLabels={{ applySqlDraft: "Brouillon SQL inséré" }}
          onClientOps={() => {}}
        />
      </ItemClientProvider>,
    );

    await userEvent.type(screen.getByLabelText("Message au copilote"), "écris une requête");
    await userEvent.click(screen.getByRole("button", { name: "Envoyer" }));

    expect(await screen.findByText("Brouillon SQL inséré")).toBeVisible();
  });

  it("REV-287 : une écriture confirmée invalide la liste du catalogue", async () => {
    const copilotTurn = vi
      .fn()
      .mockResolvedValueOnce({
        reply: "Je crée l'app.",
        clientOps: [
          {
            op: "confirmWrite",
            args: {
              name: "create_item",
              arguments: { kind: "app", title: "Mon app", config: { kind: "app" } },
              confirmToken: "tok",
            },
          },
        ],
      })
      .mockResolvedValueOnce({ reply: "create_item effectué : ok", clientOps: [] });
    const queryClient = new QueryClient();
    const invalidate = vi.spyOn(queryClient, "invalidateQueries");
    render(
      <QueryClientProvider client={queryClient}>
        <ItemClientProvider client={{ copilotTurn } as unknown as ItemClient}>
          <CopilotChat
            surface="app_builder"
            contextPayload={{}}
            clientTools={[]}
            opLabels={{}}
            onClientOps={() => {}}
          />
        </ItemClientProvider>
      </QueryClientProvider>,
    );
    await userEvent.type(screen.getByLabelText("Message au copilote"), "Crée une app");
    await userEvent.click(screen.getByRole("button", { name: "Envoyer" }));
    expect(invalidate).not.toHaveBeenCalled();
    // AUD-102 : le bandeau montre ce qui sera créé, pas seulement le nom de l'outil.
    expect(await screen.findByText("Mon app")).toBeVisible();
    await userEvent.click(await screen.findByRole("button", { name: "Confirmer" }));
    expect(copilotTurn.mock.calls[1][1].confirmWrite.confirmToken).toBe("tok");
    await waitFor(() => expect(invalidate).toHaveBeenCalledWith({ queryKey: ["items"] }));
  });

  it.each([
    ["api.mistral.ai", true],
    [null, false],
  ])("SEC-22 : mention du fournisseur (hôte %s)", async (host, shown) => {
    const getMe = vi.fn().mockResolvedValue({ copilotProviderHost: host });
    render(
      <QueryClientProvider client={new QueryClient()}>
        <ItemClientProvider client={{ getMe } as unknown as ItemClient}>
          <CopilotChat
            surface="app_builder"
            contextPayload={{}}
            clientTools={[]}
            opLabels={{}}
            onClientOps={() => {}}
          />
        </ItemClientProvider>
      </QueryClientProvider>,
    );
    await waitFor(() => expect(getMe).toHaveBeenCalled());
    const notice = /sont envoyés à api\.mistral\.ai/;
    if (shown) expect(await screen.findByText(notice)).toBeVisible();
    else expect(screen.queryByText(/sont envoyés à/)).toBeNull();
  });

  it("GEO-19 : annonce l'outil en cours, puis annule le tour au démontage", async () => {
    let signal: AbortSignal | undefined;
    const copilotTurn = vi.fn(
      (_i: unknown, _p: unknown, onStep: (t: string) => void, sig: AbortSignal) => {
        signal = sig;
        onStep("search_catalog");
        return new Promise(() => {});
      },
    );
    const { unmount } = render(
      <ItemClientProvider client={{ copilotTurn } as unknown as ItemClient}>
        <CopilotChat
          surface="sql_lab"
          contextPayload={{}}
          clientTools={[]}
          opLabels={{}}
          onClientOps={vi.fn()}
        />
      </ItemClientProvider>,
    );
    await userEvent.type(screen.getByLabelText("Message au copilote"), "x");
    await userEvent.click(screen.getByRole("button", { name: "Envoyer" }));
    // Libellé lisible, jamais le nom technique de l'outil (suivi revue t14).
    expect(
      await screen.findByText("Outil en cours : recherche dans le catalogue…"),
    ).toBeInTheDocument();
    expect(screen.queryByText(/search_catalog/)).not.toBeInTheDocument();
    unmount();
    expect(signal?.aborted).toBe(true);
  });

  it("REV-543 : la réponse s'affiche mot à mot, remise à zéro à chaque outil", async () => {
    let finish: (r: unknown) => void = () => {};
    const copilotTurn = vi.fn(
      (
        _i: unknown,
        _p: unknown,
        onStep: (t: string) => void,
        _s: AbortSignal,
        onToken: (t: string) => void,
      ) => {
        onToken("Je cherche");
        onStep("search_catalog");
        onToken("Trou");
        onToken("vé");
        return new Promise((resolve) => (finish = resolve));
      },
    );
    render(
      <ItemClientProvider client={{ copilotTurn } as unknown as ItemClient}>
        <CopilotChat
          surface="sql_lab"
          contextPayload={{}}
          clientTools={[]}
          opLabels={{}}
          onClientOps={vi.fn()}
        />
      </ItemClientProvider>,
    );
    await userEvent.type(screen.getByLabelText("Message au copilote"), "x");
    await userEvent.click(screen.getByRole("button", { name: "Envoyer" }));
    expect(await screen.findByText("Trouvé")).toBeInTheDocument();
    expect(screen.queryByText(/Je cherche/)).not.toBeInTheDocument();
    finish({ reply: "Trouvé !", clientOps: [] });
    expect(await screen.findByText("Trouvé !")).toBeInTheDocument();
    expect(screen.queryByText("Trouvé")).not.toBeInTheDocument();
  });

  it("un outil sans libellé connu est annoncé par un libellé générique", async () => {
    const copilotTurn = vi.fn((_i: unknown, _p: unknown, onStep: (t: string) => void) => {
      onStep("future_tool");
      return new Promise(() => {});
    });
    render(
      <ItemClientProvider client={{ copilotTurn } as unknown as ItemClient}>
        <CopilotChat
          surface="sql_lab"
          contextPayload={{}}
          clientTools={[]}
          opLabels={{}}
          onClientOps={vi.fn()}
        />
      </ItemClientProvider>,
    );
    await userEvent.type(screen.getByLabelText("Message au copilote"), "x");
    await userEvent.click(screen.getByRole("button", { name: "Envoyer" }));
    expect(
      await screen.findByText("Outil en cours : consultation des données…"),
    ).toBeInTheDocument();
    expect(screen.queryByText(/future_tool/)).not.toBeInTheDocument();
  });
});
