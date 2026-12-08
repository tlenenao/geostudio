// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { configure, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, RouterProvider, useLocation } from "react-router-dom";
import type { ReactNode } from "react";
import { beforeEach, vi } from "vitest";
import { http, HttpResponse } from "msw";
import { server } from "../test/msw/server";
import { createItemClient } from "../api/itemClient";
import { ItemClientProvider } from "../api/ItemClientProvider";
import { ToastProvider } from "../ui/kit/ToastProvider";
import { AppRoutes, createAppRouter } from "./routes";
import type { AuthState } from "../auth/useAuth";

// Routes en lazy() : le premier rendu charge tout l'arbre, > 1 s sous couverture/charge.
configure({ asyncUtilTimeout: 5000 });

const authState: AuthState = {
  isLoading: false,
  isAuthenticated: true,
  username: "alice",
  error: null,
  getAccessToken: () => "t",
  signIn: vi.fn(),
  signOut: vi.fn(),
};
vi.mock("../auth/useAuth", () => ({ useAuth: () => authState }));

vi.mock("maplibre-gl", async () => {
  const { MockMap } = await import("../test/MockMaplibreMap");
  return { Map: MockMap, setWorkerUrl: () => {} };
});

vi.mock("../pages/MapEditorPage", () => ({
  MapEditorPage: ({ pk }: { pk: string }) => <div>map-editor-{pk}</div>,
}));

vi.mock("../pages/AppBuilderPage", () => ({
  AppBuilderPage: ({ pk }: { pk: string }) => <div>app-builder-{pk}</div>,
}));

vi.mock("../pages/DatasetEditPage", () => ({
  DatasetEditPage: ({ pk }: { pk: string }) => <div>dataset-edit-{pk}</div>,
}));

vi.mock("../pages/ItemDetailPage", () => ({
  ItemDetailPage: ({ pk }: { pk: string }) => <div>item-detail-{pk}</div>,
}));

vi.mock("../pages/AppRuntimePage", () => ({
  AppRuntimePage: ({ pk, pageId }: { pk: string; pageId?: string }) => (
    <div>
      app-runtime-{pk}-{pageId ?? "none"}
    </div>
  ),
}));

vi.mock("../pages/AdminExtensionsPage", () => ({
  AdminExtensionsPage: () => <div>admin-extensions</div>,
}));

vi.mock("../pages/PipelineBuilderPage", () => ({
  PipelineBuilderPage: ({ pk }: { pk: string | null }) => <div>pipeline-builder-{pk}</div>,
}));

vi.mock("../pages/VisualQueryWizardPage", () => ({
  VisualQueryWizardPage: ({ pipelinePk }: { pipelinePk?: string | null }) => (
    <>
      <div>visual-query-wizard</div>
      <span data-testid="wizard-probe">
        {String(pipelinePk ?? null)}|{useLocation().pathname}
      </span>
    </>
  ),
}));

vi.mock("../pages/ReportEditPage", () => ({
  ReportEditPage: ({ pk }: { pk: string | null }) => <div>report-edit-{pk}</div>,
}));

// jsdom n'implémente pas window.matchMedia (cf. AppLayout.test.tsx) ; les
// routes protégées passent par AppLayout, qui appelle useNarrowViewport
// (Task 8) sans mock ici. Stub local au fichier (CLAUDE.md, piège n°10),
// jamais dans shell/src/test/setup.ts.
beforeEach(() => {
  vi.stubGlobal(
    "matchMedia",
    vi.fn().mockReturnValue({
      matches: false,
      addEventListener: () => {},
      removeEventListener: () => {},
    }),
  );
});

