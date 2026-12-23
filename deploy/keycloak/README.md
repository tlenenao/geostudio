# Realm Keycloak GeoStudio

`geostudio-realm.json` est le realm exporté que `docker compose` importe au
démarrage de Keycloak (`kc.sh start --import-realm`,
`docker-compose.yml`/`docker-compose.prod.yml`).

## Realm livré et utilisateurs de dev (v0.4)

Le realm livré (prod **et** dev) est le realm durci (SEC-08) : `sslRequired: external`
(HTTP accepté depuis localhost et les réseaux privés, donc `http://localhost:8180` et
l'e2e-oidc ne changent pas), politique de mot de passe ASVS V6.2 (15 à 128 caractères,
sans règle de composition, différent du nom et du courriel, historique de 3, hors liste
`password-blacklists/geostudio-passwords.txt`), clé de signature RSA 4096, flux
`direct grant` (ROPC) coupé sur `geostudio-shell`, et flux navigateur
`geostudio browser` : le sous-flux `geostudio admin OTP` exige l'OTP à tout porteur du
rôle realm `geostudio-admin`.

Les comptes de démonstration `alice`/`bob` (`Demo1234!`, Créateur, sans
`geostudio-admin`) vivent dans `geostudio-users-0.json`, rattaché au realm `geostudio`
par Keycloak à l'import. Leurs mots de passe y sont fournis hachés (pbkdf2-sha256) : un mot de passe en clair de 9
caractères ferait échouer l'import sous la politique de longueur minimale (vérifié sur 26.8.2). Ce fichier n'est monté que par `docker-compose.yml` (dev) et le
drill de restauration, jamais par `docker-compose.prod.yml`. Aucune adaptation de
l'e2e-oidc ni de `scripts/replay/` (ils utilisent le compose de base).

## Durcissement S02 (REV-414, REV-418, REV-425)

- **Liste de mots de passe refusés** : `password-blacklists/geostudio-passwords.txt`, montée
  dans `/opt/keycloak/data/password-blacklists/` par chaque compose (base, prod, drill) ;
  Keycloak refuse une politique `passwordBlacklist` dont le fichier manque. Contenu, en
  minuscules : les 10 000 mots de passe les plus courants et les mots de passe de 15 caractères
  ou plus de la liste xato-net d'un million (SecLists, licence MIT, Daniel Miessler), plus
  quelques mots propres à GeoStudio. Les mots de passe existants ne sont pas revérifiés : la
  politique s'applique au prochain changement.
- **Compte `admin` du realm master** : l'installeur crée le client de service
  `geostudio-automation` (rôle `admin` du realm master, secret `KC_AUTOMATION_CLIENT_SECRET`
  de `.env`) puis impose l'action requise CONFIGURE_TOTP à `admin`. Dès lors, le grant mot de
  passe d'`admin` est refusé (« Account is not fully set up ») : configurer l'OTP à la
  prochaine connexion à la console. install.sh, upgrade.sh, la sauvegarde et
  `scripts/ci/cold-install.sh` passent par le client de service.
- **Clé de signature RSA 4096** : sur une instance existante, `rsa-4096-generated`
  (priorité 200) est ajoutée et signe les nouveaux jetons ; l'ancienne `rsa-generated`
  (2048) continue de vérifier les jetons en cours. Après la durée de vie d'une session
  (10 h par défaut), la désactiver : console, Realm settings > Keys > Providers.

## Clients et jetons (S03, REV-421)

- **Redirections exactes** : `geostudio-shell` n'accepte que `https://HOST/` (redirection et retour
  de déconnexion, `http://localhost:8300/` en dev) ; le shell revient toujours sur la racine
  (`VITE_OIDC_REDIRECT_URI`), la route demandée voyage dans l'état OIDC.
- **ROPC coupé** sur tous les clients du realm `geostudio`, `admin-cli` compris (l'administration
  passe par le realm master).
