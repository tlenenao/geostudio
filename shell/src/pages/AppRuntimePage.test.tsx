// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation, useNavigationType } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import type { AppConfig, Item, ItemClient } from "../api/types";
import { ApiError } from "../api/ApiError";
import { ItemClientProvider } from "../api/ItemClientProvider";
import { AppRuntimePage } from "./AppRuntimePage";
import type { AuthState } from "../auth/useAuth";
import { OWNER_PERMISSIONS } from "../auth/permissions";
import { EXTENT_DEBOUNCE_MS, useAnalyticsContext } from "../builder/AnalyticsContext";
import { decodeAnalyticsContext, encodeAnalyticsContext } from "../lib/analyticsContextUrl";
import { getWidget, registerWidget } from "../builder/registry";
import { expectTokenizedClasses } from "../ui/kit/testUtils";
import { EXPORT_SETTLE_MS } from "../shell/exportReady";

const authState: AuthState = {
  isLoading: false,
  isAuthenticated: true,
  username: "tanguy",
  error: null,
  getAccessToken: () => "t",
  signIn: vi.fn(),
  signOut: vi.fn(),
};
vi.mock("../auth/useAuth", () => ({ useAuth: () => authState }));

afterEach(() => {
  delete document.body.dataset.exportReady;
});

const emptyLayout = { type: "grid" as const, breakpoints: {}, items: [] };
const config: AppConfig = {
  kind: "app",
  theme: {},
  dataSources: [],
  messages: [],
  layout: {
    type: "grid",
    breakpoints: {},
    items: [{ id: "n1", widget: "nav", x: 0, y: 0, w: 4, h: 1, props: {} }],
  },
  pages: [
    {
      id: "page-1",
      name: "Accueil",
      layout: {
        type: "grid",
        breakpoints: {},
        items: [{ id: "n1", widget: "nav", x: 0, y: 0, w: 4, h: 1, props: {} }],
      },
    },
    { id: "a/b", name: "Détails", layout: emptyLayout },
  ],
};

function LocationDisplay() {
  const location = useLocation();
  const navigationType = useNavigationType();
  return (
    <div>
      <p data-testid="loc">{location.pathname}</p>
      <p data-testid="search">{location.search}</p>
      <p data-testid="navtype">{navigationType}</p>
    </div>
  );
}

// Le cœur exige analytics.view pour enregistrer une vue (P35.09).
const getMe = vi.fn().mockResolvedValue({
  privileges: ["analytics.view"],
  role: { slug: "creator", name: "Créateur" },
});

function renderRuntime(client: Partial<ItemClient>, initialEntries: string[] = ["/apps/9/page-1"]) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={{ getMe, ...client } as ItemClient}>
        <MemoryRouter initialEntries={initialEntries}>
          <AppRuntimePage pk="9" pageId="page-1" />
          <LocationDisplay />
        </MemoryRouter>
      </ItemClientProvider>
    </QueryClientProvider>,
  );
}

// __ctx_probe__ is registered once at module scope (registerWidget just warns
// on re-registration, but this avoids the noise across the two ctx tests below).
if (!getWidget("__ctx_probe__")) {
  registerWidget({
    type: "__ctx_probe__",
    label: "probe",
    defaultProps: {},
    defaultSize: { w: 1, h: 1 },
    PropsPanel: () => null,
    Component: () => {
      const ctx = useAnalyticsContext();
      return (
        <p>
          probe-timeRange:{ctx.timeRange ? `${ctx.timeRange.from}..${ctx.timeRange.to}` : "none"}
        </p>
      );
    },
  });
}

// Stub le vrai widget "map" (mapWidget.tsx, qui lazy-charge MapView/
// maplibre-gl — poids inutile pour des tests qui n'exercent que le
// câblage de printLayout.showLegend dans AppRuntimePage.tsx, pas le rendu
// de la carte elle-même). registerWidget() écrase l'entrée du registre
// (registry.ts:47-50, avertit puis remplace) — sûr ici, aucun test de ce
// fichier n'exerce le vrai widget carte.
registerWidget({
  type: "map",
  label: "map (stub de test)",
  defaultProps: { layers: [] },
  defaultSize: { w: 4, h: 4 },
  PropsPanel: () => null,
  Component: () => <div data-testid="map-widget-stub" />,
});

const okItem: Item = {
  pk: "9",
  resourceType: "app",
  title: "App",
  abstract: "",
  owner: "alice",
  thumbnailUrl: null,
  date: "",
  configId: null,
  isPublished: true,
  permissions: OWNER_PERMISSIONS,
  license: "",
  language: "fr",
};

