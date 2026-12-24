// SPDX-License-Identifier: Apache-2.0
import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { http, HttpResponse } from "msw";
import { vi } from "vitest";
import { server } from "../test/msw/server";
import { enableMockAuth } from "../auth/useAuth";
import { expectTokenizedClasses } from "../ui/kit/testUtils";

// EmbedPage.tsx appelle loadConfig() (comme App.tsx) au chargement du
// module, hors de tout composant — dans l'app réelle, ces variables
// viennent du build Vite/de l'injection runtime (__GEOSTUDIO_ENV__) et sont
// déjà présentes bien avant que cette route lazy() ne soit atteinte. En test
// unitaire, ce module est importé isolément : il faut stuber
// `import.meta.env` avant l'import (donc un `import()` dynamique après
// `vi.stubEnv`, pas un `import` statique — les imports statiques sont
// hoistés avant tout code du fichier, y compris un `vi.stubEnv` placé
// au-dessus). VITE_AUTH_MODE=mock évite d'avoir à fournir les 3 variables
// OIDC (cf. config.test.ts::"mock mode does not require oidc vars").
vi.stubEnv("VITE_CORE_URL", "https://core.test");
vi.stubEnv("VITE_AUTH_MODE", "mock");
// AppRenderer (utilisé par EmbedPage pour une ressource app/dashboard)
// appelle useAuth() sans condition via son ActionConditionBridge — dans
// l'app réelle, /embed/:token vit sous le même <AuthProvider> racine que le
// reste du shell (App.tsx enveloppe TOUTES les routes, protégées ou non, cf.
// routes.tsx) donc le contexte react-oidc-context existe toujours, même non
// authentifié. Ici, EmbedPage est monté seul, sans AuthProvider : sans
// enableMockAuth(), useOidcAuth() lève (pas de contexte), trouvaille réelle
// absente du texte du brief (piège CLAUDE.md n°3), même classe que
// useMcpToken.test.tsx (cf. commentaire ci-dessous sur l'ordre
// import/enableMockAuth).
enableMockAuth();
const { EmbedPage } = await import("./EmbedPage");

function renderWithClient(token: string) {
  // retry:false — sinon la nouvelle query "config-by-item" en échec
  // (SP-B12b) retente 3 fois avec backoff avant de passer isError, et le
  // findByText ci-dessous timeoute en attendant toujours "Chargement…".
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <EmbedPage token={token} />
    </QueryClientProvider>,
  );
}

test("shows an explicit message for a non app/dashboard resource type", async () => {
  server.use(
    http.get("https://core.test/v1/share-links/tok-map", () =>
      HttpResponse.json({
        itemId: "map-1",
        title: "Carte",
        resourceType: "map",
        expiresAt: "2026-10-01",
      }),
    ),
  );
  const { container } = renderWithClient("tok-map");
  expect(await screen.findByText(/ne peut pas être intégré/i)).toBeInTheDocument();
  // SP-B12b: pas de couleur Tailwind de palette codée en dur — un token
  // --gs-* à la place. `container` (pas l'élément role="alert" lui-même) :
  // `Element.innerHTML` ne reflète que le balisage des ENFANTS d'un
  // élément, jamais ses propres attributs — appeler
  // `expectTokenizedClasses` directement sur le <p> (une feuille texte
  // seul) est donc vacuously vrai, quel que soit son `className` (vérifié
  // par falsification ci-dessous : ça passait déjà avant tout correctif).
  // `container` est le parent qui rend le <p> comme un de ses descendants,
  // donc son innerHTML inclut bien la balise ouvrante du <p> et son
  // `className`.
  expectTokenizedClasses(container);
});

test("shows an explicit message for an invalid or expired token", async () => {
  server.use(
    http.get("https://core.test/v1/share-links/bad", () =>
      HttpResponse.json({ detail: "invalid or expired share link" }, { status: 401 }),
    ),
  );
  const { container } = renderWithClient("bad");
  expect(await screen.findByText(/expiré ou révoqué/i)).toBeInTheDocument();
  expectTokenizedClasses(container);
});

test("shows an explicit message when the app config itself fails to load (SP-B12b)", async () => {
  server.use(
    http.get("https://core.test/v1/share-links/tok-app-fail", () =>
      HttpResponse.json({
        itemId: "app-fail",
        title: "App cassée",
        resourceType: "app",
        expiresAt: "2026-10-01",
      }),
    ),
    http.get("https://core.test/v1/configs/by-item/app-fail", () =>
      HttpResponse.json({ detail: "not found" }, { status: 404 }),
    ),
  );
  const { container } = renderWithClient("tok-app-fail");
  expect(await screen.findByText("Application introuvable.")).toBeInTheDocument();
  expectTokenizedClasses(container);
});

