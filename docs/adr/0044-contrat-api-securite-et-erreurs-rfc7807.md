# ADR 0044 — Contrat d'API : sécurité par opération et erreurs RFC 7807 dans l'OpenAPI

- Statut : **acceptée** (2026-12-22, Tanguy).
- Source : issues #312 (sécurité optionnelle partout) et #310 (aucune erreur RFC 7807 documentée) ; ADR 0030
  (stabilité du contrat, porte `api-breaking`) ; ADR 0010 (client TS généré) ; vague W1 de
  `docs/revue/2026-12-22-brainstorm-reorg-depot.md`.
- Références : `Refs #312`, `Refs #310`.

## Contexte

Le contrat REST va être gelé à la 1.0 (ADR 0030). Il dit aujourd'hui deux choses fausses. D'abord, que
toute opération admet un appel anonyme. Ensuite, que les erreurs 422 ont la forme FastAPI par défaut, alors que
le cœur sert du `application/problem+json`. Les deux défauts rendent aussi la porte `api-breaking` aveugle : un
affaiblissement d'authentification ou un changement de forme d'erreur n'y apparaît pas. Le runtime est correct ;
seul le document ment. Il faut le corriger avant le tag 1.0, faute de quoi il faudrait une version majeure.

## Constat vérifié dans le code (`dev`, 2026-12-22)

Comptages mécaniques sur `core/openapi.json` et sur l'application montée par `scripts/export_openapi.py`
(`contract_env`, tous les interrupteurs allumés) :

- **294 opérations.** `install_openapi` pose `security = [{"bearerAuth": []}, {}]` **globalement**
  (`core/app/bootstrap/openapi.py:65`). Aucune opération ne le surcharge (0 `security` par opération). Le seul
  schéma déclaré est `bearerAuth` (l. 60-64).
- **Classement réel** des dépendances (graphe aplati par `fastapi.dependencies.utils.get_flat_dependant`) :
  218 opérations dépendent de `get_current_user`, qui lève 401 sans `Bearer`
  (`core/app/auth/dependency.py:237-259`). 43 dépendent de `get_current_user_optional` (l. 343). 33 n'ont aucune
  des deux : `/health`, découverte OGC, STAC, Records, catalogue public, soumission publique… et quatre routes à
  mécanisme propre : `GET /v1/admin-tools/verify` (cookie `gs_admin_session`, `core/app/admin_tools/routes.py:91`),
  `GET /v1/share-links/{token}`, `POST /v1/pipelines/{item_id}/trigger` (jeton de webhook dans `Authorization`,
  `core/app/pipelines/routes.py:539-543`) et `/v1/public/submit/{token}*`.
- **262 opérations** exposent un paramètre d'en-tête `authorization` facultatif. Il vient de
  `Header(default="")` dans `forbid_api_key`, `get_current_user` et `get_current_user_optional`
  (`dependency.py:229,239,345`). `X-Share-Link-Token` est un paramètre libre (`core/app/configs/guest_access.py:147`).
- **Le privilège n'est pas une dépendance.** `require_privilege(session, user, privilege)`
  (`core/app/roles/guards.py:26`) est appelé dans le corps des fonctions : environ 90 appels, 0 sous `Depends`.
  72 sont dans des `routes.py` ; 14 sont dans des services ou des outils MCP partagés (`items/service.py`,
  `configs/service.py`, `pipelines/*`, `mcp/tools/*`, …). Certains sont dynamiques ou conditionnels, par exemple
  `privilege_for_kind(config.kind)` (`core/app/configs/service.py:115`). S'y ajoutent 7 appels à
  `require_any_privilege`. « Route d'admin » n'est donc pas dérivable aujourd'hui.
- **Couches.** Dans le contrat `layers` d'`import-linter` (`core/pyproject.toml:245`), `app.roles` est **au-dessus**
  d'`app.auth` (commentaire l. 419-429). Une dépendance placée dans `app/roles/guards.py` peut donc importer
  `get_current_user`. Les modules de routes qui appellent déjà `require_privilege` importent déjà `app.roles.guards`,
  directement ou par une exemption listée (l. 436-446) : la migration ne crée aucune arête nouvelle.
