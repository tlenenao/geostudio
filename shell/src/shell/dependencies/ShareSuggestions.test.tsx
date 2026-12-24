// SPDX-License-Identifier: Apache-2.0
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { expect, it, vi } from "vitest";
import { ItemClientProvider } from "../../api/ItemClientProvider";
import type { DependencyIssue, DependencyReport } from "../../api/types";
import { ShareSuggestions } from "./ShareSuggestions";

const GRANT: DependencyIssue = {
  id: "missing_access:item:m1:group:g1",
  code: "missing_access",
  consumer: { type: "item", id: "a1" },
  dependency: { type: "item", id: "m1", title: "Carte", resourceType: "map" },
  ref: null,
  audience: { type: "group", id: "g1", name: "Terrain" },
  ownerName: "alice",
  fix: { id: "grant:item:m1:group:g1", kind: "grant", broader: false, allowed: true, reason: null },
};
const TENANT: DependencyIssue = {
  ...GRANT,
  id: "missing_access:collection:c1:tenant",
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
const PUBLISH: DependencyIssue = {
  ...GRANT,
  id: "missing_access:item:m1:anonymous",
  audience: { type: "anonymous" },
  fix: {
    id: "grant:item:m1:anonymous",
    kind: "grant",
    broader: false,
    allowed: true,
    reason: null,
  },
};
const REMOVE: DependencyIssue = {
  ...GRANT,
  id: "unavailable_reference:a1:x",
  code: "unavailable_reference",
  dependency: null,
  ref: "x",
  audience: null,
  fix: {
    id: "unref:item:a1:x",
    kind: "remove_reference",
    broader: false,
    allowed: true,
    reason: null,
  },
};
const rep = (issues: DependencyIssue[]): DependencyReport => ({
  target: { type: "item", id: "a1", title: "App", resourceType: "app" },
  nodes: [],
  edges: [],
  hiddenCount: 0,
  sharingChecked: true,
  renderedDependencies: [],
  truncated: false,
  issues,
});

function renderIt(client: object, onDone = vi.fn(), queryClient = new QueryClient()) {
  render(
    <MemoryRouter>
      <QueryClientProvider client={queryClient}>
        <ItemClientProvider client={client as never}>
          <ShareSuggestions itemId="a1" onDone={onDone} />
        </ItemClientProvider>
      </QueryClientProvider>
    </MemoryRouter>,
  );
  return onDone;
}

it("ne propose que les partages (jamais un retrait de référence), cochés par défaut", async () => {
  const client = {
    getDependencies: vi.fn().mockResolvedValue(rep([GRANT, REMOVE])),
    applyDependencyFixes: vi
      .fn()
      .mockResolvedValue({ applied: ["grant:item:m1:group:g1"], skipped: [] }),
  };
  const onDone = renderIt(client);
  const box = await screen.findByRole("checkbox", {
    name: "Partager « Carte » en lecture avec le groupe « Terrain »",
  });
  expect(box).toBeChecked();
  expect(screen.queryByText(/Retirer la référence/)).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "Appliquer (1)" }));
  expect(client.applyDependencyFixes).toHaveBeenCalledWith("a1", ["grant:item:m1:group:g1"]);
  expect(onDone).toHaveBeenCalled();
});

it("n'élargit jamais l'audience par défaut : tenant, anonyme et broader proposés décochés", async () => {
  const client = {
    getDependencies: vi.fn().mockResolvedValue(rep([GRANT, TENANT, PUBLISH])),
    applyDependencyFixes: vi.fn().mockResolvedValue({ applied: [], skipped: [] }),
  };
  renderIt(client);
  expect(
    await screen.findByRole("checkbox", { name: /Partager « Carte » en lecture avec le groupe/ }),
  ).toBeChecked();
  const tenant = screen.getByRole("checkbox", { name: /Rendre « Parcelles » visible de tous/ });
  expect(tenant).not.toBeChecked();
  expect(screen.getByRole("checkbox", { name: /Publier « Carte »/ })).not.toBeChecked();
  await userEvent.click(tenant); // élargissement délibéré, case par case
  await userEvent.click(screen.getByRole("button", { name: "Appliquer (2)" }));
  expect(client.applyDependencyFixes).toHaveBeenCalledWith("a1", [
    "grant:item:m1:group:g1",
    "grant:collection:c1:tenant",
  ]);
});

