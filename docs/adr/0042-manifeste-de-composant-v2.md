# ADR 0042 — Manifeste de composant v2 (plateforme universelle de composants, voie C0)

- Statut : **acceptée** (2026-12-22, Tanguy). Remplace **partiellement** l'ADR 0031 : son point 5
  (« Gel ») est réécrit ci-dessous ; ses points 1 à 4 (sandbox, réseau, mode de confiance, intégrité) restent en
  vigueur et s'appliquent tels quels aux composants tiers v2.
- Source : ADR 0040 (option C acceptée le 2026-12-22) ; `docs/revue/2026-12-22-brainstorm-reorg-depot.md`
  (axe 4, phasage C0 → C3, QCM 7 et 8) ; issues #283 et #281 ; ADR 0030 (stabilité du contrat).
- Références : `Refs #283`. L'ADR 0043 (UI générative éphémère, C1) s'appuie sur ce manifeste.

## Contexte

L'ADR 0040 retient une plateforme universelle de composants : un manifeste indépendant du framework,
avec des capacités déclarées et des adaptateurs de rendu. Aujourd'hui, deux descriptions coexistent sans
modèle commun : le registre React des widgets natifs et le manifeste des extensions. Le cœur valide déjà
les deux, mais par deux chemins distincts. C0 définit le manifeste v2, ses règles de coexistence avec le
contrat v1 gelé, et l'adaptateur qui y fait entrer l'existant **sans réécrire de widget**.

## Constat vérifié dans le code

- **Registre natif = code React.** `WidgetDefinition` (`shell/src/builder/registry.ts:24-47`) porte type,
  libellé, `defaultProps`, `defaultSize`, `events`, `actions`, `configSchema` (l. 36 : sous-ensemble scalaire
  éditable par le copilote), puis `PropsPanel` et `Component` (l. 37-46), des fonctions React. Il n'est donc
  pas sérialisable. Les libellés sont traduits au chargement (`t("widgetIndicator.paletteLabel")`,
  `shell/src/builder/widgets/indicator.tsx:254`).
- **Manifeste d'extension v1** : `WcWidgetManifest` (`shell/src/builder/wc/manifest.ts:2-18`) déclare des props
  scalaires (`string|number|boolean|dataSource`), `events`, `actions`, `defaultSize`, `permissions.collections`
  et `sdkVersion`. Il est adapté au registre par `registerWcWidget` (`registerWcWidget.ts:7-17` : un adaptateur
  manifeste → `WidgetDefinition` existe donc déjà). Côté cœur, `ExtensionCreate`
  (`core/app/extensions/schemas.py:130-146`) fixe `SdkVersion = Literal[1]` (l. 60).
- **Contrat gelé** : `DOM_CONTRACT_V1` (`shell/src/builder/wc/domContract.ts:5-19`, 11 propriétés + `gs:ready`).
  `domContract.test.tsx` vérifie l'hôte in-DOM, le pont `public/sandbox/bridge.js` et
  `examples/external-widget/sdk.d.ts` (l. 60). Le protocole `postMessage` v1 est gelé avec lui
  (`shell/src/builder/sandbox/protocol.ts:1-3`).
- **Le cœur connaît déjà le schéma des props natives, sans React.** `WIDGET_PROPS`
  (`core/app/configs/widget_props.py:270-301`) a un modèle Pydantic par type natif : 30 types, autant que
  `builtin_widget_types.json`. `widget_json_schemas()` (l. 368) produit leur JSON Schema, plus celui des
  extensions via `extension_props_model()` (l. 352). Ces schémas sont publiés par `GET /v1/schemas/widgets`
  (`core/app/schemas_routes.py:37`) et par la ressource MCP `schema://widgets`
  (`core/app/mcp/tools/__init__.py:93`). Les liaisons CEL `{"$expr": …}` sont admises sur les props
  scalaires (`BStr`/`BNum`/`BBool`, `widget_props.py:23-26`), sauf `map.mapItemId` (D13).
- **Validation à l'écriture** : `widget_type_errors()` (`core/app/configs/widget_registry.py:47-75`) accepte un
  type natif, ou l'id d'une extension activée du tenant dont les props sont validées par son manifeste.
- **Deux descripteurs de props jumeaux, non unifiés** : `WidgetPropDescriptor` (`shell/src/builder/widgetPropSchema.ts:8-13`)
  le dit lui-même (« même shape, délibérément non unifiées »).
