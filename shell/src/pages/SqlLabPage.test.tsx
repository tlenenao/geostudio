// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { completionStatus, startCompletion } from "@codemirror/autocomplete";
import { EditorView, runScopeHandlers } from "@codemirror/view";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { http, HttpResponse } from "msw";
import { server } from "../test/msw/server";
import { createItemClient } from "../api/itemClient";
import { ItemClientProvider } from "../api/ItemClientProvider";
import { enableMockAuth } from "../auth/useAuth";
import { SqlLabPage, buildSqlSchema } from "./SqlLabPage";

// Le panneau copilote (SqlLabCopilotPanel → CopilotChat → useMcpToken)
// bascule sur un jeton MCP factice en mode mock plutôt que d'exiger un
// vrai <AuthProvider> react-oidc-context autour de ce Harness — même
// patron que CopilotChat.test.tsx. Sans effet sur les tests existants de
// ce fichier (SqlLabPage n'appelle useAuth()/useMcpToken() nulle part
// ailleurs).
enableMockAuth();

// jsdom n'implémente pas window.matchMedia (piège n°10) ; TriptychLayout
// l'appelle via useNarrowViewport. Stub local, avec vi.unstubAllGlobals()
// en afterEach dès son introduction (même patron que ReportEditPage.test.tsx
// et PipelineBuilderPage.test.tsx) — SqlLabPage ne rendait pas
// TriptychLayout avant ce plan, ce stub est nouveau dans ce fichier.
// jsdom n'implémente ni Range.prototype.getClientRects ni
// Range.prototype.getBoundingClientRect (piège n°10 CLAUDE.md, même classe
// que ResizeObserver/hasPointerCapture/scrollIntoView/PointerEvent) —
// CodeMirror 6 les appelle pour mesurer le texte à chaque rendu. Sans ce
// polyfill minimal, local à ce fichier de test, toute assertion après un
// rendu de <CodeMirror> lève une TypeError asynchrone (rAF de mesure).
if (!Range.prototype.getClientRects) {
  Range.prototype.getClientRects = function () {
    return [] as unknown as DOMRectList;
  };
}
if (!Range.prototype.getBoundingClientRect) {
  Range.prototype.getBoundingClientRect = function () {
    return {
      x: 0,
      y: 0,
      width: 0,
      height: 0,
      top: 0,
      right: 0,
      bottom: 0,
      left: 0,
      toJSON() {
        return this;
      },
    } as DOMRect;
  };
}

function stubMatchMedia(matches: boolean) {
  vi.stubGlobal(
    "matchMedia",
    vi.fn().mockReturnValue({
      matches,
      addEventListener: () => {},
      removeEventListener: () => {},
    }),
  );
}

beforeEach(() => {
  stubMatchMedia(false);
  localStorage.clear();
});
afterEach(() => vi.unstubAllGlobals());

function Harness({ initialEntries }: { initialEntries?: string[] } = {}) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const client = createItemClient({ coreUrl: "https://core.test", getToken: () => "t" });
  return (
    <MemoryRouter initialEntries={initialEntries ?? ["/"]}>
      <QueryClientProvider client={queryClient}>
        <ItemClientProvider client={client}>
          <SqlLabPage />
        </ItemClientProvider>
      </QueryClientProvider>
    </MemoryRouter>
  );
}

test("exécute une requête et affiche le tableau de résultat", async () => {
  let posted: unknown;
  server.use(
    http.post("https://core.test/v1/analytics/sql", async ({ request }) => {
      posted = await request.json();
      return HttpResponse.json({
        columns: ["nom", "surface"],
        rows: [
          ["Parc A", 12],
          ["Parc B", 30],
        ],
        truncated: false,
      });
    }),
  );
  render(<Harness />);
  const textarea = await screen.findByRole("textbox", { name: "Requête SQL" });
  await userEvent.type(textarea, "select nom, surface from parcs");
  await userEvent.click(screen.getByRole("button", { name: "Exécuter" }));
  expect(await screen.findByRole("columnheader", { name: "nom" })).toBeInTheDocument();
  expect(screen.getByRole("cell", { name: "Parc A" })).toBeInTheDocument();
  expect(screen.getByRole("cell", { name: "30" })).toBeInTheDocument();
  await waitFor(() => expect(posted).toEqual({ sql: "select nom, surface from parcs" }));
});

