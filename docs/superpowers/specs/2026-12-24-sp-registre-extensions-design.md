# SP registre d'extensions et signature des manifestes — conception

- Date : 2026-12-24. Statut : spec écrite, non exécutée.
- Source : ADR 0047 **acceptée** le 2026-12-24 (décision de Tanguy), questions ouvertes tranchées dans l'ADR
  (§ « Questions tranchées » et « Précisions apportées par la spec »). Cette spec ne rouvre aucun de ces choix.
- Plan : `docs/superpowers/plans/2026-12-24-sp-registre-extensions.md`.
- ADR respectées : 0014 (signature des images, inchangée), 0030 (préversion `x-experimental`), 0031 (sandbox,
  réseau, confiance, SRI : points 1 à 4 inchangés), 0037 (une instance = un tenant), 0040/0042 (manifeste de
  composant, inchangé), 0043 (liste blanche `compose_ui`, inchangée), 0044 (RFC 7807, codes catalogués), 0045
  (antivirus optionnel). Arbitrages § 8 : « marketplace, sandbox dure, signature sigstore » restent différés.

## 1. Objectif et périmètre

Livrer, éteints par défaut :

1. **Registre local (R1)** : un admin `admin.extensions.manage` téléverse un paquet (manifeste JSON + un fichier
   JS). Le cœur calcule le SRI, stocke le module dans S3 et le sert depuis une **origine dédiée** distincte du shell.
2. **Signature (S1)** : un manifeste peut porter une signature Ed25519 détachée, vérifiée par le cœur contre les
   clés d'éditeur déclarées par l'opérateur. Le statut « éditeur vérifié » est recalculé à la lecture.
3. **Affichage** : badge « éditeur vérifié : <nom> » / « non signé » dans l'admin des extensions et dans le
   panneau de montage du copilote ; formulaire de téléversement quand le registre est allumé.

Hors périmètre (§ 13) : index distant, place de marché, sigstore, quotas CPU/mémoire, migration automatique des
lignes existantes vers le registre, CLI publiée.

## 2. Réglages opérateur

| Variable | Défaut | Sens | Services |
|---|---|---|---|
| `CORE_EXTENSIONS_REGISTRY_ORIGIN` | vide | Origine `https://hôte[:port]` qui sert les modules. Vide = registre éteint (routes du registre en 404). Refusée au démarrage si elle égale l'origine de `PUBLIC_BASE_URL` ou de `CORE_BASE_URL`. | core |
| `CORE_EXTENSIONS_PUBLISHER_KEYS` | vide | `nom=clé,nom=clé…` ; clé = 32 octets Ed25519 en base64 standard ; nom `^[a-z0-9][a-z0-9._-]{0,63}$` ; plusieurs clés par nom permises (rotation) ; même clé deux fois refusée. | core, worker |
| `CORE_EXTENSIONS_SIGNATURE_POLICY` | `warn` | `off`, `warn` ou `require` (§ 5.4). | core, worker |
| `S3_EXTENSIONS_BUCKET` | `geostudio-extensions` | Bucket des modules (sauvegardé). | core, worker |

`worker` lit la politique et les clés parce qu'il calcule la CSP (`app/security/service.py::compute_csp_allowlist`,
tâche `refresh_csp_dynamic_conf_task`) et exécute le ramasse-orphelins (`app/compliance/orphans.py`). Une valeur
divergente entre `core` et `worker` donnerait une capacité à moitié allumée (piège n°2). Les quatre variables sont
documentées dans `.env.example`, câblées dans `docker-compose.yml` (core et worker), `docker-compose.prod.yml`
(core) et `deploy/helm/geostudio/values.yaml` (`config:`), et gardées par `core/tests/test_deployability.py`.

Les réglages sont lus une fois par processus (`get_settings()` en cache) : retirer une clé = modifier la variable
et redémarrer `core` et `worker`, comme pour `CORE_EXTENSIONS_TRUSTED_ORIGINS`.

## 3. Modèle de données

Une migration Alembic (numéro suivant le dernier présent à l'exécution ; `0334` à la rédaction, dernière présente
`0333_users_disabled_source_check.py`) ajoute à `extensions` trois colonnes **nullables** :

| Colonne | Type | Sens |
|---|---|---|
| `publisher_key_id` | `VARCHAR` | Identifiant de la clé qui a vérifié la signature : `nom/` + 16 premiers hex de `sha256(clé publique brute)`. |
| `signature` | `VARCHAR` | Signature Ed25519 (64 octets) en base64 standard, telle que fournie. |
| `module_object_key` | `VARCHAR` | Clé S3 `{tenant_id}/{sha384 hex}.js` si le module est hébergé par le registre ; NULL pour un module par URL. |