test("renders the App via AppRenderer for a valid app token, sending only the share-link header", async () => {
  let sawAuthorization = false;
  let sawShareHeader = false;
  server.use(
    http.get("https://core.test/v1/share-links/tok-app", () =>
      HttpResponse.json({
        itemId: "app-1",
        title: "Mon App",
        resourceType: "app",
        expiresAt: "2026-10-01",
      }),
    ),
    http.get("https://core.test/v1/configs/by-item/app-1", ({ request }) => {
      sawAuthorization = request.headers.get("authorization") !== null;
      sawShareHeader = request.headers.get("x-share-link-token") === "tok-app";
      return HttpResponse.json({
        config: {
          kind: "app",
          theme: {},
          dataSources: [],
          messages: [],
          layout: { type: "grid", items: [] },
        },
      });
    }),
  );
  renderWithClient("tok-app");
  // Le brief prévoyait un `setTimeout(0)` arbitraire ici pour laisser les deux
  // requêtes en cascade (résolution du lien, puis config de l'app) se
  // terminer — piège CLAUDE.md n°10 : attendre directement, via `waitFor`,
  // que le handler de config ait effectivement vu passer la requête et posé
  // les deux booléens, plutôt qu'un délai fixe qui ne prouve rien sur la
  // machine de CI. Vérifié par falsification (voir task-12-report.md) :
  // sans `getShareLinkToken` câblé sur l'ItemClient de l'embed, ce `waitFor`
  // échoue bien en timeout au lieu de passer silencieusement.
  await waitFor(() => {
    expect(sawShareHeader).toBe(true);
  });
  expect(sawAuthorization).toBe(false);
});

test("REV-284(b) : un <h1> (sr-only) porte le titre résolu du lien de partage", async () => {
  server.use(
    http.get("https://core.test/v1/share-links/tok-app", () =>
      HttpResponse.json({
        itemId: "app-1",
        title: "Mon App",
        resourceType: "app",
        expiresAt: "2026-10-01",
      }),
    ),
    http.get("https://core.test/v1/configs/by-item/app-1", () =>
      HttpResponse.json({
        config: {
          kind: "app",
          theme: {},
          dataSources: [],
          messages: [],
          layout: { type: "grid", items: [] },
        },
      }),
    ),
  );
  renderWithClient("tok-app");
  expect(await screen.findByRole("heading", { level: 1, name: "Mon App" })).toBeInTheDocument();
  // REV-467 (d) : lien vers la déclaration RGAA.
  expect(screen.getByRole("link", { name: /accessibilité/i })).toHaveAttribute(
    "href",
    "/accessibilite",
  );
});

test("tells a network failure apart from an expired link (AUD-135)", async () => {
  server.use(http.get("https://core.test/v1/share-links/tok-net", () => HttpResponse.error()));
  renderWithClient("tok-net");
  expect(await screen.findByText(/injoignable/i)).toBeInTheDocument();
  expect(screen.queryByText(/expiré ou révoqué/i)).not.toBeInTheDocument();
});

// P07 (ADR 0042 § 8) : intégration légère d'un document du sous-ensemble -> renderer DOM, sans
// AppRenderer ; les sources passent par le client du lien de partage (jamais Authorization).
function mockEmbed(token: string, items: unknown[], seen: Headers[]) {
  server.use(
    http.get(`https://core.test/v1/share-links/${token}`, () =>
      HttpResponse.json({ itemId: "app-dom", title: "App", resourceType: "app" }),
    ),
    http.get("https://core.test/v1/configs/by-item/app-dom", () =>
      HttpResponse.json({
        config: {
          kind: "app",
          theme: {},
          messages: [],
          dataSources: [
            { id: "ds1", type: "features", service: "core", layer: "incidents", query: {} },
          ],
          layout: { type: "grid", breakpoints: {}, items },
        },
      }),
    ),
    http.get("https://core.test/v1/collections/incidents/items", ({ request }) => {
      seen.push(request.headers);
      return HttpResponse.json({
        type: "FeatureCollection",
        features: [{ type: "Feature", id: 1, properties: { nom: "Incident A" }, geometry: null }],
        numberMatched: 1,
        numberReturned: 1,
      });
    }),
    http.get("https://core.test/v1/extensions/active", () => HttpResponse.json([])),
  );
}

test("document du sous-ensemble : rendu par le renderer DOM avec le jeton de partage (P07)", async () => {
  const seen: Headers[] = [];
  mockEmbed(
    "tok-dom",
    [{ id: "l", widget: "list", x: 0, y: 0, w: 4, h: 2, props: { dataSourceId: "ds1" } }],
    seen,
  );
  const { container } = renderWithClient("tok-dom");
  await waitFor(() => expect(container.querySelector("gs-dom-list")).not.toBeNull());
  expect(container.querySelector('[data-renderer="dom"]')?.textContent).toContain("Incident A");
  expect(seen.length).toBeGreaterThan(0);
  for (const headers of seen) {
    expect(headers.get("authorization")).toBeNull();
    expect(headers.get("x-share-link-token")).toBe("tok-dom");
  }
});
