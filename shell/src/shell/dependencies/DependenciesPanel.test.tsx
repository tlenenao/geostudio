// SPDX-License-Identifier: Apache-2.0
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { ItemClientProvider } from "../../api/ItemClientProvider";
import type { DependencyIssue, DependencyReport } from "../../api/types";
import { DependenciesPanel } from "./DependenciesPanel";

const MAP_ISSUE: DependencyIssue = {
  id: "missing_access:item:m1:group:g1",
  code: "missing_access",
  consumer: { type: "item", id: "a1" },
  dependency: { type: "item", id: "m1", title: "Carte", resourceType: "map" },
  ref: null,
  audience: { type: "group", id: "g1", name: "Terrain" },
  ownerName: "alice",
  fix: { id: "grant:item:m1:group:g1", kind: "grant", broader: false, allowed: true, reason: null },
};
const COL_ISSUE: DependencyIssue = {
  ...MAP_ISSUE,
  id: "missing_access:collection:c1:tenant",
  consumer: { type: "item", id: "m1" },
  dependency: { type: "collection", id: "c1", title: "Parcelles", resourceType: "collection" },
  audience: { type: "tenant" },
  fix: {
    id: "grant:collection:c1:tenant",
    kind: "grant",
    broader: true,
    allowed: true,
    reason: null,
  },
};

function report(
  issues: DependencyIssue[],
  sharingChecked = true,
  truncated = false,
): DependencyReport {
  return {
    target: { type: "item", id: "a1", title: "App", resourceType: "app" },
    nodes: [
      { type: "item", id: "m1", title: "Carte", resourceType: "map", direction: "upstream" },
      { type: "item", id: "b1", title: "Vue", resourceType: "bookmark", direction: "downstream" },
    ],
    edges: [],
    hiddenCount: 2,
    sharingChecked,
    renderedDependencies: [{ type: "item", id: "m1" }],
    truncated,
    issues,
  };
}

function renderPanel(client: object) {
  return render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient()}>
        <ItemClientProvider client={client as never}>
          <DependenciesPanel itemId="a1" />
        </ItemClientProvider>
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

describe("DependenciesPanel (DEPS)", () => {
  it("liste les incohérences, confirme chaque changement puis applique", async () => {
    const client = {
      getDependencies: vi
        .fn()
        .mockResolvedValueOnce(report([MAP_ISSUE, COL_ISSUE]))
        .mockResolvedValue(report([])),
      applyDependencyFixes: vi.fn().mockResolvedValue({ applied: ["a", "b"], skipped: [] }),
    };
    renderPanel(client);
    expect(
      await screen.findByText("« Carte » n'est pas visible pour le groupe « Terrain »."),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", {
        name: "Corriger : Partager « Carte » en lecture avec le groupe « Terrain »",
      }),
    ).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Tout corriger (2)" }));
    const dialog = screen.getByRole("alertdialog");
    expect(
      within(dialog).getByText("Partager « Carte » en lecture avec le groupe « Terrain »"),
    ).toBeInTheDocument();
    expect(
      within(dialog).getByText(/une collection publique est aussi visible/),
    ).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("button", { name: "Appliquer" }));
    expect(client.applyDependencyFixes).toHaveBeenCalledWith("a1", [
      "grant:item:m1:group:g1",
      "grant:collection:c1:tenant",
    ]);
    expect(await screen.findByRole("status")).toHaveTextContent("2 correctifs appliqués.");
    expect(await screen.findByText("Aucune incohérence de dépendances.")).toBeInTheDocument();
  });

  it("racine publique et publiée : un correctif partagé = une ligne, libellé d'après le correctif", async () => {
    // Revue finale DEPS I2 : le cœur donne à l'issue `tenant` le correctif `:anonymous`.
    const publish = {
      id: "grant:collection:c1:anonymous",
      kind: "grant" as const,
      broader: false,
      allowed: true,
      reason: null,
    };
    const tenant = { ...COL_ISSUE, fix: publish };
    const anonymous = {
      ...COL_ISSUE,
      id: "missing_access:collection:c1:anonymous",
      audience: { type: "anonymous" as const },
      fix: publish,
    };
    const client = {
      getDependencies: vi.fn().mockResolvedValue(report([MAP_ISSUE, tenant, anonymous])),
      applyDependencyFixes: vi.fn().mockResolvedValue({ applied: [], skipped: [] }),
    };
    renderPanel(client);
    await userEvent.click(await screen.findByRole("button", { name: "Tout corriger (2)" }));
    const dialog = screen.getByRole("alertdialog");
    expect(within(dialog).getAllByRole("listitem")).toHaveLength(2);
    expect(
      within(dialog).getByText("Rendre « Parcelles » publique (visiteurs anonymes compris)"),
    ).toBeInTheDocument();
    expect(within(dialog).queryByText(/visible de tous les utilisateurs/)).toBeNull();
    await userEvent.click(within(dialog).getByRole("button", { name: "Appliquer" }));
    expect(client.applyDependencyFixes).toHaveBeenCalledWith("a1", [
      "grant:item:m1:group:g1",
      "grant:collection:c1:anonymous",
    ]);
  });

  it("montre la raison d'un correctif refusé et un lien vers le consommateur sans correctif", async () => {
    const refused = {
      ...MAP_ISSUE,
      fix: { ...MAP_ISSUE.fix!, allowed: false, reason: "share_required" as const },
    };
    const broken: DependencyIssue = {
      id: "unavailable_reference:b1:x",
      code: "unavailable_reference",
      consumer: { type: "item", id: "b1" },
      dependency: null,
      ref: "x",
      audience: null,
      ownerName: null,
      fix: null,
    };
    renderPanel({ getDependencies: vi.fn().mockResolvedValue(report([refused, broken])) });
    expect(
      await screen.findByText("Demandez à alice : vous ne pouvez pas partager cet élément."),
    ).toBeInTheDocument();
    expect(
      screen.getByText("« Vue » référence un élément introuvable ou non partagé avec vous (x)."),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /^Ouvrir/ })).toHaveAttribute("href", "/items/b1");
    expect(screen.queryByRole("button", { name: /Corriger/ })).toBeNull();
  });

  it("liste amont/aval, compte les masqués et signale l'audience non vérifiée", async () => {
    renderPanel({ getDependencies: vi.fn().mockResolvedValue(report([], false, true)) });
    const uses = await screen.findByRole("list", { name: "Utilise" });
    expect(within(uses).getByRole("link", { name: "Carte" })).toHaveAttribute("href", "/items/m1");
    expect(
      within(screen.getByRole("list", { name: "Utilisé par" })).getByText("Vue"),
    ).toBeInTheDocument();
    expect(screen.getByText(/2 éléments masqués/)).toBeInTheDocument();
    expect(screen.getByText(/n'est vérifié que pour les personnes/)).toBeInTheDocument();
    expect(screen.getByText(/Analyse limitée à 5 niveaux/)).toBeInTheDocument();
  });

  it("bascule en vue graphe", async () => {
    renderPanel({ getDependencies: vi.fn().mockResolvedValue(report([])) });
    await userEvent.click(await screen.findByRole("radio", { name: "Graphe" }));
    expect(await screen.findByRole("heading", { name: "Cet élément" })).toBeInTheDocument();
    expect(screen.queryByRole("list", { name: "Utilise" })).toBeNull();
  });
});
