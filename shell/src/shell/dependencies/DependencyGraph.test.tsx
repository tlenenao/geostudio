// SPDX-License-Identifier: Apache-2.0
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { DependencyReport } from "../../api/types";
import { DependencyGraph, columnsOf } from "./DependencyGraph";

const REPORT: DependencyReport = {
  target: { type: "item", id: "m1", title: "Carte", resourceType: "map" },
  nodes: [
    {
      type: "collection",
      id: "c1",
      title: "Parcelles",
      resourceType: "collection",
      direction: "upstream",
    },
    { type: "item", id: "a1", title: "App", resourceType: "app", direction: "downstream" },
    { type: "item", id: "b1", title: "Vue", resourceType: "bookmark", direction: "downstream" },
    { type: "item", id: "h1", title: "Via masqué", resourceType: "app", direction: "downstream" },
  ],
  edges: [
    { from: { type: "item", id: "m1" }, to: { type: "collection", id: "c1" } },
    { from: { type: "item", id: "a1" }, to: { type: "item", id: "m1" } },
    { from: { type: "item", id: "b1" }, to: { type: "item", id: "a1" } },
  ],
  hiddenCount: 0,
  sharingChecked: true,
  renderedDependencies: [],
  truncated: false,
  issues: [],
};

describe("DependencyGraph (DEPS)", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("range les nœuds par profondeur signée, un nœud sans arête visible à ±1", () => {
    expect(columnsOf(REPORT)).toEqual([
      { depth: -1, keys: ["collection:c1"] },
      { depth: 0, keys: ["item:m1"] },
      { depth: 1, keys: ["item:a1", "item:h1"] },
      { depth: 2, keys: ["item:b1"] },
    ]);
  });

  it("se parcourt au Tab dans l'ordre des colonnes, décrit les voisins, ouvre au clavier", async () => {
    render(
      <MemoryRouter initialEntries={["/items/m1"]}>
        <Routes>
          <Route
            path="/items/m1"
            element={<DependencyGraph report={REPORT} flagged={new Set(["item:a1"])} />}
          />
          <Route path="/items/:id" element={<p>page item</p>} />
        </Routes>
      </MemoryRouter>,
    );
    const user = userEvent.setup();
    await user.tab();
    expect(screen.getByRole("button", { name: "Parcelles" })).toHaveFocus();
    await user.tab();
    const root = screen.getByRole("button", { name: "Carte" });
    expect(root).toHaveFocus();
    expect(root).toHaveAccessibleDescription("Utilise : Parcelles. Utilisé par : App.");
    await user.keyboard("{Enter}"); // un bouton épingle le surlignage de ses arêtes
    expect(root).toHaveAttribute("aria-pressed", "true");
    await user.tab();
    const app = screen.getByRole("link", { name: "App" });
    expect(app).toHaveFocus();
    expect(app).toHaveAccessibleDescription(/Incohérence signalée\./);
    await user.keyboard("{Enter}");
    expect(await screen.findByText("page item")).toBeInTheDocument();
  });

  it("dessine les arêtes en SVG décoratif", () => {
    const { container } = render(
      <MemoryRouter>
        <DependencyGraph report={REPORT} flagged={new Set()} />
      </MemoryRouter>,
    );
    expect(container.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
    expect(screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent)).toEqual([
      "Utilise (niveau 1)",
      "Cet élément",
      "Utilisé par (niveau 1)",
      "Utilisé par (niveau 2)",
    ]);
  });

  it("remesure les arêtes au redimensionnement et préfixe les ids par useId", () => {
    let notify: () => void = () => {};
    class FakeRO {
      constructor(cb: () => void) {
        notify = cb;
      }
      observe() {}
      disconnect() {}
    }
    vi.stubGlobal("ResizeObserver", FakeRO);
    let shift = 0;
    vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(
      () => new DOMRect(shift, 0, 10, 10),
    );
    const { container } = render(
      <MemoryRouter>
        <DependencyGraph report={REPORT} flagged={new Set()} />
      </MemoryRouter>,
    );
    const x1 = () => container.querySelector("line")?.getAttribute("x1");
    const before = x1();
    shift = 0; // origine et nœuds se déplacent ensemble : seul un écart relatif change x1
    vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(function (
      this: HTMLElement,
    ) {
      return new DOMRect(this.dataset.node ? 50 : 0, 0, 10, 10);
    });
    act(() => notify());
    expect(x1()).not.toBe(before);
    for (const el of container.querySelectorAll("[aria-describedby]")) {
      expect(el.getAttribute("aria-describedby")).toMatch(/^.+deps-desc-/);
      expect(el.getAttribute("aria-describedby")).not.toMatch(/^deps-desc-/);
    }
  });
});
