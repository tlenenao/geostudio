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
import { AdminInfrastructurePage } from "./AdminInfrastructurePage";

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

beforeEach(() => stubMatchMedia(false));
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

function Harness() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const client = createItemClient({ coreUrl: "https://core.test", getToken: () => "t" });
  return (
    <MemoryRouter>
      <QueryClientProvider client={queryClient}>
        <ItemClientProvider client={client}>
          <AdminInfrastructurePage />
        </ItemClientProvider>
      </QueryClientProvider>
    </MemoryRouter>
  );
}

const okProbe = { ok: true };
const statusBody = (minioConsolePublished: boolean) => ({
  checkedAt: "2026-10-02T10:00:00Z",
  minioConsolePublished,
  postgres: okProbe,
  s3: okProbe,
  cdc: { ok: true, slotActive: true },
  jobs: { ok: true, queues: [], stalled: 0 },
});
const minioPublished = (published: boolean) =>
  http.get("https://core.test/v1/instance/status", () => HttpResponse.json(statusBody(published)));

test("affiche les deux boutons protégés et le lien MinIO quand la capacité est active", async () => {
  server.use(
    http.get("https://core.test/v1/instance", () =>
      HttpResponse.json({ adminToolsEnabled: true, rasterEnabled: true }),
    ),
    minioPublished(true),
  );
  render(<Harness />);
  await screen.findByRole("button", { name: "Titiler" });
  await screen.findByRole("link", { name: /MinIO/ });
  expect(screen.getByRole("button", { name: "Titiler" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Grafana" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Martin" })).not.toBeInTheDocument(); // GEO-23
  const minioLink = screen.getByRole("link", { name: /MinIO/ });
  expect(minioLink).toHaveAttribute("href", expect.stringContaining(":9001"));
});

test("masque Titiler (et garde Grafana) quand le profil raster est absent", async () => {
  server.use(
    http.get("https://core.test/v1/instance", () =>
      HttpResponse.json({ adminToolsEnabled: true, rasterEnabled: false }),
    ),
  );
  render(<Harness />);
  await screen.findByRole("button", { name: "Grafana" });
  expect(screen.queryByRole("button", { name: "Titiler" })).not.toBeInTheDocument();
});

test("masque les deux boutons protégés quand la capacité est désactivée, garde le lien MinIO", async () => {
  server.use(
    http.get("https://core.test/v1/instance", () =>
      HttpResponse.json({ adminToolsEnabled: false }),
    ),
    minioPublished(true),
  );
  render(<Harness />);
  await screen.findByRole("link", { name: /MinIO/ });
  expect(screen.queryByRole("button", { name: "Titiler" })).not.toBeInTheDocument();
});

test("affiche l'utilisation avec les plafonds configurés", async () => {
  server.use(
    http.get("https://core.test/v1/instance", () =>
      HttpResponse.json({ adminToolsEnabled: false }),
    ),
    http.get("https://core.test/v1/admin/usage", () =>
      HttpResponse.json({
        itemCount: 12,
        collectionCount: 3,
        userCount: 5,
        storageBytes: 2_000_000,
        maxItems: 100,
        maxCollections: null,
        maxStorageBytes: null,
        maxUsers: 10,
        maxActiveRuns: 4,
      }),
    ),
  );
  render(<Harness />);
  expect(await screen.findByText("Éléments : 12 / 100")).toBeInTheDocument();
  expect(screen.getByText(/Collections : 3/)).toBeInTheDocument();
  expect(screen.getByText(/pas de limite configurée/)).toBeInTheDocument();
  expect(screen.getByText("Utilisateurs : 5 / 10")).toBeInTheDocument();
  expect(screen.getByText(/simultanées : 4/)).toBeInTheDocument();
});

test("affiche les limites de débit par appelant et par tenant (Z06)", async () => {
  server.use(
    http.get("https://core.test/v1/instance", () =>
      HttpResponse.json({ adminToolsEnabled: false }),
    ),
    http.get("https://core.test/v1/admin/usage", () =>
      HttpResponse.json({
        itemCount: 0,
        collectionCount: 0,
        userCount: 1,
        storageBytes: 0,
        maxItems: null,
        maxCollections: null,
        maxStorageBytes: null,
        maxUsers: null,
        maxActiveRuns: null,
        rateLimits: {
          windowSeconds: 60,
          backend: "memory",
          tenantMultiplier: 4,
          groups: [
            { group: "sql", perCaller: 10, perTenant: 40 },
            { group: "tiles", perCaller: 3000, perTenant: 12000 },
          ],
        },
      }),
    ),
  );
  render(<Harness />);
  const table = await screen.findByRole("table", { name: /Limites de débit/ });
  const sqlRow = within(table).getByRole("row", { name: /sql/ });
  expect(within(sqlRow).getByText("10")).toBeInTheDocument();
  expect(within(sqlRow).getByText("40")).toBeInTheDocument();
  expect(screen.getByText(/4 × le budget par appelant/)).toBeInTheDocument();
});

