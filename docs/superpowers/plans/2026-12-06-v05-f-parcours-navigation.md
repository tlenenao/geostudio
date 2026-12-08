# v0.5-F « Parcours et navigation » : plan d'implémentation

> **Pour les agents d'exécution :** SOUS-SKILL REQUIS : `superpowers:subagent-driven-development`
> (recommandé) ou `superpowers:executing-plans`, tâche par tâche. Les étapes utilisent des cases
> `- [ ]`. Une revue par tâche **et** une revue finale de branche (piège n°4).

**Goal :** un nouvel utilisateur passe de « fichier » ou « exemple » à un tableau de bord partagé,
ouvert sur mobile par un second compte, sans CLI, en ≤ 5 min et ≤ 15 clics, dans une navigation
de 4 espaces distincts où l'App est un seul type visible et le copilote est présent dès l'entrée.

**Architecture :** la navigation passe de 8 « domaines » (dont 5 catalogues filtrés) à 4 espaces
(Accueil/Catalogue, Créer, Données, Administration ; « Activité » est une entrée d'Administration). Un module cœur `app.starter` porte
le parcours de démarrage : jeux d'exemple chargés depuis l'UI (via l'importeur existant
`run_import`), instanciation d'un gabarit avec données, dérivation carte → tableau de bord et
partage propagé aux dépendances. Le widget carte référence un item `map` (`props.mapItemId`, D13) ;
une migration de données convertit la config inline existante. Le copilote gagne trois surfaces
(création, éditeur de carte, lecteur) en réutilisant `CopilotChat` et la confirmation HMAC des écritures.

**Tech Stack :** React 19 + react-router 7 + TanStack Query (shell), FastAPI + SQLAlchemy 2 +
Alembic + PostGIS (cœur), Vitest + MSW, Playwright (mocké + journeys), Bash (installeur).

## Global Constraints

- Sources par ordre d'autorité : `docs/vision/2026-12-06-feuille-de-route-v1.0.md` (§ 3 v0.5 lignes
  Navigation, Parcours « wow », Une seule « App », IA visible ; § 6 D3, D7, D13, ligne UX),
  `docs/revue/analyse-v1.0/05-produit-ux.md` (UX-01/03/05/06/07/08/09/11/22), `04-shell-frontend.md`
  (SHELL-07 pour D13), `07-geo-standards-ia-sdk.md` (GEO-17), `CLAUDE.md`, puis **le code réel**
  (piège n°12 : relire chaque fichier avant de le modifier).
