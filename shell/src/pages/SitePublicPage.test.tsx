// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { expect, test, vi } from "vitest";
import type { AppConfig, Item, ItemClient } from "../api/types";
import { ItemClientProvider } from "../api/ItemClientProvider";
import { SitePublicPage } from "./SitePublicPage";
import type { AuthState } from "../auth/useAuth";
import { READ_ONLY_PERMISSIONS } from "../auth/permissions";
import { expectTokenizedClasses } from "../ui/kit/testUtils";

const authState: AuthState = {
  isLoading: false,
  isAuthenticated: false,
  username: null,
  error: null,
  getAccessToken: () => undefined,
  signIn: vi.fn(),
  signOut: vi.fn(),
};
vi.mock("../auth/useAuth", () => ({ useAuth: () => authState }));

function renderSite(client: Partial<ItemClient>, slug = "mon-portail") {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client as ItemClient}>
        <MemoryRouter initialEntries={[`/sites/${slug}`]}>
          <SitePublicPage slug={slug} />
        </MemoryRouter>
      </ItemClientProvider>
    </QueryClientProvider>,
  );
}

const siteItem: Item = {
  pk: "42",
  resourceType: "site",
  title: "Mon Portail",
  abstract: "",
  owner: "alice",
  thumbnailUrl: null,
  date: "",
  configId: "cfg-1",
  isPublished: true,
  slug: "mon-portail",
  permissions: READ_ONLY_PERMISSIONS,
  license: "",
  language: "fr",
};

const config: AppConfig = {
  kind: "app",
  theme: {},
  dataSources: [],
  messages: [],
  layout: {
    type: "grid",
    breakpoints: {},
    items: [
      {
        id: "t1",
        widget: "text",
        x: 0,
        y: 0,
        w: 4,
        h: 1,
        props: { text: "Bienvenue sur le portail" },
      },
    ],
  },
};

test("200: renders the published site's runtime layout via AppRenderer", async () => {
  renderSite({
    getItemBySlug: vi.fn().mockResolvedValue(siteItem),
    getPublicAppConfig: vi.fn().mockResolvedValue(config),
  });
  expect(await screen.findByText("Bienvenue sur le portail")).toBeInTheDocument();
  expect(screen.queryByText(/introuvable/i)).not.toBeInTheDocument();
});

test("REV-284(b) : un <h1> (sr-only) porte le titre du site", async () => {
  renderSite({
    getItemBySlug: vi.fn().mockResolvedValue(siteItem),
    getPublicAppConfig: vi.fn().mockResolvedValue(config),
  });
  expect(await screen.findByRole("heading", { level: 1, name: "Mon Portail" })).toBeInTheDocument();
});

test("SP-55 : pose document.title/meta description/canonical une fois le site chargé", async () => {
  renderSite({
    getItemBySlug: vi.fn().mockResolvedValue({ ...siteItem, abstract: "Un portail de démo" }),
    getPublicAppConfig: vi.fn().mockResolvedValue(config),
  });
  await screen.findByText("Bienvenue sur le portail");

  expect(document.title).toBe("Mon Portail");
  expect(document.querySelector('meta[name="description"]')?.getAttribute("content")).toBe(
    "Un portail de démo",
  );
  expect(document.querySelector('link[rel="canonical"]')?.getAttribute("href")).toBe(
    `${window.location.origin}/sites/mon-portail`,
  );
});

test("shows the shared LoadingState (role=status, spinner) while the item is in flight", () => {
  renderSite({
    getItemBySlug: vi.fn(() => new Promise<Item>(() => {})),
    getPublicAppConfig: vi.fn().mockResolvedValue(config),
  });
  const status = screen.getByRole("status");
  expect(status).toHaveTextContent("Chargement…");
  expect(status.querySelector('[aria-hidden="true"]')).not.toBeNull();
});

test("404: shows a not-found message without leaking whether the slug exists, and never fetches the config", async () => {
  const getPublicAppConfig = vi.fn().mockResolvedValue(config);
  const { container } = renderSite(
    {
      getItemBySlug: vi.fn().mockRejectedValue(new Error("404")),
      getPublicAppConfig,
    },
    "nexiste-pas",
  );
  expect(await screen.findByRole("alert")).toHaveTextContent(/introuvable/i);
  expect(screen.getByRole("alert")).not.toHaveTextContent(/nexiste-pas/i);
  expect(getPublicAppConfig).not.toHaveBeenCalled();
  // P35.03 : soft-404 — titre explicite + noindex, repère <main>/<h1>.
  expect(document.title).toBe("Page introuvable.");
  expect(document.querySelector('meta[name="robots"]')?.getAttribute("content")).toBe("noindex");
  expect(screen.getByRole("main")).toBeInTheDocument();
  expect(screen.getByRole("heading", { level: 1 })).toBeInTheDocument();
  // SP-B12b: pas de couleur Tailwind de palette codée en dur. `container`
  // (pas l'élément role="alert" lui-même) : `Element.innerHTML` ne reflète
  // que le balisage des ENFANTS d'un élément, jamais ses propres attributs
  // — vérifié par falsification (cf. rapport de tâche) que checker le <p>
  // directement passait vacuously même sans correctif.
  expectTokenizedClasses(container);
});

test("REV-467 (d) : le site public porte le lien vers la déclaration d'accessibilité", async () => {
  renderSite({
    getItemBySlug: vi.fn().mockResolvedValue(siteItem),
    getPublicAppConfig: vi.fn().mockResolvedValue(config),
  });
  await screen.findByText("Bienvenue sur le portail");
  expect(screen.getByRole("link", { name: /accessibilit/i })).toHaveAttribute(
    "href",
    "/accessibilite",
  );
});
