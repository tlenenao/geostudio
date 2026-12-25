// SPDX-License-Identifier: Apache-2.0
// Q09 : branches du provider (clé propriétaire hors-ligne, stockage refusé) — jusqu'ici non testées.
import "fake-indexeddb/auto";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { closeDb } from "./db";
import { OutboxProvider, useOutbox, useOutboxEngine } from "./useOutbox";
import { renderHook } from "@testing-library/react";

type Me = { data?: { tenantId: string; id: string }; isError: boolean; fetchStatus: string };
let me: Me;
vi.mock("../api/domains/identity.hooks", () => ({ useMe: () => me }));
vi.mock("../api/ItemClientProvider", () => ({ useItemClient: () => ({}) }));

function Probe() {
  const api = useOutbox();
  return <span data-testid="owner">{api?.ownerKey ?? "none"}</span>;
}
const wrapper = ({ children }: { children: ReactNode }) => (
  <QueryClientProvider client={new QueryClient()}>{children}</QueryClientProvider>
);
const renderProvider = () =>
  render(
    <OutboxProvider>
      <Probe />
    </OutboxProvider>,
    { wrapper },
  );

beforeEach(() => {
  vi.spyOn(navigator, "onLine", "get").mockReturnValue(true);
  me = { isError: false, fetchStatus: "fetching" };
});
afterEach(async () => {
  cleanup();
  vi.restoreAllMocks();
  localStorage.clear();
  await closeDb();
});

test("utilisateur identifié : la clé tenant:id devient le propriétaire et est mémorisée", async () => {
  me = { data: { tenantId: "t1", id: "u1" }, isError: false, fetchStatus: "idle" };
  renderProvider();
  expect(screen.getByTestId("owner")).toHaveTextContent("t1:u1");
  await waitFor(() => expect(localStorage.getItem("gs-collect-owner")).toBe("t1:u1"));
});

test("en ligne, `me` en cours : aucun propriétaire (pas de repli sur le dernier connu)", () => {
  localStorage.setItem("gs-collect-owner", "t1:old");
  renderProvider();
  expect(screen.getByTestId("owner")).toHaveTextContent("none");
});

test.each([
  ["`me` en erreur", { isError: true, fetchStatus: "idle" }, true],
  ["`me` en pause", { isError: false, fetchStatus: "paused" }, true],
  ["navigateur hors-ligne", { isError: false, fetchStatus: "fetching" }, false],
])("%s : repli sur le dernier propriétaire connu", (_l, state, online) => {
  vi.spyOn(navigator, "onLine", "get").mockReturnValue(online);
  localStorage.setItem("gs-collect-owner", "t1:old");
  me = state;
  renderProvider();
  expect(screen.getByTestId("owner")).toHaveTextContent("t1:old");
});

test("stockage refusé : ni l'écriture ni la lecture du dernier propriétaire ne cassent le rendu", () => {
  vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
    throw new Error("denied");
  });
  vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
    throw new Error("denied");
  });
  me = { data: { tenantId: "t1", id: "u1" }, isError: false, fetchStatus: "idle" };
  const { unmount } = renderProvider();
  expect(screen.getByTestId("owner")).toHaveTextContent("t1:u1");
  unmount();
  me = { isError: true, fetchStatus: "idle" };
  renderProvider();
  expect(screen.getByTestId("owner")).toHaveTextContent("none");
});

test("useOutboxEngine sans propriétaire : pas d'API", () => {
  const { result } = renderHook(() => useOutboxEngine(null, null), { wrapper });
  expect(result.current).toBeNull();
});