function wrap(children: ReactNode, initial = "/") {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const client = createItemClient({
    coreUrl: "https://core.test",
    getToken: () => "t",
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <ItemClientProvider client={client}>
        <ToastProvider>
          <MemoryRouter initialEntries={[initial]}>{children}</MemoryRouter>
        </ToastProvider>
      </ItemClientProvider>
    </QueryClientProvider>,
  );
}

test("navigates from catalog to app builder on open (app item)", async () => {
  server.use(
    http.get("https://core.test/v1/items", () =>
      HttpResponse.json({
        items: [
          {
            pk: "1",
            resourceType: "app",
            title: "Alpha",
            abstract: "",
            owner: "alice",
            thumbnailUrl: null,
            date: "",
            configId: null,
            isPublished: false,
            permissions: { read: true, write: true, delete: true, share: true },
          },
        ],
        total: 1,
        page: 1,
        pageSize: 12,
      }),
    ),
  );
  wrap(<AppRoutes />);
  await userEvent.click((await screen.findAllByRole("button", { name: /ouvrir/i }))[0]);
  expect(await screen.findByText("app-builder-1")).toBeInTheDocument();
});

test("renders the app builder route at /apps/:pk/edit", async () => {
  wrap(<AppRoutes />, "/apps/42/edit");
  expect(await screen.findByText("app-builder-42")).toBeInTheDocument();
});

test("renders the app runtime route at /apps/:pk", async () => {
  wrap(<AppRoutes />, "/apps/42");
  expect(await screen.findByText("app-runtime-42-none")).toBeInTheDocument();
});

test("renders the app runtime route with a pageId at /apps/:pk/:pageId", async () => {
  wrap(<AppRoutes />, "/apps/42/xyz");
  expect(await screen.findByText("app-runtime-42-xyz")).toBeInTheDocument();
});

test("the runtime route renders without going through the auth gate", async () => {
  authState.isAuthenticated = false;
  wrap(<AppRoutes />, "/apps/42");
  expect(await screen.findByText("app-runtime-42-none")).toBeInTheDocument();
  authState.isAuthenticated = true;
});

test("renders the admin extensions route at /admin/extensions", async () => {
  // /admin/extensions passe par RequirePrivilege depuis ce commit — le
  // handler MSW par défaut de /me ne porte pas admin.extensions.manage, il
  // faut le surcharger et attendre la résolution avant d'affirmer sur le contenu.
  server.use(
    http.get("https://core.test/v1/me", () =>
      HttpResponse.json({
        id: "u1",
        username: "alice",
        firstName: "Alice",
        lastName: "Martin",
        email: "alice@example.com",
        tenantId: "t1",
        role: { id: "role-admin", name: "Administrateur", slug: "admin" },
        privileges: ["admin.extensions.manage"],
        version: "0.1.0",
        tenantSlug: "demo",
      }),
    ),
  );
  wrap(<AppRoutes />, "/admin/extensions");
  expect(await screen.findByText("admin-extensions")).toBeInTheDocument();
});

test("protected routes still require authentication", () => {
  authState.isAuthenticated = false;
  wrap(<AppRoutes />, "/");
  expect(authState.signIn).toHaveBeenCalled();
  expect(screen.queryByRole("button", { name: /ouvrir/i })).not.toBeInTheDocument();
  authState.isAuthenticated = true;
});

test.each([
  ["/bookmarks", "/", "?tab=views"],
  ["/reports", "/", "?tab=reports"],
  ["/tasks", "/activity", ""],
])("%s redirige vers %s%s", async (from, pathname, search) => {
  const router = createAppRouter({ initialEntries: [from] });
  const client = createItemClient({ coreUrl: "https://core.test", getToken: () => "t" });
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <ItemClientProvider client={client}>
        <ToastProvider>
          <RouterProvider router={router} />
        </ToastProvider>
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  await waitFor(() => {
    expect(router.state.location.pathname).toBe(pathname);
    expect(router.state.location.search).toBe(search);
  });
});

test("renders the bookmarks catalog at /?tab=views, filtered to type=bookmark", async () => {
  let lastUrl = "";
  server.use(
    http.get("https://core.test/v1/items", ({ request }) => {
      lastUrl = request.url;
      return HttpResponse.json({
        items: [
          {
            pk: "bm-1",
            resourceType: "bookmark",
            title: "Ma vue",
            abstract: "",
            owner: "alice",
            thumbnailUrl: null,
            date: "",
            configId: null,
            isPublished: false,
          },
        ],
        total: 1,
        page: 1,
        pageSize: 12,
      });
    }),
  );
  wrap(<AppRoutes />, "/?tab=views");
  await screen.findByText("Ma vue");
  expect(new URL(lastUrl).searchParams.get("type")).toBe("bookmark");
});

test("opening a bookmark navigates to its app+page+ctx URL, not an editor", async () => {
  server.use(
    http.get("https://core.test/v1/items", () =>
      HttpResponse.json({
        items: [
          {
            pk: "bm-1",
            resourceType: "bookmark",
            title: "Ma vue",
            abstract: "",
            owner: "alice",
            thumbnailUrl: null,
            date: "",
            configId: null,
            isPublished: false,
          },
        ],
        total: 1,
        page: 1,
        pageSize: 12,
      }),
    ),
    http.get("https://core.test/v1/configs/by-item/bm-1", () =>
      HttpResponse.json({
        id: "cfg-bm-1",
        itemId: "bm-1",
        kind: "bookmark",
        config: {
          version: 1,
          kind: "bookmark",
          bookmark: {
            appId: "42",
            pageId: "page-1",
            timeRange: null,
            extent: null,
            crossFilter: {},
          },
        },
      }),
    ),
  );
  wrap(<AppRoutes />, "/bookmarks");
  await userEvent.click((await screen.findAllByRole("button", { name: /ouvrir/i }))[0]);
  expect(await screen.findByText(/^app-runtime-42-page-1$/)).toBeInTheDocument();
});

test("exportRender=1 on a protected map route hides AppLayout's header/nav chrome (Task 10 fix round 1)", async () => {
  // Regression for the Critical review finding: MapEditorPage's own nude-chrome
  // guard only controls what MapEditorPage renders, not AppLayout sitting above
  // it in ProtectedLayout. Render through the REAL AppRoutes -> ProtectedLayout
  // -> AppLayout tree (MapEditorPage itself is mocked to a plain div — the
  // point here is AppLayout's chrome, not MapEditorPage's own content) so this
  // actually exercises the integration gap the unit tests missed.
  wrap(<AppRoutes />, "/maps/77?exportRender=1");
  expect(await screen.findByText("map-editor-77")).toBeInTheDocument();
  expect(screen.queryByText("GeoStudio")).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /déconnexion/i })).not.toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "Accueil" })).not.toBeInTheDocument();
});

