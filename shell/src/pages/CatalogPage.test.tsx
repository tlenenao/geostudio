// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, vi } from "vitest";
import { MemoryRouter, Link } from "react-router-dom";
import { createItemClient } from "../api/itemClient";
import { ItemClientProvider } from "../api/ItemClientProvider";
import { CatalogPage } from "./CatalogPage";
import { mapInstances } from "../test/MockMaplibreMap";

vi.mock("../shell/ItemActions", () => ({ ItemActions: () => <span>actions</span> }));
vi.mock("../shell/NewItemButton", () => ({
  NewItemButton: () => <button>Nouveau</button>,
}));

// CatalogPage monte désormais CatalogSpatialFilter (SP-55, GAP-06), qui
// instancie une vraie carte MapLibre — jsdom n'a pas de WebGL (piège
// CLAUDE.md n°10). Même mock que CatalogSpatialFilter.test.tsx/
// MapView.*.test.tsx.
vi.mock("maplibre-gl", async () => {
  const { MockMap } = await import("../test/MockMaplibreMap");
  return { Map: MockMap, setWorkerUrl: () => {} };
});

import { delay, http, HttpResponse } from "msw";
import { server } from "../test/msw/server";

// jsdom n'implémente pas window.matchMedia (cf. ItemDetailPage.test.tsx,
// piège n°10) ; TriptychLayout l'appelle via useNarrowViewport. Stub local
// au fichier, jamais dans shell/src/test/setup.ts. matches: false => le
// layout "large" (3 volets simultanés), pas les onglets.
beforeEach(() => {
  vi.stubGlobal(
    "matchMedia",
    vi.fn().mockReturnValue({
      matches: false,
      addEventListener: () => {},
      removeEventListener: () => {},
    }),
  );
  mapInstances.length = 0;
});

function wrapper({ children }: { children: ReactNode }) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const client = createItemClient({
    coreUrl: "https://core.test",
    getToken: () => "test-token",
  });
  return (
    <MemoryRouter>
      <QueryClientProvider client={queryClient}>
        <ItemClientProvider client={client}>{children}</ItemClientProvider>
      </QueryClientProvider>
    </MemoryRouter>
  );
}

function mockCatalogItems() {
  server.use(
    http.get("https://core.test/v1/items", ({ request }) => {
      const url = new URL(request.url);
      const q = url.searchParams.get("q");
      const all = [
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
        },
        {
          pk: "2",
          resourceType: "dashboard",
          title: "Beta",
          abstract: "",
          owner: "alice",
          thumbnailUrl: null,
          date: "",
          configId: null,
          isPublished: false,
        },
      ];
      const items = q ? all.filter((i) => i.title.toLowerCase().includes(q.toLowerCase())) : all;
      return HttpResponse.json({ items, total: items.length, page: 1, pageSize: 12 });
    }),
  );
}

test("lists items from the catalog", async () => {
  mockCatalogItems();
  render(<CatalogPage onOpenItem={() => {}} />, { wrapper });
  expect(await screen.findByText("Alpha")).toBeInTheDocument();
  expect(screen.getByText("Beta")).toBeInTheDocument();
  expect(screen.getAllByText("actions").length).toBeGreaterThan(0);
});

test("REV-284(c) : un <h2> « Résultats » (sr-only) précède la grille", async () => {
  mockCatalogItems();
  render(<CatalogPage onOpenItem={() => {}} />, { wrapper });
  await screen.findByText("Alpha");
  expect(screen.getByRole("heading", { level: 2, name: "Résultats" })).toBeInTheDocument();
});

test("filters by search term", async () => {
  mockCatalogItems();
  render(<CatalogPage onOpenItem={() => {}} />, { wrapper });
  await screen.findByText("Alpha");
  await userEvent.type(screen.getByLabelText("Rechercher"), "beta");
  await waitFor(() => expect(screen.queryByText("Alpha")).not.toBeInTheDocument());
  expect(screen.getByText("Beta")).toBeInTheDocument();
});

