// SPDX-License-Identifier: Apache-2.0
import { useState } from "react";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { _resetRegistry, getWidget } from "../registry";
import { registerBuiltinWidgets } from "./index";
import { ItemClientProvider } from "../../api/ItemClientProvider";
import type { CollectionSchema, DataSource, ItemClient } from "../../api/types";
import type { WidgetContext } from "../registry";
import { ActionBus } from "../ActionBus";
import { FeatureValidationError } from "../../api/itemClient";
import { ApiError } from "../../api/ApiError";
import { t } from "../../i18n";
import type { FormField } from "./form";
import { expectTokenizedClasses } from "../../ui/kit/testUtils";

beforeEach(() => {
  // Radix (Checkbox du kit) appelle ResizeObserver, absent de jsdom : stub local au fichier.
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  );
  _resetRegistry();
  registerBuiltinWidgets();
});

// jsdom n'implémente pas URL.createObjectURL/revokeObjectURL (consommés par
// AttachmentFieldInput.handleDownload) — stub local au fichier, jamais dans
// setup.ts (piège n°10, CLAUDE.md), même patron qu'ExplorerMenu.test.tsx.
afterEach(() => {
  vi.unstubAllGlobals();
});

const schema: CollectionSchema = {
  collection: "incidents",
  pk: "id",
  geometry: { column: "geom", type: "Point", srid: 4326 },
  fields: [
    { name: "titre", type: "string", required: true, maxLength: 120 },
    { name: "gravite", type: "enum", required: true, values: ["faible", "moyenne", "haute"] },
    { name: "nb_victimes", type: "integer", required: false },
  ],
};

const dataSources: DataSource[] = [
  { id: "ds1", type: "features", service: "core", layer: "incidents", query: {} },
];

function renderPanel(
  initialProps: Record<string, unknown>,
  onChange = vi.fn(),
  clientOverrides: Partial<ItemClient> = {},
) {
  const client = {
    getCollectionSchema: vi.fn().mockResolvedValue(schema),
    ...clientOverrides,
  } as unknown as ItemClient;
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const Panel = getWidget("form")!.PropsPanel;

  // Wrapper feeds onChange back into props, like the real builder host does,
  // so controlled inputs (e.g. field label) reflect what was just typed
  // across multiple keystrokes instead of resetting to the initial value.
  function Wrapper() {
    const [props, setProps] = useState(initialProps);
    return (
      <Panel
        props={props}
        dataSources={dataSources}
        onChange={(next) => {
          onChange(next);
          setProps(next);
        }}
      />
    );
  }

  const { container } = render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client}>
        <Wrapper />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  return { onChange, client, container };
}

test("form widget is registered with submitted/failed events and reset/loadRecord actions", () => {
  const def = getWidget("form")!;
  expect(def.label).toBe("Formulaire");
  expect(def.events).toEqual(["submitted", "failed"]);
  expect(def.actions).toEqual(["reset", "loadRecord"]);
  expect(def.defaultProps).toEqual({
    dataSourceId: "",
    fields: [],
    submitLabel: "Enregistrer",
    geometryType: null,
  });
});

test("props panel shows the shared LoadingState (role=status, spinner) while the schema is in flight", () => {
  renderPanel(
    { dataSourceId: "ds1", fields: [], submitLabel: "Enregistrer", geometryType: null },
    vi.fn(),
    { getCollectionSchema: vi.fn(() => new Promise<CollectionSchema>(() => {})) },
  );
  const status = screen.getByRole("status");
  expect(status).toHaveTextContent("Chargement du schéma…");
  expect(status.querySelector('[aria-hidden="true"]')).not.toBeNull();
});

test("props panel offers a button to load fields once the schema resolves", async () => {
  const { onChange, container } = renderPanel({
    dataSourceId: "ds1",
    fields: [],
    submitLabel: "Enregistrer",
    geometryType: null,
  });
  const button = await screen.findByRole("button", { name: "Charger les champs du schéma" });
  // SP-B12c : pas de couleur Tailwind de palette codée en dur — un token
  // --gs-* à la place.
  expectTokenizedClasses(container);
  await userEvent.click(button);
  expect(onChange).toHaveBeenCalledWith({
    dataSourceId: "ds1",
    submitLabel: "Enregistrer",
    geometryType: "Point",
    fields: [
      {
        name: "titre",
        type: "string",
        label: "titre",
        order: 0,
        hidden: false,
        required: true,
        maxLength: 120,
      },
      {
        name: "gravite",
        type: "enum",
        label: "gravite",
        order: 1,
        hidden: false,
        required: true,
        values: ["faible", "moyenne", "haute"],
      },
      {
        name: "nb_victimes",
        type: "integer",
        label: "nb_victimes",
        order: 2,
        hidden: false,
        required: false,
      },
    ],
  });
});

test("props panel hides the load button once fields are already loaded", () => {
  const { container } = renderPanel({
    dataSourceId: "ds1",
    fields: [
      { name: "titre", type: "string", label: "Titre", order: 0, hidden: false, required: true },
    ],
    submitLabel: "Enregistrer",
    geometryType: null,
  });
  expect(
    screen.queryByRole("button", { name: "Charger les champs du schéma" }),
  ).not.toBeInTheDocument();
  // SP-B12c : pas de couleur Tailwind de palette codée en dur — un token
  // --gs-* à la place (couvre FieldOverrides).
  expectTokenizedClasses(container);
});

test("props panel shows an error when the schema fails to load", async () => {
  renderPanel(
    { dataSourceId: "ds1", fields: [], submitLabel: "Enregistrer", geometryType: null },
    vi.fn(),
    { getCollectionSchema: vi.fn().mockRejectedValue(new Error("nope")) },
  );
  expect(await screen.findByRole("alert")).toHaveTextContent(/schéma introuvable/i);
});

test("props panel shows nothing schema-related when no data source is bound", () => {
  renderPanel({ dataSourceId: "", fields: [], submitLabel: "Enregistrer", geometryType: null });
  expect(
    screen.queryByRole("button", { name: "Charger les champs du schéma" }),
  ).not.toBeInTheDocument();
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
});

const loadedFields = [
  {
    name: "titre",
    type: "string" as const,
    label: "titre",
    order: 0,
    hidden: false,
    required: true,
    maxLength: 120,
  },
  {
    name: "gravite",
    type: "enum" as const,
    label: "gravite",
    order: 1,
    hidden: false,
    required: true,
    values: ["faible", "moyenne", "haute"],
  },
  {
    name: "nb_victimes",
    type: "integer" as const,
    label: "nb_victimes",
    order: 2,
    hidden: false,
    required: false,
  },
];

test("field overrides let you rename a field's label", async () => {
  const { onChange } = renderPanel({
    dataSourceId: "ds1",
    fields: loadedFields,
    submitLabel: "Enregistrer",
    geometryType: "Point",
  });
  const input = await screen.findByLabelText("Label du champ titre");
  await userEvent.clear(input);
  await userEvent.type(input, "Titre de l'incident");
  const lastCall = onChange.mock.calls[onChange.mock.calls.length - 1][0];
  expect(lastCall.fields.find((f: { name: string }) => f.name === "titre").label).toBe(
    "Titre de l'incident",
  );
});