test("navigate() percent-encodes pk and the target pageId", async () => {
  renderRuntime({
    getItem: vi.fn().mockResolvedValue(okItem),
    getAppConfig: vi.fn().mockResolvedValue(config),
  });
  await userEvent.click(await screen.findByRole("button", { name: "Détails" }));
  expect(screen.getByTestId("loc")).toHaveTextContent("/apps/9/a%2Fb");
});

test("redirige un pageId inconnu vers la racine de l'app (j04-015)", async () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const client = {
    getItem: vi.fn().mockResolvedValue(okItem),
    getAppConfig: vi.fn().mockResolvedValue(config),
  } as unknown as ItemClient;
  render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client}>
        <MemoryRouter initialEntries={["/apps/9/inconnue"]}>
          <AppRuntimePage pk="9" pageId="inconnue" />
          <LocationDisplay />
        </MemoryRouter>
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  await waitFor(() => expect(screen.getByTestId("loc")).toHaveTextContent(/^\/apps\/9$/));
});

// Rapport planifié sur un signet dont la page n'existe plus : la redirection
// j04-015 perdait ?exportRender=1, le worker d'export attendait 120 s un signal
// qui ne venait jamais et chaque déclenchement du cron échouait en timeout.
test("garde les paramètres d'URL (exportRender, ctx) en redirigeant un pageId inconnu", async () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const client = {
    getItem: vi.fn().mockResolvedValue(okItem),
    getAppConfig: vi.fn().mockResolvedValue(config),
  } as unknown as ItemClient;
  render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client}>
        <MemoryRouter initialEntries={["/apps/9/inconnue?exportRender=1&ctx=abc"]}>
          <AppRuntimePage pk="9" pageId="inconnue" />
          <LocationDisplay />
        </MemoryRouter>
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  await waitFor(() => expect(screen.getByTestId("loc")).toHaveTextContent(/^\/apps\/9$/));
  expect(screen.getByTestId("search")).toHaveTextContent("?exportRender=1&ctx=abc");
});

test("item refusé : message d'accès, jamais l'app, même si sa config a répondu", async () => {
  const getAppConfig = vi.fn().mockResolvedValue(config);
  renderRuntime({ getItem: vi.fn().mockRejectedValue(new Error("403")), getAppConfig });
  expect(await screen.findByRole("alert")).toHaveTextContent(/accès/i);
  expect(screen.getByRole("main")).toContainElement(screen.getByRole("alert"));
  expect(screen.getByRole("main").children).toHaveLength(1);
});

test("proceeds to fetch and render the config once getItem succeeds", async () => {
  renderRuntime({
    getItem: vi.fn().mockResolvedValue(okItem),
    getAppConfig: vi.fn().mockResolvedValue(config),
  });
  expect(await screen.findByRole("button", { name: "Accueil" })).toBeInTheDocument();
});

const probeConfig: AppConfig = {
  kind: "app",
  theme: {},
  dataSources: [],
  messages: [],
  interactions: "auto",
  layout: emptyLayout,
  pages: [
    {
      id: "page-1",
      name: "Accueil",
      layout: {
        type: "grid",
        breakpoints: {},
        items: [{ id: "p1", widget: "__ctx_probe__", x: 0, y: 0, w: 4, h: 2, props: {} }],
      },
    },
  ],
};

test("hydrates the initial analytics context from the ctx URL param", async () => {
  const encoded = encodeAnalyticsContext({
    timeRange: { from: "2026-01-01", to: "2026-02-01" },
    extent: null,
    crossFilter: {},
  });
  renderRuntime(
    {
      getItem: vi.fn().mockResolvedValue(okItem),
      getAppConfig: vi.fn().mockResolvedValue(probeConfig),
    },
    [`/apps/9/page-1?ctx=${encoded}`],
  );
  expect(await screen.findByText("probe-timeRange:2026-01-01..2026-02-01")).toBeInTheDocument();
});

const dateFilterConfig: AppConfig = {
  kind: "app",
  theme: {},
  dataSources: [],
  messages: [],
  interactions: "auto",
  layout: emptyLayout,
  pages: [
    {
      id: "page-1",
      name: "Accueil",
      layout: {
        type: "grid",
        breakpoints: {},
        items: [
          {
            id: "d1",
            widget: "dateRangeFilter",
            x: 0,
            y: 0,
            w: 4,
            h: 1,
            props: { label: "Période" },
          },
        ],
      },
    },
  ],
};

