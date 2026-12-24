# Authentification et sessions

> REV-420, ASVS V6.1, V6.4, V7.1, V7.3, V7.6. État du code et du realm livré
> (`deploy/keycloak/geostudio-realm.json`) au 2026-12-23. Chaque valeur notée `realm:…` = N ou
> `app.module.NOM` = N est relue par `core/tests/test_asvs_documents.py` : un réglage changé sans
> ce document fait échouer la CI.

Le cœur ne voit jamais de mot de passe : l'identité des personnes est déléguée à Keycloak (OIDC,
realm `geostudio`). Le cœur vérifie des jetons et relit à chaque requête l'état du compte local
(`is_active`), son rôle et ses partages.

## Voies d'authentification

Les noms entre crochets sont les schémas de sécurité publiés par `core/openapi.json`.

| Voie | Qui | Preuve présentée | Durée de vie | Force et limites | Code |
|---|---|---|---|---|---|
| Jeton OIDC [`bearerAuth`] | personne connectée au shell | JWT RS256 signé par Keycloak, `aud` et `iss` vérifiés | 5 min (`realm:accessTokenLifespan` = 300) | mot de passe + OTP pour les administrateurs (flux `geostudio admin OTP`) ; jeton accepté jusqu'à son expiration même après déconnexion (REV-423) | `core/app/auth/dependency.py` |
| Clé d'API [`bearerAuth`] | script ou service agissant pour son créateur | `gsk_…` (256 bits aléatoires), seule l'empreinte SHA-256 est stockée | 1 à 365 jours (`app.apikeys.service.MAX_LIFETIME_DAYS` = 365), révocable | mêmes rôle et partages que le créateur, relus à chaque requête ; portée de privilèges et lecture seule optionnelles ; interdite sur la gestion des clés, l'effacement, les liens de partage et les rôles (`forbid_api_key`) | `core/app/apikeys/service.py` |
| Jeton d'export [`bearerAuth`] | moteur de rendu PDF/PNG interne | JWT HS256 signé par le cœur, lié à un job, un item et un utilisateur | 3 min (`app.auth.export_tokens.EXPORT_TOKEN_TTL_S` = 180) | lecture seule (GET ou POST marqué `read_post`) ; refusé si le compte est désactivé | `core/app/auth/export_tokens.py` |
| Jeton MCP | agent IA, copilote | JWT RS256 Keycloak avec l'audience `CORE_MCP_AUDIENCE`, distincte de celle de l'API REST | celle du jeton OIDC | un jeton REST n'est jamais valide sur `/mcp` et inversement | `core/app/mcp/auth.py` |
| Lien de partage [`shareLinkToken`] | invité anonyme | JWT HS256 en en-tête `X-Share-Link-Token`, ligne `share_link` relue | au plus 30 jours (`app.sharing.share_links._MAX_TTL_SECONDS` = 2592000) | porteur : quiconque détient le lien lit ce qui est partagé ; révocable, révoqué à la désactivation du créateur ; budget du limiteur par IP | `core/app/configs/guest_access.py` |
| Session d'outils d'administration [`adminSession`] | administrateur ouvrant TiTiler ou Grafana | cookie `gs_admin_session` (HttpOnly, Secure, SameSite=Strict, chemin `/admin`) obtenu par un jeton de lancement d'une minute | 30 min (`app.admin_tools.tokens._SESSION_TTL_SECONDS` = 1800) | privilège `settings.instance.manage` relu à chaque sous-requête par le forwardAuth Traefik | `core/app/admin_tools/routes.py` |
| Jeton de déclenchement de pipeline [`pipelineTriggerToken`] | CI, capteur | secret porteur propre à un pipeline, stocké haché | jusqu'à révocation | une seule route (`POST /v1/pipelines/{item_id}/trigger`), budget propre du limiteur | `core/app/pipelines/routes.py` |
| Soumission publique | public anonyme d'un formulaire de collecte | preuve de travail et budget par IP | — | aucune identité : ne crée que des entrées dans la collection visée | `core/app/public_submit/routes.py` |

Le mode `CORE_AUTH_MODE=mock` (tout jeton vaut un administrateur fictif) est refusé hors
développement au démarrage (`reject_mock_outside_development`, `core/app/auth/dependency.py`).

