// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useParams, useLocation } from "react-router-dom";
import { vi, beforeEach } from "vitest";
import type { ReactNode } from "react";
import { http, HttpResponse } from "msw";
import { server } from "../test/msw/server";
import { createItemClient } from "../api/itemClient";
import { ItemClientProvider } from "../api/ItemClientProvider";
import { NewItemButton } from "./NewItemButton";
import { expectAriaWired } from "../test/expectAriaWired";

// Radix (kit : Checkbox, Slider) appelle ResizeObserver, absent de jsdom : stub local au fichier.
beforeEach(() => {
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  );
});

vi.mock("../auth/useAuth", () => ({
  useAuth: () => ({
    isLoading: false,
    isAuthenticated: true,
    username: "alice",
    getAccessToken: () => "t",
    signIn: vi.fn(),
    signOut: vi.fn(),
    error: null,
  }),
}));

function AppBuilderProbe() {
  const { pk } = useParams();
  return <div>app-builder-{pk}</div>;
}

// SP-42/F-shell-pages-01 : NewItemButton lit désormais useMe() pour gater ses
// options par privilège. Le profil par défaut servi par GET /me
// (test/msw/handlers.ts) n'inclut pas apps.manage — historiquement sans
// conséquence, seulement parce que rien ne le consultait avant ce correctif.
// Seeder directement le cache React Query (au lieu de laisser la requête MSW
// réelle résoudre de façon asynchrone) rend le profil disponible dès le
// premier rendu, sans dépendance de timing sur les tests existants qui
// n'affirment pas sur les privilèges eux-mêmes ; `staleTime: Infinity` évite
// qu'un refetch d'arrière-plan écrase ce seed par la réponse MSW incomplète.
const CREATOR_ME = {
  id: "u1",
  username: "alice",
  firstName: "Alice",
  lastName: "Martin",
  email: "alice@example.com",
  tenantId: "t1",
  role: { id: "role-creator", name: "Créateur", slug: "creator" },
  privileges: [
    "catalog.manage",
    "maps.manage",
    "data.view",
    "data.manage",
    "apps.manage",
    "automation.manage",
  ],
  version: "0.1.0",
  tenantSlug: "demo",
};

function makeQueryClient(privileges: string[] = CREATOR_ME.privileges) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  queryClient.setQueryDefaults(["me"], { staleTime: Infinity });
  queryClient.setQueryData(["me"], { ...CREATOR_ME, privileges });
  return queryClient;
}

function Harness({
  children,
  queryClient = makeQueryClient(),
}: {
  children: ReactNode;
  queryClient?: QueryClient;
}) {
  const client = createItemClient({
    coreUrl: "https://core.test",
    getToken: () => "t",
  });
  return (
    <QueryClientProvider client={queryClient}>
      <ItemClientProvider client={client}>
        <MemoryRouter initialEntries={["/"]}>
          {children}
          <Routes>
            <Route path="/apps/:pk/edit" element={<AppBuilderProbe />} />
          </Routes>
        </MemoryRouter>
      </ItemClientProvider>
    </QueryClientProvider>
  );
}

test("creates an App and navigates to the app builder", async () => {
  render(
    <Harness>
      <NewItemButton />
    </Harness>,
  );
  const newButton = screen.getByRole("button", { name: "Nouveau" });
  expectAriaWired(newButton, newButton.getAttribute("aria-controls")!, false);
  await userEvent.click(newButton);
  expect(screen.getByRole("dialog", { name: /nouvel/i })).toBeInTheDocument();
  expectAriaWired(newButton, newButton.getAttribute("aria-controls")!, true);
  expect(screen.getByRole("dialog", { name: /nouvel/i })).toHaveAttribute(
    "id",
    newButton.getAttribute("aria-controls"),
  );
  await userEvent.type(screen.getByLabelText("Titre"), "My App");
  await userEvent.click(screen.getByRole("button", { name: "Créer" }));
  expect(await screen.findByText("app-builder-99")).toBeInTheDocument();
});