test("filters the catalog by scope", async () => {
  let lastUrl = "";
  server.use(
    http.get("https://core.test/v1/items", ({ request }) => {
      lastUrl = request.url;
      return HttpResponse.json({ items: [], total: 0, page: 1, pageSize: 12 });
    }),
  );
  render(<CatalogPage onOpenItem={() => {}} />, { wrapper });
  await userEvent.selectOptions(screen.getByLabelText("Portée"), "mine");
  await waitFor(() => expect(new URL(lastUrl).searchParams.get("scope")).toBe("mine"));
});

function mockFacets() {
  server.use(
    http.get("https://core.test/v1/items/facets", () =>
      HttpResponse.json({
        owners: [
          { username: "alice", count: 3 },
          { username: "bob", count: 1 },
        ],
        keywords: [
          { keyword: "voirie", count: 2 },
          { keyword: "incidents", count: 1 },
        ],
      }),
    ),
  );
}

test("trie le catalogue (sélecteur Trier par)", async () => {
  let lastUrl = "";
  mockFacets();
  server.use(
    http.get("https://core.test/v1/items", ({ request }) => {
      lastUrl = request.url;
      return HttpResponse.json({ items: [], total: 0, page: 1, pageSize: 12 });
    }),
  );
  render(<CatalogPage onOpenItem={() => {}} />, { wrapper });
  await userEvent.selectOptions(screen.getByLabelText("Trier par"), "title_asc");
  await waitFor(() => expect(new URL(lastUrl).searchParams.get("sort")).toBe("title_asc"));
});

test("recherche : le tri passe à « Pertinence » (sort=relevance) tant que q est posé, sauf choix explicite", async () => {
  let lastUrl = "";
  mockFacets();
  server.use(
    http.get("https://core.test/v1/items", ({ request }) => {
      lastUrl = request.url;
      return HttpResponse.json({ items: [], total: 0, page: 1, pageSize: 12 });
    }),
  );
  render(<CatalogPage onOpenItem={() => {}} />, { wrapper });
  await waitFor(() => expect(new URL(lastUrl).searchParams.get("sort")).toBe("date_desc"));
  await userEvent.type(screen.getByLabelText("Rechercher"), "voirie");
  await waitFor(() => expect(new URL(lastUrl).searchParams.get("sort")).toBe("relevance"));
  await userEvent.selectOptions(screen.getByLabelText("Trier par"), "title_asc");
  await waitFor(() => expect(new URL(lastUrl).searchParams.get("sort")).toBe("title_asc"));
});

test("filtre par propriétaire (facette peuplée par useItemFacets)", async () => {
  let lastUrl = "";
  mockFacets();
  server.use(
    http.get("https://core.test/v1/items", ({ request }) => {
      lastUrl = request.url;
      return HttpResponse.json({ items: [], total: 0, page: 1, pageSize: 12 });
    }),
  );
  render(<CatalogPage onOpenItem={() => {}} />, { wrapper });
  const select = screen.getByLabelText("Propriétaire") as HTMLSelectElement;
  await waitFor(() =>
    expect(Array.from(select.querySelectorAll("option")).map((o) => o.textContent)).toEqual([
      "Tous",
      "alice (3)",
      "bob (1)",
    ]),
  );
  await userEvent.selectOptions(select, "bob");
  await waitFor(() => expect(new URL(lastUrl).searchParams.get("owner")).toBe("bob"));
});

test("filtre par mot-clé (chip à bascule, peuplé par useItemFacets)", async () => {
  let lastUrl = "";
  mockFacets();
  server.use(
    http.get("https://core.test/v1/items", ({ request }) => {
      lastUrl = request.url;
      return HttpResponse.json({ items: [], total: 0, page: 1, pageSize: 12 });
    }),
  );
  render(<CatalogPage onOpenItem={() => {}} />, { wrapper });
  const chip = await screen.findByRole("button", { name: /^voirie/ });
  expect(chip).toHaveAttribute("aria-pressed", "false");
  await userEvent.click(chip);
  expect(chip).toHaveAttribute("aria-pressed", "true");
  await waitFor(() => expect(new URL(lastUrl).searchParams.getAll("keyword")).toEqual(["voirie"]));
  await userEvent.click(chip);
  expect(chip).toHaveAttribute("aria-pressed", "false");
  await waitFor(() => expect(new URL(lastUrl).searchParams.getAll("keyword")).toEqual([]));
});

