// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import type { ItemClient, PipelineOpsCatalog } from "../../api/types";
import { ItemClientProvider } from "../../api/ItemClientProvider";
import { PipelinePalette } from "./PipelinePalette";

beforeEach(() => localStorage.clear());

const CATALOG: PipelineOpsCatalog = {
  "reader.collection": {
    kind: "reader",
    essential: true,
    paramsSchema: { properties: {}, required: [], description: "Import data from a collection" },
  },
  "transform.filter": {
    kind: "transform",
    essential: true,
    paramsSchema: { properties: {}, required: [] },
  },
  "writer.email": {
    kind: "writer",
    paramsSchema: { properties: {}, required: [] },
    experimental: true,
  },
  "writer.collection": { kind: "writer", paramsSchema: { properties: {}, required: [] } },
};

function renderPalette(onAdd?: (op: string) => void, catalog: PipelineOpsCatalog = CATALOG) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const client: Partial<ItemClient> = { getPipelineOps: () => Promise.resolve(catalog) };
  render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client as ItemClient}>
        <PipelinePalette onAdd={onAdd} />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
}

test("groups ops into three sections by kind", async () => {
  renderPalette();
  await waitFor(() => expect(screen.getByText("reader.collection")).toBeInTheDocument());
  fireEvent.click(screen.getByRole("button", { name: /Toutes les opérations/ }));
  expect(screen.getByRole("heading", { name: "Sources" })).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Transforms" })).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Écritures" })).toBeInTheDocument();
});

test("badge Expérimental uniquement sur les op expérimentales du catalogue", async () => {
  renderPalette();
  await waitFor(() => expect(screen.getByText("reader.collection")).toBeInTheDocument());
  fireEvent.click(screen.getByRole("button", { name: /Toutes les opérations/ }));
  await waitFor(() => expect(screen.getByText("writer.email")).toBeInTheDocument());
  expect(screen.getAllByText("Expérimental")).toHaveLength(1);
  expect(screen.getByText("writer.email").textContent).toContain("Expérimental");
  expect(screen.getByText("reader.collection").textContent).not.toContain("Expérimental");
});

test("each entry is draggable and sets the op id on dragstart", async () => {
  renderPalette();
  await waitFor(() => expect(screen.getByText("reader.collection")).toBeInTheDocument());
  const entry = screen.getByText("reader.collection").closest("[draggable]") as HTMLElement;
  expect(entry).toHaveAttribute("draggable", "true");
  const dataTransfer = {
    setData: (type: string, value: string) => {
      (dataTransfer as any)[type] = value;
    },
    effectAllowed: "",
  };
  fireEvent.dragStart(entry, { dataTransfer });
  expect((dataTransfer as any)["application/x-geostudio-pipeline-op"]).toBe("reader.collection");
});

// REV-060 : le drag-and-drop ne doit plus être l'unique voie d'ajout d'une
// étape (piège d'accessibilité clavier). Un clic sur l'entrée doit appeler
// `onAdd` avec l'id de l'op, sans jamais empêcher le drag existant.
test("clicking an entry calls onAdd with the op id (keyboard-accessible fallback)", async () => {
  const onAdd = vi.fn();
  renderPalette(onAdd);
  await waitFor(() => expect(screen.getByText("reader.collection")).toBeInTheDocument());
  fireEvent.click(screen.getByRole("button", { name: /reader\.collection/ }));
  expect(onAdd).toHaveBeenCalledWith("reader.collection");
});

test("entries render as native buttons (focusable, no onAdd required)", async () => {
  renderPalette();
  await waitFor(() => expect(screen.getByText("reader.collection")).toBeInTheDocument());
  const button = screen.getByRole("button", { name: /reader\.collection/ });
  expect(() => fireEvent.click(button)).not.toThrow();
});

test("shows the operation's description as visible text, not only on hover", async () => {
  renderPalette();
  await waitFor(() => expect(screen.getByText("reader.collection")).toBeInTheDocument());
  expect(screen.getByText("Import data from a collection")).toBeInTheDocument();
});

test("op entries with a paramsSchema.description show it as visible text", async () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const catalogWithDescription: PipelineOpsCatalog = {
    ...CATALOG,
    "reader.connector.postgres": {
      kind: "reader",
      paramsSchema: {
        properties: {},
        required: [],
        description: "Fonctionne également contre un cluster Amazon Redshift.",
      },
    },
  };
  const client: Partial<ItemClient> = {
    getPipelineOps: () => Promise.resolve(catalogWithDescription),
  };
  render(
    <QueryClientProvider client={qc}>
      <ItemClientProvider client={client as ItemClient}>
        <PipelinePalette />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  await waitFor(() => expect(screen.getByText("reader.collection")).toBeInTheDocument());
  fireEvent.click(screen.getByRole("button", { name: /Toutes les opérations/ }));
  await waitFor(() => expect(screen.getByText("reader.connector.postgres")).toBeInTheDocument());
  expect(
    screen.getByText("Fonctionne également contre un cluster Amazon Redshift."),
  ).toBeInTheDocument();
});

test("typing in the search field filters the op list by id", async () => {
  const userEventInstance = await import("@testing-library/user-event").then((m) =>
    m.default.setup(),
  );
  renderPalette();
  await waitFor(() => expect(screen.getByText("reader.collection")).toBeInTheDocument());
  await userEventInstance.type(
    screen.getByRole("searchbox", { name: "Rechercher une opération" }),
    "filter",
  );
  expect(screen.getByText("transform.filter")).toBeInTheDocument();
  expect(screen.queryByText("reader.collection")).not.toBeInTheDocument();
});