- **Rotation des refresh** : `revokeRefreshToken`, `refreshTokenMaxReuse: 0`. Vérifié sur 26.8.2 :
  deux onglets d'une même session SSO renouvellent chacun leur chaîne sans se gêner ; un refresh
  rejoué est refusé et révoque la session du client (tous les onglets), la session SSO reste et le
  shell se reconnecte par redirection sans saisie.
- **Sessions hors ligne** bornées à 60 jours (`offlineSessionMaxLifespanEnabled`).
- **Portée minimale** : `fullScopeAllowed` faux sur les clients `geostudio-*` (aucun rôle du realm
  dans le jeton du shell, le cœur ne les lit pas) ; scopes optionnels du shell réduits à
  `geostudio-mcp-audience` et `mcp:write`.
- **Instance existante** : `install.sh` et `upgrade.sh` réappliquent ces réglages
  (`sync_realm_hardening`, `sync_shell_client`). `upgrade.sh` lit l'hôte dans
  `GEOSTUDIO_PUBLIC_HOST` (`.env`) ; absent, les redirections ne sont pas resserrées (avertissement)
  et il faut relancer `scripts/install.sh`.

## Second facteur (S05, REV-419)

- **Par rôle** : l'OTP est exigé de tout porteur du rôle realm `geostudio-mfa-required`,
  attribué directement, par un groupe ou inclus dans un rôle composite (vérifié sur 26.8.2) ;
  `geostudio-admin` l'inclut. Pour l'imposer à tous : l'ajouter aux composites de
  `default-roles-geostudio`. Les autres comptes peuvent configurer l'OTP eux-mêmes (console de
  compte, *Signing in*) : il leur est alors demandé à chaque connexion.
- **Lu par le cœur** : le formulaire OTP porte la référence `otp`, que le mappeur `amr` du scope
  `acr` met dans chaque jeton (reprise de session SSO et refresh compris). Le cœur refuse tout
  administrateur (y compris promu par l'API, sans le rôle Keycloak, et tout rôle sur mesure portant
  un privilège `admin.*`, `settings.instance.manage` ou `compliance.manage`) dont le jeton ne la
  porte pas :
  `403 second_factor_required`, sur l'API et sur `/mcp`. `acr` n'est pas utilisé : sans niveaux
  LoA, Keycloak le fixe à 1 (0 sur reprise SSO) quelle que soit la méthode.
- **Enrôlement** : le jeton de la connexion où l'OTP est configuré ne le prouve pas encore ; le
  shell force alors une connexion complète (mot de passe puis code), au plus une fois par
  5 minutes. Un administrateur sans OTP configuré le configure dans sa console de compte.
- **Fenêtre** : `otpPolicyLookAheadWindow: 0`, seul le code de la fenêtre courante est accepté.
- **Fédération** : un administrateur connecté par un fournisseur externe n'a pas d'`amr` `otp` ;
  lui imposer l'OTP Keycloak par le flux *post broker login*.
- **Instance existante** : `install.sh` et `upgrade.sh` créent le rôle, basculent les deux
  conditions de rôle dessus, posent la référence et le mappeur (`ensure_mfa_role_and_amr`).

## `bruteForceProtected` ne se propage pas à une instance déjà déployée

`--import-realm` **n'importe le realm que s'il est absent** — c'est un
import, pas une synchronisation. Sur une instance déjà démarrée une
première fois, le realm vit dans le volume Docker persistant
`keycloak-data` (`docker-compose.yml`) : modifier `geostudio-realm.json`
dans le dépôt (par exemple activer `bruteForceProtected`, SP-42) et
redémarrer les conteneurs ne change **rien** au realm déjà importé. Seule
une installation neuve (volume `keycloak-data` pas encore créé) reçoit la
valeur à jour du fichier.

Sur une instance existante, activer la protection anti-bourrage
d'identifiants (Brute Force Detection) après coup demande une action
manuelle — l'une des deux :