const manualDateFilterConfig: AppConfig = {
  kind: "app",
  theme: {},
  dataSources: [],
  messages: [],
  // interactions absent (comportement des apps existantes / "manual" explicite)
  layout: emptyLayout,
  pages: [
    {
      id: "page-1",
      name: "Accueil",
      layout: {
        type: "grid",
        breakpoints: {},
        items: [
          {
            id: "d1",
            widget: "dateRangeFilter",
            x: 0,
            y: 0,
            w: 4,
            h: 1,
            props: { label: "Période" },
          },
        ],
      },
    },
  ],
};

test("never adds a ctx URL param when interactions is absent (manual mode) — additivité", async () => {
  // Fake timers are enabled BEFORE render (with shouldAdvanceTime so
  // findByLabelText's internal polling still progresses in real time): this
  // is what makes the test a genuine regression guard. AnalyticsContextProvider
  // emits its mount-time onStateChange (the empty context) as soon as the
  // widget mounts — if that emission were still able to schedule a debounced
  // write (i.e. if the guard in handleAnalyticsContextChange were removed),
  // the resulting setTimeout would be captured by the fake clock here and
  // fire when we advance it below. Enabling fake timers only after mount (as
  // a naive version of this test would) lets that mount-time setTimeout slip
  // through as a REAL timer that never fires within the test, making the
  // "no ctx" assertion pass regardless of whether the guard exists.
  vi.useFakeTimers({ shouldAdvanceTime: true });
  try {
    renderRuntime({
      getItem: vi.fn().mockResolvedValue(okItem),
      getAppConfig: vi.fn().mockResolvedValue(manualDateFilterConfig),
    });
    const fromInput = await screen.findByLabelText("Date de début");
    const toInput = await screen.findByLabelText("Date de fin");
    expect(screen.getByTestId("search")).toHaveTextContent("");

    fireEvent.change(fromInput, { target: { value: "2026-01-01" } });
    fireEvent.change(toInput, { target: { value: "2026-02-01" } });
    act(() => {
      vi.advanceTimersByTime(EXTENT_DEBOUNCE_MS);
    });

    // Even past the debounce window (and past the empty-state effect fired at
    // mount by AnalyticsContextProvider), no ?ctx= must appear: a manual-mode
    // app must stay byte-identical to today's URL behaviour.
    const search = screen.getByTestId("search").textContent ?? "";
    expect(new URLSearchParams(search).has("ctx")).toBe(false);
  } finally {
    vi.useRealTimers();
  }
});

const navAutoConfig: AppConfig = {
  kind: "app",
  theme: {},
  dataSources: [],
  messages: [],
  interactions: "auto",
  layout: emptyLayout,
  pages: [
    {
      id: "page-1",
      name: "Accueil",
      layout: {
        type: "grid",
        breakpoints: {},
        items: [
          { id: "n1", widget: "nav", x: 0, y: 0, w: 4, h: 1, props: {} },
          {
            id: "d1",
            widget: "dateRangeFilter",
            x: 0,
            y: 1,
            w: 4,
            h: 1,
            props: { label: "Période" },
          },
        ],
      },
    },
    { id: "page-2", name: "Détails", layout: emptyLayout },
  ],
};

test("resolves the debounced ctx write against the pathname active when the timer fires, not the one active when it was scheduled (Task 18 stale-closure fix)", async () => {
  renderRuntime({
    getItem: vi.fn().mockResolvedValue(okItem),
    getAppConfig: vi.fn().mockResolvedValue(navAutoConfig),
  });
  const fromInput = await screen.findByLabelText("Date de début");
  const toInput = await screen.findByLabelText("Date de fin");

  vi.useFakeTimers();
  try {
    fireEvent.change(fromInput, { target: { value: "2026-01-01" } });
    fireEvent.change(toInput, { target: { value: "2026-02-01" } });
    // Not written yet — still debouncing.
    expect(screen.getByTestId("search")).toHaveTextContent("");

    // Navigate to a different page WHILE the write is still debouncing (as a
    // story chapter change would).
    fireEvent.click(screen.getByRole("button", { name: "Détails" }));
    expect(screen.getByTestId("loc")).toHaveTextContent("/apps/9/page-2");

    act(() => {
      vi.advanceTimersByTime(EXTENT_DEBOUNCE_MS);
    });

    // The write must resolve against the NEW pathname — not yank the user
    // back to the pathname active when the debounce was scheduled (the
    // stale-closure bug fixed in Task 18).
    expect(screen.getByTestId("loc")).toHaveTextContent("/apps/9/page-2");
    const search = screen.getByTestId("search").textContent ?? "";
    expect(new URLSearchParams(search).get("ctx")).toBeTruthy();
  } finally {
    vi.useRealTimers();
  }
});

