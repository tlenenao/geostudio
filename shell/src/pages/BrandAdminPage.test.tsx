// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { http, HttpResponse } from "msw";
import { server } from "../test/msw/server";
import { createItemClient } from "../api/itemClient";
import { ItemClientProvider } from "../api/ItemClientProvider";
import { ConfigProvider } from "../ConfigContext";
import * as theme from "../lib/theme";
import { BrandAdminPage } from "./BrandAdminPage";

const BRAND = {
  accent: {
    100: "#dde5fb",
    300: "#7aa2f7",
    400: "#5b8af5",
    600: "#1d4ed8",
    700: "#1e3fae",
    900: "#172554",
  },
  neutral: null,
  radius: "sharp",
  shadow: "standard",
  density: "standard",
  motion: "standard",
  fontUi: "plex-sans",
  fontDisplay: "archivo",
};
const PAIR_422 = {
  type: "about:blank",
  title: "Unprocessable Content",
  status: 422,
  code: "validation_failed",
  detail: "validation failed",
  errors: [
    {
      field: "",
      code: "value_error",
      message:
        "Value error, contraste WCAG AA insuffisant : light : --gs-accent sur --gs-surface = " +
        "1.72:1 (< 4.5)",
    },
  ],
};

let loadSpy: ReturnType<typeof vi.spyOn>;
beforeEach(() => {
  // Radix (Checkbox, Dialog) : API absentes de jsdom, stubs locaux au fichier.
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  );
  vi.stubGlobal(
    "matchMedia",
    vi.fn().mockReturnValue({
      matches: false,
      addEventListener: () => {},
      removeEventListener: () => {},
    }),
  );
  loadSpy = vi.spyOn(theme, "loadTenantLook").mockImplementation(() => {});
  server.use(
    http.get("https://core.test/v1/me", () =>
      HttpResponse.json({
        id: "u1",
        username: "me",
        firstName: "Moi",
        lastName: "Même",
        email: null,
        tenantId: "t1",
        tenantSlug: "demo",
        role: { id: "r", name: "A", slug: "admin" },
        privileges: ["tenant.brand.manage"],
        version: "0.1.0",
      }),
    ),
  );
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

function renderPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const client = createItemClient({ coreUrl: "https://core.test", getToken: () => "t" });
  return render(
    <ConfigProvider
      config={{
        coreUrl: "https://core.test",
        oidcAuthority: "",
        oidcClientId: "",
        oidcRedirectUri: "",
        authMode: "mock",
      }}
    >
      <QueryClientProvider client={queryClient}>
        <ItemClientProvider client={client}>
          <MemoryRouter initialEntries={["/admin/brand"]}>
            <BrandAdminPage />
          </MemoryRouter>
        </ItemClientProvider>
      </QueryClientProvider>
    </ConfigProvider>,
  );
}

const accentField = () => screen.getByRole("textbox", { name: "Accent (ambiance claire)" });

test("sans marque : valeurs par défaut, aperçu CSSOM en direct sur les deux ambiances", async () => {
  server.use(
    http.get("https://core.test/v1/tenant/brand", () =>
      HttpResponse.json({ status: 404, code: "brand_not_found" }, { status: 404 }),
    ),
  );
  renderPage();
  expect(await screen.findByRole("heading", { name: "Marque de l'organisation" })).toBeVisible();
  expect(accentField()).toHaveValue("#0b6e77");
  expect(screen.queryByRole("button", { name: "Supprimer la marque" })).toBeNull();
  const light = screen.getByTestId("brand-preview-light");
  const dark = screen.getByTestId("brand-preview-dark");
  expect(light.style.getPropertyValue("--gs-accent")).toBe("#0b6e77");
  expect(dark.style.getPropertyValue("--gs-accent")).toBe("#4fb3bc");
  await userEvent.clear(accentField());
  await userEvent.type(accentField(), "#1d4ed8");
  await waitFor(() => expect(light.style.getPropertyValue("--gs-accent")).toBe("#1d4ed8"));
  expect(document.documentElement.style.getPropertyValue("--gs-accent")).toBe("");
});

