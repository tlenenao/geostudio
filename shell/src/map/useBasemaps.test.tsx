// SPDX-License-Identifier: Apache-2.0
import { renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it } from "vitest";
import { ItemClientProvider } from "../api/ItemClientProvider";
import { useExternalBasemapsEnabled } from "./useBasemaps";

function run(getInstanceInfo?: () => Promise<{ externalBasemapsEnabled?: boolean }>) {
  const wrapper = ({ children }: { children: ReactNode }) => (
    <ItemClientProvider client={{ getInstanceInfo } as never}>{children}</ItemClientProvider>
  );
  return renderHook(() => useExternalBasemapsEnabled(), { wrapper });
}

// REV-566 : aucun fond tiers (donc aucune requête sortante) avant la réponse de /instance.
describe("useExternalBasemapsEnabled", () => {
  it("faux tant que /instance n'a pas répondu, puis vrai si autorisé", async () => {
    let resolve!: (v: { externalBasemapsEnabled?: boolean }) => void;
    const { result } = run(() => new Promise((r) => (resolve = r)));
    expect(result.current).toBe(false);
    resolve({ externalBasemapsEnabled: true });
    await waitFor(() => expect(result.current).toBe(true));
  });

  it("reste faux en mode souverain et si /instance échoue", async () => {
    const sov = run(() => Promise.resolve({ externalBasemapsEnabled: false }));
    const ko = run(() => Promise.reject(new Error("boom")));
    await new Promise((r) => setTimeout(r, 20));
    expect(sov.result.current).toBe(false);
    expect(ko.result.current).toBe(false);
  });

  it("champ absent : autorisé (comportement historique)", async () => {
    const { result } = run(() => Promise.resolve({}));
    await waitFor(() => expect(result.current).toBe(true));
  });

  it("client sans getInstanceInfo : autorisé (rien à attendre)", () => {
    expect(run().result.current).toBe(true);
  });
});
