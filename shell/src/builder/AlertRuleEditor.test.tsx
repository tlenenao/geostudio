// SPDX-License-Identifier: Apache-2.0
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi, type Mock } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ApiError } from "../api/ApiError";
import { ItemClientProvider } from "../api/ItemClientProvider";
import type { AlertEvaluation, AlertRuleSummary, ItemClient } from "../api/types";
import { AlertRuleEditor } from "./AlertRuleEditor";

function renderWithClient(client: Partial<ItemClient>) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <ItemClientProvider client={client as ItemClient}>
        <AlertRuleEditor datasetItemId="ds-1" owner="alice" />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
}

test("renders the list of existing rules with their firing state", async () => {
  const listAlertRulesForDataset = vi
    .fn()
    .mockResolvedValue([{ itemId: "rule-1", title: "High counts" }] satisfies AlertRuleSummary[]);
  const getAlertEvaluations = vi.fn().mockResolvedValue([
    {
      id: "e1",
      value: 150,
      state: "firing",
      transitioned: true,
      error: null,
      createdAt: "2026-08-07T00:00:00Z",
    },
  ] satisfies AlertEvaluation[]);
  renderWithClient({ listAlertRulesForDataset, getAlertEvaluations });

  expect(await screen.findByText("High counts")).toBeInTheDocument();
  expect(await screen.findByText("Déclenchée")).toBeInTheDocument();
  expect(screen.getByText(/valeur 150/)).toBeInTheDocument();
});

test("creating a rule calls createAlertRuleItem with the form values", async () => {
  const listAlertRulesForDataset = vi.fn().mockResolvedValue([]);
  const createAlertRuleItem = vi.fn().mockResolvedValue({ pk: "rule-2" });
  renderWithClient({ listAlertRulesForDataset, createAlertRuleItem });

  await userEvent.type(await screen.findByLabelText("Nom de la règle"), "Trop de signalements");
  await userEvent.type(screen.getByLabelText("Condition (expression)"), "value > 50");
  await userEvent.click(screen.getByLabelText("URL du webhook"));
  await userEvent.type(screen.getByLabelText("URL du webhook"), "https://example.test/hook");
  await userEvent.click(screen.getByRole("button", { name: "Créer la règle" }));

  await waitFor(() => expect(createAlertRuleItem).toHaveBeenCalledTimes(1));
  const call = createAlertRuleItem.mock.calls[0][0];
  expect(call.alert.datasetItemId).toBe("ds-1");
  expect(call.alert.condition.expr).toBe("value > 50");
  expect(call.alert.channels).toEqual([{ kind: "webhook", url: "https://example.test/hook" }]);
});

test("shows an error banner instead of a silent empty list when the rules fetch fails", async () => {
  const listAlertRulesForDataset = vi.fn().mockRejectedValue(new Error("Request failed: 500"));
  renderWithClient({ listAlertRulesForDataset });

  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Impossible de charger les règles d'alerte.",
  );
});

test("le canal email envoie AlertChannelEmail avec smtpSecretName choisi via SecretParamSelect", async () => {
  const listAlertRulesForDataset = vi.fn().mockResolvedValue([]);
  const createAlertRuleItem = vi.fn().mockResolvedValue({ pk: "rule-3" });
  const listSecrets = vi
    .fn()
    .mockResolvedValue([
      { id: "s1", name: "smtp-prod", kind: "smtp", createdAt: "", updatedAt: "" },
    ]);
  renderWithClient({ listAlertRulesForDataset, createAlertRuleItem, listSecrets });

  await userEvent.type(await screen.findByLabelText("Nom de la règle"), "R");
  await userEvent.type(screen.getByLabelText("Condition (expression)"), "value > 1");
  await userEvent.selectOptions(screen.getByLabelText("Canal"), "email");
  await userEvent.type(screen.getByLabelText("Destinataire"), "a@b.c");
  await waitFor(() =>
    expect(screen.getByRole("option", { name: "smtp-prod" })).toBeInTheDocument(),
  );
  await userEvent.selectOptions(screen.getByLabelText("secretName"), "smtp-prod");
  await userEvent.click(screen.getByRole("button", { name: "Créer la règle" }));

  await waitFor(() => expect(createAlertRuleItem).toHaveBeenCalledTimes(1));
  const call = createAlertRuleItem.mock.calls[0][0];
  expect(call.alert.channels).toEqual([
    { kind: "email", to: "a@b.c", smtpSecretName: "smtp-prod" },
  ]);
});

