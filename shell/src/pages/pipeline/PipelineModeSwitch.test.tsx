// SPDX-License-Identifier: Apache-2.0
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { expect, test } from "vitest";
import { PipelineModeSwitch } from "./PipelineModeSwitch";

test("lie les deux modes d'un pipeline existant", () => {
  render(
    <MemoryRouter>
      <PipelineModeSwitch pk="p1" mode="graph" visualAvailable />
    </MemoryRouter>,
  );
  expect(screen.getByRole("link", { name: "Mode visuel" })).toHaveAttribute(
    "href",
    "/pipelines/p1/visual",
  );
  expect(screen.getByRole("link", { name: "Graphe" })).toHaveAttribute("aria-current", "page");
});

test("le mode visuel est verrouillé et expliqué quand le pipeline dépasse le wizard", () => {
  render(
    <MemoryRouter>
      <PipelineModeSwitch pk="p1" mode="graph" visualAvailable={false} />
    </MemoryRouter>,
  );
  expect(screen.queryByRole("link", { name: "Mode visuel" })).toBeNull();
  expect(screen.getByText(/trop complexe pour le mode visuel/)).toBeInTheDocument();
});

test("pipeline neuf : liens vers /pipelines/new et /pipelines/new/visual", () => {
  render(
    <MemoryRouter>
      <PipelineModeSwitch mode="visual" visualAvailable />
    </MemoryRouter>,
  );
  expect(screen.getByRole("link", { name: "Graphe" })).toHaveAttribute("href", "/pipelines/new");
  expect(screen.getByRole("link", { name: "Mode visuel" })).toHaveAttribute(
    "href",
    "/pipelines/new/visual",
  );
});
