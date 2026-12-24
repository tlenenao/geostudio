// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, vi } from "vitest";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { http, HttpResponse } from "msw";
import { server } from "../test/msw/server";
import { createItemClient } from "../api/itemClient";
import { ItemClientProvider } from "../api/ItemClientProvider";
import { ConfigProvider } from "../ConfigContext";
import type { AppConfig } from "../config";
import { SettingsPage } from "./SettingsPage";
import { loadTenantLook } from "../lib/theme";

// Radix (kit : Checkbox) appelle ResizeObserver, absent de jsdom : stub local au fichier.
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

// Stub for window.matchMedia (jsdom doesn't implement it)
Object.defineProperty(window, "matchMedia", {
  writable: true,
  value: (query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: () => {}, // deprecated
    removeListener: () => {}, // deprecated
    addEventListener: () => {},
    removeEventListener: () => {},
    dispatchEvent: () => true,
  }),
});

const OIDC_CONFIG: AppConfig = {
  coreUrl: "https://core.test",
  oidcAuthority: "https://kc.test/realms/geostudio",
  oidcClientId: "shell",
  oidcRedirectUri: "https://app.test/callback",
  authMode: "oidc",
};
const MOCK_CONFIG: AppConfig = { ...OIDC_CONFIG, authMode: "mock" };

function mockMe() {
  server.use(
    http.get("https://core.test/v1/me", () =>
      HttpResponse.json({
        id: "u1",
        tenantId: "t1",
        tenantSlug: "acme",
        username: "alice",
        email: "alice@example.com",
        firstName: "Alice",
        lastName: "Martin",
        role: { id: "role-1", name: "Créateur", slug: "creator" },
        privileges: [],
      }),
    ),
  );
}

function mockPreference(value = "all") {
  server.use(
    http.get("https://core.test/v1/notifications/preference", () => HttpResponse.json({ value })),
  );
}

