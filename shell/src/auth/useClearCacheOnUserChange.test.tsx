// SPDX-License-Identifier: Apache-2.0
import { QueryClient } from "@tanstack/react-query";
import { renderHook } from "@testing-library/react";
import { expect, test } from "vitest";
import { useClearCacheOnUserChange } from "./useClearCacheOnUserChange";

test("le cache est vidé au changement de compte et à la déconnexion, pas au montage", () => {
  const qc = new QueryClient();
  qc.setQueryData(["datasource", "a"], [1]);
  const { rerender } = renderHook(({ u }) => useClearCacheOnUserChange(qc, u), {
    initialProps: { u: "alice" as string | null },
  });
  expect(qc.getQueryData(["datasource", "a"])).toEqual([1]);
  rerender({ u: "alice" });
  expect(qc.getQueryData(["datasource", "a"])).toEqual([1]);
  rerender({ u: "bob" });
  expect(qc.getQueryData(["datasource", "a"])).toBeUndefined();
  qc.setQueryData(["datasource", "a"], [2]);
  rerender({ u: null });
  expect(qc.getQueryData(["datasource", "a"])).toBeUndefined();
});

test("null -> alice (connexion) laisse le cache intact", () => {
  const qc = new QueryClient();
  qc.setQueryData(["item", "x"], [1]);
  const { rerender } = renderHook(({ u }) => useClearCacheOnUserChange(qc, u), {
    initialProps: { u: null as string | null },
  });
  rerender({ u: "alice" });
  expect(qc.getQueryData(["item", "x"])).toEqual([1]);
});
