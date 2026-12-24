// SPDX-License-Identifier: Apache-2.0
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { expect, test, vi } from "vitest";
import { ItemClientProvider } from "../ItemClientProvider";
import { useApplyDependencyFixes } from "./dependencies.hooks";

test("DEPS : appliquer un correctif invalide la config de chaque kind consommateur", async () => {
  const qc = new QueryClient();
  const spy = vi.spyOn(qc, "invalidateQueries");
  const client = { applyDependencyFixes: vi.fn().mockResolvedValue({ applied: [], skipped: [] }) };
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client as never}>{children}</ItemClientProvider>
    </QueryClientProvider>
  );
  const { result } = renderHook(() => useApplyDependencyFixes("a1"), { wrapper });
  result.current.mutate(["f1"]);
  await waitFor(() => expect(client.applyDependencyFixes).toHaveBeenCalled());
  await waitFor(() => {
    const keys = spy.mock.calls.map((c) => (c[0] as { queryKey: string[] }).queryKey[0]);
    for (const k of [
      "app",
      "map",
      "pipeline",
      "dataset",
      "dependencies",
      // REV-504 : listes, vue d'impact et vérifications de publication encore montées
      "items",
      "impact",
      "publish-check",
      "publish-check-maps",
    ])
      expect(keys).toContain(k);
  });
});