- **Pas de second renderer aujourd'hui.** L'export d'app (statique ou connecté) embarque le même runtime React :
  `shell/src/staticExport/entry.tsx:129` rend `<AppRenderer config={config} mode="runtime" />`. L'impression
  (`core/app/export/jobs.py`) pilote ce même shell dans Playwright. Le seul hôte hors React est le pont de
  sandbox (`bridge.js`, JS sans framework), mais il exécute un module tiers : il ne rend pas un widget natif.
- **Aucune capacité déclarée.** Rien ne dit qu'un widget écrit des données. Pourtant `form` crée, modifie et
  supprime des entités (`widgets/form/FormComponent.tsx:155-183`), et `analysis` lance un traitement
  (`widgets/analysis.tsx:79`). Les autres widgets lisent seulement. L'ADR 0043 a besoin de cette distinction.

## Décision

### 1. Le manifeste v2 (document déclaratif, validé par le cœur)

```jsonc
{
  "manifestVersion": 2,                 // version du SCHÉMA du manifeste
  "id": "indicator",                    // type natif, ou id d'extension "editeur.nom"
  "version": "1.0.0",                   // semver du composant (natif = version du cœur)
  "label": { "fr": "Indicateur", "en": "Indicator" },  // fr et en obligatoires (D2)
  "props": { /* JSON Schema 2020-12, objet, additionalProperties: false */ },
  "defaultSize": { "w": 2, "h": 2 },
  "capabilities": {
    "data":      { "sources": "none|one|many", "kinds": ["features", "analytics"] },
    "selection": { "emits": false, "consumes": true },
    "events":    [{ "name": "click", "payload": { /* JSON Schema */ } }],
    "actions":   [{ "name": "reset", "payload": { /* JSON Schema */ } }],
    "variables": { "writes": false },
    "effects":   []                     // "writeFeatures" | "runJob" | "createItem" | "openUrl"
  },
  "rendering": { "minSize": { "w": 1, "h": 1 }, "printable": true, "offline": false },
  "a11y": { "role": "region", "labelProp": "label", "keyboard": true },
  "runtime": { "kind": "builtin" }      // ou "webComponent" (ci-dessous)
}
```

- `props` est un vrai JSON Schema, pas une liste de descripteurs scalaires. Pour un natif, il est **généré**
  par le cœur depuis `WIDGET_PROPS` : il n'y a pas de seconde source. L'extension `x-bindable: false` marque
  une prop qui refuse une liaison CEL `$expr` (cas de `mapItemId`) ; par défaut, toute prop scalaire est liable,
  comme aujourd'hui.
- `capabilities.effects` est la seule information **nouvelle** et porteuse de sécurité : la liste vide signifie
  « lecture seule ». Pour un natif, le cœur la tient dans un fichier de données. Pour un tiers, elle est
  déclarative : le cœur ne la vérifie pas, et un composant tiers n'a de toute façon aucun accès à l'API
  (ADR 0031, point 2).
- `runtime.kind: "webComponent"` reprend tels quels les champs v1 : `tag`, `moduleUrl`, `integrity`,
  `isolation`, `connectHosts`, `imgHosts`, `permissions.collections`. S'y ajoute `domContract: 1`, le seul
  contrat de rendu tiers en C0.
- Aucun champ ne référence React. `PropsPanel` est **généré** depuis `props` (c'est déjà le cas des extensions,
  `generatedPropsPanel.tsx`). Un natif peut garder un panneau sur mesure, côté shell seulement.

### 2. Versionnement et coexistence avec v1

