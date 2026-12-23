// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { vi } from "vitest";
import type { ReactNode } from "react";
import { server } from "../test/msw/server";
import { createItemClient } from "../api/itemClient";
import { ItemClientProvider } from "../api/ItemClientProvider";
import type { Item } from "../api/types";
import { ShareForm } from "./ShareForm";
import { OWNER_PERMISSIONS } from "../auth/permissions";

const item: Item = {
  pk: "7",
  resourceType: "app",
  title: "Mon app",
  abstract: "",
  owner: "alice",
  thumbnailUrl: null,
  date: "",
  configId: null,
  isPublished: false,
  permissions: OWNER_PERMISSIONS,
  license: "",
  language: "fr",
};

const depsUrl = "https://core.test/v1/items/:pk/dependencies";
const depsReport = (issues: unknown[] = []) => ({
  target: { type: "item", id: "7", title: "Mon app", resourceType: "app" },
  nodes: [],
  edges: [],
  hiddenCount: 0,
  sharingChecked: true,
  renderedDependencies: [],
  truncated: false,
  issues,
});
// Rien à proposer après l'enregistrement : ShareSuggestions appelle onDone aussitôt.
beforeEach(() => {
  server.use(http.get(depsUrl, () => HttpResponse.json(depsReport())));
});

function Harness({ children }: { children: ReactNode }) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  const client = createItemClient({
    coreUrl: "https://core.test",
    getToken: () => "t",
  });
  return (
    <QueryClientProvider client={queryClient}>
      <ItemClientProvider client={client}>{children}</ItemClientProvider>
    </QueryClientProvider>
  );
}

test("saves the sharing payload for a checked group", async () => {
  let body: any = null;
  server.use(
    http.put("https://core.test/v1/items/:pk/sharing", async ({ request }) => {
      body = await request.json();
      return new HttpResponse(null, { status: 204 });
    }),
  );
  const onDone = vi.fn();
  render(
    <Harness>
      <ShareForm item={item} onDone={onDone} />
    </Harness>,
  );
  await userEvent.click(await screen.findByRole("checkbox", { name: "Groupe Équipe B" }));
  await userEvent.click(screen.getByRole("button", { name: /enregistrer/i }));
  await waitFor(() => expect(onDone).toHaveBeenCalled());
  expect(body).toEqual({
    public: true,
    groups: expect.arrayContaining([
      { groupId: "10", role: "editor" },
      { groupId: "11", role: "viewer" },
    ]),
  });
});

test("shows an alert and does not call onDone when saving fails", async () => {
  server.use(
    http.put(
      "https://core.test/v1/items/:pk/sharing",
      () => new HttpResponse(null, { status: 500 }),
    ),
  );
  const onDone = vi.fn();
  render(
    <Harness>
      <ShareForm item={item} onDone={onDone} />
    </Harness>,
  );
  await userEvent.click(await screen.findByRole("button", { name: /enregistrer/i }));
  expect(await screen.findByText(/échec du partage/i)).toBeInTheDocument();
  expect(onDone).not.toHaveBeenCalled();
});

test("crée un nouveau groupe depuis le formulaire de partage", async () => {
  let created = false;
  server.use(
    http.post("https://core.test/v1/groups", async ({ request }) => {
      const body = (await request.json()) as { name: string };
      expect(body.name).toBe("Nouveau");
      created = true;
      return HttpResponse.json({ id: "g2", name: "Nouveau" }, { status: 201 });
    }),
    // Réponse dynamique : reflète la création côté serveur pour que le
    // refetch déclenché par onSuccess (invalidateQueries) voie le nouveau
    // groupe — même patron que toute mutation suivie d'un refetch dans ce
    // dépôt (ex. useCreateCollection).
    http.get("https://core.test/v1/groups", () =>
      HttpResponse.json(
        created
          ? [
              { id: "10", name: "Équipe A" },
              { id: "11", name: "Équipe B" },
              { id: "g2", name: "Nouveau" },
            ]
          : [
              { id: "10", name: "Équipe A" },
              { id: "11", name: "Équipe B" },
            ],
      ),
    ),
  );
  const onDone = vi.fn();
  render(
    <Harness>
      <ShareForm item={item} onDone={onDone} />
    </Harness>,
  );
  await screen.findByRole("checkbox", { name: "Groupe Équipe B" });
  await userEvent.type(screen.getByLabelText("Nom du nouveau groupe"), "Nouveau");
  await userEvent.click(screen.getByRole("button", { name: "Créer le groupe" }));
  await waitFor(() =>
    expect(screen.getByRole("checkbox", { name: "Groupe Nouveau" })).toBeInTheDocument(),
  );
});

