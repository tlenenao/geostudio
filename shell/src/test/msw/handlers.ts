// SPDX-License-Identifier: Apache-2.0
import { http, HttpResponse } from "msw";

// SP-57b : coreUrl porte désormais /v1 (createBase(), point unique) — les
// handlers par défaut de ce fichier doivent matcher le chemin réel que
// request()/requestBlob() appellent désormais.
const CORE = "https://core.test/v1";

function item(pk: string, type = "app", title = `Item ${pk}`) {
  return {
    pk,
    resourceType: type,
    title,
    abstract: `Abstract ${pk}`,
    owner: "alice",
    thumbnailUrl: `${CORE}/items/${pk}/thumbnail`,
    date: "2026-01-01T00:00:00Z",
    configId: null,
    isPublished: false,
    permissions: { read: true, write: true, delete: true, share: true },
  };
}

export const handlers = [
  // Sonde de connectivité (hors /v1) : un tour tardif d'un test précédent ne
  // doit pas écrire une erreur « requête non gérée » dans le test suivant.
  http.get("https://core.test/health", () => HttpResponse.json({ status: "ok" })),
  http.get(`${CORE}/analytics/sql/saved`, () => HttpResponse.json([])),
  http.get(`${CORE}/items`, () =>
    HttpResponse.json({ items: [], total: 0, page: 1, pageSize: 12 }),
  ),
  // Déclaré AVANT /items/:pk (même piège que côté cœur, routes.py::
  // get_item_facets) : sans ce handler dédié, MSW matcherait
  // GET /items/facets sur /items/:pk (pk="facets") et retournerait un item
  // fictif sans owners/keywords, faisant planter tout composant qui lit
  // useItemFacets() sans mocker explicitement cette route (CatalogPage,
  // SP-55 Tâche 3).
  http.get(`${CORE}/items/facets`, () => HttpResponse.json({ owners: [], keywords: [] })),
  // D54a (Vague C, Tâche 25) : handler par défaut pour useCollectionsAdmin(),
  // désormais appelé inconditionnellement par SqlLabPage. Un test qui mocke
  // déjà /collections explicitement (server.use(...)) voit sa réponse en
  // priorité, comportement MSW standard.
  http.get(`${CORE}/collections`, () =>
    HttpResponse.json({ collections: [], numberMatched: 0, numberReturned: 0 }),
  ),
  http.get(`${CORE}/items/:pk`, ({ params }) => {
    if (params.pk === "404") return new HttpResponse(null, { status: 404 });
    return HttpResponse.json(item(String(params.pk)));
  }),
  http.get(`${CORE}/me`, () =>
    HttpResponse.json({
      id: "u1",
      username: "alice",
      firstName: "Alice",
      lastName: "Martin",
      email: "alice@example.com",
      tenantId: "t1",
      role: { id: "role-creator", name: "Créateur", slug: "creator" },
      privileges: ["catalog.manage", "maps.manage", "data.view", "data.manage"],
      version: "0.1.0",
      tenantSlug: "demo",
    }),
  ),
  http.get(`${CORE}/instance`, () => HttpResponse.json({ readOnly: false })),
  http.get(`${CORE}/schemas/widgets`, () => HttpResponse.json({ widgets: {}, manifests: {} })),
  http.get(`${CORE}/metadata-catalog`, () =>
    HttpResponse.json({
      licenses: [
        {
          id: "etalab-2.0",
          label: "Licence Ouverte / Open Licence 2.0 (Etalab)",
          dcatUri: "https://spdx.org/licenses/etalab-2.0.html",
          spdxId: "etalab-2.0",
        },
        { id: "cc0-1.0", label: "CC0 1.0 Universal", dcatUri: null, spdxId: "CC0-1.0" },
        {
          id: "proprietary",
          label: "Propriétaire (aucune réutilisation)",
          dcatUri: null,
          spdxId: "proprietary",
        },
        { id: "other", label: "Autre (URI à saisir)", dcatUri: null, spdxId: "other" },
      ],
      frequencies: [
        { id: "daily", label: "Quotidienne" },
        { id: "monthly", label: "Mensuelle" },
        { id: "annual", label: "Annuelle" },
      ],
      languages: [
        { id: "fr", label: "Français" },
        { id: "en", label: "Anglais" },
      ],
      inspireThemes: [],
    }),
  ),
  http.post(`${CORE}/configs`, async ({ request }) => {
    const body = (await request.json()) as { title: string; config: { kind: string } };
    return HttpResponse.json(
      { id: "cfg-1", itemId: "99", kind: body.config.kind, version: 1, config: body.config },
      { status: 201 },
    );
  }),
  http.patch(`${CORE}/items/:pk`, async ({ params, request }) => {
    const patch = (await request.json()) as Record<string, unknown>;
    return HttpResponse.json({ ...item(String(params.pk)), ...patch });
  }),
  http.post(`${CORE}/items/:pk/thumbnail`, () => new HttpResponse(null, { status: 204 })),
  http.delete(`${CORE}/configs/by-item/:pk`, () => new HttpResponse(null, { status: 204 })),
  http.get(`${CORE}/groups`, () =>
    HttpResponse.json([
      { id: "10", name: "Équipe A" },
      { id: "11", name: "Équipe B" },
    ]),
  ),
  http.get(`${CORE}/items/:pk/sharing`, () =>
    HttpResponse.json({ public: true, groups: [{ groupId: "10", role: "editor" }] }),
  ),
  http.put(`${CORE}/items/:pk/sharing`, () => new HttpResponse(null, { status: 204 })),
  // REV-500 : PublishDialog lit l'analyse DEPS en audience anonyme simulée.
  http.get(`${CORE}/items/:pk/dependencies`, ({ params }) =>
    HttpResponse.json({
      target: { type: "item", id: String(params.pk), title: "", resourceType: "app" },
      nodes: [],
      edges: [],
      hiddenCount: 0,
      sharingChecked: true,
      renderedDependencies: [],
      truncated: false,
      issues: [],
    }),
  ),
  http.get(`${CORE}/items/:pk/share-links`, () => HttpResponse.json([])),
];