test("la requête envoyée reflète agg/field/p choisis, pas {agg:'count'} figé", async () => {
  const listAlertRulesForDataset = vi.fn().mockResolvedValue([]);
  const createAlertRuleItem = vi.fn().mockResolvedValue({ pk: "rule-4" });
  renderWithClient({ listAlertRulesForDataset, createAlertRuleItem });

  await userEvent.type(await screen.findByLabelText("Nom de la règle"), "R");
  await userEvent.type(screen.getByLabelText("Condition (expression)"), "value > 1");
  await userEvent.click(screen.getByLabelText("URL du webhook"));
  await userEvent.type(screen.getByLabelText("URL du webhook"), "https://example.test/hook");
  await userEvent.selectOptions(screen.getByLabelText("Agrégat"), "percentile");
  await userEvent.type(screen.getByLabelText("Champ"), "amount");
  await userEvent.clear(screen.getByLabelText("Centile"));
  await userEvent.type(screen.getByLabelText("Centile"), "90");
  await userEvent.click(screen.getByRole("button", { name: "Créer la règle" }));

  await waitFor(() => expect(createAlertRuleItem).toHaveBeenCalledTimes(1));
  const call = createAlertRuleItem.mock.calls[0][0];
  expect(call.alert.query).toEqual({ agg: "percentile", field: "amount", p: 90 });
});

test("l'agrégat count n'envoie ni field ni p", async () => {
  const listAlertRulesForDataset = vi.fn().mockResolvedValue([]);
  const createAlertRuleItem = vi.fn().mockResolvedValue({ pk: "rule-5" });
  renderWithClient({ listAlertRulesForDataset, createAlertRuleItem });

  await userEvent.type(await screen.findByLabelText("Nom de la règle"), "R");
  await userEvent.type(screen.getByLabelText("Condition (expression)"), "value > 1");
  await userEvent.click(screen.getByLabelText("URL du webhook"));
  await userEvent.type(screen.getByLabelText("URL du webhook"), "https://example.test/hook");
  await userEvent.click(screen.getByRole("button", { name: "Créer la règle" }));

  await waitFor(() => expect(createAlertRuleItem).toHaveBeenCalledTimes(1));
  const call = createAlertRuleItem.mock.calls[0][0];
  expect(call.alert.query).toEqual({ agg: "count" });
});

test("affiche un bouton Charger plus quand la page d'évaluations est pleine, et récupère une page plus grande au clic", async () => {
  const listAlertRulesForDataset = vi
    .fn()
    .mockResolvedValue([
      { itemId: "rule-1", title: "Historique complet" },
    ] satisfies AlertRuleSummary[]);
  const fullPage: AlertEvaluation[] = Array.from({ length: 100 }, (_, i) => ({
    id: `e${i}`,
    value: i,
    state: "ok",
    transitioned: false,
    error: null,
    createdAt: "2026-08-07T00:00:00Z",
  }));
  const getAlertEvaluations = vi.fn().mockResolvedValue(fullPage);
  renderWithClient({ listAlertRulesForDataset, getAlertEvaluations });

  expect(await screen.findByText("Historique complet")).toBeInTheDocument();
  const loadMoreButton = await screen.findByRole("button", { name: "Charger plus" });

  await userEvent.click(loadMoreButton);

  await waitFor(() => expect(getAlertEvaluations).toHaveBeenCalledTimes(2));
  expect(getAlertEvaluations).toHaveBeenLastCalledWith("rule-1", {
    limit: 200,
    offset: undefined,
  });
});

