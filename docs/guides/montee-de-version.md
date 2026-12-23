# Monter de version

GeoStudio se met à jour **depuis la v0.2.0 au moins** (D14) ; une version plus ancienne
(v0.0.x, v0.1.x) est refusée par `scripts/upgrade.sh`. Ce guide vise une instance Docker Compose
installée par `scripts/install.sh`. Pour Kubernetes, voir le
[runbook Helm](https://github.com/tlenenao/geostudio/blob/main/docs/runbooks/2026-10-12-deploiement-kubernetes-helm.md).

La montée **coupe le service** quelques dizaines de secondes à quelques minutes : le cœur applique
les migrations de base avant de servir. Il n'y a pas de mise à jour sans interruption.

## Avant

1. Lire le [`CHANGELOG.md`](https://github.com/tlenenao/geostudio/blob/main/CHANGELOG.md) entre la
   version en place et la cible : ruptures, variables d'environnement nouvelles (à reporter dans
   `.env` depuis `.env.example`), migrations longues annoncées.
2. Noter la version en place :

```bash
grep ^GEOSTUDIO_VERSION= .env
```

3. Avoir `jq` sur l'hôte : `upgrade.sh` le vérifie avant la sauvegarde.

## Monter

Lancer le script **depuis le checkout de la version cible** :

```bash
git fetch --tags && git checkout vX.Y.Z
./scripts/upgrade.sh vX.Y.Z
```

Le script enchaîne :

1. une **sauvegarde forcée** avant toute modification. Le code 75 signifie que l'archive locale est
   écrite et que l'envoi hors-site est différé : c'est accepté. Toute autre erreur annule la montée,
   rien n'a changé ;
2. l'épinglage des images **par digest** (`docker-compose.digests.yml`) et une garde de version
   (la première ligne du fichier doit être `# geostudio-version: vX.Y.Z`) ;
3. la **vérification des signatures cosign** (désactivable par `GEOSTUDIO_VERIFY_SIGNATURES=0`
   persisté dans `.env`) ;
4. `docker compose pull`, puis `docker compose up -d --remove-orphans` ;
5. l'attente du cœur (`GEOSTUDIO_WAIT_TRIES`, 60 essais de 5 s par défaut) et le contrôle que les
   migrations sont à la tête ;
6. le durcissement du realm Keycloak (TLS exigé, politique de mot de passe, OTP admin, client de
   synchronisation). Au prochain login, les administrateurs de `CORE_ADMIN_SUBS` doivent configurer
   un OTP.

Si la sauvegarde, l'épinglage, une signature ou le `pull` échoue, le script s'arrête en
restaurant `.env` et les fichiers épinglés. Codes de sortie : 0 montée vérifiée, 1 échec, 2 usage.

Options, toutes par variable d'environnement sauf `--abandon` :

| Option | Effet |
|---|---|
| `GEOSTUDIO_ALLOW_UNPINNED=1` | version sans Release GitHub (`edge`) : images tirées par tag, sans digests |
| `GEOSTUDIO_ALLOW_UNSIGNED_DIGESTS=1` | release postérieure à v0.6.0 dont le compose épinglé n'a pas de bundle cosign (refusée sinon : rétrogradation possible) |
| `GEOSTUDIO_ALLOW_DOWNGRADE=1` | autorise une version cible plus ancienne que la version en place (refusée par défaut : une migration appliquée ne se défait pas) |
| `GEOSTUDIO_WAIT_TRIES` | nombre d'essais de 5 s pour l'attente du cœur (60 par défaut) |
| `--abandon` | lève le marqueur d'une montée interrompue, après une restauration manuelle |

**Montée interrompue** : le script laisse un marqueur `.upgrade-in-progress`. Relancer la même
commande reprend la montée sans nouvelle sauvegarde (les étapes sont idempotentes).

**Instance installée avant v0.4** : même procédure, `upgrade.sh` seul. Il écrit `COMPOSE_FILE`
(mode Tailscale, seul mode de l'époque) et déduit `COMPOSE_PROFILES` de `.env` et des conteneurs.
Ne jamais lancer un `docker compose up -d` nu.

**Ne pas** faire `pull && up -d` à la main : `docker-compose.digests.yml` l'emporte sur
`GEOSTUDIO_VERSION`, les anciennes images resteraient en place sans erreur et le realm ne serait pas
durci.

## Vérifier

```bash
docker compose ps
docker compose exec core alembic current
docker compose logs --since 10m core worker | grep -iE 'error|traceback' || true
```

Tous les services doivent être `healthy`, `alembic current` doit afficher `(head)`. Puis dans le
navigateur : connexion, catalogue, ouverture d'une carte et d'une app ; le pied de page affiche la
nouvelle version.

## En cas d'échec

Les images se rétrogradent, **le schéma de base non** : le cœur a déjà appliqué les migrations de la
version cible. Il n'y a aucun retour arrière automatique après le redémarrage. Chemin sûr :

1. `git checkout <ancien tag>` : le compose doit correspondre aux images ;
2. remettre l'ancien `GEOSTUDIO_VERSION` dans `.env` ;
3. restaurer la sauvegarde prise par `upgrade.sh`
   ([runbook de restauration](https://github.com/tlenenao/geostudio/blob/main/docs/runbooks/2026-07-24-restauration-sauvegardes.md) ;
   les écritures faites depuis la montée sont perdues) ;
4. depuis le checkout de la montée, lever le marqueur :

```bash
./scripts/upgrade.sh --abandon
```

Pour un retour vers une v0.2 ou v0.3, `--abandon` supprime aussi la base `keycloak` créée par la
montée (seulement si `gis` porte encore le realm), sans quoi la montée suivante partirait sur des
comptes périmés.

Le détail complet est dans le
[runbook de montée de version](https://github.com/tlenenao/geostudio/blob/main/docs/runbooks/2026-10-17-montee-de-version.md).
