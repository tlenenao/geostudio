// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { expect, test, vi } from "vitest";
import { ItemClientProvider } from "../ItemClientProvider";
import type { ItemClient } from "../types";
import { useItems } from "./items.hooks";

test("SHELL-04 : changer de page/filtre garde la liste précédente pendant le chargement", async () => {
  const page1 = { items: [{ pk: "a" }], total: 1 };
  const listItems = vi
    .fn()
    .mockResolvedValueOnce(page1)
    .mockImplementationOnce(() => new Promise(() => {}));
  const client = { listItems } as unknown as ItemClient;
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client}>{children}</ItemClientProvider>
    </QueryClientProvider>
  );
  const { result, rerender } = renderHook(({ q }) => useItems({ q }), {
    wrapper,
    initialProps: { q: "" },
  });
  await waitFor(() => expect(result.current.data).toEqual(page1));
  rerender({ q: "parc" });
  await waitFor(() => expect(listItems).toHaveBeenCalledTimes(2));
  expect(result.current.data).toEqual(page1);
  expect(result.current.isPlaceholderData).toBe(true);
  expect(result.current.isLoading).toBe(false);
});