test("SP-55 : dessiner un rectangle sur CatalogSpatialFilter filtre le catalogue par bbox", async () => {
  let lastUrl = "";
  mockFacets();
  server.use(
    http.get("https://core.test/v1/items", ({ request }) => {
      lastUrl = request.url;
      return HttpResponse.json({ items: [], total: 0, page: 1, pageSize: 12 });
    }),
  );
  render(<CatalogPage onOpenItem={() => {}} />, { wrapper });
  // t03-005 : la carte n'est ni chargée ni montée avant l'action explicite.
  expect(mapInstances.length).toBe(0);
  await userEvent.click(screen.getByRole("button", { name: "Afficher la carte" }));
  await waitFor(() => expect(mapInstances.length).toBeGreaterThan(0));
  const map = mapInstances[0];

  act(() => {
    map.fire("mousedown", { lngLat: { lng: 1.0, lat: 45.0 } });
    map.fire("mouseup", { lngLat: { lng: 2.0, lat: 46.0 } });
  });

  await waitFor(() => expect(new URL(lastUrl).searchParams.get("bbox")).toBe("1,45,2,46"));
});

// I1 (jumelle) : un rectangle tracé sur une copie du monde (lng > 180) est replié avant
// d'atteindre le cœur (400 sinon, `core/app/bbox.py`).
test("un rectangle tracé au-delà de l'antiméridien est replié dans ±180", async () => {
  let lastUrl = "";
  mockFacets();
  server.use(
    http.get("https://core.test/v1/items", ({ request }) => {
      lastUrl = request.url;
      return HttpResponse.json({ items: [], total: 0, page: 1, pageSize: 12 });
    }),
  );
  render(<CatalogPage onOpenItem={() => {}} />, { wrapper });
  await userEvent.click(screen.getByRole("button", { name: "Afficher la carte" }));
  await waitFor(() => expect(mapInstances.length).toBeGreaterThan(0));
  act(() => {
    mapInstances[0].fire("mousedown", { lngLat: { lng: 170, lat: 0 } });
    mapInstances[0].fire("mouseup", { lngLat: { lng: 190, lat: 10 } });
  });
  await waitFor(() => expect(new URL(lastUrl).searchParams.get("bbox")).toBe("170,0,-170,10"));
});

test("le filtre Type propose « App » (un seul type) et les dix autres types plus « Tous »", () => {
  render(<CatalogPage onOpenItem={() => {}} />, { wrapper });

  const select = screen.getByLabelText("Type");
  expect(select.querySelectorAll("option")).toHaveLength(12);
  expect(Array.from(select.querySelectorAll("option")).map((o) => o.value)).toContain("apps");
  expect(Array.from(select.querySelectorAll("option")).map((o) => o.value)).toContain("dataset");
  expect(Array.from(select.querySelectorAll("option")).map((o) => o.value)).toContain("tileset3d");
});

test("le type « App » interroge le cœur avec la liste app,dashboard,site", async () => {
  const urls: string[] = [];
  server.use(
    http.get("https://core.test/v1/items", ({ request }) => {
      urls.push(request.url);
      return HttpResponse.json({ items: [], total: 0, page: 1, pageSize: 12 });
    }),
  );
  render(<CatalogPage onOpenItem={() => {}} />, { wrapper });
  fireEvent.change(screen.getByLabelText("Type"), { target: { value: "apps" } });
  await waitFor(() =>
    expect(urls.some((u) => new URL(u).searchParams.get("type") === "app,dashboard,site")).toBe(
      true,
    ),
  );
});

