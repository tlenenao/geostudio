# Plan C0 — Manifeste de composant v2 (couloir B, tâches B02 à B07)

> Exécution : subagent-driven-development, une revue par tâche + revue finale de branche (B16).
> Spec : `docs/superpowers/specs/2026-12-22-c0-manifeste-composant-v2-design.md`. Autorité : ADR 0042 (acceptée).
> Ledger : `.superpowers/sdd/night-B-progress.md` (dépôt principal), une ligne par tâche.

**But.** Une seule description machine de chaque widget (`ComponentManifest`), validée par le cœur, produite pour
les 30 natifs depuis `WIDGET_PROPS` + un fichier de capacités, adaptée depuis v1 pour les extensions, puis lue par
le runtime du shell derrière `AppRenderer`. Aucun widget réécrit ; contrat DOM v1 intact.

**Règles transverses (chaque tâche).**

- Zones de B seulement : `core/app/extensions/`, `core/app/configs/` (registre, props, `builtin_widget_*.json`),
  `core/app/schemas_routes.py`, `core/app/mcp/tools/`, `shell/src/builder/**`, `shell/src/api/` hors `generated/`,
  et leurs tests. **Jamais** : `core/openapi.json`, `core-schema.d.ts` (A), `shell/src/i18n/**`, `shell/e2e/**`,
  `docs/revue/inventaire-fonctionnalites.jsonl` (C), `app/api_contract.py` (A).
- Interdit absolu : modifier `DOM_CONTRACT_V1`, `shell/src/builder/sandbox/protocol.ts`, `public/sandbox/bridge.js`,
  `domContract.test.tsx`, `ExtensionCreate`/`ExtensionPatch`.
- TDD : test rouge d'abord, puis vert ; **falsification** une fois par tâche (casser délibérément la propriété
  visée, constater l'échec, rétablir) consignée dans le ledger.
- Portes cœur : `uv run ruff check . && uv run ruff format --check .`, `uv run lint-imports`, tests ciblés ;
  pytest complet sous `flock /tmp/gs-heavy.lock` avec `CORE_TEST_DATABASE_URL` vers `gs-night-B-pg` (port 5442).
- Portes shell : `npm run lint`, `npm run format:check`, `npx tsc --noEmit`, vitest ciblé ; vitest complet sous
  verrou.
- Un commit conventional par tâche, pied `Task: Bnn` + trailer Co-Authored-By.

---

## B02 — Modèle `ComponentManifest` + JSON Schema

**Fichiers** : créer `core/app/extensions/manifest.py`, `core/tests/test_component_manifest.py`.

1. Tests rouges (`test_component_manifest.py`) :
   - un manifeste complet (exemple JSON de l'ADR § 1, `runtime: builtin`) valide ;
   - refus : `manifestVersion: 1` ; `label` sans `en` ; `label.fr == ""` ; `a11y.role` absent ; `props` sans
     `additionalProperties: false` ; `props.type != "object"` ; effet inconnu (`"deleteAll"`) ; effet dupliqué ;
     deux événements de même nom ; champ inconnu (`extra="forbid"`) ; `version` non semver ;
   - `runtime: webComponent` : refus si `domContract: 2`, si la clé `integrity` est absente, si `integrity` est
     une chaîne mal formée (`"sha384-xx"`), si `moduleUrl` n'est pas en HTTPS. Ces refus prouvent que les types
     annotés d'`ExtensionCreate` (`Tag`, `ModuleUrl`, `Integrity`, `Origin`, `Isolation`) sont réutilisés.
     **Accepté** : `integrity: null` (requis mais nullable, spec § 2, ligne héritée) ;
   - payload : accepte `{type: object, properties: {id: {type: string}}, required: [id], additionalProperties: false}` ;
     refuse une propriété `object`/`array`, un `$ref`, l'absence de `additionalProperties: false` (sous-ensemble,
     spec § 1.3) ;
   - `ComponentManifest.model_json_schema()` est produit sans erreur et a `"$defs"` pour `LocalizedLabel`.
2. Implémenter les modèles (spec § 2) ; `PayloadSchema` = `dict` + `AfterValidator` du sous-ensemble.
3. `uv run lint-imports` : `manifest.py` n'importe que `pydantic`, `typing`, `app.extensions.schemas`.
4. Falsification : retirer la contrainte `additionalProperties` de `props` → le test dédié échoue.
5. Aucune route ne change : pas de signal A.

## B03 — Adaptateur v1 → v2 (extensions)

**Fichiers** : créer `core/app/configs/component_manifests.py` (partagé avec B04), `core/tests/test_manifest_v1_to_v2.py`.
Emplacement imposé par les couches (spec § 1.1) : `app.configs` → `app.extensions` permis, l'inverse interdit.

