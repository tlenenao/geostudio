# ADR 0047 — Registre local d'extensions et signature des manifestes tiers

- Statut : **acceptée (2026-12-24, décision de Tanguy)**. Proposée le 2026-12-23. Les questions ouvertes sont
  tranchées en fin de document (« Questions tranchées »), ainsi que les précisions apportées à l'écriture de la spec
  `docs/superpowers/specs/2026-12-24-sp-registre-extensions-design.md`. Ne change aucun code par lui-même.
- Source : ADR 0042 § 8 (« place de marché ou registre public de composants », « signature des manifestes tiers »,
  renvoyés hors C0) ; tâche P09 du plan `docs/superpowers/plans/2026-12-22-post-nuit-consolidation-v1.md`.
- Complète l'ADR 0031 (sandbox, réseau, mode de confiance, SRI), dont les points 1 à 4 restent en vigueur, et
  l'ADR 0014 (signature des images). S'inscrit dans l'ADR 0037 (une instance = un tenant).

## Contexte

Une extension s'enregistre aujourd'hui par un manifeste JSON envoyé à `POST /v1/extensions` par un titulaire de
`admin.extensions.manage`. Le module JS reste **chez son auteur** : le navigateur de chaque utilisateur le
télécharge depuis `moduleUrl` (https imposé). Le SRI garantit que les octets sont ceux choisis par l'admin. Rien ne
dit **qui** les a produits. L'ADR 0042 a renvoyé « marché » et « signature » à plus tard ; cette étude dit ce qui
peut entrer dans la 1.x sans dépendance payante, sans service externe obligatoire et sans rompre le contrat v1.

## Constat vérifié dans le code (2026-12-23, branche `plan/C`)

- **Enregistrement** : `core/app/extensions/routes.py` (`register_extension`, `patch_extension`), modèle
  `ExtensionCreate` (`core/app/extensions/schemas.py`). Table `extensions`, clé `(id, tenant_id)`
  (`models.py`). Audit `extension.create|update|delete`.
- **Intégrité** : `Integrity` est obligatoire à la création et non effaçable au PATCH. Une empreinte de longueur
  invalide est refusée (`_check_sri_digest`), car le navigateur l'ignorerait en silence. Les lignes historiques
  sans SRI restent lisibles, mais ne peuvent ni être réactivées ni changer de module
  (`EXTENSION_INTEGRITY_REQUIRED`).
- **Chargement** : sandbox, `bridge.js` pose `script.integrity` (l. 110) ; mode de confiance, `LazyWcHost.tsx`
  appelle `ensureModuleLoaded(moduleUrl, …, integrity)`. Dans les deux cas, **le navigateur** vérifie le SRI, pas
  le cœur. Le cœur ne télécharge jamais le module.
- **Confiance** : `isolation: "trusted"` exige l'origine du module dans `CORE_EXTENSIONS_TRUSTED_ORIGINS`
  (réglage opérateur). La confiance porte donc sur une **origine**, pas sur un auteur ni sur un contenu.
- **CSP** : la CSP de `/sandbox/` admet en `script-src` l'origine du shell plus l'union des origines des extensions
  isolées (`core/app/security/traefik_render.py::_build_sandbox_csp`). Celle du shell admet `'self'` plus les
  origines des extensions de confiance (ADR 0013).
- **Crypto disponible** : `cryptography` (≥ 42, 50.0.1 installé) est déjà une dépendance de production du cœur
  (coffre de secrets SP-15e). Ed25519 y est disponible ; vérifié par un aller-retour signer/vérifier dans l'env du
  cœur. Aucune signature asymétrique n'existe aujourd'hui dans `core/app` (les webhooks signent en HMAC,
  `webhook_signing.py`).
- **Pas de registre** : aucun stockage de module côté instance, aucun index, aucune notion d'éditeur.

## Problèmes à résoudre

1. **Authenticité** : l'admin colle une URL et une empreinte. Une empreinte copiée depuis la page de l'auteur
   prouve seulement que l'admin a eu confiance dans cette page à ce moment-là.
2. **Disponibilité et vie privée** : chaque affichage d'un widget tiers fait appel à l'hôte de l'auteur, qui
   reçoit l'IP et le `Referer` de chaque utilisateur. Un hôte qui disparaît casse l'app. Une instance sans accès
   Internet (souveraineté, `CORE_EXTERNAL_BASEMAPS_ENABLED=false`) ne peut pas utiliser d'extension du tout.
3. **Distribution** : il n'y a aucun format pour livrer une extension autrement qu'en JSON écrit à la main.

Hors problème (confirmé) : le **confinement** d'un module hostile relève de la sandbox (ADR 0031) et ne change pas.
Une signature ne rend pas un module sûr : elle dit qui l'a publié.

## Options étudiées

### Registre