test("does not submit an empty title", async () => {
  render(
    <Harness>
      <NewItemButton />
    </Harness>,
  );
  await userEvent.click(screen.getByRole("button", { name: "Nouveau" }));
  await userEvent.click(screen.getByRole("button", { name: "Créer" }));
  expect(screen.queryByText(/^app-builder-/)).not.toBeInTheDocument();
});

test("creates a Map and navigates to the editor route", async () => {
  server.use(
    http.post("https://core.test/v1/configs", () =>
      HttpResponse.json({ id: "cfg-77", kind: "map", itemId: "77", version: 1, config: {} }),
    ),
  );
  function MapProbe() {
    const { pk } = useParams();
    return <div>map-{pk}</div>;
  }
  const queryClient = makeQueryClient();
  const client = createItemClient({
    coreUrl: "https://core.test",
    getToken: () => "t",
  });
  render(
    <QueryClientProvider client={queryClient}>
      <ItemClientProvider client={client}>
        <MemoryRouter initialEntries={["/"]}>
          <NewItemButton />
          <Routes>
            <Route path="/apps/:pk/edit" element={<AppBuilderProbe />} />
            <Route path="/maps/:pk" element={<MapProbe />} />
          </Routes>
        </MemoryRouter>
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  await userEvent.click(screen.getByRole("button", { name: "Nouveau" }));
  await userEvent.selectOptions(screen.getByLabelText("Type"), "map");
  await userEvent.type(screen.getByLabelText("Titre"), "Ma Carte");
  await userEvent.click(screen.getByRole("button", { name: "Créer" }));
  expect(await screen.findByText("map-77")).toBeInTheDocument();
});

test("shows an alert and stays on the page when creation fails", async () => {
  server.use(
    http.post("https://core.test/v1/configs", () => new HttpResponse(null, { status: 500 })),
  );
  render(
    <Harness>
      <NewItemButton />
    </Harness>,
  );
  await userEvent.click(screen.getByRole("button", { name: "Nouveau" }));
  await userEvent.type(screen.getByLabelText("Titre"), "Boom");
  await userEvent.click(screen.getByRole("button", { name: "Créer" }));
  expect(await screen.findByRole("alert")).toBeInTheDocument();
  expect(screen.queryByText(/^app-builder-/)).not.toBeInTheDocument();
});

test("SP-B5 : affiche le detail RFC 7807 du cœur sur un échec structuré", async () => {
  server.use(
    http.post(
      "https://core.test/v1/configs",
      () =>
        new HttpResponse(
          JSON.stringify({
            type: "about:blank",
            title: "Conflict",
            status: 409,
            detail: "quota d'items du tenant dépassé : 1/1",
          }),
          { status: 409, headers: { "content-type": "application/problem+json" } },
        ),
    ),
  );
  render(
    <Harness>
      <NewItemButton />
    </Harness>,
  );
  await userEvent.click(screen.getByRole("button", { name: "Nouveau" }));
  await userEvent.type(screen.getByLabelText("Titre"), "Carte en trop");
  await userEvent.click(screen.getByRole("button", { name: "Créer" }));
  await expect(screen.findByRole("alert")).resolves.toHaveTextContent(
    "quota d'items du tenant dépassé : 1/1",
  );
});

test("SP-B5 : affiche le compte à rebours de relance sur un 429", async () => {
  server.use(
    http.post(
      "https://core.test/v1/configs",
      () =>
        new HttpResponse(
          JSON.stringify({
            type: "about:blank",
            title: "Too Many Requests",
            status: 429,
            detail: "rate limit exceeded for items",
          }),
          {
            status: 429,
            headers: { "content-type": "application/problem+json", "Retry-After": "60" },
          },
        ),
    ),
  );
  render(
    <Harness>
      <NewItemButton />
    </Harness>,
  );
  await userEvent.click(screen.getByRole("button", { name: "Nouveau" }));
  await userEvent.type(screen.getByLabelText("Titre"), "Carte en trop");
  await userEvent.click(screen.getByRole("button", { name: "Créer" }));
  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("rate limit exceeded for items");
  expect(alert).toHaveTextContent("Réessayez dans 60 s.");
});

test("le sélecteur de type n'offre que quatre choix", async () => {
  server.use(
    http.get("https://core.test/v1/instance", () =>
      HttpResponse.json({ readOnly: false, etlEnabled: true }),
    ),
  );
  render(
    <Harness>
      <NewItemButton />
    </Harness>,
  );
  await userEvent.click(screen.getByRole("button", { name: "Nouveau" }));
  await screen.findByRole("option", { name: "Pipeline" });
  const options = within(screen.getByLabelText("Type"))
    .getAllByRole("option")
    .map((o) => o.textContent);
  expect(options).toEqual(["App", "Carte", "Données partagées", "Pipeline"]);
});

test("le sélecteur de modèle propose les vierges, les vedettes puis les autres", async () => {
  render(
    <Harness>
      <NewItemButton />
    </Harness>,
  );
  await userEvent.click(screen.getByRole("button", { name: "Nouveau" }));
  expect(screen.getByRole("option", { name: "App vide" })).toBeInTheDocument();
  expect(screen.getByRole("option", { name: "Tableau de bord vide" })).toBeInTheDocument();
  expect(screen.getByRole("option", { name: "Site vide" })).toBeInTheDocument();
  expect(screen.getByRole("option", { name: "Deux colonnes" })).toBeInTheDocument();
  expect(screen.getByRole("option", { name: "Tableau de bord basique" })).toBeInTheDocument();
});

test("une app créée depuis un gabarit vedette avec données appelle l'instanciation", async () => {
  const seen: unknown[] = [];
  server.use(
    http.post("https://core.test/v1/templates/suivi-de-chantier/instances", async ({ request }) => {
      seen.push(await request.json());
      return HttpResponse.json({ itemId: "9", kind: "app" }, { status: 201 });
    }),
  );
  render(
    <Harness>
      <NewItemButton />
    </Harness>,
  );
  await userEvent.click(screen.getByRole("button", { name: "Nouveau" }));
  await userEvent.type(screen.getByLabelText("Titre"), "Chantiers");
  await userEvent.selectOptions(screen.getByLabelText("Modèle"), "suivi-de-chantier");
  expect(screen.getByLabelText("Avec des données d'exemple")).toBeChecked();
  await userEvent.click(screen.getByRole("button", { name: "Créer" }));
  await waitFor(() => expect(seen).toEqual([{ title: "Chantiers", withSample: true }]));
  expect(await screen.findByText("app-builder-9")).toBeInTheDocument();
});

test("creating from a template posts its layout", async () => {
  let body: any = null;
  server.use(
    http.post("https://core.test/v1/configs", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({
        id: "cfg-9",
        kind: "app",
        itemId: "9",
        version: 1,
        config: body.config,
      });
    }),
  );
  render(
    <Harness>
      <NewItemButton />
    </Harness>,
  );
  await userEvent.click(screen.getByRole("button", { name: "Nouveau" }));
  await userEvent.selectOptions(screen.getByLabelText("Modèle"), "two-column");
  await userEvent.type(screen.getByLabelText("Titre"), "Mon app");
  await userEvent.click(screen.getByRole("button", { name: "Créer" }));
  await waitFor(() => expect(body).not.toBeNull());
  expect(body.config.layout.items).toHaveLength(2);
  expect(body.config.layout.items[0].widget).toBe("text");
});

