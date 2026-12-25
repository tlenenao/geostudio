// SPDX-License-Identifier: Apache-2.0
import { act, render, waitFor } from "@testing-library/react";
import { expect, test } from "vitest";
import type { AppConfig, ItemClient } from "../api/types";
import { ItemClientProvider } from "../api/ItemClientProvider";
import { loadCanvasTenantLook } from "../lib/theme";
import { LiveDomDocument } from "./LiveDomDocument";

test("la marque de l'organisation arrivée après le rendu DOM s'applique à la toile", async () => {
  const items = [{ id: "a", widget: "text", x: 0, y: 0, w: 4, h: 2, props: { text: "Bonjour" } }];
  const config = {
    kind: "app",
    look: "tenant",
    theme: {},
    messages: [],
    dataSources: [],
    layout: { type: "grid", breakpoints: {}, items },
  } as unknown as AppConfig;
  const { container } = render(
    <ItemClientProvider client={{} as ItemClient}>
      <LiveDomDocument config={config} fallback="repli" />
    </ItemClientProvider>,
  );
  const canvas = () => container.querySelector('[data-renderer="dom"]');
  await waitFor(() => expect(canvas()).toHaveAttribute("data-look", "bento"));
  const unload = loadCanvasTenantLook("https://core.test", "default", () => {});
  act(() => {
    document.querySelector("link[data-gs-canvas-tenant-look]")!.dispatchEvent(new Event("load"));
  });
  expect(canvas()).toHaveAttribute("data-look", "tenant-default");
  expect(canvas()?.textContent).toContain("Bonjour");
  act(unload);
});