1. Tests rouges :
   - une ligne v1 minimale (`Extension` en mémoire, non persistée) → manifeste v2 valide ; `label.fr == label.en ==`
     libellé v1 ; `effects == []` ; `selection` à faux ; événements/actions v1 avec `payload is None` ;
     `runtime.kind == "webComponent"`, `domContract == 1`, `tag/moduleUrl/connectHosts/imgHosts/permissions`
     recopiés ; `a11y.role == "region"` ;
   - **lignes héritées (spec § 4)** :
     - `integrity=None` → manifeste valide, `runtime.integrity is None`, aucune exception ;
     - `integrity="sha384-AAAA"` (mal formée, `is_valid_integrity` faux) → même résultat ;
     - `integrity` valide → recopiée telle quelle ;
   - **isolation effective** : `isolation="trusted"` avec une origine absente de
     `CORE_EXTENSIONS_TRUSTED_ORIGINS` → `runtime.isolation == "sandbox"`. Origine présente → `"trusted"`.
     Reprendre le patron de `tests/test_extensions_isolation.py` : `monkeypatch.setenv("CORE_EXTENSIONS_TRUSTED_ORIGINS",
     …)` + `reset_settings()` (helper `_operator_trusts`) ;
   - autre champ hérité invalide (ex. `tag="Pas-Valide"`) → `ValidationError` levée par l'adaptateur. La
     tolérance relève de `widget_catalog()` (B05) ;
   - `props` du manifeste == `extension_props_model(id, row.props).model_json_schema()` (+ `additionalProperties:
     false`) : même modèle que la validation ;
   - `data.sources == "one"` ssi une prop v1 `dataSource` existe ;
   - fonction pure : appelée deux fois, aucune session requise, ligne non mutée.
