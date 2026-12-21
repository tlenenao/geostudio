// SPDX-License-Identifier: Apache-2.0
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { expect, test } from "vitest";
import { CatalogTabs } from "./CatalogTabs";

test("trois onglets, l'actif porte aria-current", () => {
  render(
    <MemoryRouter>
      <CatalogTabs active="views" />
    </MemoryRouter>,
  );
  const links = screen.getAllByRole("link");
  expect(links.map((l) => l.getAttribute("href"))).toEqual(["/", "/?tab=views", "/?tab=reports"]);
  expect(screen.getByRole("link", { name: "Vues" })).toHaveAttribute("aria-current", "page");
  expect(screen.getByRole("link", { name: "Tout" })).not.toHaveAttribute("aria-current");
});