test("field overrides toggle hidden and required", async () => {
  const { onChange } = renderPanel({
    dataSourceId: "ds1",
    fields: loadedFields,
    submitLabel: "Enregistrer",
    geometryType: "Point",
  });
  await userEvent.click(await screen.findByLabelText("Masquer nb_victimes"));
  const lastCall = onChange.mock.calls[onChange.mock.calls.length - 1][0];
  expect(lastCall.fields.find((f: { name: string }) => f.name === "nb_victimes").hidden).toBe(true);
});

test("field overrides set min/max on a numeric field", async () => {
  const { onChange } = renderPanel({
    dataSourceId: "ds1",
    fields: loadedFields,
    submitLabel: "Enregistrer",
    geometryType: "Point",
  });
  await userEvent.type(await screen.findByLabelText("Min nb_victimes"), "0");
  const lastCall = onChange.mock.calls[onChange.mock.calls.length - 1][0];
  expect(lastCall.fields.find((f: { name: string }) => f.name === "nb_victimes").min).toBe(0);
});

test("field overrides set a validation pattern on a string field", async () => {
  const { onChange } = renderPanel({
    dataSourceId: "ds1",
    fields: loadedFields,
    submitLabel: "Enregistrer",
    geometryType: "Point",
  });
  // "[" is a special-key delimiter for userEvent.type; double it to type a literal "[". "]" alone is literal.
  await userEvent.type(await screen.findByLabelText("Motif titre"), "^[[A-Z]");
  const lastCall = onChange.mock.calls[onChange.mock.calls.length - 1][0];
  expect(lastCall.fields.find((f: { name: string }) => f.name === "titre").pattern).toBe("^[A-Z]");
});

test("field overrides do not offer min/max/pattern for an enum field", async () => {
  renderPanel({
    dataSourceId: "ds1",
    fields: loadedFields,
    submitLabel: "Enregistrer",
    geometryType: "Point",
  });
  await screen.findByLabelText("Label du champ gravite");
  expect(screen.queryByLabelText("Min gravite")).not.toBeInTheDocument();
  expect(screen.queryByLabelText("Motif gravite")).not.toBeInTheDocument();
});

test("dragging a field row onto another reorders the list and renumbers order", async () => {
  const { onChange } = renderPanel({
    dataSourceId: "ds1",
    fields: loadedFields,
    submitLabel: "Enregistrer",
    geometryType: "Point",
  });
  const rows = await screen.findAllByRole("listitem");
  const dataTransfer = { setData: vi.fn() };
  fireEvent.dragStart(rows[0], { dataTransfer });
  fireEvent.drop(rows[2], { dataTransfer });
  const lastCall = onChange.mock.calls[onChange.mock.calls.length - 1][0];
  expect(lastCall.fields.map((f: { name: string; order: number }) => [f.name, f.order])).toEqual([
    ["gravite", 0],
    ["nb_victimes", 1],
    ["titre", 2],
  ]);
});

const visibleFields = [
  {
    name: "titre",
    type: "string" as const,
    label: "Titre",
    order: 0,
    hidden: false,
    required: true,
  },
  {
    name: "gravite",
    type: "enum" as const,
    label: "Gravité",
    order: 1,
    hidden: false,
    required: true,
    values: ["faible", "moyenne", "haute"],
  },
  {
    name: "nb_victimes",
    type: "integer" as const,
    label: "Victimes",
    order: 2,
    hidden: false,
    required: false,
    min: 0,
  },
  {
    name: "notes_internes",
    type: "string" as const,
    label: "Notes internes",
    order: 3,
    hidden: true,
    required: false,
  },
];

function renderForm(fields: FormField[] = visibleFields, ctx: Partial<WidgetContext> = {}) {
  const client = { createFeature: vi.fn().mockResolvedValue({ id: 1 }) } as unknown as ItemClient;
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const Form = getWidget("form")!.Component;
  const { container } = render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client}>
        <Form
          props={{ dataSourceId: "ds1", fields, submitLabel: "Enregistrer" }}
          ctx={{ mode: "runtime", ...ctx } as WidgetContext}
        />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  return { container };
}

test("form renders visible fields ordered, skipping hidden ones", () => {
  renderForm();
  const labels = screen.getAllByRole("textbox").map((el) => el.getAttribute("aria-label"));
  expect(labels).toContain("Titre");
  expect(screen.queryByLabelText("Notes internes")).not.toBeInTheDocument();
});

test("form shows a required error after blurring an empty required field", async () => {
  renderForm();
  const titre = screen.getByLabelText("Titre");
  await userEvent.click(titre);
  await userEvent.tab();
  expect(await screen.findByRole("alert")).toHaveTextContent("Champ requis");
});

test("associe le message d'erreur au champ via aria-describedby (SP-B8)", async () => {
  renderForm();
  const titre = screen.getByLabelText("Titre");
  await userEvent.click(titre);
  await userEvent.tab();
  await screen.findByRole("alert");
  expect(titre).toHaveAttribute("aria-invalid", "true");
  const describedBy = titre.getAttribute("aria-describedby");
  expect(describedBy).toBeTruthy();
  const errorEl = document.getElementById(describedBy!);
  expect(errorEl).toHaveTextContent("Champ requis");
  expect(errorEl).toHaveAttribute("role", "alert");
});

test("un champ valide n'a pas aria-invalid (SP-B8)", () => {
  renderForm();
  expect(screen.getByLabelText("Titre")).not.toHaveAttribute("aria-invalid");
  expect(screen.getByLabelText("Gravité")).not.toHaveAttribute("aria-invalid");
});

test("form blocks submit and surfaces one error per invalid required field", async () => {
  renderForm();
  await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
  // REV-323 : une seule annonce (le résumé, REV-223) ; les messages par champ restent
  // rendus et reliés (aria-describedby) mais sans role=alert.
  expect(screen.getAllByRole("alert")).toHaveLength(1);
  expect(screen.getAllByText("Champ requis")).toHaveLength(2);
  expect(document.getElementById("field-titre-error")).not.toHaveAttribute("role");
  // SP-B12c : pas de couleur Tailwind de palette codée en dur — un token
  // --gs-* à la place. Le conteneur entier n'est pas testable via
  // expectTokenizedClasses ici : le bouton "Enregistrer" voisin porte
  // volontairement text-white (couleur "primary" de l'app auteur).
  expect(screen.getByRole("button", { name: "Réinitialiser" })).toHaveClass("border-rule");
  // le champ du kit (ex-fieldInputCls) n'était couvert par aucune assertion directe
  // (trouvé en revue de la Tâche 31) : vérifier ici, sur le champ "Titre"
  // (rendu via le chemin par défaut string), que la classe est bien
  // tokenisée et non la couleur littérale d'origine.
  expect(screen.getByLabelText("Titre")).toHaveClass("border-control");
  expect(screen.getByLabelText("Titre").className).not.toMatch(/\bborder-slate-\d{2,3}\b/);
});

test("form validates a numeric field against its min bound", async () => {
  renderForm();
  const victimes = screen.getByLabelText("Victimes");
  await userEvent.type(victimes, "-1");
  await userEvent.tab();
  expect(await screen.findByText("Doit être ≥ 0")).toBeInTheDocument();
});