## Durées de vie et délais

| Réglage | Valeur livrée | Justification |
|---|---|---|
| Jeton d'accès | `realm:accessTokenLifespan` = 300 (5 min) | court : borne la fenêtre d'un jeton volé ou d'une déconnexion non propagée au cœur (REV-423) |
| Inactivité de la session SSO | `realm:ssoSessionIdleTimeout` = 1800 (30 min) | NIST SP 800-63B, AAL2 : réauthentification après au plus 30 min d'inactivité (rév. 3), 1 h (rév. 4) |
| Durée absolue de la session SSO | `realm:ssoSessionMaxLifespan` = 36000 (10 h) | NIST SP 800-63B, AAL2 : au plus 12 h (rév. 3), 24 h (rév. 4) ; couvre une journée de travail |
| « Se souvenir de moi » | `realm:rememberMe` = false | aucune session prolongée |
| Session hors ligne (refresh token `offline_access`) | `realm:offlineSessionIdleTimeout` = 2592000 (30 j), durée maximale `realm:offlineSessionMaxLifespan` = 5184000 (60 j, `realm:offlineSessionMaxLifespanEnabled` = true) | aucun client du produit ne demande `offline_access` ; bornée (REV-421 fermé) |
| Rotation des refresh tokens | `realm:revokeRefreshToken` = true, `realm:refreshTokenMaxReuse` = 0 | usage unique : un refresh rejoué est refusé (REV-421 fermé) |
| Code d'autorisation | `realm:accessCodeLifespan` = 60 | défaut Keycloak |
| Jeton d'action émis par un administrateur (courriel « définir le mot de passe ») | `realm:actionTokenGeneratedByAdminLifespan` = 43200 (12 h) | défaut Keycloak, jugé long (écart V6.4.1, REV-420) |
| Jeton d'action émis par l'utilisateur | `realm:actionTokenGeneratedByUserLifespan` = 300 | défaut Keycloak |

Coordination (V7.1.3) : le shell n'a pas de session propre. Il tient le jeton d'accès en mémoire
(`shell/src/auth/OidcAuthProvider.tsx`, jamais dans `localStorage`) et le renouvelle auprès de
Keycloak tant que la session SSO vit : la session SSO borne donc la session applicative. Le cœur
n'a pas d'état de session : il revalide le jeton à chaque requête et relit `is_active`. Un compte
désactivé dans Keycloak est désactivé dans le cœur par la synchronisation périodique
(`core/app/compliance/identity_sync.py`, chaque minute) ; ses clés d'API, liens de partage,
jetons de webhook et sessions d'outils tombent avec lui.

## Sessions simultanées

Aucune limite du nombre de sessions par compte (le realm n'emploie pas l'authentificateur
« User session count limiter »). Décision : un même utilisateur travaille couramment depuis un
poste et un terminal de collecte terrain ; une limite casserait ce parcours sans gain sur une
instance dédiée à une organisation. Conduite :

- l'utilisateur voit et ferme ses sessions dans la console de compte Keycloak
  (`/realms/geostudio/account`, rubrique « Appareils ») ;
- l'administrateur ferme toutes les sessions d'un compte dans la console d'administration
  (Utilisateurs → compte → Sessions → Se déconnecter) ou désactive le compte ;
- le shell n'affiche pas les sessions actives (écart V7.5.2, REV-420).

## Réinitialisation et perte du second facteur

Inscription : fermée (`realm:registrationAllowed` = false) ; les comptes sont créés par un
administrateur, qui connaît donc la personne. Réinitialisation en libre-service : fermée
(`realm:resetPasswordAllowed` = false).

**Mot de passe oublié** — l'administrateur :

1. vérifie l'identité par un canal déjà connu de l'organisation (rencontre, rappel au numéro de
   l'annuaire interne, confirmation du responsable), au même niveau qu'à la création du compte ;
2. dans la console d'administration, Utilisateurs → compte → Identifiants → « Réinitialiser le mot
   de passe » avec l'option **Temporaire** active (changement imposé à la connexion suivante), ou
   « Envoyer un courriel d'actions » avec `UPDATE_PASSWORD` ;
3. ferme les sessions ouvertes du compte ;
4. consigne la demande dans le registre de l'organisation (les événements Keycloak, activés
   90 jours par `realm:eventsEnabled` = true et `realm:adminEventsEnabled` = true, ne gardent
   pas le motif de la demande, REV-430).