it("ferme directement s'il n'y a rien à proposer", async () => {
  const onDone = renderIt({ getDependencies: vi.fn().mockResolvedValue(rep([REMOVE])) });
  await vi.waitFor(() => expect(onDone).toHaveBeenCalled());
});

it("Ignorer ferme sans rien appliquer", async () => {
  const client = {
    getDependencies: vi.fn().mockResolvedValue(rep([GRANT])),
    applyDependencyFixes: vi.fn(),
  };
  const onDone = renderIt(client);
  await userEvent.click(await screen.findByRole("button", { name: "Ignorer" }));
  expect(client.applyDependencyFixes).not.toHaveBeenCalled();
  expect(onDone).toHaveBeenCalled();
});

it("attend le refetch : un rapport en cache (audience d'avant l'enregistrement) ne ferme pas", async () => {
  const queryClient = new QueryClient();
  queryClient.setQueryData(["dependencies", "a1"], rep([]));
  const client = {
    getDependencies: vi.fn().mockResolvedValue(rep([GRANT])),
    applyDependencyFixes: vi.fn(),
  };
  const onDone = renderIt(client, vi.fn(), queryClient);
  expect(await screen.findByRole("checkbox", { name: /Partager « Carte »/ })).toBeChecked();
  expect(onDone).not.toHaveBeenCalled();
});

it("annonce les correctifs ignorés au lieu de fermer en silence", async () => {
  const client = {
    getDependencies: vi.fn().mockResolvedValue(rep([GRANT])),
    applyDependencyFixes: vi
      .fn()
      .mockResolvedValue({ applied: [], skipped: ["grant:item:m1:group:g1"] }),
  };
  const onDone = renderIt(client);
  await userEvent.click(await screen.findByRole("button", { name: "Appliquer (1)" }));
  expect(await screen.findByRole("status")).toHaveTextContent(/1 ignoré/);
  // REV-506 : le résultat est affiché, un second clic ne doit pas réappliquer.
  expect(screen.getByRole("button", { name: /Appliquer/ })).toBeDisabled();
  expect(onDone).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole("button", { name: "Fermer" }));
  expect(onDone).toHaveBeenCalled();
});

it("signale les dépendances non partageables par l'utilisateur", async () => {
  const LOCKED: DependencyIssue = {
    ...GRANT,
    id: "missing_access:item:m2:group:g1",
    fix: { ...GRANT.fix!, id: "grant:item:m2:group:g1", allowed: false, reason: "share_required" },
  };
  renderIt({ getDependencies: vi.fn().mockResolvedValue(rep([GRANT, LOCKED])) });
  expect(await screen.findByText(/n'est pas partageable par vous/)).toBeVisible();
});

it("racine publique et publiée : une seule case par correctif, publication annoncée comme telle", async () => {
  // Revue finale DEPS I2 : l'issue `tenant` porte le correctif `:anonymous` (publication).
  const tenant = {
    ...PUBLISH,
    id: "missing_access:item:m1:tenant",
    audience: { type: "tenant" as const },
  };
  const client = {
    getDependencies: vi.fn().mockResolvedValue(rep([tenant, PUBLISH])),
    applyDependencyFixes: vi.fn(),
  };
  renderIt(client);
  expect(await screen.findAllByRole("checkbox")).toHaveLength(1);
  expect(screen.getByText("Publier « Carte » (visiteurs anonymes)")).toBeInTheDocument();
  expect(screen.queryByText(/visible de tous les utilisateurs/)).toBeNull();
});

it("prend le focus à son apparition (le formulaire et son bouton Enregistrer disparaissent)", async () => {
  // Revue finale DEPS m4.
  const client = {
    getDependencies: vi.fn().mockResolvedValue(rep([GRANT])),
    applyDependencyFixes: vi.fn(),
  };
  renderIt(client);
  const heading = await screen.findByRole("heading", {
    name: "Pour que ces personnes voient tout",
  });
  expect(heading).toHaveFocus();
});