- **Erreurs.** `problem()` est l'unique constructeur RFC 7807 (`core/app/errors.py:82-105` : `type`, `title`,
  `status`, `detail`, `code` + extensions). Le 422 de validation sert `detail` en **chaîne** et `errors[]
  {field, code, message}` (`core/app/bootstrap/errors.py:40-72`) ; le quota ajoute `quota`, `current` et `limit`
  (l. 115-126). Réponses documentées : 200 (215), 201 (30), 202 (15), 204 (34), 307 (1), 400 (3), 422 (277).
  Aucun 401, 403, 404, 409 ni 429, alors que le code lève `ApiError(401` 12 fois, `(403` 24, `(404` 159, `(409` 24
  et `(413` 9. Les 280 réponses 422/400 référencent `HTTPValidationError` en `application/json`, une forme jamais
  servie. Les 3 réponses 400 sont des 422 renommées pour l'OGC (`openapi.py:70-78`). Aucun composant
  `ProblemDetails` n'existe ; `ErrorCode` est publié en enum (`core/app/api_contract.py:31-41`).
- **Tests.** `test_openapi_contract` vérifie seulement `{"bearerAuth": []} in schema["security"]`
  (`core/tests/test_openapi_contract.py:23`). `test_p21_api_contracts.py:46-48` vérifie le type de média
  `problem+json` du runtime.
- **Porte.** `scripts/check_api_breaking.sh` lance `oasdiff breaking --fail-on ERR` contre le dernier tag
  (`v0.6.0`), en ignorant `core/api-breaking-accepted.txt` (22 lignes, vidé à chaque tag). Les opérations
  `x-stability-level: alpha` (35) sont hors gel.
- **Shell.** `ApiError` (`shell/src/api/ApiError.ts:10-47`) et `apiErrorMessage` (`apiErrorMessage.ts:10-27`) sont
  écrits à la main et lisent `detail`, `errors[]`, `code`, `type` et `Retry-After`. Aucun code hors de `generated/`
  ne référence `HTTPValidationError` ni le paramètre `authorization` généré.

**Mesure oasdiff 1.42.0** (binaire et empreinte épinglés de la CI), sur des variantes simulées du document
courant :

| Changement | Constats oasdiff | Niveau |
|---|---|---|
| `security` par opération selon le classement ci-dessus | 192 `api-security-anonymous-access-removed` | **ERR** |
| Retrait du paramètre d'en-tête `authorization` | 229 `request-parameter-removed` | WARN (ne bloque pas) |
| 422/400 → `ProblemDetails` en `problem+json` | 245 `response-property-type-changed` (`detail` : tableau → chaîne) | **ERR** |
| Ajout de 401/403/404/409/429 ou d'une réponse `default` | 0 | — |

Conclusion : la règle « ajouts seulement » ne permet pas de corriger #312 et #310. Les deux corrections sont des
**ruptures documentaires** (aucun changement de comportement), à accepter explicitement avant le gel.

## Décision

### 1. Sécurité par opération, dérivée du code

- Dans `install_openapi`, après `get_openapi`, une passe parcourt les routes montées
  (`fastapi.routing.iter_route_contexts` puis `get_flat_dependant`) et pose `security` sur chaque opération à
  partir d'une table **dépendance → exigence** tenue à un seul endroit :
  `get_current_user` → `[{bearerAuth: []}]` ; `get_current_user_optional` → `[{bearerAuth: []}, {}]` ;
  `get_share_link_actor` → ajoute `shareLinkToken` (en-tête `X-Share-Link-Token`) ; cookie d'admin →
  `adminSession` (`apiKey` en cookie) ; déclencheur de pipeline → `pipelineTriggerToken` (`http bearer`) ;
  aucune → `[]`.
- Le `security` global est retiré. Les en-têtes `authorization` des trois dépendances passent en
  `Header(default="", include_in_schema=False)` : le comportement à l'exécution est inchangé.
- Le privilège **n'entre pas** dans `security` : c'est une extension d'opération, pas un schéma (§ 3 bis).
- Garde : un test compare l'ensemble des opérations qui admettent l'anonyme à un fichier
  `core/tests/fixtures/anonymous_operations.txt`. Tout affaiblissement casse la CI et apparaît dans le diff oasdiff.

### 2. Erreurs RFC 7807

- Composant `ProblemDetails` : `type`, `title`, `status`, `detail` (chaîne), `code` (`$ref ErrorCode`), `errors[]`
  facultatif (`{field, code, message}`), `additionalProperties: true` (`quota`, `requestId`, …).
