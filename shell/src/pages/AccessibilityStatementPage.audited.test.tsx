// SPDX-License-Identifier: Apache-2.0
// REV-466 : une fois l'audit manuel consigné, la page doit pouvoir le restituer tel quel.
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { expect, test, vi } from "vitest";

vi.mock("./accessibility/declaration", async (orig) => {
  const real = await orig<typeof import("./accessibility/declaration")>();
  return {
    ...real,
    DECLARATION: {
      ...real.DECLARATION,
      auditDate: "2027-01-15",
      auditor: "Cabinet Exemple",
      conformityRate: 72.5,
      nonConformities: ["Critère 7.1 : la carte n'est pas restituée au clavier"],
      environment: ["Automated", "NVDA 2024.4 + Firefox 128 (Windows 11)"],
    },
  };
});

const { AccessibilityStatementPage } = await import("./AccessibilityStatementPage");

test("REV-466 : un audit consigné affiche taux, auditeur et environnements réels", () => {
  render(
    <MemoryRouter>
      <AccessibilityStatementPage />
    </MemoryRouter>,
  );
  expect(screen.getByText(/partiellement conforme/)).toBeInTheDocument();
  expect(screen.getByText(/72\.5/)).toHaveTextContent(/Cabinet Exemple/);
  expect(screen.getByText("NVDA 2024.4 + Firefox 128 (Windows 11)")).toBeInTheDocument();
  expect(screen.getByText(/Critère 7\.1/)).toBeInTheDocument();
});
