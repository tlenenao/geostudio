// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, renderHook, screen } from "@testing-library/react";
import { vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { createItemClient } from "./api/itemClient";
import { ItemClientProvider } from "./api/ItemClientProvider";
import type { AuthState } from "./auth/useAuth";

const authState: AuthState = {
  isLoading: false,
  isAuthenticated: true,
  username: "alice",
  error: null,
  getAccessToken: () => "t",
  signIn: vi.fn(),
  signOut: vi.fn(),
};
vi.mock("./auth/useAuth", () => ({ useAuth: () => authState }));
vi.mock("./shell/NewItemButton", () => ({
  NewItemButton: () => <button>Nouveau</button>,
}));
vi.mock("./shell/ImportFileButton", () => ({
  ImportFileButton: () => <button>Importer un fichier</button>,
}));
// SP-B7 (étape 6) : mock minimal de "./config" — App.tsx appelle
// loadConfig() à l'évaluation du module (avant tout rendu), qui lève sans
// VITE_CORE_URL défini dans cet environnement de test. Aucun autre module
// importé ici n'appelle loadConfig() (seul App.tsx le fait, cf. grep) ; les
// autres consommateurs de "./config" (ConfigContext, AuthProvider,
// EmbedPage) n'importent que le type AppConfig, effacé à l'exécution.
vi.mock("./config", () => ({
  loadRuntimeConfig: () => ({
    coreUrl: "http://core.test",
    oidcAuthority: "",
    oidcClientId: "",
    oidcRedirectUri: "",
    authMode: "mock" as const,
  }),
}));
const { AppLayout } = await import("./shell/AppLayout");
const { queryClient, useStableItemClient } = await import("./App");

// jsdom n'implémente pas window.matchMedia (cf. shell/src/shell/AppLayout.test.tsx) ;
// AppLayout appelle useNarrowViewport (Task 8) sans mock ici. Stub local au
// fichier (CLAUDE.md, piège n°10), jamais dans shell/src/test/setup.ts.
vi.stubGlobal(
  "matchMedia",
  vi.fn().mockReturnValue({
    matches: false,
    addEventListener: () => {},
    removeEventListener: () => {},
  }),
);

test("shell layout shows the GeoStudio brand", () => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const client = createItemClient({ coreUrl: "https://core.test", getToken: () => "t" });
  render(
    <QueryClientProvider client={queryClient}>
      <ItemClientProvider client={client}>
        <MemoryRouter>
          <AppLayout>
            <div>x</div>
          </AppLayout>
        </MemoryRouter>
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  expect(screen.getByText("GeoStudio")).toBeInTheDocument();
});

test("le QueryClient de App.tsx borne le retry par défaut à 1 (2 appels au total)", async () => {
  const queryFn = vi.fn().mockRejectedValue(new Error("boom"));
  await queryClient.fetchQuery({ queryKey: ["sp-b7-retry-cap-probe"], queryFn }).catch(() => {});
  expect(queryFn).toHaveBeenCalledTimes(2);
});

test("le client survit au renouvellement du jeton, lit le jeton courant, et change avec l'utilisateur", async () => {
  const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async () => Response.json({}));
  const auth = (username: string, token: string): AuthState => ({
    ...authState,
    username,
    getAccessToken: () => token,
  });
  const { result, rerender } = renderHook((a: AuthState) => useStableItemClient(a), {
    initialProps: auth("alice", "t1"),
  });
  const first = result.current;
  rerender(auth("alice", "t2"));
  expect(result.current).toBe(first);
  await result.current.getMe();
  const init = fetchMock.mock.calls[0][1];
  expect(new Headers(init?.headers).get("Authorization")).toBe("Bearer t2");
  rerender(auth("bob", "t3"));
  expect(result.current).not.toBe(first);
  fetchMock.mockRestore();
});
