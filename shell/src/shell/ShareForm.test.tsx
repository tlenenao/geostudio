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

const propagateUrl = "https://core.test/v1/items/:pk/sharing/propagate";
const emptyReport = { shared: [], skipped: [] };
beforeEach(() => {
  server.use(http.post(propagateUrl, () => HttpResponse.json(emptyReport)));
});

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

test("signale une collection lue non partagée avec le groupe coché et propose de la partager", async () => {
  const puts: unknown[] = [];
  server.use(
    http.get("https://core.test/v1/configs/by-item/7", () =>
      HttpResponse.json({
        version: 1,
        config: {
          kind: "app",
          layout: { type: "grid", items: [] },
          dataSources: [{ id: "ds", type: "features", layer: "coll-1" }],
        },
      }),
    ),
    http.get("https://core.test/v1/collections/coll-1/sharing", () =>
      HttpResponse.json({ public: false, groups: [] }),
    ),
    http.put("https://core.test/v1/collections/coll-1/sharing", async ({ request }) => {
      puts.push(await request.json());
      return new HttpResponse(null, { status: 204 });
    }),
  );
  render(
    <Harness>
      <ShareForm item={item} onDone={vi.fn()} />
    </Harness>,
  );
  await userEvent.click(await screen.findByRole("checkbox", { name: "Groupe Équipe B" }));
  await screen.findByText(/ne sont pas partagées avec/);
  await userEvent.click(screen.getByRole("button", { name: /Partager les données « coll-1 »/ }));
  await waitFor(() =>
    expect(puts[0]).toMatchObject({
      groups: expect.arrayContaining([{ groupId: "11", role: "viewer" }]),
    }),
  );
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

const putOk = () =>
  http.put("https://core.test/v1/items/:pk/sharing", () => new HttpResponse(null, { status: 204 }));

test("app: propagates after the PUT when the box is checked", async () => {
  const calls: string[] = [];
  server.use(
    http.put("https://core.test/v1/items/:pk/sharing", () => {
      calls.push("put");
      return new HttpResponse(null, { status: 204 });
    }),
    http.post(propagateUrl, ({ request }) => {
      // L'aperçu (dryRun) n'écrit rien : seul le vrai appel compte.
      if (!new URL(request.url).searchParams.has("dryRun")) calls.push("propagate");
      return HttpResponse.json(emptyReport);
    }),
  );
  const onDone = vi.fn();
  render(
    <Harness>
      <ShareForm item={item} onDone={onDone} />
    </Harness>,
  );
  await screen.findByRole("checkbox", { name: "Groupe Équipe B" });
  await userEvent.click(
    await screen.findByRole("checkbox", { name: /partager aussi les cartes/i }),
  );
  await userEvent.click(screen.getByRole("button", { name: /enregistrer/i }));
  await waitFor(() => expect(onDone).toHaveBeenCalled());
  expect(calls).toEqual(["put", "propagate"]);
});

test("app: no propagation by default (box unchecked, à valider par Tanguy)", async () => {
  let propagated = false;
  server.use(
    putOk(),
    http.post(propagateUrl, () => {
      propagated = true;
      return HttpResponse.json(emptyReport);
    }),
  );
  const onDone = vi.fn();
  render(
    <Harness>
      <ShareForm item={item} onDone={onDone} />
    </Harness>,
  );
  expect(
    await screen.findByRole("checkbox", { name: /partager aussi les cartes/i }),
  ).not.toBeChecked();
  await userEvent.click(screen.getByRole("button", { name: /enregistrer/i }));
  await waitFor(() => expect(onDone).toHaveBeenCalled());
  expect(propagated).toBe(false);
});

test("map: the propagation box is absent", async () => {
  render(
    <Harness>
      <ShareForm item={{ ...item, resourceType: "map" }} onDone={vi.fn()} />
    </Harness>,
  );
  await screen.findByRole("checkbox", { name: "Groupe Équipe B" });
  expect(screen.queryByRole("checkbox", { name: /partager aussi les cartes/i })).toBeNull();
});

test("app: a skipped dependency is reported and onDone waits for Fermer", async () => {
  server.use(
    putOk(),
    http.post(propagateUrl, () =>
      HttpResponse.json({
        shared: [],
        skipped: [{ type: "item", id: "m1", reason: "not_shareable" }],
      }),
    ),
  );
  const onDone = vi.fn();
  render(
    <Harness>
      <ShareForm item={item} onDone={onDone} />
    </Harness>,
  );
  await userEvent.click(
    await screen.findByRole("checkbox", { name: /partager aussi les cartes/i }),
  );
  await userEvent.click(await screen.findByRole("button", { name: /enregistrer/i }));
  expect(
    await within(
      (await screen.findAllByRole("status")).find((n) => n.textContent?.includes("Fermer"))!,
    ).findByText(/m1 non partagé : vous ne pouvez pas le partager/),
  ).toBeInTheDocument();
  expect(onDone).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole("button", { name: "Fermer" }));
  expect(onDone).toHaveBeenCalled();
});

// I3 (revue finale v0.5-F, à valider par Tanguy) + re-revue I-B : l'aperçu est le
// rapport exact du cœur (dryRun sur le partage proposé, rien n'est écrit) — cartes,
// datasets et collections, dépendances sautées comprises.
const dryRunReport = {
  shared: [
    { type: "item", id: "m-1", title: "Carte des écoles" },
    { type: "item", id: "ds-1", title: "Jeu des écoles" },
    { type: "collection", id: "coll-9", title: "Écoles" },
  ],
  skipped: [{ type: "collection", id: "coll-x", reason: "not_shareable" }],
};

function mockDryRun(seen: { url: string; body: unknown }[]) {
  server.use(
    http.post(propagateUrl, async ({ request }) => {
      if (!new URL(request.url).searchParams.has("dryRun")) return HttpResponse.json(emptyReport);
      seen.push({ url: request.url, body: await request.json() });
      return HttpResponse.json(dryRunReport);
    }),
  );
}

test("app: checking propagation shows the core's dry-run report before saving", async () => {
  const seen: { url: string; body: unknown }[] = [];
  mockDryRun(seen);
  render(
    <Harness>
      <ShareForm item={item} onDone={vi.fn()} />
    </Harness>,
  );
  const propagateBox = await screen.findByRole("checkbox", { name: /partager aussi les cartes/i });
  expect(screen.queryByText("Carte des écoles")).toBeNull();
  await userEvent.click(propagateBox);
  const preview = await screen.findByRole("list", { name: /seront aussi partagés/i });
  for (const title of ["Carte des écoles", "Jeu des écoles", "Écoles"])
    expect(await within(preview).findByText(title)).toBeInTheDocument();
  expect(
    await screen.findByText(/coll-x non partagé : vous ne pouvez pas le partager/),
  ).toBeInTheDocument();
  expect(seen[0]!.url).toContain("dryRun=true");
  expect(seen[0]!.body).toHaveProperty("groups");
});

test.each([
  [[] as string[], false],
  [["items.publish"], true],
])("public app: « rendus publics » only with items.publish (%j)", async (privileges, shown) => {
  mockDryRun([]);
  server.use(
    http.get("https://core.test/v1/items/:pk/sharing", () =>
      HttpResponse.json({ public: true, groups: [] }),
    ),
    http.get("https://core.test/v1/me", () =>
      HttpResponse.json({ id: "u1", username: "alice", tenantId: "t1", privileges }),
    ),
  );
  render(
    <Harness>
      <ShareForm item={item} onDone={vi.fn()} />
    </Harness>,
  );
  await userEvent.click(
    await screen.findByRole("checkbox", { name: /partager aussi les cartes/i }),
  );
  const preview = await screen.findByRole("list", { name: /seront aussi partagés/i });
  expect(preview.getAttribute("aria-label")?.includes("rendus publics")).toBe(shown);
});