- **Ce couloir s'exécute après la fusion de v0.2.1 → v0.4** (plan maître). Il consomme :
  `get_settings()`/`Settings` (v03-b T1, aucune lecture d'`os.environ` nouvelle dans `core/app/`),
  `ApiError(status, ErrorCode.X, detail)` (v03-b T7, toute erreur nouvelle passe par le catalogue,
  **ce plan n'ajoute aucun code au catalogue** : il n'utilise que `NOT_FOUND`, `FORBIDDEN`,
  `CONFLICT`, `UNPROCESSABLE_CONTENT`), la fixture `core_db` (v03-b T9), `CORE_DEFAULT_ROLE=reader`
  (URG T12), `/internal/kit-gallery` réservée au build de dev (URG T13), le scope `mcp:write`
  (URG T5/T6), le badge d'échantillon et le tableau paginé serveur (v03-a T14/T15),
  l'entrée verrouillée de `DomainBar` (ETL, j06-010).
- **Hors périmètre (couloir v0.5-G « Shell rapide et typé », en parallèle)** : chargement à la
  demande de deck.gl/3D, préchargement de routes et budgets de chunks, `placeholderData`/`memo`,
  DTO d'`ItemClient` dérivés de l'OpenAPI, suppression de `ui/` legacy, audit RGAA. Ce plan ne
  touche à aucun de ces sujets ; il ajoute des méthodes à `ItemClient` **à la main**, que G
  convertira si son tâche DTO passe après.
- **Migrations réservées : 0250-0259. Utilisées : `0250` (table `sample_datasets`) et `0251`
  (migration de données D13).** `down_revision` de 0250 = tête de `dev` au démarrage du couloir
  (`cd core && uv run alembic heads` ; attendu `0230` si seuls DATA et SEC ont migré). Chaque
  migration est testée upgrade **et** downgrade sur base non vide (piège n°8).
- Base de test du couloir : `gs_v1_ux` (conteneur `gs-v1-test`, port 5433). Une fois par shell :
  `export SCRATCH=<scratchpad de la session>`. Commande cœur type (jamais la suite complète) :
  `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_ux uv run pytest tests/<fichier>.py -q --basetemp=$SCRATCH/pt-v05f`
- Shell : `cd shell && npx vitest run src/<chemin>.test.ts(x)` ; E2E :
  `cd shell && npx playwright test e2e/<spec>.spec.ts --project=chromium`.
- Pas de `docker compose up`, pas de build d'image, pas de suite complète (RAM ~12 Go partagée).
- Toute route/modèle modifié → régénérer OpenAPI + types TS (incantation `CLAUDE.md` § Commandes) ;
  toute surface nouvelle (route REST, route shell) → ligne dans
  `docs/revue/inventaire-fonctionnalites.jsonl` (format des lignes existantes).
- i18n : toute chaîne visible passe par `t()` avec sa clé **fr et en** (`npm run lint` bloque le
  français en dur ; parité fr/en testée).
- Commits conventionnels **en français**, `git add` ciblé (jamais `-A`), chaque message terminé par
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Vérifier `git show --stat` soi-même.
- Prose en français, code et identifiants en anglais ; `CHANGELOG.md` en anglais.
- **Fichiers partagés touchés** (petites insertions localisées) : `core/app/main.py` (T5 : un
  `include_router`), `core/pyproject.toml` (T5 : une couche `app.starter` du contrat), `.env.example`
  (aucune variable nouvelle ; T20 : commentaire seulement), `docker-compose.yml` (non touché),
  `CHANGELOG.md` (T22), `docs/revue/2026-09-04-backlog.md` (T22),
  `docs/revue/inventaire-fonctionnalites.jsonl` (T2, T4, T5, T6, T7, T14, T15),
  `shell/src/api/itemClient.ts` (T5 : un spread). **Partagés avec v0.5-G** :
  `shell/src/shell/routes.tsx` (T2, T4, T7, T12), `shell/src/pages/CatalogPage.tsx` (T2, T3, T13),
  `shell/src/api/types.ts` (T3, T5, T17), `shell/src/api/domains/items.ts` (T3),
  `shell/src/staticExport/StaticItemClient.ts` et `shell/src/desktop/DesktopItemClient.ts` (T5),
  `shell/src/pages/AppRuntimePage.tsx` (T10, T16, T18), `shell/e2e/mocks.ts` (T21). Autres
  fichiers à risque : `scripts/install.sh` (T20, après OPS/SEC), `core/app/compliance/purge.py` (T5),
  `core/app/configs/guest_access.py` (T8).

---

## Cartographie des fichiers

| Fichier | Rôle | Tâches |
|---|---|---|
| `shell/src/auth/capabilities.ts`, `shell/src/shell/chrome/{domainRoutes.ts,DomainBar.tsx,BottomNav.tsx}`, `shell/src/ui/kit/CommandPalette.tsx` | 4 espaces de navigation | 1 |
| `shell/src/pages/catalog/CatalogTabs.tsx` (créé) | Onglets Tout / Vues / Rapports de l'Accueil | 2 |
| `shell/src/api/resourceTypes.ts`, `core/app/items/routes.py` | Type visible « App » (app+dashboard+site), filtre multi-type | 3 |
| `shell/src/pages/DataPage.tsx` (créé) | Espace Données | 4 |
| `core/app/starter/` (créé) : `models.py`, `samples.py`, `templates.py`, `derive.py`, `propagation.py`, `schemas.py`, `routes.py`, `data/*.geojson` | Parcours de démarrage côté cœur | 5, 6, 14, 15 |
| `core/scripts/build_samples.py` (créé) | Génère les 3 jeux d'exemple fictifs, déterministes | 5 |
| `core/alembic/versions/0250_sample_datasets.py`, `0251_map_widget_items.py` (créés) | Migrations | 5, 9 |
| `shell/src/api/domains/starter.ts`, `starter.hooks.ts` (créés) | Client des routes `app.starter` | 5, 6, 14, 15 |
| `shell/src/builder/templates.data.json` + `core/app/configs/builder_templates.json` | 5 gabarits vedettes avec données | 6 |
| `shell/src/pages/CreatePage.tsx` (créé) | Espace Créer | 7 |
| `core/app/configs/map_widgets.py` (créé) | Références `mapItemId` d'une config (D13) | 8 |
| `shell/src/builder/widgets/mapWidgetConfig.ts` (créé), `mapWidget.tsx` | Widget carte sur item `map` (D13) | 10 |
| `shell/src/shell/NewItemButton.tsx` | « Nouveau » : Carte / App / Jeu de données / Pipeline | 11 |
| `shell/src/pipeline/PipelineModeSwitch.tsx` (créé) | Requête visuelle = mode du pipeline | 12 |
| `shell/src/shell/StartPanel.tsx` (créé) | « Démarrer » sur l'Accueil | 13 |
| `shell/src/shell/DeriveDashboardButton.tsx` (créé) | Carte → tableau de bord | 14 |
| `shell/src/pages/appRuntime/RuntimeHeader.tsx` (créé) | En-tête de la page d'app | 16 |
| `core/app/copilot/routes.py`, `tools_allowlist.py` | Surfaces `create`, `map_editor`, `reader` | 17 |
| `shell/src/builder/copilot/{CreateCopilotDrawer,ReaderCopilotDrawer,MapCopilotPanel}.tsx`, `mapClientTools.ts`, `applyMapClientOp.ts` (créés) | Copilote visible | 18, 19 |
| `scripts/install.sh`, `core/tests/test_install_script.py` | Fournisseur LLM demandé à l'installation (D7) | 20 |
| `shell/e2e/wow-parcours.spec.ts`, `shell/e2e/journeys/j14/wow.spec.ts` (créés) | Spec V11 | 21 |

---

### Task 1 : quatre espaces de navigation (Accueil, Créer, Données, Paramètres/Administration)

**Constats :** UX-01 (5 des 8 domaines = même catalogue filtré), UX-11 (« Tâches »).

**Files :**
- Modify : `shell/src/auth/capabilities.ts:35-120` (type `DomainId`, `DOMAINS`, nouvelle `domainLabelKey`)
- Modify : `shell/src/shell/chrome/domainRoutes.ts` (réécrit)
- Modify : `shell/src/shell/chrome/DomainBar.tsx:17-46`, `shell/src/shell/chrome/BottomNav.tsx:8-70`,
  `shell/src/ui/kit/CommandPalette.tsx:61-68` (libellé via `domainLabelKey`)
- Modify : `shell/src/i18n/catalog.fr.ts:57-64`, `shell/src/i18n/en/core.ts:47-54`
- Create : `shell/src/auth/navigationSpaces.test.ts`
- Modify (tests périmés) : `shell/src/auth/capabilities.test.ts`, `shell/src/shell/chrome/DomainBar.test.tsx`,
  `shell/src/shell/chrome/BottomNav.test.tsx`, `shell/src/ui/kit/CommandPalette.test.tsx`

**Interfaces :**
- Produit : `type DomainId = "home" | "create" | "data" | "settings"` ;
  `DOMAINS: readonly DomainDef[]` (4 entrées, ordre d'affichage) ;
  `domainLabelKey(domain: DomainDef, profile: Profile): MessageKey` ;
  `DOMAIN_PATHS: Record<DomainId, string>` = `{ home: "/", create: "/create", data: "/data", settings: "/settings" }` ;
  `isDomainActive(path: string, location: { pathname: string; search: string }): boolean`.
- Les routes `/create`, `/data` sont livrées par T4 et T7 (`/activity`, hors barre, par T2) : jusque-là elles
  tombent sur la route inconnue (comportement actuel). L'ordre d'exécution T1 → T4 → T7 est
  donc obligatoire avant la revue E2E.

- [ ] **Step 1 : Test rouge** — `shell/src/auth/navigationSpaces.test.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
// UX-01 : 4 espaces de navigation, chacune ouvre un écran distinct (porte V11).
import { describe, expect, test } from "vitest";
import { DOMAINS, domainLabelKey, navigableDomains, type Profile } from "./capabilities";
import { DOMAIN_PATHS, isDomainActive } from "../shell/chrome/domainRoutes";

const CAPS: Profile["capabilities"] = {
  readOnly: false,
  etlEnabled: true,
  exportEnabled: false,
  appExportEnabled: false,
  tileset3dEnabled: false,
  terrain3dEnabled: false,
  copilotEnabled: false,
  quotasEnabled: false,
};
const profile = (privileges: string[]): Profile => ({ privileges: new Set(privileges), capabilities: CAPS });
const READER = profile(["analytics.view"]);
const CREATOR = profile([
  "catalog.manage", "maps.manage", "data.view", "data.manage", "apps.manage",
  "automation.manage", "analytics.view", "tasks.view",
]);
const ADMIN = profile([...CREATOR.privileges, "admin.users.manage", "settings.instance.manage"]);

describe("espaces de navigation", () => {
  test("exactement 4 entrées, chemins distincts, aucun catalogue filtré par ?type=", () => {
    expect(DOMAINS.length).toBe(4);
    const paths = DOMAINS.map((d) => DOMAIN_PATHS[d.id]);
    expect(new Set(paths).size).toBe(paths.length);
    expect(paths.some((p) => p.includes("?"))).toBe(false);
  });

  test("le lecteur voit Accueil et Paramètres seulement", () => {
    const ids = navigableDomains(READER).map((d) => d.domain.id);
    expect(ids).toEqual(["home", "settings"]);
    const settings = DOMAINS.find((d) => d.id === "settings")!;
    expect(domainLabelKey(settings, READER)).toBe("domain.settings");
  });

  test("le créateur voit les 4 espaces (Activité n'en est pas un) ; l'administrateur lit « Administration »", () => {
    expect(navigableDomains(CREATOR).map((d) => d.domain.id)).toEqual([
      "home", "create", "data", "settings",
    ]);
    const settings = DOMAINS.find((d) => d.id === "settings")!;
    expect(domainLabelKey(settings, CREATOR)).toBe("domain.settings");
    expect(domainLabelKey(settings, ADMIN)).toBe("domain.admin");
  });

  test("actif : Accueil sur / quel que soit ?tab=, les autres par préfixe", () => {
    expect(isDomainActive("/", { pathname: "/", search: "?tab=views" })).toBe(true);
    expect(isDomainActive("/", { pathname: "/create", search: "" })).toBe(false);
    expect(isDomainActive("/data", { pathname: "/data", search: "?tab=pipelines" })).toBe(true);
    expect(isDomainActive("/settings", { pathname: "/admin/users", search: "" })).toBe(true);
  });
});
```

- [ ] **Step 2 : Constater l'échec** — `cd shell && npx vitest run src/auth/navigationSpaces.test.ts`.
Attendu : FAIL (`domainLabelKey` n'existe pas, ids `maps`/`apps`…).

- [ ] **Step 3 : Implémentation.** Dans `capabilities.ts`, remplacer `DomainId`, `DOMAINS` (et
supprimer les longs commentaires SP-42 devenus caducs : ils décrivent des domaines retirés) par :

```ts
export type DomainId = "home" | "create" | "data" | "settings";

// UX-01 (v0.5) : 4 espaces, chacun un écran distinct. Les anciens domaines « Cartes »,
// « Apps & sites », « Automatisation » et « Analytique » n'étaient que le catalogue
// filtré par ?type= : leurs contenus vivent désormais dans Créer (cartes, apps) et
// Données (jeux de données, pipelines, alertes, SQL Lab).
export const DOMAINS: readonly DomainDef[] = [
  { id: "home", labelKey: "domain.home" },
  { id: "create", labelKey: "domain.create", requiresPrivilege: ["maps.manage", "apps.manage"] },
  { id: "data", labelKey: "domain.data", requiresPrivilege: "data.view" },
  // Toujours visible : la visibilité par privilège des pages admin reste dans SettingsNav,
  // qui porte aussi l'entrée « Activité » (/activity, privilège tasks.view).
  { id: "settings", labelKey: "domain.settings" },
] as const;

const ADMIN_PRIVILEGE_PREFIXES = ["admin.", "settings.instance.", "compliance."];

/** « Administration » pour qui détient un privilège d'administration, « Paramètres » sinon. */
export function domainLabelKey(domain: DomainDef, profile: Profile): MessageKey {
  if (domain.id !== "settings") return domain.labelKey;
  const isAdmin = [...profile.privileges].some((p) =>
    ADMIN_PRIVILEGE_PREFIXES.some((prefix) => p.startsWith(prefix)),
  );
  return isAdmin ? "domain.admin" : "domain.settings";
}
```

`domainRoutes.ts` (réécrit entièrement) :

```ts
// SPDX-License-Identifier: Apache-2.0
import type { DomainId } from "../../auth/capabilities";

// UX-01 : un chemin par espace, sans ?type= (chaque entrée ouvre un écran distinct).
export const DOMAIN_PATHS: Record<DomainId, string> = {
  home: "/",
  create: "/create",
  data: "/data",
  settings: "/settings",
};

// Les pages /admin/* et /activity appartiennent à l'espace Paramètres/Administration.
const EXTRA_PREFIXES: Partial<Record<string, string[]>> = { "/settings": ["/admin/", "/activity"] };

export function isDomainActive(path: string, location: { pathname: string; search: string }) {
  if (path === "/") return location.pathname === "/";
  return (
    location.pathname === path ||
    location.pathname.startsWith(`${path}/`) ||
    (EXTRA_PREFIXES[path] ?? []).some((p) => location.pathname.startsWith(p))
  );
}
```

`DomainBar.tsx`, `BottomNav.tsx`, `CommandPalette.tsx` : remplacer chaque `t(domain.labelKey)` par
`t(domainLabelKey(domain, profile))` (import depuis `../../auth/capabilities`). Dans `BottomNav.tsx` :
`const FIXED_IDS = ["home", "create", "data"] as const;`. Garder l'entrée verrouillée de
`DomainBar` telle que livrée par ETL (j06-010) : seul son libellé change.

i18n — dans `catalog.fr.ts`, remplacer les clés `domain.catalog|maps|apps|automation|analytics|tasks`
par :

```ts
  "domain.home": "Accueil",
  "domain.create": "Créer",
  "domain.data": "Données",
  "domain.settings": "Paramètres",
  "domain.admin": "Administration",
```

et dans `en/core.ts` : `"domain.home": "Home"`, `"domain.create": "Create"`, `"domain.data": "Data"`,
`"domain.settings": "Settings"`, `"domain.admin": "Administration"`.
Vérifier qu'aucune autre référence aux clés retirées ne subsiste :
`grep -rn "domain\.\(catalog\|maps\|apps\|automation\|analytics\|tasks\)" shell/src`.

- [ ] **Step 4 : Tests périmés.** Lancer
`cd shell && npx vitest run src/auth/capabilities.test.ts src/shell/chrome/DomainBar.test.tsx src/shell/chrome/BottomNav.test.tsx src/ui/kit/CommandPalette.test.tsx`.
Chaque cas qui cite un id retiré (`maps`, `apps`, `automation`, `analytics`, `tasks`, `catalog`) ou
un chemin `/?type=…` est **réécrit** sur le modèle de `navigationSpaces.test.ts` (même profil, ids
nouveaux) ; les cas d'actif multi-`?type=` deviennent sans objet et sont supprimés. Plus aucun
domaine ne porte de capacité : le cas « entrée verrouillée » de `DomainBar.test.tsx` est remplacé
par (1) un test qui vérifie que `navigableDomains` ne renvoie jamais `locked` aujourd'hui et (2) un
test qui couvre le rendu `locked` de `DomainBar` en lui fournissant un `DomainDef` ad hoc via
`vi.mock("../../auth/capabilities")` (le mécanisme de verrou reste utile aux capacités futures).

- [ ] **Step 5 : Falsification** — remettre temporairement `{ id: "maps", labelKey: "domain.create" }`
dans `DOMAINS` : `navigationSpaces.test.ts` doit échouer (ids). Retirer.

- [ ] **Step 6 : Vert** — les 5 fichiers de test ci-dessus passent ; `cd shell && npm run lint`.

- [ ] **Step 7 : Commit**

```bash
git add shell/src/auth/capabilities.ts shell/src/auth/navigationSpaces.test.ts shell/src/auth/capabilities.test.ts \
  shell/src/shell/chrome/domainRoutes.ts shell/src/shell/chrome/DomainBar.tsx shell/src/shell/chrome/DomainBar.test.tsx \
  shell/src/shell/chrome/BottomNav.tsx shell/src/shell/chrome/BottomNav.test.tsx \
  shell/src/ui/kit/CommandPalette.tsx shell/src/ui/kit/CommandPalette.test.tsx \
  shell/src/i18n/catalog.fr.ts shell/src/i18n/en/core.ts
git commit -m "feat(shell): navigation en quatre espaces distincts (UX-01)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2 : Accueil à onglets (Tout / Vues / Rapports), « Activité » sous Administration, redirections

**Constats :** UX-01 (listes en double `/bookmarks`, `/reports`), UX-11 (« Tâches » ouvre la page
d'usage, SQL Lab atteignable seulement par un lien conditionnel).

**Files :**
- Create : `shell/src/pages/catalog/CatalogTabs.tsx`, `shell/src/pages/catalog/CatalogTabs.test.tsx`
- Modify : `shell/src/shell/routes.tsx:111-131,244-253,281,292,388-395` (`CatalogRoute`, retrait de
  `BookmarksRoute`/`ReportsRoute`, redirections, route `/activity`)
- Modify : `shell/src/pages/CatalogPage.tsx:199-215` (liens `/reports`, `/bookmarks`, `/analytics/sql`
  retirés du volet de filtre ; prop `tabs`)
- Modify : `shell/src/shell/RouteTitle.tsx:12,20,33`, `shell/src/shell/routeReachability.test.ts:22-38`
- Modify : `shell/src/pages/UsagePage.tsx:131` (titre « Activité »), `shell/src/shell/chrome/SettingsNav.tsx` + `SettingsNav.test.tsx` (entrée `/activity`)
- Modify : `shell/src/i18n/domains/misc.ts`, `shell/src/i18n/en/misc.ts`, `shell/src/i18n/catalog.fr.ts`, `shell/src/i18n/en/core.ts`
- Modify : `docs/revue/inventaire-fonctionnalites.jsonl` (entrées dont `surfaces.shell` cite `/tasks`)

**Interfaces :**
- Produit : `CatalogTabs({ active }: { active: CatalogTabId })`, `type CatalogTabId = "all" | "views" | "reports"` ;
  `CatalogPage` accepte une prop optionnelle `tabs?: React.ReactNode` rendue en tête de la colonne
  centrale. URL : `/?tab=views`, `/?tab=reports`. Redirections permanentes côté client :
  `/bookmarks → /?tab=views`, `/reports → /?tab=reports`, `/tasks → /activity`.

- [ ] **Step 1 : Test rouge** — `CatalogTabs.test.tsx` :

```tsx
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
```

Ajouter à `shell/src/shell/routes.test.tsx` (patron existant du fichier : rendu de
`createAppRouter({ initialEntries })` avec le harnais déjà défini en tête de fichier) trois cas :

```tsx
test.each([
  ["/bookmarks", "/", "?tab=views"],
  ["/reports", "/", "?tab=reports"],
  ["/tasks", "/activity", ""],
])("%s redirige vers %s%s", async (from, pathname, search) => {
  const router = createAppRouter({ initialEntries: [from] });
  renderWithProviders(<RouterProvider router={router} />);
  await waitFor(() => {
    expect(router.state.location.pathname).toBe(pathname);
    expect(router.state.location.search).toBe(search);
  });
});
```

(`renderWithProviders` : utiliser le nom réel du harnais de `routes.test.tsx`, à lire en tête du
fichier ; importer `RouterProvider` depuis `react-router-dom` et `waitFor` depuis
`@testing-library/react` s'ils n'y sont pas.)

- [ ] **Step 2 : Constater l'échec** — `cd shell && npx vitest run src/pages/catalog/CatalogTabs.test.tsx src/shell/routes.test.tsx`.

- [ ] **Step 3 : Implémentation** — `CatalogTabs.tsx` :

```tsx
// SPDX-License-Identifier: Apache-2.0
import { Link } from "react-router-dom";
import { t, type MessageKey } from "../../i18n";
import "../../i18n/domains/misc";

export type CatalogTabId = "all" | "views" | "reports";

const TABS: { id: CatalogTabId; to: string; label: MessageKey }[] = [
  { id: "all", to: "/", label: "catalogTabs.all" },
  { id: "views", to: "/?tab=views", label: "catalogTabs.views" },
  { id: "reports", to: "/?tab=reports", label: "catalogTabs.reports" },
];

export function CatalogTabs({ active }: { active: CatalogTabId }) {
  return (
    <nav aria-label={t("catalogTabs.label")} className="mb-3 flex gap-1 border-b border-rule">
      {TABS.map((tab) => (
        <Link
          key={tab.id}
          to={tab.to}
          aria-current={tab.id === active ? "page" : undefined}
          className={
            tab.id === active
              ? "border-b-2 border-accent px-3 py-2 text-sm font-semibold text-ink"
              : "px-3 py-2 text-sm text-ink-2 hover:text-ink"
          }
        >
          {t(tab.label)}
        </Link>
      ))}
    </nav>
  );
}
```

Clés i18n (`domains/misc.ts` / `en/misc.ts`) : `catalogTabs.label` « Sections du catalogue » /
« Catalog sections », `catalogTabs.all` « Tout » / « All », `catalogTabs.views` « Vues » / « Views »,
`catalogTabs.reports` « Rapports » / « Reports » ; `docTitle.activity` « Activité » / « Activity »,
`usage.activityTitle` « Activité » / « Activity », `extensions.linkActivity` « Activité » / « Activity »
(`domains/admin.ts` / `en/admin.ts`, à côté des autres `extensions.link*`).

**Activité n'est pas un espace** (décision Tanguy, 2026-12-06) : `SettingsNav.tsx` gagne, après
`/settings`, `{ to: "/activity", labelKey: "extensions.linkActivity", privilege: "tasks.view" }` ;
`UsagePage` affiche `SettingsNav` dans sa colonne de navigation comme les pages admin ; la cloche de
notifications continue de pointer vers `/activity` ; `isDomainActive("/settings", …)` couvre `/activity`
(T1). Test dans `SettingsNav.test.tsx` : le lien « Activité » est visible avec `tasks.view`, masqué sans.

`routes.tsx` : supprimer `BookmarksRoute` et `ReportsRoute`, remplacer `CatalogRoute` par :

```tsx
function CatalogRoute() {
  const [params] = useSearchParams();
  const raw = params.get("tab");
  const tab: CatalogTabId = raw === "views" || raw === "reports" ? raw : "all";
  const fixedType = tab === "views" ? "bookmark" : tab === "reports" ? "report" : undefined;
  const { onOpenItem, openError } = useOpenItem();
  const errorKey =
    tab === "views" ? "routes.openBookmarkError" : tab === "reports" ? "routes.openReportError" : "routes.openItemError";
  return (
    <CatalogPage
      key={tab}
      onOpenItem={onOpenItem}
      fixedType={fixedType}
      tabs={<CatalogTabs active={tab} />}
      openError={openError ? t(errorKey) : undefined}
    />
  );
}
```

et dans `routeElements()` :

```tsx
        <Route path="/bookmarks" element={<Navigate to="/?tab=views" replace />} />
        <Route path="/reports" element={<Navigate to="/?tab=reports" replace />} />
        <Route path="/tasks" element={<Navigate to="/activity" replace />} />
        <Route
          path="/activity"
          element={
            <RequirePrivilege privilege="tasks.view" deniedMessage={t("routes.tasksOnly")}>
              <UsagePage />
            </RequirePrivilege>
          }
        />
```

(retirer l'ancien bloc `path="/tasks"` ; importer `Navigate`, `useSearchParams` de
`react-router-dom`, `CatalogTabs`/`CatalogTabId` de `../pages/catalog/CatalogTabs`.)

`CatalogPage.tsx` : ajouter `tabs?: React.ReactNode` aux props, le rendre comme premier enfant du
contenu de la colonne `work` (avant le bloc des résultats) ; supprimer les trois blocs
`{type === "pipeline" && !fixedType && (<Link to="/reports">…)}`,
`{type === "bookmark" && !fixedType && (<Link to="/bookmarks">…)}` et
`{type === "bookmark" && … && (<Link to="/analytics/sql">…)}` (lignes 199-215) ; SQL Lab devient
une action de l'espace Données (T4). Supprimer les clés i18n devenues orphelines
(`catalog.scheduledReportsLink`, `catalog.bookmarksLink`, `catalog.sqlLabLink`) en fr et en.

`RouteTitle.tsx` : remplacer `["/tasks", "docTitle.tasks"]` par `["/activity", "docTitle.activity"]`
(les entrées `/bookmarks` et `/reports` restent : la redirection est instantanée mais le titre ne
doit pas être vide). `UsagePage.tsx:131` : le `PageTitle` affiche `t("usage.activityTitle")` ; le
sous-titre existant (`usage.tenantTasks`/`usage.myTasks`) passe en `<p className="text-sm text-ink-2">`
sous le titre. `routeReachability.test.ts` : ajouter `"/bookmarks"`, `"/reports"`, `"/tasks"` à
`DEEP_LINK_ONLY_ROUTES` avec le commentaire `// redirections d'anciennes URL (v0.5-F)`.

Inventaire : dans `docs/revue/inventaire-fonctionnalites.jsonl`, remplacer `"/tasks"` par
`"/activity"` dans les `surfaces.shell` qui le citent (`grep -n '"/tasks"' docs/revue/inventaire-fonctionnalites.jsonl`).

- [ ] **Step 4 : Falsification** — retirer `replace` puis la route `/tasks` : le cas
`/tasks redirige vers /activity` doit échouer. Remettre.

- [ ] **Step 5 : Vert** — `cd shell && npx vitest run src/pages/catalog/CatalogTabs.test.tsx src/shell/routes.test.tsx src/shell/routeReachability.test.ts src/pages/CatalogPage.test.tsx src/pages/UsagePage.test.tsx`
(adapter dans `CatalogPage.test.tsx`/`UsagePage.test.tsx` les seules assertions qui cherchaient
les liens retirés ou l'ancien titre).

- [ ] **Step 6 : Commit**

```bash
git add shell/src/pages/catalog/ shell/src/shell/routes.tsx shell/src/shell/routes.test.tsx \
  shell/src/pages/CatalogPage.tsx shell/src/pages/CatalogPage.test.tsx shell/src/shell/RouteTitle.tsx \
  shell/src/shell/routeReachability.test.ts shell/src/pages/UsagePage.tsx shell/src/pages/UsagePage.test.tsx \
  shell/src/shell/chrome/SettingsNav.tsx shell/src/shell/chrome/SettingsNav.test.tsx \
  shell/src/shell/chrome/SettingsNav.tsx shell/src/shell/chrome/SettingsNav.test.tsx \
  shell/src/i18n/ docs/revue/inventaire-fonctionnalites.jsonl
git commit -m "feat(shell): Accueil à onglets Vues/Rapports, Tâches devient Activité sous Administration (UX-01, UX-11)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3 : un seul type visible « App » (app + dashboard + site), filtre multi-type

**Constats :** UX-09 (trois portes vers le même objet). Décision § 6 « UX » : un seul type visible,
kinds conservés en interne pour l'API et le MCP.

**Files :**
- Modify : `core/app/items/routes.py:79-113` (`type` accepte une liste séparée par des virgules)
- Create : `core/tests/test_items_type_list.py`
- Modify : `shell/src/api/resourceTypes.ts` (libellés, `CATALOG_TYPE_FILTERS`)
- Modify : `shell/src/api/types.ts` (`ResourceTypeFilter`), `shell/src/api/domains/items.ts`
  (`listItems` : `"apps"` → `type=app,dashboard,site`)
- Modify : `shell/src/pages/CatalogPage.tsx:70-76,186-197` (filtre)
- Create : `shell/src/api/resourceTypes.test.ts`

**Interfaces :**
- Produit (cœur) : `GET /v1/items?type=app,dashboard,site` (liste de types, contrat de `type`
  inchangé pour une valeur seule). Aucune nouvelle route.
- Produit (shell) : `type ResourceTypeFilter = ResourceType | "apps"` ; `APP_KINDS = ["app", "dashboard", "site"] as const` ;
  `CATALOG_TYPE_FILTERS: { value: ResourceTypeFilter; label: string }[]` ;
  `RESOURCE_TYPE_LABELS.dashboard === RESOURCE_TYPE_LABELS.site === RESOURCE_TYPE_LABELS.app`.

- [ ] **Step 1 : Test rouge cœur** — `core/tests/test_items_type_list.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""UX-09 : le type visible « App » couvre app, dashboard et site (filtre multi-type)."""

from fastapi.testclient import TestClient

from app import db
from app.auth.dependency import get_current_user
from app.db import make_engine, make_session_factory, request_scoped_session
from app.items import repository as items_repo
from app.main import create_app
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user


def test_type_accepts_a_comma_separated_list(core_db):
    factory = make_session_factory(make_engine(core_db))
    with factory() as s:
        tenant = get_or_create_default_tenant(s)
        alice = get_or_create_user(
            s, tenant_id=tenant.id, oidc_sub="alice", username="alice", email=None,
            first_name="", last_name="", bootstrap_admin=True,
        )
        for kind in ("app", "dashboard", "site", "map"):
            items_repo.create_item(
                s, tenant_id=tenant.id, owner_id=alice.id, resource_type=kind, title=kind,
                **({"slug": "mon-site"} if kind == "site" else {}),
            )
        s.commit()
    app = create_app()

    def override_session():
        with request_scoped_session(factory) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    app.dependency_overrides[get_current_user] = lambda: alice
    client = TestClient(app)
    body = client.get("/v1/items", params={"type": "app,dashboard,site", "pageSize": 50}).json()
    assert sorted(i["resourceType"] for i in body["items"]) == ["app", "dashboard", "site"]
    single = client.get("/v1/items", params={"type": "map"}).json()
    assert [i["resourceType"] for i in single["items"]] == ["map"]
```

Vérifier la signature réelle d'`items_repo.create_item` (paramètre `slug` pour un site,
`repository.py:223-250`) et ajuster l'appel si elle diffère (piège n°3).

- [ ] **Step 2 : Constater l'échec** — commande cœur type sur `tests/test_items_type_list.py` :
la liste renvoie 0 élément.

- [ ] **Step 3 : Implémentation cœur** — dans `list_items` (`items/routes.py`), avant l'appel au
repository :

```python
    # UX-09 : « App » visible = app + dashboard + site ; le repository accepte déjà un tuple.
    resource_type: str | tuple[str, ...] | None = (
        tuple(t for t in type.split(",") if t) if type and "," in type else type
    )
```

et passer `resource_type=resource_type`. Régénérer OpenAPI + types TS (incantation `CLAUDE.md`) :
diff attendu nul sur le schéma (le paramètre reste une chaîne) ; le confirmer.

- [ ] **Step 4 : Test rouge shell** — `shell/src/api/resourceTypes.test.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
import { expect, test } from "vitest";
import { CATALOG_TYPE_FILTERS, RESOURCE_TYPE_LABELS } from "./resourceTypes";

test("app, dashboard et site portent le même libellé visible « App »", () => {
  expect(RESOURCE_TYPE_LABELS.dashboard).toBe(RESOURCE_TYPE_LABELS.app);
  expect(RESOURCE_TYPE_LABELS.site).toBe(RESOURCE_TYPE_LABELS.app);
});

test("le filtre du catalogue propose « App » une seule fois et aucun kind interne d'app", () => {
  const values = CATALOG_TYPE_FILTERS.map((f) => f.value);
  expect(values[0]).toBe("apps");
  expect(values).not.toContain("dashboard");
  expect(values).not.toContain("site");
  expect(values).not.toContain("app");
});
```

- [ ] **Step 5 : Implémentation shell.** `resourceTypes.ts` :

```ts
// UX-09 (§ 6 « UX ») : un seul type visible « App » ; dashboard et site restent des kinds
// internes (API, MCP), distingués seulement par leur gabarit.
export const RESOURCE_TYPE_LABELS: Record<ResourceType, string> = {
  app: t("resourceType.app"),
  dashboard: t("resourceType.app"),
  site: t("resourceType.app"),
  map: t("resourceType.map"),
  dataset: t("resourceType.dataset"),
  bookmark: t("resourceType.bookmark"),
  pipeline: t("resourceType.pipeline"),
  alert: t("resourceType.alert"),
  report: t("resourceType.report"),
  tileset3d: t("resourceType.tileset3d"),
  terrain3d: t("resourceType.terrain3d"),
  raster: t("resourceType.raster"),
  external: t("resourceType.external"),
};

export const APP_KINDS = ["app", "dashboard", "site"] as const;

export const CATALOG_TYPE_FILTERS: { value: ResourceTypeFilter; label: string }[] = [
  { value: "apps", label: t("resourceType.app") },
  ...(["map", "dataset", "bookmark", "pipeline", "alert", "report", "tileset3d", "terrain3d", "raster", "external"] as const).map(
    (value) => ({ value, label: RESOURCE_TYPE_LABELS[value] }),
  ),
];
```

(conserver `RESOURCE_TYPE_ORDER`, encore lu par `CatalogPage` pour valider `?type=` ; vérifier que
`resourceType.app` vaut « App » en fr et en, sinon le corriger dans le catalogue i18n.)
`types.ts` : `export type ResourceTypeFilter = ResourceType | "apps";` et typer le paramètre `type`
de `listItems` en `ResourceTypeFilter`. `domains/items.ts`, dans `listItems` à l'endroit où `type`
est posé dans la query : `q.set("type", params.type === "apps" ? APP_KINDS.join(",") : params.type)`.
`CatalogPage.tsx` : l'état `type` devient `ResourceTypeFilter | ""` ; la validation de `?type=`
accepte `"apps"` en plus de `RESOURCE_TYPE_ORDER` ; le `<NativeSelect>` du filtre itère
`CATALOG_TYPE_FILTERS` (`value`/`label`). Un ancien lien `?type=dashboard` reste accepté.

- [ ] **Step 6 : Falsification** — remettre `dashboard: t("resourceType.dashboard")` : le premier
test shell échoue. Remettre.

- [ ] **Step 7 : Vert** — commande cœur sur `tests/test_items_type_list.py tests/test_items_routes.py` ;
`cd shell && npx vitest run src/api/resourceTypes.test.ts src/pages/CatalogPage.test.tsx src/api/itemClient.test.ts`.

- [ ] **Step 8 : Commit**

```bash
git add core/app/items/routes.py core/tests/test_items_type_list.py shell/src/api/resourceTypes.ts \
  shell/src/api/resourceTypes.test.ts shell/src/api/types.ts shell/src/api/domains/items.ts \
  shell/src/pages/CatalogPage.tsx shell/src/pages/CatalogPage.test.tsx
git commit -m "feat: un seul type visible App, filtre multi-type sur /items (UX-09)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4 : espace « Données »

**Constats :** UX-01 (Données/Automatisation/Analytique sans écran propre), UX-11 (SQL Lab).

**Files :**
- Create : `shell/src/pages/DataPage.tsx`, `shell/src/pages/DataPage.test.tsx`
- Modify : `shell/src/shell/routes.tsx` (route `/data`, chunk lazy), `shell/src/shell/RouteTitle.tsx`
- Modify : `shell/src/i18n/domains/misc.ts`, `shell/src/i18n/en/misc.ts`
- Modify : `docs/revue/inventaire-fonctionnalites.jsonl` (surface shell `/data`)

**Interfaces :**
- Consomme : `CatalogPage` (`fixedType`, `tabs`, T2), `useMe()`, `useInstanceInfo()`, `useOpenItem()`.
- Produit : route `/data?tab=datasets|pipelines|alerts` ; `DataPage()` ; actions « Importer »
  (déclenche `#import-file-trigger`, posé en T13), « Nouveau pipeline » (`/pipelines/new`, si
  `automation.manage` et `etlEnabled`), « SQL Lab » (`/analytics/sql`, si
  `analytics.sql_lab.access`), « Données d'exemple » (`/create#samples`, T7).

- [ ] **Step 1 : Test rouge** — `DataPage.test.tsx` (harnais : celui de `ItemActions.test.tsx`
— `QueryClientProvider` + `ItemClientProvider` + `createItemClient({ coreUrl: "https://core.test", getToken: () => "t" })` —
et MSW) :

```tsx
// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { MemoryRouter } from "react-router-dom";
import { expect, test } from "vitest";
import { createItemClient } from "../api/itemClient";
import { ItemClientProvider } from "../api/ItemClientProvider";
import { server } from "../test/msw/server";
import { DataPage } from "./DataPage";

function renderAt(path: string, privileges: string[]) {
  server.use(
    http.get("https://core.test/v1/me", () =>
      HttpResponse.json({ username: "u", privileges, roleId: "r", isAdmin: false }),
    ),
    http.get("https://core.test/v1/instance", () => HttpResponse.json({ etlEnabled: true })),
    http.get("https://core.test/v1/items", () => HttpResponse.json({ items: [], total: 0 })),
  );
  const client = createItemClient({ coreUrl: "https://core.test", getToken: () => "t" });
  render(
    <MemoryRouter initialEntries={[path]}>
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <ItemClientProvider client={client}>
          <DataPage />
        </ItemClientProvider>
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

test("titre propre, onglets et actions selon les privilèges", async () => {
  renderAt("/data", ["data.view", "data.manage", "automation.manage", "analytics.sql_lab.access"]);
  expect(await screen.findByRole("heading", { level: 1, name: "Données" })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Jeux de données" })).toHaveAttribute("aria-current", "page");
  expect(screen.getByRole("link", { name: "Pipelines" })).toHaveAttribute("href", "/data?tab=pipelines");
  expect(await screen.findByRole("link", { name: "SQL Lab" })).toHaveAttribute("href", "/analytics/sql");
  expect(screen.getByRole("link", { name: "Nouveau pipeline" })).toHaveAttribute("href", "/pipelines/new");
});

test("sans SQL Lab ni automatisation, les actions correspondantes sont absentes", async () => {
  renderAt("/data?tab=alerts", ["data.view"]);
  expect(await screen.findByRole("heading", { level: 1, name: "Données" })).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "SQL Lab" })).toBeNull();
  expect(screen.queryByRole("link", { name: "Nouveau pipeline" })).toBeNull();
});
```

Vérifier la forme réelle de la réponse `/v1/me` attendue par `useMe()` dans
`shell/src/test/msw/handlers.ts` et l'aligner (piège n°3).

- [ ] **Step 2 : Constater l'échec** — `cd shell && npx vitest run src/pages/DataPage.test.tsx`.

- [ ] **Step 3 : Implémentation** — `DataPage.tsx` :

```tsx
// SPDX-License-Identifier: Apache-2.0
// UX-01 : espace Données — jeux de données, pipelines (et requêtes visuelles), alertes,
// avec les actions qui créent ou interrogent des données. Chaque onglet réutilise le
// catalogue à type fixe (un seul composant de liste dans le shell).
import { Link, useSearchParams } from "react-router-dom";
import { useInstanceInfo, useMe } from "../api/hooks";
import type { ResourceType } from "../api/types";
import { t, type MessageKey } from "../i18n";
import { PageTitle } from "../ui/kit/PageTitle";
import { useOpenItem } from "../shell/useOpenItem";
import { CatalogPage } from "./CatalogPage";
import "../i18n/domains/misc";

type DataTab = "datasets" | "pipelines" | "alerts";
const TABS: { id: DataTab; type: ResourceType; label: MessageKey }[] = [
  { id: "datasets", type: "dataset", label: "dataPage.tabDatasets" },
  { id: "pipelines", type: "pipeline", label: "dataPage.tabPipelines" },
  { id: "alerts", type: "alert", label: "dataPage.tabAlerts" },
];

export function DataPage() {
  const [params] = useSearchParams();
  const tab: DataTab = (TABS.find((x) => x.id === params.get("tab"))?.id ?? "datasets");
  const privileges = useMe().data?.privileges ?? [];
  const etlEnabled = useInstanceInfo().data?.etlEnabled === true;
  const { onOpenItem, openError } = useOpenItem();
  const action = "rounded-md border border-rule px-3 py-1.5 text-sm text-ink hover:bg-sunken";
  return (
    <div className="flex flex-1 flex-col">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <PageTitle>{t("domain.data")}</PageTitle>
        <div className="flex flex-wrap gap-2">
          {privileges.includes("data.manage") && (
            <button
              type="button"
              className={action}
              onClick={() => document.getElementById("import-file-trigger")?.click()}
            >
              {t("dataPage.import")}
            </button>
          )}
          {privileges.includes("automation.manage") && etlEnabled && (
            <Link to="/pipelines/new" className={action}>
              {t("dataPage.newPipeline")}
            </Link>
          )}
          {privileges.includes("analytics.sql_lab.access") && (
            <Link to="/analytics/sql" className={action}>
              {t("dataPage.sqlLab")}
            </Link>
          )}
          {privileges.includes("data.manage") && (
            <Link to="/create#samples" className={action}>
              {t("dataPage.samples")}
            </Link>
          )}
        </div>
      </div>
      <CatalogPage
        key={tab}
        fixedType={TABS.find((x) => x.id === tab)!.type}
        onOpenItem={onOpenItem}
        openError={openError ? t("routes.openItemError") : undefined}
        tabs={
          <nav aria-label={t("dataPage.tabsLabel")} className="mb-3 flex gap-1 border-b border-rule">
            {TABS.map((x) => (
              <Link
                key={x.id}
                to={x.id === "datasets" ? "/data" : `/data?tab=${x.id}`}
                aria-current={x.id === tab ? "page" : undefined}
                className={
                  x.id === tab
                    ? "border-b-2 border-accent px-3 py-2 text-sm font-semibold text-ink"
                    : "px-3 py-2 text-sm text-ink-2 hover:text-ink"
                }
              >
                {t(x.label)}
              </Link>
            ))}
          </nav>
        }
      />
    </div>
  );
}
```

`CatalogPage` porte déjà un `-m-6` sur sa racine : si l'en-tête de `DataPage` est recouvert,
remplacer la racine de `DataPage` par `<div className="-m-6 flex flex-1 flex-col"><div className="px-6 pt-6">…en-tête…</div>`
et passer à `CatalogPage` une prop `embedded` qui retire son `-m-6` (une ligne :
`className={embedded ? "flex flex-1 flex-col overflow-hidden" : "-m-6 flex flex-1 flex-col overflow-hidden"}`).
Vérifier visuellement par le test E2E de T21 (pas d'exécution de stack ici).

Route (`routes.tsx`, dans le layout protégé, `DataPage` en `lazy()` comme les autres pages) :

```tsx
        <Route
          path="/data"
          element={
            <RequirePrivilege privilege="data.view" deniedMessage={t("routes.dataOnly")}>
              <DataPage />
            </RequirePrivilege>
          }
        />
```

`RouteTitle.tsx` : `["/data", "docTitle.data"]`. Clés i18n fr/en : `dataPage.tabDatasets`
« Jeux de données » / « Datasets », `dataPage.tabPipelines` « Pipelines » / « Pipelines »,
`dataPage.tabAlerts` « Alertes » / « Alerts », `dataPage.tabsLabel` « Sections des données » /
« Data sections », `dataPage.import` « Importer » / « Import », `dataPage.newPipeline`
« Nouveau pipeline » / « New pipeline », `dataPage.sqlLab` « SQL Lab » / « SQL Lab »,
`dataPage.samples` « Données d'exemple » / « Sample data », `docTitle.data` « Données » / « Data »,
`routes.dataOnly` « Réservé aux comptes qui consultent les données. » / « Reserved to accounts that can view data. ».

Inventaire : ajouter `"/data"` aux `surfaces.shell` de l'entrée « Catalogue » existante
(`grep -n '"shell": \["/"' docs/revue/inventaire-fonctionnalites.jsonl` pour la trouver), avec
`note_sp42` « Espace Données (v0.5-F, UX-01) ».

- [ ] **Step 4 : Falsification** — retirer la garde `privileges.includes("analytics.sql_lab.access")`
(lien toujours rendu) : le second test échoue. Remettre.

- [ ] **Step 5 : Vert** — `cd shell && npx vitest run src/pages/DataPage.test.tsx src/shell/routeReachability.test.ts`.

- [ ] **Step 6 : Commit**

```bash
git add shell/src/pages/DataPage.tsx shell/src/pages/DataPage.test.tsx shell/src/pages/CatalogPage.tsx \
  shell/src/shell/routes.tsx shell/src/shell/RouteTitle.tsx shell/src/i18n/ docs/revue/inventaire-fonctionnalites.jsonl
git commit -m "feat(shell): espace Données (jeux de données, pipelines, alertes, SQL Lab) (UX-01)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 5 : jeux de données d'exemple chargeables depuis l'UI (module `app.starter`, migration 0250)

**Constats :** UX-05 (le seed est une commande CLI ; `sql/init.sql` crée des tables **vides**
`incidents`/`points_interet` : il n'existe aujourd'hui aucune donnée d'exemple réelle).

**Décision de conception (à consigner dans le commit) :** 3 jeux **fictifs, générés de façon
déterministe** par un script versionné (pas de téléchargement, pas de licence tierce : Apache-2.0
comme le dépôt), chargés par l'importeur existant `run_import` (même chemin qu'un import
utilisateur : table `ingest_*`, collection, item carte auto-cadré). La question « données
françaises ouvertes réelles (BAN, ADMIN EXPRESS) » reste ouverte (§ Écarts).

**Files :**
- Create : `core/scripts/build_samples.py`, `core/app/starter/__init__.py`, `core/app/starter/models.py`,
  `core/app/starter/samples.py`, `core/app/starter/schemas.py`, `core/app/starter/routes.py`,
  `core/app/starter/data/{communes,incidents,chantiers}.geojson` (sortie du script)
- Create : `core/alembic/versions/0250_sample_datasets.py`, `core/tests/test_starter_samples.py`,
  `core/tests/test_migration_0250.py`
- Modify : `core/app/main.py` (un `include_router` à côté de `configs_routes`, l. ~592),
  `core/app/db.py:135-170` (import du modèle), `core/pyproject.toml` (couche `app.starter` juste
  au-dessus de `"app.ingestion"`), `core/app/compliance/purge.py:328` (une ligne)
- Create : `shell/src/api/domains/starter.ts`, `shell/src/api/domains/starter.hooks.ts`, `shell/src/api/domains/starter.test.ts`
- Modify : `shell/src/api/types.ts` (types + méthodes de l'interface `ItemClient`), `shell/src/api/itemClient.ts`
  (un spread), `shell/src/api/hooks.ts` (un `export *`), `shell/src/staticExport/StaticItemClient.ts`,
  `shell/src/desktop/DesktopItemClient.ts` (stubs `unsupported()`, sauf si v0.5-G a déjà livré le repli unique)
- Modify : `docs/revue/inventaire-fonctionnalites.jsonl` (entrée nouvelle)

**Interfaces :**
- Produit (cœur) : `class SampleDataset(Base)` (table `sample_datasets` : `id`, `tenant_id`,
  `sample_id`, `collection_id` FK `collections.id` ON DELETE CASCADE, `map_item_id` FK `items.id`
  ON DELETE CASCADE nullable, `loaded_by`, `created_at` ; unique `(tenant_id, sample_id)`) ;
  `SAMPLES: dict[str, SampleDef]` (`communes`, `incidents`, `chantiers`) ;
  `list_samples(session, *, tenant_id: str) -> list[SampleInfo]` ;
  `load_sample(session, *, user: User, sample_id: str) -> LoadedSample` (idempotent par tenant) ;
  `GET /v1/samples` → `list[SampleInfo]` ; `POST /v1/samples/{sample_id}/load` → `LoadedSample`
  (garde `data.manage`, audit `sample.load`).
- `SampleInfo = {id, title, description, geometryType, featureCount, loaded: bool}` ;
  `LoadedSample = {sampleId, collectionId, mapItemId: str | None}`.
- Produit (shell) : `ItemClient.listSamples(): Promise<SampleInfo[]>`,
  `ItemClient.loadSample(sampleId: string): Promise<LoadedSample>` ; hooks `useSamples()`,
  `useLoadSample()` (invalide `["items"]` et `["samples"]`).
- Consomme : `run_import(...)` (`app/ingestion/importer.py:374`), `write_audit`, `require_privilege`,
  `ApiError`/`ErrorCode` (v03-b T7), fixture `core_db` (v03-b T9).

- [ ] **Step 1 : Générateur déterministe** — `core/scripts/build_samples.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""UX-05 : génère les jeux d'exemple FICTIFS de app/starter/data (aucune donnée réelle).

Déterministe (graine fixe) : `test_starter_samples.py` vérifie que les fichiers versionnés sont
exactement la sortie de ce script. Régénérer : `cd core && uv run python -m scripts.build_samples`.
"""

import json
import math
import random
from datetime import date, timedelta
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "app" / "starter" / "data"
WEST, SOUTH, STEP = 4.70, 45.65, 0.05  # emprise fictive (vallée du Rhône), 6 x 6 cellules
SECTORS = ["Val-Nord", "Val-Centre", "Val-Sud"]


def _hexagon(cx: float, cy: float, r: float) -> list[list[float]]:
    ring = [
        [round(cx + r * math.cos(math.radians(60 * k)), 6), round(cy + r * 0.7 * math.sin(math.radians(60 * k)), 6)]
        for k in range(6)
    ]
    return [*ring, ring[0]]


def _fc(features: list[dict]) -> dict:
    return {"type": "FeatureCollection", "features": features}


def communes(rng: random.Random) -> dict:
    features = []
    for row in range(6):
        for col in range(6):
            n = row * 6 + col + 1
            population = rng.randint(800, 42000)
            features.append({
                "type": "Feature",
                "properties": {
                    "nom": f"Commune {n:02d}",
                    "departement": SECTORS[col // 2],
                    "population": population,
                    "superficie_km2": round(rng.uniform(4, 30), 1),
                    "budget_eur": population * rng.randint(900, 1400),
                },
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [_hexagon(WEST + col * STEP + STEP / 2, SOUTH + row * STEP + STEP / 2, STEP / 2)],
                },
            })
    return _fc(features)


def _point(rng: random.Random) -> dict:
    return {
        "type": "Point",
        "coordinates": [round(rng.uniform(WEST, WEST + 6 * STEP), 6), round(rng.uniform(SOUTH, SOUTH + 6 * STEP), 6)],
    }


def incidents(rng: random.Random, n: int = 240) -> dict:
    labels = {"voirie": "Nid-de-poule", "eclairage": "Lampadaire éteint", "proprete": "Dépôt sauvage", "espaces_verts": "Arbre tombé"}
    features = []
    for i in range(1, n + 1):
        categorie = rng.choice(sorted(labels))
        features.append({
            "type": "Feature",
            "properties": {
                "titre": f"{labels[categorie]} n°{i}",
                "categorie": categorie,
                "statut": rng.choices(["ouvert", "en_cours", "clos"], weights=[3, 2, 5])[0],
                "date_signalement": (date(2026, 1, 1) + timedelta(days=rng.randint(0, 330))).isoformat(),
                "cout_eur": rng.randint(50, 8000),
            },
            "geometry": _point(rng),
        })
    return _fc(features)


def chantiers(rng: random.Random, n: int = 60) -> dict:
    features = []
    for i in range(1, n + 1):
        statut = rng.choice(["prevu", "en_cours", "termine"])
        features.append({
            "type": "Feature",
            "properties": {
                "nom": f"Chantier {i:02d}",
                "statut": statut,
                "avancement_pct": {"prevu": 0, "termine": 100}.get(statut, rng.randint(5, 95)),
                "budget_eur": rng.randint(20, 900) * 1000,
                "date_debut": (date(2026, 1, 5) + timedelta(days=rng.randint(0, 300))).isoformat(),
            },
            "geometry": _point(rng),
        })
    return _fc(features)


def render() -> dict[str, str]:
    rng = random.Random(20261206)
    out = {}
    for name, build in (("communes", communes), ("incidents", incidents), ("chantiers", chantiers)):
        out[name] = json.dumps(build(rng), ensure_ascii=False, separators=(",", ":")) + "\n"
    return out


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, text in render().items():
        (OUT / f"{name}.geojson").write_text(text, encoding="utf-8")
        print(f"{name}.geojson : {len(text) // 1024} Ko")


if __name__ == "__main__":
    main()
```

Lancer `cd core && uv run python -m scripts.build_samples` (taille attendue < 150 Ko au total) ;
ajouter `core/app/starter/data/*.geojson` au paquet si `pyproject.toml` restreint les fichiers non
Python (vérifier `[tool.hatch…]`/`package-data` ; `builder_templates.json` sert de précédent).

- [ ] **Step 2 : Tests rouges** — `core/tests/test_starter_samples.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""UX-05 : jeux d'exemple chargés depuis l'UI, idempotents par tenant, gardés et audités."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import db
from app.audit.models import AuditLog
from app.auth.dependency import get_current_user
from app.collections.models import Collection
from app.db import make_engine, make_session_factory, request_scoped_session
from app.main import create_app
from app.starter.models import SampleDataset
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user
from scripts.build_samples import OUT, render

pytestmark = pytest.mark.postgis


def test_versioned_files_are_the_generator_output():
    for name, text in render().items():
        assert (OUT / f"{name}.geojson").read_text(encoding="utf-8") == text


@pytest.fixture()
def env(core_db):
    factory = make_session_factory(make_engine(core_db))
    with factory() as s:
        tenant = get_or_create_default_tenant(s)
        users = {
            name: get_or_create_user(
                s, tenant_id=tenant.id, oidc_sub=name, username=name, email=None,
                first_name="", last_name="", **kw,
            )
            for name, kw in (("creator", {"bootstrap_admin": True}), ("reader", {}))
        }
        s.commit()
    app = create_app()

    def override_session():
        with request_scoped_session(factory) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    client = TestClient(app)

    def as_user(name):
        app.dependency_overrides[get_current_user] = lambda: users[name]

    return client, as_user, factory


def test_list_then_load_is_idempotent_and_audited(env):
    client, as_user, factory = env
    as_user("creator")
    listed = client.get("/v1/samples").json()
    assert {s["id"] for s in listed} == {"communes", "incidents", "chantiers"}
    assert all(s["loaded"] is False for s in listed)

    first = client.post("/v1/samples/incidents/load")
    assert first.status_code == 200, first.text
    again = client.post("/v1/samples/incidents/load")
    assert again.json() == first.json()
    body = first.json()
    assert body["sampleId"] == "incidents" and body["mapItemId"]

    with factory() as s:
        col = s.get(Collection, body["collectionId"])
        assert col.feature_count == 240
        assert s.scalar(select(func.count()).select_from(SampleDataset)) == 1
        actions = s.scalars(select(AuditLog.action).where(AuditLog.object_type == "sample")).all()
        assert actions == ["sample.load"]
    assert {s["id"]: s["loaded"] for s in client.get("/v1/samples").json()}["incidents"] is True


def test_unknown_sample_is_404_and_reader_is_403(env):
    client, as_user, _ = env
    as_user("creator")
    assert client.post("/v1/samples/nope/load").status_code == 404
    as_user("reader")
    assert client.post("/v1/samples/incidents/load").status_code == 403
```

`core/tests/test_migration_0250.py` (patron de `test_migration_0048.py`, base jetable
`throwaway_database_url`) :

```python
# SPDX-License-Identifier: Apache-2.0
"""Migration 0250 (sample_datasets) sur base non vide, aller-retour (piège n°8)."""

import pytest
import sqlalchemy as sa

from alembic import command
from tests.test_migrations_p09 import _cfg, _scalar, _seed_base
from tests.test_migrations_p09 import throwaway_database_url as _throwaway

pytestmark = pytest.mark.postgis
throwaway_database_url = _throwaway
DOWN = "0230"  # = down_revision réel de 0250 : l'aligner sur le fichier de migration


def test_0250_round_trip_on_non_empty_database(throwaway_database_url):
    url = throwaway_database_url
    command.upgrade(_cfg(), DOWN)
    eng = sa.create_engine(url)
    with eng.begin() as conn:
        _seed_base(conn)
        conn.execute(sa.text(
            "INSERT INTO collections (id, tenant_id, owner_id, table_name, title, pk_column,"
            " geometry_column, geometry_type, srid, created_at, updated_at) "
            "VALUES ('c1','t1','u1','c1','C','id','geometry','Point',4326,now(),now())"
        ))
    eng.dispose()
    command.upgrade(_cfg(), "0250")
    eng = sa.create_engine(url)
    with eng.begin() as conn:
        conn.execute(sa.text(
            "INSERT INTO sample_datasets (id, tenant_id, sample_id, collection_id, loaded_by, created_at)"
            " VALUES ('s1','t1','incidents','c1','u1',now())"
        ))
    eng.dispose()
    assert _scalar(url, "SELECT count(*) FROM sample_datasets") == 1
    command.downgrade(_cfg(), DOWN)
    assert _scalar(url, "SELECT to_regclass('sample_datasets') IS NULL") is True
    assert _scalar(url, "SELECT count(*) FROM collections") == 1
    command.upgrade(_cfg(), "0250")
    assert _scalar(url, "SELECT count(*) FROM sample_datasets") == 0
```

- [ ] **Step 3 : Constater l'échec** — commande cœur type sur
`tests/test_starter_samples.py tests/test_migration_0250.py` : `ModuleNotFoundError: app.starter`.

- [ ] **Step 4 : Migration** — `core/alembic/versions/0250_sample_datasets.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""sample_datasets : jeux d'exemple chargés par tenant (UX-05, v0.5-F)

Revision ID: 0250
Revises: 0230
Create Date: 2026-12-06
"""

import sqlalchemy as sa

from alembic import op

revision = "0250"
down_revision = "0230"  # aligner sur `uv run alembic heads` au démarrage du couloir
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sample_datasets",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("tenant_id", sa.String(), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("sample_id", sa.String(), nullable=False),
        sa.Column(
            "collection_id", sa.String(), sa.ForeignKey("collections.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("map_item_id", sa.String(), sa.ForeignKey("items.id", ondelete="CASCADE"), nullable=True),
        sa.Column("loaded_by", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("tenant_id", "sample_id", name="uq_sample_datasets_tenant_sample"),
    )
    op.create_index("ix_sample_datasets_tenant_id", "sample_datasets", ["tenant_id"])


def downgrade() -> None:
    op.drop_index("ix_sample_datasets_tenant_id", table_name="sample_datasets")
    op.drop_table("sample_datasets")
```

- [ ] **Step 5 : Module `app.starter`** — `models.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""Jeux d'exemple chargés par tenant (UX-05). Une ligne = un jeu chargé une fois ; supprimer
la collection supprime la ligne (CASCADE) et rend le jeu rechargeable."""

from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


class SampleDataset(Base):
    __tablename__ = "sample_datasets"
    __table_args__ = (UniqueConstraint("tenant_id", "sample_id", name="uq_sample_datasets_tenant_sample"),)

    id: Mapped[str] = mapped_column(String, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), nullable=False, index=True)
    sample_id: Mapped[str] = mapped_column(String, nullable=False)
    collection_id: Mapped[str] = mapped_column(ForeignKey("collections.id", ondelete="CASCADE"), nullable=False)
    map_item_id: Mapped[str | None] = mapped_column(ForeignKey("items.id", ondelete="CASCADE"), nullable=True)
    loaded_by: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
```

(le comparateur modèle↔Alembic du dépôt doit rester vert : nom d'index `ix_sample_datasets_tenant_id`
produit par `index=True` — le vérifier avec le test du comparateur, `grep -ln "compare_metadata" core/tests`.)

`schemas.py` :

```python
# SPDX-License-Identifier: Apache-2.0
from pydantic import BaseModel, Field


class SampleInfo(BaseModel):
    id: str
    title: str
    description: str
    geometryType: str
    featureCount: int
    loaded: bool


class LoadedSample(BaseModel):
    sampleId: str
    collectionId: str
    mapItemId: str | None


class TemplateInstanceRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    withSample: bool = False
    slug: str | None = Field(default=None, max_length=100)


class CreatedItem(BaseModel):
    itemId: str
    kind: str


class DerivedDashboardRequest(BaseModel):
    title: str | None = Field(default=None, max_length=200)


class PropagatedTarget(BaseModel):
    type: str  # "item" | "collection"
    id: str
    title: str


class SkippedTarget(BaseModel):
    type: str
    id: str
    reason: str  # "not_shareable" | "publish_rights_required" | "not_found"


class PropagationReport(BaseModel):
    shared: list[PropagatedTarget]
    skipped: list[SkippedTarget]
```

(les quatre derniers modèles servent aux tâches 6, 14 et 15 ; les poser ici évite trois retouches
du même fichier.)

`samples.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""UX-05 : jeux d'exemple fictifs chargés par l'importeur standard (run_import), une fois par
tenant. Le chemin est exactement celui d'un import utilisateur (table ingest_*, collection,
item carte auto-cadré) : aucune donnée spéciale, aucun code de chargement parallèle."""

import uuid
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.writer import write_audit
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.ingestion.importer import run_import
from app.roles.guards import require_privilege
from app.roles.privileges import Privilege
from app.starter.models import SampleDataset
from app.starter.schemas import LoadedSample, SampleInfo
from app.users.models import User

DATA_DIR = Path(__file__).parent / "data"


@dataclass(frozen=True)
class SampleDef:
    title: str
    description: str
    geometry_type: str
    feature_count: int


SAMPLES: dict[str, SampleDef] = {
    "communes": SampleDef(
        "Communes (exemple fictif)", "36 communes fictives : population, superficie, budget.", "Polygon", 36
    ),
    "incidents": SampleDef(
        "Signalements (exemple fictif)", "240 signalements datés : catégorie, statut, coût.", "Point", 240
    ),
    "chantiers": SampleDef(
        "Chantiers (exemple fictif)", "60 chantiers : statut, avancement, budget.", "Point", 60
    ),
}


def list_samples(session: Session, *, tenant_id: str) -> list[SampleInfo]:
    loaded = set(
        session.scalars(select(SampleDataset.sample_id).where(SampleDataset.tenant_id == tenant_id))
    )
    return [
        SampleInfo(
            id=sid, title=d.title, description=d.description, geometryType=d.geometry_type,
            featureCount=d.feature_count, loaded=sid in loaded,
        )
        for sid, d in SAMPLES.items()
    ]


def load_sample(session: Session, *, user: User, sample_id: str) -> LoadedSample:
    definition = SAMPLES.get(sample_id)
    if definition is None:
        raise ApiError(404, ErrorCode.NOT_FOUND, f"jeu d'exemple inconnu : {sample_id}")
    require_privilege(session, user, Privilege.DATA_MANAGE.value)
    existing = session.scalar(
        select(SampleDataset).where(
            SampleDataset.tenant_id == user.tenant_id, SampleDataset.sample_id == sample_id
        )
    )
    if existing is not None:
        return LoadedSample(
            sampleId=sample_id, collectionId=existing.collection_id, mapItemId=existing.map_item_id
        )
    # ponytail: deux chargements simultanés du même jeu → la contrainte unique fait échouer le
    # second (500, transaction annulée en entier) ; un verrou consultatif si cela arrive en vrai.
    result = run_import(
        session,
        tenant_id=user.tenant_id,
        created_by=user.id,
        filename=f"{sample_id}.geojson",
        content=(DATA_DIR / f"{sample_id}.geojson").read_bytes(),
        collection_title=definition.title,
        lat_field=None,
        lon_field=None,
    )
    session.add(
        SampleDataset(
            id=str(uuid.uuid4()),
            tenant_id=user.tenant_id,
            sample_id=sample_id,
            collection_id=result.collection_id,
            map_item_id=result.item_id,
            loaded_by=user.id,
        )
    )
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="sample.load",
        object_type="sample",
        object_id=sample_id,
        payload={"collectionId": result.collection_id, "mapItemId": result.item_id},
    )
    session.flush()
    return LoadedSample(sampleId=sample_id, collectionId=result.collection_id, mapItemId=result.item_id)
```

`routes.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""Parcours de démarrage (v0.5-F) : jeux d'exemple, gabarits avec données, chaînage, partage."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.dependency import get_current_user
from app.db import get_session
from app.starter.samples import list_samples, load_sample
from app.starter.schemas import LoadedSample, SampleInfo
from app.users.models import User

router = APIRouter()


@router.get("/samples", response_model=list[SampleInfo])
def get_samples(
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> list[SampleInfo]:
    return list_samples(session, tenant_id=user.tenant_id)


@router.post("/samples/{sample_id}/load", response_model=LoadedSample)
def post_sample_load(
    sample_id: str,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> LoadedSample:
    return load_sample(session, user=user, sample_id=sample_id)
```

Câblage : `main.py`, à côté de `v1_router.include_router(configs_routes.router)` :
`v1_router.include_router(starter_routes.router)` (import `from app.starter import routes as starter_routes`
dans le bloc d'imports trié) ; `db.py` : `from app.starter import models as starter_models  # noqa: F401`
dans la liste des modèles ; `pyproject.toml` : insérer, juste avant `"app.ingestion",` du contrat
`layered architecture` :

```toml
    # app.starter (v0.5-F) : parcours de démarrage (jeux d'exemple via app.ingestion, gabarits
    # avec données, dérivation carte → tableau de bord, partage propagé aux dépendances).
    "app.starter",
```

`compliance/purge.py`, après la ligne `saved_queries` (l. 328) :
`counts["sample_datasets"] = _delete_all(session, SampleDataset, tenant_id)  # UX-05`
(import `from app.starter.models import SampleDataset` ; la ligne doit précéder la suppression des
collections si le test de purge l'exige, sinon le CASCADE suffit — lancer
`tests/test_compliance_purge.py` pour trancher). Vérifier que `uv run lint-imports` reste vert
(app.compliance est au-dessus d'app.starter).

- [ ] **Step 6 : Vert cœur** — commande cœur type sur
`tests/test_starter_samples.py tests/test_migration_0250.py tests/test_compliance_purge.py` ;
`cd core && uv run lint-imports && uv run ruff check app/starter scripts/build_samples.py`.
Falsification : remplacer `if existing is not None:` par `if False:` → `test_list_then_load_is_idempotent_and_audited`
échoue (2 collections / violation d'unicité). Remettre.

- [ ] **Step 7 : Client shell** — `shell/src/api/types.ts`, ajouter les types et, dans l'interface
`ItemClient`, les méthodes :

```ts
export type SampleInfo = {
  id: string;
  title: string;
  description: string;
  geometryType: string;
  featureCount: number;
  loaded: boolean;
};
export type LoadedSample = { sampleId: string; collectionId: string; mapItemId: string | null };
export type CreatedItemRef = { itemId: string; kind: ResourceType };
export type PropagationReport = {
  shared: { type: "item" | "collection"; id: string; title: string }[];
  skipped: { type: "item" | "collection"; id: string; reason: string }[];
};
// dans interface ItemClient :
  listSamples(): Promise<SampleInfo[]>;
  loadSample(sampleId: string): Promise<LoadedSample>;
  instantiateTemplate(templateId: string, body: { title: string; withSample: boolean; slug?: string }): Promise<CreatedItemRef>;
  deriveDashboard(mapPk: string, body: { title?: string }): Promise<CreatedItemRef>;
  propagateSharing(pk: string): Promise<PropagationReport>;
```

`shell/src/api/domains/starter.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
// Parcours de démarrage (v0.5-F) : routes app.starter du cœur.
import type { CreatedItemRef, ItemClient, LoadedSample, PropagationReport, SampleInfo } from "../types";
import type { ItemClientBase } from "../base";

type StarterMethods = Pick<
  ItemClient,
  "listSamples" | "loadSample" | "instantiateTemplate" | "deriveDashboard" | "propagateSharing"
>;

export function createStarterMethods(base: ItemClientBase): StarterMethods {
  const { request } = base;
  return {
    async listSamples(): Promise<SampleInfo[]> {
      return request<SampleInfo[]>("GET", "/samples");
    },
    async loadSample(sampleId: string): Promise<LoadedSample> {
      return request<LoadedSample>("POST", `/samples/${encodeURIComponent(sampleId)}/load`);
    },
    async instantiateTemplate(templateId, body): Promise<CreatedItemRef> {
      return request<CreatedItemRef>("POST", `/templates/${encodeURIComponent(templateId)}/instances`, body);
    },
    async deriveDashboard(mapPk, body): Promise<CreatedItemRef> {
      return request<CreatedItemRef>("POST", `/items/${encodeURIComponent(mapPk)}/derived-dashboard`, body);
    },
    async propagateSharing(pk): Promise<PropagationReport> {
      return request<PropagationReport>("POST", `/items/${encodeURIComponent(pk)}/sharing/propagate`);
    },
  };
}
```

`starter.hooks.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useItemClient as useItemClientInternal } from "../ItemClientProvider";

export function useSamples(enabled = true) {
  const client = useItemClientInternal();
  return useQuery({ queryKey: ["samples"], queryFn: () => client.listSamples(), enabled });
}

export function useLoadSample() {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (sampleId: string) => client.loadSample(sampleId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["samples"] });
      void queryClient.invalidateQueries({ queryKey: ["items"] });
    },
  });
}

export function useInstantiateTemplate() {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: { templateId: string; title: string; withSample: boolean; slug?: string }) =>
      client.instantiateTemplate(input.templateId, {
        title: input.title,
        withSample: input.withSample,
        ...(input.slug ? { slug: input.slug } : {}),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["samples"] });
      void queryClient.invalidateQueries({ queryKey: ["items"] });
    },
  });
}

export function useDeriveDashboard() {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: { mapPk: string; title?: string }) =>
      client.deriveDashboard(input.mapPk, input.title ? { title: input.title } : {}),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["items"] }),
  });
}

export function usePropagateSharing(pk: string) {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => client.propagateSharing(pk),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["items"] }),
  });
}
```

`itemClient.ts` : `...createStarterMethods(base),` après `...createSavedQueriesMethods(base),` ;
`hooks.ts` : `export * from "./domains/starter.hooks";`. Stubs dans `StaticItemClient.ts` et
`DesktopItemClient.ts` (patron `async listSavedSqlQueries(..._args: unknown[]) { return unsupported(); }`)
pour les cinq méthodes, sauf si G a remplacé ces stubs par un repli unique.

Test `starter.test.ts` (MSW) :

```ts
// SPDX-License-Identifier: Apache-2.0
import { http, HttpResponse } from "msw";
import { expect, test } from "vitest";
import { createItemClient } from "../itemClient";
import { server } from "../../test/msw/server";

const client = createItemClient({ coreUrl: "https://core.test", getToken: () => "t" });

test("loadSample et instantiateTemplate appellent les routes du cœur", async () => {
  const seen: string[] = [];
  server.use(
    http.post("https://core.test/v1/samples/incidents/load", () => {
      seen.push("load");
      return HttpResponse.json({ sampleId: "incidents", collectionId: "c1", mapItemId: "m1" });
    }),
    http.post("https://core.test/v1/templates/application-de-saisie/instances", async ({ request }) => {
      seen.push(JSON.stringify(await request.json()));
      return HttpResponse.json({ itemId: "a1", kind: "app" }, { status: 201 });
    }),
  );
  expect((await client.loadSample("incidents")).mapItemId).toBe("m1");
  const created = await client.instantiateTemplate("application-de-saisie", { title: "T", withSample: true });
  expect(created).toEqual({ itemId: "a1", kind: "app" });
  expect(seen).toEqual(["load", '{"title":"T","withSample":true}']);
});
```

- [ ] **Step 8 : OpenAPI, inventaire, vert shell** — régénérer OpenAPI + types TS ; ajouter à
l'inventaire :

```json
{"id": "demarrage-jeux-d-exemple", "domaine": "Démarrage", "fonctionnalite": "Jeux de données d'exemple chargeables depuis l'UI", "description": "Trois jeux fictifs déterministes (communes, signalements, chantiers) chargés une fois par organisation via l'importeur standard ; gardé par data.manage, audité (sample.load). UX-05.", "preuve": ["core/tests/test_starter_samples.py", "shell/src/api/domains/starter.test.ts"], "surfaces": {"rest": ["GET /v1/samples", "POST /v1/samples/{sample_id}/load"], "mcp": [], "shell": [], "autre": []}, "publiques": [], "priorite": "haute", "priorite_source": "v05-f", "note_sp42": "Entrée créée par le couloir v0.5-F.", "note_sp42_date": "2026-12-06"}
```

`cd shell && npx vitest run src/api/domains/starter.test.ts src/api/itemClient.test.ts` ;
`cd core && PYTHONPATH=. uv run python scripts/feature_health_cli.py --repo .. --check` (la
surface doit être reconnue ; l'échec de plancher de santé lié à l'absence de `coverage.xml` local
n'est pas imputable à la tâche, cf. X7 du plan maître).

- [ ] **Step 9 : Commit**

```bash
git add core/scripts/build_samples.py core/app/starter/ core/alembic/versions/0250_sample_datasets.py \
  core/tests/test_starter_samples.py core/tests/test_migration_0250.py core/app/main.py core/app/db.py \
  core/pyproject.toml core/app/compliance/purge.py core/openapi.json \
  shell/src/api/types.ts shell/src/api/domains/starter.ts shell/src/api/domains/starter.hooks.ts \
  shell/src/api/domains/starter.test.ts shell/src/api/itemClient.ts shell/src/api/hooks.ts \
  shell/src/staticExport/StaticItemClient.ts shell/src/desktop/DesktopItemClient.ts \
  shell/src/api/generated/core-schema.d.ts docs/revue/inventaire-fonctionnalites.jsonl
git commit -m "feat: jeux de données d'exemple chargeables depuis l'UI (UX-05)

Trois jeux fictifs déterministes chargés par run_import, une fois par
organisation (table sample_datasets, migration 0250).

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

(`core/openapi.json` : vérifier le chemin réel produit par l'incantation d'export ; ne l'ajouter
que s'il est versionné.)

---

### Task 6 : cinq gabarits vedettes livrés avec leurs données

**Constats :** UX-05 (gabarits sans données, AUD-022 partiel), UX-22 (13 gabarits dont plusieurs
de niche). Feuille de route : « 5 gabarits avec données ».

**Décision :** les 13 gabarits restent dans le JSON (compatibilité de l'outil MCP
`create_item(template=…)`, kinds internes conservés) ; 5 portent `"featured": true` et un bloc
`"sample"` ; seuls ceux-là sont proposés dans « Nouveau » et « Créer ». Les 5 :
`tableau-de-bord-territorial` (dashboard, communes), `application-de-saisie` (app, signalements),
`story-cartographique` (app, carte des signalements), `portail-de-donnees` (site, signalements),
`suivi-de-chantier` (app, chantiers).

**Files :**
- Modify : `shell/src/builder/templates.data.json` et sa copie `core/app/configs/builder_templates.json`
  (identiques, vérifié par `templates.test.ts`)
- Modify : `core/app/configs/builder_templates.py` (`build_config_from_template(..., sample_maps=)`, `template_sample()`)
- Create : `core/app/starter/templates.py` ; Modify : `core/app/starter/routes.py`
- Create : `core/tests/test_starter_templates.py`
- Modify : `shell/src/builder/templates.ts` (type `Template`, `featuredTemplates()`), `shell/src/builder/templates.test.ts`
- Modify : `docs/revue/inventaire-fonctionnalites.jsonl`

**Interfaces :**
- Produit (JSON) : sur un gabarit vedette, `"featured": true` et
  `"sample": {"collections": {<slug du gabarit>: <sampleId>}, "maps": [<sampleId>], "props": {<widgetId>: {<prop>: <valeur>}}}`.
  Une valeur de prop `"$map:<sampleId>"` est remplacée par l'id de l'item carte du jeu chargé.
- Produit (cœur) : `template_sample(template_id: str) -> dict | None` ;
  `build_config_from_template(template_id, bindings=None, *, sample_maps: dict[str, str] | None = None) -> BuilderConfig`
  (applique `sample.props` seulement si `sample_maps` est fourni) ;
  `instantiate_template(session, *, user, template_id, title, with_sample, slug) -> CreatedItem` ;
  `POST /v1/templates/{template_id}/instances` (corps `TemplateInstanceRequest`, 201 `CreatedItem`).
- Produit (shell) : `Template.featured?: boolean`, `Template.sample?: TemplateSample`,
  `featuredTemplates(): Template[]` (ordre du JSON).
- Consomme : `load_sample` (T5), `create_config_service`, `mapItemId` (sémantique D13, rendue par T10).

- [ ] **Step 1 : Lire les props réelles des widgets** (piège n°3) : `chart.tsx:70-85` (champs
`categoryField`/`valueField`), `indicator.tsx:250`, `selectFilter.tsx:17`, `data.tsx:168` (`table` :
`columns`, `pageSize`), `form.tsx` (un `fields: []` vide est-il complété depuis le schéma ? si non,
laisser `fields` vide : le formulaire reste configurable dans le builder, noté en Écarts).

- [ ] **Step 2 : JSON** — dans les **deux** fichiers JSON, ajouter aux 5 gabarits (objets identiques) :

```json
"featured": true,
"sample": {
  "collections": {"communes": "communes"},
  "maps": ["communes"],
  "props": {
    "tpl-terr-kpi-2": {"field": "population", "label": "Population totale"},
    "tpl-terr-chart": {"categoryField": "departement", "valueField": "population"},
    "tpl-terr-map": {"mapItemId": "$map:communes"},
    "tpl-terr-table": {"columns": ["nom", "departement", "population", "budget_eur"]}
  }
}
```
pour `tableau-de-bord-territorial` ;

```json
"featured": true,
"sample": {
  "collections": {"incidents": "incidents"},
  "maps": ["incidents"],
  "props": {
    "tpl-incident-map": {"mapItemId": "$map:incidents"},
    "tpl-incident-table": {"columns": ["titre", "categorie", "statut", "date_signalement"]}
  }
}
```
pour `application-de-saisie` ;

```json
"featured": true,
"sample": {
  "collections": {},
  "maps": ["incidents"],
  "props": {
    "tpl-story-map-1": {"mapItemId": "$map:incidents"},
    "tpl-story-map-2": {"mapItemId": "$map:incidents"},
    "tpl-story-map-3": {"mapItemId": "$map:incidents"}
  }
}
```
pour `story-cartographique` ;

```json
"featured": true,
"sample": {
  "collections": {"incidents": "incidents"},
  "maps": ["incidents"],
  "props": {
    "tpl-portal-map": {"mapItemId": "$map:incidents"},
    "tpl-portal-table": {"columns": ["titre", "categorie", "statut"]}
  }
}
```
pour `portail-de-donnees` ;

```json
"featured": true,
"sample": {
  "collections": {"chantiers": "chantiers"},
  "maps": ["chantiers"],
  "props": {
    "tpl-works-filter": {"field": "statut"},
    "tpl-works-map": {"mapItemId": "$map:chantiers"},
    "tpl-works-table": {"columns": ["nom", "statut", "avancement_pct", "budget_eur"]}
  }
}
```
pour `suivi-de-chantier`. Les chapitres de la story ont des `onEnter.flyTo` centrés ailleurs :
remplacer leur `payload.center` par `[4.85, 45.80]` (centre de l'emprise fictive) seulement dans
`sample.props` n'est pas possible (ce sont des pages) — laisser tel quel et le noter en Écarts.

- [ ] **Step 3 : Tests rouges cœur** — `core/tests/test_starter_templates.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""UX-05/UX-22 : 5 gabarits vedettes, instanciés avec leurs données d'exemple."""

import pytest
from fastapi.testclient import TestClient

from app import db
from app.auth.dependency import get_current_user
from app.configs import repository as configs_repo
from app.configs.builder_templates import build_config_from_template, template_ids, template_sample
from app.configs.document_validation import widget_nodes
from app.db import make_engine, make_session_factory, request_scoped_session
from app.main import create_app
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user

FEATURED = {
    "tableau-de-bord-territorial", "application-de-saisie", "story-cartographique",
    "portail-de-donnees", "suivi-de-chantier",
}


def test_exactly_five_featured_templates_each_with_a_sample():
    featured = {tid for tid in template_ids() if template_sample(tid) is not None}
    assert featured == FEATURED


def test_sample_props_replace_map_placeholders_and_fill_fields():
    config = build_config_from_template(
        "tableau-de-bord-territorial", {"communes": "col-1"}, sample_maps={"communes": "map-1"}
    )
    nodes = {n["id"]: n for n in widget_nodes(config.model_dump(mode="json"))}
    assert nodes["tpl-terr-map"]["props"]["mapItemId"] == "map-1"
    assert nodes["tpl-terr-chart"]["props"]["categoryField"] == "departement"
    assert config.dataSources[0].layer == "col-1"


def test_without_sample_maps_the_template_is_unchanged():
    config = build_config_from_template("tableau-de-bord-territorial")
    nodes = {n["id"]: n for n in widget_nodes(config.model_dump(mode="json"))}
    assert "mapItemId" not in nodes["tpl-terr-map"]["props"]


@pytest.mark.postgis
def test_instance_with_sample_creates_a_ready_app(core_db):
    factory = make_session_factory(make_engine(core_db))
    with factory() as s:
        tenant = get_or_create_default_tenant(s)
        alice = get_or_create_user(
            s, tenant_id=tenant.id, oidc_sub="alice", username="alice", email=None,
            first_name="", last_name="", bootstrap_admin=True,
        )
        s.commit()
    app = create_app()

    def override_session():
        with request_scoped_session(factory) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    app.dependency_overrides[get_current_user] = lambda: alice
    client = TestClient(app)
    res = client.post(
        "/v1/templates/suivi-de-chantier/instances", json={"title": "Mes chantiers", "withSample": True}
    )
    assert res.status_code == 201, res.text
    assert res.json()["kind"] == "app"
    with factory() as s:
        config = configs_repo.get_config_by_item(s, res.json()["itemId"]).config
        assert config.dataSources[0].layer != "chantiers"  # lié à la vraie collection
        nodes = {n["id"]: n for n in widget_nodes(config.model_dump(mode="json"))}
        map_ref = nodes["tpl-works-map"]["props"]["mapItemId"]
        assert map_ref and map_ref != "$map:chantiers"
    assert client.post("/v1/templates/nope/instances", json={"title": "x"}).status_code == 404
```

- [ ] **Step 4 : Constater l'échec** — commande cœur type sur `tests/test_starter_templates.py`.

- [ ] **Step 5 : Implémentation cœur** — dans `builder_templates.py`, ajouter :

```python
def template_sample(template_id: str) -> dict | None:
    """Bloc `sample` d'un gabarit vedette (UX-05), None pour les autres."""
    tpl = _template(template_id)
    return tpl.get("sample") if tpl.get("featured") else None


def _apply_sample_props(raw: dict, props_by_widget: dict, sample_maps: dict[str, str]) -> None:
    def resolve(value):
        if isinstance(value, str) and value.startswith("$map:"):
            return sample_maps[value.removeprefix("$map:")]
        return value

    for node in widget_nodes(raw):
        extra = props_by_widget.get(node.get("id"))
        if extra:
            node["props"] = {**(node.get("props") or {}), **{k: resolve(v) for k, v in extra.items()}}
```

et dans `build_config_from_template`, signature
`(template_id: str, bindings: dict[str, str] | None = None, *, sample_maps: dict[str, str] | None = None)`,
juste avant `return BuilderConfig.model_validate(raw)` :

```python
    if sample_maps is not None and (sample := template_sample(template_id)):
        raw = json.loads(json.dumps(raw))  # copie profonde : _TEMPLATES reste intact
        _apply_sample_props(raw, sample.get("props") or {}, sample_maps)
```

(import `from app.configs.document_validation import widget_nodes` — même paquet, aucune arête nouvelle.)

`core/app/starter/templates.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""UX-05 : instancier un gabarit, avec ses données d'exemple si demandé (une seule requête)."""

from sqlalchemy.orm import Session

from app.audit.writer import write_audit
from app.configs.builder_templates import build_config_from_template, template_ids, template_sample
from app.configs.service import create_config_service
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.starter.samples import load_sample
from app.starter.schemas import CreatedItem
from app.users.models import User


def instantiate_template(
    session: Session, *, user: User, template_id: str, title: str, with_sample: bool, slug: str | None
) -> CreatedItem:
    if template_id not in template_ids():
        raise ApiError(404, ErrorCode.NOT_FOUND, f"gabarit inconnu : {template_id}")
    bindings: dict[str, str] = {}
    sample_maps: dict[str, str] | None = None
    sample = template_sample(template_id) if with_sample else None
    if with_sample and sample is None:
        raise ApiError(422, ErrorCode.UNPROCESSABLE_CONTENT, "ce gabarit n'a pas de données d'exemple")
    if sample is not None:
        sample_maps = {}
        wanted = set(sample.get("collections", {}).values()) | set(sample.get("maps", []))
        loaded = {sid: load_sample(session, user=user, sample_id=sid) for sid in sorted(wanted)}
        bindings = {slug_: loaded[sid].collectionId for slug_, sid in sample.get("collections", {}).items()}
        sample_maps = {sid: ls.mapItemId for sid, ls in loaded.items() if ls.mapItemId}
    try:
        config = build_config_from_template(template_id, bindings, sample_maps=sample_maps)
    except (KeyError, ValueError) as exc:
        raise ApiError(422, ErrorCode.UNPROCESSABLE_CONTENT, str(exc)) from exc
    created = create_config_service(
        session, config, title=title, user=user, slug=slug if config.kind == "site" else None
    )
    for action, object_type, object_id in (
        ("config.create", "config", created.config.id),
        ("item.create", "item", created.item.id),
    ):
        write_audit(
            session, tenant_id=user.tenant_id, actor_id=user.id, actor_kind="user", action=action,
            object_type=object_type, object_id=object_id,
            payload={"title": title, "kind": config.kind, "template": template_id, "withSample": with_sample},
        )
    return CreatedItem(itemId=created.item.id, kind=config.kind)
```

Dans `routes.py` (même module) :

```python
@router.post("/templates/{template_id}/instances", response_model=CreatedItem, status_code=201)
def post_template_instance(
    template_id: str,
    body: TemplateInstanceRequest,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> CreatedItem:
    return instantiate_template(
        session, user=user, template_id=template_id, title=body.title,
        with_sample=body.withSample, slug=body.slug,
    )
```

- [ ] **Step 6 : Shell** — `templates.ts` :

```ts
export type TemplateSample = {
  collections: Record<string, string>;
  maps: string[];
  props: Record<string, Record<string, unknown>>;
};
// dans type Template :
  featured?: boolean;
  sample?: TemplateSample;

/** UX-22 : les 5 gabarits proposés à l'utilisateur ; les autres restent pour le MCP. */
export function featuredTemplates(): Template[] {
  return TEMPLATES.filter((tpl) => tpl.featured);
}
```

`templates.test.ts` : ajouter

```ts
test("cinq gabarits vedettes, chacun avec des données d'exemple", () => {
  const featured = featuredTemplates();
  expect(featured.map((t) => t.id)).toEqual([
    "application-de-saisie", "story-cartographique", "portail-de-donnees",
    "tableau-de-bord-territorial", "suivi-de-chantier",
  ]);
  for (const tpl of featured) expect(tpl.sample?.maps.length).toBeGreaterThan(0);
});
```

(l'ordre attendu est celui du JSON ; l'ajuster à l'ordre réel des fichiers sans réordonner le JSON).
Si un test du fichier valide l'objet gabarit entier contre le schéma `AppConfig` en mode strict,
y ignorer explicitement les clés `featured` et `sample`.

- [ ] **Step 7 : Vert, falsification, OpenAPI, inventaire** — commande cœur type sur
`tests/test_starter_templates.py tests/test_mcp_tools_create.py` ;
`cd shell && npx vitest run src/builder/templates.test.ts`. Falsification : dans
`_apply_sample_props`, ne pas appeler `resolve` → `test_sample_props_replace_map_placeholders…`
échoue. Régénérer OpenAPI + types TS. Inventaire : ajouter
`"POST /v1/templates/{template_id}/instances"` aux `surfaces.rest` de l'entrée
`demarrage-jeux-d-exemple` (T5) et compléter sa description (« … et 5 gabarits vedettes livrés
avec leurs données, UX-22 »).

- [ ] **Step 8 : Commit**

```bash
git add shell/src/builder/templates.data.json core/app/configs/builder_templates.json \
  core/app/configs/builder_templates.py core/app/starter/templates.py core/app/starter/routes.py \
  core/tests/test_starter_templates.py shell/src/builder/templates.ts shell/src/builder/templates.test.ts \
  shell/src/api/generated/core-schema.d.ts docs/revue/inventaire-fonctionnalites.jsonl
git commit -m "feat: cinq gabarits vedettes instanciables avec leurs données (UX-05, UX-22)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7 : espace « Créer »

**Constats :** UX-01 (pas d'espace de création), UX-05 (gabarits sans données), UX-09.

**Files :**
- Create : `shell/src/pages/CreatePage.tsx`, `shell/src/pages/CreatePage.test.tsx`
- Modify : `shell/src/shell/routes.tsx` (route `/create`, lazy), `shell/src/shell/RouteTitle.tsx`
- Modify : `shell/src/i18n/domains/misc.ts`, `shell/src/i18n/en/misc.ts`
- Modify : `docs/revue/inventaire-fonctionnalites.jsonl` (surface shell `/create` sur l'entrée T5)

**Interfaces :**
- Consomme : `featuredTemplates()` (T6), `useInstantiateTemplate()`, `useSamples()`,
  `useLoadSample()` (T5), `useCreateMap()`, `useMe()`, `useInstanceInfo()`, `useAuth()`.
- Produit : route `/create` ; ancre `#samples` (section des jeux d'exemple) ; bouton
  `data-testid="create-copilot"` qui navigue vers `/create?copilot=1` (le tiroir est branché en T18).

- [ ] **Step 1 : Test rouge** — `CreatePage.test.tsx` (harnais MSW de `DataPage.test.tsx`, T4) :

```tsx
// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { expect, test } from "vitest";
import { createItemClient } from "../api/itemClient";
import { ItemClientProvider } from "../api/ItemClientProvider";
import { server } from "../test/msw/server";
import { CreatePage } from "./CreatePage";

function renderPage(privileges: string[]) {
  server.use(
    http.get("https://core.test/v1/me", () =>
      HttpResponse.json({ username: "u", privileges, roleId: "r", isAdmin: false }),
    ),
    http.get("https://core.test/v1/instance", () => HttpResponse.json({ copilotEnabled: false })),
    http.get("https://core.test/v1/samples", () =>
      HttpResponse.json([
        { id: "incidents", title: "Signalements (exemple fictif)", description: "d", geometryType: "Point", featureCount: 240, loaded: false },
      ]),
    ),
  );
  const client = createItemClient({ coreUrl: "https://core.test", getToken: () => "t" });
  render(
    <MemoryRouter initialEntries={["/create"]}>
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <ItemClientProvider client={client}>
          <Routes>
            <Route path="/create" element={<CreatePage />} />
            <Route path="/apps/:pk/edit" element={<p>builder ouvert</p>} />
          </Routes>
        </ItemClientProvider>
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

test("un gabarit vedette s'instancie avec ses données et ouvre le builder", async () => {
  let body: unknown = null;
  server.use(
    http.post("https://core.test/v1/templates/suivi-de-chantier/instances", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({ itemId: "a9", kind: "app" }, { status: 201 });
    }),
  );
  renderPage(["maps.manage", "apps.manage", "data.manage"]);
  const cards = await screen.findAllByRole("button", { name: /Avec des données d'exemple/ });
  expect(cards).toHaveLength(5);
  await userEvent.click(screen.getByRole("button", { name: /Suivi de chantier.*Avec des données d'exemple/ }));
  await waitFor(() => expect(screen.getByText("builder ouvert")).toBeInTheDocument());
  expect(body).toMatchObject({ withSample: true });
});

test("sans data.manage, ni gabarits avec données ni jeux d'exemple", async () => {
  renderPage(["maps.manage"]);
  expect(await screen.findByRole("heading", { level: 1, name: "Créer" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Avec des données d'exemple/ })).toBeNull();
  expect(screen.queryByRole("heading", { name: "Données d'exemple" })).toBeNull();
});
```

(le nom accessible attendu « Suivi de chantier — Avec des données d'exemple » suppose que la clé
`template.worksite` vaut « Suivi de chantier » : la lire et ajuster la regex.)

- [ ] **Step 2 : Constater l'échec** — `cd shell && npx vitest run src/pages/CreatePage.test.tsx`.

- [ ] **Step 3 : Implémentation** — `CreatePage.tsx` :

```tsx
// SPDX-License-Identifier: Apache-2.0
// UX-01/UX-05 : espace Créer — carte, App depuis un des 5 gabarits vedettes (avec données
// d'exemple), import, copilote ; plus les jeux d'exemple à charger seuls.
import { useNavigate } from "react-router-dom";
import { useCreateMap, useInstanceInfo, useLoadSample, useMe, useSamples, useInstantiateTemplate } from "../api/hooks";
import { apiErrorMessage } from "../api/apiErrorMessage";
import { useAuth } from "../auth/useAuth";
import { featuredTemplates } from "../builder/templates";
import { t } from "../i18n";
import { Button } from "../ui/kit/Button";
import { PageTitle } from "../ui/kit/PageTitle";
import { Panel } from "../ui/kit/Panel";
import "../i18n/domains/misc";

export function CreatePage() {
  const navigate = useNavigate();
  const { username } = useAuth();
  const privileges = useMe().data?.privileges ?? [];
  const copilotEnabled = useInstanceInfo().data?.copilotEnabled === true;
  const canMap = privileges.includes("maps.manage");
  const canApp = privileges.includes("apps.manage");
  const canData = privileges.includes("data.manage");
  const createMap = useCreateMap();
  const instantiate = useInstantiateTemplate();
  const samples = useSamples(canData);
  const loadSample = useLoadSample();
  const error = createMap.error ?? instantiate.error ?? loadSample.error;

  return (
    <div className="flex flex-col gap-6">
      <PageTitle>{t("domain.create")}</PageTitle>
      <section aria-labelledby="create-start" className="flex flex-col gap-3">
        <h2 id="create-start" className="text-base font-semibold text-ink">{t("createPage.startHeading")}</h2>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          {canMap && (
            <Button
              variant="outline"
              disabled={createMap.isPending}
              onClick={async () => {
                const item = await createMap.mutateAsync({ title: t("createPage.newMapTitle"), owner: username ?? "" });
                void navigate(`/maps/${item.pk}`);
              }}
            >
              {t("createPage.newMap")}
            </Button>
          )}
          {canData && (
            <Button variant="outline" onClick={() => document.getElementById("import-file-trigger")?.click()}>
              {t("createPage.import")}
            </Button>
          )}
          {copilotEnabled && canApp && (
            <Button variant="outline" data-testid="create-copilot" onClick={() => void navigate("/create?copilot=1")}>
              {t("createPage.describe")}
            </Button>
          )}
        </div>
      </section>
      {canApp && canData && (
        <section aria-labelledby="create-templates" className="flex flex-col gap-3">
          <h2 id="create-templates" className="text-base font-semibold text-ink">{t("createPage.templatesHeading")}</h2>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {featuredTemplates().map((tpl) => (
              <Panel key={tpl.id} className="flex flex-col gap-2">
                <p className="text-sm font-medium text-ink">{tpl.name}</p>
                <Button
                  size="sm"
                  aria-label={`${tpl.name} — ${t("createPage.withSample")}`}
                  disabled={instantiate.isPending}
                  onClick={async () => {
                    const created = await instantiate.mutateAsync({
                      templateId: tpl.id,
                      title: tpl.name,
                      withSample: true,
                      ...(tpl.kind === "site" ? { slug: `${tpl.id}-${Date.now().toString(36)}` } : {}),
                    });
                    void navigate(`/apps/${created.itemId}/edit`);
                  }}
                >
                  {t("createPage.withSample")}
                </Button>
              </Panel>
            ))}
          </div>
          <Button variant="ghost" size="sm" className="w-fit" onClick={() => document.getElementById("new-item-trigger")?.click()}>
            {t("createPage.fromScratch")}
          </Button>
        </section>
      )}
      {canData && (
        <section id="samples" aria-labelledby="create-samples" className="flex flex-col gap-3">
          <h2 id="create-samples" className="text-base font-semibold text-ink">{t("createPage.samplesHeading")}</h2>
          <ul className="flex flex-col gap-2">
            {(samples.data ?? []).map((s) => (
              <li key={s.id} className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-rule p-3">
                <span className="text-sm text-ink">
                  {s.title} <span className="text-ink-3">— {s.description}</span>
                </span>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={loadSample.isPending}
                  onClick={async () => {
                    const loaded = await loadSample.mutateAsync(s.id);
                    if (loaded.mapItemId) void navigate(`/maps/${loaded.mapItemId}`);
                  }}
                >
                  {s.loaded ? t("createPage.openSample") : t("createPage.loadSample")}
                </Button>
              </li>
            ))}
          </ul>
        </section>
      )}
      {error && (
        <p role="alert" className="text-sm text-danger">
          {apiErrorMessage(error, t("createPage.failed"))}
        </p>
      )}
    </div>
  );
}
```

Un slug de site doit être unique par tenant : le suffixe base 36 l'assure en pratique ; un 409
reste affiché par `role="alert"`. Clés i18n fr/en : `createPage.startHeading` « Commencer » /
« Start », `createPage.newMap` « Nouvelle carte » / « New map », `createPage.newMapTitle`
« Nouvelle carte » / « New map », `createPage.import` « Importer un fichier » / « Import a file »,
`createPage.describe` « Décrire ce que je veux » / « Describe what I want »,
`createPage.templatesHeading` « Modèles d'App » / « App templates », `createPage.withSample`
« Avec des données d'exemple » / « With sample data », `createPage.fromScratch` « Partir de zéro… » /
« Start from scratch… », `createPage.samplesHeading` « Données d'exemple » / « Sample data »,
`createPage.loadSample` « Charger » / « Load », `createPage.openSample` « Ouvrir la carte » /
« Open the map », `createPage.failed` « La création a échoué. » / « Creation failed. »,
`docTitle.create` « Créer » / « Create ».

Route : `<Route path="/create" element={<RequirePrivilege privilege={["maps.manage", "apps.manage"]} deniedMessage={t("routes.createOnly")}><CreatePage /></RequirePrivilege>} />`
(vérifier que `RequirePrivilege` accepte un tableau : `/admin/compliance` en est le précédent) ;
`routes.createOnly` « Réservé aux comptes qui créent des cartes ou des apps. » / « Reserved to
accounts that create maps or apps. » ; `RouteTitle.tsx` : `["/create", "docTitle.create"]`.

- [ ] **Step 4 : Falsification** — remplacer `withSample: true` par `false` : le premier test
échoue (`toMatchObject`). Remettre.

- [ ] **Step 5 : Vert** — `cd shell && npx vitest run src/pages/CreatePage.test.tsx src/shell/routeReachability.test.ts`.

- [ ] **Step 6 : Commit**

```bash
git add shell/src/pages/CreatePage.tsx shell/src/pages/CreatePage.test.tsx shell/src/shell/routes.tsx \
  shell/src/shell/RouteTitle.tsx shell/src/i18n/ docs/revue/inventaire-fonctionnalites.jsonl
git commit -m "feat(shell): espace Créer avec gabarits vedettes et données d'exemple (UX-01, UX-05)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 8 : D13 (1/3) — le cœur suit `props.mapItemId` (portée invité, références inverses, export)

**Constats :** D13 (§ 6 : le widget carte référence un item `map`), SHELL-07 (deux modèles
d'auteur de carte). Piège n°14 (jumelles) : toute surface qui lit les couches d'un widget carte
doit suivre la référence.

**Jumelles recensées (lecture du code, 2026-12-06) :** `configs/guest_access.py:111-116` (portée
d'un lien de partage, lit `props.layers`) ; `configs/repository.py:197-246`
(`find_referencing_config_kinds`, suppression d'un item encore référencé) ;
`appexport/jobs.py:70-81` (`_prepare_bundle_inputs`, export d'app) ; `lineage/service.py:24-40`
(`REF_KEYS` contient **déjà** `mapItemId` : rien à faire, à vérifier par un test) ; côté shell
`AppRuntimePage.tsx:221-224` (légende) et `referencedCollections.ts` (T10, T15).

**Files :**
- Create : `core/app/configs/map_widgets.py`, `core/tests/test_map_widgets.py`
- Modify : `core/app/configs/guest_access.py:111-116`, `core/app/configs/repository.py:197-262`,
  `core/app/appexport/jobs.py:70-81`

**Interfaces :**
- Produit : `INLINE_MAP_KEYS: tuple[str, ...]` ; `map_item_ids(config: BuilderConfig | dict) -> list[str]`
  (ordre d'apparition, sans doublon, pages et widgets imbriqués compris) ;
  `inline_map_widgets(config: BuilderConfig, load_map: Callable[[str], MapConfig | None]) -> BuilderConfig` ;
  `tenant_map_loader(session, tenant_id: str) -> Callable[[str], MapConfig | None]`.
- Effets : un lien de partage sur une app autorise la lecture de ses items carte référencés et
  des collections de leurs couches (toujours recoupée par `can(created_by)`) ; supprimer une carte
  référencée par une app → 409 « … une application » ; l'export d'app réécrit les widgets en
  config inline (le bundle exporté ne dépend d'aucun item carte).

- [ ] **Step 1 : Tests rouges** — `core/tests/test_map_widgets.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""D13 : le widget carte référence un item map ; les surfaces du cœur suivent la référence."""

import pytest

from app.configs import repository as configs_repo
from app.configs.map_widgets import inline_map_widgets, map_item_ids
from app.configs.schemas import BaseMap, BuilderConfig, MapConfig, MapView
from app.db import make_engine, make_session_factory
from app.items import repository as items_repo
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user


def _app(*widgets: dict, pages: list | None = None) -> BuilderConfig:
    return BuilderConfig.model_validate({
        "kind": "app",
        "layout": {"type": "grid", "items": list(widgets)},
        "pages": pages or [],
    })


def _map_widget(wid: str, **props) -> dict:
    return {"id": wid, "widget": "map", "x": 0, "y": 0, "w": 6, "h": 6, "props": props}


def test_map_item_ids_walks_pages_and_nested_widgets_without_duplicates():
    nested = {"id": "m", "widget": "modal", "x": 0, "y": 0, "w": 2, "h": 2,
              "props": {"items": [_map_widget("w2", mapItemId="B")]}}
    page = {"id": "p2", "title": "P2", "layout": {"type": "grid", "items": [_map_widget("w3", mapItemId="A")]}}
    config = _app(_map_widget("w1", mapItemId="A"), nested, pages=[page])
    assert map_item_ids(config) == ["A", "B"]


def test_inline_map_widgets_replaces_the_reference_by_the_map_config():
    m = MapConfig(basemap=BaseMap(style="s.json"), view=MapView(center=(1.0, 2.0), zoom=7, pitch=10))
    out = inline_map_widgets(_app(_map_widget("w1", mapItemId="A", dataSourceId="ds")), {"A": m}.get)
    props = out.layout.items[0].props
    assert "mapItemId" not in props
    assert props["basemapStyle"] == "s.json" and props["center"] == [1.0, 2.0] and props["zoom"] == 7
    assert props["cameraPitch"] == 10 and props["dataSourceId"] == "ds"


@pytest.mark.postgis
def test_deleting_a_map_used_by_an_app_is_refused(core_db):
    factory = make_session_factory(make_engine(core_db))
    with factory() as s:
        tenant = get_or_create_default_tenant(s)
        alice = get_or_create_user(s, tenant_id=tenant.id, oidc_sub="a", username="a", email=None,
                                   first_name="", last_name="", bootstrap_admin=True)
        map_item = items_repo.create_item(s, tenant_id=tenant.id, owner_id=alice.id, resource_type="map", title="M")
        app_item = items_repo.create_item(s, tenant_id=tenant.id, owner_id=alice.id, resource_type="app", title="A")
        configs_repo.create_config(s, _app(_map_widget("w1", mapItemId=map_item.id)), app_item.id, tenant_id=tenant.id)
        assert configs_repo.find_referencing_config_kinds(s, tenant_id=tenant.id, item_id=map_item.id) == ["app"]
        assert "application" in configs_repo.referencing_message(["app"])
```

Ajouter à `core/tests/test_configs_guest_access.py` (patron des tests existants du fichier : même
fixture de base, même création de lien de partage) un test
`test_guest_scope_follows_map_item_references` : une app dont le widget porte `mapItemId=<carte>`,
la carte ayant une couche `vector` `collectionId="c-map"` ; `resolve_guest_scope(...)` doit contenir
l'id de la carte dans `allowed_item_ids` et `"c-map"` dans `allowed_collection_ids` ; une carte
d'un **autre tenant** référencée n'apparaît pas. Ajouter à `core/tests/test_appexport_jobs.py` (ou
au fichier qui teste `_prepare_bundle_inputs`, `grep -ln "_prepare_bundle_inputs" core/tests`) un
test qui vérifie que la config produite pour le mode `static` ne contient plus de `mapItemId`, et
à `core/tests/test_lineage*.py` un test qui vérifie qu'une app à `mapItemId` apparaît dans
`used_by` de la carte.

- [ ] **Step 2 : Constater l'échec** — commande cœur type sur
`tests/test_map_widgets.py tests/test_configs_guest_access.py` + le fichier d'export.

- [ ] **Step 3 : Implémentation** — `core/app/configs/map_widgets.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""D13 : le widget carte d'une app référence un item `map` (`props.mapItemId`) au lieu de
porter une copie de sa configuration (fond, terrain, vue, couches). Ce module est le point unique
où le cœur lit cette référence : portée des liens de partage, garde de suppression, export d'app,
propagation du partage (app.starter.propagation)."""

from collections.abc import Callable

from sqlalchemy.orm import Session

from app.configs import repository as configs_repo
from app.configs.document_validation import widget_nodes
from app.configs.schemas import BuilderConfig, MapConfig
from app.items import repository as items_repo

INLINE_MAP_KEYS = ("basemapStyle", "terrain", "center", "zoom", "cameraPitch", "cameraBearing", "layers")


def _map_nodes(raw: dict) -> list[dict]:
    return [n for n in widget_nodes(raw) if n.get("widget") == "map"]


def map_item_ids(config: BuilderConfig | dict) -> list[str]:
    raw = config.model_dump(mode="json") if isinstance(config, BuilderConfig) else config
    found: list[str] = []
    for node in _map_nodes(raw):
        ref = (node.get("props") or {}).get("mapItemId")
        if isinstance(ref, str) and ref and ref not in found:
            found.append(ref)
    return found


def inline_map_widgets(
    config: BuilderConfig, load_map: Callable[[str], MapConfig | None]
) -> BuilderConfig:
    """Réécrit chaque widget à `mapItemId` en config inline (export d'app : le bundle ne doit
    dépendre d'aucun item). Carte introuvable : la référence est retirée, le widget retombe sur
    la vue par défaut (même rendu qu'un widget sans réglage)."""
    raw = config.model_dump(mode="json")
    for node in _map_nodes(raw):
        props = dict(node.get("props") or {})
        ref = props.pop("mapItemId", None)
        if not ref:
            continue
        loaded = load_map(ref)
        if loaded is not None:
            props.update({
                "basemapStyle": loaded.basemap.style,
                "terrain": loaded.terrain.model_dump(mode="json") if loaded.terrain else None,
                "center": list(loaded.view.center),
                "zoom": loaded.view.zoom,
                "cameraPitch": loaded.view.pitch or 0,
                "cameraBearing": loaded.view.bearing or 0,
                "layers": [layer.model_dump(mode="json", exclude_none=True) for layer in loaded.layers],
            })
        node["props"] = props
    return BuilderConfig.model_validate(raw)


def tenant_map_loader(session: Session, tenant_id: str) -> Callable[[str], MapConfig | None]:
    def load(item_id: str) -> MapConfig | None:
        if items_repo.get_access_facts(session, tenant_id=tenant_id, item_id=item_id) is None:
            return None
        record = configs_repo.get_config_by_item(session, item_id)
        return record.config.map if record is not None and record.kind == "map" else None

    return load
```

Si `BuilderConfig.model_validate` refuse `pages: []` ou une clé manquante dans `_app()` du test,
compléter `_app()` avec les champs requis réels du schéma (lire `schemas.py:740-800`).

`guest_access.py`, après la boucle AUD-066 (l. 116) :

```python
    # D13 : cartes référencées par les widgets (props.mapItemId) et collections de leurs couches ;
    # même cloisonnement tenant que datasetId ci-dessus, lecture recoupée par can(created_by).
    for map_id in map_item_ids(root.config):
        if items_repo.get_access_facts(session, tenant_id=claims.tenant_id, item_id=map_id) is None:
            continue
        allowed_item_ids.add(map_id)
        map_record = configs_repo.get_config_by_item(session, map_id)
        if map_record is not None and map_record.kind == "map" and map_record.config.map is not None:
            for layer in map_record.config.map.layers:
                collection_id = getattr(layer, "collectionId", None)
                if isinstance(collection_id, str) and collection_id:
                    allowed_collection_ids.add(collection_id)
```

(import `from app.configs.map_widgets import map_item_ids` ; vérifier que `MapLayer` est un modèle
unique ou une union, d'où le `getattr`.)

`repository.py::find_referencing_config_kinds`, après le bloc `dataset_referenced` et avant le
`return` :

```python
    if item_id is not None:
        from app.configs.map_widgets import map_item_ids  # import local : map_widgets importe ce module

        for app_kind in ("app", "dashboard", "site"):
            if any(
                item_id in map_item_ids(config)
                for _app_item_id, config in list_configs_by_kind_and_tenant(
                    session, kind=app_kind, tenant_id=tenant_id
                )
            ):
                found.append("app")
                break
```

et `_KIND_LABELS["app"] = "une application"` (mettre à jour la docstring : ordre stable
alert, report, dataset, app).

`appexport/jobs.py::_prepare_bundle_inputs`, première ligne du corps :

```python
    config = inline_map_widgets(config, tenant_map_loader(session, tenant_id))  # D13
```

(import depuis `app.configs.map_widgets` ; app.appexport est au-dessus d'app.configs.)

- [ ] **Step 4 : Falsification** — commenter la boucle D13 de `guest_access.py` : le test de portée
échoue ; retirer `found.append("app")` : le test de suppression échoue. Remettre.

- [ ] **Step 5 : Vert** — commande cœur type sur `tests/test_map_widgets.py tests/test_configs_guest_access.py`
+ fichiers d'export et de lignage modifiés + `tests/test_configs_routes.py` ; `cd core && uv run lint-imports`.

- [ ] **Step 6 : Commit**

```bash
git add core/app/configs/map_widgets.py core/app/configs/guest_access.py core/app/configs/repository.py \
  core/app/appexport/jobs.py core/tests/test_map_widgets.py core/tests/test_configs_guest_access.py \
  core/tests/test_appexport_jobs.py core/tests/test_lineage*.py
git commit -m "feat(core): le widget carte référence un item map, le cœur suit la référence (D13)

Portée des liens de partage, garde de suppression et export d'app.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

(remplacer les noms de fichiers de test d'export/lignage par ceux réellement modifiés.)

---

### Task 9 : D13 (2/3) — migration 0251 : config inline des widgets carte → items `map`

**Constats :** D13 (« migration de la config inline »), D14 (plancher de mise à jour ≥ v0.2.0 :
toute config 0.2 doit être convertie).

**Règles de conversion (testées) :**
- Seuls les widgets carte qui portent **au moins un** réglage inline non vide
  (`INLINE_MAP_KEYS`) sont convertis ; un widget sans réglage (simple superposition de sa source)
  reste tel quel, car il n'a pas de carte à référencer.
- Pour chaque widget converti : un item `map` (propriétaire = propriétaire de l'app, même tenant,
  titre « <titre de l'app> — carte <n> »), sa config (version 1) construite par `MapConfig` à partir
  des props (`basemapStyle` absent → `default_basemap_style()` de l'importeur), `is_public` et
  partages de groupe **copiés** depuis l'app (sinon un lecteur de l'app ne lirait pas la carte).
  Les clés inline sont retirées du widget, `mapItemId` posé ; `dataSourceId`, `symbology`, `popup`
  restent (ils décrivent la superposition de la source de l'app).
- La config de l'app reçoit une **nouvelle révision** (version max + 1) ; l'ancienne reste dans
  l'historique. Une ligne `audit_log` `config.migrate_map_widgets` (acteur `system`) porte
  `{fromVersion, toVersion, mapItemIds}` ; une ligne `item.create` par carte créée.
- Couches invalides (`ValidationError` de `MapConfig`) : widget laissé inline, compté dans le
  journal de migration (`print`), jamais d'échec de migration.
- `downgrade()` : pour chaque ligne d'audit de l'action, si la révision `toVersion` est encore la
  dernière, elle est supprimée, `current_version` revient à `fromVersion` et les cartes créées sont
  supprimées (config, révisions, partages, item) ; sinon (app modifiée depuis) l'app et ses cartes
  sont laissées en l'état et signalées. L'`audit_log` n'est jamais modifié (append-only).

**Files :**
- Create : `core/alembic/versions/0251_map_widget_items.py`, `core/tests/test_migration_0251.py`

**Interfaces :**
- Consomme : schéma de `configs`/`config_revisions`/`items`/`item_shares`/`audit_log` (modèles
  lus le 2026-12-06), `app.configs.schemas.BuilderConfig`/`MapConfig`,
  `app.ingestion.importer.default_basemap_style` (précédent d'import applicatif dans une
  migration : `0030_roles.py`).
- Produit : aucune API ; données converties.

- [ ] **Step 1 : Test rouge** — `core/tests/test_migration_0251.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""Migration 0251 (D13) sur base non vide : conversion, partage copié, aller-retour (piège n°8)."""

import json

import pytest
import sqlalchemy as sa

from alembic import command
from tests.test_migrations_p09 import _cfg, _scalar, _seed_base
from tests.test_migrations_p09 import throwaway_database_url as _throwaway

pytestmark = pytest.mark.postgis
throwaway_database_url = _throwaway

APP_CONFIG = {
    "version": 1,
    "kind": "dashboard",
    "dataSources": [{"id": "ds", "type": "features", "service": "core", "layer": "c1", "query": {}}],
    "layout": {"type": "grid", "breakpoints": {}, "items": [
        {"id": "inline", "widget": "map", "x": 0, "y": 0, "w": 6, "h": 6,
         "props": {"dataSourceId": "ds", "basemapStyle": "https://s/style.json", "zoom": 9,
                   "center": [4.8, 45.7], "layers": [], "popup": {"titleField": "nom"}}},
        {"id": "plain", "widget": "map", "x": 6, "y": 0, "w": 6, "h": 6, "props": {"dataSourceId": "ds"}},
    ]},
}


def _seed_app(conn) -> None:
    _seed_base(conn)
    conn.execute(sa.text("INSERT INTO groups (id, tenant_id, name, created_at) VALUES ('g1','t1','G',now())"))
    conn.execute(sa.text(
        "INSERT INTO items (id, tenant_id, owner_id, resource_type, title, keywords, is_public,"
        " created_at, updated_at) VALUES ('a1','t1','u1','dashboard','Tableau','[]',true,now(),now())"
    ))
    conn.execute(sa.text(
        "INSERT INTO item_shares (item_id, group_id, tenant_id, role) VALUES ('a1','g1','t1','viewer')"
    ))
    conn.execute(sa.text(
        "INSERT INTO configs (id, tenant_id, kind, item_id, current_version, created_at, updated_at)"
        " VALUES ('cfg1','t1','dashboard','a1',1,now(),now())"
    ))
    conn.execute(
        sa.text("INSERT INTO config_revisions (tenant_id, config_id, version, data, created_at)"
                " VALUES ('t1','cfg1',1,:data,now())").bindparams(sa.bindparam("data", type_=sa.JSON)),
        {"data": APP_CONFIG},
    )


def _latest(url: str) -> dict:
    data = _scalar(url, "SELECT data FROM config_revisions WHERE config_id='cfg1' ORDER BY version DESC LIMIT 1")
    return data if isinstance(data, dict) else json.loads(data)


def test_0251_converts_inline_widgets_and_round_trips(throwaway_database_url):
    url = throwaway_database_url
    command.upgrade(_cfg(), "0250")
    eng = sa.create_engine(url)
    with eng.begin() as conn:
        _seed_app(conn)
    eng.dispose()

    command.upgrade(_cfg(), "0251")
    widgets = {w["id"]: w for w in _latest(url)["layout"]["items"]}
    map_id = widgets["inline"]["props"]["mapItemId"]
    assert "basemapStyle" not in widgets["inline"]["props"]
    assert widgets["inline"]["props"]["popup"] == {"titleField": "nom"}
    assert widgets["plain"]["props"] == {"dataSourceId": "ds"}
    assert _scalar(url, f"SELECT resource_type FROM items WHERE id='{map_id}'") == "map"
    assert _scalar(url, f"SELECT is_public FROM items WHERE id='{map_id}'") is True
    assert _scalar(url, f"SELECT role FROM item_shares WHERE item_id='{map_id}'") == "viewer"
    assert _scalar(url, "SELECT current_version FROM configs WHERE id='cfg1'") == 2
    assert _scalar(url, "SELECT count(*) FROM audit_log WHERE action='config.migrate_map_widgets'") == 1

    command.downgrade(_cfg(), "0250")
    assert _latest(url) == APP_CONFIG
    assert _scalar(url, "SELECT current_version FROM configs WHERE id='cfg1'") == 1
    assert _scalar(url, f"SELECT count(*) FROM items WHERE id='{map_id}'") == 0

    command.upgrade(_cfg(), "0251")
    assert "mapItemId" in {w["id"]: w for w in _latest(url)["layout"]["items"]}["inline"]["props"]
```

Vérifier contre les modèles réels les colonnes obligatoires de `groups` et `audit_log` (lecture
de `sharing/models.py:24-33` et `audit/models.py`) et compléter les `INSERT` du test si besoin
(piège n°3).

- [ ] **Step 2 : Constater l'échec** — commande cœur type sur `tests/test_migration_0251.py` :
`Can't locate revision identified by '0251'`.

- [ ] **Step 3 : Migration** — `core/alembic/versions/0251_map_widget_items.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""Widgets carte inline → items `map` référencés par props.mapItemId (D13, v0.5-F)

Revision ID: 0251
Revises: 0250
Create Date: 2026-12-06
"""

import json
import uuid
from datetime import UTC, datetime

import sqlalchemy as sa
from pydantic import ValidationError

from alembic import op

revision = "0251"
down_revision = "0250"
branch_labels = None
depends_on = None

INLINE_KEYS = ("basemapStyle", "terrain", "center", "zoom", "cameraPitch", "cameraBearing", "layers")
ACTION = "config.migrate_map_widgets"
APP_KINDS = ("app", "dashboard", "site")


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _widgets(node: object) -> list[dict]:
    # Copie figée de app.configs.document_validation.widget_nodes (une migration ne suit pas le code).
    found: list[dict] = []
    if isinstance(node, dict):
        if isinstance(node.get("widget"), str):
            found.append(node)
        for value in node.values():
            found += _widgets(value)
    elif isinstance(node, list):
        for value in node:
            found += _widgets(value)
    return found


def _has_inline(props: dict) -> bool:
    return any(props.get(k) not in (None, "", [], {}) for k in INLINE_KEYS)


def _map_document(props: dict, fallback_style: str) -> dict:
    from app.configs.schemas import BuilderConfig, MapConfig

    view: dict = {"center": props.get("center") or [2.4, 46.6], "zoom": float(props.get("zoom", 5))}
    if props.get("cameraPitch"):
        view["pitch"] = float(props["cameraPitch"])
    if props.get("cameraBearing"):
        view["bearing"] = float(props["cameraBearing"])
    raw: dict = {
        "basemap": {"style": props.get("basemapStyle") or fallback_style},
        "view": view,
        "layers": props.get("layers") or [],
    }
    if props.get("terrain"):
        raw["terrain"] = props["terrain"]
    return BuilderConfig(kind="map", map=MapConfig.model_validate(raw)).model_dump(by_alias=True, mode="json")


def _json(value):
    return value if isinstance(value, dict) else json.loads(value)


def upgrade() -> None:
    from app.ingestion.importer import default_basemap_style

    conn = op.get_bind()
    fallback_style = default_basemap_style()
    json_param = sa.bindparam("data", type_=sa.JSON)
    payload_param = sa.bindparam("payload", type_=sa.JSON)
    rows = conn.execute(sa.text(
        "SELECT c.id, c.tenant_id, c.item_id, i.owner_id, i.title, i.is_public, r.version, r.data "
        "FROM configs c JOIN items i ON i.id = c.item_id "
        "JOIN LATERAL (SELECT version, data FROM config_revisions WHERE config_id = c.id "
        "              ORDER BY version DESC LIMIT 1) r ON true "
        "WHERE c.kind IN :kinds"
    ).bindparams(sa.bindparam("kinds", expanding=True)), {"kinds": list(APP_KINDS)}).all()
    skipped = 0
    for config_id, tenant_id, app_id, owner_id, title, is_public, version, data in rows:
        doc = _json(data)
        created: list[str] = []
        for node in _widgets(doc):
            props = node.get("props") or {}
            if node.get("widget") != "map" or props.get("mapItemId") or not _has_inline(props):
                continue
            try:
                map_doc = _map_document(props, fallback_style)
            except ValidationError:
                skipped += 1
                continue
            map_id, map_config_id, now = uuid.uuid4().hex, uuid.uuid4().hex, _now()
            conn.execute(sa.text(
                "INSERT INTO items (id, tenant_id, owner_id, resource_type, title, keywords, is_public,"
                " created_at, updated_at) VALUES (:id, :t, :o, 'map', :title, '[]', :pub, :now, :now)"
            ), {"id": map_id, "t": tenant_id, "o": owner_id,
                "title": f"{title} — carte {len(created) + 1}", "pub": bool(is_public), "now": now})
            conn.execute(sa.text(
                "INSERT INTO configs (id, tenant_id, kind, item_id, current_version, created_at, updated_at)"
                " VALUES (:id, :t, 'map', :item, 1, :now, :now)"
            ), {"id": map_config_id, "t": tenant_id, "item": map_id, "now": now})
            conn.execute(sa.text(
                "INSERT INTO config_revisions (tenant_id, config_id, version, data, created_at)"
                " VALUES (:t, :c, 1, :data, :now)"
            ).bindparams(json_param), {"t": tenant_id, "c": map_config_id, "data": map_doc, "now": now})
            conn.execute(sa.text(
                "INSERT INTO item_shares (item_id, group_id, tenant_id, role, expires_at) "
                "SELECT :map, group_id, tenant_id, role, expires_at FROM item_shares WHERE item_id = :app"
            ), {"map": map_id, "app": app_id})
            conn.execute(sa.text(
                "INSERT INTO audit_log (tenant_id, actor_id, actor_kind, action, object_type, object_id,"
                " payload, created_at) VALUES (:t, NULL, 'system', 'item.create', 'item', :id, :payload, :now)"
            ).bindparams(payload_param), {"t": tenant_id, "id": map_id,
                                          "payload": {"title": f"{title} — carte", "migratedFrom": app_id}, "now": now})
            node["props"] = {k: v for k, v in props.items() if k not in INLINE_KEYS} | {"mapItemId": map_id}
            created.append(map_id)
        if not created:
            continue
        now = _now()
        conn.execute(sa.text(
            "INSERT INTO config_revisions (tenant_id, config_id, version, data, created_at)"
            " VALUES (:t, :c, :v, :data, :now)"
        ).bindparams(json_param), {"t": tenant_id, "c": config_id, "v": version + 1, "data": doc, "now": now})
        conn.execute(sa.text("UPDATE configs SET current_version = :v, updated_at = :now WHERE id = :c"),
                     {"v": version + 1, "now": now, "c": config_id})
        conn.execute(sa.text(
            "INSERT INTO audit_log (tenant_id, actor_id, actor_kind, action, object_type, object_id,"
            " payload, created_at) VALUES (:t, NULL, 'system', :a, 'config', :c, :payload, :now)"
        ).bindparams(payload_param), {"t": tenant_id, "a": ACTION, "c": config_id, "now": now,
                                      "payload": {"fromVersion": version, "toVersion": version + 1,
                                                  "mapItemIds": created}})
    if skipped:
        print(f"0251 : {skipped} widget(s) carte laissé(s) inline (couches invalides)")


def downgrade() -> None:
    conn = op.get_bind()
    kept = 0
    rows = conn.execute(sa.text(
        "SELECT object_id, payload FROM audit_log WHERE action = :a ORDER BY id DESC"
    ), {"a": ACTION}).all()
    for config_id, payload in rows:
        info = _json(payload)
        latest = conn.execute(sa.text("SELECT max(version) FROM config_revisions WHERE config_id = :c"),
                              {"c": config_id}).scalar()
        if latest != info["toVersion"]:
            kept += 1
            continue
        conn.execute(sa.text("DELETE FROM config_revisions WHERE config_id = :c AND version = :v"),
                     {"c": config_id, "v": info["toVersion"]})
        conn.execute(sa.text("UPDATE configs SET current_version = :v WHERE id = :c"),
                     {"v": info["fromVersion"], "c": config_id})
        for map_id in info["mapItemIds"]:
            map_configs = [r[0] for r in conn.execute(sa.text("SELECT id FROM configs WHERE item_id = :i"), {"i": map_id})]
            for map_config_id in map_configs:
                conn.execute(sa.text("DELETE FROM config_revisions WHERE config_id = :c"), {"c": map_config_id})
                conn.execute(sa.text("DELETE FROM configs WHERE id = :c"), {"c": map_config_id})
            conn.execute(sa.text("DELETE FROM item_shares WHERE item_id = :i"), {"i": map_id})
            conn.execute(sa.text("DELETE FROM items WHERE id = :i"), {"i": map_id})
    if kept:
        print(f"0251 downgrade : {kept} app(s) modifiée(s) depuis la migration, laissée(s) avec leurs cartes")
```

Point à vérifier en premier (piège n°3) : `audit_log` peut porter des colonnes non nulles
ajoutées par SP-L4 (`chain_seq`/`hash` sont nullables d'après le modèle) et un trigger qui
n'autorise que l'`INSERT` : le downgrade ne fait que lire `audit_log`, conforme. Si SEC (v0.4) a
retiré au rôle de migration un droit utilisé ici, le signaler au lieu de contourner.

- [ ] **Step 4 : Vert + falsification** — commande cœur type sur `tests/test_migration_0251.py`.
Falsification : supprimer la copie des `item_shares` → l'assertion `role … == "viewer"` échoue.
Remettre. Lancer aussi le comparateur modèle↔Alembic (`grep -ln "compare_metadata" core/tests`) :
0251 ne crée aucun objet de schéma, il doit rester vert.

- [ ] **Step 5 : Commit**

```bash
git add core/alembic/versions/0251_map_widget_items.py core/tests/test_migration_0251.py
git commit -m "feat(core): migration 0251, widgets carte inline convertis en items map (D13)

Nouvelle révision d'app, partage copié, audit config.migrate_map_widgets,
downgrade réversible tant que l'app n'a pas été modifiée.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10 : D13 (3/3) — le widget carte du shell rend un item `map`

**Constats :** D13, SHELL-07 (le widget reconstruit un `MapConfig` depuis ses props,
`mapWidget.tsx:337-350`).

**Files :**
- Create : `shell/src/builder/widgets/mapWidgetConfig.ts`, `shell/src/builder/widgets/mapWidgetConfig.test.ts`
- Modify : `shell/src/builder/widgets/mapWidget.tsx:57-235` (PropsPanel), `:236-427` (Component)
- Modify : `shell/src/pages/AppRuntimePage.tsx:221-224` (légende : jumelle)
- Modify : `shell/src/builder/widgets/mapWidget.test.tsx` (cas `mapItemId`), `shell/src/i18n/domains/widgets.ts`, `shell/src/i18n/en/widgets.ts`

**Interfaces :**
- Produit : `INLINE_MAP_KEYS` (mêmes clés que le cœur) ; `hasInlineMapSettings(props: Record<string, unknown>): boolean` ;
  `inlineMapConfig(props: Record<string, unknown>, fallbackStyle: string): MapConfig` ;
  `composeWidgetMapConfig(base: MapConfig, overlay: MapLayer | null): MapConfig` (une couche de la
  carte dont `collectionId` égale celui de la superposition est remplacée par la superposition,
  qui porte le cross-filter, la symbologie et le popup de l'app) ;
  `legendLayersOf(items: LayoutItem[], mapConfigs: Record<string, MapConfig | undefined>): MapLayer[]`.
- Consomme : `useMapConfig(pk)`, `useItems({ type: "map", … })`, `useCreateMap()`,
  `client.saveMapConfig(pk, config)` ; T8 (le cœur autorise la lecture invité de la carte).

- [ ] **Step 1 : Test rouge** — `mapWidgetConfig.test.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
import { describe, expect, test } from "vitest";
import type { MapConfig, MapLayer } from "../../api/types";
import { composeWidgetMapConfig, hasInlineMapSettings, inlineMapConfig, legendLayersOf } from "./mapWidgetConfig";

const vector = (id: string, collectionId: string): MapLayer =>
  ({ id, title: id, visible: true, kind: "vector", tilesUrl: "t", sourceLayer: "s", collectionId }) as MapLayer;
const base: MapConfig = {
  basemap: { style: "s.json" },
  view: { center: [4.8, 45.7], zoom: 9 },
  layers: [vector("a", "c1"), vector("b", "c2")],
};

describe("config du widget carte (D13)", () => {
  test("la superposition remplace la couche de la même collection, garde les autres", () => {
    const overlay = { ...vector("ds-x", "c1"), kind: "feature", url: "u" } as MapLayer;
    const out = composeWidgetMapConfig(base, overlay);
    expect(out.layers.map((l) => l.id)).toEqual(["b", "ds-x"]);
    expect(out.view).toEqual(base.view);
  });

  test("sans superposition, la carte est rendue telle quelle", () => {
    expect(composeWidgetMapConfig(base, null)).toEqual(base);
  });

  test("détection et lecture des réglages inline hérités", () => {
    expect(hasInlineMapSettings({ dataSourceId: "ds" })).toBe(false);
    expect(hasInlineMapSettings({ zoom: 8 })).toBe(true);
    const cfg = inlineMapConfig({ zoom: 8, basemapStyle: "x.json" }, "fallback.json");
    expect(cfg.basemap.style).toBe("x.json");
    expect(cfg.view).toMatchObject({ center: [2.4, 46.6], zoom: 8 });
  });

  test("la légende de la page lit les couches de la carte référencée", () => {
    const items = [{ id: "w", widget: "map", x: 0, y: 0, w: 1, h: 1, props: { mapItemId: "m1" } }];
    expect(legendLayersOf(items as never, { m1: base }).map((l) => l.id)).toEqual(["a", "b"]);
  });
});
```

- [ ] **Step 2 : Constater l'échec** — `cd shell && npx vitest run src/builder/widgets/mapWidgetConfig.test.ts`.

- [ ] **Step 3 : Implémentation** — `mapWidgetConfig.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
// D13 : le widget carte référence un item `map` (props.mapItemId). Les réglages inline
// (fond, terrain, vue, couches) ne sont plus produits par le builder ; ils restent lus pour
// une config importée ou écrite par un agent avant conversion (cf. migration 0251).
import type { LayoutItem, MapConfig, MapLayer, MapTerrainConfig } from "../../api/types";

export const INLINE_MAP_KEYS = [
  "basemapStyle", "terrain", "center", "zoom", "cameraPitch", "cameraBearing", "layers",
] as const;

export function hasInlineMapSettings(props: Record<string, unknown>): boolean {
  return INLINE_MAP_KEYS.some((k) => {
    const v = props[k];
    return v !== undefined && v !== null && v !== "" && !(Array.isArray(v) && v.length === 0);
  });
}

export function inlineMapConfig(props: Record<string, unknown>, fallbackStyle: string): MapConfig {
  return {
    basemap: { style: String(props.basemapStyle ?? fallbackStyle) },
    terrain: (props.terrain as MapTerrainConfig | null | undefined) ?? null,
    view: {
      center: (props.center as [number, number] | undefined) ?? [2.4, 46.6],
      zoom: Number(props.zoom ?? 5),
      pitch: Number(props.cameraPitch ?? 0),
      bearing: Number(props.cameraBearing ?? 0),
    },
    layers: (props.layers as MapLayer[] | undefined) ?? [],
  };
}

function collectionOf(layer: MapLayer): string | undefined {
  return (layer as { collectionId?: string }).collectionId;
}

export function composeWidgetMapConfig(base: MapConfig, overlay: MapLayer | null): MapConfig {
  if (!overlay) return base;
  const replaced = collectionOf(overlay);
  return {
    ...base,
    layers: [...base.layers.filter((l) => !replaced || collectionOf(l) !== replaced), overlay],
  };
}

export function legendLayersOf(
  items: LayoutItem[],
  mapConfigs: Record<string, MapConfig | undefined>,
): MapLayer[] {
  return items
    .filter((item) => item.widget === "map")
    .flatMap((item) => {
      const ref = item.props.mapItemId;
      if (typeof ref === "string" && ref) return mapConfigs[ref]?.layers ?? [];
      return (item.props.layers as MapLayer[] | undefined) ?? [];
    })
    .filter((layer) => layer.visible);
}
```

(vérifier le nom réel du type de terrain exporté par `api/types.ts` — `MapTerrainConfig` est déjà
importé par `mapWidget.tsx` — et le type `LayoutItem` ; ajuster les imports.)

`mapWidget.tsx`, **Component** : remplacer la construction `const config: MapConfig = {…}`
(l. 337-367) par :

```tsx
      const mapItemId = typeof props.mapItemId === "string" && props.mapItemId ? props.mapItemId : null;
      const mapItem = useMapConfig(mapItemId ?? "", { enabled: mapItemId !== null });
      const overlay: MapLayer | null = url
        ? ({
            id: `ds-${String(props.dataSourceId)}`,
            title: t("widgetMap.layerTitle"),
            visible: true,
            kind: "feature" as const,
            url,
            renderAs,
            ...(symbology ? { symbology } : {}),
            popup: props.popup as PopupConfig | undefined,
            collectionId: ctx.data?.collectionId,
            pkColumn: ctx.data?.pkColumn,
          } as MapLayer)
        : null;
      const base = mapItemId ? mapItem.data : inlineMapConfig(props, fallbackStyle);
      if (mapItemId && mapItem.isError) {
        return <p className="text-xs text-danger">{t("widgetMap.mapItemError")}</p>;
      }
      if (!base) {
        return <div className="text-xs text-ink-2">{t("widgetMap.loadingFallback")}</div>;
      }
      const composed = composeWidgetMapConfig(base, overlay);
      const config: MapConfig = {
        ...composed,
        basemap: { style: basemapOverride ?? composed.basemap.style },
        layers: composed.layers.map((l) =>
          l.kind === "feature" && l.timeField
            ? { ...l, url: withTimeRange(l.url, l.timeField, analyticsCtx.timeRange) }
            : l,
        ),
      };
```

Les hooks (`useMapConfig`) doivent être appelés **avant** le `return` anticipé existant
(`if (ctx.data?.error) return …`, l. 316) : déplacer les deux lignes `mapItemId`/`mapItem` juste
après `const dataSourceId = …` (règle des hooks). Remplacer `authorSetView` par
`const authorSetView = mapItemId !== null || props.center !== undefined || props.zoom !== undefined;`
(la vue d'une carte référencée est celle de la carte : pas d'auto-cadrage). Importer
`useMapConfig` depuis `../../api/hooks`.

**PropsPanel** : en tête du panneau, après `DataSourceSelect`, insérer le bloc ci-dessous et
n'afficher `BasemapSelect`, `TerrainPanel`, `CameraControls`, les champs centre/zoom et la section
« Couches additionnelles » (`LayersPanel`) **que si** `hasInlineMapSettings(props) && !props.mapItemId`
(config héritée encore inline) ; `MapSymbologyEditor` et `PopupEditor` restent toujours visibles
(ils décrivent la superposition de la source de l'app).

```tsx
          <MapItemSection props={props} onChange={onChange} fallbackStyle={fallbackStyle} />
```

avec, dans le même fichier (au-dessus de `registerMapWidget`) :

```tsx
function MapItemSection({
  props,
  onChange,
  fallbackStyle,
}: {
  props: Record<string, unknown>;
  onChange: (next: Record<string, unknown>) => void;
  fallbackStyle: string;
}) {
  const client = useItemClient();
  const { username } = useAuth();
  const maps = useItems({ type: "map", scope: "all", page: 1, pageSize: 100, sort: "title" });
  const createMap = useCreateMap();
  const mapItemId = typeof props.mapItemId === "string" ? props.mapItemId : "";
  const withoutInline = () =>
    Object.fromEntries(Object.entries(props).filter(([k]) => !(INLINE_MAP_KEYS as readonly string[]).includes(k)));

  async function newMap(fromInline: boolean) {
    const item = await createMap.mutateAsync({ title: t("widgetMap.newMapTitle"), owner: username ?? "" });
    if (fromInline) await client.saveMapConfig(item.pk, inlineMapConfig(props, fallbackStyle));
    onChange({ ...withoutInline(), mapItemId: item.pk });
  }

  return (
    <div className="flex flex-col gap-2 border-b border-rule pb-2">
      <label className="flex flex-col gap-1">
        {t("widgetMap.mapItemLabel")}
        <NativeSelect
          className="h-9 rounded-md border border-control bg-surface px-3 text-sm text-ink"
          value={mapItemId}
          onChange={(e) => onChange({ ...withoutInline(), mapItemId: e.target.value || undefined })}
        >
          <option value="">{t("widgetMap.noMapItem")}</option>
          {(maps.data?.items ?? []).map((m) => (
            <option key={m.pk} value={m.pk}>
              {m.title}
            </option>
          ))}
        </NativeSelect>
      </label>
      <div className="flex flex-wrap gap-2">
        {mapItemId ? (
          <a href={`/maps/${mapItemId}`} target="_blank" rel="noopener noreferrer" className="text-accent hover:underline">
            {t("widgetMap.editMapItem")}
          </a>
        ) : hasInlineMapSettings(props) ? (
          <Button size="sm" variant="outline" disabled={createMap.isPending} onClick={() => void newMap(true)}>
            {t("widgetMap.convertInline")}
          </Button>
        ) : (
          <Button size="sm" variant="outline" disabled={createMap.isPending} onClick={() => void newMap(false)}>
            {t("widgetMap.createMapItem")}
          </Button>
        )}
      </div>
    </div>
  );
}
```

(vérifier les noms réels : `ListItemsParams` — champs `scope`, `page`, `pageSize`, `sort` —,
`NativeSelect` (`../../ui/kit/NativeSelect`), `useAuth` (`../../auth/useAuth`), `Button`.)
Clés i18n fr/en : `widgetMap.mapItemLabel` « Carte » / « Map », `widgetMap.noMapItem`
« Aucune (vue par défaut) » / « None (default view) », `widgetMap.editMapItem`
« Modifier la carte » / « Edit the map », `widgetMap.convertInline`
« Convertir ces réglages en carte » / « Convert these settings to a map »,
`widgetMap.createMapItem` « Nouvelle carte » / « New map », `widgetMap.newMapTitle`
« Carte de l'app » / « App map », `widgetMap.mapItemError`
« Carte introuvable ou non partagée. » / « Map not found or not shared. ».

`AppRuntimePage.tsx:221-224` : remplacer le calcul de `legendLayers` par
`legendLayersOf(legendLayout.items, mapConfigsById)` où `mapConfigsById` provient de
`useQueries` sur les `mapItemId` des widgets de la page (clé `["map", pk]`, même clé que
`useMapConfig`, donc cache partagé avec le widget) :

```tsx
  const pageMapIds = [...new Set(
    (pageId ? getPageLayout(query.data, pageId) : query.data?.layout)?.items
      .map((i) => i.props.mapItemId)
      .filter((v): v is string => typeof v === "string" && v !== "") ?? [],
  )];
  const mapQueries = useQueries({
    queries: pageMapIds.map((pk) => ({ queryKey: ["map", pk], queryFn: () => client.getMapConfig(pk) })),
  });
  const mapConfigsById = Object.fromEntries(pageMapIds.map((pk, i) => [pk, mapQueries[i]?.data]));
```

à placer **avant** les retours anticipés du composant (règle des hooks), `query.data` pouvant
être indéfini à ce stade (d'où les `?.`) ; `client` = `useItemClient()`.

- [ ] **Step 4 : Test du widget** — dans `mapWidget.test.tsx`, ajouter (patron existant du
fichier pour monter `Component` avec un `ctx` et MSW) un cas : `props = { dataSourceId: "ds", mapItemId: "m1" }`,
`GET /v1/configs/by-item/m1` renvoie une carte de style `"item-style.json"` ; vérifier via le mock
de `MapView` (déjà utilisé par le fichier) que la config reçue a `basemap.style === "item-style.json"`
et que la couche de superposition `ds-ds` est présente. Second cas : `mapItemId` en 404 → texte
« Carte introuvable ou non partagée. ».

- [ ] **Step 5 : Falsification** — dans `composeWidgetMapConfig`, ne plus filtrer : le premier test
de `mapWidgetConfig.test.ts` échoue (couche `a` en double). Remettre.

- [ ] **Step 6 : Vert** — `cd shell && npx vitest run src/builder/widgets/mapWidgetConfig.test.ts src/builder/widgets/mapWidget.test.tsx src/pages/AppRuntimePage.test.tsx` ;
`cd shell && npx tsc --noEmit -p .` (le cast `as MapLayer` de la superposition doit compiler sans `any`).

- [ ] **Step 7 : Commit**

```bash
git add shell/src/builder/widgets/mapWidgetConfig.ts shell/src/builder/widgets/mapWidgetConfig.test.ts \
  shell/src/builder/widgets/mapWidget.tsx shell/src/builder/widgets/mapWidget.test.tsx \
  shell/src/pages/AppRuntimePage.tsx shell/src/i18n/domains/widgets.ts shell/src/i18n/en/widgets.ts
git commit -m "feat(shell): le widget carte rend un item map référencé (D13)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 11 : « Nouveau » à quatre choix (Carte, App, Données, Pipeline)

**Constats :** UX-09 (sept kinds dans « Nouveau », dont « Requête visuelle » et trois variantes
d'app), UX-22 (une seule notion d'App pour l'utilisateur), UX-05 (gabarits avec données).

**Files :**
- Modify : `shell/src/shell/NewItemButton.tsx` (type `Kind`, sélecteur, `submit`)
- Modify : `shell/src/shell/NewItemButton.test.tsx`, `shell/src/i18n/domains/admin.ts`, `shell/src/i18n/en/admin.ts`

**Interfaces :**
- Consomme : `TEMPLATES` et `featuredTemplates()` (T6, `builder/templates.ts`),
  `useInstantiateTemplate()` (T5), `useCreateItem()` (existant).
- Produit : `type Kind = "map" | "app" | "dataset" | "pipeline"` ; valeur du sélecteur de
  gabarit : `"blank:app" | "blank:dashboard" | "blank:site" | <id de gabarit>` ; le kind réel
  envoyé au cœur est tiré du gabarit (`tpl.kind`) ou du suffixe `blank:` ; mode du pipeline
  `"graph" | "visual"` (T12 fournit la route `/pipelines/new/visual`).

- [ ] **Step 1 : Tests rouges** — dans `NewItemButton.test.tsx` (patron du fichier : rendu dans
`renderWithProviders`, MSW sur `https://core.test/v1`), ajouter :

```tsx
test("le sélecteur de type n'offre que quatre choix", async () => {
  renderNewItem();
  await userEvent.click(screen.getByRole("button", { name: "Nouveau" }));
  const options = within(screen.getByLabelText("Type")).getAllByRole("option").map((o) => o.textContent);
  expect(options).toEqual(["App", "Carte", "Données partagées", "Pipeline"]);
});

test("une app créée depuis un gabarit vedette avec données appelle l'instanciation", async () => {
  const seen: unknown[] = [];
  server.use(
    http.post("https://core.test/v1/templates/suivi-de-chantier/instances", async ({ request }) => {
      seen.push(await request.json());
      return HttpResponse.json({ itemId: "app-9", kind: "app" }, { status: 201 });
    }),
  );
  renderNewItem();
  await userEvent.click(screen.getByRole("button", { name: "Nouveau" }));
  await userEvent.type(screen.getByLabelText("Titre"), "Chantiers");
  await userEvent.selectOptions(screen.getByLabelText("Gabarit"), "suivi-de-chantier");
  await userEvent.click(screen.getByLabelText("Avec des données d'exemple"));
  await userEvent.click(screen.getByRole("button", { name: "Créer" }));
  await waitFor(() => expect(seen).toEqual([{ title: "Chantiers", withSample: true }]));
  expect(mockNavigate).toHaveBeenCalledWith("/apps/app-9/edit");
});

test("« Site vide » crée un item de kind site avec son slug", async () => {
  const bodies: Record<string, unknown>[] = [];
  server.use(
    http.post("https://core.test/v1/configs", async ({ request }) => {
      bodies.push((await request.json()) as Record<string, unknown>);
      return HttpResponse.json(createdConfigFixture("site-1"), { status: 201 });
    }),
  );
  renderNewItem();
  await userEvent.click(screen.getByRole("button", { name: "Nouveau" }));
  await userEvent.type(screen.getByLabelText("Titre"), "Mon site");
  await userEvent.selectOptions(screen.getByLabelText("Gabarit"), "blank:site");
  await userEvent.click(screen.getByRole("button", { name: "Créer" }));
  await waitFor(() => expect(bodies[0]).toMatchObject({ slug: "mon-site" }));
  expect((bodies[0].config as { kind: string }).kind).toBe("site");
});

test("un pipeline en mode visuel ouvre l'éditeur visuel", async () => {
  renderNewItem();
  await userEvent.click(screen.getByRole("button", { name: "Nouveau" }));
  await userEvent.selectOptions(screen.getByLabelText("Type"), "pipeline");
  await userEvent.type(screen.getByLabelText("Titre"), "Filtre");
  await userEvent.click(screen.getByLabelText("Mode visuel (sans code)"));
  await userEvent.click(screen.getByRole("button", { name: "Créer" }));
  expect(mockNavigate).toHaveBeenCalledWith("/pipelines/new/visual", { state: { title: "Filtre" } });
});
```

`renderNewItem`, `mockNavigate` et `createdConfigFixture` : réutiliser les aides déjà présentes
dans le fichier (lire son en-tête) ; si `createdConfigFixture` n'existe pas, l'écrire en tête de
fichier à partir de la réponse `POST /configs` déjà mockée par un test existant du fichier. Les
libellés « Type », « Titre », « Gabarit », « Nouveau », « Créer » sont ceux du catalogue fr actuel
(`catalog.typeLabel`, `newItem.*`) : vérifier et aligner les chaînes du test sur le catalogue.

- [ ] **Step 2 : Constater l'échec** — `cd shell && npx vitest run src/shell/NewItemButton.test.tsx`.

- [ ] **Step 3 : Implémentation** — dans `NewItemButton.tsx` :

```tsx
type Kind = "map" | "app" | "dataset" | "pipeline";
type AppKind = "app" | "dashboard" | "site";
const BLANK_PREFIX = "blank:";

function appKindOf(choice: string): AppKind {
  if (choice.startsWith(BLANK_PREFIX)) return choice.slice(BLANK_PREFIX.length) as AppKind;
  return TEMPLATES.find((tpl) => tpl.id === choice)?.kind ?? "app";
}
```

État : remplacer `templateId` par `appChoice` (défaut `"blank:app"`), ajouter
`const [withSample, setWithSample] = useState(true)` et
`const [pipelineMode, setPipelineMode] = useState<"graph" | "visual">("graph")`.
Dérivés : `const appKind = appKindOf(appChoice)`,
`const templateId = appChoice.startsWith(BLANK_PREFIX) ? "" : appChoice`,
`const isFeatured = featuredTemplates().some((tpl) => tpl.id === templateId)`,
`const useSample = kind === "app" && isFeatured && withSample`. Les sources à lier
(`templateSources`) ne sont demandées que si `!useSample` (le cœur lie lui-même les données
d'exemple). Partout où le code testait `kind === "site"`, tester `kind === "app" && appKind === "site"`.

Le `<select>` de type (remplacé par `NativeSelect` si le fichier y est passé entre-temps) :

```tsx
              {canCreateApp && <option value="app">{t("newItem.appOption")}</option>}
              {canCreateMap && <option value="map">{t("newItem.mapOption")}</option>}
              {canCreateDataset && <option value="dataset">{t("newItem.datasetSharedOption")}</option>}
              {canCreatePipeline && <option value="pipeline">{t("newItem.pipelineOption")}</option>}
```

Le sélecteur de gabarit (affiché si `kind === "app"`) :

```tsx
              <option value="blank:app">{t("newItem.blankApp")}</option>
              <option value="blank:dashboard">{t("newItem.blankDashboard")}</option>
              <option value="blank:site">{t("newItem.blankSite")}</option>
              <optgroup label={t("newItem.featuredGroup")}>
                {featuredTemplates().map((tpl) => (
                  <option key={tpl.id} value={tpl.id}>{tpl.name}</option>
                ))}
              </optgroup>
              <optgroup label={t("newItem.otherTemplatesGroup")}>
                {TEMPLATES.filter((tpl) => !featuredTemplates().includes(tpl)).map((tpl) => (
                  <option key={tpl.id} value={tpl.id}>{tpl.name}</option>
                ))}
              </optgroup>
```

suivi, si `isFeatured`, de :

```tsx
            <label className="flex items-center gap-2 text-sm text-ink">
              <input type="checkbox" checked={withSample} onChange={(e) => setWithSample(e.target.checked)} />
              {t("newItem.withSample")}
            </label>
```

et, si `kind === "pipeline"`, d'un groupe de deux radios `name="pipeline-mode"` (« Graphe
d'opérations » / « Mode visuel (sans code) »). Dans `submit`, remplacer les branches
`pipeline`/`visual-query` par :

```tsx
    if (kind === "pipeline") {
      close();
      void navigate(pipelineMode === "visual" ? "/pipelines/new/visual" : "/pipelines/new", {
        state: { title: clean },
      });
      return;
    }
    if (useSample) {
      try {
        const created = await instantiate.mutateAsync({
          templateId,
          title: clean,
          withSample: true,
          ...(appKind === "site" ? { slug } : {}),
        });
        close();
        void navigate(`/apps/${created.itemId}/edit`);
      } catch {
        // erreur affichée via instantiate.isError
      }
      return;
    }
```

et dans l'appel `create.mutateAsync({ kind, … })` passer `kind: appKind`. Ajouter
`instantiate.isPending` à `busy` et `instantiate.error` au message d'erreur affiché
(`apiErrorMessage`). Retirer `canCreateVisualQuery` (plus d'option) ; le texte d'explication de
`automation.manage` (l. 117) reste attaché à l'option Pipeline.

Clés i18n fr/en (`admin.ts`) : `newItem.appOption` devient « App » / « App » ;
`newItem.blankApp` « App vide » / « Blank app » ; `newItem.blankDashboard`
« Tableau de bord vide » / « Blank dashboard » ; `newItem.blankSite` « Site vide » / « Blank site » ;
`newItem.featuredGroup` « Prêts à l'emploi » / « Ready to use » ; `newItem.otherTemplatesGroup`
« Autres gabarits » / « Other templates » ; `newItem.withSample`
« Avec des données d'exemple » / « With sample data » ; `newItem.pipelineModeGraph`
« Graphe d'opérations » / « Operation graph » ; `newItem.pipelineModeVisual`
« Mode visuel (sans code) » / « Visual mode (no code) ». Supprimer `newItem.dashboardOption`,
`newItem.siteOption`, `newItem.datasetVisualQueryOption` des deux catalogues (le détecteur i18n
signale les clés orphelines).

- [ ] **Step 4 : Falsification** — forcer `useSample` à `false` : le deuxième test échoue (aucun
appel à `/instances`). Remettre.

- [ ] **Step 5 : Vert** — `cd shell && npx vitest run src/shell/NewItemButton.test.tsx src/i18n` ;
`cd shell && npm run lint`.

- [ ] **Step 6 : Commit**

```bash
git add shell/src/shell/NewItemButton.tsx shell/src/shell/NewItemButton.test.tsx \
  shell/src/i18n/domains/admin.ts shell/src/i18n/en/admin.ts
git commit -m "feat(shell): « Nouveau » propose quatre choix, l'app se crée depuis un gabarit (UX-09)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 12 : la requête visuelle devient un mode de l'éditeur de pipeline

**Constats :** UX-22 (« Requête visuelle » présentée comme un type à part alors qu'elle produit
un pipeline), UX-09.

**Files :**
- Create : `shell/src/pages/pipeline/PipelineModeSwitch.tsx`, `shell/src/pages/pipeline/PipelineModeSwitch.test.tsx`
- Modify : `shell/src/shell/routes.tsx:285-291` (routes), `shell/src/shell/resolvePipelineEditorPath.ts:17`,
  `shell/src/shell/resolvePipelineEditorPath.test.ts`, `shell/src/shell/RouteTitle.tsx`,
  `shell/src/shell/routeReachability.test.ts`, la page du pipeline (`PipelineEditRoute`/`PipelineNewRoute`
  → composant de page réel, `grep -n "PipelineEditRoute\|PipelineNewRoute" shell/src/shell/routes.tsx`),
  la page du wizard (`VisualQueryWizard*Route`), `shell/src/pages/DatasetEditPage.tsx` (lien vers le wizard),
  `docs/revue/inventaire-fonctionnalites.jsonl` (route shell déplacée)

**Interfaces :**
- Produit : routes `/pipelines/new/visual` et `/pipelines/:pk/visual` ;
  `/datasets/visual-query/new` → redirection `/pipelines/new/visual` (state conservé),
  `/datasets/visual-query/:pipelinePk/edit` → redirection `/pipelines/:pipelinePk/visual` ;
  `PipelineModeSwitch({ pk, mode, visualAvailable }: { pk?: string; mode: "graph" | "visual"; visualAvailable: boolean })`.
- Consomme : `decompilePipelineToWizardState` (existant) pour décider si le mode visuel est disponible
  sur un pipeline existant.

- [ ] **Step 1 : Tests rouges** — `PipelineModeSwitch.test.tsx` :

```tsx
// SPDX-License-Identifier: Apache-2.0
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { expect, test } from "vitest";
import { PipelineModeSwitch } from "./PipelineModeSwitch";

test("lie les deux modes d'un pipeline existant", () => {
  render(<MemoryRouter><PipelineModeSwitch pk="p1" mode="graph" visualAvailable /></MemoryRouter>);
  expect(screen.getByRole("link", { name: "Mode visuel" })).toHaveAttribute("href", "/pipelines/p1/visual");
  expect(screen.getByRole("link", { name: "Graphe" })).toHaveAttribute("aria-current", "page");
});

test("le mode visuel est verrouillé et expliqué quand le pipeline dépasse le wizard", () => {
  render(<MemoryRouter><PipelineModeSwitch pk="p1" mode="graph" visualAvailable={false} /></MemoryRouter>);
  expect(screen.queryByRole("link", { name: "Mode visuel" })).toBeNull();
  expect(screen.getByText(/trop complexe pour le mode visuel/)).toBeInTheDocument();
});
```

Dans `resolvePipelineEditorPath.test.ts`, remplacer l'attendu `/datasets/visual-query/pl-1/edit`
par `/pipelines/pl-1/visual`. Dans `shell/src/shell/routes.test.tsx` (ou `createAppRouter.test.tsx`,
selon le fichier qui teste déjà les redirections de T2), ajouter :
`/datasets/visual-query/new` → pathname `/pipelines/new/visual` et
`/datasets/visual-query/p9/edit` → `/pipelines/p9/visual`.

- [ ] **Step 2 : Constater l'échec** — `cd shell && npx vitest run src/pages/pipeline/PipelineModeSwitch.test.tsx src/shell/resolvePipelineEditorPath.test.ts src/shell/routes.test.tsx`.

- [ ] **Step 3 : Implémentation** — `PipelineModeSwitch.tsx` :

```tsx
// SPDX-License-Identifier: Apache-2.0
// UX-22 : la requête visuelle n'est plus un type d'item ; c'est un mode d'édition du pipeline.
import { Link } from "react-router-dom";
import { t } from "../../i18n";

const linkClass = "rounded-md px-3 py-1 text-sm aria-[current=page]:bg-surface-2 aria-[current=page]:font-medium";

export function PipelineModeSwitch({
  pk,
  mode,
  visualAvailable,
}: {
  pk?: string;
  mode: "graph" | "visual";
  visualAvailable: boolean;
}) {
  const base = pk ? `/pipelines/${encodeURIComponent(pk)}` : "/pipelines/new";
  const graphHref = pk ? `${base}/edit` : base;
  return (
    <nav aria-label={t("pipelineMode.label")} className="flex items-center gap-1">
      <Link to={graphHref} aria-current={mode === "graph" ? "page" : undefined} className={linkClass}>
        {t("pipelineMode.graph")}
      </Link>
      {visualAvailable ? (
        <Link to={`${base}/visual`} aria-current={mode === "visual" ? "page" : undefined} className={linkClass}>
          {t("pipelineMode.visual")}
        </Link>
      ) : (
        <span className="text-xs text-ink-2">{t("pipelineMode.visualUnavailable")}</span>
      )}
    </nav>
  );
}
```

Clés i18n (domaine `automation`, fr/en) : `pipelineMode.label` « Mode d'édition » / « Editing mode » ;
`pipelineMode.graph` « Graphe » / « Graph » ; `pipelineMode.visual` « Mode visuel » / « Visual mode » ;
`pipelineMode.visualUnavailable` « Ce pipeline est trop complexe pour le mode visuel. » /
« This pipeline is too complex for visual mode. ».

`routes.tsx` :

```tsx
        <Route path="/pipelines/new" element={<PipelineNewRoute />} />
        <Route path="/pipelines/new/visual" element={<VisualQueryWizardNewRoute />} />
        <Route path="/pipelines/:pk/edit" element={<PipelineEditRoute />} />
        <Route path="/pipelines/:pipelinePk/visual" element={<VisualQueryWizardEditRoute />} />
        <Route path="/datasets/visual-query/new" element={<RedirectPreservingState to="/pipelines/new/visual" />} />
        <Route path="/datasets/visual-query/:pipelinePk/edit" element={<VisualQueryLegacyRedirect />} />
```

avec, dans le même fichier (à côté des redirections de T2) :

```tsx
function RedirectPreservingState({ to }: { to: string }) {
  const location = useLocation();
  return <Navigate to={to} replace state={location.state} />;
}

function VisualQueryLegacyRedirect() {
  const { pipelinePk = "" } = useParams();
  return <Navigate to={`/pipelines/${encodeURIComponent(pipelinePk)}/visual`} replace />;
}
```

(si T2 a déjà posé une aide de redirection générique, la réutiliser au lieu de
`RedirectPreservingState`.) `resolvePipelineEditorPath.ts:17` :
`return wizardState !== null ? \`/pipelines/${pk}/visual\` : \`/pipelines/${pk}/edit\`;`.

Pages : en tête de la page du pipeline (graphe), rendre
`<PipelineModeSwitch pk={pk} mode="graph" visualAvailable={wizardState !== null} />` où
`wizardState = useMemo(() => config ? decompilePipelineToWizardState(config) : null, [config])`
(import dynamique inutile ici : la page du pipeline charge déjà le compilateur, à vérifier ; sinon
utiliser `useQuery({ queryKey: ["wizard-state", pk], queryFn: async () => (await import(...)).decompilePipelineToWizardState(config) })`).
Pour un pipeline neuf (`pk` absent) : `visualAvailable` vaut `true`. En tête du wizard :
`<PipelineModeSwitch pk={pipelinePk} mode="visual" visualAvailable />`. Mettre à jour
`RouteTitle.tsx` (motifs `/pipelines/new/visual`, `/pipelines/:pk/visual` → titre
`visualQuery.title` existant), le lien de `DatasetEditPage.tsx`
(`grep -n "visual-query" shell/src/pages/DatasetEditPage.tsx`) et **tout** autre lien
(`grep -rn "datasets/visual-query" shell/src e2e`) ; les specs E2E qui naviguent sur l'ancienne
URL restent valides (redirection) mais leurs assertions d'URL sont mises à jour.
`routeReachability.test.ts` : ajouter les deux nouvelles routes, marquer les anciennes comme
redirections. Inventaire : remplacer les surfaces shell `/datasets/visual-query/*` par
`/pipelines/new/visual` et `/pipelines/:pk/visual` (même fonctionnalité, même `id`).

- [ ] **Step 4 : Vert** — commande du Step 2 + `src/shell/routeReachability.test.ts src/pages/DatasetEditPage.test.tsx` ;
`cd core && PYTHONPATH=. uv run pytest tests/test_feature_inventory.py -q`.

- [ ] **Step 5 : Commit**

```bash
git add shell/src/pages/pipeline/PipelineModeSwitch.tsx shell/src/pages/pipeline/PipelineModeSwitch.test.tsx \
  shell/src/shell/routes.tsx shell/src/shell/routes.test.tsx shell/src/shell/resolvePipelineEditorPath.ts \
  shell/src/shell/resolvePipelineEditorPath.test.ts shell/src/shell/RouteTitle.tsx \
  shell/src/shell/routeReachability.test.ts shell/src/pages/DatasetEditPage.tsx \
  shell/src/i18n/domains/automation.ts shell/src/i18n/en/automation.ts docs/revue/inventaire-fonctionnalites.jsonl
git commit -m "feat(shell): la requête visuelle devient le mode visuel du pipeline (UX-22)

Les URL /datasets/visual-query/* redirigent vers /pipelines/*/visual.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

(ajouter au `git add` les fichiers de page du pipeline et du wizard réellement modifiés.)

---

### Task 13 : panneau « Démarrer » sur l'Accueil d'un créateur sans contenu, accueil lecteur

**Constats :** UX-03 (premier écran vide pour un nouveau créateur : aucune action évidente),
UX-06 (le lecteur atterrit sur un catalogue d'outils de création), D3 (accueil lecteur).

**Files :**
- Create : `shell/src/pages/catalog/StartPanel.tsx`, `shell/src/pages/catalog/StartPanel.test.tsx`
- Modify : `shell/src/pages/CatalogPage.tsx` (rendu du panneau ; état vide lecteur),
  `shell/src/shell/ImportFileButton.tsx:498` (`id="import-file-trigger"` sur le déclencheur),
  `shell/src/i18n/domains/catalog.ts`, `shell/src/i18n/en/catalog.ts`

**Interfaces :**
- Consomme : `useInstantiateTemplate()` (T5), `useItems(params, opts)`, `useMe()` (privilèges),
  `useInstanceInfo()` (`copilotEnabled`) ; `/create?copilot=1` ouvre le copilote « créer » (T18).
- Produit : `StartPanel()` (sans props) ; règle d'affichage
  `showStart = canCreate && ownedTotal === 0 && !activeFilter` où `ownedTotal` vient de
  `useItems({ scope: "mine", page: 1, pageSize: 1 })` et
  `canCreate = privileges.includes("apps.manage") || privileges.includes("maps.manage")`.

- [ ] **Step 1 : Test rouge** — `StartPanel.test.tsx` :

```tsx
// SPDX-License-Identifier: Apache-2.0
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { expect, test, vi } from "vitest";
import { server } from "../../test/msw";
import { renderWithProviders } from "../../test/renderWithProviders";
import { StartPanel } from "./StartPanel";

const navigate = vi.fn();
vi.mock("react-router-dom", async (orig) => ({
  ...(await orig<typeof import("react-router-dom")>()),
  useNavigate: () => navigate,
}));

test("trois chemins ; « Explorer un exemple » ouvre une app prête", async () => {
  server.use(
    http.post("https://core.test/v1/templates/tableau-de-bord-territorial/instances", () =>
      HttpResponse.json({ itemId: "ex-1", kind: "dashboard" }, { status: 201 }),
    ),
  );
  renderWithProviders(<StartPanel />);
  expect(screen.getByRole("heading", { name: "Démarrer" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: /Importer un fichier/ })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /Décrire ce que je veux/ })).toHaveAttribute("href", "/create?copilot=1");
  await userEvent.click(screen.getByRole("button", { name: /Explorer un exemple/ }));
  await waitFor(() => expect(navigate).toHaveBeenCalledWith("/apps/ex-1"));
});
```

(chemins d'import `server`/`renderWithProviders` : ceux utilisés par les tests voisins de
`pages/catalog/`, vérifier.) Dans `CatalogPage.test.tsx`, ajouter : (a) créateur sans item
possédé → `StartPanel` visible ; (b) même créateur avec `?q=x` → absent ; (c) profil Lecteur (sans
`apps.manage`/`maps.manage`) et catalogue vide → texte « Rien n'a encore été partagé avec vous. »
et aucun bouton « Nouveau ».

- [ ] **Step 2 : Constater l'échec** — `cd shell && npx vitest run src/pages/catalog/StartPanel.test.tsx src/pages/CatalogPage.test.tsx`.

- [ ] **Step 3 : Implémentation** — `StartPanel.tsx` :

```tsx
// SPDX-License-Identifier: Apache-2.0
// UX-03 : trois chemins vers une première app utile, pour un créateur qui n'a encore rien.
import { Link, useNavigate } from "react-router-dom";
import { useInstanceInfo, useInstantiateTemplate } from "../../api/hooks";
import { apiErrorMessage } from "../../api/apiErrorMessage";
import { Button } from "../../ui/kit/Button";
import { Panel } from "../../ui/kit/Panel";
import { t } from "../../i18n";

const EXAMPLE_TEMPLATE = "tableau-de-bord-territorial";

export function StartPanel() {
  const navigate = useNavigate();
  const instantiate = useInstantiateTemplate();
  const copilotEnabled = useInstanceInfo().data?.copilotEnabled === true;

  async function explore() {
    const created = await instantiate.mutateAsync({
      templateId: EXAMPLE_TEMPLATE,
      title: t("start.exampleTitle"),
      withSample: true,
    });
    void navigate(`/apps/${created.itemId}`);
  }

  return (
    <Panel className="flex flex-col gap-3 p-4">
      <h2 className="text-lg font-semibold text-ink">{t("start.title")}</h2>
      <p className="text-sm text-ink-2">{t("start.lead")}</p>
      <div className="grid gap-3 sm:grid-cols-3">
        <Button variant="outline" onClick={() => document.getElementById("import-file-trigger")?.click()}>
          {t("start.import")}
        </Button>
        <Button variant="outline" disabled={instantiate.isPending} onClick={() => void explore().catch(() => undefined)}>
          {t("start.explore")}
        </Button>
        {copilotEnabled ? (
          <Link to="/create?copilot=1" className="inline-flex h-9 items-center justify-center rounded-md border border-control px-3 text-sm text-ink">
            {t("start.describe")}
          </Link>
        ) : (
          <Link to="/create" className="inline-flex h-9 items-center justify-center rounded-md border border-control px-3 text-sm text-ink">
            {t("start.browseTemplates")}
          </Link>
        )}
      </div>
      {instantiate.isError && (
        <p role="alert" className="text-sm text-danger">{apiErrorMessage(instantiate.error)}</p>
      )}
    </Panel>
  );
}
```

Le test fixe `copilotEnabled` via le mock MSW de `GET /v1/instance` du fichier de test (ajouter
`copilotEnabled: true` à la réponse). Vérifier que `Panel` accepte `className` (sinon envelopper
dans un `<section>`).

`CatalogPage.tsx` : en mode non `fixedType`, au-dessus de la liste,
`{showStart && <StartPanel />}` (règle d'affichage de l'en-tête de tâche). Le bouton « Importer »
du panneau suppose qu'`ImportFileButton` est monté dans le chrome de la page (c'est le cas dans
`TopBar`/actions de l'Accueil, à vérifier) ; ajouter `id="import-file-trigger"` au `<Button>` de
`ImportFileButton.tsx:498` (T4 en dépend déjà ; si T4 l'a posé, ne rien refaire). État vide
lecteur : quand `!canCreate` et que la liste est vide sans filtre, remplacer l'état vide actuel
par `EmptyState` (kit) avec `t("start.readerEmpty")`.

Clés i18n fr/en (`catalog`) : `start.title` « Démarrer » / « Get started » ; `start.lead`
« Trois façons d'obtenir une première app utile en quelques minutes. » / « Three ways to a first
useful app in minutes. » ; `start.import` « Importer un fichier » / « Import a file » ;
`start.explore` « Explorer un exemple » / « Explore an example » ; `start.describe`
« Décrire ce que je veux » / « Describe what I want » ; `start.browseTemplates`
« Partir d'un gabarit » / « Start from a template » ; `start.exampleTitle`
« Exemple — tableau de bord territorial » / « Example — territorial dashboard » ;
`start.readerEmpty` « Rien n'a encore été partagé avec vous. » / « Nothing has been shared with you yet. ».

- [ ] **Step 4 : Falsification** — retirer `ownedTotal === 0` de la règle : le cas (b'), un
créateur qui possède un item, doit faire échouer un test ; l'ajouter au besoin à
`CatalogPage.test.tsx`. Remettre.

- [ ] **Step 5 : Vert** — commande du Step 2 + `src/shell/ImportFileButton.test.tsx` ; `cd shell && npm run lint`.

- [ ] **Step 6 : Commit**

```bash
git add shell/src/pages/catalog/StartPanel.tsx shell/src/pages/catalog/StartPanel.test.tsx \
  shell/src/pages/CatalogPage.tsx shell/src/pages/CatalogPage.test.tsx shell/src/shell/ImportFileButton.tsx \
  shell/src/i18n/domains/catalog.ts shell/src/i18n/en/catalog.ts
git commit -m "feat(shell): panneau Démarrer pour un nouveau créateur, accueil lecteur (UX-03, UX-06)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 14 : dériver un tableau de bord depuis une carte

**Constats :** UX-03 (parcours « wow » : carte → tableau de bord en un clic), D13 (le tableau de
bord référence la carte au lieu de la copier).

**Files :**
- Create : `core/app/starter/derive.py`, `core/tests/test_starter_derive.py`
- Modify : `core/app/starter/routes.py` (route), `docs/revue/inventaire-fonctionnalites.jsonl`
- Create : `shell/src/shell/DeriveDashboardButton.tsx`, `shell/src/shell/DeriveDashboardButton.test.tsx`
- Modify : `shell/src/shell/ItemActions.tsx:69-86` (entrée de menu pour `resourceType === "map"`),
  `shell/src/pages/MapEditorPage.tsx:292-320` (bouton dans l'inspecteur), i18n `misc` fr/en

**Interfaces :**
- Consomme : `create_config_service(session, config, *, title, user, slug)` → `CreatedConfig(item, config)`,
  `write_audit(...)`, `configs_repo.get_config_by_item`, `items_repo.get_access_facts`,
  `can(session, user_id=, action="read", item=facts)`, `collections_repo.get_collection(session, *, tenant_id, collection_id)`,
  `introspect_table(session, table_name) -> TableInfo(columns: list[ColumnInfo(name, type, …)])`,
  `Collection.sensitive_fields`, `ApiError(status, ErrorCode.X, detail)`, `useDeriveDashboard()` (T5).
- Produit : `derive_dashboard(session, *, user: User, map_item_id: str, title: str | None) -> CreatedItem` ;
  `POST /v1/items/{item_id}/derived-dashboard` (corps `DerivedDashboardRequest`, 201 `CreatedItem`) ;
  `DeriveDashboardButton({ mapPk, variant }: { mapPk: string; variant?: "menu" | "button" })`.

**Composition produite (déterministe, testée) :** source `features` `ds` sur la première couche de
la carte qui porte un `collectionId` ; widgets dans l'ordre : `kpi-count` (comptage),
`kpi-sum` (somme du premier champ `number`/`integer` non sensible hors clé primaire, absent sinon),
`filter` (`selectFilter` sur le premier champ `string` non sensible) et `chart` (barres par ce
champ, comptage), tous deux absents sans champ texte ; `map` (`mapItemId` = la carte,
`dataSourceId` = `ds`) ; `table` (`dataSourceId` = `ds`).

- [ ] **Step 1 : Test rouge** — `core/tests/test_starter_derive.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""UX-03 : une carte → un tableau de bord qui la référence (D13)."""

import pytest
from fastapi.testclient import TestClient

from app import db
from app.auth.dependency import get_current_user
from app.configs import repository as configs_repo
from app.configs.document_validation import widget_nodes
from app.db import make_engine, make_session_factory, request_scoped_session
from app.main import create_app
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user

pytestmark = pytest.mark.postgis


@pytest.fixture
def env(core_db):
    factory = make_session_factory(make_engine(core_db))
    with factory() as s:
        tenant = get_or_create_default_tenant(s)
        alice = get_or_create_user(s, tenant_id=tenant.id, oidc_sub="a", username="alice", email=None,
                                   first_name="", last_name="", bootstrap_admin=True)
        s.commit()
    app = create_app()

    def override_session():
        with request_scoped_session(factory) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    app.dependency_overrides[get_current_user] = lambda: alice
    client = TestClient(app)
    loaded = client.post("/v1/samples/chantiers/load").json()
    return client, factory, loaded


def test_derived_dashboard_references_the_map(env):
    client, factory, loaded = env
    res = client.post(f"/v1/items/{loaded['mapItemId']}/derived-dashboard", json={})
    assert res.status_code == 201, res.text
    assert res.json()["kind"] == "dashboard"
    with factory() as s:
        config = configs_repo.get_config_by_item(s, res.json()["itemId"]).config
        nodes = {n["id"]: n for n in widget_nodes(config.model_dump(mode="json"))}
    assert config.dataSources[0].layer == loaded["collectionId"]
    assert nodes["map"]["props"]["mapItemId"] == loaded["mapItemId"]
    assert {"kpi-count", "kpi-sum", "filter", "chart", "table"} <= set(nodes)
    assert nodes["filter"]["widget"] == "selectFilter"


def test_derive_refuses_a_non_map_and_an_unknown_item(env):
    client, _factory, loaded = env
    other = client.post(f"/v1/items/{loaded['mapItemId']}/derived-dashboard", json={}).json()["itemId"]
    assert client.post(f"/v1/items/{other}/derived-dashboard", json={}).status_code == 422
    assert client.post("/v1/items/nope/derived-dashboard", json={}).status_code == 404
```

Vérifier sur `core/app/starter/data/chantiers.geojson` (T5) qu'il porte au moins un champ
numérique (`budget`) et un champ texte (`statut`) ; c'est le cas par construction de
`build_samples.py`.

- [ ] **Step 2 : Constater l'échec** — commande cœur type sur `tests/test_starter_derive.py` (404 sur la route).

- [ ] **Step 3 : Implémentation** — `core/app/starter/derive.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""UX-03 : composer un tableau de bord à partir d'une carte. Le widget carte référence la carte
(D13) ; les indicateurs, le filtre, le graphique et la table lisent la première collection de la
carte. Les champs sensibles (GAP-22) ne sont jamais proposés."""

from sqlalchemy.orm import Session

from app.audit.writer import write_audit
from app.collections import repository as collections_repo
from app.collections.introspection_pg import introspect_table
from app.configs import repository as configs_repo
from app.configs.schemas import BuilderConfig
from app.configs.service import create_config_service
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.items import repository as items_repo
from app.sharing.authorization import can
from app.starter.schemas import CreatedItem
from app.users.models import User


def _widget(wid: str, widget: str, x: int, y: int, w: int, h: int, props: dict) -> dict:
    return {"id": wid, "widget": widget, "x": x, "y": y, "w": w, "h": h, "props": props}


def derive_dashboard(session: Session, *, user: User, map_item_id: str, title: str | None) -> CreatedItem:
    facts = items_repo.get_access_facts(session, tenant_id=user.tenant_id, item_id=map_item_id)
    if facts is None or not can(session, user_id=user.id, action="read", item=facts):
        raise ApiError(404, ErrorCode.NOT_FOUND, "item not found")
    record = configs_repo.get_config_by_item(session, map_item_id)
    if record is None or record.kind != "map" or record.config.map is None:
        raise ApiError(422, ErrorCode.UNPROCESSABLE_CONTENT, "seule une carte peut être dérivée")
    collection_id = next(
        (cid for layer in record.config.map.layers if isinstance(cid := getattr(layer, "collectionId", None), str) and cid),
        None,
    )
    if collection_id is None:
        raise ApiError(422, ErrorCode.UNPROCESSABLE_CONTENT, "la carte n'affiche aucune collection du cœur")
    col = collections_repo.get_collection(session, tenant_id=user.tenant_id, collection_id=collection_id)
    if col is None or not can(
        session, user_id=user.id, action="read", item=collections_repo.get_access_facts(col), kind="collection",
        actor_is_admin=user.acts_as_admin(),
    ):
        raise ApiError(404, ErrorCode.NOT_FOUND, "collection not found")
    info = introspect_table(session, col.table_name)
    hidden = set(col.sensitive_fields or []) | {info.pk_column}
    columns = [c for c in info.columns if c.name not in hidden]
    numeric = next((c.name for c in columns if c.type in ("number", "integer")), None)
    category = next((c.name for c in columns if c.type == "string"), None)

    items = [_widget("kpi-count", "kpi", 0, 0, 3, 2, {"dataSourceId": "ds", "aggregate": "count", "label": "Nombre"})]
    if numeric:
        items.append(_widget("kpi-sum", "kpi", 3, 0, 3, 2,
                             {"dataSourceId": "ds", "aggregate": "sum", "field": numeric, "label": f"Total {numeric}"}))
    if category:
        items.append(_widget("filter", "selectFilter", 6, 0, 3, 2, {"dataSourceId": "ds", "field": category}))
        items.append(_widget("chart", "chart", 6, 2, 6, 4,
                             {"dataSourceId": "ds", "chartType": "bar", "categoryField": category, "aggregate": "count"}))
    items.append(_widget("map", "map", 0, 2, 6, 6, {"dataSourceId": "ds", "mapItemId": map_item_id}))
    items.append(_widget("table", "table", 0, 8, 12, 4, {"dataSourceId": "ds"}))
    config = BuilderConfig.model_validate({
        "version": 1,
        "kind": "dashboard",
        "dataSources": [{"id": "ds", "type": "features", "service": "core", "layer": collection_id, "query": {}}],
        "layout": {"type": "grid", "breakpoints": {}, "items": items},
    })
    final_title = title or f"{facts.title} — tableau de bord"
    created = create_config_service(session, config, title=final_title, user=user)
    for action, object_type, object_id in (
        ("config.create", "config", created.config.id),
        ("item.create", "item", created.item.id),
    ):
        write_audit(
            session, tenant_id=user.tenant_id, actor_id=user.id, actor_kind="user", action=action,
            object_type=object_type, object_id=object_id,
            payload={"title": final_title, "kind": "dashboard", "derivedFrom": map_item_id},
        )
    return CreatedItem(itemId=created.item.id, kind="dashboard")
```

Vérifications obligatoires avant d'écrire (piège n°3) : (1) les noms de props réels des widgets
`kpi`, `selectFilter` et `chart` (lire `shell/src/builder/widgets/kpi*.tsx`, `selectFilter*.tsx`,
`chart*.tsx` et un gabarit existant de `builder_templates.json` qui les utilise, par exemple
`tpl-terr-kpi-2` et `tpl-terr-chart`) : aligner `aggregate`/`field`/`label`/`chartType` sur ce
que le shell lit ; (2) que `facts` (`AccessFacts`) porte `title` (sinon lire l'item par
`items_repo.get_item`) ; (3) la signature de `can(..., kind=, actor_is_admin=)`
(`sharing/authorization.py:101`). Les ids de widget fixes (`kpi-count`…) sont acceptés : un
`id` n'a d'unicité qu'au sein du document.

Route, dans `core/app/starter/routes.py` :

```python
@router.post("/items/{item_id}/derived-dashboard", response_model=CreatedItem, status_code=201)
def post_derived_dashboard(
    item_id: str,
    body: DerivedDashboardRequest,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> CreatedItem:
    return derive_dashboard(session, user=user, map_item_id=item_id, title=body.title)
```

(imports `CreatedItem`, `DerivedDashboardRequest` depuis `app.starter.schemas`, `derive_dashboard`
depuis `app.starter.derive`.) `create_config_service` applique déjà la garde de privilège de
création d'app et le quota d'items. Inventaire : ligne `demarrage-tableau-de-bord-derive`
(surface REST `POST /v1/items/{item_id}/derived-dashboard`, même forme que la ligne
`demarrage-jeux-d-exemple` de T5).

- [ ] **Step 4 : Shell** — `DeriveDashboardButton.tsx` :

```tsx
// SPDX-License-Identifier: Apache-2.0
// UX-03 : « Créer un tableau de bord à partir de cette carte ».
import { useNavigate } from "react-router-dom";
import { useDeriveDashboard } from "../api/hooks";
import { apiErrorMessage } from "../api/apiErrorMessage";
import { Button } from "../ui/kit/Button";
import { t } from "../i18n";
import "../i18n/domains/misc";

export function useDeriveAndOpen(mapPk: string) {
  const derive = useDeriveDashboard();
  const navigate = useNavigate();
  return {
    derive,
    run: async () => {
      const created = await derive.mutateAsync({ mapPk });
      void navigate(`/apps/${created.itemId}/edit`);
    },
  };
}

export function DeriveDashboardButton({ mapPk }: { mapPk: string }) {
  const { derive, run } = useDeriveAndOpen(mapPk);
  return (
    <div className="flex flex-col gap-1">
      <Button variant="outline" size="sm" className="w-fit" disabled={derive.isPending}
        onClick={() => void run().catch(() => undefined)}>
        {t("derive.button")}
      </Button>
      {derive.isError && <p role="alert" className="text-xs text-danger">{apiErrorMessage(derive.error)}</p>}
    </div>
  );
}
```

`ItemActions.tsx`, dans le tableau `items` (après « Miniature ») :

```tsx
    ...(item.resourceType === "map" && canCreateApp
      ? [{ label: t("derive.button"), onSelect: () => void deriveAndOpen.run().catch(() => undefined) }]
      : []),
```

avec `const deriveAndOpen = useDeriveAndOpen(item.pk);` en tête du composant et
`canCreateApp` dérivé de `useMe()` (`privileges.includes("apps.manage")`, même expression que
`NewItemButton.tsx:77`). `MapEditorPage.tsx` : `<DeriveDashboardButton mapPk={pk} />` dans
l'inspecteur, sous le bouton « Cadrer sur les données ». i18n `misc` fr/en : `derive.button`
« Créer un tableau de bord à partir de cette carte » / « Create a dashboard from this map ».

`DeriveDashboardButton.test.tsx` : MSW `POST https://core.test/v1/items/m1/derived-dashboard` →
`{ itemId: "d1", kind: "dashboard" }` ; clic → `navigate("/apps/d1/edit")` ; réponse 422 RFC 7807
→ le `detail` est affiché dans un `role="alert"`.

- [ ] **Step 5 : Vert** — commande cœur type sur `tests/test_starter_derive.py tests/test_feature_inventory.py` ;
`cd shell && npx vitest run src/shell/DeriveDashboardButton.test.tsx src/shell/ItemActions.test.tsx src/pages/MapEditorPage.test.tsx`.

- [ ] **Step 6 : Commit**

```bash
git add core/app/starter/derive.py core/app/starter/routes.py core/tests/test_starter_derive.py \
  docs/revue/inventaire-fonctionnalites.jsonl shell/src/shell/DeriveDashboardButton.tsx \
  shell/src/shell/DeriveDashboardButton.test.tsx shell/src/shell/ItemActions.tsx shell/src/pages/MapEditorPage.tsx \
  shell/src/i18n/domains/misc.ts shell/src/i18n/en/misc.ts
git commit -m "feat: dériver un tableau de bord d'une carte en un clic (UX-03)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 15 : partager une app propage le partage à ses cartes et données

**Constats :** UX-03 (le lecteur d'une app partagée voit des widgets vides : cartes et collections
non partagées), UX-08 (couvert partiellement : la propagation, pas la refonte du panneau de partage).

**Règles (testées) :** additif seulement : les groupes de l'app sont **ajoutés** aux partages
existants de chaque dépendance (rôle `viewer` pour une dépendance, jamais le rôle de l'app),
rien n'est retiré ; le public n'est posé que si l'app est publique **et** que l'utilisateur a
`items.publish`, sinon motif `publish_rights_required` ; une dépendance que l'utilisateur ne peut
pas partager (`can(..., "share")` faux) est sautée avec le motif `not_shareable` ; chaque
dépendance est écrite dans un savepoint (un échec n'annule pas les autres) et auditée
(`item.share`/`collection.share`, `payload.propagatedFrom`).

**Portée :** items `map` référencés (`map_item_ids`, T8), items `dataset` référencés
(`props.datasetId` et sources `dataset`), collections : `layer` des sources `features`,
`collectionId` des couches des cartes référencées, `collectionId` des datasets référencés.

**Files :**
- Create : `core/app/starter/propagation.py`, `core/tests/test_starter_propagation.py`
- Modify : `core/app/starter/routes.py`, `docs/revue/inventaire-fonctionnalites.jsonl`
- Modify : `shell/src/shell/ShareForm.tsx:440-480`, `shell/src/shell/ShareForm.test.tsx`, i18n `admin` fr/en

**Interfaces :**
- Consomme : `map_item_ids()` (T8), `get_sharing_service`/`set_sharing_service(session, *, item_id, user, sharing: Sharing, actor_kind)`
  (`items/service.py`), `collections_repo.get_collection_sharing`/`set_collection_sharing(..., groups=[(group_id, role, expires_at)])`,
  `sharing_repo.list_shares(session, item_id=)`, `has_privilege(session, user, Privilege.ITEMS_PUBLISH.value)`,
  `usePropagateSharing(pk)` (T5).
- Produit : `propagate_sharing(session, *, user: User, item_id: str) -> PropagationReport` ;
  `POST /v1/items/{item_id}/sharing/propagate` (200 `PropagationReport`).

- [ ] **Step 1 : Test rouge** — `core/tests/test_starter_propagation.py` (même fixture `env` que
T14, recopiée ici, plus un groupe `g1` créé par `POST /v1/groups` — vérifier la route réelle de
création de groupe, `grep -n "@router.post" core/app/sharing/routes.py`) :

```python
def test_sharing_an_app_reaches_its_map_and_collection(env):
    client, factory, loaded = env
    group_id = client.post("/v1/groups", json={"name": "Équipe"}).json()["id"]
    app_id = client.post(f"/v1/items/{loaded['mapItemId']}/derived-dashboard", json={}).json()["itemId"]
    put = client.put(f"/v1/items/{app_id}/sharing", json={"public": False, "groups": [{"groupId": group_id, "role": "viewer"}]},
                     headers={"If-Match": "*"})
    assert put.status_code == 200, put.text
    report = client.post(f"/v1/items/{app_id}/sharing/propagate").json()
    shared = {(t["type"], t["id"]) for t in report["shared"]}
    assert ("item", loaded["mapItemId"]) in shared and ("collection", loaded["collectionId"]) in shared
    map_groups = client.get(f"/v1/items/{loaded['mapItemId']}/sharing").json()["groups"]
    assert [g["groupId"] for g in map_groups] == [group_id]
    col_groups = client.get(f"/v1/collections/{loaded['collectionId']}/sharing").json()["groups"]
    assert [g["groupId"] for g in col_groups] == [group_id]
    # idempotent : un second appel ne duplique rien
    client.post(f"/v1/items/{app_id}/sharing/propagate")
    assert len(client.get(f"/v1/items/{loaded['mapItemId']}/sharing").json()["groups"]) == 1


def test_public_app_without_publish_right_skips_public(env, monkeypatch):
    client, _factory, loaded = env
    app_id = client.post(f"/v1/items/{loaded['mapItemId']}/derived-dashboard", json={}).json()["itemId"]
    client.put(f"/v1/items/{app_id}/sharing", json={"public": True, "groups": []}, headers={"If-Match": "*"})
    monkeypatch.setattr("app.starter.propagation.has_privilege", lambda *_a, **_k: False)
    report = client.post(f"/v1/items/{app_id}/sharing/propagate").json()
    assert {s["reason"] for s in report["skipped"]} == {"publish_rights_required"}
```

(`If-Match` sur `PUT /sharing` : ne le garder que si la route l'exige — V11-1 ne l'impose qu'à
`PUT /configs` et `PATCH /items`.)

- [ ] **Step 2 : Constater l'échec** — commande cœur type sur `tests/test_starter_propagation.py`.

- [ ] **Step 3 : Implémentation** — `core/app/starter/propagation.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""UX-03 : partager une app partage aussi ce qu'elle affiche. Additif, jamais de retrait ;
le public exige items.publish ; chaque dépendance dans son savepoint, auditée."""

from sqlalchemy.orm import Session

from app.audit.writer import write_audit
from app.collections import repository as collections_repo
from app.configs import repository as configs_repo
from app.configs.document_validation import widget_nodes
from app.configs.map_widgets import map_item_ids
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.items import repository as items_repo
from app.items.service import get_sharing_service, set_sharing_service
from app.roles.guards import has_privilege
from app.roles.privileges import Privilege
from app.sharing.authorization import can
from app.sharing.schemas import GroupShare, Sharing
from app.starter.schemas import PropagatedTarget, PropagationReport, SkippedTarget
from app.users.models import User


def _dependencies(session: Session, tenant_id: str, item_id: str) -> tuple[list[str], set[str]]:
    record = configs_repo.get_config_by_item(session, item_id)
    if record is None:
        raise ApiError(404, ErrorCode.NOT_FOUND, "item not found")
    raw = record.config.model_dump(mode="json")
    items: list[str] = list(map_item_ids(raw))
    collections: set[str] = set()
    for source in raw.get("dataSources") or []:
        if source.get("type") == "features" and isinstance(source.get("layer"), str):
            collections.add(source["layer"])
        if source.get("type") == "dataset" and isinstance(source.get("datasetId"), str):
            items.append(source["datasetId"])
    for node in widget_nodes(raw):
        ds = (node.get("props") or {}).get("datasetId")
        if isinstance(ds, str) and ds and ds not in items:
            items.append(ds)
    for dep in items:
        dep_record = configs_repo.get_config_by_item(session, dep)
        if dep_record is None:
            continue
        if dep_record.kind == "map" and dep_record.config.map is not None:
            collections |= {c for layer in dep_record.config.map.layers
                            if isinstance(c := getattr(layer, "collectionId", None), str) and c}
        dataset = getattr(dep_record.config, "dataset", None)
        if dep_record.kind == "dataset" and dataset is not None and getattr(dataset, "collectionId", None):
            collections.add(dataset.collectionId)
    return items, collections


def propagate_sharing(session: Session, *, user: User, item_id: str) -> PropagationReport:
    source = get_sharing_service(session, item_id=item_id, user=user)  # garde read + share
    can_publish = has_privilege(session, user, Privilege.ITEMS_PUBLISH.value)
    wanted = {g.groupId for g in source.groups}
    items, collections = _dependencies(session, user.tenant_id, item_id)
    shared: list[PropagatedTarget] = []
    skipped: list[SkippedTarget] = []

    for dep in items:
        facts = items_repo.get_access_facts(session, tenant_id=user.tenant_id, item_id=dep)
        if facts is None:
            skipped.append(SkippedTarget(type="item", id=dep, reason="not_found"))
            continue
        if not can(session, user_id=user.id, action="share", item=facts):
            skipped.append(SkippedTarget(type="item", id=dep, reason="not_shareable"))
            continue
        current = get_sharing_service(session, item_id=dep, user=user)
        make_public = current.public or (source.public and can_publish)
        if source.public and not current.public and not can_publish:
            skipped.append(SkippedTarget(type="item", id=dep, reason="publish_rights_required"))
        groups = current.groups + [GroupShare(groupId=g, role="viewer")
                                   for g in sorted(wanted - {x.groupId for x in current.groups})]
        with session.begin_nested():
            set_sharing_service(session, item_id=dep, user=user, sharing=Sharing(public=make_public, groups=groups))
        shared.append(PropagatedTarget(type="item", id=dep, title=facts.title))

    for cid in sorted(collections):
        col = collections_repo.get_collection(session, tenant_id=user.tenant_id, collection_id=cid)
        if col is None:
            skipped.append(SkippedTarget(type="collection", id=cid, reason="not_found"))
            continue
        if not can(session, user_id=user.id, action="share", item=collections_repo.get_access_facts(col),
                   kind="collection", actor_is_admin=user.acts_as_admin()):
            skipped.append(SkippedTarget(type="collection", id=cid, reason="not_shareable"))
            continue
        existing = collections_repo.get_collection_sharing(session, tenant_id=user.tenant_id, collection_id=cid)
        have = {s.group_id for s in existing}
        groups = [(s.group_id, s.role, s.expires_at) for s in existing] + [
            (g, "viewer", None) for g in sorted(wanted - have)
        ]
        if source.public and not col.is_public and not can_publish:
            skipped.append(SkippedTarget(type="collection", id=cid, reason="publish_rights_required"))
        with session.begin_nested():
            collections_repo.set_collection_sharing(session, tenant_id=user.tenant_id, collection_id=cid, groups=groups)
            col.is_public = col.is_public or (source.public and can_publish)
            write_audit(
                session, tenant_id=user.tenant_id, actor_id=user.id, actor_kind="user", action="collection.share",
                object_type="collection", object_id=cid,
                payload={"public": col.is_public, "groups": sorted(have | wanted), "propagatedFrom": item_id},
            )
        shared.append(PropagatedTarget(type="collection", id=cid, title=col.title))
    return PropagationReport(shared=shared, skipped=skipped)
```

Vérifications (piège n°3) : `set_sharing_service` écrit déjà son audit `item.share` ; s'il
n'accepte pas de `payload` supplémentaire, `propagatedFrom` n'apparaît que sur les collections
(consigné en Écarts). `get_sharing_service` renvoie-t-il `GroupShare` avec `expiresAt` ? Si oui,
`current.groups` le conserve tel quel (ne rien perdre). Nom réel du champ de collection du payload
dataset (`DatasetPayload.collectionId` ou `source.collectionId`) : lire `configs/schemas.py`
(`class DatasetPayload`) et ajuster `_dependencies`. Les `HTTPException` 403/404 levées par
`get_sharing_service` sur la source restent telles quelles (contrat de la route de partage).

Route (`starter/routes.py`) :

```python
@router.post("/items/{item_id}/sharing/propagate", response_model=PropagationReport)
def post_propagate_sharing(
    item_id: str,
    session: Session = Depends(get_session, scope="function"),
    user: User = Depends(get_current_user),
) -> PropagationReport:
    return propagate_sharing(session, user=user, item_id=item_id)
```

Inventaire : ligne `demarrage-partage-propage`.

- [ ] **Step 4 : Shell** — `ShareForm.tsx` : état `const [propagate, setPropagate] = useState(true)`,
`const propagateSharing = usePropagateSharing(item.pk)` ;
`const showPropagate = ["app", "dashboard", "site"].includes(item.resourceType)` ; dans `submit`,
après `await setSharing.mutateAsync(...)` et **avant** `onDone()` :

```tsx
      if (showPropagate && propagate) {
        const report = await propagateSharing.mutateAsync();
        if (report.skipped.length > 0) {
          setPropagationReport(report);
          return; // le rapport reste affiché ; « Fermer » appelle onDone()
        }
      }
```

avec `const [propagationReport, setPropagationReport] = useState<PropagationReport | null>(null)`.
Rendu : case `<input type="checkbox">` libellée `t("share.propagate")` au-dessus du bouton
d'enregistrement (si `showPropagate`) ; si `propagationReport`, une liste `role="status"` :
`t("share.propagateSkipped", { title: s.id, reason: t(\`share.skip.${s.reason}\`) })` par entrée
sautée, puis un bouton « Fermer » (`onDone`). Clés i18n `admin` fr/en : `share.propagate`
« Partager aussi les cartes et données utilisées » / « Also share the maps and data it uses » ;
`share.propagateSkipped` « {title} non partagé : {reason} » / « {title} not shared: {reason} » ;
`share.skip.not_shareable` « vous ne pouvez pas le partager » / « you cannot share it » ;
`share.skip.publish_rights_required` « publication réservée aux éditeurs autorisés » /
« publishing requires publish rights » ; `share.skip.not_found` « introuvable » / « not found ».

Tests `ShareForm.test.tsx` : (a) app + case cochée → `POST /sharing/propagate` appelé après le `PUT` ;
(b) case décochée → aucun appel ; (c) carte (`resourceType: "map"`) → case absente ; (d) rapport
avec un saut → texte « non partagé » affiché, `onDone` non appelé tant que « Fermer » n'est pas cliqué.

- [ ] **Step 5 : Falsification** — dans `propagate_sharing`, remplacer `current.groups + […]` par
la seule liste nouvelle : l'assertion d'idempotence reste verte mais un partage préexistant serait
perdu ; ajouter donc au test cœur un groupe `g0` déjà partagé sur la carte avant propagation et
vérifier qu'il survit. Remettre.

- [ ] **Step 6 : Vert** — commande cœur type sur `tests/test_starter_propagation.py tests/test_feature_inventory.py` ;
`cd shell && npx vitest run src/shell/ShareForm.test.tsx`.

- [ ] **Step 7 : Commit**

```bash
git add core/app/starter/propagation.py core/app/starter/routes.py core/tests/test_starter_propagation.py \
  docs/revue/inventaire-fonctionnalites.jsonl shell/src/shell/ShareForm.tsx shell/src/shell/ShareForm.test.tsx \
  shell/src/i18n/domains/admin.ts shell/src/i18n/en/admin.ts
git commit -m "feat: partager une app partage aussi ses cartes et données (UX-03)

Additif, public soumis à items.publish, rapport des dépendances sautées.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 16 : en-tête de la page d'app (retour, titre, cloche, compte, question)

**Constats :** UX-06 (le lecteur d'une app n'a ni titre visible, ni retour, ni accès à son compte ;
la page est hors `AppLayout`), UX-07 (« Poser une question » visible).

**Files :**
- Create : `shell/src/pages/appRuntime/RuntimeHeader.tsx`, `shell/src/pages/appRuntime/RuntimeHeader.test.tsx`
- Modify : `shell/src/pages/AppRuntimePage.tsx:227-245` (remplace le `<h1 className="sr-only">`), i18n `appRuntime` fr/en

**Interfaces :**
- Consomme : `NotificationBell` et `AccountMenu` (sans props, `shell/chrome/`), `useAuth()`
  (`authenticated`), `useIsExportRender()`, `useInstanceInfo().data?.copilotEnabled`.
- Produit : `RuntimeHeader({ title, onAsk }: { title: string; onAsk?: () => void })` ;
  `onAsk` absent = pas de bouton (T18 le fournit).

- [ ] **Step 1 : Test rouge** — `RuntimeHeader.test.tsx` :

```tsx
// SPDX-License-Identifier: Apache-2.0
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { renderWithProviders } from "../../test/renderWithProviders";
import { RuntimeHeader } from "./RuntimeHeader";

test("titre visible, retour, question", async () => {
  const onAsk = vi.fn();
  renderWithProviders(<RuntimeHeader title="Chantiers" onAsk={onAsk} />);
  expect(screen.getByRole("heading", { level: 1, name: "Chantiers" })).toBeVisible();
  expect(screen.getByRole("button", { name: "Retour" })).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Poser une question" }));
  expect(onAsk).toHaveBeenCalled();
});

test("sans session : ni cloche ni compte", () => {
  renderWithProviders(<RuntimeHeader title="Public" />, { auth: { authenticated: false } });
  expect(screen.queryByRole("button", { name: /Notifications/ })).toBeNull();
  expect(screen.queryByRole("button", { name: "Poser une question" })).toBeNull();
});
```

(l'option `auth` de `renderWithProviders` : utiliser le mécanisme réel du dépôt pour simuler un
anonyme — lire `shell/src/test/renderWithProviders.tsx` ; à défaut, `vi.mock("../../auth/useAuth")`.)

- [ ] **Step 2 : Constater l'échec** — `cd shell && npx vitest run src/pages/appRuntime/RuntimeHeader.test.tsx`.

- [ ] **Step 3 : Implémentation** — `RuntimeHeader.tsx` :

```tsx
// SPDX-License-Identifier: Apache-2.0
// UX-06 : la page d'une app est hors AppLayout ; elle porte son propre en-tête minimal.
import { ArrowLeft } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../../auth/useAuth";
import { AccountMenu } from "../../shell/chrome/AccountMenu";
import { NotificationBell } from "../../shell/chrome/NotificationBell";
import { Button } from "../../ui/kit/Button";
import { t } from "../../i18n";

export function RuntimeHeader({ title, onAsk }: { title: string; onAsk?: () => void }) {
  const navigate = useNavigate();
  const { authenticated } = useAuth();
  function back() {
    if (window.history.length > 1) void navigate(-1);
    else void navigate(authenticated ? "/" : "/public");
  }
  return (
    <header className="flex items-center gap-2 border-b border-rule px-2 py-1">
      <Button size="icon" variant="ghost" aria-label={t("appRuntime.back")} onClick={back}>
        <ArrowLeft size={16} aria-hidden />
      </Button>
      <h1 className="min-w-0 flex-1 truncate text-base font-semibold text-ink">{title}</h1>
      {authenticated && onAsk && (
        <Button size="sm" variant="outline" onClick={onAsk}>
          {t("appRuntime.ask")}
        </Button>
      )}
      {authenticated && <NotificationBell />}
      {authenticated && <AccountMenu />}
    </header>
  );
}
```

(vérifier les chemins réels de `NotificationBell`/`AccountMenu` et le nom du champ
d'authentification de `useAuth` — `authenticated`/`isAuthenticated`.)

`AppRuntimePage.tsx` : remplacer `<h1 className="sr-only">{itemQuery.data?.title}</h1>` par
`{!isExportRender && <RuntimeHeader title={itemQuery.data?.title ?? ""} />}` et, en rendu
d'export, garder l'ancien `<h1 className="sr-only">` (le repère REV-284 reste). La barre d'actions
existante (`showActionBar`) reste sous l'en-tête. i18n fr/en : `appRuntime.back` « Retour » /
« Back » ; `appRuntime.ask` « Poser une question » / « Ask a question ».

Mettre à jour `AppRuntimePage.test.tsx` : un cas vérifie le `<h1>` visible ; un cas
`isExportRender` vérifie l'absence d'en-tête. Vérifier `e2e/a11y-*.spec.ts` (un seul `<h1>` par
page) : aucun doublon puisque le `sr-only` est remplacé.

- [ ] **Step 4 : Vert** — `cd shell && npx vitest run src/pages/appRuntime src/pages/AppRuntimePage.test.tsx`.

- [ ] **Step 5 : Commit**

```bash
git add shell/src/pages/appRuntime/RuntimeHeader.tsx shell/src/pages/appRuntime/RuntimeHeader.test.tsx \
  shell/src/pages/AppRuntimePage.tsx shell/src/pages/AppRuntimePage.test.tsx \
  shell/src/i18n/domains/appRuntime.ts shell/src/i18n/en/appRuntime.ts
git commit -m "feat(shell): en-tête de la page d'app (titre, retour, compte) (UX-06)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

(nom réel du fichier i18n qui porte `appRuntime.*` : `grep -rln "appRuntime.saveView" shell/src/i18n`.)

---

### Task 17 : copilote — surfaces `create`, `map_editor`, `reader` côté cœur

**Constats :** UX-07 (copilote invisible hors du builder d'app), GEO-17 (copilote de l'éditeur
de carte).

**Files :**
- Modify : `core/app/copilot/routes.py:91-99` (Literal), `:141-205` (intros), `:282` (filtre par surface),
  `:433-448` (`_run_confirmed_write`)
- Modify : `core/tests/test_copilot_routes.py` (ou le fichier qui teste `_SURFACE_INTROS`,
  `grep -ln "_SURFACE_INTROS\|surface" core/tests/test_copilot*.py`)
- Modify : `shell/src/api/types.ts:366-373` (`CopilotSurface`), puis régénération OpenAPI/TS

**Interfaces :**
- Produit : `surface ∈ {…existants, "create", "map_editor", "reader"}` ;
  `_SURFACE_SERVER_TOOLS: dict[str, frozenset[str]]` (surface absente = toute l'allowlist,
  comportement inchangé) : `reader` = `{search_catalog, list_items, explain_dataset, run_analytics_query}`,
  `create` = `reader ∪ {create_item, create_form_app}`, `map_editor` = `reader` ;
  après une écriture confirmée réussie, `clientOps = [{"op": "openCreatedItem", "args": {"itemId": <pk>, "resourceType": <resourceType>}}]`
  tirés du JSON `ItemRead` renvoyé par `create_item`/`create_form_app`.

- [ ] **Step 1 : Tests rouges** — ajouter au fichier de tests du copilote (patron existant : faux
LLM + faux `McpLoopbackSession`) :

```python
@pytest.mark.parametrize("surface", ["create", "map_editor", "reader"])
def test_new_surfaces_have_an_intro(surface):
    from app.copilot.routes import _SURFACE_INTROS
    assert _SURFACE_INTROS[surface]


async def test_reader_surface_never_offers_write_tools(fake_llm, fake_mcp):
    fake_mcp.tools = [{"name": n, "inputSchema": {}} for n in ("search_catalog", "create_item", "list_items")]
    await _run_turn(request=_request(surface="reader"), mcp_session=fake_mcp, tools_called=[])
    offered = {t["name"] for t in fake_llm.last_tools}
    assert offered == {"search_catalog", "list_items"}


async def test_confirmed_create_returns_open_created_item(fake_mcp):
    fake_mcp.results["create_item"] = ToolResult(text='{"pk": "it-1", "resourceType": "app", "title": "T"}', is_error=False)
    confirm = ConfirmWrite(name="create_item", arguments={"kind": "app", "title": "T"},
                           confirmToken=sign_confirmation("u1", "create_item", {"kind": "app", "title": "T"}))
    res = await _run_confirmed_write(confirm, fake_mcp, [], "u1")
    assert [op.model_dump() for op in res.clientOps] == [
        {"op": "openCreatedItem", "args": {"itemId": "it-1", "resourceType": "app"}}
    ]
```

Adapter les noms `fake_llm`, `fake_mcp`, `_run_turn`, `_request`, `ToolResult` aux aides réelles du
fichier de tests (lire son en-tête) ; le nom réel de la fonction de tour est celle qui contient la
ligne 282 (`grep -n "^async def" core/app/copilot/routes.py`).

- [ ] **Step 2 : Constater l'échec** — commande cœur type sur le fichier de tests du copilote.

- [ ] **Step 3 : Implémentation** — `routes.py` : ajouter `"create"`, `"map_editor"`, `"reader"` au
`Literal` ; après la définition de `_SURFACE_INTROS` et des ajouts CEL :

```python
_SURFACE_INTROS["create"] = (
    "Tu es le copilote de création de GeoStudio. L'utilisateur décrit ce qu'il veut obtenir ; "
    "cherche d'abord les collections et cartes existantes (search_catalog, list_items), puis "
    "propose de créer UNE app avec create_form_app (saisie sur une collection) ou create_item. "
    "Chaque création est soumise à la confirmation de l'utilisateur ; n'invente jamais d'identifiant."
)
_SURFACE_INTROS["map_editor"] = (
    "Tu es le copilote de l'éditeur de carte. Le contexte porte la carte affichée (fond, vue, "
    "couches). Utilise les outils client addCollectionLayer, setMapView et setLayerCategoricalStyle "
    "pour la modifier par petites actions ; cherche les collections avec search_catalog. "
    "Rien n'est enregistré tant que l'utilisateur ne clique pas sur Enregistrer."
)
_SURFACE_INTROS["reader"] = (
    "Tu réponds aux questions d'un lecteur sur l'app affichée. Tu ne modifies rien. Utilise "
    "explain_dataset et run_analytics_query sur les collections citées dans le contexte, et "
    "réponds en une ou deux phrases avec les chiffres obtenus."
)

_READER_TOOLS = frozenset({"search_catalog", "list_items", "explain_dataset", "run_analytics_query"})
_SURFACE_SERVER_TOOLS: dict[str, frozenset[str]] = {
    "reader": _READER_TOOLS,
    "map_editor": _READER_TOOLS,
    "create": _READER_TOOLS | {"create_item", "create_form_app"},
}
```

Ligne 282 :

```python
    allowed = _SURFACE_SERVER_TOOLS.get(request.surface, ALLOWED_MCP_TOOL_NAMES)
    server_tools = [t for t in server_tools_raw if t["name"] in ALLOWED_MCP_TOOL_NAMES and t["name"] in allowed]
```

et, dans la boucle d'exécution (l. 359), un appel à un outil serveur hors `allowed` est traité
comme un nom halluciné (renvoyé en `clientOp`, jamais exécuté) :
`if tc.name not in ALLOWED_MCP_TOOL_NAMES or tc.name not in allowed:` (la variable `allowed` est
déjà dans la portée). `_run_confirmed_write`, fin de fonction :

```python
    label = "échec" if result.is_error else "effectué"
    ops: list[ClientOp] = []
    if not result.is_error:
        try:
            created = json.loads(result.text)
        except (TypeError, ValueError):
            created = None
        if isinstance(created, dict) and isinstance(created.get("pk"), str):
            ops.append(ClientOp(op="openCreatedItem",
                                args={"itemId": created["pk"], "resourceType": created.get("resourceType", "")}))
    return CopilotTurnResponse(reply=f"{confirm.name} {label} : {result.text}", clientOps=ops)
```

Vérifier sur la boucle MCP réelle (piège n°3) la forme de `result.text` pour un outil qui renvoie
un modèle pydantic (`ItemRead`) : lancer `tests/test_mcp_copilot_p23.py` ou un test existant qui
appelle `create_item` en loopback et afficher `result.text`. Si le texte n'est pas le JSON de
`ItemRead` (contenu structuré séparé), lire le champ structuré exposé par `McpLoopbackSession`.

Shell `types.ts` : ajouter `| "create" | "map_editor" | "reader"` à `CopilotSurface`.
Régénérer OpenAPI et types (incantation de CLAUDE.md, § Commandes) : diff attendu sur l'énumération
`surface`.

- [ ] **Step 4 : Falsification** — supprimer l'entrée `"reader"` de `_SURFACE_SERVER_TOOLS` : le test
« jamais d'outil d'écriture » échoue (`create_item` proposé). Remettre.

- [ ] **Step 5 : Vert** — commande cœur type sur les fichiers `tests/test_copilot*.py tests/test_mcp_copilot_p23.py` ;
`cd core && uv run mypy --strict app/copilot`.

- [ ] **Step 6 : Commit**

```bash
git add core/app/copilot/routes.py core/tests/test_copilot_routes.py core/openapi.json \
  shell/src/api/types.ts shell/src/api/generated/core-schema.d.ts
git commit -m "feat(core): surfaces copilote create, map_editor et reader (UX-07)

Outils serveur filtrés par surface, ouverture de l'item créé après confirmation.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

(remplacer `test_copilot_routes.py` par le fichier réellement modifié ; chemin réel de la spec
OpenAPI exportée : celui de la commande `export_openapi.py`.)

---

### Task 18 : copilote « créer » sur `/create`, copilote lecteur sur la page d'app

**Constats :** UX-07, UX-03 (« Décrire ce que je veux »).

**Files :**
- Create : `shell/src/builder/copilot/CreateCopilotDrawer.tsx`, `shell/src/builder/copilot/ReaderCopilotDrawer.tsx`,
  `shell/src/builder/copilot/surfaceDrawers.test.tsx`
- Modify : `shell/src/pages/CreatePage.tsx` (T7 : ouverture par `?copilot=1`, carte « Décrire »),
  `shell/src/pages/AppRuntimePage.tsx` (`onAsk` de `RuntimeHeader`), i18n `copilot` fr/en

**Interfaces :**
- Consomme : `CopilotChat({ itemId?, surface, contextPayload, clientTools, opLabels, onClientOps, disabled })`,
  `CopilotUnavailable` (existant), `Drawer` (kit), `useInstanceInfo().data?.copilotEnabled`,
  clientOp `openCreatedItem` (T17), `RuntimeHeader.onAsk` (T16).
- Produit : `CreateCopilotDrawer({ open, onOpenChange })`,
  `ReaderCopilotDrawer({ open, onOpenChange, itemId, config }: { …; itemId: string; config: BuilderConfig })`.

- [ ] **Step 1 : Test rouge** — `surfaceDrawers.test.tsx` :

```tsx
// SPDX-License-Identifier: Apache-2.0
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { expect, test, vi } from "vitest";
import { server } from "../../test/msw";
import { renderWithProviders } from "../../test/renderWithProviders";
import { CreateCopilotDrawer } from "./CreateCopilotDrawer";

const navigate = vi.fn();
vi.mock("react-router-dom", async (orig) => ({
  ...(await orig<typeof import("react-router-dom")>()),
  useNavigate: () => navigate,
}));

test("le copilote « créer » envoie la surface create et ouvre l'item créé", async () => {
  const bodies: Record<string, unknown>[] = [];
  server.use(
    http.post("https://core.test/v1/copilot/turn", async ({ request }) => {
      bodies.push((await request.json()) as Record<string, unknown>);
      return HttpResponse.json({ reply: "Créé.", clientOps: [{ op: "openCreatedItem", args: { itemId: "it-1", resourceType: "app" } }] });
    }),
  );
  renderWithProviders(<CreateCopilotDrawer open onOpenChange={() => undefined} />);
  await userEvent.type(screen.getByRole("textbox"), "Une app de signalements{Enter}");
  await waitFor(() => expect(navigate).toHaveBeenCalledWith("/apps/it-1/edit"));
  expect(bodies[0].surface).toBe("create");
});
```

(URL réelle du tour de copilote et nom du jeton MCP requis : reprendre le mock d'un test existant
de `CopilotChat`, `grep -rln "copilot/turn" shell/src`.) Ajouter un second test :
`ReaderCopilotDrawer` envoie `surface: "reader"` et `contextPayload.collections` = les `layer` des
sources `features` de la config ; et un troisième : `copilotEnabled: false` → `CopilotUnavailable`
rendu à la place du chat.

- [ ] **Step 2 : Constater l'échec** — `cd shell && npx vitest run src/builder/copilot/surfaceDrawers.test.tsx`.

- [ ] **Step 3 : Implémentation** — `CreateCopilotDrawer.tsx` :

```tsx
// SPDX-License-Identifier: Apache-2.0
// UX-07 : « Décrire ce que je veux » — le copilote crée l'item (après confirmation) puis l'ouvre.
import { useNavigate } from "react-router-dom";
import { useInstanceInfo } from "../../api/hooks";
import type { CopilotClientOp } from "../../api/types";
import { Drawer } from "../../ui/kit/Drawer";
import { t } from "../../i18n";
import { CopilotChat } from "./CopilotChat";
import { CopilotUnavailable } from "./CopilotUnavailable";

export function editorPathFor(resourceType: string, pk: string): string {
  if (resourceType === "map") return `/maps/${pk}`;
  if (resourceType === "dataset") return `/datasets/${pk}/edit`;
  return `/apps/${pk}/edit`;
}

export function CreateCopilotDrawer({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const navigate = useNavigate();
  const enabled = useInstanceInfo().data?.copilotEnabled === true;
  function onClientOps(ops: CopilotClientOp[]) {
    return ops.map((op) => {
      if (op.op !== "openCreatedItem") return false;
      const { itemId, resourceType } = op.args as { itemId: string; resourceType: string };
      onOpenChange(false);
      void navigate(editorPathFor(resourceType, itemId));
      return true;
    });
  }
  return (
    <Drawer open={open} onOpenChange={onOpenChange} title={t("copilot.createTitle")}>
      {enabled ? (
        <CopilotChat surface="create" contextPayload={{}} clientTools={[]}
          opLabels={{ openCreatedItem: t("copilot.openCreatedItem") }} onClientOps={onClientOps} />
      ) : (
        <CopilotUnavailable />
      )}
    </Drawer>
  );
}
```

Si `shell/src/shell/editorPath.ts` exporte déjà une fonction équivalente (`editorPath.ts` existe),
**l'utiliser** à la place de `editorPathFor` et ne pas créer de doublon. Vérifier les props de
`CopilotUnavailable` (lire le fichier).

`ReaderCopilotDrawer.tsx` : même squelette, `surface="reader"`, `itemId={itemId}`,
`contextPayload={{ title: config.title ?? "", collections: config.dataSources.filter((s) => s.type === "features").map((s) => s.layer) }}`,
`clientTools={[]}`, `opLabels={{}}`, `onClientOps={() => []}` ; titre `t("copilot.readerTitle")`.
(champ de titre réel de `BuilderConfig` côté shell à vérifier ; à défaut, ne passer que
`collections`.)

`CreatePage.tsx` : `const [params, setParams] = useSearchParams()` ;
`<CreateCopilotDrawer open={params.get("copilot") === "1"} onOpenChange={(o) => setParams(o ? { copilot: "1" } : {})} />`.
`AppRuntimePage.tsx` : `const [askOpen, setAskOpen] = useState(false)` (déclaré avec les autres
hooks, avant les retours anticipés) ;
`<RuntimeHeader title=… onAsk={copilotEnabled ? () => setAskOpen(true) : undefined} />` et
`{query.data && <ReaderCopilotDrawer open={askOpen} onOpenChange={setAskOpen} itemId={pk} config={query.data} />}`.
i18n `copilot` fr/en : `copilot.createTitle` « Décrire ce que je veux » / « Describe what I want » ;
`copilot.readerTitle` « Poser une question » / « Ask a question » ; `copilot.openCreatedItem`
« Ouvrir l'élément créé » / « Open the created item ».

- [ ] **Step 4 : Vert** — `cd shell && npx vitest run src/builder/copilot src/pages/CreatePage.test.tsx src/pages/AppRuntimePage.test.tsx`.

- [ ] **Step 5 : Commit**

```bash
git add shell/src/builder/copilot/CreateCopilotDrawer.tsx shell/src/builder/copilot/ReaderCopilotDrawer.tsx \
  shell/src/builder/copilot/surfaceDrawers.test.tsx shell/src/pages/CreatePage.tsx shell/src/pages/AppRuntimePage.tsx \
  shell/src/i18n/domains/copilot.ts shell/src/i18n/en/copilot.ts
git commit -m "feat(shell): copilote « créer » et copilote lecteur (UX-07)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 19 : copilote de l'éditeur de carte

**Constats :** GEO-17 (aucun copilote sur l'éditeur de carte), UX-07.

**Files :**
- Create : `shell/src/map/copilot/mapClientTools.ts`, `shell/src/map/copilot/applyMapClientOp.ts`,
  `shell/src/map/copilot/applyMapClientOp.test.ts`, `shell/src/map/copilot/MapCopilotPanel.tsx`
- Modify : `shell/src/pages/MapEditorPage.tsx:292-320` (inspecteur), i18n `map` fr/en

**Interfaces :**
- Consomme : `CopilotChat` (surface `map_editor`, T17), `updateDraft` de `MapEditorPage`,
  `client.getCollection(id)` ou l'équivalent qui renvoie les URL de tuiles d'une collection
  (lire comment `LayerPicker` ajoute une couche de collection, `grep -n "collectionId" shell/src/map/LayerPicker.tsx`).
- Produit : `MAP_CLIENT_TOOLS: CopilotToolSchema[]` (3 outils) ;
  `applyMapClientOp(config: MapConfig, op: CopilotClientOp, makeLayer: (collectionId: string) => MapLayer | null): MapConfig | string`
  (renvoie une chaîne d'erreur lisible si l'op est refusée) ; `MapCopilotPanel({ config, onChange, makeLayer })`.

- [ ] **Step 1 : Test rouge** — `applyMapClientOp.test.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
import { describe, expect, test } from "vitest";
import type { MapConfig, MapLayer } from "../../api/types";
import { applyMapClientOp } from "./applyMapClientOp";

const base: MapConfig = { basemap: { style: "s" }, view: { center: [0, 0], zoom: 3 }, layers: [] };
const make = (id: string) =>
  ({ id: `col-${id}`, title: id, visible: true, kind: "vector", tilesUrl: "t", sourceLayer: "s", collectionId: id }) as MapLayer;

describe("ops client du copilote de carte", () => {
  test("ajoute une couche de collection une seule fois", () => {
    const once = applyMapClientOp(base, { op: "addCollectionLayer", args: { collectionId: "c1" } }, make) as MapConfig;
    const twice = applyMapClientOp(once, { op: "addCollectionLayer", args: { collectionId: "c1" } }, make) as MapConfig;
    expect(twice.layers.map((l) => l.id)).toEqual(["col-c1"]);
  });

  test("déplace la vue et borne le zoom", () => {
    const out = applyMapClientOp(base, { op: "setMapView", args: { center: [4.8, 45.7], zoom: 40 } }, make) as MapConfig;
    expect(out.view).toMatchObject({ center: [4.8, 45.7], zoom: 22 });
  });

  test("style catégoriel sur une couche existante, refus sinon", () => {
    const withLayer = { ...base, layers: [make("c1")] };
    const out = applyMapClientOp(withLayer, { op: "setLayerCategoricalStyle", args: { layerId: "col-c1", field: "statut" } }, make) as MapConfig;
    expect((out.layers[0] as { symbology?: { type: string; field: string } }).symbology).toMatchObject({ type: "categorical", field: "statut" });
    expect(applyMapClientOp(base, { op: "setLayerCategoricalStyle", args: { layerId: "x", field: "f" } }, make)).toBe("Couche inconnue : x");
  });
});
```

Avant d'écrire, lire le type réel de `symbology` catégorielle (`shell/src/api/types.ts`, type
`LayerSymbology`/`CategoricalSymbology`, SP-25) : s'il exige une palette ou des catégories,
générer `categories: []` et laisser l'éditeur de symbologie existant calculer les valeurs (il le
fait à l'ouverture pour une symbologie vide, à vérifier) ; ajuster l'assertion en conséquence.

- [ ] **Step 2 : Constater l'échec** — `cd shell && npx vitest run src/map/copilot/applyMapClientOp.test.ts`.

- [ ] **Step 3 : Implémentation** — `mapClientTools.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
// GEO-17 : outils client du copilote de l'éditeur de carte (exécutés dans le navigateur,
// sur le brouillon ; rien n'est enregistré sans clic « Enregistrer »).
import type { CopilotToolSchema } from "../../api/types";

export const MAP_CLIENT_TOOLS: CopilotToolSchema[] = [
  {
    type: "function",
    function: {
      name: "addCollectionLayer",
      description: "Ajoute à la carte une couche affichant une collection du cœur.",
      parameters: {
        type: "object",
        properties: { collectionId: { type: "string" } },
        required: ["collectionId"],
      },
    },
  },
  {
    type: "function",
    function: {
      name: "setMapView",
      description: "Centre la carte (longitude, latitude) et règle le zoom (0 à 22).",
      parameters: {
        type: "object",
        properties: {
          center: { type: "array", items: { type: "number" }, minItems: 2, maxItems: 2 },
          zoom: { type: "number" },
        },
        required: ["center", "zoom"],
      },
    },
  },
  {
    type: "function",
    function: {
      name: "setLayerCategoricalStyle",
      description: "Colore une couche existante selon les valeurs d'un champ.",
      parameters: {
        type: "object",
        properties: { layerId: { type: "string" }, field: { type: "string" } },
        required: ["layerId", "field"],
      },
    },
  },
];
```

(forme exacte de `CopilotToolSchema` : copier celle d'un outil client existant, par exemple
`applySqlDraft` dans `shell/src/pages/SqlLabPage.tsx` ou `builder/copilot/clientTools.ts`.)

`applyMapClientOp.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
import type { CopilotClientOp, MapConfig, MapLayer } from "../../api/types";

export function applyMapClientOp(
  config: MapConfig,
  op: CopilotClientOp,
  makeLayer: (collectionId: string) => MapLayer | null,
): MapConfig | string {
  const args = op.args as Record<string, unknown>;
  if (op.op === "addCollectionLayer") {
    const id = String(args.collectionId ?? "");
    if (config.layers.some((l) => (l as { collectionId?: string }).collectionId === id)) return config;
    const layer = makeLayer(id);
    return layer ? { ...config, layers: [...config.layers, layer] } : `Collection inconnue : ${id}`;
  }
  if (op.op === "setMapView") {
    const center = args.center as [number, number];
    const zoom = Math.min(22, Math.max(0, Number(args.zoom)));
    if (!Array.isArray(center) || center.length !== 2 || !Number.isFinite(zoom)) return "Vue invalide";
    return { ...config, view: { ...config.view, center, zoom } };
  }
  if (op.op === "setLayerCategoricalStyle") {
    const layerId = String(args.layerId ?? "");
    if (!config.layers.some((l) => l.id === layerId)) return `Couche inconnue : ${layerId}`;
    return {
      ...config,
      layers: config.layers.map((l) =>
        l.id === layerId ? ({ ...l, symbology: { type: "categorical", field: String(args.field) } } as MapLayer) : l,
      ),
    };
  }
  return `Opération inconnue : ${op.op}`;
}
```

`MapCopilotPanel.tsx` :

```tsx
// SPDX-License-Identifier: Apache-2.0
import { useInstanceInfo } from "../../api/hooks";
import type { CopilotClientOp, MapConfig, MapLayer } from "../../api/types";
import { CopilotChat } from "../../builder/copilot/CopilotChat";
import { t } from "../../i18n";
import { applyMapClientOp } from "./applyMapClientOp";
import { MAP_CLIENT_TOOLS } from "./mapClientTools";

export function MapCopilotPanel({
  config,
  onChange,
  makeLayer,
}: {
  config: MapConfig;
  onChange: (next: MapConfig) => void;
  makeLayer: (collectionId: string) => MapLayer | null;
}) {
  if (useInstanceInfo().data?.copilotEnabled !== true) return null;
  function onClientOps(ops: CopilotClientOp[]) {
    let current = config;
    const results = ops.map((op) => {
      const next = applyMapClientOp(current, op, makeLayer);
      if (typeof next === "string") return next;
      current = next;
      return true;
    });
    onChange(current);
    return results;
  }
  return (
    <section aria-label={t("mapCopilot.label")} className="flex flex-col gap-2">
      <h3 className="text-sm font-medium text-ink">{t("mapCopilot.label")}</h3>
      <CopilotChat
        surface="map_editor"
        contextPayload={{ basemap: config.basemap, view: config.view,
          layers: config.layers.map((l) => ({ id: l.id, title: l.title, kind: l.kind, collectionId: (l as { collectionId?: string }).collectionId })) }}
        clientTools={MAP_CLIENT_TOOLS}
        opLabels={{ addCollectionLayer: t("mapCopilot.addLayer"), setMapView: t("mapCopilot.setView"),
          setLayerCategoricalStyle: t("mapCopilot.style") }}
        onClientOps={onClientOps}
      />
    </section>
  );
}
```

(règle des hooks : `useInstanceInfo()` est appelé inconditionnellement avant le `return null` —
c'est le cas ci-dessus.) `MapEditorPage.tsx` : dans l'inspecteur, après `CameraControls`,
`<MapCopilotPanel config={draft} onChange={updateDraft} makeLayer={makeCollectionLayer} />` où
`makeCollectionLayer` réutilise la fonction de construction de couche de collection de
`LayerPicker` (l'exporter depuis son module s'il est local, sans la dupliquer). Les collections
visibles sont dans le cache de `useCollections`/`useFeatureLayers` déjà chargé par `LayerPicker` ;
`makeLayer` renvoie `null` pour un id absent de cette liste (le copilote ne peut pas inventer une
collection). i18n `map` fr/en : `mapCopilot.label` « Copilote de la carte » / « Map copilot » ;
`mapCopilot.addLayer` « Couche ajoutée » / « Layer added » ; `mapCopilot.setView`
« Vue déplacée » / « View moved » ; `mapCopilot.style` « Style appliqué » / « Style applied ».

- [ ] **Step 4 : Falsification** — retirer le test d'unicité dans `addCollectionLayer` : le premier
test échoue. Remettre.

- [ ] **Step 5 : Vert** — `cd shell && npx vitest run src/map/copilot src/pages/MapEditorPage.test.tsx` ;
`cd shell && npx tsc --noEmit -p .`.

- [ ] **Step 6 : Commit**

```bash
git add shell/src/map/copilot shell/src/pages/MapEditorPage.tsx shell/src/map/LayerPicker.tsx \
  shell/src/i18n/domains/map.ts shell/src/i18n/en/map.ts
git commit -m "feat(shell): copilote de l'éditeur de carte (GEO-17)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

(fichiers i18n réels du domaine carte : `grep -rln "mapEditor.inspectLabel" shell/src/i18n`.)

---

### Task 20 : fournisseur LLM demandé à l'installation

**Constats :** D7 (« fournisseur demandé à l'installation »), UX-07 (le copilote est éteint par
défaut et rien ne le dit à l'installation).

**Files :**
- Modify : `scripts/install.sh` (nouvelle fonction après `prompt_etl_engine`, l. 274)
- Modify : `core/tests/test_install_script.py`

**Interfaces :**
- Consomme : `set_env_var`, `confirm`, convention `INSTALL_*` / `INSTALL_YES` du script ; variables
  déjà câblées dans compose/Helm : `CORE_LLM_PROVIDER`, `CORE_LLM_API_URL`, `CORE_LLM_API_KEY`,
  `CORE_LLM_MODEL`, `CORE_LLM_EGRESS_ALLOWLIST` (aucune variable nouvelle ; vérifier les noms
  exacts dans `.env.example` et la valeur « éteint » attendue par `Settings` — `none` ou vide).
- Produit : variables d'installation `INSTALL_LLM_PROVIDER` (`none` | `openai`), `INSTALL_LLM_API_URL`,
  `INSTALL_LLM_API_KEY`, `INSTALL_LLM_MODEL`.

- [ ] **Step 1 : Tests rouges** — dans `core/tests/test_install_script.py` (aide existante
`_run_install(install_workdir, fake_bin_path, extra_env=…)`, lecture du `.env` produit comme dans
les tests voisins) :

```python
def test_llm_provider_is_written_with_its_egress_allowlist(install_workdir, fake_bin_path):
    _run_install(install_workdir, fake_bin_path, extra_env={
        "INSTALL_LLM_PROVIDER": "openai",
        "INSTALL_LLM_API_URL": "https://llm.example.org/v1",
        "INSTALL_LLM_API_KEY": "sk-test",
        "INSTALL_LLM_MODEL": "gpt-test",
    })
    env = _read_env(install_workdir)
    assert env["CORE_LLM_PROVIDER"] == "openai"
    assert env["CORE_LLM_API_URL"] == "https://llm.example.org/v1"
    assert env["CORE_LLM_API_KEY"] == "sk-test"
    assert env["CORE_LLM_MODEL"] == "gpt-test"
    assert env["CORE_LLM_EGRESS_ALLOWLIST"] == "llm.example.org"


def test_llm_defaults_to_off_in_non_interactive_mode(install_workdir, fake_bin_path):
    _run_install(install_workdir, fake_bin_path, extra_env={})
    assert _read_env(install_workdir).get("CORE_LLM_PROVIDER", "none") in ("", "none")


def test_openai_provider_without_url_fails_loudly(install_workdir, fake_bin_path):
    result = _run_install(install_workdir, fake_bin_path, extra_env={"INSTALL_LLM_PROVIDER": "openai"}, check=False)
    assert result.returncode != 0
    assert "INSTALL_LLM_API_URL" in result.stderr
```

(`_read_env` et le paramètre `check` : utiliser les aides réelles du fichier ; si `_run_install`
n'expose pas `check`, appeler `subprocess.run` comme lui sans `check=True`.)

- [ ] **Step 2 : Constater l'échec** — `cd core && uv run pytest tests/test_install_script.py -q -k llm`.

- [ ] **Step 3 : Implémentation** — `scripts/install.sh`, juste après l'appel `prompt_etl_engine` :

```bash
prompt_llm_provider() {
  # D7 (v0.5-F) : le copilote IA est éteint tant qu'aucun fournisseur n'est déclaré.
  # Non interactif : INSTALL_LLM_PROVIDER=none|openai (+ INSTALL_LLM_API_URL/_API_KEY/_MODEL).
  # « openai » = toute API compatible OpenAI (Mistral, vLLM, Ollama…), d'où l'URL obligatoire.
  echo ""
  local provider="${INSTALL_LLM_PROVIDER:-}"
  local url="${INSTALL_LLM_API_URL:-}" key="${INSTALL_LLM_API_KEY:-}" model="${INSTALL_LLM_MODEL:-}"
  if [ -z "$provider" ]; then
    if [ "${INSTALL_YES:-0}" != "1" ] && confirm "Activer le copilote IA (API compatible OpenAI : URL, clé, modèle) ?"; then
      provider=openai
      read -r -p "URL de l'API (ex. https://api.mistral.ai/v1) : " url
      read -r -s -p "Clé d'API : " key; echo ""
      read -r -p "Modèle : " model
    else
      provider=none
    fi
  fi
  case "$provider" in
    none)
      set_env_var CORE_LLM_PROVIDER none
      echo "Copilote IA désactivé (réactivable plus tard : CORE_LLM_* dans .env)."
      ;;
    openai)
      if [ -z "$url" ] || [ -z "$model" ]; then
        echo "✗ INSTALL_LLM_API_URL et INSTALL_LLM_MODEL sont requis avec INSTALL_LLM_PROVIDER=openai." >&2
        exit 1
      fi
      local host="${url#*://}"
      host="${host%%/*}"
      host="${host%%:*}"
      set_env_var CORE_LLM_PROVIDER openai
      set_env_var CORE_LLM_API_URL "$url"
      set_env_var CORE_LLM_API_KEY "$key"
      set_env_var CORE_LLM_MODEL "$model"
      set_env_var CORE_LLM_EGRESS_ALLOWLIST "$host"
      echo "✓ Copilote IA : ${model} via ${host}"
      ;;
    *)
      echo "✗ INSTALL_LLM_PROVIDER inconnu : ${provider} (attendu : none ou openai)." >&2
      exit 1
      ;;
  esac
}

prompt_llm_provider
```

Vérifier : (1) la valeur réelle attendue par `Settings` pour « éteint » (`CORE_LLM_PROVIDER`
vide, `none` ou `disabled`) et pour le fournisseur compatible OpenAI (lire
`core/app/settings.py` de v0.3-b et `core/app/copilot/llm*.py`) — remplacer `none`/`openai` par
les valeurs réelles ; (2) le format de `CORE_LLM_EGRESS_ALLOWLIST` (hôte seul, liste séparée par
des virgules, avec port ?) dans `egress_guard`/la doc `.env.example` ; (3) que `set_env_var` ne
journalise pas la valeur (la clé d'API ne doit apparaître dans aucune sortie). Mettre à jour la
section « Copilote » du guide d'installation (`docs/guides/`, fichier qui documente
`INSTALL_CORE_ETL_ENABLED`) avec les quatre variables `INSTALL_LLM_*`.

- [ ] **Step 4 : Vert** — `cd core && uv run pytest tests/test_install_script.py tests/test_deployability.py -q` ;
`shellcheck scripts/install.sh` si le hook pre-commit `shellcheck` existe (`grep -n shellcheck .pre-commit-config.yaml`).

- [ ] **Step 5 : Commit**

```bash
git add scripts/install.sh core/tests/test_install_script.py \
  $(grep -rl "INSTALL_CORE_ETL_ENABLED" docs/guides)
git commit -m "feat(deploy): l'installeur demande le fournisseur du copilote IA (D7)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 21 : spec E2E du parcours « wow » (V11) et parcours réel j14

**Constats :** spec E2E V11 de la feuille de route (« du premier écran à une app partagée lue sur
mobile, en 15 clics au plus »), piège n°6.

**Files :**
- Create : `shell/e2e/wow-parcours.spec.ts`, `shell/e2e/journeys/j14/wow.spec.ts`
- Modify : `shell/e2e/mocks.ts` (handlers des routes `starter`), `shell/playwright.config.ts`
  seulement si le dossier `journeys/` est exclu de la suite mockée (vérifier `testIgnore`)

**Interfaces :**
- Consomme : toutes les surfaces de T1 à T18 ; handlers MSW/Playwright existants de `mocks.ts`
  (patron `page.route("**/v1/…")`).
- Produit : un compteur de clics `clicks` dans la spec ; aucune API.

- [ ] **Step 1 : Écrire la spec mockée** — `shell/e2e/wow-parcours.spec.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
// V11 : premier écran → app avec données → tableau de bord dérivé → partage propagé → lecture
// sur mobile par un second compte. Budget : 15 clics côté créateur.
import { devices, expect, test } from "@playwright/test";
import { installMocks } from "./mocks";

test("parcours wow en 15 clics au plus", async ({ page, browser }) => {
  let clicks = 0;
  const click = async (locator: ReturnType<typeof page.getByRole>) => {
    clicks += 1;
    await locator.click();
  };
  await installMocks(page, { profile: "creator", ownedItems: 0 });

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Démarrer" })).toBeVisible();
  await click(page.getByRole("link", { name: "Créer" }));
  await click(page.getByRole("button", { name: /Suivi de chantier/ }));
  await expect(page).toHaveURL(/\/apps\/app-wow\/edit$/);

  await page.goto("/maps/map-chantiers");
  await click(page.getByRole("button", { name: "Créer un tableau de bord à partir de cette carte" }));
  await expect(page).toHaveURL(/\/apps\/dash-wow\/edit$/);

  await click(page.getByRole("button", { name: /Actions/ }));
  await click(page.getByRole("menuitem", { name: "Partager" }));
  await click(page.getByRole("checkbox", { name: "Équipe terrain" }));
  await expect(page.getByRole("checkbox", { name: "Partager aussi les cartes et données utilisées" })).toBeChecked();
  await click(page.getByRole("button", { name: "Enregistrer" }));
  expect(clicks).toBeLessThanOrEqual(15);

  const reader = await browser.newContext({ ...devices["Pixel 7"], locale: "fr-FR" });
  const readerPage = await reader.newPage();
  await installMocks(readerPage, { profile: "reader" });
  await readerPage.goto("/apps/dash-wow");
  await expect(readerPage.getByRole("heading", { level: 1, name: "Chantiers — tableau de bord" })).toBeVisible();
  await expect(readerPage.getByRole("button", { name: "Retour" })).toBeVisible();
  await reader.close();
});
```

Adapter au mécanisme réel de `shell/e2e/mocks.ts` (nom de la fonction d'installation, choix
du profil, comptes) ; ajouter les handlers : `GET /v1/samples`, `POST /v1/templates/*/instances`
(→ `{ itemId: "app-wow", kind: "app" }`), `POST /v1/items/map-chantiers/derived-dashboard`
(→ `{ itemId: "dash-wow", kind: "dashboard" }`), `POST /v1/items/*/sharing/propagate`
(→ rapport vide), `GET /v1/configs/by-item/dash-wow` (config avec un widget `map` à `mapItemId`
et un `kpi`), `GET /v1/configs/by-item/map-chantiers` (config `kind: "map"`). Le libellé du bouton
du gabarit dans `/create` est celui de T7 ; le menu d'actions et le panneau de partage, ceux de
`ItemActions`/`ShareForm` (vérifier les noms accessibles réels). Le compteur ne compte que les
clics du créateur ; la saisie de titre n'est pas un clic.

- [ ] **Step 2 : Lancer la spec** — `cd shell && npx playwright test e2e/wow-parcours.spec.ts`.
Attendu : PASS. Un échec ici signale un trou réel de parcours (libellé manquant, navigation
absente) : le corriger dans la tâche fautive, pas dans la spec.

- [ ] **Step 3 : Parcours réel** — `shell/e2e/journeys/j14/wow.spec.ts` : même scénario, sans
mocks, contre une stack réelle (patron des parcours `journeys/j1x` existants : connexion OIDC,
nettoyage des items créés en `afterAll`) ; le lecteur est le compte de démonstration Lecteur du
realm. **Non exécuté dans le couloir** (pas de `docker compose up`) : il est consigné en Écarts et
au backlog comme rejeu dû.

- [ ] **Step 4 : Specs touchées par le couloir** — relancer les specs E2E qui couvrent les surfaces
modifiées : `cd shell && npx playwright test e2e/navigation*.spec.ts e2e/catalog*.spec.ts e2e/new-item*.spec.ts e2e/visual-query*.spec.ts e2e/pipeline-builder.spec.ts e2e/share*.spec.ts e2e/app-runtime*.spec.ts e2e/map-editor*.spec.ts e2e/a11y-audit.spec.ts`
(liste réelle : `ls shell/e2e/*.spec.ts` puis retenir celles qui citent `/?type=`, `/bookmarks`,
`/reports`, `/tasks`, `visual-query`, `Nouveau`, `ShareForm`, `/apps/`, `/maps/`). Tout rouge est
réel (CLAUDE.md) : corriger.

- [ ] **Step 5 : Commit**

```bash
git add shell/e2e/wow-parcours.spec.ts shell/e2e/journeys/j14/wow.spec.ts shell/e2e/mocks.ts
git commit -m "test(e2e): parcours wow V11 (créateur puis lecteur mobile, 15 clics au plus)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

(ajouter les specs E2E existantes mises à jour au Step 4.)

---

### Task 22 : revue de clôture du couloir v0.5-F

**Files :**
- Modify : `CHANGELOG.md` (section non publiée), `docs/revue/2026-09-04-backlog.md`,
  `docs/revue/audit-2026-10-16/100-reliquats-partiels.md` si un AUD y est cité,
  `docs/revue/inventaire-fonctionnalites.jsonl` (déjà touché), bilan régénéré
  (`docs/revue/bilan-fonctionnalites.{html,md}`, `historique-sante.jsonl`),
  `docs/superpowers/2026-08-27-historique-execution-continu.md`, `CLAUDE.md` (une ligne dans `### Livré`)

**Interfaces :** aucune ; consomme tout le couloir.

- [ ] **Step 1 : Portes statiques**

```bash
cd core && uv run ruff check . && uv run ruff format --check . && uv run lint-imports
cd core && uv run mypy --strict app/auth app/secrets app/analytics app/copilot app/admin_tools app/roles app/net_pin.py
cd core && uv run python scripts/check_mypy_baseline.py   # cliquet .mypy-baseline.json (nom réel : grep -n mypy-baseline .github/workflows/ci.yml)
cd shell && npm run lint && npm run format:check && npx tsc --noEmit -p .
```

Attendu : tout vert. `app.starter` est dans le contrat de couches (T5) ; aucune arête
`app.configs → app.starter`.

- [ ] **Step 2 : OpenAPI et types** — incantation de CLAUDE.md (§ Commandes) puis
`git diff --stat core/openapi.json shell/src/api/generated/`. Attendu : diff **vide** (T5, T6, T14,
T15, T17 ont déjà régénéré) ; un diff non vide = une tâche a oublié la régénération (piège n°1) :
committer la régénération dans un commit `chore(api): …`.

- [ ] **Step 3 : Tests ciblés du couloir (pas la suite complète, RAM)**

```bash
cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_ux \
  uv run pytest tests/test_items_type_list.py tests/test_starter_samples.py tests/test_migration_0250.py \
  tests/test_starter_templates.py tests/test_map_widgets.py tests/test_configs_guest_access.py \
  tests/test_migration_0251.py tests/test_starter_derive.py tests/test_starter_propagation.py \
  tests/test_install_script.py tests/test_feature_inventory.py tests/test_builder_templates*.py \
  tests/test_copilot*.py -q
cd shell && npx vitest run src/auth src/shell src/pages src/builder/widgets src/builder/copilot src/map/copilot src/api
```

Vérifier qu'aucun test `postgis` n'est `skipped` (piège SP-43) : `-rs` doit lister 0 skip postgis.

- [ ] **Step 4 : Revue de branche (piège n°4, n°14)** — relire `git diff <base>..HEAD` du couloir
avec cette liste de jumelles, chaque point vérifié dans le code :
1. Toute lecture de couches de widget carte suit `mapItemId` : `guest_access`, `find_referencing_config_kinds`,
   export d'app, légende `AppRuntimePage`, `referencedCollections.ts` (case de partage de collections du
   `ShareForm`), propagation (T15), `lineage`, impression (`PrintOverlays`), copilote `app_builder`
   (`contextPayload` décrit-il encore les couches inline ?). Toute jumelle oubliée est corrigée ici.
2. Les URL retirées (`/?type=map`, `/bookmarks`, `/reports`, `/tasks`, `/datasets/visual-query/*`)
   redirigent toutes, et aucun lien interne ne les cite encore (`grep -rn` sur `shell/src` et `e2e`).
3. `toFrontLayer()` (`itemClient.ts`, piège n°5) : aucun nouveau champ de couche n'a été introduit ;
   si oui, il est relu.
4. Le panneau Démarrer et l'Accueil lecteur respectent la doctrine « privilège manquant = masqué ».
5. Le copilote `reader` n'expose aucun outil d'écriture (test T17) et `create` passe par la
   confirmation HMAC existante.
6. Migration 0251 : rejouée sur base non vide dans les deux sens (test T9) ; le comparateur
   modèle↔Alembic reste vert.

- [ ] **Step 5 : Documentation** — `CHANGELOG.md`, section non publiée, en anglais :

```markdown
### Changed
- Navigation: four spaces (Home/Catalog, Create, Data, Administration); Activity (formerly Tasks) is an Administration entry. `/bookmarks`,
  `/reports` and `/tasks` now redirect to `/?tab=views`, `/?tab=reports` and `/activity`.
- "New" offers four choices (Map, App, Data, Pipeline); apps, dashboards and sites are shown as "App".
- Visual query is now the visual mode of the pipeline editor: `/datasets/visual-query/*` redirects
  to `/pipelines/*/visual`.
- **Breaking (D13):** the app map widget references a map item (`props.mapItemId`). Migration
  0251 converts inline map settings into map items (sharing copied, previous config kept in
  history). Inline settings are still read but no longer authored.

### Added
- Sample datasets loadable from the UI (`GET /v1/samples`, `POST /v1/samples/{id}/load`) and five
  ready-to-use templates with data (`POST /v1/templates/{id}/instances`).
- "Create a dashboard from this map" (`POST /v1/items/{id}/derived-dashboard`).
- Sharing an app can also share the maps and data it uses (`POST /v1/items/{id}/sharing/propagate`).
- Copilot on the Create page, the map editor and app pages (reader, read-only); the installer asks
  for the LLM provider (`INSTALL_LLM_*`).
```

Backlog : clore les entrées UX-01, 03, 05, 06, 07, 09, 11, 22, GEO-17, SHELL-07 (référence au couloir
v0.5-F) ; UX-08 passe « partiel » (propagation livrée, refonte du panneau non) ; ouvrir une entrée
pour le rejeu `journeys/j14/wow.spec.ts` sur stack réelle. Inventaire puis bilan :
`cd core && PYTHONPATH=. uv run python scripts/feature_health_cli.py --repo .. --write`.
Historique : entrée détaillée (déviations, défauts trouvés en revue, Écarts ci-dessous). CLAUDE.md :
**une seule ligne** dans `### Livré`, puis
`python3 scripts/check_claude_md_size.py CLAUDE.md .claude-md-size-threshold`.

- [ ] **Step 6 : Commit**

```bash
git add CHANGELOG.md CLAUDE.md docs/revue/2026-09-04-backlog.md docs/revue/bilan-fonctionnalites.html \
  docs/revue/bilan-fonctionnalites.md docs/revue/historique-sante.jsonl \
  docs/superpowers/2026-08-27-historique-execution-continu.md
git commit -m "docs: clôture du couloir v0.5-F parcours et navigation

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## Écarts

Écarts assumés entre la feuille de route / les constats et ce plan, à valider par Tanguy :

1. **UX-02 et UX-10** ne sont pas replanifiés : déjà traités par le couloir URG (T12/T13 de v0.2.1).
2. **Hors couloir** : UX-13 (URL canoniques), UX-12, UX-14 à UX-17 ; UX-18 et l'audit RGAA
   appartiennent à v0.5-G, comme le chargement paresseux deck.gl/3D, le préchargement de routes,
   les budgets de chunks, `placeholderData`/memo, les DTO `ItemClient` tirés de l'OpenAPI et la
   suppression de `ui/` legacy.
3. **Quatre espaces (décision Tanguy, 2026-12-06)** : Accueil/Catalogue, Créer, Données,
   Administration, comme la feuille de route. « Tâches » devient « Activité » mais n'est pas un
   cinquième espace : c'est une entrée de `SettingsNav` (Administration), la cloche y renvoie.
4. **Jeux d'exemple fictifs** (communes, signalements, chantiers générés de façon déterministe) :
   le jeu de démo réel français (BAN, ADMIN EXPRESS) est reporté (licence et poids à trancher).
5. **Gabarits** : les centres des `flyTo` de la story et les champs des formulaires restent ceux des
   gabarits actuels ; seules les sources et les cartes sont liées aux données d'exemple.
6. **Tableau de bord dérivé** : le filtre de période prévu est remplacé par un `selectFilter`
   (le contexte temps exige un dataset avec `timeField`, absent d'une simple carte).
7. **MCP** : `create_item` ne gagne pas d'option `withSample` ; les configs inline de widget carte
   restent acceptées par le MCP et l'import (lecture conservée, plus d'écriture par le builder).
8. **Migration 0251** : le downgrade s'appuie sur `audit_log` ; une purge RGPD qui efface le
   payload de ces lignes rend le downgrade inopérant pour les apps concernées (laissées en l'état).
   Aucune table de suivi : le comparateur modèle↔Alembic l'aurait refusée sans modèle.
9. **Propagation du partage** : additive uniquement (aucun retrait quand on retire un groupe de
   l'app) ; `propagatedFrom` peut manquer sur l'audit `item.share` si `set_sharing_service`
   n'accepte pas de payload supplémentaire.
10. **Forme du résultat MCP** (`openCreatedItem`) à vérifier sur la boucle réelle (piège n°3).
11. **Parcours `journeys/j14/wow.spec.ts`** écrit mais non exécuté dans le couloir (pas de stack réelle).
12. **Aucun code d'erreur nouveau** : `NOT_FOUND`/`UNPROCESSABLE_CONTENT` de v0.3-b suffisent ;
    migrations utilisées : 0250 et 0251 sur la plage réservée 0250-0259.