- **Pas de nouvelle table** : `extensions` porte déjà `tenant_id` (clé primaire composite `(id, tenant_id)`) et
  toutes ses écritures sont auditées (`extension.create|update|delete`). La règle « `tenant_id` et `audit_log`
  dès la première migration » est donc satisfaite par construction ; les clés d'éditeur sont un réglage
  opérateur (S1), pas une donnée de tenant.
- Les lignes existantes restent NULL partout : non signées, modules par URL. Aucune migration de données.
- `downgrade()` supprime les trois colonnes. Une extension hébergée par le registre garde son `module_url` (URL
  de l'origine du registre) et son `integrity` : elle reste chargeable tant que l'objet existe ; le balayage des
  orphelins de la révision précédente ignore ce bucket (il n'en connaît pas l'existence), donc rien n'est effacé.
- Test de migration sur base **non vide**, dans les deux sens (piège n°8), sur le patron de
  `core/tests/test_migration_0326_extension_capabilities.py`.

## 4. Autorisation

- Écritures et lecture des informations du registre : `Depends(RequirePrivilege(Privilege.ADMIN_EXTENSIONS_MANAGE.value))`,
  exactement comme les routes existantes de `core/app/extensions/routes.py`. `can(user, action, object)`
  (`core/app/sharing/authorization.py`) autorise l'accès à un **item** ; une extension n'en est pas un (même
  raisonnement que `core/app/mapicons/routes.py`, docstring du module). La porte d'autorisation des objets de
  plateforme non-items est le privilège de rôle, déjà publié dans l'OpenAPI (`x-required-privilege`, ADR 0044
  § 3 bis) et figé par `core/tests/fixtures/route_privileges.txt`.
- `GET /v1/extensions/modules/{name}` est **anonyme** (la frame sandbox charge le module avec `Origin: null`,
  sans jeton). Ajout à `core/tests/fixtures/anonymous_operations.txt` (ADR 0044 § 1).
- `GET /v1/extensions` reste anonyme et expose `publisher` (nom) et `signed`, jamais la clé ni son identifiant.

## 5. Signature

### 5.1 Contenu signé

```
CONTEXT = b"geostudio-extension-manifest-v1\n"
payload = CONTEXT + json.dumps(state, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
state   = {id, tag, label, props, events, actions, defaultSize, permissions, sdkVersion,
           integrity, connectHosts, imgHosts, capabilities}
```

- `state` est lu sur la **ligne normalisée** (`Extension`) : props en `model_dump()` (avec `default: null`),
  capacités complètes, `sdkVersion`, `connectHosts`, `imgHosts` remplis. Le même calcul sert à l'enregistrement,
  au PATCH et à l'outil d'éditeur (qui construit une `Extension` transitoire avec la même fonction de
  normalisation que la route) : une seule implémentation, aucune recopie.