test("plafond par tenant désactivé : la colonne l'indique (Z06)", async () => {
  server.use(
    http.get("https://core.test/v1/instance", () =>
      HttpResponse.json({ adminToolsEnabled: false }),
    ),
    http.get("https://core.test/v1/admin/usage", () =>
      HttpResponse.json({
        itemCount: 0,
        collectionCount: 0,
        userCount: 1,
        storageBytes: 0,
        maxItems: null,
        maxCollections: null,
        maxStorageBytes: null,
        maxUsers: null,
        maxActiveRuns: null,
        rateLimits: {
          windowSeconds: 60,
          backend: "postgres",
          tenantMultiplier: 0,
          groups: [{ group: "sql", perCaller: 10, perTenant: null }],
        },
      }),
    ),
  );
  render(<Harness />);
  const table = await screen.findByRole("table", { name: /Limites de débit/ });
  expect(within(table).getByRole("row", { name: /sql/ })).toHaveTextContent("—");
  expect(screen.getByText(/Plafond par tenant désactivé/)).toBeInTheDocument();
});

test("cliquer sur Titiler POSTe le jeton de lancement dans un nouvel onglet, hors URL (REV-442)", async () => {
  const openSpy = vi.spyOn(window, "open").mockImplementation(() => null);
  const submitted: { action: string; target: string; rel: string; method: string; body: string }[] =
    [];
  const submitSpy = vi.spyOn(HTMLFormElement.prototype, "submit").mockImplementation(function (
    this: HTMLFormElement,
  ) {
    submitted.push({
      action: this.action,
      target: this.target,
      rel: this.rel,
      method: this.method,
      body: new URLSearchParams([...new FormData(this)].map(([k, v]) => [k, String(v)])).toString(),
    });
  });
  server.use(
    http.get("https://core.test/v1/instance", () =>
      HttpResponse.json({ adminToolsEnabled: true, rasterEnabled: true }),
    ),
    http.post("https://core.test/v1/admin-tools/launch/titiler", () =>
      HttpResponse.json({ url: "https://core.test/v1/admin-tools/session/titiler", token: "abc" }),
    ),
  );
  render(<Harness />);
  const button = await screen.findByRole("button", { name: "Titiler" });
  await userEvent.click(button);
  await waitFor(() =>
    expect(submitted).toEqual([
      {
        action: "https://core.test/v1/admin-tools/session/titiler",
        target: "_blank",
        rel: "noopener",
        method: "post",
        body: "token=abc",
      },
    ]),
  );
  expect(openSpy).not.toHaveBeenCalled();
  expect(document.querySelector("form[target=_blank]")).toBeNull();
  submitSpy.mockRestore();
});

test("masque le lien MinIO quand le port n'est pas publié", async () => {
  server.use(
    http.get("https://core.test/v1/instance", () =>
      HttpResponse.json({ adminToolsEnabled: true, rasterEnabled: true }),
    ),
    minioPublished(false),
  );
  render(<Harness />);
  await screen.findByRole("button", { name: "Titiler" });
  await screen.findByText(/PostgreSQL/);
  expect(screen.queryByRole("link", { name: /MinIO/ })).not.toBeInTheDocument();
});

test("le lien MinIO annonce l'ouverture dans un nouvel onglet", async () => {
  server.use(
    http.get("https://core.test/v1/instance", () =>
      HttpResponse.json({ adminToolsEnabled: false }),
    ),
    minioPublished(true),
  );
  render(<Harness />);
  expect(await screen.findByRole("link", { name: /nouvel onglet/ })).toBeInTheDocument();
});

test("affiche l'état de l'instance (santé, file de jobs)", async () => {
  server.use(
    http.get("https://core.test/v1/instance", () => HttpResponse.json({})),
    http.get("https://core.test/v1/instance/status", () =>
      HttpResponse.json({
        checkedAt: "2026-10-02T10:00:00Z",
        minioConsolePublished: false,
        postgres: { ok: true },
        s3: { ok: false, error: "EndpointConnectionError" },
        cdc: { ok: true, slotActive: true },
        jobs: {
          ok: true,
          queues: [{ queue: "default", status: "todo", count: 4 }],
          stalled: 1,
        },
      }),
    ),
  );
  render(<Harness />);
  expect(await screen.findByText(/PostgreSQL : opérationnel/)).toBeInTheDocument();
  expect(screen.getByText(/S3 : en échec/)).toBeInTheDocument();
  expect(
    screen.getByText(/File de jobs : en échec \(4 en attente ou en cours, 1 bloqué/),
  ).toBeInTheDocument();
});

test("affiche « non configuré » quand le slot CDC est absent (REV-274c)", async () => {
  server.use(
    http.get("https://core.test/v1/instance", () =>
      HttpResponse.json({ adminToolsEnabled: true, rasterEnabled: true }),
    ),
    http.get("https://core.test/v1/instance/status", () =>
      HttpResponse.json({ ...statusBody(false), cdc: { ok: true, configured: false } }),
    ),
  );
  render(<Harness />);
  expect(await screen.findByText("CDC : non configuré")).toBeInTheDocument();
});