test("affiche l'avis de troncature quand le résultat a été plafonné", async () => {
  server.use(
    http.post("https://core.test/v1/analytics/sql", () =>
      HttpResponse.json({ columns: ["id"], rows: [["1"]], truncated: true }),
    ),
  );
  render(<Harness />);
  const textarea = await screen.findByRole("textbox", { name: "Requête SQL" });
  await userEvent.type(textarea, "select id from x");
  await userEvent.click(screen.getByRole("button", { name: "Exécuter" }));
  expect(await screen.findByText("Résultat tronqué aux 1 premières lignes.")).toBeInTheDocument();
});

test("dit de quand datent les données du lac interrogées (DATA-03)", async () => {
  server.use(
    http.post("https://core.test/v1/analytics/sql", () =>
      HttpResponse.json({
        columns: ["n"],
        rows: [[3]],
        truncated: false,
        asOf: { parcs: "2026-12-06T08:00:00+00:00", arbres: null },
        lagBytes: null,
      }),
    ),
  );
  render(<Harness />);
  const textarea = await screen.findByRole("textbox", { name: "Requête SQL" });
  await userEvent.type(textarea, "select count(*) as n from parcs, arbres");
  await userEvent.click(screen.getByRole("button", { name: "Exécuter" }));
  expect(
    await screen.findByText(/Données du lac à jour au .* — pas encore répliquée : arbres/),
  ).toBeInTheDocument();
});