test("AUD-022 : un gabarit à source fictive exige une vraie collection et la lie", async () => {
  let body: any = null;
  server.use(
    http.get("https://core.test/v1/collections", () =>
      HttpResponse.json({
        collections: [
          {
            id: "incidents-reels",
            title: "Incidents réels",
            description: "",
            tableName: "incidents_reels",
            isPublic: false,
            editable: true,
            geometryType: "Point",
            srid: 4326,
            pkColumn: "id",
            canWrite: true,
            featureCount: 3,
            owner: "alice",
          },
        ],
      }),
    ),
    http.post("https://core.test/v1/configs", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({ id: "cfg-9", kind: "app", itemId: "9" }, { status: 201 });
    }),
  );
  render(
    <Harness>
      <NewItemButton />
    </Harness>,
  );
  await userEvent.click(screen.getByRole("button", { name: "Nouveau" }));
  await userEvent.selectOptions(screen.getByLabelText("Modèle"), "application-de-saisie");
  await userEvent.click(screen.getByLabelText("Avec des données d'exemple"));
  await userEvent.type(screen.getByLabelText("Titre"), "Saisie");
  expect(screen.getByRole("button", { name: "Créer" })).toBeDisabled();
  await userEvent.selectOptions(
    await screen.findByLabelText("Collection pour « incidents »"),
    await screen.findByRole("option", { name: "Incidents réels" }),
  );
  await userEvent.click(screen.getByRole("button", { name: "Créer" }));
  await waitFor(() => expect(body).not.toBeNull());
  const layers = body.config.dataSources
    .filter((ds: any) => ds.type === "features")
    .map((ds: any) => ds.layer);
  expect(layers).toEqual(["incidents-reels"]);
});

