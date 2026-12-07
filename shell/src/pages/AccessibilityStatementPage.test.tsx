// SPDX-License-Identifier: Apache-2.0
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { expect, test } from "vitest";
import { AccessibilityStatementPage } from "./AccessibilityStatementPage";

test("UX-18 : la déclaration expose les rubriques RGAA et l'état de conformité", () => {
  render(
    <MemoryRouter>
      <AccessibilityStatementPage />
    </MemoryRouter>,
  );
  expect(screen.getByRole("main")).toBeInTheDocument();
  expect(
    screen.getByRole("heading", { level: 1, name: "Déclaration d'accessibilité" }),
  ).toBeInTheDocument();
  for (const h of [
    "État de conformité",
    "Résultats des tests",
    "Contenus non accessibles",
    "Établissement de cette déclaration",
    "Retour d'information et contact",
    "Voies de recours",
  ])
    expect(screen.getByRole("heading", { level: 2, name: h })).toBeInTheDocument();
  expect(screen.getByText(/non conforme/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /Défenseur des droits/ })).toHaveAttribute(
    "href",
    "https://formulaire.defenseurdesdroits.fr/",
  );
  // Aucun taux affiché tant qu'aucun audit n'est consigné.
  expect(screen.queryByText(/% des critères/)).not.toBeInTheDocument();
});
