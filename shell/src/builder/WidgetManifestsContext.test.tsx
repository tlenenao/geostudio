// SPDX-License-Identifier: Apache-2.0
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { expect, test } from "vitest";
import { ItemClientProvider } from "../api/ItemClientProvider";
import type { ItemClient } from "../api/types";
import { WidgetManifestsProvider, useWidgetManifest } from "./WidgetManifestsContext";

function Probe() {
  const m = useWidgetManifest("chart");
  return <div>{m ? `manifest:${m.id}` : "none"}</div>;
}

function mount(client: Partial<ItemClient>) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client as ItemClient}>
        <WidgetManifestsProvider>
          <Probe />
        </WidgetManifestsProvider>
      </ItemClientProvider>
    </QueryClientProvider>,
  );
}

test("provides the manifests loaded through ItemClient", async () => {
  mount({
    getWidgetManifests: () =>
      Promise.resolve({ chart: { id: "chart" } } as unknown as Awaited<
        ReturnType<NonNullable<ItemClient["getWidgetManifests"]>>
      >),
  });
  expect(await screen.findByText("manifest:chart")).toBeInTheDocument();
});

test("no manifest when the client does not implement the method", () => {
  mount({});
  expect(screen.getByText("none")).toBeInTheDocument();
});

test("no manifest outside a provider (WidgetHost rendered alone)", () => {
  render(<Probe />);
  expect(screen.getByText("none")).toBeInTheDocument();
});