test("does not show a Modèle select for the map type", async () => {
  render(
    <Harness>
      <NewItemButton />
    </Harness>,
  );
  await userEvent.click(screen.getByRole("button", { name: "Nouveau" }));
  await userEvent.selectOptions(screen.getByLabelText("Type"), "map");
  expect(screen.queryByLabelText("Modèle")).not.toBeInTheDocument();
});

test("auto-generates the slug from the title when the type is Site", async () => {
  render(
    <Harness>
      <NewItemButton />
    </Harness>,
  );
  await userEvent.click(screen.getByRole("button", { name: "Nouveau" }));
  await userEvent.selectOptions(screen.getByLabelText("Modèle"), "blank:site");
  await userEvent.type(screen.getByLabelText("Titre"), "Mon Portail");
  expect(screen.getByLabelText("Slug")).toHaveValue("mon-portail");
});

test("disables the Créer button when the edited slug is invalid", async () => {
  render(
    <Harness>
      <NewItemButton />
    </Harness>,
  );
  await userEvent.click(screen.getByRole("button", { name: "Nouveau" }));
  await userEvent.selectOptions(screen.getByLabelText("Modèle"), "blank:site");
  await userEvent.type(screen.getByLabelText("Titre"), "Mon Portail");
  await userEvent.clear(screen.getByLabelText("Slug"));
  await userEvent.type(screen.getByLabelText("Slug"), "Pas Valide");
  expect(screen.getByRole("button", { name: "Créer" })).toBeDisabled();
});

test("submits a Site with its slug in the POST body", async () => {
  let body: any = null;
  server.use(
    http.post("https://core.test/v1/configs", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json(
        { id: "cfg-1", kind: "site", itemId: "site-9", version: 1, config: body.config },
        { status: 201 },
      );
    }),
  );
  render(
    <Harness>
      <NewItemButton />
    </Harness>,
  );
  await userEvent.click(screen.getByRole("button", { name: "Nouveau" }));
  await userEvent.selectOptions(screen.getByLabelText("Modèle"), "blank:site");
  await userEvent.type(screen.getByLabelText("Titre"), "Mon Portail");
  await userEvent.click(screen.getByRole("button", { name: "Créer" }));
  await waitFor(() => expect(body).not.toBeNull());
  expect(body.slug).toBe("mon-portail");
  expect(body.config.kind).toBe("site");
  expect(await screen.findByText("app-builder-site-9")).toBeInTheDocument();
});

