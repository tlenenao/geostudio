# Modèle de menace GeoStudio (v0.4)

Sécurité **auto-évaluée** (décision D10, feuille de route v1.0) : modèle STRIDE (ce document),
DAST bloquant en CI (`scripts/ci/dast.sh`) et matrice OWASP ASVS niveau 2
(`docs/securite/asvs-l2.md`). Aucun audit externe ni test d'intrusion tiers.

Chaque mitigation cite le fichier qui la porte (`chemin:ligne`, état du code au 2026-12-07) ;
`core/tests/test_security_docs.py` vérifie que les fichiers cités existent. Les lignes dérivent :
en cas d'écart, le code fait foi.

## Périmètre et hypothèses

- Déploiement cible : **une instance dédiée par organisation** (D1). Les tables de plateforme
  (items, configs, partages, utilisateurs…) ont une RLS par `tenant_id` depuis la migration 0330
  (REV-455), mais le tenant hors `rls_scope` est celui de l'instance (`default`, ADR 0037) :
  l'isolation entre tenants d'une même instance **n'est pas une frontière de sécurité promise**. Un hébergement mutualisé est hors du périmètre 1.0.
- L'opérateur contrôle l'hôte, Docker, `.env` et le réseau. Un attaquant qui lit `.env` ou
  pilote Docker a tout gagné ; ce cas n'est pas modélisé.
- Keycloak est l'unique fournisseur d'identité livré ; le cœur ne stocke aucun mot de passe.
- Traefik termine TLS et pose les en-têtes de sécurité (HSTS, CSP, `X-Frame-Options`) ; le
  chart Helm les pose dans nginx quand Traefik est absent
  (`deploy/helm/geostudio/templates/shell-headers.yaml:30`).
- `CORE_AUTH_MODE=mock` (tout Bearer accepté, administrateur) n'existe qu'en développement :
  refusé au démarrage hors `CORE_ENV=development` (`core/app/auth/dependency.py:38`).