test("fixedType locks the type filter and hides the selector", async () => {
  // Un tour de requête tardif d'un test précédent peut atterrir ici (msw 3) :
  // on garde donc toutes les URL plutôt que la dernière.
  const urls: string[] = [];
  server.use(
    http.get("https://core.test/v1/items", ({ request }) => {
      urls.push(request.url);
      return HttpResponse.json({ items: [], total: 0, page: 1, pageSize: 12 });
    }),
  );
  render(<CatalogPage onOpenItem={() => {}} fixedType="bookmark" />, { wrapper });
  await waitFor(() =>
    expect(urls.map((u) => new URL(u).searchParams.get("type"))).toContain("bookmark"),
  );
  expect(screen.queryByLabelText("Type")).not.toBeInTheDocument();
});

test("n'affiche plus de liens vers /reports, /bookmarks ni /analytics/sql dans le volet de filtre", async () => {
  render(<CatalogPage onOpenItem={() => {}} />, {
    wrapper: ({ children }: { children: ReactNode }) => {
      const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
      const client = createItemClient({ coreUrl: "https://core.test", getToken: () => "t" });
      return (
        <MemoryRouter initialEntries={["/?type=bookmark"]}>
          <QueryClientProvider client={queryClient}>
            <ItemClientProvider client={client}>{children}</ItemClientProvider>
          </QueryClientProvider>
        </MemoryRouter>
      );
    },
  });
  await screen.findByRole("combobox", { name: "Type" });
  for (const name of ["Rapports planifiés →", "Signets →", "SQL Lab →"]) {
    expect(screen.queryByRole("link", { name })).not.toBeInTheDocument();
  }
});

test("rend la prop tabs en tête de la colonne centrale", async () => {
  render(<CatalogPage onOpenItem={() => {}} tabs={<p>onglets-test</p>} />, { wrapper });
  expect(await screen.findByText("onglets-test")).toBeInTheDocument();
});

test("prend le type initial depuis le paramètre d'URL ?type=", async () => {
  function wrapperWithInitialType({ children }: { children: ReactNode }) {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    const client = createItemClient({
      coreUrl: "https://core.test",
      getToken: () => "test-token",
    });
    return (
      <MemoryRouter initialEntries={["/?type=map"]}>
        <QueryClientProvider client={queryClient}>
          <ItemClientProvider client={client}>{children}</ItemClientProvider>
        </QueryClientProvider>
      </MemoryRouter>
    );
  }

  render(<CatalogPage onOpenItem={() => {}} />, { wrapper: wrapperWithInitialType });
  await screen.findByText("GeoStudio").catch(() => {});
  expect(screen.getByLabelText("Type")).toHaveValue("map");
});

test("setType met à jour la query au changement de filtre (history réelle testée en E2E, Task 6)", async () => {
  // La propriété "une seule entrée d'historique par changement de filtre"
  // (correctif SP-30a : `{ replace: true }` sur setSearchParams) n'a pas de
  // prise fiable au niveau unitaire — MemoryRouter n'expose pas sa pile
  // d'historique. Ce test couvre le comportement observable (le select
  // suit chaque changement) ; la propriété de non-empilement est vérifiée
  // en E2E via `page.goBack()` (Task 6).
  let lastUrl = "";
  server.use(
    http.get("https://core.test/v1/items", ({ request }) => {
      lastUrl = request.url;
      return HttpResponse.json({ items: [], total: 0, page: 1, pageSize: 12 });
    }),
  );
  render(<CatalogPage onOpenItem={() => {}} />, { wrapper });
  await screen.findByLabelText("Type");
  await userEvent.selectOptions(screen.getByLabelText("Type"), "dataset");
  await waitFor(() => expect(new URL(lastUrl).searchParams.get("type")).toBe("dataset"));
  await userEvent.selectOptions(screen.getByLabelText("Type"), "map");
  await waitFor(() => expect(new URL(lastUrl).searchParams.get("type")).toBe("map"));
});