test("creating a dataset posts collectionId and navigates to the dataset editor", async () => {
  let body: any;
  server.use(
    http.get("https://core.test/v1/collections", () =>
      HttpResponse.json({
        collections: [
          {
            id: "parcs",
            title: "Parcs",
            description: "",
            tableName: "parcs",
            isPublic: true,
            editable: true,
            geometryType: "Point",
            srid: 4326,
            pkColumn: "id",
            canWrite: true,
            featureCount: 3,
            owner: "alice",
          },
        ],
      }),
    ),
    http.post("https://core.test/v1/configs", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({ id: "cfg-ds", kind: "dataset", itemId: "ds-9" }, { status: 201 });
    }),
  );
  function DatasetProbe() {
    const { pk } = useParams();
    return <div>dataset-{pk}</div>;
  }
  const queryClient = makeQueryClient();
  const client = createItemClient({
    coreUrl: "https://core.test",
    getToken: () => "t",
  });
  render(
    <QueryClientProvider client={queryClient}>
      <ItemClientProvider client={client}>
        <MemoryRouter initialEntries={["/"]}>
          <NewItemButton />
          <Routes>
            <Route path="/apps/:pk/edit" element={<AppBuilderProbe />} />
            <Route path="/datasets/:pk/edit" element={<DatasetProbe />} />
          </Routes>
        </MemoryRouter>
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  await userEvent.click(screen.getByRole("button", { name: "Nouveau" }));
  await userEvent.selectOptions(screen.getByLabelText("Type"), "dataset");
  await screen.findByRole("option", { name: "Parcs" }); // liste chargée
  await userEvent.selectOptions(screen.getByLabelText("Collection source"), "parcs");
  await userEvent.type(screen.getByLabelText("Titre"), "Parcs partagés");
  await userEvent.click(screen.getByRole("button", { name: "Créer" }));

  await waitFor(() => expect(body?.config?.dataset?.collectionId).toBe("parcs"));
  expect(await screen.findByText("dataset-ds-9")).toBeInTheDocument();
});

test("creates an arcgis-sourced dataset from a feature-layer picker", async () => {
  let body: any;
  server.use(
    http.get("https://core.test/v1/collections", () => HttpResponse.json({ collections: [] })),
    http.get("https://core.test/v1/harvest/feature-layers", () =>
      HttpResponse.json({ layers: [{ id: "layer-1", title: "Bâtiments" }] }),
    ),
    http.post("https://core.test/v1/configs", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({ id: "cfg-ds", kind: "dataset", itemId: "ds-1" }, { status: 201 });
    }),
  );
  function DatasetProbe() {
    const { pk } = useParams();
    return <div>dataset-{pk}</div>;
  }
  const queryClient = makeQueryClient();
  const client = createItemClient({
    coreUrl: "https://core.test",
    getToken: () => "t",
  });
  render(
    <QueryClientProvider client={queryClient}>
      <ItemClientProvider client={client}>
        <MemoryRouter initialEntries={["/"]}>
          <NewItemButton />
          <Routes>
            <Route path="/apps/:pk/edit" element={<AppBuilderProbe />} />
            <Route path="/datasets/:pk/edit" element={<DatasetProbe />} />
          </Routes>
        </MemoryRouter>
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  await userEvent.click(screen.getByRole("button", { name: "Nouveau" }));
  await userEvent.selectOptions(screen.getByLabelText("Type"), "dataset");
  await userEvent.selectOptions(screen.getByLabelText("Type de source"), "arcgis");
  await screen.findByRole("option", { name: "Bâtiments" }); // liste chargée
  await userEvent.selectOptions(screen.getByLabelText("Couche ArcGIS"), "layer-1");
  await userEvent.type(screen.getByLabelText("Titre"), "Bâtiments (live)");
  await userEvent.click(screen.getByRole("button", { name: "Créer" }));

  await waitFor(() => expect(body?.config?.dataset?.source).toBe("arcgis"));
  await waitFor(() => expect(body?.config?.dataset?.arcgisItemId).toBe("layer-1"));
  expect(await screen.findByText("dataset-ds-1")).toBeInTheDocument();
});