- Hors périmètre : hébergement (SecNumCloud/RGS relève de l'hébergeur), postes clients,
  services tiers appelés par les pipelines, contenu des extensions tierces elles-mêmes.

## Frontières de confiance

| # | Frontière | Côté non fiable | Côté fiable | Contrôles |
|---|---|---|---|---|
| F1 | Internet → Traefik | navigateur, client MCP, moissonneur, récepteur de webhook | réseau Docker | TLS, en-têtes, routage par préfixe (`docker-compose.prod.yml`) |
| F2 | Traefik → shell | — | fichiers statiques nginx | aucun secret côté shell |
| F3 | Traefik → cœur `/v1`, `/mcp`, surfaces publiques | requête HTTP | FastAPI | jeton OIDC RS256, `can()`, limiteur par bucket (`core/app/ratelimit/limiter.py:82`) |
| F4 | Traefik → Keycloak `/auth` | navigateur | realm `geostudio` | politique de mot de passe, anti-brute-force, OTP admin |
| F5 | cœur/worker → PostGIS | code applicatif | base | rôle `geostudio_app` NOSUPERUSER NOBYPASSRLS (`core/scripts/db_roles.py:38`), RLS des collections sous `rls_scope` |
| F6 | cdc-worker → PostGIS | — | base | rôle `geostudio_cdc` (réplication, BYPASSRLS assumé : le lac matérialise tous les tenants) |
| F7 | worker → egress (connecteurs, webhooks, LLM, SMTP) | services tiers | worker | garde SSRF `egress_guard` (`core/app/egress_guard.py:55`) |
| F8 | Keycloak → sa base `keycloak` | — | base séparée | rôle `keycloak` sans droit sur la base applicative |
| F9 | navigateur ↔ extensions tierces | code JS tiers | page du shell (même origine) | SRI obligatoire, CSP `script-src` restreinte ; iframe sandbox depuis v0.6 (ADR 0031), hôtes distincts post-1.0 |

## Menaces par surface

Légende STRIDE : **U**surpation (Spoofing), **A**ltération (Tampering), **R**épudiation,
**D**ivulgation (Information disclosure), **DoS** (déni de service), **É**lévation de privilège.

### /v1 authentifiée

| STRIDE | Menace | Mitigation en place | Risque résiduel |
|---|---|---|---|
| U | Jeton forgé ou d'un autre émetteur | `jwt.decode` RS256, émetteur et audience vérifiés (`core/app/auth/dependency.py:310`) ; JWKS borné (`core/app/jwks.py`) | Mode mock en dev uniquement |
| U | Compte désactivé dans Keycloak qui réutilise un jeton encore valide | `is_active` relu à chaque requête (`core/app/auth/dependency.py:300`) ; synchro Keycloak chaque minute (`core/app/compliance/jobs.py:166`, `core/app/compliance/identity_sync.py:116`) | Fenêtre ≤ ~60 s (risque résiduel 4) |
| A | Écrasement concurrent d'une config | `If-Match` obligatoire (428/412) sur `PUT /configs` et `PATCH /items` | — |
| R | Action niée par son auteur | `audit_log` append-only et chaîné (`core/alembic/versions/0120_audit_log_append_only_chain.py:28`, `core/app/audit/chain.py:28`) | Ancrage externe de la chaîne absent (SEC-15) |
| D | Lecture d'un objet d'un autre utilisateur ou tenant | porte unique `can()` (`core/app/sharing/authorization.py:101`) ; masquage de colonnes sensibles (`core/app/features/rls.py:14`) | RLS de plateforme bornée au tenant de l'instance (D1, ADR 0037) |
| DoS | Rafales d'API | limiteur par sujet vérifié puis par IP (`core/app/ratelimit/limiter.py:152`) ; plafonds par tenant | Limiteur par process hors HA |
| É | Utilisateur qui s'octroie des privilèges | privilèges par rôle, plafond de privilèges, `compliance.manage` exclu de l'Administrateur (`core/app/roles/privileges.py`) | — |

### /mcp

| STRIDE | Menace | Mitigation en place | Risque résiduel |
|---|---|---|---|
| U | Jeton REST rejoué sur `/mcp` | audience distincte `CORE_MCP_AUDIENCE` (`core/app/mcp/auth.py:22`) | DCR anonyme rouvert par l'opérateur (risque résiduel 7) |
| A | Agent IA qui écrit sans consentement | scope `mcp:write` exigé par outil d'écriture (`core/app/mcp/tools/harness.py:79`) ; écritures du copilote confirmées par jeton HMAC | — |
| R | Appel d'outil non tracé | une ligne `mcp.tool_call` par appel (`core/app/mcp/tools/harness.py:11`) | — |
| D | Fuite de données par un outil | outils exécutés avec les permissions de l'utilisateur (`can()`), masquage GAP-22 | — |
| DoS | Boucle d'appels | limiteur commun du cœur, quota LLM par tenant | — |
| É | Outil qui contourne `can()` | couches de service REST↔MCP partagées | — |

### /public

| STRIDE | Menace | Mitigation en place | Risque résiduel |
|---|---|---|---|
| U | — (anonyme par conception) | — | — |
| A | Écriture anonyme | routes en lecture seule (`core/app/public/routes.py:96`) | — |
| D | Item non publié exposé | seuls les items publiés sont listés (`core/app/public/routes.py:105`) ; `deprecated` refusé | — |
| DoS | Moisson massive | limiteur par IP par défaut (`core/app/ratelimit/limiter.py:121`), catalogue paginé en SQL, sitemap borné | Pas de bucket dédié |
| R, É | Sans objet (aucune écriture, aucune identité) | — | — |

### /stac

| STRIDE | Menace | Mitigation en place | Risque résiduel |
|---|---|---|---|
| D | Collection privée exposée | utilisateur optionnel + `get_collection_for_read` (`core/app/stac/routes.py:122`, `core/app/collections/access.py:150`) ; `rls_scope` sur les emprises (`core/app/stac/extent.py:49`) ; masquage GAP-22 | — |
| DoS | Recherche coûteuse | bucket « discovery » (`core/app/ratelimit/limiter.py:85`), pagination bornée, collection cassée isolée (SP-50) | — |
| U, A, R, É | Lecture seule, même porte que `/v1` | — | — |

### /dcat

| STRIDE | Menace | Mitigation en place | Risque résiduel |
|---|---|---|---|
| D | Métadonnées d'une collection privée | `_visible_collections` filtre par `can()` (`core/app/dcat/routes.py:63`) | — |
| DoS | Catalogue complet coûteux | bucket « discovery » (`core/app/ratelimit/limiter.py:85`), pagination (SP-50), dégradation par collection | — |
| U, A, R, É | Lecture seule | — | — |

### OWS (WFS/WMS/WMTS/Tiles)

| STRIDE | Menace | Mitigation en place | Risque résiduel |
|---|---|---|---|
| D | Entités d'une collection non partagée | `get_collection_for_read` puis `rls_scope` et masquage (`core/app/ows/routes.py:72`, `core/app/features/rls.py:35`) ; tuiles MVT sous `can()` | — |
| DoS | Rendu WMS ou tuiles en rafale | bucket `tiles` et lecture OGC (`core/app/ratelimit/limiter.py:82`), plafond de lignes par tuile | Rendu WMS coûteux en CPU |
| U, A, R, É | Lecture seule ; Martin (qui contournait la RLS) retiré du compose | — | — |

### /records

| STRIDE | Menace | Mitigation en place | Risque résiduel |
|---|---|---|---|
| D | Notice d'un item privé | branche anonyme limitée aux items publiés (`core/app/records/routes.py:95`), branche authentifiée sous `can()` | — |
| DoS | Moisson massive | bucket « discovery » (`core/app/ratelimit/limiter.py:85`) | — |
| U, A, R, É | Lecture seule | — | — |

### /embed (liens de partage)

| STRIDE | Menace | Mitigation en place | Risque résiduel |
|---|---|---|---|
| U | Jeton de lien forgé | jeton signé HMAC (`core/app/sharing/share_links.py`) | — |
| A | Lien utilisé pour écrire | lecture seule | — |
| D | Lien qui survit à la révocation ou aux droits de son créateur | ligne `share_link` relue (révocation, échéance) et droits du créateur recoupés (`core/app/items/routes.py:367`, `core/app/items/routes.py:376`) ; liens révoqués à la désactivation d'un compte (`core/app/compliance/accounts.py`) | Lien = porteur : quiconque le détient lit |
| DoS | Rafale anonyme | bucket « share-link » (`core/app/ratelimit/limiter.py:69`) | — |
| É | Clickjacking ailleurs que `/embed` | `X-Frame-Options` levé pour `/embed/` seulement (`docker-compose.yml:1228`) | `/embed` encadrable par tout site (voulu) |
| R | Sans objet (lecture) | — | — |

### /collect (soumission publique, preuve de travail)

| STRIDE | Menace | Mitigation en place | Risque résiduel |
|---|---|---|---|
| U | Soumission sans jeton valide | jeton de collecte exigé (`core/app/public_submit/routes.py:79`) | Jeton public = porteur |
| A | Écriture hors de la collection cible ou de colonnes masquées | kit construit avec le masquage GAP-22 (`core/app/collect/kit.py:6`) ; intégrité des relations à la soumission | — |
| R | Soumission anonyme non attribuable | idempotence par `Idempotency-Key`/`clientOpId`, journal d'audit | Pas d'identité par conception |
| D | Kit public révélant la structure | kit public sans nom de colonne masquée (`core/app/collect/kit.py:6`) | — |
| DoS | Spam de soumissions | preuve de travail exigée par défaut (`core/app/collect/pow.py:49`, `core/app/public_submit/routes.py:130`) ; limiteurs IP et jeton (`core/app/public_submit/routes.py:98`) ; quotas de stockage | — |
| É | Sans objet | — | — |

### webhooks entrants (jetons de pipeline)

| STRIDE | Menace | Mitigation en place | Risque résiduel |
|---|---|---|---|
| U | Jeton deviné ou d'un autre pipeline | jeton stocké haché, 404 identique si inconnu ou d'un autre pipeline (`core/app/pipelines/service.py:320`) | Jeton = porteur |
| É | Run exécuté au nom d'un compte désactivé | propriétaire résolu et refusé s'il est inactif (`core/app/pipelines/service.py:327`, `core/app/jobs/common.py:61`) ; jetons révoqués à la désactivation | — |
| R | Déclenchement non tracé | run `actor_kind="webhook"` audité | — |
| DoS | Rafale de déclenchements | bucket « webhook-trigger » (`core/app/ratelimit/limiter.py:65`), plafond de runs actifs par tenant (`core/app/pipelines/repository.py:110`), verrou de run | — |
| A, D | Paramètres de run validés par le schéma ; aucune donnée renvoyée hors identifiant de run | — | — |

Webhooks **sortants** (même famille) : signature HMAC v1 + v2 horodatée
(`core/app/webhook_signing.py`), egress gardé (`core/app/egress_guard.py:55`), livraison
refusée pour un propriétaire inactif (`core/app/webhooks/delivery.py:88`).

### extensions (SDK)

| STRIDE | Menace | Mitigation en place | Risque résiduel |
|---|---|---|---|
| A | Script d'extension remplacé sur son CDN | SRI obligatoire et de longueur vérifiée à l'enregistrement (`core/app/extensions/schemas.py:50`), réactivation d'une extension héritée sans SRI ou à SRI invalide refusée (`core/app/extensions/routes.py:89`) | Une extension héritée déjà active sans SRI valide continue de charger sans vérification jusqu'à sa désactivation (badge « SRI manquant » seulement si le champ est vide) |
| É | Extension malveillante qui agit avec la session de l'utilisateur | enregistrement réservé aux administrateurs ; `script-src` limité aux origines des extensions activées (`core/app/security/csp_hosts.py:106`, `docs/adr/0013-script-src-extensions-origines-declarees.md`) | iframe sandbox depuis v0.6 (ADR 0031) ; mode `trusted` in-DOM, réservé à l'opérateur (AUD-108) ; CSP = union de tous les tenants |
| D | Exfiltration par l'extension | `connect-src`/`img-src` limités aux hôtes déclarés | Idem : code de confiance une fois activé |
| U, R, DoS | Audit de l'enregistrement ; le reste relève du code tiers | — | — |

### Keycloak (realm, OTP admin, désactivation synchronisée)

| STRIDE | Menace | Mitigation en place | Risque résiduel |
|---|---|---|---|
| U | Brute force, mots de passe faibles | `bruteForceProtected`, `sslRequired: external`, inscription fermée, politique de mot de passe (`deploy/keycloak/geostudio-realm.json:29`, `deploy/keycloak/geostudio-realm.json:38`, `deploy/keycloak/geostudio-realm.json:2456`) | — |
| É | Prise d'un compte administrateur GeoStudio | OTP obligatoire pour le rôle `geostudio-admin` (sous-flux conditionnel, `deploy/keycloak/geostudio-realm.json:2255`, `scripts/lib/common.sh:224`) | Console `/auth/admin` exposée selon l'entrée réseau (risque résiduel 6) |
| R | Désactivation sans effet côté cœur | synchro chaque minute : désactivé → refusé partout, clés d'API, liens, jetons et webhooks révoqués (`core/app/compliance/identity_sync.py:116`, `core/app/apikeys/service.py:158`) | ≤ ~60 s |
| D | Base Keycloak lue par le cœur | base `keycloak` séparée, rôle dédié (`core/scripts/db_roles.py:17`) | — |
| A, DoS | Client de synchro en lecture seule (`view-users`) ; anti-brute-force | DCR anonyme rouvert par l'opérateur (risque résiduel 7) |

### base de données (rôles séparés, RLS, audit append-only)

| STRIDE | Menace | Mitigation en place | Risque résiduel |
|---|---|---|---|
| É | Injection SQL qui devient superutilisateur | runtime `geostudio_app` NOSUPERUSER NOBYPASSRLS, migrations sous `geostudio_migrator` (`core/scripts/db_roles.py:38`) ; identifiants quotés (`core/app/sql_ident.py`) | Runtime propriétaire des tables de collection (risque résiduel 2) |
| D | Lecture de lignes hors limites | RLS par `rls_scope` (`SET LOCAL ROLE gis_rls`, `core/app/features/rls.py:50`), RLS restrictive des limites géographiques | Hors `rls_scope`, le code système lit en propriétaire |
| A, R | Effacement de l'audit | trigger append-only (`core/alembic/versions/0120_audit_log_append_only_chain.py:37`) ; le runtime ne peut ni le désactiver ni le supprimer | `app.audit_maintenance` positionnable par le runtime (risque résiduel 8) |
| D | Secrets en clair | coffre AES-GCM (`core/app/secrets/crypto.py:63`) | Clé maître dans `.env` |
| DoS | Requête interminable | `statement_timeout` au niveau du rôle, plafonds DuckDB | — |
| U | Connexion d'un rôle tiers | `REVOKE CONNECT FROM PUBLIC`, mots de passe par rôle (scram) | — |

## Risques résiduels

1. **Multi-tenant non isolé en base** : la RLS des tables de plateforme (migration 0330) retombe
   sur le tenant de l'instance quand `app.tenant_id` n'est pas posé ; une instance dédiée par
   organisation (D1, ADR 0037). Le multi-tenant réel exigerait de poser le tenant sur chaque
   transaction et de retirer ce repli.
2. **Runtime propriétaire des tables de collection** : RLS forcée (REV-455) ; hors `rls_scope`,
   import, export et `writer.collection` voient tout le tenant de l'instance, sans limite
   géographique ni masquage de colonnes (ces deux gardes restent celles du scope).
3. **Extensions : mode trusted sans sandbox** : une extension isolée (défaut) tourne en iframe
   (ADR 0031) ; une extension `trusted` s'exécute dans l'origine du shell (AUD-108, ADR 0013), sur
   décision de l'opérateur. La CSP `script-src` est l'union des origines de tous les tenants.
4. **Désactivation non instantanée** : un jeton OIDC d'un compte désactivé reste accepté jusqu'au
   tick suivant de la synchro (≤ ~60 s).
5. **DAST** : `scripts/ci/dast.sh` couvre les routes et la robustesse aux entrées en mode mock
   (job `stack-smoke`) ; la validation des jetons OIDC est attaquée chaque nuit par
   `scripts/ci/dast-oidc.sh` (jetons forgés puis schemathesis avec un vrai jeton Keycloak,
   REV-457) ; Traefik et ses en-têtes ne sont dans aucune des deux passes.
6. ~~Admin du realm `master` sans OTP imposé~~ : fermé par S02 (REV-414) — action requise
   CONFIGURE_TOTP sur `admin`, scripts par le client de service `geostudio-automation` ; reste
   la console `/auth/admin` exposée selon l'entrée réseau.
7. ~~Enregistrement dynamique de clients (DCR) ouvert~~ : fermé par défaut par S04 (REV-415,
   `deploy/keycloak/geostudio-realm.json:1487`). L'opt-in `KEYCLOAK_MCP_DCR_TRUSTED_HOSTS` le
   rouvre : un client `client_credentials` anonyme obtient alors un jeton `/mcp` de compte de
   service (`deploy/keycloak/README.md`) ; restent PKCE non imposé aux clients MCP enregistrés.
8. **`app.audit_maintenance` positionnable par le runtime** (rétention, effacement RGPD) : un
   attaquant maître du runtime peut réécrire l'audit dans sa transaction ; ancrage externe de la
   chaîne différé (SEC-15) : REV-416.