test("form validates a string field against its pattern", async () => {
  const fields = [
    {
      name: "titre",
      type: "string" as const,
      label: "Titre",
      order: 0,
      hidden: false,
      required: false,
      pattern: "^[A-Z]",
    },
  ];
  renderForm(fields);
  const titre = screen.getByLabelText("Titre");
  await userEvent.type(titre, "fuite");
  await userEvent.tab();
  expect(await screen.findByText("Format invalide")).toBeInTheDocument();
});

test("form renders an enum field as a select with its schema options", () => {
  renderForm();
  const select = screen.getByLabelText("Gravité");
  expect(select.tagName).toBe("SELECT");
  expect(screen.getByRole("option", { name: "haute" })).toBeInTheDocument();
});

const SOURCE_KEYS = [
  "datasource",
  "table-page",
  "indicator-exact",
  "kpi-value",
  "kpi-reference",
  "kpi-sparkline",
  "chart-compare-current",
  "chart-compare-reference",
  "datasource-explorer",
  "analytics-filter-options",
  "analytics-filter-bounds",
  "my-entries",
  "related-records",
];

function expectSourcesStale(qc: QueryClient) {
  const stale = (key: string) => qc.getQueryState([key, "s1"])?.isInvalidated;
  expect(SOURCE_KEYS.filter((k) => !stale(k))).toEqual([]);
  expect(stale("me")).toBe(false);
}

function renderConnectedForm({
  fields = visibleFields,
  client: clientOverrides = {},
  bus,
  widgetId = "form1",
  layer = "incidents",
}: {
  fields?: FormField[];
  client?: Partial<ItemClient>;
  bus?: ActionBus;
  widgetId?: string;
  layer?: string;
} = {}) {
  const client = {
    createFeature: vi.fn().mockResolvedValue({ id: 1 }),
    getCollectionPermission: vi.fn().mockResolvedValue(true),
    ...clientOverrides,
  } as unknown as ItemClient;
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  // Ce que la page a déjà lu : la source, et les requêtes qui en dérivent (tableau paginé, chiffres
  // exacts, comparaisons, filtres). Une saisie doit toutes les périmer, pas le reste.
  for (const key of [...SOURCE_KEYS, "me"]) qc.setQueryData([key, "s1"], []);
  const Form = getWidget("form")!.Component;
  const { container } = render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client}>
        <Form
          props={{ dataSourceId: "ds1", fields, submitLabel: "Enregistrer" }}
          ctx={
            {
              mode: "runtime",
              data: { loading: false, error: false, records: [], layer },
              bus,
              widgetId,
            } as WidgetContext
          }
        />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  return { client, qc, container };
}

test("a valid submit calls createFeature with the bound collection and properties", async () => {
  const { client } = renderConnectedForm();
  await userEvent.type(screen.getByLabelText("Titre"), "Fuite d'eau");
  await userEvent.selectOptions(screen.getByLabelText("Gravité"), "haute");
  await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
  await waitFor(() =>
    expect(client.createFeature).toHaveBeenCalledWith(
      "incidents",
      {
        type: "Feature",
        properties: { titre: "Fuite d'eau", gravite: "haute" },
        geometry: null,
      },
      { idempotencyKey: expect.stringMatching(/^[0-9a-f-]{36}$/) },
    ),
  );
});

test("a successful submit clears the form, invalidates data sources, and emits submitted", async () => {
  const bus = new ActionBus();
  const handler = vi.fn();
  bus.register("sink", "log", handler);
  bus.configure([{ id: "m", from: "form1", event: "submitted", to: "sink", action: "log" }]);
  const { qc } = renderConnectedForm({ bus });
  await userEvent.type(screen.getByLabelText("Titre"), "Fuite d'eau");
  await userEvent.selectOptions(screen.getByLabelText("Gravité"), "haute");
  await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
  await waitFor(() =>
    expect(handler).toHaveBeenCalledWith({
      properties: { titre: "Fuite d'eau", gravite: "haute" },
    }),
  );
  expectSourcesStale(qc);
  expect(screen.getByLabelText("Titre")).toHaveValue("");
});

test("submit is disabled while the write is pending", async () => {
  let resolveWrite!: (v: { id: number }) => void;
  const createFeature = vi.fn(
    () =>
      new Promise<{ id: number }>((resolve) => {
        resolveWrite = resolve;
      }),
  );
  renderConnectedForm({ client: { createFeature } });
  await userEvent.type(screen.getByLabelText("Titre"), "Fuite d'eau");
  await userEvent.selectOptions(screen.getByLabelText("Gravité"), "haute");
  await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
  expect(screen.getByRole("button", { name: "Enregistrer" })).toBeDisabled();
  resolveWrite({ id: 1 });
  await waitFor(() =>
    expect(screen.getByRole("button", { name: "Enregistrer" })).not.toBeDisabled(),
  );
});

test("a 400 response maps field errors onto the matching inputs", async () => {
  // titre/gravité are both filled (client validation passes) — the server
  // still rejects on a rule the client doesn't know about (e.g. a uniqueness
  // constraint), proving the 400 mapping runs independently of client checks.
  const createFeature = vi
    .fn()
    .mockRejectedValue(
      new FeatureValidationError([
        { field: "titre", code: "duplicate", message: "un incident « Fuite d'eau » existe déjà" },
      ]),
    );
  const bus = new ActionBus();
  const failed = vi.fn();
  bus.register("sink", "log", failed);
  bus.configure([{ id: "m", from: "form1", event: "failed", to: "sink", action: "log" }]);
  renderConnectedForm({ client: { createFeature }, bus });
  await userEvent.type(screen.getByLabelText("Titre"), "Fuite d'eau");
  await userEvent.selectOptions(screen.getByLabelText("Gravité"), "haute");
  await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
  expect(await screen.findByText("un incident « Fuite d'eau » existe déjà")).toBeInTheDocument();
  expect(failed).toHaveBeenCalled();
  // REV-323 : le focus suit l'erreur serveur sur le champ concerné.
  expect(screen.getByLabelText("Titre")).toHaveFocus();
});

test("a 400 on a field absent from the form shows the generic alert (P10.02)", async () => {
  const createFeature = vi
    .fn()
    .mockRejectedValue(
      new FeatureValidationError([
        { field: "tenant_id", code: "missing_required", message: "'tenant_id' is required" },
      ]),
    );
  renderConnectedForm({ client: { createFeature } });
  await userEvent.type(screen.getByLabelText("Titre"), "Fuite d'eau");
  await userEvent.selectOptions(screen.getByLabelText("Gravité"), "haute");
  await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
  expect(await screen.findByText("Échec de l'enregistrement.")).toBeInTheDocument();
});

test("a generic write failure shows a fallback message without crashing", async () => {
  const createFeature = vi.fn().mockRejectedValue(new Error("collection is not editable"));
  renderConnectedForm({ client: { createFeature } });
  await userEvent.type(screen.getByLabelText("Titre"), "Fuite d'eau");
  await userEvent.selectOptions(screen.getByLabelText("Gravité"), "haute");
  await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
  expect(await screen.findByText("Échec de l'enregistrement.")).toBeInTheDocument();
});

test("the reset bus action clears the form", async () => {
  // ActionBus.emit(widgetId, event) only routes through configured wiring
  // (from/event → to/action) — it does not invoke a widget's own registered
  // action directly. Mirror the mapWidget.test.tsx precedent: a source
  // widget ("btn1") emits an event wired to form1's "reset" action.
  const bus = new ActionBus();
  bus.configure([{ id: "m", from: "btn1", event: "clicked", to: "form1", action: "reset" }]);
  renderConnectedForm({ bus, widgetId: "form1" });
  await userEvent.type(screen.getByLabelText("Titre"), "Brouillon");
  bus.emit("btn1", "clicked");
  await waitFor(() => expect(screen.getByLabelText("Titre")).toHaveValue(""));
});

