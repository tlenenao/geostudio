// SPDX-License-Identifier: Apache-2.0
// Fichier séparé de MapEditorPage.test.tsx : MapView, une fois chargé, ne repasse plus par le repli.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import * as ToastPrimitive from "@radix-ui/react-toast";
import { createMemoryRouter, RouterProvider } from "react-router-dom";
import { expect, test, vi } from "vitest";
import { ItemClientProvider } from "../api/ItemClientProvider";
import type { ItemClient } from "../api/types";
import { OWNER_PERMISSIONS } from "../auth/permissions";
import { ToastProvider } from "../ui/kit/ToastProvider";
import { expectTokenizedClasses } from "../ui/kit/testUtils";
import { MapEditorPage } from "./MapEditorPage";

vi.mock("../map/MapView", () => new Promise(() => {})); // reste en chargement

test("SP-B12c : le repli de chargement de la carte n'a pas de couleur Tailwind codée en dur", async () => {
  // jsdom ne les implémente pas (piège n°10).
  const listeners = { addEventListener: () => {}, removeEventListener: () => {} };
  vi.stubGlobal("matchMedia", () => ({ matches: false, ...listeners }));
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  );
  const client: Partial<ItemClient> = {
    getItem: vi
      .fn()
      .mockResolvedValue({ pk: "77", title: "Carte", permissions: OWNER_PERMISSIONS }),
    getMapConfig: vi.fn().mockResolvedValue({
      basemap: { style: "https://demotiles.maplibre.org/style.json" },
      view: { center: [2.4, 46.6], zoom: 5 },
      layers: [],
    }),
    listLayerSources: vi.fn().mockResolvedValue([]),
  };
  const router = createMemoryRouter([{ path: "/", element: <MapEditorPage pk="77" /> }]);
  render(
    <ToastPrimitive.Provider>
      <QueryClientProvider client={new QueryClient()}>
        <ItemClientProvider client={client as ItemClient}>
          <ToastProvider>
            <RouterProvider router={router} />
          </ToastProvider>
        </ItemClientProvider>
      </QueryClientProvider>
      <ToastPrimitive.Viewport />
    </ToastPrimitive.Provider>,
  );
  const fallback = await screen.findByText("Carte…");
  expect(fallback).toBeVisible();
  expectTokenizedClasses(fallback.parentElement ?? fallback);
});
