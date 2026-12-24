# Récupération de l'OTP d'un administrateur (REV-454)

Le rôle `geostudio-admin` du realm `geostudio` impose un OTP à la connexion (sous-flux
`geostudio admin OTP`, posé par `ensure_admin_mfa_flow` dans `scripts/lib/common.sh`). Un
administrateur qui perd son appareil ne peut plus se connecter au shell, et s'il est le seul
administrateur, personne ne peut le débloquer depuis GeoStudio.

La voie de secours est le compte `admin` du realm `master` de Keycloak : il ne passe pas par
ce flux (son mot de passe est `KC_PASSWORD` dans `.env`, il n'a pas d'OTP imposé, cf. REV-414).
La procédure ci-dessous l'utilise par `kcadm.sh`, sans la console web. Elle vaut aussi pour un
compte non administrateur qui a configuré un OTP.

## 1. Vérifier l'identité

Par un canal déjà connu de l'organisation (rencontre, rappel au numéro de l'annuaire interne,
confirmation du responsable), au même niveau qu'à la création du compte
(`docs/securite/authentification-et-sessions.md`, « Perte de l'OTP »). Ne jamais réinitialiser
sur la seule foi d'un courriel ou d'un appel entrant.

## 2. Authentifier kcadm sur le realm master

Depuis le répertoire de l'installation (Docker Compose) :

```bash
docker compose exec -it keycloak /opt/keycloak/bin/kcadm.sh config credentials \
  --server http://localhost:8080/auth --realm master --user admin
```

kcadm demande le mot de passe (`KC_PASSWORD`) au terminal : ne jamais le passer en argument
(il serait visible dans `ps` et l'historique du shell). Les commandes suivantes réutilisent la
session tant que le conteneur `keycloak` n'est pas recréé. En Helm, même procédure avec
`kubectl exec -it <pod keycloak> -- /opt/keycloak/bin/kcadm.sh ...`.

## 3. Supprimer l'OTP et imposer un réenrôlement

```bash
KC="docker compose exec -T keycloak /opt/keycloak/bin/kcadm.sh"
# Identifiant interne du compte (remplacer <login>) :
$KC get users -r geostudio -q username=<login> -q exact=true --fields id,username
USER_ID=<id affiché>
# Identifiants du compte : repérer celui de type "otp" :
$KC get users/$USER_ID/credentials -r geostudio --fields id,type,userLabel
$KC delete users/$USER_ID/credentials/<id de l'identifiant otp> -r geostudio
# Réenrôlement imposé à la prochaine connexion :
$KC update users/$USER_ID -r geostudio -s 'requiredActions=["CONFIGURE_TOTP"]'
# Fermer les sessions ouvertes (un appareil volé ne garde pas la sienne) :
$KC create users/$USER_ID/logout -r geostudio
```

`requiredActions` remplace la liste existante : si le compte avait déjà une action requise
(`UPDATE_PASSWORD` par exemple), la lister aussi. Ne pas supprimer l'identifiant `password`.

## 4. Vérifier et consigner

- `$KC get users/$USER_ID/credentials -r geostudio --fields type` ne liste plus `otp` ;
  `$KC get users/$USER_ID -r geostudio --fields requiredActions` affiche `CONFIGURE_TOTP`.
- La personne se connecte : Keycloak demande le mot de passe puis affiche le QR code
  d'enrôlement ; le flux `geostudio admin OTP` refuse la connexion tant que l'OTP n'est pas
  configuré.
- Consigner la demande (qui, quand, vérification d'identité faite) dans le registre de
  l'organisation : les événements Keycloak sont éteints (`realm:eventsEnabled` = false,
  REV-430), aucune trace n'en reste côté Keycloak.

## Prévention

- Nommer au moins deux comptes `geostudio-admin` pour que GeoStudio reste administrable
  pendant la récupération. Le rôle `geostudio-admin` ne donne aucun droit dans Keycloak
  (rôle non composite dans `deploy/keycloak/geostudio-realm.json`) : seul le compte `admin`
  du realm `master` peut appliquer cette procédure.
- Conserver `KC_PASSWORD` (compte `admin` du realm `master`) dans le coffre de l'organisation,
  séparé des appareils OTP des administrateurs : c'est la seule voie de secours.