- Toutes les réponses 422 et les 3 réponses 400 OGC sont remplacées par `ProblemDetails` en
  `application/problem+json`. `HTTPValidationError` et `ValidationError` disparaissent des composants.
- Statuts documentés : **globalement**, une réponse `default` `ProblemDetails` (« toute autre erreur ») sur chaque
  opération. **Par opération, dérivés** : 401 si `security` exige ou admet un jeton, 403 si l'opération est
  authentifiée. **Par déclaration** (`responses=` sur la route, au fil de l'eau) : 404, 409, 412, 413 et 429, là où un
  test prouve le statut. Une réponse `default` dit vrai sans prétendre à l'exhaustivité.

### 3. Compatibilité avec la porte `api-breaking` : procédure de génération

Les constats ERR de § 1 et § 2 sont ajoutés à `core/api-breaking-accepted.txt`, avec une entrée
« Breaking (documentaire, #310/#312) » au CHANGELOG. Après la 1.0, seules les additions restent permises
(ADR 0030). Les statuts ajoutés au fil de l'eau sont non cassants (mesuré : 0 constat). Procédure mécanique, à
rejouer dans chacun des commits 1 et 2 (§ 5), après régénération de `core/openapi.json` :

```bash
git show "$(git describe --tags --abbrev=0 --match 'v*')":core/openapi.json > /tmp/base.json
oasdiff breaking /tmp/base.json core/openapi.json --fail-on ERR \
  --err-ignore core/api-breaking-accepted.txt --format json > /tmp/new.json || true
python3 - <<'PY' >> core/api-breaking-accepted.txt
import json
for x in json.load(open("/tmp/new.json")):
    if x["level"] == 3:  # ERR ; 2 = WARN, non bloquant
        print(f"{x['operation']} {x['path']} {x['text']}")
PY
scripts/check_api_breaking.sh   # doit sortir 0
```

Précéder le bloc ajouté d'une ligne de commentaire `# ADR 0044 (#312) …` ou `(#310)`. Vérifié le 2026-12-22 sur la
simulation complète (sécurité, retrait d'`authorization`, 422, statuts) : **437 lignes** générées, puis porte à 0
avec le fichier enrichi. Le format `OPÉRATION /chemin texte` est celui des 22 lignes existantes.

### 3 bis. Privilège déclaratif : `RequirePrivilege` et `x-required-privilege`

- Dépendance `RequirePrivilege("data.manage")` dans `core/app/roles/guards.py`. Elle **applique** le contrôle (même
  `has_privilege`, même 403 `PRIVILEGE_REQUIRED`) et **expose** le privilège (attribut lu à l'export).
  `RequireAnyPrivilege(...)` fait de même pour `require_any_privilege`. Elle dépend de `get_current_user` : toute
  opération qui la porte est authentifiée.
- L'export (même passe qu'au § 1, sur le graphe de dépendances aplati) pose `x-required-privilege: "<privilège>"`
  (ou `{"anyOf": [...]}`) sur l'opération. Il n'y a **aucune table écrite à la main**. Rien n'entre dans `security`.
- Le 403 `ProblemDetails` est documenté **globalement**, sur toute opération authentifiée (§ 2).
- **Hors dérivation, assumé** : un contrôle dynamique (`privilege_for_kind`), conditionnel (selon le corps de la
  requête) ou situé dans un service partagé avec le MCP reste impératif. L'opération porte alors
  `x-required-privilege: "dynamic"`, dérivé d'une dépendance marqueur `PrivilegeCheckedInHandler()` posée par le
  codemod. Le service garde son contrôle, car le MCP l'appelle aussi.
- **Migration mécanique** : un codemod (`core/scripts/codemod_require_privilege.py`, à base d'AST) réécrit un
  appel inconditionnel `require_privilege(session, user, X)` en tête de handler sous la forme
  `dependencies=[Depends(RequirePrivilege(X))]` sur la route. Il traite **un module par lot** et produit un diff
  relisible. Les cas non mécaniques sont listés et traités à la main ou marqués `dynamic`.
- **Preuve de parité** : avant toute migration, un script AST fige `core/tests/fixtures/route_privileges.txt`
  (`MÉTHODE /chemin privilège`, extrait des handlers actuels). Un test compare cette fixture au
  `x-required-privilege` dérivé : il doit y avoir égalité pour toute route migrée. Pendant la migration, le contrôle
  impératif **reste** dans le handler (double contrôle, sans effet de bord). Il n'est retiré, module par module,
  qu'une fois la parité verte pour ce module. Un test de falsification par module retire le privilège à
  l'utilisateur de test et attend le 403.

### 4. Types TS générés et parseur d'erreurs du shell

- `core-schema.d.ts` perd le paramètre `authorization` de 262 opérations, gagne `ProblemDetails` et perd
  `HTTPValidationError`.
- **Un seul parseur RFC 7807 typé** dans `shell/src/api/` : `parseProblem(response)` construit l'`ApiError` à partir
  de `components["schemas"]["ProblemDetails"]` (type généré). `apiErrorMessage.ts` en devient le seul formateur.
  Tout chemin d'affichage d'erreur le consomme : 15 appels d'`apiErrorMessage` et 5 lectures directes de `.detail`
  dans des `.tsx`, recensés par grep, à revérifier au moment de la migration (piège 11).
- **Rétrocompatibilité pendant la migration** : le parseur accepte aussi les formes actuelles (`detail` chaîne sans
  `code`, corps non JSON, `Retry-After`, `type: "quota-exceeded"`), et ses tests figent ces cas avant le
  changement.

### 5. Ordre des commits (chaque commit vert)

1. **Sécurité** : la passe, `include_in_schema=False`, le test et la fixture d'anonymat, la mise à jour de
   `test_openapi_contract.py:23`, puis régénération de `openapi.json` et des types, lignes acceptées et CHANGELOG.
   C'est un seul commit, car `api-types-drift` et `api-breaking` jugent chaque commit.
2. **Erreurs** : `ProblemDetails`, remplacement des 422/400, `default`, 401/403 dérivés, test « aucun
   `HTTPValidationError` et toute réponse 4xx en `problem+json` », régénération, lignes acceptées, CHANGELOG.
3. **Privilège déclaratif** (après 1 et 2) : fixture de parité et test, puis `RequirePrivilege` et le marqueur,
   puis la passe `x-required-privilege` (régénération du contrat : ajouts seulement), puis un commit de codemod par
   module avec le double contrôle, puis un commit de retrait des contrôles impératifs par module dont la parité est
   verte.
4. **Parseur d'erreurs du shell** : `parseProblem` typé et ses tests de rétrocompatibilité, puis le branchement
   des points d'affichage par lots.
5. **Documentation générée** (en dernier) : référence d'API (`gen_reference_docs.py`) et guide d'intégration
   régénérés une fois le privilège et les erreurs dans le contrat.
6. **Statuts précis** (au fil de l'eau) : `responses=` sur les routeurs à fort enjeu (`If-Match` → 412/428,
   quotas → 429, téléversements → 413). Purement additif.

## Conséquences

- Le document dit qui peut appeler quoi, et la forme réelle des erreurs. Oasdiff verra désormais un affaiblissement
  d'authentification ou un changement de forme d'erreur.
- Environ 437 lignes acceptées d'un coup, avant le tag 1.0 : c'est le dernier moment où une rupture documentaire
  est permise sans majeure.
- Les nombres de constats sont mesurés sur une **simulation** du document. Le diff réel sera rejoué par
  `scripts/check_api_breaking.sh` dans chaque commit.
- Aucun changement de comportement à l'exécution : les 401/403/422 et leurs corps restent identiques
  (`test_p21_api_contracts.py` reste le filet).

## Décisions du 2026-12-22 (Tanguy)

- **Ruptures documentaires acceptées avant le tag 1.0** : environ 437 lignes générées dans
  `core/api-breaking-accepted.txt` par la procédure du § 3, et une entrée CHANGELOG.
- **`security` dérivé** par une passe sur le graphe de dépendances aplati, avec une table dépendance → exigence
  (§ 1). `HTTPBearer` aurait changé le parsing de l'en-tête sur 261 routes.
- **Privilège déclaratif** : `RequirePrivilege`, `x-required-privilege` dérivé, migration par codemod avec preuve de
  parité, 403 global, hors de `security` (§ 3 bis, phase 3).
- **Statuts** : `default` global, 401/403 dérivés, le reste déclaré par route quand un test le prouve (§ 2).
- **Shell** : un parseur RFC 7807 typé unique, rétrocompatible pendant la migration (§ 4, phase 4).
- **Schémas secondaires** : `shareLinkToken`, `adminSession` et `pipelineTriggerToken` déclarés (§ 1).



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