test("writes the analytics context back to the ctx URL param, debounced, with replace semantics", async () => {
  renderRuntime({
    getItem: vi.fn().mockResolvedValue(okItem),
    getAppConfig: vi.fn().mockResolvedValue(dateFilterConfig),
  });
  const fromInput = await screen.findByLabelText("Date de début");
  const toInput = await screen.findByLabelText("Date de fin");
  expect(screen.getByTestId("search")).toHaveTextContent("");

  // fireEvent (not userEvent) here: userEvent's internal async wait model hangs
  // indefinitely under Vitest fake timers in this environment (see
  // AnalyticsContext.test.tsx) — fireEvent + act() is the RTL-sanctioned way to
  // combine input changes with fake-timer advances.
  vi.useFakeTimers();
  try {
    fireEvent.change(fromInput, { target: { value: "2026-01-01" } });
    fireEvent.change(toInput, { target: { value: "2026-02-01" } });
    // Not written yet — still debouncing.
    expect(screen.getByTestId("search")).toHaveTextContent("");
    act(() => {
      vi.advanceTimersByTime(EXTENT_DEBOUNCE_MS);
    });

    const search = screen.getByTestId("search").textContent ?? "";
    const ctx = new URLSearchParams(search).get("ctx");
    expect(ctx).toBeTruthy();
    expect(decodeAnalyticsContext(ctx)).toEqual({
      timeRange: { from: "2026-01-01", to: "2026-02-01" },
      extent: null,
      crossFilter: {},
    });
    // replace semantics: the location changed, but no new history entry was pushed.
    expect(screen.getByTestId("navtype")).toHaveTextContent("REPLACE");
  } finally {
    vi.useRealTimers();
  }
});

test("the save-view button is absent when interactions is manual", async () => {
  renderRuntime({
    getItem: vi.fn().mockResolvedValue(okItem),
    getAppConfig: vi.fn().mockResolvedValue(manualDateFilterConfig),
  });
  await screen.findByLabelText("Date de début");
  expect(screen.queryByRole("button", { name: "Enregistrer la vue" })).not.toBeInTheDocument();
});

test("the save-view button is present when interactions is auto", async () => {
  renderRuntime({
    getItem: vi.fn().mockResolvedValue(okItem),
    getAppConfig: vi.fn().mockResolvedValue(dateFilterConfig),
  });
  expect(await screen.findByRole("button", { name: "Enregistrer la vue" })).toBeInTheDocument();
});

test("exportRender=1 hides the save-view action bar and marks the page export-ready once the config loads", async () => {
  renderRuntime(
    {
      getItem: vi.fn().mockResolvedValue(okItem),
      getAppConfig: vi.fn().mockResolvedValue(dateFilterConfig),
    },
    ["/apps/9/page-1?exportRender=1"],
  );
  await screen.findByLabelText("Date de début");
  expect(screen.queryByRole("button", { name: "Enregistrer la vue" })).not.toBeInTheDocument();
  await waitFor(() => expect(document.body.getAttribute("data-export-ready")).toBe("true"));
});

// Fix round (finding I1) : le bouton/panneau Exporter doit apparaître dès
// que exportEnabled est vrai, indépendamment de interactions === "auto" —
// avant ce correctif, ExportPanel vivait entièrement à l'intérieur de la
// barre gated sur interactions === "auto", ce qui le cachait sur la plupart
// des apps/dashboards (interactions absent/"manual" par défaut).
test("the export button shows when exportEnabled is true, even with interactions absent/manual (finding I1)", async () => {
  renderRuntime({
    getItem: vi.fn().mockResolvedValue(okItem),
    getAppConfig: vi.fn().mockResolvedValue(manualDateFilterConfig),
    getInstanceInfo: vi
      .fn()
      .mockResolvedValue({ readOnly: false, etlEnabled: false, exportEnabled: true }),
  });
  expect(await screen.findByRole("button", { name: "Exporter" })).toBeInTheDocument();
  // The interactions-gated "Enregistrer la vue" button keeps its own,
  // independent gate — manual mode still hides it.
  expect(screen.queryByRole("button", { name: "Enregistrer la vue" })).not.toBeInTheDocument();
});