test("réinitialise la page à 1 quand le type change (navigation DomainBar)", async () => {
  let lastUrl = "";
  server.use(
    http.get("https://core.test/v1/items", ({ request }) => {
      lastUrl = request.url;
      // total > pageSize pour que le bouton "Suivant" ne soit pas désactivé
      // (avec total: 0, totalPages vaut 1 et page 1 >= totalPages).
      return HttpResponse.json({ items: [], total: 20, page: 1, pageSize: 12 });
    }),
  );
  function Harness() {
    return (
      <>
        <Link to="/?type=dataset">Données</Link>
        <CatalogPage onOpenItem={() => {}} />
      </>
    );
  }
  render(
    <MemoryRouter initialEntries={["/?type=map"]}>
      <QueryClientProvider
        client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
      >
        <ItemClientProvider
          client={createItemClient({ coreUrl: "https://core.test", getToken: () => "t" })}
        >
          <Harness />
        </ItemClientProvider>
      </QueryClientProvider>
    </MemoryRouter>,
  );
  await waitFor(() => expect(new URL(lastUrl).searchParams.get("type")).toBe("map"));
  await userEvent.click(screen.getByRole("button", { name: "Suivant" }));
  await waitFor(() => expect(new URL(lastUrl).searchParams.get("page")).toBe("2"));
  await userEvent.click(screen.getByText("Données"));
  await waitFor(() => expect(new URL(lastUrl).searchParams.get("page")).toBe("1"));
});

test("le volet Résumé affiche le compte total et les filtres actifs", async () => {
  mockCatalogItems();
  render(<CatalogPage onOpenItem={() => {}} />, { wrapper });
  await screen.findByText("Alpha");
  expect((await screen.findAllByText("2 éléments")).length).toBeGreaterThan(0);
});

test("openError affiche le message d'échec d'ouverture dans le volet Catalogue", () => {
  render(<CatalogPage onOpenItem={() => {}} openError="Échec de l'ouverture de l'élément." />, {
    wrapper,
  });
  expect(screen.getByRole("alert")).toHaveTextContent("Échec de l'ouverture de l'élément.");
});

test("propose de créer un item quand le catalogue est vide sans filtre", async () => {
  server.use(
    http.get("https://core.test/v1/items", () =>
      HttpResponse.json({ items: [], total: 0, page: 1, pageSize: 12 }),
    ),
    http.get("https://core.test/v1/items/facets", () =>
      HttpResponse.json({ owners: [], keywords: [] }),
    ),
  );
  render(<CatalogPage onOpenItem={() => {}} />, { wrapper });
  expect(await screen.findByText("Aucun élément pour l'instant")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Nouveau" })).toBeInTheDocument();
});

test("propose de réinitialiser les filtres quand la recherche ne trouve rien", async () => {
  server.use(
    http.get("https://core.test/v1/items", ({ request }) => {
      const url = new URL(request.url);
      const q = url.searchParams.get("q");
      if (q === "zzz-introuvable") {
        return HttpResponse.json({ items: [], total: 0, page: 1, pageSize: 12 });
      }
      return HttpResponse.json({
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
          },
        ],
        total: 1,
        page: 1,
        pageSize: 12,
      });
    }),
    http.get("https://core.test/v1/items/facets", () =>
      HttpResponse.json({ owners: [], keywords: [] }),
    ),
  );
  render(<CatalogPage onOpenItem={() => {}} />, { wrapper });
  await screen.findByText("Alpha");
  await userEvent.type(screen.getByLabelText("Rechercher"), "zzz-introuvable");
  expect((await screen.findAllByText("Aucun résultat")).length).toBeGreaterThan(0);
  expect(screen.getByRole("button", { name: "Réinitialiser les filtres" })).toBeInTheDocument();
});

