// SPDX-License-Identifier: Apache-2.0
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import type { WidgetItem } from "../api/types";
import { GridCanvas } from "./GridCanvas";
import { posFor } from "./grid";
import { expectTokenizedClasses } from "../ui/kit/testUtils";

const items: WidgetItem[] = [
  { id: "a", widget: "text", x: 0, y: 0, w: 4, h: 2, props: {} },
  { id: "b", widget: "image", x: 4, y: 0, w: 4, h: 2, props: {} },
];

function renderCanvas(over: Partial<React.ComponentProps<typeof GridCanvas>> = {}) {
  return render(
    <GridCanvas
      items={items}
      breakpoint="lg"
      editable
      selectedId={null}
      onSelect={over.onSelect ?? vi.fn()}
      onMoveItem={over.onMoveItem ?? vi.fn()}
      onRemoveItem={over.onRemoveItem ?? vi.fn()}
      renderItem={(item) => <div>widget-{item.id}</div>}
      {...over}
    />,
  );
}

test("renders each item via renderItem", () => {
  renderCanvas();
  expect(screen.getByText("widget-a")).toBeInTheDocument();
  expect(screen.getByText("widget-b")).toBeInTheDocument();
});

test("selecting an item calls onSelect with its id", async () => {
  const onSelect = vi.fn();
  renderCanvas({ onSelect });
  await userEvent.click(screen.getByRole("button", { name: "Sélectionner text" }));
  expect(onSelect).toHaveBeenCalledWith("a");
});

test("the move handle nudges the item by one cell", async () => {
  const onMoveItem = vi.fn();
  renderCanvas({ selectedId: "a", onMoveItem });
  await userEvent.click(screen.getByRole("button", { name: "Déplacer text à droite" }));
  expect(onMoveItem).toHaveBeenCalledWith("a", 1, 0);
});

test("the remove button removes the selected item", async () => {
  const onRemoveItem = vi.fn();
  const { container } = renderCanvas({ selectedId: "a", onRemoveItem });
  await userEvent.click(screen.getByRole("button", { name: "Supprimer text" }));
  expect(onRemoveItem).toHaveBeenCalledWith("a");
  // SP-B12c : pas de couleur Tailwind de palette codée en dur — un token
  // --gs-* à la place.
  expectTokenizedClasses(container);
});

test("positions items at the active breakpoint and exposes data hooks", () => {
  const bpItems: WidgetItem[] = [
    {
      id: "a",
      widget: "text",
      x: 0,
      y: 0,
      w: 4,
      h: 2,
      props: {},
      layouts: { sm: { x: 5, y: 1, w: 6, h: 2 } },
    },
  ];
  const { container } = render(
    <GridCanvas
      items={bpItems}
      breakpoint="sm"
      editable={false}
      selectedId={null}
      onSelect={vi.fn()}
      onMoveItem={vi.fn()}
      onRemoveItem={vi.fn()}
      renderItem={(item) => <div>widget-{item.id}</div>}
    />,
  );
  expect(container.querySelector("[data-breakpoint='sm']")).toBeInTheDocument();
  const wrapper = container.querySelector("[data-col]");
  expect(wrapper).toHaveAttribute("data-col", "5"); // sm override, not base 0
  expect(wrapper).toHaveAttribute("data-row", "1");
  // sanity: matches the pure helper
  expect(posFor(bpItems[0], "sm")).toEqual({ x: 5, y: 1, w: 6, h: 2 });
});

test("the canvas backdrop uses the surface theme token", () => {
  const { container } = renderCanvas();
  expect(container.firstChild).toHaveClass("bg-[var(--gs-color-surface)]");
});

test("the move handle nudges the item left, down and up by one cell", async () => {
  const onMoveItem = vi.fn();
  renderCanvas({ selectedId: "a", onMoveItem });
  await userEvent.click(screen.getByRole("button", { name: "Déplacer text à gauche" }));
  expect(onMoveItem).toHaveBeenCalledWith("a", -1, 0);
  await userEvent.click(screen.getByRole("button", { name: "Déplacer text en bas" }));
  expect(onMoveItem).toHaveBeenCalledWith("a", 0, 1);
  await userEvent.click(screen.getByRole("button", { name: "Déplacer text en haut" }));
  expect(onMoveItem).toHaveBeenCalledWith("a", 0, -1);
});

