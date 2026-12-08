# Runbook — monter de version une instance compose (production)

Cible : une instance installée par `scripts/install.sh` (overlay
`docker-compose.prod.yml`, images `ghcr.io/tlenenao/geostudio-*` épinglées
par `GEOSTUDIO_VERSION` dans `.env`). Pour Kubernetes, voir
[`2026-10-12-deploiement-kubernetes-helm.md`](2026-10-12-deploiement-kubernetes-helm.md)
(migrations en hook `pre-upgrade`).

La montée de version **coupe le service** quelques dizaines de secondes à
quelques minutes : le conteneur `core` applique `alembic upgrade head` avant
de servir. Une mise à jour sans interruption n'est pas outillée (AUD-033).

```bash
COMPOSE="docker compose"   # COMPOSE_FILE et COMPOSE_PROFILES viennent de .env (écrits par install.sh)
```

**Instance installée avant v0.4** : même procédure (§ 2), `upgrade.sh` seul — jamais un
`docker compose up -d` nu, qui recréerait Traefik sans ports. `.env` n'a ni `COMPOSE_FILE` ni
`COMPOSE_PROFILES` : `upgrade.sh` écrit le premier en mode Tailscale (seul mode de l'époque) et
déduit le second des capacités de `.env` (`CORE_EXPORT_ENABLED`, `CORE_APPEXPORT_ENABLED`,
`CORE_RASTER_ENABLED`/`CORE_TERRAIN3D_ENABLED`, `OTEL_EXPORTER_OTLP_ENDPOINT`, `CORE_ROUTING_URL`
sur valhalla) et des conteneurs à profil présents (TiTiler, qui tournait toujours, → `raster`).
Ensuite seulement, relancer `scripts/install.sh` pour changer d'entrée réseau
(`--remove-orphans` retire l'ancien tunnel) : il conserve les
plafonds mémoire d'un `.env` sans `GEOSTUDIO_SIZE` (seules les clés absentes reçoivent `mini`).

## 1. Avant

1. Lire `CHANGELOG.md` entre la version en place et la cible : ruptures, variables d'environnement
   nouvelles (à reporter dans `.env` depuis `.env.example`), migrations longues annoncées.
2. Noter la version en place : `grep ^GEOSTUDIO_VERSION= .env` (aussi dans le pied de page du shell
   et `GET /api/v1/me`).
3. **Mémoire** : les plafonds viennent du préréglage `GEOSTUDIO_SIZE` (`mini` = VM 8 Go, défaut ;
   `standard` = VM 16 Go), tables dans `deploy/sizing/presets.env`. Pour changer de préréglage,
   relancer `GEOSTUDIO_SIZE=<préréglage> ./scripts/install.sh` ; un réglage manuel survit à une
   relance du même préréglage, et un `.env` d'avant v0.4 (sans `GEOSTUDIO_SIZE`) garde ses plafonds.

## 2. Monter (depuis v0.2.0, D14)

```bash
git fetch --tags && git checkout vX.Y.Z
./scripts/upgrade.sh vX.Y.Z
```

`upgrade.sh` enchaîne : sauvegarde forcée (code 75 = archive locale écrite, envoi hors-site différé :
accepté) → compose épinglé par digest de vX.Y.Z + garde de version (`head -1
docker-compose.digests.yml` = `# geostudio-version: vX.Y.Z`) → signatures cosign (sauf
`GEOSTUDIO_VERIFY_SIGNATURES=0` persisté dans `.env`) → `pull` → `up -d --remove-orphans` → cœur
joignable → migrations à la tête → durcissement du realm Keycloak (TLS exigé, politique de mot de
passe, flux OTP admin, rôle `geostudio-admin` attribué aux sujets de `CORE_ADMIN_SUBS`, client
`geostudio-identity-sync`). Il s'arrête **sans rien changer** (`.env` et fichiers épinglés
restaurés) si la sauvegarde, l'épinglage, une signature ou le `pull` échoue. Codes : 0 vérifiée,
1 échec, 2 usage.

**Prérequis** : `jq` sur l'hôte (déjà exigé par `install.sh`) ; `upgrade.sh` le vérifie avant la
sauvegarde. Si le durcissement du realm échoue, la montée sort en 1 avec le marqueur
`.upgrade-in-progress` conservé : relancer la même commande (étapes idempotentes, pas de nouvelle
sauvegarde). Au prochain login, les admins de `CORE_ADMIN_SUBS` doivent configurer un OTP. Un sujet
introuvable dans Keycloak est signalé (`⚠ Rôle geostudio-admin non attribué…`) sans bloquer.

**Ne pas** faire `pull && up -d` à la main : `docker-compose.digests.yml` l'emporte sur
`GEOSTUDIO_VERSION`, les anciennes images resteraient en place sans erreur, et le realm ne serait
pas durci.

## 3. Vérifier

```bash
$COMPOSE ps                                   # tout `healthy`
$COMPOSE exec core alembic current            # = tête annoncée par la version cible
$COMPOSE logs --since 10m core worker | grep -iE 'error|traceback' || true
```

Puis dans le navigateur : connexion, catalogue, ouverture d'une carte et
d'une app ; le pied de page affiche la nouvelle version.

**Mot de passe Grafana** : `GRAFANA_ADMIN_PASSWORD` (généré par `install.sh`) n'agit qu'à la
création de la base Grafana ; sur un volume `otel-lgtm-data` existant, `admin/admin` reste en
vigueur. Le changer : `$COMPOSE exec otel-lgtm grafana cli --homepath /otel-lgtm/grafana admin reset-admin-password "$(grep '^GRAFANA_ADMIN_PASSWORD=' .env | cut -d= -f2-)"`.

Après une **restauration manuelle** suite à un échec, le marqueur `.upgrade-in-progress` reste (il
ferait traiter la relance comme une reprise) : `./scripts/upgrade.sh --abandon` le lève, avec les
`*.prev` périmés.

## 4. Revenir en arrière

Les images se rétrogradent, **le schéma de base non** : `core` a déjà appliqué
les migrations de la version cible et l'ancienne image ne connaît pas ces
révisions.

- **Chemin sûr** : (1) `git checkout <ancien tag>` : le compose doit correspondre aux images,
  sinon (compose v0.4 sur une image v0.2) `db-init` échoue (pas de `scripts/db_roles.py`) et
  l'instance reste arrêtée ; (2) remettre l'ancien `GEOSTUDIO_VERSION` dans `.env` ; (3) restaurer la
  sauvegarde prise par `upgrade.sh` selon
  [`2026-07-24-restauration-sauvegardes.md`](2026-07-24-restauration-sauvegardes.md)
  (perte des écritures faites depuis la montée) ; (4) depuis le checkout de la montée,
  `./scripts/upgrade.sh --abandon` : il lève le marqueur et, pour un retour vers v0.2/v0.3,
  **supprime la base `keycloak`** (sinon la montée suivante la croirait migrée et démarrerait Keycloak
  sur des comptes périmés ; à faire à la main si postgis ne tournait pas :
  `docker compose exec postgis psql -U gis -d postgres -c 'DROP DATABASE keycloak WITH (FORCE)'`).
- **Sans restauration** (seulement si toutes les migrations ajoutées ont un
  `downgrade()` et qu'aucune donnée n'a été écrite dans les nouvelles
  colonnes) : avant de changer l'image, avec la NOUVELLE image encore en place,
  `$COMPOSE exec core alembic downgrade <révision de l'ancienne version>`,
  puis remettre l'ancien tag et `$COMPOSE up -d`.