test("ajoute un membre trouvé dans l'annuaire à un groupe géré", async () => {
  let added: unknown = null;
  server.use(
    http.get("https://core.test/v1/groups", () =>
      HttpResponse.json([{ id: "10", name: "Équipe A", canManage: true }]),
    ),
    http.get("https://core.test/v1/groups/10/members", () => HttpResponse.json([])),
    http.get("https://core.test/v1/users/directory", ({ request }) => {
      expect(new URL(request.url).searchParams.get("q")).toBe("bo");
      return HttpResponse.json([{ id: "u2", username: "bob", email: "bob@x.fr" }]);
    }),
    http.post("https://core.test/v1/groups/10/members", async ({ request }) => {
      added = await request.json();
      return new HttpResponse(null, { status: 204 });
    }),
  );
  render(
    <Harness>
      <ShareForm item={item} onDone={vi.fn()} />
    </Harness>,
  );
  await screen.findByRole("checkbox", { name: "Groupe Équipe A" });
  await userEvent.type(screen.getByLabelText("Rechercher un membre (Équipe A)"), "bo");
  await userEvent.click(await screen.findByRole("button", { name: /bob/ }));
  await waitFor(() => expect(added).toEqual({ userId: "u2" }));
});

test("un groupe non géré n'expose ni membres ni suppression", async () => {
  server.use(
    http.get("https://core.test/v1/groups", () =>
      HttpResponse.json([{ id: "10", name: "Équipe A", canManage: false }]),
    ),
  );
  render(
    <Harness>
      <ShareForm item={item} onDone={vi.fn()} />
    </Harness>,
  );
  await screen.findByRole("checkbox", { name: "Groupe Équipe A" });
  expect(screen.queryByLabelText("Rechercher un membre (Équipe A)")).not.toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Supprimer le groupe Équipe A" }),
  ).not.toBeInTheDocument();
});

test("retire un membre et supprime un groupe géré après confirmation", async () => {
  let removed = false;
  let deleted = false;
  server.use(
    http.get("https://core.test/v1/groups", () =>
      HttpResponse.json([{ id: "10", name: "Équipe A", canManage: true }]),
    ),
    http.get("https://core.test/v1/groups/10/members", () =>
      HttpResponse.json([{ userId: "u2", username: "bob" }]),
    ),
    http.delete("https://core.test/v1/groups/10/members/u2", () => {
      removed = true;
      return new HttpResponse(null, { status: 204 });
    }),
    http.delete("https://core.test/v1/groups/10", () => {
      deleted = true;
      return new HttpResponse(null, { status: 204 });
    }),
  );
  render(
    <Harness>
      <ShareForm item={item} onDone={vi.fn()} />
    </Harness>,
  );
  await userEvent.click(await screen.findByRole("button", { name: "Retirer bob de Équipe A" }));
  await waitFor(() => expect(removed).toBe(true));
  await userEvent.click(screen.getByRole("button", { name: "Supprimer le groupe Équipe A" }));
  const dialog = await screen.findByRole("alertdialog", { name: "Supprimer le groupe" });
  await userEvent.click(within(dialog).getByRole("button", { name: "Supprimer" }));
  await waitFor(() => expect(deleted).toBe(true));
});