test("clicking the empty canvas backdrop deselects while editable", async () => {
  const onSelect = vi.fn();
  const { container } = renderCanvas({ selectedId: "a", onSelect });
  await userEvent.click(container.firstChild as Element);
  expect(onSelect).toHaveBeenCalledWith(null);
});

test("clicking the canvas backdrop is a no-op when not editable", async () => {
  const onSelect = vi.fn();
  const { container } = renderCanvas({ editable: false, selectedId: null, onSelect });
  await userEvent.click(container.firstChild as Element);
  expect(onSelect).not.toHaveBeenCalled();
});

test("les poignées de taille et de duplication appellent leurs callbacks (P10.10)", async () => {
  const onResizeItem = vi.fn();
  const onDuplicateItem = vi.fn();
  renderCanvas({ selectedId: "a", onResizeItem, onDuplicateItem });
  await userEvent.click(screen.getByRole("button", { name: "Élargir text" }));
  await userEvent.click(screen.getByRole("button", { name: "Rétrécir text" }));
  await userEvent.click(screen.getByRole("button", { name: "Agrandir en hauteur text" }));
  await userEvent.click(screen.getByRole("button", { name: "Réduire en hauteur text" }));
  await userEvent.click(screen.getByRole("button", { name: "Dupliquer text" }));
  expect(onResizeItem.mock.calls).toEqual([
    ["a", 1, 0],
    ["a", -1, 0],
    ["a", 0, 1],
    ["a", 0, -1],
  ]);
  expect(onDuplicateItem).toHaveBeenCalledWith("a");
});

test("sans callbacks de taille, aucune poignée de taille n'est rendue", () => {
  renderCanvas({ selectedId: "a" });
  expect(screen.queryByRole("button", { name: "Élargir text" })).not.toBeInTheDocument();
});

test("à sm, deux widgets 6/12 sans layouts.sm s'empilent pleine largeur (P10.16)", () => {
  const two: WidgetItem[] = [
    { id: "a", widget: "text", x: 0, y: 0, w: 6, h: 2, props: {} },
    { id: "b", widget: "text", x: 6, y: 0, w: 6, h: 2, props: {} },
  ];
  const { container } = renderCanvas({ items: two, breakpoint: "sm", editable: false });
  const cells = [...container.querySelectorAll<HTMLElement>("[data-col]")];
  expect(cells.map((c) => c.dataset.col)).toEqual(["0", "0"]);
  expect(cells.map((c) => c.dataset.row)).toEqual(["0", "2"]);
  expect(cells[0].style.gridColumn).toBe("1 / span 12");
});

test("REV-285 h : supprimer le 1er widget ne renumérote pas le suivant (nom accessible stable)", () => {
  const two: WidgetItem[] = [
    { id: "a", widget: "text", x: 0, y: 0, w: 4, h: 2, props: {}, ordinal: 1 },
    { id: "b", widget: "text", x: 0, y: 2, w: 4, h: 2, props: {}, ordinal: 2 },
  ];
  const { rerender } = renderCanvas({ items: two });
  expect(screen.getByRole("button", { name: "Sélectionner text 2" })).toBeInTheDocument();
  rerender(
    <GridCanvas
      items={[two[1]]}
      breakpoint="lg"
      editable
      selectedId={null}
      onSelect={vi.fn()}
      onMoveItem={vi.fn()}
      onRemoveItem={vi.fn()}
      renderItem={(item) => <div>widget-{item.id}</div>}
    />,
  );
  expect(screen.getByRole("button", { name: "Sélectionner text 2" })).toBeInTheDocument();
});

test("le contour de sélection suit l'accent du thème, pas une couleur de palette (G3)", () => {
  const { container } = renderCanvas({ selectedId: "a" });
  expect(container.querySelector('[data-col="0"]')).toHaveClass("outline-accent");
  expectTokenizedClasses(container as HTMLElement);
});