function renderConnectedFormWithGeometry(geometryType: string | null) {
  const client = {
    createFeature: vi.fn().mockResolvedValue({ id: 1 }),
    getCollectionPermission: vi.fn().mockResolvedValue(true),
  } as unknown as ItemClient;
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const Form = getWidget("form")!.Component;
  render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client}>
        <Form
          props={{
            dataSourceId: "ds1",
            fields: visibleFields,
            submitLabel: "Enregistrer",
            geometryType,
          }}
          ctx={
            {
              mode: "runtime",
              data: { loading: false, error: false, records: [], layer: "incidents" },
            } as WidgetContext
          }
        />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  return { client };
}

test("a Point collection shows longitude/latitude inputs", () => {
  renderConnectedFormWithGeometry("Point");
  expect(screen.getByLabelText("Longitude")).toBeInTheDocument();
  expect(screen.getByLabelText("Latitude")).toBeInTheDocument();
});

test("an absent geometry shows no geometry inputs; a line shows the vertex input (L8)", () => {
  renderConnectedFormWithGeometry(null);
  expect(screen.queryByLabelText("Longitude")).not.toBeInTheDocument();
  expect(screen.queryByRole("group", { name: "Géométrie" })).not.toBeInTheDocument();
  cleanup();
  renderConnectedFormWithGeometry("LineString");
  expect(screen.getByRole("group", { name: "Géométrie" })).toBeInTheDocument();
});

test("submitting with longitude/latitude filled sends a GeoJSON Point geometry", async () => {
  const { client } = renderConnectedFormWithGeometry("Point");
  await userEvent.type(screen.getByLabelText("Titre"), "Fuite d'eau");
  await userEvent.selectOptions(screen.getByLabelText("Gravité"), "haute");
  await userEvent.type(screen.getByLabelText("Longitude"), "2.35");
  await userEvent.type(screen.getByLabelText("Latitude"), "48.85");
  await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
  await waitFor(() =>
    expect(client.createFeature).toHaveBeenCalledWith(
      "incidents",
      {
        type: "Feature",
        properties: { titre: "Fuite d'eau", gravite: "haute" },
        geometry: { type: "Point", coordinates: [2.35, 48.85] },
      },
      expect.anything(),
    ),
  );
});

test("submitting a Point collection with empty coordinates sends a null geometry", async () => {
  const { client } = renderConnectedFormWithGeometry("Point");
  await userEvent.type(screen.getByLabelText("Titre"), "Fuite d'eau");
  await userEvent.selectOptions(screen.getByLabelText("Gravité"), "haute");
  await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
  await waitFor(() =>
    expect(client.createFeature).toHaveBeenCalledWith(
      "incidents",
      expect.objectContaining({ geometry: null }),
      expect.anything(),
    ),
  );
});