test("crée un lien de partage à échéance", async () => {
  server.use(
    http.get("https://core.test/v1/items/7/share-links", () => HttpResponse.json([])),
    http.post("https://core.test/v1/items/7/share-links", async ({ request }) => {
      const body = (await request.json()) as { ttlDays: number };
      expect(body.ttlDays).toBe(14);
      return HttpResponse.json(
        { url: "https://core.test/share-links/eyJ...", expiresAt: "2026-10-05T00:00:00" },
        { status: 201 },
      );
    }),
  );
  render(
    <Harness>
      <ShareForm item={item} onDone={vi.fn()} />
    </Harness>,
  );
  await screen.findByRole("checkbox", { name: "Groupe Équipe B" });
  await userEvent.clear(screen.getByLabelText("Durée du lien (jours)"));
  await userEvent.type(screen.getByLabelText("Durée du lien (jours)"), "14");
  await userEvent.click(screen.getByRole("button", { name: "Créer un lien" }));
  await waitFor(() => expect(screen.getByText(/eyJ\.\.\./)).toBeInTheDocument());
});

test("SEC-17 : transmet les sites autorisés à intégrer le lien (un par ligne)", async () => {
  let body: { ttlDays: number; allowedOrigins: string[] } | null = null;
  server.use(
    http.get("https://core.test/v1/items/7/share-links", () => HttpResponse.json([])),
    http.post("https://core.test/v1/items/7/share-links", async ({ request }) => {
      body = (await request.json()) as typeof body;
      return HttpResponse.json(
        { url: "https://shell.test/embed/tok", expiresAt: "2026-10-05T00:00:00", token: "tok" },
        { status: 201 },
      );
    }),
  );
  render(
    <Harness>
      <ShareForm item={item} onDone={vi.fn()} />
    </Harness>,
  );
  await screen.findByRole("checkbox", { name: "Groupe Équipe B" });
  await userEvent.type(
    screen.getByLabelText("Sites autorisés à intégrer ce lien (un par ligne)"),
    "https://a.fr\n  https://b.fr\n",
  );
  await userEvent.click(screen.getByRole("button", { name: "Créer un lien" }));
  await waitFor(() =>
    expect(body).toEqual({ ttlDays: 7, allowedOrigins: ["https://a.fr", "https://b.fr"] }),
  );
});