| Option | Ce que c'est | Pour | Contre |
|---|---|---|---|
| R0. Statu quo | URL distante + SRI | Rien à faire | Problèmes 2 et 3 entiers |
| R1. **Registre local de paquets** | L'admin téléverse un paquet (manifeste + module). Le cœur calcule le SRI, stocke le module dans l'objet S3 de l'instance, et le sert depuis une **origine dédiée** | Hors ligne possible ; plus d'appel tiers à l'exécution ; SRI calculé, jamais saisi | Une origine de plus à configurer ; servir du JS tiers |
| R2. Index distant fédéré (à la F-Droid) | L'instance lit un index JSON signé publié par un tiers | Découverte | Service externe ; politique de confiance d'un tiers ; inutile tant qu'il n'existe aucun éditeur |
| R3. Place de marché publique | Service central GeoStudio | — | Service à opérer, modération, coûts : contraire à « gratuit et fermé par défaut » |

**Point dur de R1 : l'origine qui sert le module.** Servir un module tiers depuis l'origine du shell le rendrait
chargeable par `script-src 'self'` dans le realm du shell : toute injection HTML deviendrait une exécution de script
avec le jeton OIDC. La sandbox ne protège que les modules chargés **dans la frame**. Le module doit donc venir d'une
origine **distincte** du shell (sous-domaine `ext.` derrière Traefik, ou point d'accès public du stockage objet),
fixée par l'opérateur. Sans cette origine, le registre est **éteint**. Contraintes de service : `Content-Type:
text/javascript`, `X-Content-Type-Options: nosniff`, `Access-Control-Allow-Origin: *` (la frame charge avec
`Origin: null`, ADR 0031), `Cache-Control: immutable` (chemin adressé par le contenu), aucun cookie.

### Signature

| Option | Vérification | Pour | Contre |
|---|---|---|---|
| S0. SRI seul | Navigateur | Existe | Intégrité sans authenticité |
| S1. **Ed25519 détachée, clés d'éditeur déclarées par l'opérateur** | Cœur, à l'écriture, avec `cryptography` (déjà présent) | Hors ligne ; ~30 lignes ; aucune dépendance ; même modèle que la confiance par origine | Gestion des clés à la main (rotation, révocation par retrait de la liste) |
| S2. Sigstore/cosign keyless (comme les images, ADR 0014) | `sigstore-python` | Identité OIDC de l'éditeur, journal de transparence | Dépendance de production nouvelle ; vérification hors ligne limitée ; identités GitHub/Google = services tiers |
| S3. Signature PGP | `gpg` | Connu | Outil lourd, mauvaise ergonomie, aucune bibliothèque déjà présente |

**Ce qui est signé.** Le manifeste canonique (JSON trié, sans espace, UTF-8), **SRI compris**. Le SRI couvre les
octets du module, la signature couvre le SRI : une seule signature couvre donc manifeste et module, sans signer de
binaire à part. La signature exclut les champs de l'instance (`enabled`, `composable`, `isolation`), qui ne sont pas
des décisions de l'éditeur.

**Où se vérifie la signature.** Dans le cœur, à l'enregistrement et à chaque PATCH qui change un champ signé.
Le navigateur continue de vérifier le SRI. Le cœur enregistre l'identifiant de la clé qui a vérifié. Le statut
« signé » est **recalculé à la lecture** contre la liste courante de l'opérateur, sur le patron
d'`effective_isolation` : une clé retirée rend aussitôt la ligne « non signée ».

## Décision (proposée le 2026-12-23, acceptée le 2026-12-24 avec les précisions de fin de document)

1. **R1 + S1**, publiés en préversion (`x-experimental`, comme `/v1/extensions*`, ADR 0030).
2. **Paquet** : `POST /v1/extensions/packages` (multipart) avec `manifest` (le JSON d'`ExtensionCreate`, sans
   `moduleUrl` ni `integrity`), `module` (un seul fichier JS, taille bornée, 2 Mio proposé) et `signature`
   (facultative, base64). Pas d'archive : pas de zip à décompresser, pas de bombe ni de traversée de chemin. Le cœur
   calcule `sha384`, stocke l'objet sous `extensions/<sha384 hex>.js`, et fixe `moduleUrl` et `integrity`.
   Le reste du chemin (`register_extension`, garde de confiance, audit, `capability_errors`) est **réutilisé tel
   quel**. Une extension v1 par URL distante reste valide sans changement.
3. **Réglages opérateur** (fermés par défaut, sans effet s'ils sont vides) :
   - `CORE_EXTENSIONS_REGISTRY_ORIGIN` : origine https distincte de celle du shell ; vide = registre éteint
     (`POST …/packages` renvoie 404). Le cœur refuse au démarrage une valeur égale à l'origine du shell.
   - `CORE_EXTENSIONS_PUBLISHER_KEYS` : liste `nom=clé publique Ed25519 base64`. Vide = aucune signature reconnue.
   - `CORE_EXTENSIONS_SIGNATURE_POLICY` : `off` (rien), `warn` (défaut : le statut est affiché, rien n'est
     refusé) ou `require` (une extension non signée ne peut être ni créée ni activée).
4. **Confiance in-DOM** : inchangée (origine dans `CORE_EXTENSIONS_TRUSTED_ORIGINS`). Le registre ne donne pas de
   droit à `trusted` : un module servi par l'origine du registre ne passe en confiance que si l'opérateur ajoute
   cette origine, ce qui revient à faire confiance à **tous** les paquets téléversés. Le guide le dit.
5. **Affichage** : l'admin des extensions et le panneau de montage `compose_ui` affichent « éditeur vérifié : <nom> »
   ou « non signé », à côté de « accessibilité non vérifiée » (ADR 0042 § 7).
6. **Outil d'éditeur** : un script (chemin précisé en fin de document : `core/scripts/sign_extension_package.py`) (génération de clé, signature), avec la même
   canonisation que le cœur et un test croisé. Pas de CLI publiée à part.
7. **Exclus** : R2 et R3 (aucun éditeur tiers n'existe ; à rouvrir quand il y en aura), S2 (dépendance nouvelle sans
   besoin démontré), quotas CPU/mémoire (ADR 0031 § 6), migration des lignes existantes vers le registre (l'admin
   re-téléverse s'il le souhaite).

## Conséquences

- **Contrat** : trois routes (`POST /v1/extensions/packages`, `GET /v1/extensions/modules/{name}` anonyme,
  `GET /v1/extensions/registry`), un champ `signature` en entrée et quatre réglages (dont `S3_EXTENSIONS_BUCKET`)
  ajoutés, aucun retrait. Le modèle de réponse gagne `publisher`
  (`string | null`) et `signed` (calculé). `/v1/extensions` reste alpha. À l'implémentation : régénérer l'OpenAPI et
  les types, inventorier la route (`docs/revue/inventaire-fonctionnalites.jsonl`), documenter les réglages dans
  `.env.example` et les câbler dans le compose **et** dans Helm (piège 2, `test_deployability.py`).
- **Migration** : trois colonnes nullables `extensions.publisher_key_id`, `extensions.signature` et
  `extensions.module_object_key` (précisées par la spec). Elles doivent être testées sur une base non vide dans
  les deux sens (piège 8).
- **Stockage** : un bucket dédié (précisé en fin de document) ; servi par l'origine dédiée (Traefik : routeur et en-têtes ;
  Helm : ingress dédié). Le balayage des orphelins S3 (`REV-268`) doit couvrir ce bucket.
- **CSP** : l'origine du registre entre dans `sandbox_script_hosts` comme toute origine d'extension isolée. Elle
  n'entre **jamais** dans la CSP du shell, sauf si l'opérateur la déclare de confiance (point 4).
- **Jumelles à garder** (piège 14) : enregistrement par URL et par paquet ; PATCH qui change le module (il passe
  par le paquet ou perd la signature) ; réactivation sous `require` ; montage `compose_ui` ; lecture anonyme
  `GET /extensions` (le statut signé y est exposé, jamais la clé).
- **Limites** : la signature prouve l'éditeur, pas l'innocuité. La révocation se fait en retirant une clé ; il n'y
  a pas de liste de révocation distribuée. La clé privée de l'éditeur est à sa charge.
- **Effort estimé** : M pour le cœur (route, stockage, vérification, réglages, tests), S pour le shell (badge,
  formulaire de téléversement), S pour le déploiement (origine dédiée Traefik et Helm).

## Questions tranchées (2026-12-24)

Tanguy a accepté l'ADR ; les quatre questions ouvertes ont été tranchées à l'écriture de la spec, avec le défaut
le plus sobre compatible avec les ADR 0014, 0031, 0037, 0040, 0042, 0043 et les arbitrages § 8 de la feuille de
route (« marketplace, sandbox dure, signature sigstore » restent différés : R2, R3 et S2 restent exclus).

1. **Lancer R1 + S1 en 1.x : oui**, en préversion (`x-experimental`), **éteint par défaut** : sans
   `CORE_EXTENSIONS_REGISTRY_ORIGIN`, le registre répond 404 ; sans `CORE_EXTENSIONS_PUBLISHER_KEYS`, aucune
   signature n'est reconnue. *Raison* : l'acceptation de l'ADR vaut lancement ; l'extinction par défaut garde le
   contrat « fermé et gratuit par défaut » et ne change rien aux instances existantes.
2. **Politique par défaut : `warn`.** *Raison* : aucun éditeur tiers n'existe ; `require` par défaut rendrait
   impossible la réactivation de toute extension existante (aucune n'est signée) et casserait les instances à la
   mise à jour. `require` reste un choix explicite de l'opérateur.
3. **Origine du registre : sous-domaine dédié derrière le reverse-proxy (Traefik en compose, Ingress en Helm),
   servi par le cœur** (route anonyme `GET /v1/extensions/modules/{sha384}.js`, lecture S3 côté cœur), **pas** le
   point d'accès public du stockage objet. *Raisons* : (a) aucun bucket en lecture anonyme (une politique publique
   sur MinIO exposerait plus que le seul préfixe voulu et ne se teste pas en CI) ; (b) les en-têtes imposés
   (`Content-Type`, `nosniff`, `Access-Control-Allow-Origin: *`, `Cache-Control: immutable`) sont posés par le cœur
   et vérifiés par pytest ; (c) même mécanisme en compose et en Helm. Le cœur étant aussi joignable sous l'origine
   du shell (`/api`), la route **refuse (404) toute requête dont l'en-tête `Host` n'est pas celui de l'origine du
   registre** : le module n'est jamais servi depuis l'origine du shell (point dur de R1).
4. **Pas de signature exigée pour `composable`** en plus de la politique globale. *Raisons* : un seul réglage de
   confiance à expliquer ; l'ADR 0043 § 2 exige déjà une liste blanche explicite de l'admin ; sous `require`, une
   extension non signée est de toute façon inactive, donc hors de `compose_ui`. Le panneau de montage affiche
   l'éditeur vérifié (point 5 de la décision).

### Précisions apportées par la spec (sans changer la décision)

- **Ce qui est signé** : le contexte `geostudio-extension-manifest-v1` suivi du JSON canonique (clés triées, sans
  espace, UTF-8) des champs `id, tag, label, props, events, actions, defaultSize, permissions, sdkVersion,
  integrity, connectHosts, imgHosts, capabilities`, **dans leur forme normalisée par le cœur** (valeurs par défaut
  remplies). `moduleUrl` est **exclu** en plus de `enabled`, `composable`, `isolation` : il dépend de l'instance
  (origine du registre) et l'intégrité couvre déjà les octets du module.
- **Signature aussi par URL** : `POST /v1/extensions` et `PATCH` acceptent un champ `signature` facultatif ; une
  extension hébergée chez son auteur peut donc être signée (sinon `require` interdirait toute extension par URL).
- **Identité de clé et rotation** : `CORE_EXTENSIONS_PUBLISHER_KEYS` accepte **plusieurs clés par éditeur**
  (`nom=clé,nom=clé2`). L'identifiant stocké est `nom/` suivi des 16 premiers caractères hexadécimaux du SHA-256 de
  la clé publique : la rotation consiste à ajouter la nouvelle clé, re-signer, puis retirer l'ancienne ; retirer une
  clé ne « blanchit » jamais les lignes signées par elle avec une autre clé du même éditeur.
- **Signature conservée** : la colonne `extensions.signature` garde la signature ; à chaque PATCH, elle est
  revérifiée contre l'état final (un manifeste renvoyé inchangé par l'éditeur JSON garde son statut).
- **Politiques** : `off` = la fonction est éteinte (une signature fournie est ignorée, rien n'est affiché ni
  exigé ; une signature déjà stockée reste revérifiée à chaque modification, pour ne jamais devenir périmée) ; `warn` = une
  signature fournie doit être valide (422 sinon), l'absence de signature est permise et affichée ; `require` = en
  plus, une extension non signée ne peut être ni créée, ni activée, et **une extension déjà active dont la clé est
  retirée est traitée comme désactivée à la lecture** (liste publique, CSP, catalogue de widgets, liste blanche
  `compose_ui`), sur le patron d'`effective_isolation`, sans réécriture en base. Sans cela, la révocation n'aurait
  aucun effet sous `require`.
- **Stockage** : un **bucket dédié** `geostudio-extensions` (`S3_EXTENSIONS_BUCKET`, sauvegardé), clé
  `{tenant_id}/{sha384 hex}.js`, plutôt qu'un préfixe d'un bucket existant : les buckets existants sont balayés
  clé entière par le ramasse-orphelins (REV-268) et `uploads` expire à 7 jours ; un préfixe étranger y serait
  supprimé. Le ramasse-orphelins couvre ce bucket.
- **Outil d'éditeur** : `core/scripts/sign_extension_package.py` (et non `scripts/extensions/`) : il importe la
  normalisation et la canonisation du cœur au lieu de les recopier (aucune dérive possible) ; il se lance comme
  `export_openapi.py` (`cd core && PYTHONPATH=. uv run python scripts/…`). Toujours pas de CLI publiée.
- **Aucun outil MCP nouveau** : l'enregistrement reste une action d'administration REST ; `compose_ui` expose
  seulement `publisher` dans chaque entrée `mounts`.