test("affiche l'état vide filtré (pas 'catalogue vide') quand la portée sélectionnée n'a aucun résultat", async () => {
  server.use(
    http.get("https://core.test/v1/me", () =>
      HttpResponse.json({
        id: "u1",
        username: "alice",
        tenantId: "t1",
        role: { id: "r1", name: "Analyste", slug: "analyst" },
        privileges: [],
        version: "0.1.0",
        tenantSlug: "demo",
      }),
    ),
    http.get("https://core.test/v1/items", ({ request }) => {
      const url = new URL(request.url);
      if (url.searchParams.get("scope") === "mine") {
        return HttpResponse.json({ items: [], total: 0, page: 1, pageSize: 12 });
      }
      return HttpResponse.json({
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
          },
        ],
        total: 1,
        page: 1,
        pageSize: 12,
      });
    }),
    http.get("https://core.test/v1/items/facets", () =>
      HttpResponse.json({ owners: [], keywords: [] }),
    ),
  );
  render(<CatalogPage onOpenItem={() => {}} />, { wrapper });
  await screen.findByText("Alpha");
  await userEvent.selectOptions(screen.getByLabelText("Portée"), "mine");
  expect((await screen.findAllByText("Aucun résultat")).length).toBeGreaterThan(0);
  expect(screen.queryByText("Aucun élément pour l'instant")).not.toBeInTheDocument();
});

test("réinitialiser les filtres vide la recherche et réaffiche les éléments", async () => {
  server.use(
    http.get("https://core.test/v1/items", ({ request }) => {
      const url = new URL(request.url);
      if (url.searchParams.get("q") === "zzz-introuvable") {
        return HttpResponse.json({ items: [], total: 0, page: 1, pageSize: 12 });
      }
      return HttpResponse.json({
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
          },
        ],
        total: 1,
        page: 1,
        pageSize: 12,
      });
    }),
    http.get("https://core.test/v1/items/facets", () =>
      HttpResponse.json({ owners: [], keywords: [] }),
    ),
  );
  render(<CatalogPage onOpenItem={() => {}} />, { wrapper });
  await screen.findByText("Alpha");
  await userEvent.type(screen.getByLabelText("Rechercher"), "zzz-introuvable");
  await screen.findAllByText("Aucun résultat");
  await userEvent.click(screen.getByRole("button", { name: "Réinitialiser les filtres" }));
  await waitFor(() => expect(screen.getByLabelText("Rechercher")).toHaveValue(""));
  expect(await screen.findByText("Alpha")).toBeInTheDocument();
});

test("suit ?type= quand il change après une navigation (DomainBar) sans remonter la page", async () => {
  // Régression : CatalogPage lisait ?type= dans un useState initializer, donc
  // une navigation vers la même page montée (Cartes -> Données via DomainBar)
  // ne mettait pas à jour le select/la grille. L'URL doit être la seule
  // source de vérité.
  function Harness() {
    return (
      <>
        <Link to="/?type=dataset">Données</Link>
        <CatalogPage onOpenItem={() => {}} />
      </>
    );
  }
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const client = createItemClient({
    coreUrl: "https://core.test",
    getToken: () => "test-token",
  });
  render(
    <MemoryRouter initialEntries={["/?type=map"]}>
      <QueryClientProvider client={queryClient}>
        <ItemClientProvider client={client}>
          <Harness />
        </ItemClientProvider>
      </QueryClientProvider>
    </MemoryRouter>,
  );

  expect(screen.getByLabelText("Type")).toHaveValue("map");

  await userEvent.click(screen.getByText("Données"));

  await waitFor(() => expect(screen.getByLabelText("Type")).toHaveValue("dataset"));
});

