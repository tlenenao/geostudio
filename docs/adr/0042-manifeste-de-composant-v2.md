# ADR 0042 — Manifeste de composant v2 (plateforme universelle de composants, voie C0)

- Statut : **proposée** (2026-12-22). À l'acceptation, remplace **partiellement** l'ADR 0031 : son point 5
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

## Décision proposée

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
- Côté shell, `WidgetDefinition` ne change pas. Un test de parité (sur le modèle de `builtinWidgetTypes.test.ts`)
  vérifie que `events`/`actions` du registre React égalent ceux du manifeste. Un widget n'est jamais réécrit
  pour C0.

### 5. Preuve « second renderer » la moins chère

Aucun second renderer n'existe (constat ci-dessus). La règle 3 de `CLAUDE.md` interdit un second moteur
d'**application** ; un adaptateur de **widget** ne la contredit pas, mais il n'a pas de client réel en C0. Proposé
(QCM 3) : en C0, la preuve d'indépendance est que **le cœur valide, décrit et documente tout composant à partir
de son seul manifeste**, sans exécuter de React. Le vrai second renderer (Web Component d'un natif, ou rendu HTML
statique pour les rapports) est renvoyé à C3, quand un besoin réel le demande (garde-fou de #283).

### 6. Obligations a11y et i18n

- Natifs : `label.fr` et `label.en` obligatoires (refus 422 sinon). `a11y.role` est obligatoire. Chaque natif reste
  couvert par `a11y-audit.spec.ts`.
- Tiers : les mêmes champs sont obligatoires mais **déclaratifs**. Le shell affiche « accessibilité non
  vérifiée » pour un composant tiers ; la sandbox ne permet pas d'auditer le DOM de la frame depuis le parent.

### 7. Hors C0 (explicitement)

Contrat DOM v2 et protocole v2. Payloads d'événements typés côté sandbox. Capacité `selection` servie aux
extensions. Second renderer. Place de marché ou registre public de composants. Signature des manifestes tiers.
Quotas CPU/mémoire (déjà hors périmètre dans l'ADR 0031). Migration en base des lignes `extensions`. Tout
changement visible du builder.

## Conséquences

- Une seule description lisible par machine de chaque composant. Le copilote, le MCP et l'ADR 0043 (choix des
  widgets sans effet) la consomment au lieu de `configSchema` et de listes écrites à la main.
- `WidgetPropDescriptor` et `WcWidgetManifest.props` deviennent des vues dérivées. Leur suppression est un suivi
  C1, pas C0.
- Contrat : ajout de champs seulement. La porte `api-breaking` reste verte, et v2 est en `alpha`.
- Risque : le fichier de capacités des natifs peut diverger du code (un widget qui se met à écrire sans
  déclarer d'effet). Le filet proposé est un test qui cherche les appels d'écriture d'`ItemClient` dans les
  widgets et exige un effet déclaré. C'est une heuristique (piège 11 : un grep ne prouve pas l'absence), à
  compléter en revue.

## Questions à trancher (QCM)

1. **Périmètre de C0.** (a) Papier seul : cet ADR suffit. (b) ★ Schéma Pydantic, adaptateur v1→v2 et manifestes
   natifs générés dans le cœur, publiés `x-experimental`, sans changement du shell hors test de parité.
   (c) (b) plus le registre shell réécrit derrière le manifeste.
   *(b) : on éprouve le schéma sur 30 widgets réels et sur les extensions v1, ce que le papier ne fait pas, sans
   toucher au rendu ni aux portes.*
2. **Durée de vie du contrat DOM v1.** (a) ★ Gelé et servi jusqu'en 2.0. (b) Déprécié à la 1.1, retiré 6 mois
   plus tard (ADR 0030). (c) Inchangé, sans échéance.
   *(a) : aucun auteur tiers n'est cassé, et l'adaptateur rend le coût du maintien presque nul.*
3. **Preuve « second renderer » en C0.** (a) ★ Aucune : le cœur valide et décrit tout depuis le manifeste seul.
   (b) Web Component Lit d'un natif (`indicator`) hors React. (c) Rendu HTML statique de `text` et `indicator`.
   (d) L'export d'app (déjà React, ce ne serait pas une preuve).
   *(a) : sans client réel, un second renderer est l'abstraction théorique que #283 interdit ; c'est C3.*
4. **Forme de `props`.** (a) ★ JSON Schema 2020-12, généré depuis Pydantic pour les natifs. (b) Liste de
   descripteurs scalaires étendue (forme v1). (c) Les deux.
   *(a) : les props natives (colonnes, onglets, champs de formulaire) ne sont pas scalaires ; le JSON Schema existe
   déjà (`widget_json_schemas`).*
5. **Libellés.** (a) ★ Objet `{fr, en}` dans le manifeste. (b) Clé i18n du shell. (c) Chaîne unique.
   *(a) : un manifeste tiers n'a pas accès au catalogue i18n du shell ; une clé ne serait lisible que pour les natifs.*
6. **Capacités des natifs.** (a) ★ Fichier de données dans le cœur et test de parité avec le registre. (b) Champ
   ajouté à chaque `registerWidget` côté shell, exporté au build. (c) Déduites par analyse statique.
   *(a) : le cœur valide ; une source shell exigerait un export au build, que la CI ne régénère pas aujourd'hui.*
7. **Effets d'un composant tiers.** (a) ★ Déclaratifs ; un tiers n'a pas d'API, donc `effects` ne sert qu'à
   l'affichage et à l'ADR 0043. (b) Un tiers est exclu de toute UI générée, quoi qu'il déclare.
   (c) Vérifiés par revue humaine avant activation.
   *(a) : la sandbox est la vraie frontière ; (b) reste possible dans l'ADR 0043 (son QCM 2).*
