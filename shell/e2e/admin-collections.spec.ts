import { test, expect } from "@playwright/test";
import { mockCore, mockMe, mockCollection, ADMIN_ME } from "./mocks";
import { fulfillTyped, fulfillNoContent } from "./typedRoute";

test("un admin gère le cycle de vie complet d'une collection depuis le shell", async ({ page }) => {
  await mockCore(page);
  await mockMe(page, ADMIN_ME);

  let registered: unknown = null;
  let patchedTitle: string | null = null;
  let sharedBody: unknown = null;
  let deleted = false;

  // Host-scoped (not "**/collections*"): the shell's own client-side route to
  // this very page is "/admin/collections" — a path-only glob would also
  // intercept the browser's document navigation and break rendering (same
  // rationale as "/items/1"/"/items/9" and "/admin/extensions" elsewhere in
  // this suite). Registered after mockCore(page), so its more specific
  // pattern wins over mockCore's own "**/collections*" catch-all.
  await page.route("https://core.test/v1/collections/candidates", async (route) => {
    await fulfillTyped(route, "/v1/collections/candidates", "get", {
      candidates: [
        {
          tableName: "points_interet",
          registrable: true,
          geometryType: "Point",
          srid: 4326,
          columnCount: 3,
        },
      ],
    });
  });

  await page.route("https://core.test/v1/collections*", async (route) => {
    if (route.request().method() === "POST") {
      registered = await route.request().postDataJSON();
      await fulfillTyped(route, "/v1/collections", "post", mockCollection(), 201);
      return;
    }
    await fulfillTyped(route, "/v1/collections", "get", {
      collections: deleted
        ? []
        : registered
          ? [mockCollection({ title: patchedTitle ?? "Points d'intérêt" })]
          : [],
    });
  });

  await page.route("https://core.test/v1/collections/points_interet**", async (route) => {
    const method = route.request().method();
    if (method === "PATCH") {
      const body = await route.request().postDataJSON();
      patchedTitle = body.title ?? patchedTitle;
      await route.fulfill({ json: mockCollection({ title: patchedTitle ?? "Points d'intérêt" }) });
      return;
    }
    if (method === "DELETE") {
      deleted = true;
      await fulfillNoContent(route);
      return;
    }
    if (route.request().url().endsWith("/sharing")) {
      if (method === "PUT") {
        sharedBody = await route.request().postDataJSON();
        await route.fulfill({ json: sharedBody });
        return;
      }
      await route.fulfill({ json: { public: false, groups: [] } });
      return;
    }
    await route.fallback();
  });

  // REV-277 : sans `q`, seuls les groupes de l'appelant ; avec `q`, la recherche.
  await page.route("https://core.test/v1/groups*", async (route) => {
    const q = new URL(route.request().url()).searchParams.get("q");
    await fulfillTyped(
      route,
      "/v1/groups",
      "get",
      q
        ? [{ id: "g2", name: "Équipe externe", canManage: true, createdBy: "u1" }]
        : [{ id: "g1", name: "Équipe terrain", canManage: true, createdBy: "u1" }],
    );
  });

  await page.goto("/admin/collections");
  // Le lien "Collections" de l'ancien menu latéral a disparu avec l'ancien
  // chrome (Task 12) : la barre de domaines n'a plus qu'un seul lien
  // "Administration" pour ce domaine. On vérifie à la place que la page
  // elle-même (inchangée) a bien rendu, via son propre titre.
  await expect(page.getByRole("heading", { name: "Collections" })).toBeVisible();

  await page.getByRole("button", { name: "Enregistrer une table" }).click();
  // Scoped to the panel: RegisterCollectionPanel's <section> carries
  // aria-label="Enregistrer une table" (role="region" implicite), dont le nom
  // accessible contient la sous-chaîne "Table" — un getByLabel("Table") non
  // scopé résoudrait à la fois ce conteneur et le <select>, faisant échouer
  // le mode strict de Playwright. Même schéma de correction que le scoping
  // "Supprimer" plus bas (ConfirmDialog vs. bouton de ligne). SP-30j : la
  // page bascule sur TriptychLayout, RegisterCollectionDialog (role="dialog")
  // devient RegisterCollectionPanel (role="region" implicite).
  const registerPanel = page.getByRole("region", { name: "Enregistrer une table" });
  await registerPanel.getByLabel("Table").selectOption("points_interet");
  await registerPanel.getByLabel("Titre").fill("Points d'intérêt");
  // exact: true — the page's own "Enregistrer une table" button (still in
  // the DOM, not behind an overlay anymore) is a substring superstring match
  // of "Enregistrer" and would otherwise trip Playwright's strict mode.
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await expect
    .poll(() => registered)
    .toEqual({ tableName: "points_interet", title: "Points d'intérêt", isPublic: false });
  await expect(page.getByText("Points d'intérêt")).toBeVisible();

  await page.getByRole("button", { name: "Éditer" }).click();
  const titleInput = page.getByLabel("Titre");
  await titleInput.fill("");
  await titleInput.fill("POI (édité)");
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await expect.poll(() => patchedTitle).toBe("POI (édité)");
  await expect(page.getByText("POI (édité)")).toBeVisible();

  await page.getByRole("button", { name: "Partager" }).click();
  await page.getByLabel("Groupe Équipe terrain").click();
  await page.getByLabel("Rôle Équipe terrain").selectOption("manager");
  await page.getByRole("searchbox", { name: "Rechercher un groupe" }).fill("ext");
  await page.getByLabel("Groupe Équipe externe").click();
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await expect
    .poll(() => sharedBody)
    .toEqual({
      public: false,
      groups: [
        { groupId: "g1", role: "manager" },
        { groupId: "g2", role: "viewer" },
      ],
    });

  await page.getByRole("button", { name: "Supprimer" }).click();
  // The row-action button and the ConfirmDialog's confirm button share the
  // exact same accessible name once the dialog is open — Playwright's
  // strict mode would reject an unscoped getByRole here. Scope to the
  // dialog, same fix as CollectionsAdminPage.test.tsx (Task 5, Step 5).
  await page.getByRole("alertdialog").getByRole("button", { name: "Supprimer" }).click();
  await expect.poll(() => deleted).toBe(true);
  // Scoped locators, not a bare getByText("POI (édité)"): while the DELETE
  // response is still unwinding (mutateAsync -> setDeleting(null)), the
  // ConfirmDialog's own message ("Désenregistrer « POI (édité) » ...") is a
  // second match for that text and trips Playwright's strict mode — wait for
  // the dialog to actually close first, then assert the row is gone (observed
  // through the refetch triggered by useDeleteCollection's cache invalidation,
  // not just the DELETE request having been sent).
  await expect(page.getByRole("dialog")).toBeHidden();
  await expect(page.getByRole("cell", { name: "POI (édité)" })).not.toBeVisible();
});