function renderPage(config: AppConfig = OIDC_CONFIG) {
  // ARC-06 : la section « Clés d'API » charge sa liste à chaque rendu de la page.
  server.use(http.get("https://core.test/v1/api-keys", () => HttpResponse.json([])));
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const client = createItemClient({ coreUrl: "https://core.test", getToken: () => "t" });
  return render(
    <MemoryRouter>
      <QueryClientProvider client={queryClient}>
        <ItemClientProvider client={client}>
          <ConfigProvider config={config}>
            <SettingsPage />
          </ConfigProvider>
        </ItemClientProvider>
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

test("affiche le profil et la préférence de notifications courante", async () => {
  mockMe();
  mockPreference("all");
  renderPage();
  expect(await screen.findByText("alice")).toBeInTheDocument();
  expect(screen.getByText("alice@example.com")).toBeInTheDocument();
  // j13-005 : l'identifiant est exigé par « Ajouter un membre » à un groupe.
  expect(screen.getByText("u1")).toBeInTheDocument();
  expect(screen.getByText("Alice Martin")).toBeInTheDocument();
  expect(screen.getByText("Créateur")).toBeInTheDocument();
  expect(screen.getByText("acme")).toBeInTheDocument();
  expect(await screen.findByRole("radio", { name: "Toutes" })).toBeChecked();
});

test("change la préférence de notifications appelle PATCH avec la nouvelle valeur", async () => {
  mockMe();
  mockPreference("all");
  let patchedBody: unknown = null;
  server.use(
    http.patch("https://core.test/v1/notifications/preference", async ({ request }) => {
      patchedBody = await request.json();
      return HttpResponse.json({ value: "failures_only" });
    }),
  );
  renderPage();
  const failuresRadio = await screen.findByRole("radio", { name: "Échecs seulement" });
  await userEvent.click(failuresRadio);
  await waitFor(() => expect(patchedBody).toEqual({ value: "failures_only" }));
});

test("affiche une erreur si la sauvegarde de la préférence échoue", async () => {
  mockMe();
  mockPreference("all");
  server.use(
    http.patch(
      "https://core.test/v1/notifications/preference",
      () => new HttpResponse(null, { status: 500 }),
    ),
  );
  renderPage();
  const noneRadio = await screen.findByRole("radio", { name: "Aucune" });
  await userEvent.click(noneRadio);
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Échec de l'enregistrement de la préférence.",
  );
});

test("masque la section Compte en mode mock", async () => {
  mockMe();
  mockPreference("all");
  renderPage(MOCK_CONFIG);
  await screen.findByText("alice");
  expect(screen.queryByRole("link", { name: /Gérer mon compte/ })).not.toBeInTheDocument();
});

test("affiche le lien vers la console de compte Keycloak en mode oidc", async () => {
  mockMe();
  mockPreference("all");
  renderPage(OIDC_CONFIG);
  const link = await screen.findByRole("link", { name: /Gérer mon compte/ });
  expect(link).toHaveAttribute("href", "https://kc.test/realms/geostudio/account");
  expect(link).toHaveAttribute("target", "_blank");
});

test("P22.11 : chaque section qui échoue affiche une erreur avec Réessayer", async () => {
  server.use(
    http.get("https://core.test/v1/me", () =>
      HttpResponse.json({ detail: "boom" }, { status: 500 }),
    ),
    http.get("https://core.test/v1/notifications/preference", () =>
      HttpResponse.json({ detail: "boom" }, { status: 500 }),
    ),
  );
  renderPage();
  await waitFor(() => expect(screen.getAllByRole("button", { name: "Réessayer" })).toHaveLength(2));
  const retries = screen.getAllByRole("button", { name: "Réessayer" });
  expect(screen.getAllByRole("alert")).toHaveLength(2);
  // Le cœur revient : « Réessayer » recharge la section.
  mockMe();
  mockPreference("all");
  await userEvent.click(retries[0]);
  expect(await screen.findByText("alice")).toBeInTheDocument();
});

test("AUD-019 : choisir English mémorise la préférence et recharge", async () => {
  mockMe();
  mockPreference("all");
  const reload = vi.fn();
  const original = window.location;
  Object.defineProperty(window, "location", { configurable: true, value: { ...original, reload } });
  try {
    renderPage();
    await userEvent.click(await screen.findByRole("radio", { name: "English" }));
    expect(localStorage.getItem("gs.locale")).toBe("en");
    expect(reload).toHaveBeenCalled();
  } finally {
    Object.defineProperty(window, "location", { configurable: true, value: original });
    localStorage.removeItem("gs.locale");
  }
});

test("refonte UI T8 : look, ambiance, densité et animations s'appliquent et se mémorisent", async () => {
  mockMe();
  mockPreference("all");
  renderPage();
  const html = document.documentElement;
  try {
    const looks = await screen.findByRole("radiogroup", { name: "Look" });
    // Un aperçu par look, rendu par le look lui-même (data-look sur le sous-arbre), une fois sa
    // feuille chargée à la demande (lib/theme.ts, LOOK_SHEETS).
    await waitFor(() => {
      for (const radio of within(looks).getAllByRole("radio"))
        expect(looks.querySelector(`[data-look="${radio.getAttribute("value")}"]`)).not.toBeNull();
    });
    expect(within(looks).getAllByRole("radio")).toHaveLength(4);
    expect(within(looks).getByRole("radio", { name: "Bento (par défaut)" })).toBeChecked();
    await userEvent.click(within(looks).getByRole("radio", { name: "Terroir" }));
    expect(html.dataset.look).toBe("terroir");
    expect(localStorage.getItem("gs-look")).toBe("terroir");
    // L'héritage reste sélectionnable.
    await userEvent.click(within(looks).getByRole("radio", { name: "GeoStudio classique" }));
    expect(html.dataset.look).toBe("geostudio");

    await userEvent.click(screen.getByRole("radio", { name: "Sombre" }));
    expect(html.dataset.theme).toBe("dark");
    await userEvent.click(screen.getByRole("radio", { name: "Compacte" }));
    expect(html.dataset.density).toBe("compact");
    expect(localStorage.getItem("gs-density")).toBe("compact");
    await userEvent.click(screen.getByRole("radio", { name: "Réduites" }));
    expect(html.dataset.motion).toBe("reduced");
    // Revenir au défaut retire l'attribut (la feuille générée reprend la main).
    await userEvent.click(screen.getByRole("radio", { name: "Standard" }));
    expect(html.hasAttribute("data-density")).toBe(false);
  } finally {
    localStorage.clear();
    for (const a of ["data-look", "data-theme", "data-density", "data-motion"])
      html.removeAttribute(a);
  }
});

test("T14 : la marque du tenant, une fois chargée, est un choix du look et le défaut", async () => {
  mockMe();
  mockPreference("all");
  renderPage();
  const html = document.documentElement;
  try {
    const looks = await screen.findByRole("radiogroup", { name: "Look" });
    expect(within(looks).queryByRole("radio", { name: /Marque de l'organisation/ })).toBeNull();
    act(() => {
      loadTenantLook("https://core.test", "t1");
      document.head.querySelector("link[data-gs-tenant-look]")!.dispatchEvent(new Event("load"));
    });
    const tenant = within(looks).getByRole("radio", { name: /Marque de l'organisation/ });
    expect(tenant).toBeChecked();
    expect(looks.querySelector('[data-look="tenant-t1"]')).not.toBeNull();
    expect(html.dataset.look).toBe("tenant-t1");
    await userEvent.click(within(looks).getByRole("radio", { name: "Nordique" }));
    expect(html.dataset.look).toBe("nordique");
    await userEvent.click(tenant);
    expect(html.dataset.look).toBe("tenant-t1");
    expect(localStorage.getItem("gs-look")).toBeNull();
  } finally {
    act(() => loadTenantLook("https://core.test", null));
    localStorage.clear();
    for (const a of ["data-look", "data-theme", "data-density", "data-motion"])
      html.removeAttribute(a);
  }
});