- Trois versions indépendantes : `manifestVersion` (schéma du manifeste), `domContract` (contrat DOM/protocole,
  aujourd'hui `sdkVersion`) et `version` (le composant).
- **v1 reste valide sans changement.** Une ligne `extensions` v1 est lue par une fonction pure du cœur,
  `manifest_v1_to_v2()`, sans migration en base. Le résultat est un manifeste v2 avec `effects: []`,
  `selection` à faux, des événements et actions sans payload typé, et `domContract: 1`.
- Le contrat DOM v1 et le protocole v1 restent **gelés et servis en parallèle jusqu'à 2.0** (QCM 2). Un ajout au
  contrat DOM reste additif et met à jour le test de parité, comme le prévoyait l'ADR 0031.
- La surface v2 est publiée en préversion (`x-experimental`, `x-stability-level: alpha`, `app/api_contract.py:16`).
  `/v1/extensions*` l'est déjà (ADR 0030).

### 3. Où vit la validation

Dans le cœur, et nulle part ailleurs : un modèle Pydantic `ComponentManifest` dans `core/app/extensions/`.
Ce module possède déjà le manifeste v1 ; sa place exacte dépend du contrat de couches `lint-imports`, à
vérifier à l'implémentation. `widget_type_errors()` reste le point d'entrée de la validation des documents :
il lit le manifeste v2 (natif ou adapté) au lieu de deux chemins. Le catalogue complet est publié en lecture par
`GET /v1/schemas/widgets`, enrichi d'une clé `manifests` (ajout seulement), et par `schema://widgets`.

### 4. Migration des widgets natifs par adaptateur (aucune réécriture)

- Le cœur produit les 30 manifestes natifs depuis `WIDGET_PROPS` et un fichier
  `builtin_widget_capabilities.json` (événements, actions, effets, rôle a11y). Ce fichier remplace
  `builtin_widget_types.json`, dont la liste des clés devient la source.
- Côté shell, `WidgetDefinition` garde ses champs React (`PropsPanel`, `Component`). Il gagne une référence au
  manifeste, servi par le cœur. Un test de parité (modèle : `builtinWidgetTypes.test.ts`) vérifie que
  `events`/`actions` du registre React égalent ceux du manifeste. Un widget n'est jamais réécrit pour C0.

### 5. Runtime des capacités dans le shell (un seul moteur)

Le runtime vient **après** le schéma, l'adaptateur et les 30 manifestes natifs (publiés `x-experimental`). Il vit
**derrière `AppRenderer`**, sans second moteur d'application (règle 3) : `WidgetHost` lit les capacités du manifeste
au lieu des champs codés dans le registre.

- **Données** : `capabilities.data` décrit les sources admises ; `DataProvider` reste le seul chemin vers `ItemClient`.
- **Liaisons CEL** : toute prop scalaire liable (`x-bindable`, vrai par défaut) est évaluée par `exprBindings.ts`,
  comme aujourd'hui. Le manifeste ne fait que déclarer ce qui est liable.
- **Sélection** : `selection.emits`/`consumes` branchent le widget sur le filtrage croisé existant
  (`AnalyticsContext`), sans canal nouveau.
- **Événements et actions** : le bus (`ActionBus`) n'accepte que les noms déclarés par le manifeste. Un payload
  déclaré est validé contre son JSON Schema avant livraison ; un payload invalide est ignoré et journalisé en dev.
- **Extensions** : elles passent par le même manifeste, adapté depuis v1 ; leur contrat DOM et leur protocole
  restent **v1, inchangés**. Les capacités que v1 ne porte pas (sélection, payload typé) ne leur sont pas servies en C0.

**Porte de chaque commit du lot runtime** : suite E2E complète verte, vitest et couverture au seuil, et test de
parité du contrat DOM v1 (`domContract.test.tsx`) inchangé et vert. Un commit qui touche `DOM_CONTRACT_V1`,
`protocol.ts` ou `bridge.js` est refusé.

### 6. Second renderer : DOM sans framework, pour le sous-ensemble sans effet

Un vrai second renderer est livré en C0. Il satisfait le critère « second renderer concret » de #283 et prouve que
le manifeste se suffit.

- **Emplacement** : `shell/src/renderers/dom/`, un dossier ordinaire du paquet `shell`. Ce n'est **pas** un paquet
  npm workspace : le piège 13 de `CLAUDE.md` documente sept classes de défauts nées d'un découpage en workspaces.
  Il est compilé par le même `tsconfig.json` et testé par le même vitest.
- **Frontière outillée** : aucune règle de couches n'existe dans le shell aujourd'hui (`shell/eslint.config.js` n'a
  ni `no-restricted-imports` ni plugin de frontières). Un bloc ESLint dédié à `src/renderers/dom/**` interdit
  `react`, `react-dom`, `@tanstack/*`, `src/builder/widgets/**` et `src/builder/AppRenderer*`, ainsi qu'`innerHTML`
  et `outerHTML` (le texte passe par `textContent`). Imports permis : le type du manifeste, `builder/expr.ts`
  (CEL, sans React), `builder/widgets/sanitizeMarkdown.ts` et `i18n/`. La règle `no-restricted-globals` sur
  `fetch` s'y applique déjà : le renderer **ne lit aucune donnée lui-même**.
- **Forme** : `renderDocument(container, doc, { manifests, data, locale })` rend un document du sous-ensemble
  `EphemeralUi` (ADR 0043) en DOM natif. `data` est un état de sources déjà résolu, fourni par l'hôte. Chaque
  widget est un custom element `gs-dom-<type>` sans Shadow DOM (thème par les variables CSS du shell). Un type hors
  sous-ensemble rend un emplacement « composant non disponible » étiqueté.
- **Sous-ensemble initial** : `text`, `indicator`, `table` et `list` (natifs à `effects: []`, sans carte ni
  graphique), puis l'élargissement au fil de l'eau sous la même porte.
- **Preuve** : un test de parité rend le même document par `AppRenderer` (mode `preview`) et par `renderDocument`,
  puis compare l'arbre d'accessibilité (rôles, noms, textes). Une E2E l'exécute dans le navigateur.
- **Consommateurs** : (1) la page de développement de la parité (`/internal/` en build de dev seulement, comme la
  galerie du kit) ; (2) **en production, dès C0 (amendement du 2026-12-22)** : l'export statique
  (`shell/src/staticExport/entry.tsx`). Un document dont tous les widgets sont dans le sous-ensemble est rendu par
  `renderDocument` (sans React) ; tout autre document garde `AppRenderer`, inchangé. La bascule est décidée par une
  fonction pure testée, jamais par un repli silencieux. L'E2E de parité (ci-dessus) s'exécute sur ce consommateur,
  donc sur le build de production, sans route de développement.

### 7. Obligations a11y et i18n

- Natifs : `label.fr` et `label.en` obligatoires (refus 422 sinon). `a11y.role` est obligatoire. Chaque natif reste
  couvert par `a11y-audit.spec.ts`. Le renderer DOM reprend le rôle et le nom déclarés et passe le même audit axe.
- Tiers : les mêmes champs sont obligatoires mais **déclaratifs**. Le shell affiche « accessibilité non
  vérifiée » pour un composant tiers ; la sandbox ne permet pas d'auditer le DOM de la frame depuis le parent.

### 8. Hors C0 (explicitement, renvoyé à C3 ou plus tard)

Contrat DOM v2 et protocole v2. Capacité `selection` et payloads typés servis aux extensions sandboxées. Widgets
à effet, carte et graphiques dans le renderer DOM. Consommateurs en production autres que l'export statique (intégration légère, rapports). Place de marché ou
registre public de composants. Signature des manifestes tiers. Quotas CPU/mémoire (hors périmètre dans
l'ADR 0031). Migration en base des lignes `extensions`.

## Conséquences

- Une seule description lisible par machine de chaque composant. Le copilote, le MCP, le runtime du shell, le
  renderer DOM et l'ADR 0043 la consomment au lieu de `configSchema` et de listes écrites à la main.
- `WidgetPropDescriptor` et `WcWidgetManifest.props` deviennent des vues dérivées. Leur suppression est un suivi.
- Contrat : ajout de champs seulement. La porte `api-breaking` reste verte, et v2 est en `alpha`.
- Deux renderers de widget à tenir en parité : le test d'arbre d'accessibilité en est le filet, sur le seul
  sous-ensemble déclaré.
- Risque : le fichier de capacités des natifs peut diverger du code (un widget qui se met à écrire sans déclarer
  d'effet). Le filet proposé est un test qui cherche les appels d'écriture d'`ItemClient` dans les widgets et exige
  un effet déclaré. C'est une heuristique (piège 11 : un grep ne prouve pas l'absence), à compléter en revue.

## Décisions du 2026-12-22 (Tanguy)

- **Périmètre de C0 : (c).** Schéma, adaptateur v1→v2 et 30 manifestes natifs (`x-experimental`) d'abord, puis le
  runtime des capacités dans le shell derrière `AppRenderer` (§ 5), sous la porte E2E complète, sans toucher au
  contrat DOM v1.
- **Second renderer : réel, maintenant.** Renderer DOM sans framework pour le sous-ensemble sans effet (§ 6).
- **Consommateur en production en C0 (amendement)** : l'export statique, avec bascule pure vers `AppRenderer` hors sous-ensemble (§ 6).
- **Contrat DOM v1** gelé et servi jusqu'en 2.0 (§ 2).
- **`props`** en JSON Schema 2020-12, généré depuis Pydantic pour les natifs (§ 1).
- **Libellés** en objet `{fr, en}` dans le manifeste (§ 1).
- **Capacités des natifs** dans un fichier de données du cœur, avec test de parité (§ 4).
- **Effets d'un tiers** déclaratifs ; la sandbox reste la frontière et l'ADR 0043 borne l'usage par le LLM.


## Plan d'implémentation par couloirs

Trois couloirs en parallèle, communs aux ADR 0042, 0043 et 0044. Un fichier n'a qu'un couloir propriétaire ; un
autre couloir peut l'**importer**, jamais l'éditer.

- **A — release, CI, ops, API, sécurité (dont l'ADR 0044).** Possède `core/app/bootstrap/`,
  `core/app/api_contract.py`, `core/app/auth/`, `core/app/admin_tools/`, `core/app/pipelines/routes.py`
  (en-tête du déclencheur), `core/tests/test_openapi_contract.py`, `core/tests/fixtures/anonymous_operations.txt`,
  `core/api-breaking-accepted.txt`, `core/app/roles/guards.py` (`RequirePrivilege`), `core/tests/fixtures/route_privileges.txt`,
  `shell/src/api/ApiError.ts`, `shell/src/api/apiErrorMessage.ts` (parseur RFC 7807 typé), `scripts/`, `.github/`, `deploy/`. **Seul régénérateur** de `core/openapi.json`
  et `shell/src/api/generated/core-schema.d.ts` : un autre couloir qui change une route ou un modèle le signale à A.
- **B — manifeste v2, runtime des capacités, `compose_ui`, rendu éphémère.** Possède `core/app/extensions/`,
  `core/app/configs/` (`widget_registry.py`, `widget_props.py`, `builtin_widget_*.json`), `core/app/schemas_routes.py`,
  `core/app/copilot/`, `core/app/mcp/tools/` (dont `ui.py` de `compose_ui` et l'enregistrement dans `__init__.py`),
  `shell/src/builder/**` (registre, `AppRenderer`, `wc/`, `sandbox/`, `copilot/`), `shell/src/api/` hors `generated/`,
  et les tests vitest et pytest de ces zones.
- **C — interopérabilité, second renderer DOM, a11y, i18n, E2E et docs.** Possède `core/app/genui/` (traducteurs
  OpenUI et A2UI, interface d'adaptation, tests fuzz), `shell/src/renderers/dom/`, le bloc ESLint qui garde ce
  dossier dans `shell/eslint.config.js`, `shell/e2e/**` (dont `a11y-audit.spec.ts` et `mocks.ts`), `shell/src/i18n/**`,
  `shell/src/shell/routes.tsx` (route de dev de la parité), `docs/guides/`,
  `docs/revue/inventaire-fonctionnalites.jsonl` et le bilan régénéré.

Dépendances d'ordre :

1. B commite le schéma `ComponentManifest` et les 30 manifestes natifs ; C démarre alors le renderer DOM contre ce
   schéma.
2. B commite le validateur `EphemeralUi` ; C écrit ses traducteurs contre lui (la sortie est validée par B, jamais
   dupliquée).
3. C commite `core/app/genui/` ; B branche alors `compose_ui(format=…)` sur les traducteurs.
4. B commite le rendu éphémère ; C écrit les E2E et l'audit a11y de la carte.
5. A régénère le contrat après chaque changement de route ou de modèle de B (signal explicite), puis livre l'ADR 0044.

**Exception assumée, la seule** : la migration `RequirePrivilege` (ADR 0044, phase 3) et le branchement du parseur
d'erreurs (phase 4) éditent des `routes.py` et des points d'affichage d'erreur détenus par B ou C. A les traite **par
lots d'un module**, chaque lot dans un commit isolé, après avoir vérifié que le couloir propriétaire n'a pas de
changement en cours sur ce fichier (`git log`/`git status` du lot) ; en cas de conflit, le propriétaire passe en
premier et A rejoue son codemod, qui est mécanique.

Chaque couloir ajoute ses propres clés i18n en les transmettant à C, qui reste seul à éditer les catalogues.
`CHANGELOG.md` n'a qu'une entrée par couloir, à la clôture, écrite par A.