test("n'affiche pas de bouton Charger plus quand la page d'évaluations n'est pas pleine", async () => {
  const listAlertRulesForDataset = vi
    .fn()
    .mockResolvedValue([
      { itemId: "rule-1", title: "Peu d'historique" },
    ] satisfies AlertRuleSummary[]);
  const getAlertEvaluations = vi.fn().mockResolvedValue([
    {
      id: "e1",
      value: 1,
      state: "ok",
      transitioned: false,
      error: null,
      createdAt: "2026-08-07T00:00:00Z",
    },
  ] satisfies AlertEvaluation[]);
  renderWithClient({ listAlertRulesForDataset, getAlertEvaluations });

  expect(await screen.findByText("Peu d'historique")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Charger plus" })).not.toBeInTheDocument();
});

test("le bouton Exécuter maintenant déclenche une évaluation", async () => {
  const listAlertRulesForDataset = vi
    .fn()
    .mockResolvedValue([{ itemId: "rule-1", title: "High counts" }] satisfies AlertRuleSummary[]);
  const getAlertEvaluations = vi.fn().mockResolvedValue([]);
  const evaluateAlertRule = vi.fn().mockResolvedValue({ evaluationId: "e1" });
  renderWithClient({ listAlertRulesForDataset, getAlertEvaluations, evaluateAlertRule });

  await screen.findByText("High counts");
  await userEvent.click(screen.getByRole("button", { name: "Exécuter maintenant" }));

  await waitFor(() => expect(evaluateAlertRule).toHaveBeenCalledWith("rule-1"));
});

test("shows a save error inline instead of failing silently", async () => {
  const listAlertRulesForDataset = vi.fn().mockResolvedValue([]);
  const createAlertRuleItem = vi.fn().mockRejectedValue(new Error("Request failed: 422"));
  renderWithClient({ listAlertRulesForDataset, createAlertRuleItem });

  await userEvent.type(await screen.findByLabelText("Nom de la règle"), "R");
  await userEvent.type(screen.getByLabelText("Condition (expression)"), "value > 1");
  await userEvent.click(screen.getByLabelText("URL du webhook"));
  await userEvent.type(screen.getByLabelText("URL du webhook"), "https://example.test/hook");
  await userEvent.click(screen.getByRole("button", { name: "Créer la règle" }));

  expect(await screen.findByRole("alert")).toHaveTextContent("Échec de la création de la règle.");
});

test("shows the delivery failure of the latest evaluation (P20.01) and the evaluation error (P20.07)", async () => {
  const listAlertRulesForDataset = vi
    .fn()
    .mockResolvedValue([{ itemId: "rule-1", title: "R" }] satisfies AlertRuleSummary[]);
  const getAlertEvaluations = vi.fn().mockResolvedValue([
    {
      id: "e1",
      value: 3,
      state: "firing",
      transitioned: true,
      error: null,
      notifyStatus: "failed",
      notifyError: "webhook: 500",
      createdAt: "2026-08-07T00:00:00Z",
    },
  ] satisfies AlertEvaluation[]);
  const evaluateAlertRule = vi.fn().mockRejectedValue(new Error("boom"));
  renderWithClient({ listAlertRulesForDataset, getAlertEvaluations, evaluateAlertRule });

  expect(await screen.findByText(/Notification non livrée : webhook: 500/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Exécuter maintenant" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Impossible de lancer l'évaluation.");
});

const EXISTING_ALERT = {
  datasetItemId: "ds-1",
  query: { agg: "count" },
  condition: { expr: "value > 100" },
  refreshPolicy: { enabled: true, cron: "*/15 * * * *" },
  channels: [{ kind: "webhook", url: "https://example.test/hook" }],
  messageTemplate: "m",
  baseVersion: 3,
};

function editableClient(overrides: Record<string, Mock> = {}) {
  return {
    listAlertRulesForDataset: vi
      .fn()
      .mockResolvedValue([{ itemId: "rule-1", title: "High counts" }]),
    getAlertEvaluations: vi.fn().mockResolvedValue([]),
    getAlertRuleConfig: vi.fn().mockResolvedValue(EXISTING_ALERT),
    saveAlertRuleConfig: vi.fn().mockResolvedValue(4),
    ...overrides,
  };
}

test("REV-271 : Modifier charge la règle, Mettre à jour envoie la version lue puis revient en création", async () => {
  const client = editableClient();
  renderWithClient(client);

  await userEvent.click(await screen.findByRole("button", { name: "Modifier" }));
  const expr = await screen.findByDisplayValue("value > 100");
  await userEvent.clear(expr);
  await userEvent.type(expr, "value > 200");
  await userEvent.click(screen.getByRole("button", { name: "Mettre à jour la règle" }));

  await waitFor(() => expect(client.saveAlertRuleConfig).toHaveBeenCalledTimes(1));
  const [pk, payload] = client.saveAlertRuleConfig.mock.calls[0];
  expect(pk).toBe("rule-1");
  expect(payload.baseVersion).toBe(3);
  expect(payload.condition.expr).toBe("value > 200");
  expect(payload.messageTemplate).toBe("m");
  expect(await screen.findByRole("button", { name: "Créer la règle" })).toBeInTheDocument();
});

test("REV-271 : un 412 affiche le conflit ; Recharger relit la règle avec la nouvelle version", async () => {
  const client = editableClient({
    getAlertRuleConfig: vi
      .fn()
      .mockResolvedValueOnce(EXISTING_ALERT)
      .mockResolvedValue({ ...EXISTING_ALERT, condition: { expr: "value > 999" }, baseVersion: 9 }),
    saveAlertRuleConfig: vi
      .fn()
      .mockRejectedValueOnce(new ApiError(412, { detail: "stale" }))
      .mockResolvedValue(10),
  });
  renderWithClient(client);

  await userEvent.click(await screen.findByRole("button", { name: "Modifier" }));
  await screen.findByDisplayValue("value > 100");
  await userEvent.click(screen.getByRole("button", { name: "Mettre à jour la règle" }));

  expect(await screen.findByText(/modifié ailleurs/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Recharger la dernière version" }));
  expect(await screen.findByDisplayValue("value > 999")).toBeInTheDocument();

  await userEvent.click(screen.getByRole("button", { name: "Mettre à jour la règle" }));
  await waitFor(() => expect(client.saveAlertRuleConfig).toHaveBeenCalledTimes(2));
  expect(client.saveAlertRuleConfig.mock.calls[1][1].baseVersion).toBe(9);
});

test("REV-271 : Annuler la modification revient au formulaire de création sans enregistrer", async () => {
  const client = editableClient();
  renderWithClient(client);
  await userEvent.click(await screen.findByRole("button", { name: "Modifier" }));
  await screen.findByDisplayValue("value > 100");
  await userEvent.click(screen.getByRole("button", { name: "Annuler la modification" }));
  expect(await screen.findByRole("button", { name: "Créer la règle" })).toBeInTheDocument();
  expect(client.saveAlertRuleConfig).not.toHaveBeenCalled();
});

test("K05 : persistance, fenêtre et silence partent dans la règle créée", async () => {
  const listAlertRulesForDataset = vi.fn().mockResolvedValue([]);
  const createAlertRuleItem = vi.fn().mockResolvedValue({ pk: "rule-9" });
  renderWithClient({ listAlertRulesForDataset, createAlertRuleItem });

  await userEvent.type(await screen.findByLabelText("Nom de la règle"), "R");
  await userEvent.type(screen.getByLabelText("Condition (expression)"), "value > 1");
  await userEvent.type(screen.getByLabelText("URL du webhook"), "https://example.test/hook");
  const forEvaluations = screen.getByLabelText("Évaluations consécutives avant déclenchement");
  await userEvent.clear(forEvaluations);
  await userEvent.type(forEvaluations, "3");
  await userEvent.type(
    screen.getByLabelText("Fenêtre : champ date/heure (optionnel)"),
    "reported_at",
  );
  const minutes = screen.getByLabelText("Fenêtre : durée en minutes");
  await userEvent.clear(minutes);
  await userEvent.type(minutes, "30");
  await userEvent.type(screen.getByLabelText("Silence jusqu'au (optionnel)"), "2026-12-31T10:00");
  await userEvent.click(screen.getByRole("button", { name: "Créer la règle" }));

  await waitFor(() => expect(createAlertRuleItem).toHaveBeenCalledTimes(1));
  const alert = createAlertRuleItem.mock.calls[0][0].alert;
  expect(alert.condition).toEqual({ expr: "value > 1", forEvaluations: 3 });
  expect(alert.window).toEqual({ field: "reported_at", minutes: 30 });
  expect(alert.silencedUntil).toBe(new Date("2026-12-31T10:00").toISOString());
});

test("K05 : sans fenêtre ni silence, la règle part avec null ; persistance vidée = 1", async () => {
  const listAlertRulesForDataset = vi.fn().mockResolvedValue([]);
  const createAlertRuleItem = vi.fn().mockResolvedValue({ pk: "rule-9" });
  renderWithClient({ listAlertRulesForDataset, createAlertRuleItem });
  await userEvent.type(await screen.findByLabelText("Nom de la règle"), "R");
  await userEvent.clear(screen.getByLabelText("Évaluations consécutives avant déclenchement"));
  await userEvent.type(screen.getByLabelText("Condition (expression)"), "value > 1");
  await userEvent.type(screen.getByLabelText("URL du webhook"), "https://example.test/hook");
  await userEvent.click(screen.getByRole("button", { name: "Créer la règle" }));
  await waitFor(() => expect(createAlertRuleItem).toHaveBeenCalledTimes(1));
  const alert = createAlertRuleItem.mock.calls[0][0].alert;
  expect(alert.window).toBeNull();
  expect(alert.silencedUntil).toBeNull();
  expect(alert.condition.forEvaluations).toBe(1);
});

const FIRING = {
  id: "e1",
  value: 3,
  state: "firing",
  transitioned: true,
  error: null,
  createdAt: "2026-08-07T00:00:00Z",
} satisfies AlertEvaluation;

test("K05 : Accuser réception vise la dernière évaluation terminale, même derrière une pending", async () => {
  const acknowledgeAlertRule = vi.fn().mockResolvedValue({ ...FIRING, acknowledgedBy: "u" });
  renderWithClient({
    listAlertRulesForDataset: vi.fn().mockResolvedValue([{ itemId: "rule-1", title: "R" }]),
    getAlertEvaluations: vi
      .fn()
      .mockResolvedValue([
        { ...FIRING, id: "e2", state: "pending", value: null, transitioned: false },
        FIRING,
      ]),
    acknowledgeAlertRule,
  });
  await userEvent.click(await screen.findByRole("button", { name: "Accuser réception" }));
  await waitFor(() => expect(acknowledgeAlertRule).toHaveBeenCalledWith("rule-1"));
});

test("K05 : un épisode déjà accusé n'offre plus le bouton et affiche l'accusé", async () => {
  renderWithClient({
    listAlertRulesForDataset: vi.fn().mockResolvedValue([{ itemId: "rule-1", title: "R" }]),
    getAlertEvaluations: vi.fn().mockResolvedValue([
      {
        ...FIRING,
        notifyStatus: "silenced",
        acknowledgedBy: "u",
        acknowledgedAt: "2026-08-07T01:00:00Z",
      },
    ]),
  });
  expect(await screen.findByText(/Accusée le/)).toBeInTheDocument();
  expect(screen.getByText("Notification suspendue (silence en cours)")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Accuser réception" })).not.toBeInTheDocument();
});

test("K05 : modifier un seuil composé conserve ses mesures", async () => {
  const query = {
    measures: [
      { agg: "count", label: "n" },
      { agg: "sum", field: "x", label: "s" },
    ],
  };
  const client = editableClient({
    getAlertRuleConfig: vi.fn().mockResolvedValue({
      ...EXISTING_ALERT,
      query,
      condition: { expr: "n > 1 AND s < 5", forEvaluations: 2 },
      window: { field: "reported_at", minutes: 15 },
    }),
  });
  renderWithClient(client);
  await userEvent.click(await screen.findByRole("button", { name: "Modifier" }));
  await screen.findByDisplayValue("n > 1 AND s < 5");
  await userEvent.click(screen.getByRole("button", { name: "Mettre à jour la règle" }));
  await waitFor(() => expect(client.saveAlertRuleConfig).toHaveBeenCalledTimes(1));
  const payload = client.saveAlertRuleConfig.mock.calls[0][1];
  expect(payload.query).toEqual(query);
  expect(payload.condition.forEvaluations).toBe(2);
  expect(payload.window).toEqual({ field: "reported_at", minutes: 15 });
});