test("completing a drag (dragstart then dragend) records the op as recently used", async () => {
  renderPalette();
  await waitFor(() => expect(screen.getByText("reader.collection")).toBeInTheDocument());
  expect(screen.queryByText("Récemment utilisés")).not.toBeInTheDocument();
  const entry = screen.getByText("reader.collection").closest("[draggable]") as HTMLElement;
  const dataTransfer = {
    setData: (type: string, value: string) => {
      (dataTransfer as any)[type] = value;
    },
    effectAllowed: "",
  };
  fireEvent.dragStart(entry, { dataTransfer });
  expect(screen.queryByText("Récemment utilisés")).not.toBeInTheDocument();
  fireEvent.dragEnd(entry, { dataTransfer });
  expect(screen.getByText("Récemment utilisés")).toBeInTheDocument();
  expect(screen.getAllByText("reader.collection")).toHaveLength(2);
});

test("using an op via the palette adds it to a Récemment utilisés section", async () => {
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <ItemClientProvider client={{ getPipelineOps: () => Promise.resolve(CATALOG) } as ItemClient}>
        <PipelinePalette onAdd={vi.fn()} />
      </ItemClientProvider>
    </QueryClientProvider>,
  );
  await waitFor(() => expect(screen.getByText("reader.collection")).toBeInTheDocument());
  expect(screen.queryByText("Récemment utilisés")).not.toBeInTheDocument();
  await fireEvent.click(screen.getAllByRole("button", { name: /reader\.collection/ })[0]);
  expect(screen.getByText("Récemment utilisés")).toBeInTheDocument();
  expect(screen.getAllByText("reader.collection")).toHaveLength(2);
});

test("P32.06 : un seul arrêt de tabulation, flèches pour parcourir", async () => {
  renderPalette();
  await waitFor(() => expect(screen.getByText("reader.collection")).toBeInTheDocument());
  fireEvent.click(screen.getByRole("button", { name: /Toutes les opérations/ }));
  const items = ["reader.collection", "transform.filter", "writer.collection"].map((n) =>
    screen.getByRole("button", { name: n }),
  );
  expect(items.map((b) => b.tabIndex)).toEqual([0, -1, -1]);
  items[0].focus();
  fireEvent.keyDown(items[0], { key: "ArrowDown" });
  expect(items[1]).toHaveFocus();
  expect(items.map((b) => b.tabIndex)).toEqual([-1, 0, -1]);
  fireEvent.keyDown(items[1], { key: "End" });
  expect(items[2]).toHaveFocus();
});

test("P32.05 : le nom est l'opération, la description la complète (aria-describedby)", async () => {
  renderPalette();
  await waitFor(() => expect(screen.getByText("reader.collection")).toBeInTheDocument());
  const b = screen.getByRole("button", { name: "reader.collection" });
  expect(b).toHaveAccessibleDescription("Import data from a collection");
  // WCAG 2.5.3 : pas d'aria-label qui masquerait un texte visible du bouton.
  expect(b).not.toHaveAttribute("aria-label");
  expect(b).not.toHaveTextContent("Import data from a collection");
});

test("P32.10 : une recherche sans résultat affiche un message explicite", async () => {
  renderPalette();
  await waitFor(() => expect(screen.getByText("reader.collection")).toBeInTheDocument());
  fireEvent.change(screen.getByRole("searchbox"), { target: { value: "zzzz" } });
  expect(screen.getByRole("status")).toHaveTextContent("Aucune opération");
});

test("par défaut : Essentiels seulement, bascule vers tout le catalogue", async () => {
  renderPalette();
  await waitFor(() => expect(screen.getByText("reader.collection")).toBeInTheDocument());
  expect(screen.getByRole("heading", { name: "Essentiels" })).toBeInTheDocument();
  expect(screen.queryByText("writer.collection")).not.toBeInTheDocument();
  const toggle = screen.getByRole("button", { name: /Toutes les opérations \(4\)/ });
  expect(toggle).toHaveAttribute("aria-expanded", "false");
  expect(toggle).toHaveClass("min-h-6"); // cible ≥ 24 px (WCAG 2.5.8)
  fireEvent.click(toggle);
  // un seul signal : libellé fixe, l'état passe par aria-expanded
  expect(toggle).toHaveAttribute("aria-expanded", "true");
  expect(toggle).toHaveTextContent(/Toutes les opérations \(4\)/);
  expect(screen.getByText("writer.collection")).toBeInTheDocument();
});

test("une recherche porte sur tout le catalogue, pas seulement les essentiels", async () => {
  renderPalette();
  await waitFor(() => expect(screen.getByText("reader.collection")).toBeInTheDocument());
  fireEvent.change(screen.getByRole("searchbox"), { target: { value: "writer.coll" } });
  expect(screen.getByText("writer.collection")).toBeInTheDocument();
});

test("sans aucune op essentielle (cœur ancien), tout le catalogue s'affiche", async () => {
  renderPalette(undefined, { "writer.collection": CATALOG["writer.collection"] });
  await waitFor(() => expect(screen.getByText("writer.collection")).toBeInTheDocument());
  expect(screen.queryByRole("heading", { name: "Essentiels" })).not.toBeInTheDocument();
});