test("without exportRender, the same map route still renders AppLayout's header/nav chrome normally", async () => {
  wrap(<AppRoutes />, "/maps/77");
  expect(await screen.findByText("map-editor-77")).toBeInTheDocument();
  expect(screen.getByText("GeoStudio")).toBeInTheDocument();
  // Le sign-out n'est plus un bouton direct de l'en-tête (ancien chrome) :
  // il vit désormais dans le Popover d'AccountMenu (Task 9), qu'il faut
  // ouvrir d'abord — même structure que shell/chrome/AccountMenu.test.tsx.
  await userEvent.click(screen.getByRole("button", { name: /Compte/ }));
  expect(await screen.findByRole("button", { name: "Déconnexion" })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Accueil" })).toBeInTheDocument();
}, 45000);

test("opening an alert navigates to its dataset's edit page, not a generic app editor", async () => {
  server.use(
    http.get("https://core.test/v1/items", () =>
      HttpResponse.json({
        items: [
          {
            pk: "al-1",
            resourceType: "alert",
            title: "Alerte seuil",
            abstract: "",
            owner: "alice",
            thumbnailUrl: null,
            date: "",
            configId: null,
            isPublished: false,
          },
        ],
        total: 1,
        page: 1,
        pageSize: 12,
      }),
    ),
    http.get("https://core.test/v1/configs/by-item/al-1", () =>
      HttpResponse.json({
        id: "cfg-al-1",
        itemId: "al-1",
        kind: "alert",
        config: {
          version: 1,
          kind: "alert",
          alert: {
            datasetItemId: "ds-7",
            query: {},
            condition: { expr: "value > 10" },
            refreshPolicy: { enabled: true, cron: "*/5 * * * *" },
            channels: [],
            messageTemplate: "",
          },
        },
      }),
    ),
  );
  wrap(<AppRoutes />);
  await userEvent.click((await screen.findAllByRole("button", { name: /ouvrir/i }))[0]);
  expect(await screen.findByText("dataset-edit-ds-7")).toBeInTheDocument();
});

test("opening an external item navigates to its item detail page", async () => {
  server.use(
    http.get("https://core.test/v1/items", () =>
      HttpResponse.json({
        items: [
          {
            pk: "ex-1",
            resourceType: "external",
            title: "Couche moissonnée",
            abstract: "",
            owner: "alice",
            thumbnailUrl: null,
            date: "",
            configId: null,
            isPublished: false,
          },
        ],
        total: 1,
        page: 1,
        pageSize: 12,
      }),
    ),
  );
  wrap(<AppRoutes />);
  await userEvent.click((await screen.findAllByRole("button", { name: /ouvrir/i }))[0]);
  expect(await screen.findByText("item-detail-ex-1")).toBeInTheDocument();
});

test("opening a pipeline navigates to its editor, not a generic app editor", async () => {
  server.use(
    http.get("https://core.test/v1/items", () =>
      HttpResponse.json({
        items: [
          {
            pk: "pl-1",
            resourceType: "pipeline",
            title: "Pipeline nocturne",
            abstract: "",
            owner: "alice",
            thumbnailUrl: null,
            date: "",
            configId: null,
            isPublished: false,
          },
        ],
        total: 1,
        page: 1,
        pageSize: 12,
      }),
    ),
  );
  wrap(<AppRoutes />);
  await userEvent.click((await screen.findAllByRole("button", { name: /ouvrir/i }))[0]);
  expect(await screen.findByText("pipeline-builder-pl-1")).toBeInTheDocument();
});

test("opening a wizard-shaped pipeline navigates to the visual query wizard (D58)", async () => {
  server.use(
    http.get("https://core.test/v1/items", () =>
      HttpResponse.json({
        items: [
          {
            pk: "pl-2",
            resourceType: "pipeline",
            title: "Pipeline wizard",
            abstract: "",
            owner: "alice",
            thumbnailUrl: null,
            date: "",
            configId: "cfg-2",
            isPublished: false,
          },
        ],
        total: 1,
        page: 1,
        pageSize: 12,
      }),
    ),
    http.get("https://core.test/v1/configs/by-item/pl-2", () =>
      HttpResponse.json({
        config: {
          pipeline: {
            nodes: [
              { id: "r1", kind: "reader", op: "reader.collection", params: { collectionId: "c1" } },
              { id: "w1", kind: "writer", op: "writer.dataset", params: {} },
            ],
            edges: [{ from: "r1", to: "w1" }],
          },
        },
      }),
    ),
  );
  wrap(<AppRoutes />);
  await userEvent.click((await screen.findAllByRole("button", { name: /ouvrir/i }))[0]);
  expect(await screen.findByText("visual-query-wizard")).toBeInTheDocument();
});

test("opening a hand-edited pipeline still navigates to the full DAG editor (D58, non-régression)", async () => {
  server.use(
    http.get("https://core.test/v1/items", () =>
      HttpResponse.json({
        items: [
          {
            pk: "pl-1",
            resourceType: "pipeline",
            title: "Pipeline DAG",
            abstract: "",
            owner: "alice",
            thumbnailUrl: null,
            date: "",
            configId: "cfg-1",
            isPublished: false,
          },
        ],
        total: 1,
        page: 1,
        pageSize: 12,
      }),
    ),
    http.get("https://core.test/v1/configs/by-item/pl-1", () =>
      HttpResponse.json({
        config: {
          pipeline: {
            nodes: [
              { id: "r1", kind: "reader", op: "reader.connector.rest", params: {} },
              { id: "w1", kind: "writer", op: "writer.dataset", params: {} },
            ],
            edges: [{ from: "r1", to: "w1" }],
          },
        },
      }),
    ),
  );
  wrap(<AppRoutes />);
  await userEvent.click((await screen.findAllByRole("button", { name: /ouvrir/i }))[0]);
  expect(await screen.findByText("pipeline-builder-pl-1")).toBeInTheDocument();
});

test("opening a report navigates to its editor, not a generic app editor", async () => {
  server.use(
    http.get("https://core.test/v1/items", () =>
      HttpResponse.json({
        items: [
          {
            pk: "rp-1",
            resourceType: "report",
            title: "Rapport mensuel",
            abstract: "",
            owner: "alice",
            thumbnailUrl: null,
            date: "",
            configId: null,
            isPublished: false,
          },
        ],
        total: 1,
        page: 1,
        pageSize: 12,
      }),
    ),
  );
  wrap(<AppRoutes />);
  await userEvent.click((await screen.findAllByRole("button", { name: /ouvrir/i }))[0]);
  expect(await screen.findByText("report-edit-rp-1")).toBeInTheDocument();
});

test.each(["tileset3d", "terrain3d"] as const)(
  "opening a %s item navigates to its item detail page, not a generic app editor",
  async (resourceType) => {
    server.use(
      http.get("https://core.test/v1/items", () =>
        HttpResponse.json({
          items: [
            {
              pk: "hosted-1",
              resourceType,
              title: "Contenu hébergé",
              abstract: "",
              owner: "alice",
              thumbnailUrl: null,
              date: "",
              configId: null,
              isPublished: false,
            },
          ],
          total: 1,
          page: 1,
          pageSize: 12,
        }),
      ),
    );
    wrap(<AppRoutes />);
    await userEvent.click((await screen.findAllByRole("button", { name: /ouvrir/i }))[0]);
    expect(await screen.findByText("item-detail-hosted-1")).toBeInTheDocument();
  },
);

test("a failed alert config fetch surfaces an error instead of silently doing nothing", async () => {
  server.use(
    http.get("https://core.test/v1/items", () =>
      HttpResponse.json({
        items: [
          {
            pk: "al-1",
            resourceType: "alert",
            title: "Alerte seuil",
            abstract: "",
            owner: "alice",
            thumbnailUrl: null,
            date: "",
            configId: null,
            isPublished: false,
          },
        ],
        total: 1,
        page: 1,
        pageSize: 12,
      }),
    ),
    http.get(
      "https://core.test/v1/configs/by-item/al-1",
      () => new HttpResponse(null, { status: 500 }),
    ),
  );
  wrap(<AppRoutes />);
  await userEvent.click((await screen.findAllByRole("button", { name: /ouvrir/i }))[0]);
  expect(await screen.findByRole("alert")).toHaveTextContent(/échec de l.ouverture/i);
  // No navigation happened: we're still on the catalog, not the dataset edit page.
  expect(screen.getByText("Alerte seuil")).toBeInTheDocument();
  expect(screen.queryByText(/^dataset-edit-/)).not.toBeInTheDocument();
});

test("a failed bookmark config fetch surfaces an error instead of silently doing nothing", async () => {
  server.use(
    http.get("https://core.test/v1/items", () =>
      HttpResponse.json({
        items: [
          {
            pk: "bm-1",
            resourceType: "bookmark",
            title: "Ma vue",
            abstract: "",
            owner: "alice",
            thumbnailUrl: null,
            date: "",
            configId: null,
            isPublished: false,
          },
        ],
        total: 1,
        page: 1,
        pageSize: 12,
      }),
    ),
    http.get(
      "https://core.test/v1/configs/by-item/bm-1",
      () => new HttpResponse(null, { status: 500 }),
    ),
  );
  wrap(<AppRoutes />, "/bookmarks");
  await userEvent.click((await screen.findAllByRole("button", { name: /ouvrir/i }))[0]);
  expect(await screen.findByRole("alert")).toHaveTextContent(/échec de l.ouverture/i);
  // No navigation happened: we're still on the bookmarks catalog, not the app runtime.
  expect(screen.getByText("Ma vue")).toBeInTheDocument();
  expect(screen.queryByText(/^app-runtime-/)).not.toBeInTheDocument();
});

function meWith(privileges: string[]) {
  server.use(
    http.get("https://core.test/v1/me", () =>
      HttpResponse.json({
        id: "u1",
        username: "alice",
        firstName: "Alice",
        lastName: "Martin",
        email: "alice@example.com",
        tenantId: "t1",
        role: { id: "role-x", name: "Sur mesure", slug: "x" },
        privileges,
        version: "0.1.0",
        tenantSlug: "demo",
      }),
    ),
  );
}

test("/pipelines/new is refused without automation.manage (j05-022, j06-013)", async () => {
  meWith([]);
  wrap(<AppRoutes />, "/pipelines/new");
  expect(await screen.findByRole("alert")).toHaveTextContent(/automation\.manage/);
  expect(screen.queryByText("pipeline-builder-")).not.toBeInTheDocument();
});

test("/pipelines/new opens the editor with automation.manage", async () => {
  meWith(["automation.manage"]);
  wrap(<AppRoutes />, "/pipelines/new");
  expect(await screen.findByText("pipeline-builder-")).toBeInTheDocument();
});

test("/pipelines/new/visual needs automation.manage and data.manage (j05b-009)", async () => {
  meWith(["automation.manage"]);
  wrap(<AppRoutes />, "/pipelines/new/visual");
  expect(await screen.findByRole("alert")).toHaveTextContent(/data\.manage/);
  expect(screen.queryByText("visual-query-wizard")).not.toBeInTheDocument();
});

test("/pipelines/new/visual opens the wizard with both privileges", async () => {
  meWith(["automation.manage", "data.manage"]);
  wrap(<AppRoutes />, "/pipelines/new/visual");
  expect(await screen.findByText("visual-query-wizard")).toBeInTheDocument();
});

test("anciennes URL de la requête visuelle redirigent vers le mode visuel du pipeline (UX-22)", async () => {
  meWith(["automation.manage", "data.manage"]);
  wrap(<AppRoutes />, "/datasets/visual-query/new");
  expect(await screen.findByText("visual-query-wizard")).toBeInTheDocument();
  expect(screen.getByTestId("wizard-probe")).toHaveTextContent("null|/pipelines/new/visual");
});

test("l'ancienne URL d'édition de la requête visuelle conserve l'identifiant du pipeline (UX-22)", async () => {
  meWith(["automation.manage", "data.manage"]);
  wrap(<AppRoutes />, "/datasets/visual-query/pl%2F7/edit");
  expect(await screen.findByText("visual-query-wizard")).toBeInTheDocument();
  expect(screen.getByTestId("wizard-probe")).toHaveTextContent("pl/7|/pipelines/pl%2F7/visual");
});