test("the Pipeline option is locked in the Type select when etlEnabled is false (the MSW default)", async () => {
  render(
    <Harness>
      <NewItemButton />
    </Harness>,
  );
  await userEvent.click(screen.getByRole("button", { name: "Nouveau" }));
  expect(screen.queryByRole("option", { name: "Pipeline" })).not.toBeInTheDocument();
  expect(screen.getByRole("option", { name: /Pipeline — indisponible/ })).toBeDisabled();
});

test("the Pipeline option is present when etlEnabled is true", async () => {
  server.use(
    http.get("https://core.test/v1/instance", () =>
      HttpResponse.json({ readOnly: false, etlEnabled: true }),
    ),
  );
  render(
    <Harness>
      <NewItemButton />
    </Harness>,
  );
  await userEvent.click(screen.getByRole("button", { name: "Nouveau" }));
  expect(await screen.findByRole("option", { name: "Pipeline" })).toBeInTheDocument();
});

test("the Pipeline option is absent when etlEnabled is true but automation.manage is missing (D03)", async () => {
  server.use(
    http.get("https://core.test/v1/instance", () =>
      HttpResponse.json({ readOnly: false, etlEnabled: true }),
    ),
  );
  render(
    <Harness
      queryClient={makeQueryClient(CREATOR_ME.privileges.filter((p) => p !== "automation.manage"))}
    >
      <NewItemButton />
    </Harness>,
  );
  await userEvent.click(screen.getByRole("button", { name: "Nouveau" }));
  expect(screen.queryByRole("option", { name: "Pipeline" })).not.toBeInTheDocument();
  expect(screen.queryByRole("option", { name: /Requête visuelle/i })).not.toBeInTheDocument();
});

// I3 de la revue finale : la requête visuelle crée aussi une collection et un
// item dataset (data.manage), en plus du pipeline (automation.manage) — un
// rôle n'ayant que automation.manage ne doit voir que "Pipeline", jamais
// "Requête visuelle" (qui échouerait à mi-course sur createEmptyCollection).
test("l'option Requête visuelle est absente sans data.manage, même avec automation.manage ET etlEnabled (I3)", async () => {
  server.use(
    http.get("https://core.test/v1/instance", () =>
      HttpResponse.json({ readOnly: false, etlEnabled: true }),
    ),
  );
  render(
    <Harness
      queryClient={makeQueryClient(CREATOR_ME.privileges.filter((p) => p !== "data.manage"))}
    >
      <NewItemButton />
    </Harness>,
  );
  await userEvent.click(screen.getByRole("button", { name: "Nouveau" }));
  expect(await screen.findByRole("option", { name: "Pipeline" })).toBeInTheDocument();
  expect(screen.queryByRole("option", { name: /Requête visuelle/i })).not.toBeInTheDocument();
});

