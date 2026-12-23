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

`POST /realms/geostudio/clients-registrations/openid-connect` est ouvert
**volontairement** : c'est ce qui permet à un client MCP (Claude, un client
OAuth 2.1 + PKCE) de s'enregistrer seul. Un client ainsi créé reçoit
l'audience `geostudio-mcp` (jeton accepté par `/mcp`, refusé par l'API REST).

Il est cadré par la politique **Trusted Hosts** (anonyme) du realm :
`client-uris-must-match=true`, les `redirect_uris` demandées doivent pointer
un hôte de la liste (`localhost`, `127.0.0.1`, `claude.ai`) — vérifié contre
Keycloak 24.0.5 : `localhost` et `claude.ai` donnent 201, un hôte tiers 403.
S'ajoutent *Max Clients* (200) et *Consent Required*. Pour autoriser un autre
client MCP : *Realm settings → Client registration → Client registration
policies → Anonymous access policies → Trusted Hosts* (ou modifier
`geostudio-realm.json`). Comme pour tout réglage du realm, ce fichier ne
s'applique qu'à une installation neuve (cf. section précédente) : sur une
instance existante, ajouter la politique à la main dans la console.