2. Implémenter `manifest_v1_to_v2(ext: Extension) -> ComponentManifest`. Lire les noms d'attributs réels de
   `app/extensions/models.py` (ne pas se fier aux noms de l'API, piège 3). Réutiliser `effective_isolation()` et
   `is_valid_integrity()` d'`app.extensions.schemas`, sans les redéfinir.
3. Shell : aucun test nouveau, `domContract.test.tsx` est déjà le filet du contrat v1. Exécuter
   `npx vitest run src/builder/wc/domContract.test.tsx` et le consigner vert.
4. Falsifications :
   - faire produire `domContract: 2` → la validation du manifeste échoue (test rouge) ;
   - remplacer `effective_isolation(row)` par `row.isolation` → le test d'isolation effective échoue ;
   - recopier `row.integrity` brut → le test sur l'integrity mal formée échoue.

## B04 — 30 manifestes natifs + fichier de capacités

**Fichiers** : créer `core/app/configs/builtin_widget_capabilities.json` ; compléter `component_manifests.py` ;
modifier `widget_registry.py` (source de `BUILTIN_WIDGET_TYPES`) ; supprimer `builtin_widget_types.json` ;
repointer `shell/src/builder/widgets/builtinWidgetTypes.test.ts` ; créer `core/tests/test_native_manifests.py`,
`shell/src/builder/widgets/nativeManifestParity.test.ts`.

1. Remplir le JSON à partir du code réel, widget par widget (pas de mémoire, piège 12) :
   - `events`/`actions` : recopiés des `WidgetDefinition` (`grep -n "events:\|actions:" shell/src/builder/widgets`),
     `payload: null` partout en C0 ;
   - `effects` : `form` → `writeFeatures` ; `analysis` → `runJob` ; `button`/`hero` → `openUrl` **seulement si** leur
     `Component` ouvre une URL externe (lire le code, consigner la décision dans le ledger) ; autres → `[]` ;
   - `label` : `fr`/`en` = valeurs des clés `widget<Type>.paletteLabel` des catalogues fr et en (lecture) ;
   - `a11y.role` : rôle ARIA réel du conteneur rendu (`region` par défaut, `table` pour `table`, `list` pour `list`,
     `form` pour `form`, `button` pour `button`…) — vérifié dans le JSX ;
   - `data` : `sources` d'après la présence de `dataSourceId`/`dataSources` dans `WIDGET_PROPS[t]` ;
   - `defaultSize` : recopié du registre React.
2. Tests rouges cœur (`test_native_manifests.py`) :
   - `set(capabilities) == set(WIDGET_PROPS)` et `len == 30` ;
   - chaque `native_manifests()[t]` valide `ComponentManifest`, `runtime.kind == "builtin"`,
     `version ==` version de `pyproject.toml` ;
   - `props` == `WIDGET_PROPS[t].model_json_schema()` à `additionalProperties`/`x-bindable` près ;
   - `map.props.properties.mapItemId["x-bindable"] is False` ; une prop `BStr` n'a pas `x-bindable` (défaut vrai) ;
   - `effects` non vides **exactement** pour l'ensemble consigné (`{"form", "analysis"}` ∪ décision `openUrl`) ;
   - `BUILTIN_WIDGET_TYPES == frozenset(capabilities)` ; `test_widget_registry.py` reste vert sans modification.
3. Tests rouges shell :
   - `builtinWidgetTypes.test.ts` lit les **clés** de `builtin_widget_capabilities.json` ;
   - `nativeManifestParity.test.ts` : pour chaque natif enregistré, `events`/`actions` du registre (triés, `[]` si
     absent) == noms déclarés dans le JSON ; `label.fr`/`label.en` == `paletteLabel` des catalogues fr/en (import
     des catalogues, aucune édition) ; `defaultSize` égal.
4. Implémenter `native_manifests()` (`functools.cache`) ; dériver `x-bindable: false` pour toute propriété de
   premier niveau dont le schéma n'admet pas la référence `ExprBinding` (spec § 1.4).
5. `grep -rn builtin_widget_types` dans tout le dépôt (hors `node_modules`) doit être vide après suppression.
6. Falsification : ajouter `"selected"` aux `events` de `chart` dans le JSON → `nativeManifestParity` échoue.
7. **Signal C** (ledger) : schéma + 30 manifestes committés, dépendance 1 de l'ADR levée (renderer DOM).

## B05 — Validation unique (v1 et v2) + publication

**Fichiers** : `core/app/configs/widget_registry.py`, `core/app/schemas_routes.py`,
`core/app/mcp/tools/__init__.py`, tests `test_widget_registry.py`, `test_extension_widget_props.py`, nouveau
`core/tests/test_widget_manifests_route.py`.

1. Tests rouges :
   - `widget_catalog(session, tenant_id)` renvoie natifs + extensions activées adaptées (+ exemples en `mock`) ;
     une extension désactivée en est absente ;
   - **extension activée héritée, `integrity` NULL en base** (insérer la ligne directement, sans passer par
     `ExtensionCreate`) : `widget_type_errors()` sur une config qui l'utilise avec des props valides → `[]`
     (ni exception, ni type inconnu). Avec des props invalides → le même message qu'avant B05. `GET
     /v1/schemas/widgets` la publie avec `runtime.integrity: null` ;
   - extension activée dont l'adaptation lève (ex. `tag` invalide en base) : absente de `manifests`, la config qui
     l'utilise reste validée par `extension_props_model` (pas de 500, pas de type inconnu) ;
   - extension `isolation="trusted"` en base, origine retirée de l'allowlist → `manifests[id].runtime.isolation ==
     "sandbox"`. Même valeur que `GET /v1/extensions` ;
   - `widget_type_errors()` : **mêmes messages** qu'avant pour type inconnu, props d'extension invalides, props
     natives (les tests existants ne changent pas) ;
   - `GET /v1/schemas/widgets` anonyme : `manifests` a 30 entrées, `widgets` inchangé (égalité stricte avec la
     sortie actuelle de `widget_json_schemas()`) ; authentifié : + l'extension activée du tenant, pas celle d'un
     autre tenant ;
   - le schéma OpenAPI de l'app (`app.openapi()`) contient `ComponentManifest` et la propriété `manifests` porte
     `x-experimental: true` ;
   - ressource MCP `schema://widgets` : contient `manifests` (natifs).
2. Implémenter : `widget_catalog()` dans `widget_registry.py`, qui renvoie `{type: (props_model, manifest | None)}`.
   La `ValidationError` d'adaptation est attrapée, journalisée sans valeurs, et donne `manifest=None` (spec § 4-5).
   `widget_type_errors()` boucle sur le catalogue (un chemin) ; `response_model=WidgetSchemasRead` (`widgets: dict[str, dict]`, `manifests: dict[str,
   ComponentManifest]` avec `json_schema_extra` alpha, spec § 5).
3. Portes : ruff, `lint-imports`, pytest ciblé + pytest complet sous verrou (Postgres de couloir).
4. Falsifications :
   - faire ignorer à `widget_catalog()` le filtre `tenant_id` → le test inter-tenant échoue ;
   - retirer le `try/except ValidationError` de `widget_catalog()` → le test de la ligne à `tag` invalide échoue.
5. **Signal A** (ledger + concerns) : régénérer `core/openapi.json` et `core-schema.d.ts` ; décider du marquage
   d'opération (risque oasdiff, spec § 5). B06 attend le type TS régénéré.

## B06 — Runtime : référence au manifeste + liaisons CEL

**Pré-requis** : `ComponentManifest` présent dans `shell/src/api/generated/core-schema.d.ts` (régénéré par A).
Sinon : statut WAITING.

**Fichiers** : `shell/src/api/itemClient.ts` (+ implémentation core et mock), `shell/src/builder/registry.ts`,
`shell/src/builder/WidgetHost.tsx`, tests vitest associés.

1. Tests rouges :
   - `ItemClient.getWidgetManifests()` appelle `GET /v1/schemas/widgets` et renvoie `manifests` (client core) ;
     le client mock renvoie les manifestes natifs lus du JSON de capacités ;
   - `WidgetHost` : une prop `x-bindable: false` portant `{"$expr": …}` n'est **pas** évaluée (valeur brute
     transmise, sans exception) ; une prop liable reste évaluée par `exprBindings.ts` (non-régression) ;
   - garde d'effets (heuristique, spec § 6) : pour chaque fichier de widget, les appels
     `client.(create|update|delete|run|save|upload)\w*(` situés dans le `Component` (hors `PropsPanel`) exigent un
     effet déclaré ; `mapWidget.tsx` passe (écritures en `PropsPanel` seulement).