- Exclus : `moduleUrl` (dépend de l'instance ; l'intégrité couvre les octets), `isolation`, `enabled`,
  `composable` (décisions de l'instance).
- Le contexte préfixé sépare ce domaine de signature de tout autre usage d'une même clé.

### 5.2 Vérification

- À l'écriture (`POST /v1/extensions`, `POST /v1/extensions/packages`, `PATCH /v1/extensions/{id}`), sur l'état
  **final** de la ligne, avant la fin de la transaction.
- Signature fournie : essayée contre chaque clé déclarée ; la première qui vérifie donne `publisher_key_id`.
  Aucune → 422 `extension_signature_invalid` (sous `warn` et `require`). Sous `off`, une signature fournie est
  ignorée.
- Pas de signature fournie et une signature stockée : revérifiée contre l'état final avec la clé
  `publisher_key_id` (si elle est encore déclarée). Valide → conservée (un manifeste renvoyé inchangé par
  l'éditeur JSON garde son statut) ; sinon `publisher_key_id` et `signature` sont effacés. Ce chemin s'applique
  aussi sous `off`, pour qu'une signature stockée ne soit jamais périmée.
- Base64 invalide ou longueur ≠ 64 octets : traité comme « aucune clé ne vérifie » (422).

### 5.3 Lecture : statut recalculé

`signed = policy != "off" and publisher_key_id in clés déclarées` ; `publisher = nom de cette clé` ou `null`.
Retirer une clé de la variable rend aussitôt les lignes signées par elle « non signées », sans réécriture.

### 5.4 Politiques

| | `off` | `warn` (défaut) | `require` |
|---|---|---|---|
| Signature fournie invalide | ignorée | 422 | 422 |
| Création/activation non signée | permise | permise, badge « non signé » | 422 `extension_signature_required` |
| Ligne active dont la clé est retirée | inchangée | inchangée, badge « non signé » | **traitée comme désactivée à la lecture** |
| Badge dans l'UI | masqué | affiché | affiché |

« Traitée comme désactivée à la lecture » (sous `require`) s'applique aux **quatre** lecteurs de l'état actif,
par une seule expression SQL `signing.active_clause()` :

1. `core/app/extensions/repository.py::list_extensions` (liste publique `GET /v1/extensions`) ;
2. `core/app/extensions/repository.py::composable_extension_ids` (liste blanche `compose_ui`) ;
3. `core/app/configs/widget_registry.py::widget_catalog` (types de widget acceptés à l'écriture d'une config) ;
4. `core/app/security/service.py::compute_csp_allowlist` (CSP du shell et de `/sandbox/`).

Sous `require`, un PATCH dont l'état final est `enabled` et non signé est refusé (422) : cela couvre la
réactivation, le changement de module sans signature et toute édition d'une ligne héritée encore marquée active
(l'admin peut toujours la désactiver ou la supprimer).

### 5.5 Rotation et révocation

- Rotation : ajouter la nouvelle clé de l'éditeur (même nom), redémarrer, faire re-signer et ré-enregistrer
  (PATCH avec `signature`), puis retirer l'ancienne clé. Les deux clés coexistent pendant la transition.
- Révocation : retirer la clé et redémarrer. Effet immédiat en lecture (§ 5.3) ; sous `require`, les extensions
  concernées cessent d'être servies, listées et autorisées en CSP. Pas de liste de révocation distribuée.
- `GET /v1/extensions/registry` liste les clés actives (nom, identifiant) pour que l'admin voie ce que
  l'opérateur a déclaré.

## 6. Registre de paquets

### 6.1 `POST /v1/extensions/packages` (multipart, `admin.extensions.manage`, préversion)

Parties : `manifest` (texte JSON, ≤ 64 Kio : le corps d'`ExtensionCreate` **sans** `moduleUrl`, `integrity`,
`signature`), `module` (fichier, ≤ 2 Mio, UTF-8), `signature` (texte, facultatif).

Ordre de traitement (chaque refus avant toute écriture S3) :

1. Registre éteint → 404 `extension_registry_disabled` (après la garde de privilège : un non-admin reçoit 403).
2. Manifeste : longueur, JSON objet, clés interdites → 422 `validation_failed`.
3. Module lu **par morceaux** avec abandon au-delà de 2 Mio → 413 `extension_module_too_large` (patron
   `_read_bounded` de `core/app/mapicons/routes.py`). Vide ou non UTF-8 → 422 `extension_module_invalid`.
4. Antivirus : `scan_or_reject((raw,))` (ADR 0045 ; sans effet si ClamAV n'est pas configuré).
5. Le cœur calcule `sha384`, fixe `integrity = "sha384-" + base64(digest)` et
   `moduleUrl = {REGISTRY_ORIGIN}/v1/extensions/modules/{hex}.js`, puis valide `ExtensionCreate` (422
   `validation_failed` avec le premier chemin d'erreur).
6. Enregistrement par la **même fonction** que `POST /v1/extensions` (`app.extensions.service.register`) :
   doublon 409, garde de confiance (`trusted` exige l'origine du registre dans
   `CORE_EXTENSIONS_TRUSTED_ORIGINS`), signature, politique, audit `extension.create` avec
   `payload.source = "package"`.
7. Écriture S3 `{tenant_id}/{hex}.js` (`ContentType: text/javascript; charset=utf-8`) puis quota de stockage
   (`enforce_storage_quota`, 413 et objet supprimé au refus). Si une autre extension du tenant référence déjà
   le même objet (contenu identique), l'écriture et le quota sont sautés (l'objet partagé ne doit jamais être
   supprimé par un refus de quota).
8. Réponse 201 : la ligne au format de `GET /v1/extensions?all=true`.

Choix D7 (mapicons) plutôt que l'envoi présigné (arbitrage A6) : le cœur doit lire tous les octets pour calculer
l'empreinte, le fichier est petit, et l'URL finale doit être adressée par le contenu.

### 6.2 `GET /v1/extensions/modules/{name}` (anonyme, préversion)

- 404 `not_found` si le registre est éteint, si l'en-tête `Host` n'est pas exactement l'hôte de
  `CORE_EXTENSIONS_REGISTRY_ORIGIN` (le module n'est **jamais** servi sous l'origine du shell, où le cœur est
  aussi joignable via `/api`), si `name` ne vérifie pas `^[0-9a-f]{96}\.js$`, si aucune extension du tenant
  (instance mono-tenant, `get_or_create_default_tenant`) ne référence `{tenant}/{name}`, ou si l'objet manque.
- 200 : octets du module ; en-têtes `Content-Type: text/javascript; charset=utf-8`,
  `X-Content-Type-Options: nosniff`, `Access-Control-Allow-Origin: *`, `Cross-Origin-Resource-Policy:
  cross-origin`, `Cache-Control: public, max-age=31536000, immutable`. Aucun cookie (le cœur n'en pose pas).
- Le CORS existant (`_ListedOriginsCORS`, `core/app/bootstrap/middleware.py`) laisse passer une requête
  `Origin: null` intacte : l'en-tête `*` posé par la route survit (vérifié par un test sur `create_app()`).

### 6.3 `GET /v1/extensions/registry` (`admin.extensions.manage`, préversion)

```json
{"enabled": true, "origin": "https://ext.example.org", "signaturePolicy": "warn",
 "maxModuleBytes": 2097152, "publishers": [{"name": "acme", "keyId": "acme/0123456789abcdef"}]}
```

Les identifiants de clé sont visibles de l'admin (pas des secrets : dérivés de clés publiques), jamais en anonyme.

### 6.4 Réservation de l'origine du registre

`POST /v1/extensions` et un `PATCH` qui **change** `moduleUrl` refusent une URL dont l'origine est celle du
registre : 422 `extension_registry_url_reserved`. Seule la route de paquet fixe ces URL (avec
`module_object_key`), sinon le ramasse-orphelins pourrait supprimer un objet référencé par une ligne qui ne le
déclare pas. Un `moduleUrl` renvoyé **inchangé** (éditeur JSON) reste permis. Un PATCH qui change `moduleUrl`
efface `module_object_key` (le module n'est plus hébergé ; l'objet devient orphelin s'il n'est plus référencé).

### 6.5 Origine dédiée (déploiement)

- Compose prod : routeur Traefik `extensions-registry` sur `Host(${GEOSTUDIO_EXTENSIONS_HOST})` et
  `PathPrefix(/v1/extensions/modules/)` vers le service `core`, **sans** `strip-api`, middlewares
  `security-headers` et `rate-limit` (ni `csp-dynamic` : un script ne lit pas la CSP de sa réponse). L'opérateur
  fixe `CORE_EXTENSIONS_REGISTRY_ORIGIN=https://${GEOSTUDIO_EXTENSIONS_HOST}`. `security-headers` ne pose ni
  CORP ni `Access-Control-*` (vérifié dans `docker-compose.prod.yml`) : il ne contredit pas les en-têtes de la
  route.
- Helm : valeur `ingress.extensionsHost` (vide par défaut) ; non vide, une règle d'Ingress de plus vers
  `{fullname}-core:8200` et l'hôte ajouté au certificat TLS.
- CSP : l'origine du registre entre dans `sandbox_script_hosts` automatiquement (calculée depuis `module_url`
  des extensions isolées actives) ; jamais dans la CSP du shell, sauf si l'opérateur l'ajoute à
  `CORE_EXTENSIONS_TRUSTED_ORIGINS` (ce qui revient à faire confiance à **tous** les paquets : le guide le dit).

### 6.6 Ramasse-orphelins et sauvegarde

- `app/compliance/orphans.py::sweep_orphan_job_objects` balaie `S3_EXTENSIONS_BUCKET` : une clé est vivante si
  une ligne `extensions.module_object_key` la référence ; garde « table de référence vide » (`ref_model=Extension`)
  et délai de grâce de 24 h inchangés. La suppression d'une extension ne supprime jamais l'objet directement
  (il peut être partagé) : le balayage s'en charge.
- `deploy/backup/buckets.sh` (source unique de backup/restore/drill) inclut le bucket ;
  `scripts/audit/stack-reset.sh` aussi.

## 7. Contrat REST (récapitulatif)

| Méthode et chemin | Accès | Nouveau / changé |
|---|---|---|
| `POST /v1/extensions/packages` | `admin.extensions.manage` | nouveau |
| `GET /v1/extensions/modules/{name}` | anonyme | nouveau |
| `GET /v1/extensions/registry` | `admin.extensions.manage` | nouveau |
| `POST /v1/extensions` | `admin.extensions.manage` | champ d'entrée `signature` (facultatif, ≤ 100 car., base64) |
| `PATCH /v1/extensions/{id}` | `admin.extensions.manage` | champ d'entrée `signature` |
| `GET /v1/extensions` | anonyme | champs de sortie `publisher` (`string | null`), `signed` (`bool`) |

Toutes sous `/v1/extensions`, donc préversion déclarée (`PREVIEW_PREFIXES` de
`core/tests/test_openapi_contract.py`) : routeur monté par `experimental()`. Les routes du registre sont
**toujours montées** (404 quand éteint) : pas de nouvel interrupteur à déclarer dans `FLAG_FUNCTIONS`.

**Compatibilité ascendante** : aucun champ retiré ni rendu obligatoire ; un client v1 qui n'envoie pas
`signature` obtient exactement le comportement actuel sous la politique par défaut `warn`. Le seul refus nouveau
sous `warn` est une URL sous l'origine du registre, qui n'existe pas tant que le registre est éteint.

## 8. Erreurs (RFC 7807, ADR 0044)

Six codes ajoutés au catalogue `ErrorCode` (snapshot `core/tests/fixtures/error_codes.txt` et `CHANGELOG.md`,
section `[Unreleased]`, sous « Error code catalogue ») :

| Code | Statut | Quand |
|---|---|---|
| `extension_registry_disabled` | 404 | `POST …/packages` registre éteint |
| `extension_module_too_large` | 413 | module > 2 Mio |
| `extension_module_invalid` | 422 | module vide ou non UTF-8 |
| `extension_signature_invalid` | 422 | aucune clé déclarée ne vérifie la signature fournie |
| `extension_signature_required` | 422 | politique `require`, état final actif et non signé |
| `extension_registry_url_reserved` | 422 | `moduleUrl` sous l'origine du registre hors route de paquet |

Codes existants réutilisés : `validation_failed` (manifeste), `extension_already_registered` (409),
`extension_trusted_origin_not_allowed`, `file_infected`/`file_too_large`/`antivirus_unavailable` (antivirus),
quota de stockage (413 existant), `not_found` (lecture de module, sans détail qui révèle l'état).

## 9. Sécurité

- **Origine** : module jamais servi sous l'origine du shell (garde `Host`, § 6.2) ; démarrage refusé si
  l'origine du registre égale celle du shell ou du cœur.
- **SSRF** : aucune. Le cœur ne télécharge jamais de module : il ne lit que des octets téléversés et des objets
  de son propre bucket, à une clé qu'il a choisie (`{tenant}/{hex}.js`, hex validé par regex en lecture).
- **Taille** : manifeste ≤ 64 Kio, module ≤ 2 Mio lu par morceaux, signature ≤ 100 caractères. Le plafond global
  de corps (`DEFAULT_MAX_BODY_BYTES`, 32 Mio) reste en amont.
- **Rejeu** : rejouer un paquet signé ne donne rien de plus que ce que l'éditeur a signé (même manifeste, même
  module, même éditeur) ; un admin peut ré-enregistrer une version ancienne signée — c'est une décision
  d'administration, journalisée. La signature ne lie ni instance ni date (hors périmètre : pas de besoin
  démontré, l'ADR l'accepte). Les champs de l'instance ne sont pas signés, donc rejouer ne peut pas imposer
  `trusted`.
- **Contenu** : la signature prouve l'éditeur, pas l'innocuité. Le confinement reste la sandbox (ADR 0031).
  Antivirus sur le module.
- **Pas d'archive** : aucun zip, donc ni bombe ni traversée de chemin.
- **Fuites** : la lecture anonyme n'expose ni clé, ni identifiant de clé, ni clé S3.
- **Clés** : publiques seulement côté instance ; la clé privée reste chez l'éditeur (fichier base64 de 32 octets
  produit par l'outil). Aucun secret nouveau dans le cœur.

## 10. MCP

Aucun outil MCP nouveau (l'enregistrement reste une action d'administration REST ; envoyer un binaire JS par un
outil LLM n'a pas de cas d'usage). `compose_ui` (`core/app/mcp/tools/ui.py`) ajoute `publisher` (`string | null`)
à chaque entrée de `mounts` ; `core/app/copilot/routes.py` la propage telle quelle (`**m`).

## 11. Shell

- Types (`shell/src/api/types/identity.ts`) : `ExtensionManifest` gagne `publisher?: string | null` et
  `signed?: boolean` ; nouveaux `ExtensionRegistryInfo`, `ExtensionPackageInput` ; `ExtensionCreateInput` gagne
  `signature?: string`.
- `ItemClient` : méthodes **optionnelles** `getExtensionRegistry?()` et `uploadExtensionPackage?(input)` (une
  ligne `"optional"` chacune dans `ITEM_CLIENT_METHODS`, aucun stub desktop/statique), implémentées dans
  `shell/src/api/domains/extensionsAdminTools.ts` (multipart par `authFetch`, patron `uploadMapIcon`).
- `AdminExtensionsPage` : colonne « Éditeur » (badge `ok` « Éditeur vérifié : <nom> » ou `warn` « Non signé »),
  masquée si `signaturePolicy === "off"` ; formulaire « Téléverser un paquet » (manifeste JSON, fichier, signature
  facultative) affiché seulement si `enabled` ; messages dédiés pour les six codes ; champ `signature` dans
  l'éditeur JSON (création).
- Copilote : le panneau de montage affiche « Éditeur vérifié : <nom> » ou « Éditeur non vérifié »
  (`EphemeralMount.publisher?: string | null`, champ facultatif : la validation `isMount` ne l'exige pas).
- i18n FR/EN (`shell/src/i18n/domains/integrations.ts`, `shell/src/i18n/en/integrations.ts`,
  `shell/src/i18n/domains/automation.ts`, `shell/src/i18n/en/automation.ts`).
- Types générés : régénérer OpenAPI + `core-schema.d.ts` (piège n°1).

## 12. Plan de test

- **Unitaires cœur** : réglages (origines, clés, politique, refus shell = registre) ; canonisation stable ;
  signer/vérifier ; identifiant de clé ; rotation (deux clés d'un éditeur) ; révocation ; `off`.
- **Routes cœur** (`TestClient(create_app())`, base postgis réelle via `CORE_TEST_DATABASE_URL`) : signature par
  URL (valide, invalide, absente sous chaque politique) ; PATCH (renvoi inchangé garde la signature, changement de
  champ signé l'efface, nouvelle signature, réactivation sous `require`) ; gating de lecture sous `require` sur les
  quatre lecteurs ; paquet (éteint 404, 403, trop gros 413, non UTF-8 422, clés interdites 422, doublon 409,
  objet écrit à la bonne clé, SRI exact, objet partagé, quota) ; lecture du module (Host faux 404, nom invalide
  404, inconnu 404, en-têtes exacts y compris à travers les middlewares avec `Origin: null`) ; registre (info).
- **Migration** : base non vide, deux sens.
- **Contrats** : snapshot des codes, privilèges de routes, opérations anonymes, `x-experimental`.
- **Déploiement** : `test_deployability.py` (variables câblées, bucket sauvegardé), `test_helm_chart.py`
  (règle d'Ingress conditionnelle), balayage des orphelins.
- **Outil d'éditeur** : test croisé — clé générée, paquet signé par le script, téléversé, `signed: true`.
- **Shell** : Vitest (page admin : badge, masquage sous `off`, formulaire seulement si allumé, envoi multipart,
  messages d'erreur ; panneau de montage) ; Playwright `shell/e2e/admin-extensions.spec.ts` (téléversement d'un
  paquet et badge, réseau simulé).
- **Falsification** (piège n°10) : pour la garde `Host`, le gating `require` et la réservation d'URL, injecter le
  défaut et constater l'échec du test.

## 13. Hors périmètre

Index distant fédéré (R2), place de marché (R3), sigstore (S2), PGP (S3), liaison de la signature à une instance
ou à une date, liste de révocation distribuée, gestion des clés en base ou par UI, quotas CPU/mémoire, migration
automatique des extensions par URL vers le registre (l'admin re-téléverse), versionnement multiple d'une même
extension, CLI d'éditeur publiée, outil MCP d'enregistrement.

## 14. Clôture (au moment de l'exécution, pas maintenant)

Ligne dans `docs/superpowers/livre.md`, entrée dans l'historique d'exécution, surfaces ajoutées à
`docs/revue/inventaire-fonctionnalites.jsonl` puis bilan régénéré (`feature_health_cli.py --write`), guide
d'éditeur (`docs/guides/`), suite E2E complète verte.
