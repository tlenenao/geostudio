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
import type { AppConfig } from "../../api/types";
import { CopilotChat } from "./CopilotChat";
import { CopilotPanel } from "./CopilotPanel";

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
    expect(await within(region).findByText("Réponse rendue")).toBeInTheDocument();
    // preview : aucune poignée d'édition
    expect(within(region).queryByRole("button", { name: /supprimer|dupliquer/i })).toBeNull();
    expect(onClientOps).not.toHaveBeenCalled();
  });

  it("abus XSS : le balisage d'une prop reste du texte, aucun élément actif n'est rendu", async () => {
    const payload =
      '<img src=x onerror="alert(1)"><script>alert(1)</script><a href="javascript:alert(1)">x</a>';
    const doc = dashboard("text");
    doc.layout.items[0].props.text = payload;
    await ask(doc);
    const region = screen.getByRole("region", { name: "Voici les indicateurs" });
    expect(await within(region).findByText(payload)).toBeInTheDocument();
    expect(region.querySelector("script, img, a[href^='javascript']")).toBeNull();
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

  const MOUNT = "Monter le composant tiers";

  async function askGauge(confirmOps: unknown[], mounts: unknown[] = [mount]) {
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
              mounts,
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
    // § 4/§ 9 : emplacement nommé, hôtes et effets annoncés séparément avant tout montage.
    const confirm = await within(region).findByRole("button", {
      name: MOUNT,
      description: /Composant tiers « acme\.gauge »/,
    });
    expect(within(region).getByText("Contacte : https://api.example.com")).toBeInTheDocument();
    expect(within(region).queryByText(/^Peut :/)).toBeNull();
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
    expect(within(region).queryByRole("button", { name: MOUNT })).toBeNull();
  });

  it("reste un emplacement si le cœur ne confirme pas le montage", async () => {
    const { region, view } = await askGauge([]);
    await userEvent.click(await within(region).findByRole("button", { name: MOUNT }));
    expect(await screen.findByText("Échec de la requête au copilote.")).toBeInTheDocument();
    expect(view.container.querySelector("iframe")).toBeNull();
    expect(within(region).getByRole("button", { name: MOUNT })).toBeInTheDocument();
  });

  it("annonce les effets déclarés (libellés traduits, inconnu affiché tel quel)", async () => {
    const effectful = { ...mount, connectHosts: [], effects: ["writeFeatures", "futureEffect"] };
    const { region, view } = await askGauge([], [effectful]);
    await within(region).findByRole("button", { name: MOUNT });
    expect(within(region).getByText("Peut : écrire des entités, futureEffect")).toBeInTheDocument();
    expect(within(region).queryByText(/^Contacte :/)).toBeNull();
    expect(view.container.querySelector("iframe")).toBeNull();
  });
});

describe("CopilotPanel — « Insérer dans l'app » (ADR 0043 § 5, B13)", () => {
  const base = (): AppConfig =>
    ({
      kind: "app",
      theme: {},
      dataSources: [],
      messages: [],
      layout: {
        type: "grid",
        breakpoints: {},
        items: [{ id: "a", widget: "text", x: 0, y: 0, w: 4, h: 3, props: {} }],
      },
    }) as unknown as AppConfig;

  async function askInBuilder(document: unknown) {
    const setDraft = vi.fn();
    const copilotTurn = vi.fn().mockResolvedValue({
      reply: "Voici les indicateurs",
      clientOps: [
        {
          op: "renderEphemeralUi",
          args: {
            document,
            uiSha256: "x",
            extensionIds: [],
            saveAs: { name: "create_item", arguments: { kind: "dashboard" }, confirmToken: "t" },
          },
        },
      ],
    });
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const client = { copilotTurn, getMe: vi.fn().mockResolvedValue({}) } as unknown as ItemClient;
    render(
      <QueryClientProvider client={qc}>
        <ItemClientProvider client={client}>
          <CopilotPanel itemId="1" config={base()} activePageId="page-1" setDraft={setDraft} />
        </ItemClientProvider>
      </QueryClientProvider>,
    );
    await userEvent.type(screen.getByLabelText("Message au copilote"), "montre");
    await userEvent.click(screen.getByRole("button", { name: "Envoyer" }));
    await screen.findByRole("region", { name: "Voici les indicateurs" });
    return { setDraft, copilotTurn };
  }

  it("insère par un seul setDraft, sans écrire en base ni proposer d'enregistrement", async () => {
    const { setDraft, copilotTurn } = await askInBuilder(dashboard("text"));
    // Le builder n'offre pas « Enregistrer comme application » (create_item) : il insère.
    expect(screen.queryByRole("button", { name: "Enregistrer" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Importer" }));
    expect(setDraft).toHaveBeenCalledTimes(1);
    const next = setDraft.mock.calls[0][0](base()) as AppConfig;
    expect(next.layout.items.map((i) => [i.id, i.y])).toEqual([
      ["a", 0],
      ["t1", 3],
    ]);
    expect(copilotTurn).toHaveBeenCalledTimes(1);
    expect(screen.getByText("Widget ajouté")).toBeInTheDocument();
  });

  it("refuse une insertion en conflit : aucun setDraft, proposition annoncée ignorée", async () => {
    const clash = { ...dashboard("text"), layout: { ...dashboard("text").layout } };
    clash.layout.items = [{ ...clash.layout.items[0], id: "a" }];
    const { setDraft } = await askInBuilder(clash);
    await userEvent.click(screen.getByRole("button", { name: "Importer" }));
    expect(setDraft).not.toHaveBeenCalled();
    expect(
      screen.getByText("Proposition ignorée (invalide) : renderEphemeralUi"),
    ).toBeInTheDocument();
  });
});