test("affiche le message d'erreur du serveur et conserve le texte SQL en cas d'échec", async () => {
  server.use(
    http.post("https://core.test/v1/analytics/sql", () =>
      HttpResponse.json(
        {
          errors: [{ field: "sql", code: "sql_error", message: "Parser Error: syntax error" }],
        },
        { status: 400 },
      ),
    ),
  );
  render(<Harness />);
  const textarea = await screen.findByRole("textbox", { name: "Requête SQL" });
  await userEvent.type(textarea, "select * fro x");
  await userEvent.click(screen.getByRole("button", { name: "Exécuter" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Parser Error: syntax error");
  // `textarea` est un div contenteditable (CodeMirror) : `toHaveValue` ne
  // s'applique qu'aux éléments de formulaire natifs (input/textarea/select),
  // le contenu se lit via `textContent` — vérifié empiriquement.
  expect(textarea).toHaveTextContent("select * fro x");
});

test("affiche la ligne et l'extrait SQL quand le message DuckDB porte une position", async () => {
  server.use(
    http.post("https://core.test/v1/analytics/sql", () =>
      HttpResponse.json(
        {
          errors: [
            {
              field: "sql",
              code: "sql_error",
              message:
                'Parser Error: syntax error at or near "fro"\n\nLINE 1: select * fro x\n                ^',
            },
          ],
        },
        { status: 400 },
      ),
    ),
  );
  render(<Harness />);
  const textarea = await screen.findByRole("textbox", { name: "Requête SQL" });
  await userEvent.type(textarea, "select * fro x");
  await userEvent.click(screen.getByRole("button", { name: "Exécuter" }));
  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("Parser Error");
  expect(alert).toHaveTextContent('syntax error at or near "fro"');
  expect(alert).toHaveTextContent("Ligne 1");
  expect(alert).toHaveTextContent("select * fro x");
});

test("enregistre l'historique au succès et recharge une requête passée au clic", async () => {
  server.use(
    http.post("https://core.test/v1/analytics/sql", () =>
      HttpResponse.json({ columns: ["id"], rows: [["1"]], truncated: false }),
    ),
  );
  render(<Harness />);
  const textarea = await screen.findByRole("textbox", { name: "Requête SQL" });
  await userEvent.type(textarea, "select id from x");
  await userEvent.click(screen.getByRole("button", { name: "Exécuter" }));
  await screen.findByRole("columnheader", { name: "id" });
  await userEvent.clear(textarea);
  const historyButton = await screen.findByRole("button", {
    name: "Recharger la requête : select id from x",
  });
  await userEvent.click(historyButton);
  expect(textarea).toHaveTextContent("select id from x");
});

test("restaure la requête sélectionnée dans l'historique via l'URL", async () => {
  localStorage.setItem(
    "geostudio.sqlLab.history.anonymous",
    JSON.stringify([
      { id: "h1", sql: "select 2", executedAt: "2026-09-26T00:00:00Z", status: "ok", rowCount: 1 },
    ]),
  );
  render(<Harness initialEntries={["/analytics/sql?historyId=h1"]} />);
  expect(await screen.findByRole("textbox", { name: /requête/i })).toHaveTextContent("select 2");
});

test("ignore un historyId inconnu dans l'URL sans planter, et laisse le SQL inchangé", async () => {
  localStorage.setItem(
    "geostudio.sqlLab.history.anonymous",
    JSON.stringify([
      { id: "h1", sql: "select 2", executedAt: "2026-09-26T00:00:00Z", status: "ok", rowCount: 1 },
    ]),
  );
  render(<Harness initialEntries={["/analytics/sql?historyId=inconnu"]} />);
  // `toHaveTextContent("")` matcherait n'importe quel contenu (sous-chaîne
  // vide toujours incluse) : comparer le textContent brut à la place.
  expect((await screen.findByRole("textbox", { name: /requête/i })).textContent).toBe("");
});

test("affiche un état vide dans l'onglet Historique tant qu'aucune requête n'a été exécutée", async () => {
  render(<Harness />);
  await screen.findByRole("textbox", { name: "Requête SQL" });
  expect(screen.getByText("Aucune requête exécutée pour l'instant.")).toBeInTheDocument();
});

test("sous viewport étroit, affiche trois onglets Catalogue/Requête/Historique avec Requête actif par défaut", async () => {
  stubMatchMedia(true);
  render(<Harness />);
  const tabs = await screen.findAllByRole("tab");
  expect(tabs.map((t) => t.textContent)).toEqual(["Catalogue", "Requête", "Historique"]);
  const activeTab = tabs.find((t) => t.getAttribute("aria-selected") === "true");
  expect(activeTab).toHaveTextContent("Requête");
});

test("n'affiche pas le panneau copilote quand copilotEnabled est faux (défaut du handler /instance)", async () => {
  render(<Harness />);
  await screen.findByRole("textbox", { name: "Requête SQL" });
  expect(screen.queryByLabelText("Message au copilote")).not.toBeInTheDocument();
});

function collectionsListBody() {
  return {
    collections: [
      {
        id: "parcs",
        title: "Parcs urbains",
        description: "",
        tableName: "parcs",
        isPublic: false,
        editable: true,
        geometryType: "Point",
        srid: 4326,
        pkColumn: "id",
        permissions: { read: true, write: true, delete: true, share: true },
        featureCount: 3,
        owner: "alice",
        attachmentFields: [],
      },
    ],
    numberMatched: 1,
    numberReturned: 1,
  };
}

function mockCollectionsList() {
  return http.get("https://core.test/v1/collections", () =>
    HttpResponse.json(collectionsListBody()),
  );
}

test("propose les colonnes de la collection référencée dans la requête", async () => {
  // Pas de patron `Set<string>`/`fetched` pré-existant dans
  // shell/src/pages/*.test.tsx (grep vérifié, piège n°3 CLAUDE.md) : repli
  // autorisé par le brief — un traqueur local rempli par le handler MSW,
  // même famille que `let posted`/`payload`/`executed` déjà utilisés plus
  // haut dans ce fichier pour vérifier "un appel réseau a bien eu lieu"
  // sans dépendre du rendu du popup natif de complétion CodeMirror (non
  // fiable en jsdom).
  const fetchedSchemaIds = new Set<string>();
  server.use(
    mockCollectionsList(),
    http.get("https://core.test/v1/collections/parcs/schema", () => {
      fetchedSchemaIds.add("parcs");
      return HttpResponse.json({
        collection: "parcs",
        pk: "id",
        geometry: { column: "geom", type: "Point", srid: 4326 },
        fields: [
          { name: "nom", type: "text", required: true },
          { name: "surface", type: "number", required: false },
        ],
      });
    }),
  );
  render(<Harness />);
  const editor = await screen.findByRole("textbox", { name: "Requête SQL" });
  await userEvent.type(editor, "select nom from parcs");
  await waitFor(() => expect(fetchedSchemaIds.has("parcs")).toBe(true));
});

// Revue finale Vague C (point 7) : le `Promise.all` de l'effet
// d'autocomplétion (D54b) perdait TOUT le lot dès qu'une seule collection
// référencée échouait — aucun `.catch()`. Pire, l'id en échec ne rentrait
// jamais dans `schemaByCollection` : à la frappe suivante, il était
// reconsidéré "jamais tenté" et refetché en boucle. Ce test référence 2
// collections dans le SQL, l'une dont le schéma répond en erreur : vérifie
// que (a) l'autre continue de charger normalement et (b) la collection en
// échec n'est interrogée qu'une seule fois malgré 2 frappes supplémentaires
// après le premier échec (pas de boucle de re-fetch).
test("un échec de schéma sur une collection référencée n'empêche pas les autres de charger, et ne boucle pas (point 7)", async () => {
  let parcsFetchCount = 0;
  let batimentsFetchCount = 0;
  server.use(
    http.get("https://core.test/v1/collections", () =>
      HttpResponse.json({
        collections: [
          {
            id: "parcs",
            title: "Parcs urbains",
            description: "",
            tableName: "parcs",
            isPublic: false,
            editable: true,
            geometryType: "Point",
            srid: 4326,
            pkColumn: "id",
            permissions: { read: true, write: true, delete: true, share: true },
            featureCount: 3,
            owner: "alice",
            attachmentFields: [],
          },
          {
            id: "batiments",
            title: "Bâtiments",
            description: "",
            tableName: "batiments",
            isPublic: false,
            editable: true,
            geometryType: "Polygon",
            srid: 4326,
            pkColumn: "id",
            permissions: { read: true, write: true, delete: true, share: true },
            featureCount: 1,
            owner: "alice",
            attachmentFields: [],
          },
        ],
        numberMatched: 2,
        numberReturned: 2,
      }),
    ),
    http.get("https://core.test/v1/collections/parcs/schema", () => {
      parcsFetchCount += 1;
      return HttpResponse.json({
        collection: "parcs",
        pk: "id",
        geometry: { column: "geom", type: "Point", srid: 4326 },
        fields: [{ name: "nom", type: "text", required: true }],
      });
    }),
    http.get("https://core.test/v1/collections/batiments/schema", () => {
      batimentsFetchCount += 1;
      return HttpResponse.json({ detail: "erreur serveur" }, { status: 500 });
    }),
  );
  const warnSpy = vi.spyOn(console, "warn").mockImplementation(() => {});
  render(<Harness />);
  const editor = await screen.findByRole("textbox", { name: "Requête SQL" });
  await userEvent.type(editor, "select nom from parcs join batiments");
  // La collection saine a bien fini par être interrogée malgré l'échec de
  // l'autre dans le même lot (au moins une fois — la frappe caractère par
  // caractère peut légitimement déclencher plus d'une tentative concurrente
  // avant que l'état ne se stabilise, hors périmètre de ce correctif).
  await waitFor(() => expect(parcsFetchCount).toBeGreaterThanOrEqual(1));
  await waitFor(() => expect(batimentsFetchCount).toBeGreaterThanOrEqual(1));
  await waitFor(() =>
    expect(warnSpy).toHaveBeenCalledWith(expect.stringContaining("batiments"), expect.anything()),
  );
  // Snapshot une fois l'état stabilisé (aucune requête en vol restante) :
  // deux frappes de plus ne doivent PLUS jamais rappeler ces schémas, ni la
  // collection saine (déjà connue) ni celle en échec (dont l'échec est
  // désormais mémorisé) — si le correctif n'était pas là, "batiments"
  // (jamais entré dans schemaByCollection) serait reconsidérée "jamais
  // tentée" et refetchée à chaque frappe.
  await new Promise((resolve) => setTimeout(resolve, 0));
  const settledParcsCount = parcsFetchCount;
  const settledBatimentsCount = batimentsFetchCount;
  await userEvent.type(editor, " x");
  await userEvent.type(editor, "y");
  await new Promise((resolve) => setTimeout(resolve, 0));
  expect(parcsFetchCount).toBe(settledParcsCount);
  expect(batimentsFetchCount).toBe(settledBatimentsCount);
  warnSpy.mockRestore();
});

test("affiche le panneau copilote et insère le brouillon SQL généré sans l'exécuter", async () => {
  let executed = false;
  server.use(
    mockCollectionsList(),
    http.get("https://core.test/v1/instance", () =>
      HttpResponse.json({ readOnly: false, copilotEnabled: true }),
    ),
    // GEO-19 (couloir K) : le panneau consomme la route en flux.
    http.post(
      "https://core.test/v1/copilot/turn/stream",
      () =>
        new HttpResponse(
          `event: result\ndata: ${JSON.stringify({
            reply: "Voici un brouillon.",
            clientOps: [{ op: "applySqlDraft", args: { sql: "select 1" } }],
          })}\n\n`,
          { headers: { "Content-Type": "text/event-stream" } },
        ),
    ),
    http.post("https://core.test/v1/analytics/sql", async ({ request }) => {
      executed = true;
      return HttpResponse.json(await request.json());
    }),
  );
  render(<Harness />);
  await userEvent.type(await screen.findByLabelText("Message au copilote"), "une requête simple");
  await userEvent.click(screen.getByRole("button", { name: "Envoyer" }));
  // Le flux se lit en plusieurs microtâches : attendre l'insertion plutôt que le premier rendu.
  await waitFor(() =>
    expect(screen.getByRole("textbox", { name: "Requête SQL" })).toHaveTextContent("select 1"),
  );
  expect(executed).toBe(false);
});

// I1 (revue finale de branche GAP-17) : sans la liste des collections dans
// le contexte, `generate_sql_query` — qui EXIGE un `collectionId` — est
// inutilisable sur SQL Lab avec un vrai fournisseur LLM : aucun des 8 outils
// MCP de l'allowlist du copilote n'énumère les collections (explain_dataset
// omet délibérément `collectionId`, search_collections/list_collections ne
// sont pas allowlistés) et le volet Catalogue de cette page n'est qu'un lien
// de retour. Même mécanisme que `baseCollectionId` déjà passé par
// VisualQueryCopilotPanel.
test("transmet au copilote la liste des collections visibles dans le contexte", async () => {
  let payload: { currentConfig?: { sql?: string; collections?: unknown } } | null = null;
  server.use(
    mockCollectionsList(),
    http.get("https://core.test/v1/instance", () =>
      HttpResponse.json({ readOnly: false, copilotEnabled: true }),
    ),
    http.post("https://core.test/v1/copilot/turn/stream", async ({ request }) => {
      payload = (await request.json()) as typeof payload;
      return new HttpResponse(`event: result\ndata: {"reply": "ok", "clientOps": []}\n\n`, {
        headers: { "Content-Type": "text/event-stream" },
      });
    }),
  );
  render(<Harness />);
  await userEvent.type(await screen.findByLabelText("Message au copilote"), "les parcs");
  await waitFor(() => expect(screen.getByRole("button", { name: "Envoyer" })).toBeEnabled());
  await userEvent.click(screen.getByRole("button", { name: "Envoyer" }));
  await waitFor(() => expect(payload).not.toBeNull());
  expect(payload!.currentConfig).toEqual({
    sql: "",
    collections: [{ id: "parcs", title: "Parcs urbains" }],
  });
});

test("P25.15 : NULL se distingue d'une chaîne vide dans le résultat", async () => {
  server.use(
    http.post("https://core.test/v1/analytics/sql", () =>
      HttpResponse.json({ columns: ["a", "b"], rows: [[null, ""]], truncated: false }),
    ),
  );
  render(<Harness />);
  const editor = await screen.findByRole("textbox", { name: "Requête SQL" });
  await userEvent.type(editor, "select 1");
  await userEvent.click(screen.getByRole("button", { name: "Exécuter" }));
  expect(await screen.findByText("NULL")).toBeInTheDocument();
  expect(screen.getAllByRole("cell").map((c) => c.textContent)).toEqual(["NULL", ""]);
});

test("P25.14 : buildSqlSchema liste chaque collection avec son titre, colonnes si connues", () => {
  const schema = buildSqlSchema(
    [
      { id: "ingest_a", title: "Parcs" },
      { id: "ingest_b", title: "Rues" },
    ],
    { ingest_a: ["nom"] },
  );
  expect(schema.ingest_a).toEqual({
    self: { label: "ingest_a", type: "table", detail: "Parcs" },
    children: ["nom"],
  });
  expect(Object.keys(schema)).toEqual(["ingest_a", "ingest_b"]);
});

async function openCompletion(): Promise<EditorView> {
  const { container } = render(<Harness />);
  const dom = await waitFor(() => {
    const el = container.querySelector(".cm-editor");
    if (!el) throw new Error("éditeur absent");
    return el as HTMLElement;
  });
  const view = EditorView.findFromDOM(dom)!;
  view.dispatch({ changes: { from: 0, insert: "SEL" }, selection: { anchor: 3 } });
  startCompletion(view);
  await waitFor(() => expect(completionStatus(view.state)).toBe("active"));
  // La liste n'accepte une validation qu'après son délai d'interaction
  // (interactionDelay, 75 ms) : sans cette attente, Entrée passe toujours
  // et le test donnait un faux positif (constaté pendant la rédaction).
  await new Promise((resolve) => setTimeout(resolve, 150));
  return view;
}

test("Entrée insère une ligne même avec la liste de complétion ouverte (REV-280c)", async () => {
  const view = await openCompletion();
  runScopeHandlers(view, new KeyboardEvent("keydown", { key: "Enter" }), "editor");
  expect(view.state.doc.toString()).toBe("SEL\n");
});

test("Tab accepte la complétion (REV-280c)", async () => {
  const view = await openCompletion();
  runScopeHandlers(view, new KeyboardEvent("keydown", { key: "Tab" }), "editor");
  expect(view.state.doc.toString().toLowerCase()).toBe("select");
});

// REV-265 : la liste des collections arrive APRÈS la restauration du SQL
// depuis ?historyId= — l'effet D54b ne dépendait que de [sql] et ne se
// relançait jamais : aucune autocomplétion sans frappe supplémentaire.
test("REV-265 : SQL restauré avant la liste des collections → schéma chargé sans frappe", async () => {
  localStorage.setItem(
    "geostudio.sqlLab.history.anonymous",
    JSON.stringify([
      {
        id: "h1",
        sql: "select nom from parcs",
        executedAt: "2026-09-26T00:00:00Z",
        status: "ok",
        rowCount: 1,
      },
    ]),
  );
  let releaseCollections!: () => void;
  const collectionsGate = new Promise<void>((resolve) => {
    releaseCollections = resolve;
  });
  const fetchedSchemaIds = new Set<string>();
  server.use(
    http.get("https://core.test/v1/collections", async () => {
      await collectionsGate;
      return HttpResponse.json(collectionsListBody());
    }),
    http.get("https://core.test/v1/collections/parcs/schema", () => {
      fetchedSchemaIds.add("parcs");
      return HttpResponse.json({
        collection: "parcs",
        pk: "id",
        geometry: { column: "geom", type: "Point", srid: 4326 },
        fields: [{ name: "nom", type: "text", required: true }],
      });
    }),
  );
  render(<Harness initialEntries={["/analytics/sql?historyId=h1"]} />);
  expect(await screen.findByRole("textbox", { name: /requête/i })).toHaveTextContent(
    "select nom from parcs",
  );
  expect(fetchedSchemaIds.has("parcs")).toBe(false);
  releaseCollections();
  await waitFor(() => expect(fetchedSchemaIds.has("parcs")).toBe(true));
});

test("REV-216 : une entrée d'historique en erreur annonce « Statut : Échoué »", async () => {
  localStorage.setItem(
    "geostudio.sqlLab.history.anonymous",
    JSON.stringify([
      {
        id: "h1",
        sql: "select 2",
        executedAt: "2026-09-26T00:00:00Z",
        status: "error",
        rowCount: 0,
      },
    ]),
  );
  render(<Harness />);
  expect(await screen.findByText("Statut : Échoué")).toBeInTheDocument();
});

test("AUD-062 : enregistre la requête sous un nom, la recharge et la supprime", async () => {
  const saved: { id: string; name: string; sql: string }[] = [];
  let posted: unknown;
  server.use(
    http.get("https://core.test/v1/analytics/sql/saved", () =>
      HttpResponse.json(
        saved.map((q) => ({ ...q, createdAt: "2026-10-19T00:00:00Z", updatedAt: "" })),
      ),
    ),
    http.post("https://core.test/v1/analytics/sql/saved", async ({ request }) => {
      posted = await request.json();
      saved.push({ id: "q1", ...(posted as { name: string; sql: string }) });
      return HttpResponse.json({ ...saved[0], createdAt: "", updatedAt: "" }, { status: 201 });
    }),
    http.delete("https://core.test/v1/analytics/sql/saved/q1", () => {
      saved.length = 0;
      return new HttpResponse(null, { status: 204 });
    }),
  );
  render(<Harness />);
  const editor = await screen.findByRole("textbox", { name: "Requête SQL" });
  await userEvent.type(editor, "select 1");
  await userEvent.type(screen.getByRole("textbox", { name: "Nom d'enregistrement" }), "Mon test");
  await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
  await waitFor(() => expect(posted).toEqual({ name: "Mon test", sql: "select 1" }));
  const load = await screen.findByRole("button", {
    name: "Charger la requête enregistrée « Mon test »",
  });
  await userEvent.click(load);
  await userEvent.click(
    screen.getByRole("button", { name: "Supprimer la requête enregistrée « Mon test »" }),
  );
  expect(await screen.findByText("Aucune requête enregistrée.")).toBeInTheDocument();
});