test("SEC-17 : sans site saisi, le lien reste intégrable partout (liste vide)", async () => {
  let body: { allowedOrigins?: string[] } | null = null;
  server.use(
    http.get("https://core.test/v1/items/7/share-links", () => HttpResponse.json([])),
    http.post("https://core.test/v1/items/7/share-links", async ({ request }) => {
      body = (await request.json()) as typeof body;
      return HttpResponse.json(
        { url: "https://shell.test/embed/tok", expiresAt: "2026-10-05T00:00:00", token: "tok" },
        { status: 201 },
      );
    }),
  );
  render(
    <Harness>
      <ShareForm item={item} onDone={vi.fn()} />
    </Harness>,
  );
  await screen.findByRole("checkbox", { name: "Groupe Équipe B" });
  expect(
    screen.getByText(/Vide : le lien peut être intégré sur n'importe quel site/),
  ).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Créer un lien" }));
  await waitFor(() => expect(body?.allowedOrigins).toEqual([]));
});

test("SEC-17 : un lien listé affiche ses sites autorisés", async () => {
  server.use(
    http.get("https://core.test/v1/items/7/share-links", () =>
      HttpResponse.json([
        {
          id: "sl1",
          expiresAt: "2099-10-05T00:00:00",
          revoked: false,
          allowedOrigins: ["https://a.fr", "https://b.fr"],
        },
      ]),
    ),
  );
  render(
    <Harness>
      <ShareForm item={item} onDone={vi.fn()} />
    </Harness>,
  );
  expect(await screen.findByText(/https:\/\/a\.fr, https:\/\/b\.fr/)).toBeInTheDocument();
});

test("shows an embed snippet with the shell origin after creating a share link", async () => {
  server.use(
    http.get("https://core.test/v1/items/7/share-links", () => HttpResponse.json([])),
    http.post("https://core.test/v1/items/7/share-links", async ({ request }) => {
      const body = (await request.json()) as { ttlDays: number };
      expect(body.ttlDays).toBe(14);
      return HttpResponse.json(
        {
          url: "https://core.test/share-links/eyJ...",
          expiresAt: "2026-10-05T00:00:00",
          token: "tok-42",
        },
        { status: 201 },
      );
    }),
  );
  render(
    <Harness>
      <ShareForm item={item} onDone={vi.fn()} />
    </Harness>,
  );
  await screen.findByRole("checkbox", { name: "Groupe Équipe B" });
  await userEvent.clear(screen.getByLabelText("Durée du lien (jours)"));
  await userEvent.type(screen.getByLabelText("Durée du lien (jours)"), "14");
  await userEvent.click(screen.getByRole("button", { name: "Créer un lien" }));
  expect(await screen.findByText(/tok-42/)).toBeInTheDocument();
});

test("copie le lien de partage dans le presse-papiers", async () => {
  const writeText = vi.fn().mockResolvedValue(undefined);
  Object.assign(navigator, { clipboard: { writeText } });
  server.use(
    http.get("https://core.test/v1/items/7/share-links", () => HttpResponse.json([])),
    http.post("https://core.test/v1/items/7/share-links", () =>
      HttpResponse.json(
        {
          url: "https://core.test/share-links/eyJ...",
          expiresAt: "2026-10-05T00:00:00",
          token: "tok-42",
        },
        { status: 201 },
      ),
    ),
  );
  render(
    <Harness>
      <ShareForm item={item} onDone={vi.fn()} />
    </Harness>,
  );
  await screen.findByRole("checkbox", { name: "Groupe Équipe B" });
  await userEvent.click(screen.getByRole("button", { name: "Créer un lien" }));
  await screen.findByText(/eyJ\.\.\./);
  await userEvent.click(screen.getByRole("button", { name: "Copier le lien" }));
  expect(writeText).toHaveBeenCalledWith("https://core.test/share-links/eyJ...");
});

test("copie le snippet embed dans le presse-papiers", async () => {
  const writeText = vi.fn().mockResolvedValue(undefined);
  Object.assign(navigator, { clipboard: { writeText } });
  server.use(
    http.get("https://core.test/v1/items/7/share-links", () => HttpResponse.json([])),
    http.post("https://core.test/v1/items/7/share-links", () =>
      HttpResponse.json(
        {
          url: "https://core.test/share-links/eyJ...",
          expiresAt: "2026-10-05T00:00:00",
          token: "tok-42",
        },
        { status: 201 },
      ),
    ),
  );
  render(
    <Harness>
      <ShareForm item={item} onDone={vi.fn()} />
    </Harness>,
  );
  await screen.findByRole("checkbox", { name: "Groupe Équipe B" });
  await userEvent.click(screen.getByRole("button", { name: "Créer un lien" }));
  await screen.findByText(/tok-42/);
  await userEvent.click(screen.getByRole("button", { name: "Copier le code d'intégration" }));
  expect(writeText).toHaveBeenCalledWith(expect.stringContaining("/embed/tok-42"));
});

test("liste les liens de partage existants et permet de les révoquer", async () => {
  let revoked = false;
  server.use(
    http.get("https://core.test/v1/items/7/share-links", () =>
      HttpResponse.json(
        revoked
          ? [{ id: "sl1", expiresAt: "2026-10-05T00:00:00", revoked: true }]
          : [{ id: "sl1", expiresAt: "2026-10-05T00:00:00", revoked: false }],
      ),
    ),
    http.delete("https://core.test/v1/items/7/share-links/sl1", () => {
      revoked = true;
      return new HttpResponse(null, { status: 204 });
    }),
  );
  render(
    <Harness>
      <ShareForm item={item} onDone={vi.fn()} />
    </Harness>,
  );
  await screen.findByRole("button", { name: "Révoquer" });
  await userEvent.click(screen.getByRole("button", { name: "Révoquer" }));
  await waitFor(() => expect(screen.getByText(/révoqué/i)).toBeInTheDocument());
});

test("annuler appelle onDone sans enregistrer", async () => {
  const onDone = vi.fn();
  render(
    <Harness>
      <ShareForm item={item} onDone={onDone} />
    </Harness>,
  );
  await screen.findByRole("checkbox", { name: "Groupe Équipe B" });
  await userEvent.click(screen.getByRole("button", { name: "Annuler" }));
  expect(onDone).toHaveBeenCalled();
});

test("DEPS : après Enregistrer, propose de partager une dépendance illisible par le groupe", async () => {
  server.use(
    http.put(
      "https://core.test/v1/items/:pk/sharing",
      () => new HttpResponse(null, { status: 204 }),
    ),
    http.get(depsUrl, () =>
      HttpResponse.json(
        depsReport([
          {
            id: "i1",
            code: "missing_access",
            consumer: { type: "item", id: "7" },
            dependency: { type: "item", id: "m1", title: "Carte", resourceType: "map" },
            ref: null,
            audience: { type: "group", id: "11", name: "Équipe B" },
            ownerName: "alice",
            fix: {
              id: "grant:item:m1:group:11",
              kind: "grant",
              broader: false,
              allowed: true,
              reason: null,
            },
          },
        ]),
      ),
    ),
  );
  const onDone = vi.fn();
  render(
    <Harness>
      <ShareForm item={item} onDone={onDone} />
    </Harness>,
  );
  await userEvent.click(await screen.findByRole("checkbox", { name: "Groupe Équipe B" }));
  await userEvent.click(screen.getByRole("button", { name: /enregistrer/i }));
  expect(await screen.findByRole("checkbox", { name: /Partager « Carte »/ })).toBeChecked();
  expect(onDone).not.toHaveBeenCalled();
});

test("shows the per-dependency sharing state before saving (UX-08, REV-474)", async () => {
  server.use(
    http.get(depsUrl, () =>
      HttpResponse.json({
        ...depsReport([
          {
            id: "i1",
            code: "missing_access",
            consumer: { type: "item", id: "7" },
            dependency: { type: "item", id: "d1", title: "Ventes", resourceType: "dataset" },
            ref: null,
            audience: { type: "group", id: "10", name: "Équipe B" },
            ownerName: "bob",
            fix: null,
          },
          {
            id: "i2",
            code: "unavailable_reference",
            consumer: { type: "item", id: "7" },
            dependency: null,
            ref: "x",
            audience: null,
            ownerName: null,
            fix: null,
          },
        ]),
        nodes: [
          {
            type: "item",
            id: "d1",
            title: "Ventes",
            resourceType: "dataset",
            direction: "upstream",
          },
          { type: "item", id: "m1", title: "Carte", resourceType: "map", direction: "upstream" },
          // Amont non rendu (pipeline qui alimente le dataset) : audience jamais contrôlée.
          {
            type: "item",
            id: "p1",
            title: "Pipeline",
            resourceType: "pipeline",
            direction: "upstream",
          },
          {
            type: "item",
            id: "r1",
            title: "Rapport",
            resourceType: "report",
            direction: "downstream",
          },
        ],
        renderedDependencies: [
          { type: "item", id: "d1" },
          { type: "item", id: "m1" },
        ],
      }),
    ),
  );
  render(
    <Harness>
      <ShareForm item={item} onDone={vi.fn()} />
    </Harness>,
  );
  const section = await screen.findByRole("region", { name: "Éléments utilisés" });
  const rows = within(section).getAllByRole("listitem");
  expect(rows.map((r) => r.textContent)).toEqual([
    "VentesNon visible pour le groupe « Équipe B »",
    "CartePartage à jour",
  ]);
  expect(within(section).getByText(/1 référence est indisponible/)).toBeInTheDocument();
});