test("matrice rôle×flag : l'option Pipeline n'est visible que si automation.manage ET etlEnabled sont réunis (filet D03)", async () => {
  const ROLE_PRIVILEGES: Record<string, string[]> = {
    administrateur: [
      "catalog.manage",
      "maps.manage",
      "data.manage",
      "apps.manage",
      "automation.manage",
    ],
    createur: ["maps.manage", "data.manage", "apps.manage", "automation.manage"],
    analyste: ["data.view", "analytics.view"],
    lecteur: [],
  };
  for (const [role, privileges] of Object.entries(ROLE_PRIVILEGES)) {
    for (const etlEnabled of [true, false]) {
      server.use(
        http.get("https://core.test/v1/instance", () =>
          HttpResponse.json({ readOnly: false, etlEnabled }),
        ),
      );
      const queryClient = makeQueryClient(privileges);
      const { unmount } = render(
        <Harness queryClient={queryClient}>
          <NewItemButton />
        </Harness>,
      );
      // `canCreatePipeline` dépend de useInstanceInfo() (fetch MSW réel,
      // async) en plus de useMe() (seedé synchrone). Sans attendre que la
      // query "instance" ait résolu, `etlEnabled` vaut toujours `false` au
      // moment de cette assertion — la matrice ne discriminerait alors
      // jamais vieille logique (etlEnabled seul) et nouvelle logique
      // (automation.manage && etlEnabled). Cf. NewItemButton.test.tsx D03.
      await waitFor(() => expect(queryClient.getQueryState(["instance"])?.status).toBe("success"));
      const trigger = screen.queryByRole("button", { name: "Nouveau" });
      const expectPipelineVisible = privileges.includes("automation.manage") && etlEnabled;
      if (trigger) {
        await userEvent.click(trigger);
        const option = screen.queryByRole("option", { name: "Pipeline" });
        expect(
          option !== null,
          `role=${role} etlEnabled=${etlEnabled} : présence attendue=${expectPipelineVisible}`,
        ).toBe(expectPipelineVisible);
      } else {
        // Bouton absent (0 kind créable) : l'option Pipeline n'est a fortiori
        // jamais visible, cohérent avec expectPipelineVisible=false ici.
        expect(expectPipelineVisible).toBe(false);
      }
      unmount();
    }
  }
});

