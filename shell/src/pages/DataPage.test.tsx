// SPDX-License-Identifier: Apache-2.0
import { vi } from "vitest";

vi.mock("../shell/ItemActions", () => ({ ItemActions: () => <span>actions</span> }));
vi.mock("../shell/NewItemButton", () => ({ NewItemButton: () => <button>Nouveau</button> }));
vi.mock("maplibre-gl", async () => {
  const { MockMap } = await import("../test/MockMaplibreMap");
  return { Map: MockMap, setWorkerUrl: () => {} };
});
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, expect, test } from "vitest";
import { createItemClient } from "../api/itemClient";
import { ItemClientProvider } from "../api/ItemClientProvider";
import { server } from "../test/msw/server";
import { DataPage } from "./DataPage";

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

function renderAt(path: string, privileges: string[], etlEnabled = true) {
  server.use(
    http.get("https://core.test/v1/me", () =>
      HttpResponse.json({ username: "u", privileges, roleId: "r", isAdmin: false }),
    ),
    http.get("https://core.test/v1/instance", () => HttpResponse.json({ etlEnabled })),
    http.get("https://core.test/v1/items", () => HttpResponse.json({ items: [], total: 0 })),
  );
  const client = createItemClient({ coreUrl: "https://core.test", getToken: () => "t" });
  render(
    <MemoryRouter initialEntries={[path]}>
      <QueryClientProvider
        client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
      >
        <ItemClientProvider client={client}>
          <DataPage />
        </ItemClientProvider>
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

test("titre propre, onglets et actions selon les privilèges", async () => {
  renderAt("/data", ["data.view", "data.manage", "automation.manage", "analytics.sql_lab.access"]);
  expect(await screen.findByRole("heading", { level: 1, name: "Données" })).toBeInTheDocument();
  expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
  expect(screen.getByRole("link", { name: "Jeux de données" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  expect(screen.getByRole("link", { name: "Pipelines" })).toHaveAttribute(
    "href",
    "/data?tab=pipelines",
  );
  expect(await screen.findByRole("link", { name: "SQL Lab" })).toHaveAttribute(
    "href",
    "/analytics/sql",
  );
  expect(await screen.findByRole("link", { name: "Nouveau pipeline" })).toHaveAttribute(
    "href",
    "/pipelines/new",
  );
});

test("sans SQL Lab ni automatisation, les actions correspondantes sont absentes", async () => {
  renderAt("/data?tab=alerts", ["data.view"]);
  expect(await screen.findByRole("heading", { level: 1, name: "Données" })).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "SQL Lab" })).toBeNull();
  expect(screen.queryByRole("link", { name: "Nouveau pipeline" })).toBeNull();
});

test("ETL éteint : pas d'action Nouveau pipeline, indisponibilité visible sur l'onglet pipelines", async () => {
  renderAt("/data?tab=pipelines", ["data.view", "automation.manage"], false);
  expect(await screen.findByText(/pipelines sont indisponibles/i)).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "Nouveau pipeline" })).toBeNull();
});