1. **Console d'administration Keycloak** (le plus simple, aucun
   redémarrage) : realm `geostudio` → *Realm settings* → onglet
   *Security defenses* → sous-onglet *Brute force detection* → activer
   *Enabled*. Les seuils par défaut de ce dépôt
   (`failureFactor: 30`, `maxFailureWaitSeconds: 900`,
   `minimumQuickLoginWaitSeconds: 60`, `waitIncrementSeconds: 60`,
   `quickLoginCheckMilliSeconds: 1000`, `maxDeltaTimeSeconds: 43200`) sont
   les valeurs par défaut de Keycloak lui-même — les reproduire à la main
   si on veut retrouver exactement ce réglage plutôt qu'une politique plus
   ou moins agressive.
2. **Réimporter le realm** : `kc.sh import --file
   /opt/keycloak/data/import/geostudio-realm.json --override true` (ou
   supprimer/recréer le volume `keycloak-data` avant un premier démarrage,
   perte de tout réglage fait à la main entre-temps — clients OIDC ajoutés
   manuellement, utilisateurs Keycloak locaux, etc. — à ne faire qu'en toute
   connaissance de cause).

Cette classe d'écart (« livré + testé ≠ câblé sur une instance déjà en
production ») est documentée pour ce dépôt dans `CLAUDE.md`, piège n°2.

Voir aussi le runbook
[`docs/runbooks/2026-09-05-activer-brute-force-protection-keycloak-existant.md`](../../docs/runbooks/2026-09-05-activer-brute-force-protection-keycloak-existant.md).

## Enregistrement dynamique de clients (DCR) : surface d'onboarding MCP

`POST /realms/geostudio/clients-registrations/openid-connect` est **fermé par
défaut** (REV-415) : la politique anonyme **Trusted Hosts** n'a aucun hôte de
confiance et exige que l'hôte émetteur en soit un, Keycloak répond donc 403
(« Host not trusted ») à toute demande anonyme. `install.sh` et `upgrade.sh`
réalignent cette politique à chaque passage (`sync_mcp_dcr_policy`,
`scripts/lib/common.sh`) et la recréent si elle a été supprimée : une
ouverture faite à la main dans la console est donc annulée à la montée
suivante, seule la variable ci-dessous la rend durable.

Pourquoi : ouvert, n'importe qui sur Internet peut enregistrer un client
**sans `redirect_uri`** et de type `client_credentials` (le filtre d'hôte ne
porte que sur les URI présentes), puis obtenir un jeton d'audience
`geostudio-mcp` pour le compte de service de ce client — vérifié sur
Keycloak 26.8.2. `/mcp` l'accepte et crée l'utilisateur correspondant dans
l'organisation par défaut, qui voit alors ce qu'un utilisateur authentifié
voit.

Pour connecter un client MCP, au choix :

1. **Recommandé** : créer le client à la main (console → *Clients → Create
   client*, client public + PKCE ou confidentiel, `redirect_uri` exacte du
   client MCP, scope optionnel `mcp:write` si l'écriture est voulue) et saisir
   son identifiant dans le client MCP (Claude : réglages avancés du
   connecteur). Aucun DCR n'est nécessaire.
2. **Jeton d'accès initial** : *Realm settings → Client registration →
   Initial access token* ; le client MCP s'enregistre avec ce jeton (politiques
   *authenticated*), le DCR anonyme reste fermé.
3. **Opt-in anonyme** : `KEYCLOAK_MCP_DCR_TRUSTED_HOSTS=claude.ai,localhost`
   dans `.env`, puis relancer `scripts/upgrade.sh` (ou `install.sh`). Seules
   les `redirect_uris` vers ces hôtes passent, l'hôte émetteur n'est plus
   vérifié (les clients MCP appellent depuis des IP arbitraires), *Max
   Clients* (200) et *Consent Required* restent en place. **Le risque
   ci-dessus (client `client_credentials` anonyme) est alors accepté** : à
   réserver à une instance dont l'organisation par défaut ne contient rien de
   lisible par tout utilisateur authentifié.