test("un admin crée puis supprime un index d'attribut depuis l'onglet Index (REV-496)", async ({
  page,
}) => {
  await mockCore(page);
  await mockMe(page, ADMIN_ME);

  type Idx = {
    id: string;
    field: string;
    kind: "btree" | "trgm";
    status: "ready";
    error: null;
    createdAt: string;
  };
  let indexes: Idx[] = [];
  let created: unknown = null;
  let deletedIndexId: string | null = null;

  await page.route("https://core.test/v1/collections*", (route) =>
    fulfillTyped(route, "/v1/collections", "get", { collections: [mockCollection()] }),
  );
  await page.route("https://core.test/v1/collections/points_interet/schema*", (route) =>
    fulfillTyped(route, "/v1/collections/{collection_id}/schema", "get", {
      collection: "points_interet",
      pk: "id",
      geometry: null,
      fields: [{ name: "nom", type: "string", required: false }],
    }),
  );
  await page.route("https://core.test/v1/collections/points_interet/indexes**", async (route) => {
    const method = route.request().method();
    if (method === "POST") {
      created = route.request().postDataJSON();
      const body = created as { field: string; kind: "btree" | "trgm" };
      const idx: Idx = {
        id: "ix1",
        ...body,
        status: "ready",
        error: null,
        createdAt: "2026-12-24T10:00:00Z",
      };
      indexes = [idx];
      await fulfillTyped(route, "/v1/collections/{collection_id}/indexes", "post", idx, 201);
      return;
    }
    if (method === "DELETE") {
      deletedIndexId = new URL(route.request().url()).pathname.split("/").pop() ?? null;
      const [gone] = indexes;
      indexes = [];
      await fulfillTyped(
        route,
        "/v1/collections/{collection_id}/indexes/{index_id}",
        "delete",
        gone,
      );
      return;
    }
    await fulfillTyped(route, "/v1/collections/{collection_id}/indexes", "get", { indexes });
  });

  await page.goto("/admin/collections");
  await page.getByRole("button", { name: "Éditer" }).click();
  await page.getByRole("tab", { name: "Index" }).click();
  const section = page.getByRole("region", { name: "Index d'attribut" });
  await expect(section.getByText("Aucun index déclaré.")).toBeVisible();

  await section.getByLabel("Champ").selectOption("nom");
  await section.getByRole("button", { name: "Créer l'index" }).click();
  await expect.poll(() => created).toEqual({ field: "nom", kind: "btree" });
  await expect(section.getByRole("cell", { name: "Prêt" })).toBeVisible();

  await section.getByRole("button", { name: "Supprimer l'index nom" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Supprimer" }).click();
  await expect.poll(() => deletedIndexId).toBe("ix1");
  await expect(section.getByText("Aucun index déclaré.")).toBeVisible();
});

test("un utilisateur non-admin ne voit pas le lien Collections et une navigation forcée affiche un message d'accès refusé", async ({
  page,
}) => {
  await mockCore(page);
  let collectionsAdminCalled = false;
  await page.route("https://core.test/v1/collections*", async (route) => {
    collectionsAdminCalled = true;
    await fulfillTyped(route, "/v1/collections", "get", { collections: [] });
  });

  await page.goto("/admin/collections");
  await expect(page.getByRole("alert")).toHaveText("Accès réservé aux administrateurs.");
  expect(await page.getByRole("link", { name: "Collections" }).count()).toBe(0);
  expect(collectionsAdminCalled).toBe(false);
});
