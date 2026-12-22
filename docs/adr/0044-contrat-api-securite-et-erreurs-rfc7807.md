# ADR 0044 — Contrat d'API : sécurité par opération et erreurs RFC 7807 dans l'OpenAPI

- Statut : **proposée** (2026-12-22).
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
  (`core/app/roles/guards.py:26`) est appelé dans le corps des handlers (92 appels, 0 sous `Depends`). « Route
  d'admin » n'est donc pas dérivable du graphe de dépendances.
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

## Décision proposée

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
- Le privilège (admin ou autre) **n'est pas exprimé** par `security` : OpenAPI n'a pas de rôles, et
  `require_privilege` n'est pas une dépendance. Le 403 est documenté (§ 2). Voir QCM 3.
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

### 3. Compatibilité avec la porte `api-breaking`

Les constats ERR de § 1 et § 2 sont ajoutés à `core/api-breaking-accepted.txt`, **générés** à partir de la sortie
oasdiff, avec une entrée « Breaking (documentaire, #310/#312) » au CHANGELOG. Après la 1.0, seules les additions
restent permises (ADR 0030). Les statuts ajoutés au fil de l'eau sont non cassants (mesuré : 0 constat).

### 4. Types TS générés

`core-schema.d.ts` perd le paramètre `authorization` de 262 opérations, gagne `ProblemDetails` et perd
`HTTPValidationError`. Aucun consommateur du shell n'est touché (constat ci-dessus). `ApiError` n'est **pas**
réécrit sur les types générés en W1 : c'est un suivi possible, voir QCM 5.

### 5. Ordre des commits (chaque commit vert)

1. **Sécurité** : la passe, `include_in_schema=False`, le test et la fixture d'anonymat, la mise à jour de
   `test_openapi_contract.py:23`, puis régénération de `openapi.json` et des types, lignes acceptées et CHANGELOG.
   C'est un seul commit, car `api-types-drift` et `api-breaking` jugent chaque commit.
2. **Erreurs** : `ProblemDetails`, remplacement des 422/400, `default`, 401/403 dérivés, test « aucun
   `HTTPValidationError` et toute réponse 4xx en `problem+json` », régénération, lignes acceptées, CHANGELOG.
3. **Statuts précis** (facultatif, au fil de l'eau) : `responses=` sur les routeurs à fort enjeu (`If-Match` →
   412/428, quotas → 429, téléversements → 413). Purement additif.

## Conséquences

- Le document dit qui peut appeler quoi, et la forme réelle des erreurs. Oasdiff verra désormais un affaiblissement
  d'authentification ou un changement de forme d'erreur.
- Environ 437 lignes acceptées d'un coup, avant le tag 1.0 : c'est le dernier moment où une rupture documentaire
  est permise sans majeure.
- Les nombres de constats sont mesurés sur une **simulation** du document. Le diff réel sera rejoué par
  `scripts/check_api_breaking.sh` dans chaque commit.
- Aucun changement de comportement à l'exécution : les 401/403/422 et leurs corps restent identiques
  (`test_p21_api_contracts.py` reste le filet).

## Questions à trancher (QCM)

1. **Dériver `security`.** (a) ★ Passe de post-traitement sur le graphe de dépendances aplati, avec une table
   dépendance → exigence. (b) Remplacer l'en-tête par `fastapi.security.HTTPBearer` pour que FastAPI le pose
   lui-même. (c) Liste de chemins écrite à la main.
   *(a) : aucun changement à l'exécution ; (b) change le parsing de l'en-tête (casse, schéma) sur 261 routes pour
   un gain nul ; (c) dérive.*
2. **Acceptation des ruptures documentaires.** (a) ★ Lignes générées dans `api-breaking-accepted.txt` et entrée
   CHANGELOG, avant le tag 1.0. (b) Retaguer une base de comparaison après correction (contourne la porte).
   (c) Ne corriger que ce qui est non cassant (statuts ajoutés), laisser `security` et 422 faux.
   *(a) : c'est le mécanisme prévu par l'ADR 0030 ; (c) gèle un contrat faux.*
3. **Expression du privilège (« admin »).** (a) ★ Pas dans `security` ; 403 documenté, privilège en prose.
   (b) Extension `x-required-privilege`, dérivée d'une analyse statique des appels à `require_privilege`.
   (c) Transformer `require_privilege` en dépendance (92 appels) pour le dériver.
   *(a) : OpenAPI n'a pas de rôles, et (c) est un refactor du runtime pour un gain documentaire.*
4. **Statuts d'erreur documentés.** (a) ★ `default` global, 401/403 dérivés de l'auth, le reste déclaré par route
   quand un test le prouve. (b) 401/403/404/409/429/500 sur toutes les opérations. (c) `default` seul.
   *(a) : vrai sans surpromettre ; (b) affirmerait un 404 ou un 409 là où il n'existe pas.*
5. **Shell.** (a) ★ Ne rien changer en W1 ; `ApiError` reste écrit à la main. (b) Typer `ApiError` sur
   `components["schemas"]["ProblemDetails"]` dans le commit 2.
   *(a) : aucun consommateur n'est cassé ; (b) est un petit gain, qui peut suivre sans urgence.*
6. **Mécanismes d'authentification secondaires.** (a) ★ Déclarer `shareLinkToken`, `adminSession` et
   `pipelineTriggerToken` comme `securitySchemes`. (b) Les laisser en paramètres ordinaires.
   *(a) : critère d'acceptation de #312 ; sinon ces routes paraissent anonymes.*