test("filtre par statut de contenu (status=) et badge Référence/Déprécié sur la carte (ARC-05)", async () => {
  let lastUrl = "";
  server.use(
    http.get("https://core.test/v1/items/facets", () =>
      HttpResponse.json({
        owners: [],
        keywords: [],
        statuses: [
          { status: "none", count: 4 },
          { status: "authoritative", count: 2 },
        ],
      }),
    ),
    http.get("https://core.test/v1/items", ({ request }) => {
      lastUrl = request.url;
      const base = { resourceType: "map", abstract: "", owner: "a", thumbnailUrl: null };
      return HttpResponse.json({
        items: [
          { ...base, pk: "r", title: "Réf", contentStatus: "authoritative" },
          { ...base, pk: "d", title: "Vieux", contentStatus: "deprecated" },
          { ...base, pk: "n", title: "Normal", contentStatus: "none" },
        ],
        total: 3,
        page: 1,
        pageSize: 12,
      });
    }),
  );
  render(<CatalogPage onOpenItem={() => {}} />, { wrapper });
  expect(await screen.findByText("Référence", { selector: "span" })).toBeTruthy();
  expect(screen.getByText("Déprécié", { selector: "span" })).toBeTruthy();
  expect(screen.getAllByText("Référence", { selector: "span" })).toHaveLength(1);
  const select = screen.getByLabelText("Statut") as HTMLSelectElement;
  await waitFor(() =>
    expect(Array.from(select.querySelectorAll("option")).map((o) => o.textContent)).toContain(
      "Référence (2)",
    ),
  );
  await userEvent.selectOptions(select, "authoritative");
  await waitFor(() => expect(new URL(lastUrl).searchParams.get("status")).toBe("authoritative"));
});

function mockMeAndOwned(privileges: string[], ownedTotal: number) {
  server.use(
    http.get("https://core.test/v1/me", () =>
      HttpResponse.json({ username: "u", privileges, roleId: "r", isAdmin: false }),
    ),
    http.get("https://core.test/v1/instance", () => HttpResponse.json({ copilotEnabled: false })),
    http.get("https://core.test/v1/items", ({ request }) => {
      const mine = new URL(request.url).searchParams.get("scope") === "mine";
      return HttpResponse.json({
        items: [],
        total: mine ? ownedTotal : 0,
        page: 1,
        pageSize: 12,
      });
    }),
  );
}

test("UX-03 : un créateur sans item possédé voit « Démarrer », sauf avec un filtre", async () => {
  mockMeAndOwned(["apps.manage"], 0);
  render(<CatalogPage onOpenItem={() => {}} />, { wrapper });
  expect(await screen.findByRole("heading", { name: "Démarrer" })).toBeInTheDocument();
  await userEvent.type(screen.getByLabelText("Rechercher"), "x");
  await waitFor(() => expect(screen.queryByRole("heading", { name: "Démarrer" })).toBeNull());
});

test("UX-03 : un créateur qui possède un item ne voit pas « Démarrer »", async () => {
  mockMeAndOwned(["apps.manage"], 3);
  render(<CatalogPage onOpenItem={() => {}} />, { wrapper });
  await screen.findByText("Aucun élément pour l'instant");
  expect(screen.queryByRole("heading", { name: "Démarrer" })).toBeNull();
});

test("UX-06 : un lecteur au catalogue vide voit l'accueil lecteur, sans « Nouveau »", async () => {
  mockMeAndOwned(["analytics.view"], 0);
  render(<CatalogPage onOpenItem={() => {}} />, { wrapper });
  expect(await screen.findByText("Rien n'a encore été partagé avec vous.")).toBeInTheDocument();
  expect(screen.queryByRole("heading", { name: "Démarrer" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Nouveau" })).toBeNull();
});

test("un lecteur ne voit pas « Nouveau » pendant le chargement du profil", async () => {
  mockMeAndOwned(["analytics.view"], 0);
  server.use(
    http.get("https://core.test/v1/me", async () => {
      await delay(300);
      return HttpResponse.json({ username: "u", privileges: ["analytics.view"], roleId: "r" });
    }),
  );
  render(<CatalogPage onOpenItem={() => {}} />, { wrapper });
  await new Promise((r) => setTimeout(r, 150));
  expect(screen.queryByText("Aucun élément pour l'instant")).toBeNull();
  expect(screen.queryByRole("button", { name: "Nouveau" })).toBeNull();
  expect(await screen.findByText("Rien n'a encore été partagé avec vous.")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Nouveau" })).toBeNull();
});