test("selecting Pipeline only asks for a title, and navigates to /pipelines/new with the title in route state, without calling the create API", async () => {
  server.use(
    http.get("https://core.test/v1/instance", () =>
      HttpResponse.json({ readOnly: false, etlEnabled: true }),
    ),
  );
  let configPosted = false;
  server.use(
    http.post("https://core.test/v1/configs", () => {
      configPosted = true;
      return HttpResponse.json({ id: "cfg-x", kind: "app", itemId: "x" });
    }),
  );
  function PipelineNewProbe() {
    const location = useLocation();
    const state = location.state as { title?: string } | null;
    return <div>pipeline-new-{state?.title ?? ""}</div>;
  }
  const queryClient = makeQueryClient();
  const client = createItemClient({ coreUrl: "https://core.test", getToken: () => "t" });
  render(
    <QueryClientProvider client={queryClient}>
      <ItemClientProvider client={client}>
        <MemoryRouter initialEntries={["/"]}>
          <NewItemButton />
          <Routes>
            <Route path="/apps/:pk/edit" element={<AppBuilderProbe />} />
            <Route path="/pipelines/new" element={<PipelineNewProbe />} />
          </Routes>
        </MemoryRouter>
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  await userEvent.click(screen.getByRole("button", { name: "Nouveau" }));
  await userEvent.selectOptions(await screen.findByLabelText("Type"), "pipeline");
  await userEvent.type(screen.getByLabelText("Titre"), "Nettoyer villes");
  await userEvent.click(screen.getByRole("button", { name: "Créer" }));
  expect(await screen.findByText("pipeline-new-Nettoyer villes")).toBeInTheDocument();
  expect(configPosted).toBe(false);
});

test("un pipeline en mode visuel ouvre l'éditeur visuel", async () => {
  server.use(
    http.get("https://core.test/v1/instance", () =>
      HttpResponse.json({ readOnly: false, etlEnabled: true }),
    ),
  );
  function VisualProbe() {
    const location = useLocation();
    const state = location.state as { title?: string } | null;
    return <div>visual-new-{state?.title ?? ""}</div>;
  }
  const queryClient = makeQueryClient();
  const client = createItemClient({ coreUrl: "https://core.test", getToken: () => "t" });
  render(
    <QueryClientProvider client={queryClient}>
      <ItemClientProvider client={client}>
        <MemoryRouter initialEntries={["/"]}>
          <NewItemButton />
          <Routes>
            <Route path="/pipelines/new/visual" element={<VisualProbe />} />
          </Routes>
        </MemoryRouter>
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  await userEvent.click(screen.getByRole("button", { name: "Nouveau" }));
  await userEvent.selectOptions(await screen.findByLabelText("Type"), "pipeline");
  await userEvent.type(screen.getByLabelText("Titre"), "Filtre");
  await userEvent.click(screen.getByLabelText("Mode visuel (sans code)"));
  await userEvent.click(screen.getByRole("button", { name: "Créer" }));
  expect(await screen.findByText("visual-new-Filtre")).toBeInTheDocument();
});

test("SP-42/F-shell-pages-01 : masque tout le bouton pour un Lecteur (0 privilège, etlEnabled=false)", async () => {
  const queryClient = makeQueryClient([]);
  const client = createItemClient({ coreUrl: "https://core.test", getToken: () => "t" });
  render(
    <QueryClientProvider client={queryClient}>
      <ItemClientProvider client={client}>
        <MemoryRouter initialEntries={["/"]}>
          <NewItemButton />
        </MemoryRouter>
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  await waitFor(() =>
    expect(screen.queryByRole("button", { name: "Nouveau" })).not.toBeInTheDocument(),
  );
});

test("REV-087 : Échap/Annuler n'abandonnent pas une création en vol (busy)", async () => {
  server.use(
    http.post(
      "https://core.test/v1/configs",
      () => new Promise(() => {}), // reste en vol indéfiniment (isPending)
    ),
  );
  render(
    <Harness>
      <NewItemButton />
    </Harness>,
  );
  await userEvent.click(screen.getByRole("button", { name: "Nouveau" }));
  await userEvent.type(screen.getByLabelText("Titre"), "En vol");
  await userEvent.click(screen.getByRole("button", { name: "Créer" }));

  await waitFor(() => expect(screen.getByRole("button", { name: "Annuler" })).toBeDisabled());
  await userEvent.keyboard("{Escape}");
  expect(screen.getByRole("dialog")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Annuler" }));
  expect(screen.getByRole("dialog")).toBeInTheDocument();
});

test("SP-42/F-shell-pages-01 : un profil ne portant que maps.manage ne voit que Map dans le sélecteur Type", async () => {
  const queryClient = makeQueryClient(["maps.manage"]);
  const client = createItemClient({ coreUrl: "https://core.test", getToken: () => "t" });
  render(
    <QueryClientProvider client={queryClient}>
      <ItemClientProvider client={client}>
        <MemoryRouter initialEntries={["/"]}>
          <NewItemButton />
        </MemoryRouter>
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  await userEvent.click(await screen.findByRole("button", { name: "Nouveau" }));
  await waitFor(() => expect(screen.getByLabelText("Type")).toHaveValue("map"));
  expect(screen.queryByRole("option", { name: "Application" })).not.toBeInTheDocument();
  expect(screen.queryByRole("option", { name: "Tableau de bord" })).not.toBeInTheDocument();
  expect(screen.queryByRole("option", { name: "Site" })).not.toBeInTheDocument();
  expect(screen.queryByRole("option", { name: "Jeu de données partagé" })).not.toBeInTheDocument();
  expect(screen.getByRole("option", { name: "Carte" })).toBeInTheDocument();
});

test("un gabarit vedette de kind site transmet son slug à l'instanciation (suivi revue t11)", async () => {
  const seen: unknown[] = [];
  server.use(
    http.post(
      "https://core.test/v1/templates/portail-de-donnees/instances",
      async ({ request }) => {
        seen.push(await request.json());
        return HttpResponse.json({ itemId: "9", kind: "site" }, { status: 201 });
      },
    ),
  );
  render(
    <Harness>
      <NewItemButton />
    </Harness>,
  );
  await userEvent.click(screen.getByRole("button", { name: "Nouveau" }));
  await userEvent.selectOptions(screen.getByLabelText("Modèle"), "portail-de-donnees");
  await userEvent.type(screen.getByLabelText("Titre"), "Mon Portail");
  await userEvent.click(screen.getByRole("button", { name: "Créer" }));
  await waitFor(() =>
    expect(seen).toEqual([{ title: "Mon Portail", withSample: true, slug: "mon-portail" }]),
  );
});
