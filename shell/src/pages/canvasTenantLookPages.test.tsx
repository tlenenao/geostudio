// SPDX-License-Identifier: Apache-2.0
// Chaque page hors AppLayout réclame la marque de l'organisation quand l'app l'utilise.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, expect, test, vi } from "vitest";
import type { AppConfig, Item, ItemClient } from "../api/types";
import { ItemClientProvider } from "../api/ItemClientProvider";
import { READ_ONLY_PERMISSIONS } from "../auth/permissions";
import { enableMockAuth } from "../auth/useAuth";
import type { AppConfig as RuntimeConfig } from "../config";
import { ConfigProvider } from "../ConfigContext";
import { server } from "../test/msw/server";
import { AppRuntimePage } from "./AppRuntimePage";
import { PublicItemPage } from "./PublicItemPage";
import { SitePublicPage } from "./SitePublicPage";

vi.stubEnv("VITE_CORE_URL", "https://core.test");
vi.stubEnv("VITE_AUTH_MODE", "mock");
enableMockAuth();
const { EmbedPage } = await import("./EmbedPage");

const config: AppConfig = {
  kind: "app",
  look: "tenant",
  theme: {},
  dataSources: [],
  messages: [],
  layout: { type: "grid", breakpoints: {}, items: [] },
};
const item: Item = {
  pk: "8",
  resourceType: "app",
  title: "Mon app",
  abstract: "",
  owner: "alice",
  thumbnailUrl: null,
  date: "",
  configId: "cfg-1",
  isPublished: true,
  permissions: READ_ONLY_PERMISSIONS,
  license: "",
  language: "fr",
};
const client = {
  getItem: async () => item,
  getAppConfig: async () => config,
  getPublicItem: async () => item,
  getPublicAppConfig: async () => config,
  getItemBySlug: async () => item,
  getMe: async () => ({ tenantId: "acme", privileges: [], role: { slug: "reader", name: "" } }),
  getInstanceInfo: async () => ({}),
  listExtensions: async () => [],
} as unknown as ItemClient;

const requested = () =>
  [...document.querySelectorAll<HTMLLinkElement>("link[data-gs-canvas-tenant-look]")].map(
    (l) => l.dataset.gsCanvasTenantLook,
  );

function show(page: ReactNode) {
  render(
    <ConfigProvider config={{ coreUrl: "https://core.test" } as RuntimeConfig}>
      <QueryClientProvider
        client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
      >
        <ItemClientProvider client={client}>
          <MemoryRouter>{page}</MemoryRouter>
        </ItemClientProvider>
      </QueryClientProvider>
    </ConfigProvider>,
  );
}

beforeEach(() => {
  server.use(
    http.get("https://core.test/v1/share-links/tok", () =>
      HttpResponse.json({
        itemId: "8",
        tenantId: "zeta",
        title: "Mon app",
        resourceType: "app",
        expiresAt: "2099-01-01",
      }),
    ),
    http.get("https://core.test/v1/configs/by-item/8", () => HttpResponse.json({ config })),
  );
});

test.each<[string, ReactNode, string]>([
  ["item public", <PublicItemPage key="p" pk="8" />, "default"],
  ["site public", <SitePublicPage key="s" slug="x" />, "default"],
  ["app en exécution", <AppRuntimePage key="a" pk="8" />, "acme"],
  ["lien de partage", <EmbedPage key="e" token="tok" />, "zeta"],
])("%s : feuille du tenant demandée", async (_name, page, tenant) => {
  show(page);
  await waitFor(() => expect(requested()).toEqual([tenant]));
});
