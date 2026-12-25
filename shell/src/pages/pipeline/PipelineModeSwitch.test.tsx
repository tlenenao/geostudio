// SPDX-License-Identifier: Apache-2.0
import { render, screen } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { PipelineModeSwitch } from "./PipelineModeSwitch";

let privileges: string[] | undefined;
vi.mock("../../api/domains/identity.hooks", () => ({
  useMe: () => ({ data: privileges && { privileges } }),
}));
beforeEach(() => {
  privileges = ["automation.manage", "data.manage"];
});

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

test("changer de mode garde le titre saisi du brouillon", async () => {
  const Title = () => <output>{(useLocation().state as { title?: string } | null)?.title}</output>;
  render(
    <MemoryRouter initialEntries={[{ pathname: "/pipelines/new", state: { title: "Mes parcs" } }]}>
      <PipelineModeSwitch mode="graph" visualAvailable />
      <Title />
    </MemoryRouter>,
  );
  await userEvent.click(screen.getByRole("link", { name: "Mode visuel" }));
  expect(screen.getByRole("status")).toHaveTextContent("Mes parcs");
});

test("sans droit d'écrire des données, le mode visuel d'un brouillon n'est pas proposé", () => {
  privileges = ["automation.manage"];
  render(
    <MemoryRouter>
      <PipelineModeSwitch mode="graph" visualAvailable />
    </MemoryRouter>,
  );
  expect(screen.queryByText("Mode visuel")).toBeNull();
  expect(screen.queryByText(/trop complexe/)).toBeNull();
});
