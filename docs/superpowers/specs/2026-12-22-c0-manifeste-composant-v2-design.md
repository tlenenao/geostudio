# C0 — Manifeste de composant v2 : spec de conception (couloir B)

- Date : 2026-12-22. Source d'autorité : **ADR 0042** (acceptée). L'ADR 0043 (C1) consomme ce manifeste ;
  l'ADR 0044 fixe le contrat d'erreurs (RFC 7807) des routes touchées.
- Périmètre : la part **couloir B** de C0 (backlog de nuit, tâches B02 à B07). Le renderer DOM (§ 6 de l'ADR),
  ses E2E, l'i18n et l'inventaire relèvent du couloir C ; la régénération OpenAPI/types relève du couloir A.
- Plan d'exécution : `docs/superpowers/plans/2026-12-22-c0-manifeste-composant-v2.md`.

## 1. Constat revérifié dans le code (2026-12-22, worktree `night/B`)

Les ancrages de l'ADR ont été relus ; ils tiennent, avec quatre précisions qui changent l'implémentation.

| Ancrage ADR | État réel |
|---|---|
| `WidgetDefinition` (`shell/src/builder/registry.ts:24-47`) | conforme ; `events`/`actions` en `readonly string[]`. 15 widgets en déclarent (ex. `mapWidget.tsx:157-158`, `data.tsx:109-110`, `chart.tsx:129`). |
| `WcWidgetManifest` (`shell/src/builder/wc/manifest.ts`) | conforme ; `label` est **une chaîne**, pas `{fr,en}`. |
| `ExtensionCreate` (`core/app/extensions/schemas.py:130-146`), `SdkVersion = Literal[1]` (l. 60) | conforme ; `label` chaîne, pas de champ a11y. |
| `WIDGET_PROPS` (`core/app/configs/widget_props.py:270-301`), 30 types | conforme ; `builtin_widget_types.json` a 30 entrées. |
| `widget_type_errors()` (`widget_registry.py:47-75`) | conforme ; deux chemins : `BUILTIN_WIDGET_TYPES` puis `extension_props_model()`. |
| `GET /v1/schemas/widgets` (`schemas_routes.py:37-45`) | retourne `{"widgets": …}`, **sans `response_model`** : rien de typé n'atteint l'OpenAPI. |
| Effets : `form` et `analysis` seuls | vrai **au rendu** (`Component`). Mais le `PropsPanel` de `map` écrit (`client.saveMapConfig`, `uploadMapIcon`, `deleteMapIcon`, `mapWidget.tsx:89,301,303`) : écritures **d'édition**, pas effets runtime. |

Précisions porteuses :

1. **Couches `lint-imports`** (`core/pyproject.toml`, contrat `layers`) : `app.configs` est **au-dessus**
   d'`app.extensions`. `app.configs` peut importer `app.extensions` (c'est déjà le cas, `widget_registry.py:22`),
   jamais l'inverse. Donc :
   - le **modèle** `ComponentManifest` vit dans `core/app/extensions/manifest.py` (comme le veut l'ADR § 3) ;
   - la **génération des 30 natifs** (qui lit `WIDGET_PROPS`) et `manifest_v1_to_v2()` (qui réutilise
     `extension_props_model()` pour que le JSON Schema d'une extension soit celui qui la valide) vivent dans
     `core/app/configs/component_manifests.py`. Aucune exemption `ignore_imports` n'est nécessaire.
2. **Libellés natifs `{fr, en}`** : ils n'existent aujourd'hui que dans les catalogues TS du shell
   (`shell/src/i18n/domains/widgets.ts`, clés `widget<Type>.paletteLabel`). Le cœur ne lit pas de TS : les libellés
   entrent dans `builtin_widget_capabilities.json`, et un test vitest de parité (lecture seule des catalogues, zone C)
   vérifie qu'ils égalent les `paletteLabel` fr/en. Aucun catalogue n'est édité par B.
3. **Pas de validateur JSON Schema** dans les dépendances (ni `jsonschema` côté cœur, ni `ajv` côté shell), et
   aucune dépendance de production nouvelle sans ADR. Le schéma d'un **payload** d'événement/action est donc
   restreint à un sous-ensemble : objet plat, `properties` scalaires (`string|number|integer|boolean`), `required`,
   `additionalProperties: false`. Le cœur refuse un payload hors sous-ensemble (422) ; le shell le valide par une
   fonction de ~30 lignes. Les `props` restent du JSON Schema 2020-12 complet (produit par Pydantic, jamais validé
   par un moteur générique : la validation des props passe toujours par les modèles Pydantic).
4. **`x-bindable` est dérivé, pas écrit** : une prop dont le schéma n'admet pas `ExprBinding` (seul cas actuel :
   `map.mapItemId`, `str | None`, D13) reçoit `x-bindable: false` à la génération. `WIDGET_PROPS` reste l'unique
   source ; aucun `json_schema_extra` à maintenir à la main.

## 2. Modèle `ComponentManifest` (cœur, Pydantic v2)

`core/app/extensions/manifest.py`, `extra="forbid"` partout, `manifestVersion: Literal[2]`.

- `id` : type natif ou id d'extension (même contrainte que `ExtensionCreate.id`). `version` : semver
  (`^\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?$`) ; natif = version du cœur, lue dans `core/pyproject.toml` comme `_core_version()` (`app/main.py:38-45`) ;
  `app.main` est au sommet des couches, donc non importable depuis `app.configs` : on relit le fichier (4 lignes)
  plutôt que d'ajouter une exemption.
- `label: LocalizedLabel {fr: str, en: str}`, tous deux non vides (ADR § 7, refus 422).
- `props: dict` : doit être `type: "object"` et `additionalProperties: false` (validateur), sinon refus.
- `defaultSize`, `rendering.minSize` : réutilisent `ExtensionSize` (`w, h > 0`).
- `capabilities` :
  - `data: {sources: "none"|"one"|"many", kinds: list["features"|"analytics"]}` ;
  - `selection: {emits: bool, consumes: bool}` ;
  - `events`, `actions` : `list[{name: str, payload: PayloadSchema | None}]`, noms uniques ;
  - `variables: {writes: bool}` ;
  - `effects: list["writeFeatures"|"runJob"|"createItem"|"openUrl"]`, uniques. Vide = lecture seule.
- `rendering: {minSize, printable: bool, offline: bool}`.
- `a11y: {role: str (non vide), labelProp: str | None, keyboard: bool}`.
- `runtime` : union discriminée sur `kind` :
  - `{"kind": "builtin"}` ;
  - `{"kind": "webComponent", tag, moduleUrl, integrity, isolation, connectHosts, imgHosts,
    permissions, domContract: Literal[1]}` — **mêmes types annotés** que `ExtensionCreate` (`Tag`, `ModuleUrl`,
    `Integrity`, `Origin`, `Isolation`, `ExtensionPermissions`), importés, jamais redéfinis.
    Seule exception : `integrity: Integrity | None`, **requis mais nullable** (clé absente refusée, `null`
    accepté, chaîne mal formée refusée). Le modèle en base est plus lâche que `ExtensionCreate`
    (`Extension.integrity: Mapped[str | None]`, `models.py:38`) et une valeur héritée peut être invalide
    (`is_valid_integrity()`, `schemas.py:41-51`, revue T14 m5). `null` signifie « ligne héritée sans SRI
    vérifiable », ce que le shell sert déjà aujourd'hui sans SRI (`moduleCache.ts:24`). Seul l'adaptateur
    v1 → v2 (§ 4) produit `null`. Une future route d'enregistrement v2 (ADR § 8, hors C0) devra l'exiger non nul.

## 3. Natifs : `builtin_widget_capabilities.json` + génération

- Fichier de données `core/app/configs/builtin_widget_capabilities.json` : une entrée par type natif
  (`label{fr,en}`, `capabilities` sans `props`, `rendering`, `a11y`, `defaultSize`). Ses **clés** deviennent la
  liste des types natifs : `BUILTIN_WIDGET_TYPES` est lu depuis ce fichier et `builtin_widget_types.json` est
  supprimé (ADR § 4). `builtinWidgetTypes.test.ts` est repointé sur les clés du nouveau fichier.
- Effets initiaux : `form` → `["writeFeatures"]` ; `analysis` → `["runJob"]` ; les 28 autres → `[]`.
  `button`/`hero` (liens) : `openUrl` **seulement si** leur `Component` ouvre une URL hors navigation interne —
  à trancher en lisant le code à B04, consigné dans le ledger.
- `native_manifests() -> dict[str, ComponentManifest]` (mémoïsé) : `props` = `WIDGET_PROPS[t].model_json_schema()`
  avec `additionalProperties: false` et `x-bindable` dérivé (§ 1.4) ; `runtime = builtin`.
- Garde de cohérence au chargement (test) : clés du JSON == clés de `WIDGET_PROPS`.

## 4. Extensions : `manifest_v1_to_v2(row) -> ComponentManifest`

Fonction pure, sans écriture en base. Pour une ligne `extensions` v1 :

- `label = {fr: row.label, en: row.label}` (v1 n'a qu'une langue ; consigné comme limite de v1) ;
- `props` = schéma de `extension_props_model(id, row.props)` (le même modèle qui valide déjà) ;
- `events`/`actions` = noms v1, `payload: None` ; `selection` à faux ; `effects: []` ;
  `data.sources = "one"` si une prop `dataSource` existe, sinon `"none"` ; `data.kinds = ["features"]` ;
- `a11y = {role: "region", labelProp: None, keyboard: False}` (déclaratif, « accessibilité non vérifiée » côté
  shell, ADR § 7) ;
- `runtime = webComponent` avec les champs v1 et `domContract = row.sdk_version` (toujours 1), **sauf deux
  champs normalisés** (frontière de sécurité, jumelle de `_extension_json()`, `extensions/routes.py:51`) :
  - `isolation = effective_isolation(row)` (`schemas.py:78`), **jamais** `row.isolation`. Sinon un manifeste
    publié par `GET /v1/schemas/widgets` (et lu par le runtime B06/B07) afficherait `trusted` pour une origine
    dont l'opérateur a retiré la confiance ;
  - `integrity = row.integrity if is_valid_integrity(row.integrity) else None` (§ 2, ligne héritée NULL ou mal
    formée).

**Ligne héritée invalide : règle.** L'adaptateur **ne lève jamais** pour une ligne activée, et la validation
des configs n'en dépend pas :

- les deux écarts connus (integrity, isolation) sont normalisés ci-dessus ;
- tout autre écart hérité qui ferait échouer `ComponentManifest` (ex. `tag` devenu invalide après un
  durcissement) : `manifest_v1_to_v2()` lève `ValidationError`. `widget_catalog()` (§ 5) l'attrape, journalise
  un avertissement (id + tenant, sans valeurs) et **omet l'extension de `manifests` seulement**. Son modèle de
  props reste au catalogue de validation.

Résultat : une config v1 qui utilise une extension héritée reste valide avec les mêmes messages (ADR 0042 § 2,
§ 5 ci-dessous). Ni 500, ni type « inconnu ».

Contrat v1 **inchangé** : `ExtensionCreate`, `DOM_CONTRACT_V1`, `protocol.ts`, `bridge.js` ne sont pas touchés ;
`domContract.test.tsx` doit rester vert et non modifié à chaque commit.

## 5. Validation unique et publication

- `widget_type_errors()` : construit un catalogue `{type: (props_model, manifest | None)}` (natifs + exemples en
  mode `mock` + extensions activées) et valide chaque nœud contre `props_model` (natif : `WIDGET_PROPS[t]` ;
  extension : `extension_props_model`). `manifest` vaut `None` seulement pour une extension héritée dont
  l'adaptation échoue (§ 4) : elle reste un type connu, validé de même. Un seul chemin de décision, **messages
  d'erreur identiques** à aujourd'hui (les tests existants de `widget_registry` servent de filet de
  non-régression). `manifests` publie les entrées dont `manifest` n'est pas `None`.
- `GET /v1/schemas/widgets` : ajoute `manifests: dict[str, ComponentManifest]` (ajout seulement, `widgets` reste),
  avec un `response_model` pour que `ComponentManifest` entre dans l'OpenAPI. `experimental()`
  (`app/api_contract.py:16`) marque **tout un routeur** : l'appliquer au routeur de `schemas_routes.py` ferait passer
  en `alpha` des opérations déjà gelées (`/schemas`, `/schemas/app-config`, la clé `widgets`). On marque donc le
  **champ** : `Field(json_schema_extra={"x-experimental": True, "x-stability-level": "alpha"})` sur `manifests`.
  Risque transmis à A : oasdiff ne lit `x-stability-level` qu'au niveau de l'opération ; une évolution future de
  `ComponentManifest` pourrait être signalée comme rupture (à accepter via `api-breaking-accepted.txt`, zone A, ou à
  résoudre par une opération dédiée). Même ajout dans la ressource MCP `schema://widgets`.

## 6. Shell : référence au manifeste et runtime des capacités (B06, B07)

- `WidgetDefinition` gagne `manifest?: ComponentManifest` (type tiré de `core-schema.d.ts` après régénération par A).
  Le shell charge le catalogue via `ItemClient` (règle 1), une fois, par React Query.
- Parité vitest (modèle `builtinWidgetTypes.test.ts`) : pour chaque natif, `events`/`actions` du registre React ==
  noms du manifeste lu dans `builtin_widget_capabilities.json`.
- Garde d'effets (heuristique, piège 11) : un test qui cherche `client.(create|update|delete|run|save|upload)\w*(`
  dans le **`Component`** de chaque widget (pas le `PropsPanel`, cf. § 1) et exige un effet déclaré.
- Runtime, **derrière `AppRenderer`** (règle 3) — `WidgetHost` lit le manifeste :
  - liaisons CEL : `exprBindings.ts` inchangé ; une prop `x-bindable: false` liée en `$expr` n'est pas évaluée
    (déjà refusée à l'écriture par le cœur) ;
  - événements/actions : `ActionBus` refuse un nom non déclaré (journal en dev) et valide le payload déclaré
    (sous-ensemble § 1.3) avant livraison ; payload invalide ignoré + journalisé en dev ;
  - sélection : `selection.emits/consumes` branchés sur `AnalyticsContext`, sans canal nouveau ;
  - extensions : manifeste adapté, capacités hors v1 (sélection, payload typé) **non servies**.
- Porte de chaque commit runtime : E2E complète verte, vitest + couverture au seuil, `domContract.test.tsx` intact.

## 7. Hors périmètre de cette spec

Renderer DOM, route `/internal/` de parité et E2E associées (couloir C) ; `compose_ui`/`EphemeralUi` (ADR 0043,
B08+) ; tout le § 8 de l'ADR 0042 ; suppression de `WidgetPropDescriptor`/`WcWidgetManifest.props` (suivi).

## 8. Signaux inter-couloirs

- **→ A** : après B05, régénérer `core/openapi.json` + `core-schema.d.ts` (nouveau `response_model` de
  `/v1/schemas/widgets`, composant `ComponentManifest`) ; arbitrer le marquage `x-experimental` de l'opération.
- **→ C** : après B04, le schéma `ComponentManifest` et les 30 manifestes sont committés (dépendance 1 de l'ADR) ;
  B06/B07 peuvent demander des clés i18n (messages de journal dev) et des ajouts à `e2e/mocks.ts`
  (mock de `/v1/schemas/widgets` avec `manifests`) — transmis, jamais édités par B.