test("refus 422 : les paires fautives sont affichées ; succès : feuille du tenant rechargée", async () => {
  const puts: unknown[] = [];
  let refuse = true;
  server.use(
    http.get("https://core.test/v1/tenant/brand", () =>
      HttpResponse.json({ status: 404, code: "brand_not_found" }, { status: 404 }),
    ),
    http.put("https://core.test/v1/tenant/brand", async ({ request }) => {
      const body = await request.json();
      puts.push(body);
      return refuse ? HttpResponse.json(PAIR_422, { status: 422 }) : HttpResponse.json(body);
    }),
  );
  renderPage();
  await userEvent.click(await screen.findByRole("button", { name: "Enregistrer la marque" }));
  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("Clair : --gs-accent sur --gs-surface = 1.72:1 (minimum 4.5:1)");
  expect(loadSpy).not.toHaveBeenCalledWith("https://core.test", "t1", true);

  refuse = false;
  await userEvent.selectOptions(screen.getByLabelText("Rayons"), "rounded");
  await userEvent.click(screen.getByRole("button", { name: "Enregistrer la marque" }));
  expect(await screen.findByText(/Marque enregistrée/)).toBeVisible();
  expect(puts.at(-1)).toMatchObject({ radius: "rounded", neutral: null });
  expect(loadSpy).toHaveBeenCalledWith("https://core.test", "t1", true);
  expect(screen.queryByText(/Contraste insuffisant/)).toBeNull();
});

test("accent rouge : averti dans chaque ambiance, l'enregistrement reste possible", async () => {
  const red = { ...BRAND.accent, 400: "#ff8a80", 600: "#c62828" };
  server.use(
    http.get("https://core.test/v1/tenant/brand", () =>
      HttpResponse.json({ ...BRAND, accent: red }),
    ),
  );
  renderPage();
  expect(await screen.findByText(/actions destructrices \(Clair, Sombre\)/)).toBeVisible();
  expect(screen.getByRole("button", { name: "Enregistrer la marque" })).toBeEnabled();
});

test("neutres personnalisés : 20 nuances, envoyées avec la marque", async () => {
  let put: Record<string, unknown> | null = null;
  server.use(
    http.get("https://core.test/v1/tenant/brand", () => HttpResponse.json(BRAND)),
    http.put("https://core.test/v1/tenant/brand", async ({ request }) => {
      put = (await request.json()) as Record<string, unknown>;
      return HttpResponse.json(put);
    }),
  );
  renderPage();
  await userEvent.click(await screen.findByRole("checkbox", { name: /Personnaliser les neutres/ }));
  const group = screen.getByRole("group", { name: "Palette neutre" });
  expect(within(group).getAllByRole("textbox")).toHaveLength(20);
  await userEvent.click(screen.getByRole("button", { name: "Enregistrer la marque" }));
  await waitFor(() => expect(put).not.toBeNull());
  expect(Object.keys(put!.neutral as object)).toHaveLength(20);
});

test("suppression confirmée : DELETE puis retour au look par défaut", async () => {
  let deleted = false;
  server.use(
    http.get("https://core.test/v1/tenant/brand", () =>
      deleted
        ? HttpResponse.json({ status: 404, code: "brand_not_found" }, { status: 404 })
        : HttpResponse.json(BRAND),
    ),
    http.delete("https://core.test/v1/tenant/brand", () => {
      deleted = true;
      return new HttpResponse(null, { status: 204 });
    }),
  );
  renderPage();
  await userEvent.click(await screen.findByRole("button", { name: "Supprimer la marque" }));
  const dialog = await screen.findByRole("alertdialog");
  await userEvent.click(within(dialog).getByRole("button", { name: "Supprimer la marque" }));
  await waitFor(() => expect(deleted).toBe(true));
  expect(loadSpy).toHaveBeenCalledWith("https://core.test", "t1", true);
  await waitFor(() =>
    expect(screen.queryByRole("button", { name: "Supprimer la marque" })).toBeNull(),
  );
});
