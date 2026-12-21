// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import type { ItemClient } from "../api/types";
import { ItemClientProvider } from "../api/ItemClientProvider";
import { ReferentielLoader } from "./ReferentielLoader";

function renderLoader(client: Partial<ItemClient>, onLoaded = vi.fn()) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client as ItemClient}>
        <ReferentielLoader onLoaded={onLoaded} />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
}

const external = (v: boolean) =>
  vi
    .fn()
    .mockResolvedValue({ externalBasemapsEnabled: v }) as unknown as ItemClient["getInstanceInfo"];

test("UX-16 : charge les communes d'un département", async () => {
  const result = { collectionId: "c1", itemId: "m1", itemResourceType: "map" };
  const loadFrenchCommunes = vi.fn().mockResolvedValue(result);
  const onLoaded = vi.fn();
  renderLoader({ loadFrenchCommunes, getInstanceInfo: external(true) }, onLoaded);
  await userEvent.type(await screen.findByLabelText("Code du département"), "69");
  await userEvent.click(screen.getByRole("button", { name: "Charger les communes" }));
  expect(loadFrenchCommunes).toHaveBeenCalledWith("69");
  expect(await screen.findByRole("status")).toHaveTextContent("Communes chargées");
  expect(onLoaded).toHaveBeenCalledWith(result);
});

test("masqué quand le client ne sait pas charger de référentiel", () => {
  const { container } = renderLoader({ getInstanceInfo: external(true) });
  expect(container).toBeEmptyDOMElement();
});

test("P2 : masqué en mode souverain (fonds externes coupés)", async () => {
  const getInstanceInfo = external(false);
  const { container } = renderLoader({ loadFrenchCommunes: vi.fn(), getInstanceInfo });
  await vi.waitFor(() => expect(getInstanceInfo).toHaveBeenCalled());
  expect(container).toBeEmptyDOMElement();
});

test("P2 : masqué tant que l'instance n'a pas répondu", () => {
  const getInstanceInfo = vi.fn().mockReturnValue(new Promise(() => {}));
  const { container } = renderLoader({
    loadFrenchCommunes: vi.fn(),
    getInstanceInfo: getInstanceInfo as unknown as ItemClient["getInstanceInfo"],
  });
  expect(container).toBeEmptyDOMElement();
});