test("loadRecord pre-fills the form from the selected record's properties", async () => {
  const bus = new ActionBus();
  bus.configure([
    { id: "m", from: "table1", event: "itemSelected", to: "form1", action: "loadRecord" },
  ]);
  renderConnectedForm({ bus, widgetId: "form1" });
  bus.emit("table1", "itemSelected", {
    id: 7,
    properties: { titre: "Fuite existante", gravite: "moyenne" },
  });
  await waitFor(() => expect(screen.getByLabelText("Titre")).toHaveValue("Fuite existante"));
  expect(screen.getByLabelText("Gravité")).toHaveValue("moyenne");
  expect(screen.getByText(/Modification de l'enregistrement #7/)).toBeInTheDocument();
  // SP-B12c : pas de couleur Tailwind de palette codée en dur — un token
  // --gs-* à la place. Le conteneur entier n'est pas testable via
  // expectTokenizedClasses ici : le bouton "Enregistrer" voisin porte
  // volontairement text-white (couleur "primary" de l'app auteur).
  expect(screen.getByRole("button", { name: "Supprimer" })).toHaveClass("text-danger");
});

test("loadRecord pre-fills longitude/latitude for a Point geometry", async () => {
  const bus = new ActionBus();
  bus.configure([
    { id: "m", from: "table1", event: "itemSelected", to: "form1", action: "loadRecord" },
  ]);
  const client = {
    createFeature: vi.fn().mockResolvedValue({ id: 1 }),
    getCollectionPermission: vi.fn().mockResolvedValue(true),
  } as unknown as ItemClient;
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const Form = getWidget("form")!.Component;
  render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client}>
        <Form
          props={{
            dataSourceId: "ds1",
            fields: visibleFields,
            submitLabel: "Enregistrer",
            geometryType: "Point",
          }}
          ctx={
            {
              mode: "runtime",
              data: { loading: false, error: false, records: [], layer: "incidents" },
              bus,
              widgetId: "form1",
            } as WidgetContext
          }
        />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  bus.emit("table1", "itemSelected", {
    id: 7,
    properties: { titre: "Fuite existante", gravite: "moyenne" },
    geometry: { type: "Point", coordinates: [2.35, 48.85] },
  });
  await waitFor(() => expect(screen.getByLabelText("Longitude")).toHaveValue(2.35));
  expect(screen.getByLabelText("Latitude")).toHaveValue(48.85);
});

test("the Annuler button exits edit mode and clears the form", async () => {
  const bus = new ActionBus();
  bus.configure([
    { id: "m", from: "table1", event: "itemSelected", to: "form1", action: "loadRecord" },
  ]);
  renderConnectedForm({ bus, widgetId: "form1" });
  bus.emit("table1", "itemSelected", {
    id: 7,
    properties: { titre: "Fuite existante", gravite: "moyenne" },
  });
  await screen.findByText(/Modification de l'enregistrement #7/);
  await userEvent.click(screen.getByRole("button", { name: "Annuler" }));
  expect(screen.queryByText(/Modification de l'enregistrement/)).not.toBeInTheDocument();
  expect(screen.getByLabelText("Titre")).toHaveValue("");
});

test("form declares loadRecord alongside reset", () => {
  expect(getWidget("form")!.actions).toEqual(["reset", "loadRecord"]);
});

test("submitting while editing calls updateFeature with the record id and stays on the record", async () => {
  const bus = new ActionBus();
  bus.configure([
    { id: "m", from: "table1", event: "itemSelected", to: "form1", action: "loadRecord" },
  ]);
  const updateFeature = vi.fn().mockResolvedValue(undefined);
  const { client } = renderConnectedForm({ client: { updateFeature }, bus });
  bus.emit("table1", "itemSelected", {
    id: 7,
    properties: { titre: "Fuite existante", gravite: "moyenne" },
  });
  await screen.findByDisplayValue("Fuite existante");
  await userEvent.clear(screen.getByLabelText("Titre"));
  await userEvent.type(screen.getByLabelText("Titre"), "Fuite corrigée");
  await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
  await waitFor(() =>
    expect(client.updateFeature).toHaveBeenCalledWith("incidents", "7", {
      type: "Feature",
      properties: { titre: "Fuite corrigée", gravite: "moyenne" },
      geometry: null,
    }),
  );
  expect(screen.getByLabelText("Titre")).toHaveValue("Fuite corrigée");
  expect(screen.getByText(/Modification de l'enregistrement #7/)).toBeInTheDocument();
});

test("editing resends list columns as loaded (PUT replaces everything, c01-004)", async () => {
  const bus = new ActionBus();
  bus.configure([
    { id: "m", from: "table1", event: "itemSelected", to: "form1", action: "loadRecord" },
  ]);
  const updateFeature = vi.fn().mockResolvedValue(undefined);
  const fields = [
    ...visibleFields,
    {
      name: "tags",
      type: "list" as const,
      label: "Tags",
      order: 9,
      hidden: false,
      required: false,
    },
  ];
  const { client } = renderConnectedForm({ fields, client: { updateFeature }, bus });
  bus.emit("table1", "itemSelected", {
    id: 7,
    properties: { titre: "Fuite existante", gravite: "moyenne", tags: ["a", "b"] },
  });
  await screen.findByDisplayValue("Fuite existante");
  await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
  await waitFor(() =>
    expect(client.updateFeature).toHaveBeenCalledWith(
      "incidents",
      "7",
      expect.objectContaining({
        properties: { titre: "Fuite existante", gravite: "moyenne", tags: ["a", "b"] },
      }),
    ),
  );
});

test("createFeature is still called (not updateFeature) when not editing", async () => {
  const updateFeature = vi.fn();
  const { client } = renderConnectedForm({ client: { updateFeature } });
  await userEvent.type(screen.getByLabelText("Titre"), "Fuite d'eau");
  await userEvent.selectOptions(screen.getByLabelText("Gravité"), "haute");
  await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
  await waitFor(() => expect(client.createFeature).toHaveBeenCalled());
  expect(updateFeature).not.toHaveBeenCalled();
});

test("updating a record resubmits a hidden field's original value unchanged", async () => {
  const bus = new ActionBus();
  bus.configure([
    { id: "m", from: "table1", event: "itemSelected", to: "form1", action: "loadRecord" },
  ]);
  const updateFeature = vi.fn().mockResolvedValue(undefined);
  const { client } = renderConnectedForm({ client: { updateFeature }, bus });
  bus.emit("table1", "itemSelected", {
    id: 7,
    properties: { titre: "Fuite existante", gravite: "moyenne", notes_internes: "confidentiel" },
  });
  await screen.findByDisplayValue("Fuite existante");
  await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
  await waitFor(() =>
    expect(client.updateFeature).toHaveBeenCalledWith("incidents", "7", {
      type: "Feature",
      properties: { titre: "Fuite existante", gravite: "moyenne", notes_internes: "confidentiel" },
      geometry: null,
    }),
  );
});

test("Supprimer demande confirmation via ConfirmDialog, appelle deleteFeature, invalide, et sort du mode édition", async () => {
  const bus = new ActionBus();
  bus.configure([
    { id: "m", from: "table1", event: "itemSelected", to: "form1", action: "loadRecord" },
  ]);
  const deleteFeature = vi.fn().mockResolvedValue(undefined);
  const { client, qc } = renderConnectedForm({ client: { deleteFeature }, bus });
  bus.emit("table1", "itemSelected", {
    id: 7,
    properties: { titre: "Fuite existante", gravite: "moyenne" },
  });
  await screen.findByText(/Modification de l'enregistrement #7/);
  await userEvent.click(screen.getByRole("button", { name: "Supprimer" }));
  const dialog = screen.getByRole("alertdialog");
  expect(client.deleteFeature).not.toHaveBeenCalled();
  await userEvent.click(within(dialog).getByRole("button", { name: "Supprimer" }));
  await waitFor(() => expect(client.deleteFeature).toHaveBeenCalledWith("incidents", "7"));
  expectSourcesStale(qc);
  expect(screen.queryByText(/Modification de l'enregistrement/)).not.toBeInTheDocument();
});

test("updating a non-Point record resubmits its original geometry unchanged", async () => {
  const bus = new ActionBus();
  bus.configure([
    { id: "m", from: "table1", event: "itemSelected", to: "form1", action: "loadRecord" },
  ]);
  const updateFeature = vi.fn().mockResolvedValue(undefined);
  const client = {
    createFeature: vi.fn().mockResolvedValue({ id: 1 }),
    getCollectionPermission: vi.fn().mockResolvedValue(true),
    updateFeature,
  } as unknown as ItemClient;
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const Form = getWidget("form")!.Component;
  render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client}>
        <Form
          props={{
            dataSourceId: "ds1",
            fields: visibleFields,
            submitLabel: "Enregistrer",
            geometryType: "Polygon",
          }}
          ctx={
            {
              mode: "runtime",
              data: { loading: false, error: false, records: [], layer: "incidents" },
              bus,
              widgetId: "form1",
            } as WidgetContext
          }
        />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  bus.emit("table1", "itemSelected", {
    id: 7,
    properties: { titre: "Fuite existante", gravite: "moyenne" },
    geometry: {
      type: "Polygon",
      coordinates: [
        [
          [0, 0],
          [1, 0],
          [1, 1],
          [0, 0],
        ],
      ],
    },
  });
  await screen.findByDisplayValue("Fuite existante");
  await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
  await waitFor(() =>
    expect(updateFeature).toHaveBeenCalledWith("incidents", "7", {
      type: "Feature",
      properties: { titre: "Fuite existante", gravite: "moyenne" },
      geometry: {
        type: "Polygon",
        coordinates: [
          [
            [0, 0],
            [1, 0],
            [1, 1],
            [0, 0],
          ],
        ],
      },
    }),
  );
});

test("Supprimer does nothing when the confirmation is declined", async () => {
  const bus = new ActionBus();
  bus.configure([
    { id: "m", from: "table1", event: "itemSelected", to: "form1", action: "loadRecord" },
  ]);
  const deleteFeature = vi.fn();
  const { client } = renderConnectedForm({ client: { deleteFeature }, bus });
  bus.emit("table1", "itemSelected", {
    id: 7,
    properties: { titre: "Fuite existante", gravite: "moyenne" },
  });
  await screen.findByText(/Modification de l'enregistrement #7/);
  await userEvent.click(screen.getByRole("button", { name: "Supprimer" }));
  const dialog = screen.getByRole("alertdialog");
  await userEvent.click(within(dialog).getByRole("button", { name: t("confirmDialog.cancel") }));
  expect(client.deleteFeature).not.toHaveBeenCalled();
  expect(screen.getByText(/Modification de l'enregistrement #7/)).toBeInTheDocument();
  expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
});

test("hides the write buttons once the collection permission resolves to canWrite=false", async () => {
  const bus = new ActionBus();
  bus.configure([
    { id: "m", from: "table1", event: "itemSelected", to: "form1", action: "loadRecord" },
  ]);
  const getCollectionPermission = vi.fn().mockResolvedValue(false);
  const { client } = renderConnectedForm({ client: { getCollectionPermission }, bus });
  await waitFor(() => expect(client.getCollectionPermission).toHaveBeenCalledWith("incidents"));
  await waitFor(() =>
    expect(screen.queryByRole("button", { name: "Enregistrer" })).not.toBeInTheDocument(),
  );
  bus.emit("table1", "itemSelected", {
    id: 7,
    properties: { titre: "Fuite existante", gravite: "moyenne" },
  });
  await screen.findByText(/Modification de l'enregistrement #7/);
  expect(screen.queryByRole("button", { name: "Supprimer" })).not.toBeInTheDocument();
  // Réinitialiser/Annuler restent visibles : ce ne sont pas des actions d'écriture.
  expect(screen.getByRole("button", { name: "Réinitialiser" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Annuler" })).toBeInTheDocument();
});

test("hides the write buttons when the instance is in read-only demo mode, even if canWrite is true", async () => {
  const getInstanceInfo = vi.fn().mockResolvedValue({ readOnly: true });
  renderConnectedForm({ client: { getInstanceInfo } });
  await waitFor(() => expect(getInstanceInfo).toHaveBeenCalled());
  await waitFor(() =>
    expect(screen.queryByRole("button", { name: "Enregistrer" })).not.toBeInTheDocument(),
  );
});

// I5 regression: `permissionQuery.data ?? true` used to fail open when the
// query genuinely errored (not just "still loading") — e.g. StaticItemClient's
// zero-backend `unsupported()` rejection in a static export — rendering the
// form as writable when a submit could never actually succeed.
test("hides the write buttons when getCollectionPermission rejects (query genuinely fails, e.g. static export)", async () => {
  const getCollectionPermission = vi
    .fn()
    .mockRejectedValue(new Error("Non disponible dans un export statique."));
  const { client } = renderConnectedForm({ client: { getCollectionPermission } });
  await waitFor(() => expect(client.getCollectionPermission).toHaveBeenCalledWith("incidents"));
  await waitFor(() =>
    expect(screen.queryByRole("button", { name: "Enregistrer" })).not.toBeInTheDocument(),
  );
});

const attachmentFields: FormField[] = [
  { name: "photos", type: "attachment", label: "Photos", order: 0, hidden: false, required: false },
];

test("affiche la liste des pièces jointes existantes pour un champ attachment", async () => {
  const bus = new ActionBus();
  bus.configure([
    { id: "m", from: "table1", event: "itemSelected", to: "form1", action: "loadRecord" },
  ]);
  const listAttachments = vi.fn().mockResolvedValue([
    {
      id: "att1",
      fieldKey: "photos",
      filename: "a.jpg",
      contentType: "image/jpeg",
      byteSize: 10,
      createdAt: "2026-01-01",
    },
  ]);
  const downloadAttachment = vi
    .fn()
    .mockResolvedValue({ blob: new Blob(["x"]), filename: "a.jpg" });
  renderConnectedForm({
    fields: attachmentFields,
    client: { listAttachments, downloadAttachment },
    bus,
    widgetId: "form1",
  });
  bus.emit("table1", "itemSelected", { id: 7, properties: {} });
  await screen.findByText(/Modification de l'enregistrement #7/);
  expect(await screen.findByText("a.jpg")).toBeInTheDocument();
});

test("le label d'un champ pièce jointe n'est pas un <label> englobant (D38)", async () => {
  // D38 : le texte de label ne doit plus envelopper les contrôles internes
  // (bouton d'ajout, liste de pièces jointes) — un lecteur d'écran le
  // répétait sinon sur chaque contrôle. Le texte devient un <span id>
  // relié à la liste via aria-labelledby/role="list".
  const bus = new ActionBus();
  bus.configure([
    { id: "m", from: "table1", event: "itemSelected", to: "form1", action: "loadRecord" },
  ]);
  const listAttachments = vi.fn().mockResolvedValue([]);
  renderConnectedForm({
    fields: attachmentFields,
    client: { listAttachments },
    bus,
    widgetId: "form1",
  });
  bus.emit("table1", "itemSelected", { id: 7, properties: {} });
  await screen.findByText(/Modification de l'enregistrement #7/);
  const labelText = await screen.findByText("Photos");
  expect(labelText.tagName).not.toBe("LABEL");
  const list = await screen.findByRole("list", { name: "Photos" });
  expect(list).toBeInTheDocument();
});

test("affiche un statut par fichier pendant l'upload de plusieurs fichiers", async () => {
  const bus = new ActionBus();
  bus.configure([
    { id: "m", from: "table1", event: "itemSelected", to: "form1", action: "loadRecord" },
  ]);
  const listAttachments = vi.fn().mockResolvedValue([]);
  const presignResolvers: Array<(v: { uploadUrl: string; key: string }) => void> = [];
  const presignAttachmentUpload = vi.fn().mockImplementation(
    () =>
      new Promise<{ uploadUrl: string; key: string }>((resolve) => {
        presignResolvers.push(resolve);
      }),
  );
  const confirmAttachmentUpload = vi.fn().mockResolvedValue(undefined);
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true }));
  renderConnectedForm({
    fields: attachmentFields,
    client: { listAttachments, presignAttachmentUpload, confirmAttachmentUpload },
    bus,
    widgetId: "form1",
  });
  bus.emit("table1", "itemSelected", { id: 7, properties: {} });
  const input = await screen.findByLabelText(t("widgetForm.addFilesAria"));
  const file1 = new File(["a"], "a.txt");
  const file2 = new File(["b"], "b.txt");
  await userEvent.upload(input, [file1, file2]);
  expect(
    screen.getByText(t("widgetForm.attachmentUploading", { filename: "a.txt" })),
  ).toBeInTheDocument();
  // Boucle séquentielle (for...of + await) : le second fichier n'a pas encore
  // démarré tant que le premier n'a pas résolu son presign.
  expect(presignResolvers).toHaveLength(1);
  presignResolvers[0]({ uploadUrl: "https://example.test/upload", key: "k1" });
  await waitFor(() => expect(presignResolvers).toHaveLength(2));
  presignResolvers[1]({ uploadUrl: "https://example.test/upload", key: "k2" });
  await waitFor(() =>
    expect(
      screen.queryByText(t("widgetForm.attachmentUploading", { filename: "a.txt" })),
    ).not.toBeInTheDocument(),
  );
  await waitFor(() =>
    expect(
      screen.queryByText(t("widgetForm.attachmentUploading", { filename: "b.txt" })),
    ).not.toBeInTheDocument(),
  );
  expect(confirmAttachmentUpload).toHaveBeenCalledTimes(2);
});

test("désactive le champ attachment tant que l'entité n'est pas enregistrée", () => {
  renderForm(attachmentFields);
  expect(
    screen.getByText(/enregistrer l'entité avant d'ajouter des pièces jointes/i),
  ).toBeInTheDocument();
  expect(screen.queryByLabelText(/ajouter des fichiers/i)).not.toBeInTheDocument();
});

test("demande confirmation via ConfirmDialog avant de supprimer une pièce jointe", async () => {
  // Gap réel (pas une migration de window.confirm) : avant ce correctif,
  // handleDelete appelait client.deleteAttachment directement, sans aucune
  // confirmation.
  const bus = new ActionBus();
  bus.configure([
    { id: "m", from: "table1", event: "itemSelected", to: "form1", action: "loadRecord" },
  ]);
  const listAttachments = vi.fn().mockResolvedValue([
    {
      id: "att1",
      fieldKey: "photos",
      filename: "a.jpg",
      contentType: "image/jpeg",
      byteSize: 10,
      createdAt: "2026-01-01",
    },
  ]);
  const deleteAttachment = vi.fn().mockResolvedValue(undefined);
  const downloadAttachment = vi
    .fn()
    .mockResolvedValue({ blob: new Blob(["x"]), filename: "a.jpg" });
  renderConnectedForm({
    fields: attachmentFields,
    client: { listAttachments, deleteAttachment, downloadAttachment },
    bus,
    widgetId: "form1",
  });
  bus.emit("table1", "itemSelected", { id: 7, properties: {} });
  await screen.findByText("a.jpg");
  await userEvent.click(screen.getByRole("button", { name: /supprimer a\.jpg/i }));
  expect(deleteAttachment).not.toHaveBeenCalled();
  const dialog = screen.getByRole("alertdialog");
  expect(dialog).toHaveTextContent(t("widgetForm.confirmDeleteAttachment", { filename: "a.jpg" }));
  await userEvent.click(within(dialog).getByRole("button", { name: "Supprimer" }));
  expect(deleteAttachment).toHaveBeenCalledWith("incidents", "7", "att1");
});

test("décliner la confirmation ne supprime pas la pièce jointe", async () => {
  const bus = new ActionBus();
  bus.configure([
    { id: "m", from: "table1", event: "itemSelected", to: "form1", action: "loadRecord" },
  ]);
  const listAttachments = vi.fn().mockResolvedValue([
    {
      id: "att1",
      fieldKey: "photos",
      filename: "a.jpg",
      contentType: "image/jpeg",
      byteSize: 10,
      createdAt: "2026-01-01",
    },
  ]);
  const deleteAttachment = vi.fn().mockResolvedValue(undefined);
  const downloadAttachment = vi
    .fn()
    .mockResolvedValue({ blob: new Blob(["x"]), filename: "a.jpg" });
  renderConnectedForm({
    fields: attachmentFields,
    client: { listAttachments, deleteAttachment, downloadAttachment },
    bus,
    widgetId: "form1",
  });
  bus.emit("table1", "itemSelected", { id: 7, properties: {} });
  await screen.findByText("a.jpg");
  await userEvent.click(screen.getByRole("button", { name: /supprimer a\.jpg/i }));
  const dialog = screen.getByRole("alertdialog");
  await userEvent.click(within(dialog).getByRole("button", { name: t("confirmDialog.cancel") }));
  expect(deleteAttachment).not.toHaveBeenCalled();
  expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
  expect(screen.getByText("a.jpg")).toBeInTheDocument();
});

test("un champ attachment marqué requis ne bloque jamais la soumission (revue finale, I4)", async () => {
  // AttachmentFieldInput ne passe jamais par values/onChange (Task 11) : un
  // champ attachment marqué `required: true` — y compris sur une config déjà
  // enregistrée avant que l'éditeur n'exclue ce type de la case « Requis » —
  // ne doit jamais rendre le formulaire définitivement non soumettable.
  renderForm([
    {
      name: "photos",
      type: "attachment",
      label: "Photos",
      order: 0,
      hidden: false,
      required: true,
    },
  ]);
  await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
  expect(screen.queryByText("Champ requis")).not.toBeInTheDocument();
});

test("télécharge une pièce jointe authentifiée au clic sur son nom", async () => {
  const bus = new ActionBus();
  bus.configure([
    { id: "m", from: "table1", event: "itemSelected", to: "form1", action: "loadRecord" },
  ]);
  const listAttachments = vi.fn().mockResolvedValue([
    {
      id: "att1",
      fieldKey: "photos",
      filename: "a.jpg",
      contentType: "image/jpeg",
      byteSize: 10,
      createdAt: "2026-01-01",
    },
  ]);
  const blob = new Blob(["x"]);
  const downloadAttachment = vi.fn().mockResolvedValue({ blob, filename: "a.jpg" });
  const createObjectURL = vi.fn().mockReturnValue("blob:fake");
  const revokeObjectURL = vi.fn();
  vi.stubGlobal("URL", { ...URL, createObjectURL, revokeObjectURL });
  renderConnectedForm({
    fields: attachmentFields,
    client: { listAttachments, downloadAttachment },
    bus,
    widgetId: "form1",
  });
  bus.emit("table1", "itemSelected", { id: 7, properties: {} });
  await userEvent.click(await screen.findByRole("button", { name: "a.jpg" }));
  expect(downloadAttachment).toHaveBeenCalledWith("incidents", "7", "att1");
  expect(createObjectURL).toHaveBeenCalledWith(blob);
});

const listFields: FormField[] = [
  { name: "tags", type: "list", label: "Tags", order: 0, hidden: false, required: false },
];

test("un champ list n'apparaît ni dans le rendu ni dans la soumission du formulaire", async () => {
  renderForm(listFields);
  expect(screen.queryByLabelText("Tags")).not.toBeInTheDocument();
});

test("D32 : un champ requis (texte) porte aria-required, un champ non requis ne le porte pas", () => {
  renderForm();
  expect(screen.getByLabelText("Titre")).toHaveAttribute("aria-required", "true");
  expect(screen.getByLabelText("Victimes")).not.toHaveAttribute("aria-required");
});

test("D32 : le <form> porte noValidate (garde contre le court-circuit de la validation navigateur native)", () => {
  const { container } = renderForm();
  expect(container.querySelector("form")).toHaveAttribute("novalidate");
});

test("D34 : le bouton Descendre réordonne le champ vers le bas (clavier-accessible)", async () => {
  const { onChange } = renderPanel({
    dataSourceId: "ds1",
    fields: loadedFields,
    submitLabel: "Enregistrer",
    geometryType: "Point",
  });
  await userEvent.click(await screen.findByRole("button", { name: "Descendre titre" }));
  const lastCall = onChange.mock.calls[onChange.mock.calls.length - 1][0];
  expect(lastCall.fields.map((f: { name: string; order: number }) => [f.name, f.order])).toEqual([
    ["gravite", 0],
    ["titre", 1],
    ["nb_victimes", 2],
  ]);
});

test("D34 : le bouton Monter du premier champ et Descendre du dernier sont désactivés", async () => {
  renderPanel({
    dataSourceId: "ds1",
    fields: loadedFields,
    submitLabel: "Enregistrer",
    geometryType: "Point",
  });
  expect(await screen.findByRole("button", { name: "Monter titre" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "Descendre nb_victimes" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "Monter nb_victimes" })).not.toBeDisabled();
  expect(screen.getByRole("button", { name: "Descendre titre" })).not.toBeDisabled();
});

const allTypesFields: FormField[] = [
  { name: "actif", type: "boolean", label: "Actif", order: 0, hidden: false, required: true },
  {
    name: "date_debut",
    type: "date",
    label: "Date de début",
    order: 1,
    hidden: false,
    required: true,
  },
  {
    name: "horodatage",
    type: "datetime",
    label: "Horodatage",
    order: 2,
    hidden: false,
    required: true,
  },
  {
    name: "gravite",
    type: "enum",
    label: "Gravité",
    order: 3,
    hidden: false,
    required: true,
    values: ["faible", "haute"],
  },
  { name: "titre", type: "string", label: "Titre", order: 4, hidden: false, required: true },
  { name: "nb", type: "integer", label: "Nombre", order: 5, hidden: false, required: false },
];

test("filet : aria-required posé sur les 6 branches non-attachment de FieldInput, selon le schéma", () => {
  renderForm(allTypesFields);
  expect(screen.getByLabelText("Actif")).toHaveAttribute("aria-required", "true");
  expect(screen.getByLabelText("Date de début")).toHaveAttribute("aria-required", "true");
  expect(screen.getByLabelText("Horodatage")).toHaveAttribute("aria-required", "true");
  expect(screen.getByLabelText("Gravité")).toHaveAttribute("aria-required", "true");
  expect(screen.getByLabelText("Titre")).toHaveAttribute("aria-required", "true");
  expect(screen.getByLabelText("Nombre")).not.toHaveAttribute("aria-required");
});

test("REV-223 : un submit invalide affiche un résumé d'erreurs et focalise le 1er champ invalide", async () => {
  renderConnectedForm();
  await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
  const summary = await screen.findByRole("alert", { name: /champs à corriger/i });
  const links = within(summary).getAllByRole("link");
  expect(links).toHaveLength(2);
  expect(screen.getByLabelText("Titre")).toHaveFocus();
  await userEvent.click(links[1]!);
  expect(screen.getByLabelText("Gravité")).toHaveFocus();
});

test("REV-223 : le résumé est figé à la soumission (pas recalculé à chaque frappe) et disparaît au reset", async () => {
  renderConnectedForm();
  await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
  const summary = await screen.findByRole("alert", { name: /champs à corriger/i });
  expect(within(summary).getAllByRole("link")).toHaveLength(2);
  await userEvent.type(screen.getByLabelText("Titre"), "a");
  const after = screen.getByRole("alert", { name: /champs à corriger/i });
  expect(after).toBe(summary);
  expect(within(after).getAllByRole("link")).toHaveLength(2);
  await userEvent.click(screen.getByRole("button", { name: "Réinitialiser" }));
  expect(screen.queryByRole("alert", { name: /champs à corriger/i })).not.toBeInTheDocument();
});

// ARC-04 : If-Match + conflit 412
const editBus = () => {
  const bus = new ActionBus();
  bus.configure([
    { id: "m", from: "table1", event: "itemSelected", to: "form1", action: "loadRecord" },
  ]);
  return bus;
};

test("editing sends If-Match with the ETag read at load time", async () => {
  const bus = editBus();
  const updateFeature = vi.fn().mockResolvedValue(undefined);
  const getFeature = vi.fn().mockResolvedValue({
    id: 7,
    properties: { titre: "Fuite existante", gravite: "moyenne" },
    geometry: null,
    etag: '"v1"',
  });
  renderConnectedForm({ client: { updateFeature, getFeature }, bus });
  bus.emit("table1", "itemSelected", { id: 7, properties: { titre: "Fuite existante" } });
  await waitFor(() => expect(getFeature).toHaveBeenCalledWith("incidents", "7"));
  await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
  await waitFor(() =>
    expect(updateFeature).toHaveBeenCalledWith("incidents", "7", expect.anything(), {
      ifMatch: '"v1"',
    }),
  );
});

test("REV-367 d : une lecture serveur tardive n'écrase pas la saisie et bloque l'envoi sans ETag", async () => {
  const bus = editBus();
  const updateFeature = vi.fn().mockResolvedValue(undefined);
  let resolveRead: (v: unknown) => void = () => {};
  const getFeature = vi.fn().mockReturnValue(
    new Promise((res) => {
      resolveRead = res;
    }),
  );
  renderConnectedForm({ client: { updateFeature, getFeature }, bus });
  bus.emit("table1", "itemSelected", { id: 7, properties: { titre: "Fuite existante" } });
  const input = await screen.findByDisplayValue("Fuite existante");
  // ETag pas encore lu : l'envoi est désactivé (pas de PUT sans If-Match).
  expect(screen.getByRole("button", { name: "Enregistrer" })).toBeDisabled();
  await userEvent.clear(input);
  await userEvent.type(input, "Ma saisie");
  resolveRead({
    id: 7,
    properties: { titre: "Valeur serveur", gravite: "moyenne" },
    geometry: null,
    etag: '"v1"',
  });
  await waitFor(() =>
    expect(screen.getByRole("button", { name: "Enregistrer" })).not.toBeDisabled(),
  );
  expect(screen.getByDisplayValue("Ma saisie")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
  await waitFor(() =>
    expect(updateFeature).toHaveBeenCalledWith("incidents", "7", expect.anything(), {
      ifMatch: '"v1"',
    }),
  );
});

test("a 412 shows the conflict message and reloads the up-to-date values", async () => {
  const bus = editBus();
  const updateFeature = vi.fn().mockRejectedValue(new ApiError(412));
  const getFeature = vi
    .fn()
    .mockResolvedValueOnce({
      id: 7,
      properties: { titre: "Version 1", gravite: "moyenne" },
      geometry: null,
      etag: '"v1"',
    })
    .mockResolvedValue({
      id: 7,
      properties: { titre: "Version d'un collègue", gravite: "moyenne" },
      geometry: null,
      etag: '"v2"',
    });
  renderConnectedForm({ client: { updateFeature, getFeature }, bus });
  bus.emit("table1", "itemSelected", { id: 7, properties: { titre: "Version 1" } });
  await screen.findByDisplayValue("Version 1");
  await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
  expect(await screen.findByText(t("widgetForm.conflict"))).toBeInTheDocument();
  expect(await screen.findByDisplayValue("Version d'un collègue")).toBeInTheDocument();
});

// ARC-13 : liste déroulante filtrée par sous-type, domaine lu au schéma courant.
test("le sous-type choisi filtre la liste déroulante du champ et pré-remplit ses défauts", async () => {
  const domainSchema: CollectionSchema = {
    collection: "voirie",
    pk: "id",
    geometry: null,
    fields: [
      { name: "categorie", type: "string", required: false },
      {
        name: "etat",
        type: "string",
        required: false,
        domain: { type: "list", values: ["bon", "moyen", "mauvais"] },
      },
      { name: "vitesse", type: "integer", required: false },
    ],
    subtypes: {
      field: "categorie",
      items: [
        { value: "route", label: "Route", defaults: { vitesse: 50 } },
        { value: "chemin", label: "Chemin", domains: { etat: { type: "list", values: ["bon"] } } },
      ],
    },
  };
  const f = (name: string, order: number): FormField => ({
    name,
    type: name === "vitesse" ? "integer" : "string",
    label: name,
    order,
    hidden: false,
    required: false,
  });
  renderConnectedForm({
    fields: [f("categorie", 0), f("etat", 1), f("vitesse", 2)],
    layer: "voirie",
    client: { getCollectionSchema: vi.fn().mockResolvedValue(domainSchema) },
  });
  const categorie = await screen.findByRole("combobox", { name: "categorie" });
  const options = (el: HTMLElement) =>
    within(el)
      .getAllByRole("option")
      .map((o) => o.textContent);
  expect(options(categorie)).toEqual(["", "Route", "Chemin"]);
  expect(options(screen.getByRole("combobox", { name: "etat" }))).toEqual([
    "",
    "bon",
    "moyen",
    "mauvais",
  ]);
  await userEvent.selectOptions(categorie, "chemin");
  expect(options(screen.getByRole("combobox", { name: "etat" }))).toEqual(["", "bon"]);
  await userEvent.selectOptions(categorie, "route");
  expect(screen.getByRole("spinbutton", { name: "vitesse" })).toHaveValue(50);
});