test("the export button is absent when exportEnabled is false, even with interactions auto", async () => {
  renderRuntime({
    getItem: vi.fn().mockResolvedValue(okItem),
    getAppConfig: vi.fn().mockResolvedValue(dateFilterConfig),
    getInstanceInfo: vi
      .fn()
      .mockResolvedValue({ readOnly: false, etlEnabled: false, exportEnabled: false }),
  });
  expect(await screen.findByRole("button", { name: "Enregistrer la vue" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Exporter" })).not.toBeInTheDocument();
});

test("the export button never renders during ?exportRender=1 capture itself, even when exportEnabled is true", async () => {
  renderRuntime(
    {
      getItem: vi.fn().mockResolvedValue(okItem),
      getAppConfig: vi.fn().mockResolvedValue(dateFilterConfig),
      getInstanceInfo: vi
        .fn()
        .mockResolvedValue({ readOnly: false, etlEnabled: false, exportEnabled: true }),
    },
    ["/apps/9/page-1?exportRender=1"],
  );
  await screen.findByLabelText("Date de début");
  expect(screen.queryByRole("button", { name: "Exporter" })).not.toBeInTheDocument();
});

// Fix round (finding I4) : PrintLayout title/cartouche must render as an
// overlay in the app/dashboard export capture, mirroring MapEditorPage's
// existing overlay pattern — previously silently dropped for apps.
const printLayoutConfig: AppConfig = {
  kind: "app",
  theme: {},
  dataSources: [],
  messages: [],
  layout: emptyLayout,
  pages: [{ id: "page-1", name: "Accueil", layout: emptyLayout }],
  printLayout: {
    pageSize: "a4",
    orientation: "portrait",
    title: "Rapport trimestriel",
    cartouche: "GeoStudio — confidentiel",
  },
};

test("exportRender=1 renders the printLayout title/cartouche overlay (finding I4)", async () => {
  renderRuntime(
    {
      getItem: vi.fn().mockResolvedValue(okItem),
      getAppConfig: vi.fn().mockResolvedValue(printLayoutConfig),
    },
    ["/apps/9/page-1?exportRender=1"],
  );
  expect(await screen.findByText("Rapport trimestriel")).toBeInTheDocument();
  expect(screen.getByText("GeoStudio — confidentiel")).toBeInTheDocument();
});

test("the printLayout overlay does not render outside of exportRender", async () => {
  renderRuntime({
    getItem: vi.fn().mockResolvedValue(okItem),
    getAppConfig: vi.fn().mockResolvedValue(printLayoutConfig),
  });
  await waitFor(() => expect(screen.queryByRole("status")).not.toBeInTheDocument());
  expect(screen.queryByText("Rapport trimestriel")).not.toBeInTheDocument();
  expect(screen.queryByText("GeoStudio — confidentiel")).not.toBeInTheDocument();
});

// Finition SP-B12/D14 : showLegend n'avait jamais été câblé côté
// app/dashboard (seul MapEditorPage.tsx le faisait) malgré CLAUDE.md
// marquant SP-B12 clos — cf. plan SP-C3, décision de scope.
const legendLayout = {
  type: "grid" as const,
  breakpoints: {},
  items: [
    {
      id: "m1",
      widget: "map",
      x: 0,
      y: 0,
      w: 4,
      h: 4,
      props: {
        layers: [
          { id: "l1", title: "Parcelles", visible: true, kind: "raster", tilesUrl: "https://x" },
          {
            id: "l2",
            title: "Hors périmètre",
            visible: false,
            kind: "raster",
            tilesUrl: "https://x",
          },
        ],
      },
    },
  ],
};
const legendConfig: AppConfig = {
  kind: "app",
  theme: {},
  dataSources: [],
  messages: [],
  layout: legendLayout,
  pages: [{ id: "page-1", name: "Accueil", layout: legendLayout }],
  printLayout: { showLegend: true },
};

test("exportRender=1 renders the printLayout legend overlay listing the page's visible map layers (finition SP-B12/D14)", async () => {
  renderRuntime(
    {
      getItem: vi.fn().mockResolvedValue(okItem),
      getAppConfig: vi.fn().mockResolvedValue(legendConfig),
    },
    ["/apps/9/page-1?exportRender=1"],
  );
  expect(await screen.findByText("Parcelles")).toBeInTheDocument();
  expect(screen.queryByText("Hors périmètre")).not.toBeInTheDocument();
});

test("the legend overlay does not render when showLegend is false, even during export", async () => {
  renderRuntime(
    {
      getItem: vi.fn().mockResolvedValue(okItem),
      getAppConfig: vi
        .fn()
        .mockResolvedValue({ ...legendConfig, printLayout: { showLegend: false } }),
    },
    ["/apps/9/page-1?exportRender=1"],
  );
  await screen.findByTestId("map-widget-stub");
  expect(screen.queryByText("Parcelles")).not.toBeInTheDocument();
});

test("the legend overlay does not render outside of exportRender even when showLegend is true", async () => {
  renderRuntime({
    getItem: vi.fn().mockResolvedValue(okItem),
    getAppConfig: vi.fn().mockResolvedValue(legendConfig),
  });
  await screen.findByTestId("map-widget-stub");
  expect(screen.queryByText("Parcelles")).not.toBeInTheDocument();
});

test("saving a view captures the current analytics context and posts a bookmark", async () => {
  const createBookmarkItem = vi.fn().mockResolvedValue({
    pk: "bm-1",
    resourceType: "bookmark",
    title: "Ma vue",
    abstract: "",
    owner: "tanguy",
    thumbnailUrl: null,
    date: "",
    configId: "cfg-bm-1",
    isPublished: false,
  });
  renderRuntime({
    getItem: vi.fn().mockResolvedValue(okItem),
    getAppConfig: vi.fn().mockResolvedValue(dateFilterConfig),
    createBookmarkItem,
  });
  const fromInput = await screen.findByLabelText("Date de début");
  const toInput = await screen.findByLabelText("Date de fin");
  await userEvent.type(fromInput, "2026-01-01");
  await userEvent.type(toInput, "2026-02-01");

  await userEvent.click(screen.getByRole("button", { name: "Enregistrer la vue" }));
  await userEvent.type(screen.getByLabelText("Nom de la vue"), "Ma vue");
  await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));

  await waitFor(() =>
    expect(createBookmarkItem).toHaveBeenCalledWith({
      title: "Ma vue",
      owner: "tanguy",
      appId: "9",
      pageId: "page-1",
      timeRange: { from: "2026-01-01", to: "2026-02-01" },
      extent: null,
      crossFilter: {},
    }),
  );
});

// SP-B12a: tokenisation des couleurs Tailwind littérales. baseElement (pas
// container) est indispensable ici — le Dialog (Radix Portal) rend son
// contenu dans document.body, hors de `container` (piège n°10 CLAUDE.md,
// SP-29b : un test qui vérifiait `container` au lieu de `baseElement` ne
// vérifiait en réalité rien sur le contenu porté).
test("access-denied message uses semantic tokens, not literal Tailwind colors (SP-B12a)", async () => {
  const { baseElement } = renderRuntime({
    getItem: vi.fn().mockRejectedValue(new Error("403")),
    getAppConfig: vi.fn().mockResolvedValue(config),
  });
  await screen.findByRole("alert");
  expectTokenizedClasses(baseElement);
});

test("config-not-found message uses semantic tokens, not literal Tailwind colors (SP-B12a)", async () => {
  const { baseElement } = renderRuntime({
    getItem: vi.fn().mockResolvedValue(okItem),
    getAppConfig: vi.fn().mockRejectedValue(new Error("404")),
  });
  await screen.findByRole("alert");
  expectTokenizedClasses(baseElement);
});

// Layout délibérément vide (aucun widget) : le seul but est de déclencher la
// barre d'actions (interactions:"auto") sans embarquer un widget tiers
// (ex. dateRangeFilter, src/builder/widgets/dateRangeFilter.tsx:26) qui porte
// déjà sa propre classe Tailwind littérale préexistante, hors périmètre de
// cette tâche — ne pas la laisser faire échouer ce test pour une raison
// étrangère à AppRuntimePage.tsx.
const tokenCheckConfig: AppConfig = {
  kind: "app",
  theme: {},
  dataSources: [],
  messages: [],
  interactions: "auto",
  layout: emptyLayout,
  pages: [{ id: "page-1", name: "Accueil", layout: emptyLayout }],
};

test("action-bar border and save-failed alert use semantic tokens, not literal Tailwind colors (SP-B12a)", async () => {
  const { baseElement } = renderRuntime({
    getItem: vi.fn().mockResolvedValue(okItem),
    getAppConfig: vi.fn().mockResolvedValue(tokenCheckConfig),
    createBookmarkItem: vi.fn().mockRejectedValue(new Error("save failed")),
  });
  const saveViewButton = await screen.findByRole("button", { name: "Enregistrer la vue" });
  // `Button` (../ui/kit/Button.tsx since SP-C3/D10, previously ../ui/button.tsx)
  // was out-of-scope for SP-B12a/b (it still hardcoded bg-slate-900/
  // border-slate-300/etc by default) — fixed since by SP-B12c, so the whole
  // action-bar subtree can now be scanned instead of just the div's own
  // className.
  const actionBar = saveViewButton.closest("div") as HTMLElement;
  expect(actionBar.className).toContain("border-rule");
  expect(actionBar.className).not.toMatch(/\bborder-slate-\d+\b/);
  expectTokenizedClasses(actionBar);

  await userEvent.click(saveViewButton);
  // Le dialogue (Radix Portal, hors `container`) porte `Input`
  // (../ui/kit/Input.tsx since SP-C3/D10, previously ../ui/input.tsx) et deux
  // `Button` — les trois désormais tokenisés (SP-B12c) : vérifiable en un
  // coup sur baseElement plutôt qu'un className ciblé par élément.
  await screen.findByLabelText("Nom de la vue");
  expectTokenizedClasses(baseElement);
  await userEvent.type(screen.getByLabelText("Nom de la vue"), "Ma vue");
  await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
  const saveFailedAlert = await screen.findByRole("alert");
  // NOT expectTokenizedClasses(saveFailedAlert): this <p> is a leaf (text
  // content only, no descendants), so Element.innerHTML never reflects an
  // element's OWN attributes — only its children's serialization. Calling
  // the helper on a leaf node is vacuously true regardless of its actual
  // class (found in Task 30's review of this task, SP-B12b). Assert on
  // className directly instead, same pattern as the action-bar check above.
  expect(saveFailedAlert.className).toContain("text-danger");
  expect(saveFailedAlert.className).not.toMatch(/\bred-\d{2,3}\b/);
});

// P07.03 : /apps/:pk est hors RequireAuth.
test("attend l'auth avant de requêter, puis affiche l'app (rechargement)", async () => {
  const getItem = vi.fn().mockResolvedValue(okItem);
  const client = { getItem, getAppConfig: vi.fn().mockResolvedValue(config) };
  authState.isLoading = true;
  authState.isAuthenticated = false;
  const view = renderRuntime(client);
  expect(screen.getByRole("status")).toBeInTheDocument();
  expect(getItem).not.toHaveBeenCalled();
  authState.isLoading = false;
  authState.isAuthenticated = true;
  view.rerender(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <ItemClientProvider client={client as unknown as ItemClient}>
        <MemoryRouter initialEntries={["/apps/9/page-1"]}>
          <AppRuntimePage pk="9" pageId="page-1" />
        </MemoryRouter>
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  await waitFor(() => expect(getItem).toHaveBeenCalled());
  expect(screen.queryByText(/accès refusé/i)).not.toBeInTheDocument();
});

test("401 sans session : redirige vers la connexion au lieu d'afficher « Accès refusé »", async () => {
  const getItem = vi.fn().mockRejectedValue(new ApiError(401));
  authState.isLoading = false;
  authState.isAuthenticated = false;
  (authState.signIn as ReturnType<typeof vi.fn>).mockClear();
  renderRuntime({ getItem });
  await waitFor(() => expect(authState.signIn).toHaveBeenCalledTimes(1));
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  authState.isAuthenticated = true;
});

test("le bouton « Enregistrer la vue » est masqué sans le privilège analytics.view (P35.09)", async () => {
  const noPrivileges = vi
    .fn()
    .mockResolvedValue({ privileges: [], role: { slug: "reader", name: "Lecteur" } });
  renderRuntime({
    getItem: vi.fn().mockResolvedValue(okItem),
    getAppConfig: vi.fn().mockResolvedValue({ ...config, interactions: "auto" }),
    getMe: noPrivileges,
  });
  await waitFor(() => expect(noPrivileges).toHaveBeenCalled());
  await waitFor(() => expect(screen.queryByRole("status")).not.toBeInTheDocument());
  expect(screen.queryByRole("button", { name: "Enregistrer la vue" })).not.toBeInTheDocument();
});

test("en-tête visible : titre h1, retour, compte (UX-06)", async () => {
  renderRuntime({
    getItem: vi.fn().mockResolvedValue({ ...okItem, title: "Chantiers" }),
    getAppConfig: vi.fn().mockResolvedValue(config),
  });
  expect(await screen.findByRole("heading", { level: 1, name: "Chantiers" })).toBeVisible();
  expect(screen.getByRole("button", { name: "Retour" })).toBeInTheDocument();
});

test("rendu d'export : pas d'en-tête, h1 sr-only conservé", async () => {
  renderRuntime(
    {
      getItem: vi.fn().mockResolvedValue({ ...okItem, title: "Chantiers" }),
      getAppConfig: vi.fn().mockResolvedValue(config),
    },
    ["/apps/9/page-1?exportRender=1"],
  );
  const h1 = await screen.findByRole("heading", { level: 1, name: "Chantiers" });
  expect(h1).toHaveClass("sr-only");
  expect(screen.queryByRole("button", { name: "Retour" })).toBeNull();
});

// P07 (ADR 0042 § 8) : le rendu de rapport (export, rapports planifiés) d'un document du
// sous-ensemble passe par le renderer DOM ; le signal « prêt » attend la fin de ce rendu.
const domConfig: AppConfig = {
  ...config,
  layout: {
    type: "grid",
    breakpoints: {},
    items: [{ id: "t1", widget: "text", x: 0, y: 0, w: 4, h: 1, props: { text: "Rapport DOM" } }],
  },
  pages: [
    {
      id: "page-1",
      name: "Accueil",
      layout: {
        type: "grid",
        breakpoints: {},
        items: [
          { id: "t1", widget: "text", x: 0, y: 0, w: 4, h: 1, props: { text: "Rapport DOM" } },
        ],
      },
    },
  ],
};

test("exportRender=1 d'un document du sous-ensemble : renderer DOM, puis signal prêt (P07)", async () => {
  const { container } = renderRuntime(
    {
      getItem: vi.fn().mockResolvedValue(okItem),
      getAppConfig: vi.fn().mockResolvedValue(domConfig),
    },
    ["/apps/9/page-1?exportRender=1"],
  );
  await waitFor(() => expect(document.body.getAttribute("data-export-ready")).toBe("true"));
  const host = container.querySelector<HTMLElement>('[data-renderer="dom"]');
  expect(host?.querySelector("gs-dom-text")?.textContent).toContain("Rapport DOM");
  // Rapport : la grille de l'app (x/w) est rendue, pas une pile d'une colonne rognée.
  expect(host?.style.display).toBe("grid");
  expect(host?.className).not.toMatch(/overflow-auto|flex-col/);
  expect(host?.querySelector<HTMLElement>("gs-dom-text")?.style.gridColumn).toBe("1 / span 4");
});

test("hors rendu d'export ou avec ?ctx=, le même document reste rendu par AppRenderer (P07)", async () => {
  const client = {
    getItem: vi.fn().mockResolvedValue(okItem),
    getAppConfig: vi.fn().mockResolvedValue(domConfig),
  };
  const first = renderRuntime(client);
  expect(await screen.findByText("Rapport DOM")).toBeInTheDocument();
  expect(first.container.querySelector('[data-renderer="dom"]')).toBeNull();
  first.unmount();
  const second = renderRuntime(client, ["/apps/9/page-1?exportRender=1&ctx=abc"]);
  expect(await screen.findByText("Rapport DOM")).toBeInTheDocument();
  expect(second.container.querySelector('[data-renderer="dom"]')).toBeNull();
});

test("exportRender=1 en DOM : le signal prêt attend la lecture des sources (P07)", async () => {
  let resolve: (page: { records: unknown[]; total: number }) => void = () => {};
  const withSource: AppConfig = {
    ...domConfig,
    dataSources: [{ id: "s", type: "static", service: "core", layer: "", query: {} }],
  };
  renderRuntime(
    {
      getItem: vi.fn().mockResolvedValue(okItem),
      getAppConfig: vi.fn().mockResolvedValue(withSource),
      queryDataSourcePage: vi.fn(() => new Promise((r) => (resolve = r))),
    } as Partial<ItemClient>,
    ["/apps/9/page-1?exportRender=1"],
  );
  await waitFor(() => expect(document.querySelector('[data-renderer="dom"]')).not.toBeNull());
  await new Promise((r) => setTimeout(r, EXPORT_SETTLE_MS * 2));
  expect(document.body.getAttribute("data-export-ready")).toBeNull();
  resolve({ records: [], total: 0 });
  await waitFor(() => expect(document.body.getAttribute("data-export-ready")).toBe("true"));
  expect(document.querySelector('[data-renderer="dom"] gs-dom-text')).not.toBeNull();
});
