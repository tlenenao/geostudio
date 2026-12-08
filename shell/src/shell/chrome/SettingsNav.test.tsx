// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { http, HttpResponse } from "msw";
import { server } from "../../test/msw/server";
import { createItemClient } from "../../api/itemClient";
import { ItemClientProvider } from "../../api/ItemClientProvider";
import { SettingsNav } from "./SettingsNav";

function mockMe(privileges: string[]) {
  server.use(
    http.get("https://core.test/v1/me", () =>
      HttpResponse.json({
        id: "u1",
        username: "alice",
        firstName: "Alice",
        lastName: "Martin",
        role: { id: "role-1", name: "Administrateur", slug: "admin" },
        privileges,
      }),
    ),
  );
}

function renderNav(initialPath = "/admin/extensions") {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const client = createItemClient({ coreUrl: "https://core.test", getToken: () => "t" });
  return render(
    <MemoryRouter initialEntries={[initialPath]}>
      <QueryClientProvider client={queryClient}>
        <ItemClientProvider client={client}>
          <SettingsNav />
        </ItemClientProvider>
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

const ALL_PRIVILEGES = [
  "admin.extensions.manage",
  "settings.instance.manage",
  "admin.roles.manage",
  "admin.users.manage",
  "admin.collections.manage",
  "admin.harvest.manage",
  "compliance.manage",
];

test("toujours les liens retour au catalogue et Général, même sans aucun privilège", async () => {
  mockMe([]);
  renderNav();
  expect(await screen.findByRole("link", { name: "← Retour au catalogue" })).toHaveAttribute(
    "href",
    "/",
  );
  expect(screen.getByRole("link", { name: "Général →" })).toHaveAttribute("href", "/settings");
  for (const name of [
    "Extensions →",
    "Outils d'infrastructure →",
    "Rôles et privilèges →",
    "Utilisateurs →",
    "Collections →",
    "Moissonnage →",
    "Conformité (RGPD) →",
  ]) {
    expect(screen.queryByRole("link", { name })).not.toBeInTheDocument();
  }
});

test("affiche Général et les sept liens admin quand tous les privilèges sont détenus", async () => {
  mockMe(ALL_PRIVILEGES);
  renderNav();
  expect(await screen.findByRole("link", { name: "Général →" })).toHaveAttribute(
    "href",
    "/settings",
  );
  expect(await screen.findByRole("link", { name: "Extensions →" })).toHaveAttribute(
    "href",
    "/admin/extensions",
  );
  expect(screen.getByRole("link", { name: "Outils d'infrastructure →" })).toHaveAttribute(
    "href",
    "/admin/infrastructure",
  );
  expect(screen.getByRole("link", { name: "Rôles et privilèges →" })).toHaveAttribute(
    "href",
    "/admin/roles",
  );
  expect(screen.getByRole("link", { name: "Utilisateurs →" })).toHaveAttribute(
    "href",
    "/admin/users",
  );
  expect(screen.getByRole("link", { name: "Collections →" })).toHaveAttribute(
    "href",
    "/admin/collections",
  );
  expect(screen.getByRole("link", { name: "Moissonnage →" })).toHaveAttribute(
    "href",
    "/admin/harvest",
  );
  expect(screen.getByRole("link", { name: "Conformité (RGPD) →" })).toHaveAttribute(
    "href",
    "/admin/compliance",
  );
});

test("ne montre que Général et Rôles quand seul admin.roles.manage est détenu", async () => {
  mockMe(["admin.roles.manage"]);
  renderNav();
  expect(await screen.findByRole("link", { name: "Rôles et privilèges →" })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Général →" })).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "Utilisateurs →" })).not.toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "Extensions →" })).not.toBeInTheDocument();
});

test("marque la page courante comme active (aria-current) parmi les liens admin", async () => {
  mockMe(ALL_PRIVILEGES);
  renderNav("/admin/roles");
  const rolesLink = await screen.findByRole("link", { name: "Rôles et privilèges →" });
  expect(rolesLink).toHaveAttribute("aria-current", "page");
  const usersLink = screen.getByRole("link", { name: "Utilisateurs →" });
  expect(usersLink).not.toHaveAttribute("aria-current");
});

test("marque Général comme actif sur /settings", async () => {
  mockMe([]);
  renderNav("/settings");
  const generalLink = await screen.findByRole("link", { name: "Général →" });
  expect(generalLink).toHaveAttribute("aria-current", "page");
});

test("permet de naviguer d'une page admin à une autre sans repasser par /admin/extensions", async () => {
  mockMe(ALL_PRIVILEGES);
  renderNav("/admin/roles");
  expect(await screen.findByRole("link", { name: "Utilisateurs →" })).toHaveAttribute(
    "href",
    "/admin/users",
  );
});

test("le lien Conformité est visible avec admin.users.manage seul (j08-002)", async () => {
  mockMe(["admin.users.manage"]);
  renderNav();
  expect(await screen.findByRole("link", { name: "Conformité (RGPD) →" })).toHaveAttribute(
    "href",
    "/admin/compliance",
  );
});

test("le lien Activité suit le privilège tasks.view", async () => {
  mockMe(["tasks.view"]);
  const { unmount } = renderNav();
  expect(await screen.findByRole("link", { name: "Activité →" })).toHaveAttribute(
    "href",
    "/activity",
  );
  unmount();
  mockMe([]);
  renderNav();
  await screen.findByRole("link", { name: "Général →" });
  expect(screen.queryByRole("link", { name: "Activité →" })).not.toBeInTheDocument();
});