**Perte de l'OTP** (V6.4.4) — même vérification d'identité (étape 1), puis : Identifiants →
supprimer l'identifiant OTP, ajouter l'action requise `CONFIGURE_TOTP`, fermer les sessions,
consigner. La personne réenrôle un OTP à la connexion suivante ; pour un administrateur, le flux
`geostudio admin OTP` refuse la connexion tant que l'OTP n'est pas configuré. Commandes `kcadm`
pas à pas, y compris quand le seul administrateur est bloqué :
`docs/runbooks/2026-12-23-recuperation-otp-administrateur.md`.

Le mot de passe initial de l'administrateur Keycloak est tiré par `openssl rand`
(`scripts/lib/common.sh`). Les mots de passe suivent la politique du realm (12 caractères,
classes, historique de 3 ; durcissement suivi par REV-418).

## Renouvellement silencieux

Le shell renouvelle le jeton d'accès sans interaction avant son expiration (renouvellement
automatique d'oidc-client-ts) et une seconde fois sur une réponse 401 (`renewToken`,
`shell/src/App.tsx`). Ce renouvellement échoue dès que la session SSO a expiré (inactivité ou
durée absolue) : l'utilisateur est alors renvoyé vers la page de connexion Keycloak. Le shell
redirige automatiquement une personne non connectée vers Keycloak
(`shell/src/auth/RequireAuth.tsx`) : si une session SSO vit déjà, la session applicative est
créée sans nouvelle saisie ; c'est le comportement attendu d'un SSO d'organisation, mais il ne
satisfait pas V7.6.2 (consentement explicite) — écart suivi par REV-420.

La déconnexion (`signOut`) purge l'historique local et la file hors ligne vide, puis appelle la
déconnexion Keycloak, qui ferme la session SSO ; le jeton d'accès déjà émis reste accepté par le
cœur jusqu'à son expiration (≤ 5 min, REV-423).

## Anti-bourrage et verrouillage

Deux couches, indépendantes :

| Couche | Réglage | Effet |
|---|---|---|
| Keycloak, par compte | `realm:bruteForceProtected` = true, `realm:failureFactor` = 30, `realm:waitIncrementSeconds` = 60, `realm:maxFailureWaitSeconds` = 900, `realm:permanentLockout` = false | après 30 échecs, verrouillage temporaire croissant d'une minute, plafonné à 15 min ; jamais permanent |
| Keycloak, connexions rapides | `realm:quickLoginCheckMilliSeconds` = 1000, `realm:minimumQuickLoginWaitSeconds` = 60 | deux essais à moins d'une seconde d'intervalle imposent une minute d'attente |
| Traefik, par IP | moyenne 100 requêtes/s, rafale 200 (`docker-compose.prod.yml`) | freine un bourrage réparti sur de nombreux comptes depuis une même source |

Verrouillage malveillant (un tiers qui bloque un compte en échouant volontairement) : le
verrouillage étant temporaire et plafonné à 15 min, le compte se débloque seul ; l'administrateur
peut le débloquer à la main (Utilisateurs → compte → « Débloquer »). Le seuil de 30 échecs est
volontairement haut pour rendre ce blocage coûteux ; le limiteur Traefik borne le débit d'un
attaquant isolé. Une instance déjà déployée ne reçoit pas un changement de ces réglages par
réimport du realm : voir `deploy/keycloak/README.md`.

## Écarts restants (REV-420)

- V6.4.1 : jeton d'action d'administrateur valable 12 h ; aucun mot de passe initial temporaire
  imposé par la configuration (c'est une option de la procédure ci-dessus).
- V7.4.3 : fermeture des autres sessions après changement d'OTP non prouvée.
- V7.5.1 : changement de courriel et d'OTP sans réauthentification récente réglée.
- V7.5.2 : pas de vue des sessions dans le shell.
- V7.6.1 : cycle de vie SSO ↔ shell non testé de bout en bout.
- V7.6.2 : session applicative créée sans action explicite quand une session SSO existe.