2. Implémenter : méthode `ItemClient` (règle 1), hook React Query `useWidgetManifests()`, champ
   `WidgetDefinition.manifest?` renseigné à la lecture (pas à l'enregistrement : le registre reste synchrone).
3. Porte runtime (ADR § 5) : E2E complète verte (`flock /tmp/gs-heavy.lock npm run e2e`), vitest + couverture au
   seuil, `domContract.test.tsx` vert et inchangé (`git diff --stat` vide sur les 4 fichiers gelés).
   Si une E2E exige un mock de `/v1/schemas/widgets` : **demander à C** (zone `e2e/mocks.ts`), statut WAITING.
4. Falsification : forcer l'évaluation des props `x-bindable: false` → le test dédié échoue.

## B07 — Runtime : sélection, événements, actions (un seul moteur)

**Fichiers** : `shell/src/builder/ActionBus.ts`, `ActionBusContext.tsx`, `AppRenderer.tsx`, `WidgetHost.tsx`,
nouveau `shell/src/builder/payloadSchema.ts` (+ tests).

1. Tests rouges :
   - `validatePayload(schema, payload)` : sous-ensemble § 1.3 (types scalaires, `required`, propriété en trop
     refusée) ; `schema` nul → tout payload accepté (v1 / natifs C0) ;
   - `ActionBus.emit` d'un événement non déclaré par le manifeste de l'émetteur : non livré, `console.warn` en dev
     seulement ; déclaré : livré comme aujourd'hui (tests `ActionBus*.test.ts*` existants inchangés) ;
   - `register` d'une action non déclarée : refusée de même ;
   - payload déclaré invalide : ignoré + journalisé en dev ; valide : livré ;
   - un widget sans manifeste (exemples SDK en mode mock) : comportement actuel conservé (pas de filtrage) ;
   - sélection : `selection.emits` → l'événement de sélection alimente le filtrage croisé existant
     (`AnalyticsContext`) ; `consumes: false` → le widget ne reçoit pas le filtre. Lire d'abord le chemin réel du
     filtrage croisé (piège 11) et y brancher la lecture du manifeste, sans canal nouveau ;
   - extension (manifeste adapté) : sélection et payload typé non servis.
2. Implémenter derrière `AppRenderer` (règle 3) ; aucun second moteur, aucune modification de `protocol.ts`.
3. Porte runtime identique à B06 (E2E complète, couverture, DOM v1 intact).
4. Falsification : livrer un payload invalide sans validation → le test dédié échoue.
5. Les journaux dev (`console.warn`) ne sont pas de l'UI et restent en anglais, sans clé i18n. Toute chaîne
   visible par l'utilisateur est transmise à C via le ledger ; aucune édition de `shell/src/i18n/**` par B.

---

## Dépendances et ordre

```
B02 ─► B03 ─► B04 ─► B05 ─► (A : régénération OpenAPI/TS) ─► B06 ─► B07
                      └─► signal C (renderer DOM)
```

B06/B07 retournent WAITING tant que `core-schema.d.ts` ne contient pas `ComponentManifest`.

## Critères de clôture C0 (portion B, vérifiés en B16)

- 30 manifestes natifs publiés (`GET /v1/schemas/widgets`, `schema://widgets`), champ `manifests` marqué alpha.
- `widget_type_errors()` : un seul chemin, messages inchangés, tests existants verts sans modification.
- `builtin_widget_types.json` supprimé, aucune référence restante.
- `domContract.test.tsx`, `DOM_CONTRACT_V1`, `protocol.ts`, `bridge.js` : diff nul sur toute la branche.
- E2E complète, vitest + couverture, pytest + couverture verts ; ruff, mypy (liste CI), `lint-imports` verts.
- Signaux A (OpenAPI/TS) et C (renderer, i18n, mocks E2E) consignés et soldés.
