# Déployer GeoStudio

Quatre cibles, toutes à partir des **images publiées** `ghcr.io/tlenenao/geostudio-*`
(pas de build sur l'hôte). Le tag est toujours explicite : `GEOSTUDIO_VERSION` est
**obligatoire** dans `.env` (le compose de production refuse de démarrer sans, il n'y
a plus de repli sur `latest`).

| Cible | Point d'entrée | Quand |
|---|---|---|
| Docker Compose sur un hôte | `scripts/install.sh` (installeur guidé) | une VM ou un serveur, le cas courant |
| Proxmox | [`deploy/proxmox/README.md`](../../deploy/proxmox/README.md) | VM provisionnée par OpenTofu + Ansible |
| Oracle Cloud (Ampere A1, arm64, tier gratuit) | [`deploy/oci/README.md`](../../deploy/oci/README.md) | cloud, arm64 |
| Kubernetes | [runbook Helm](../runbooks/2026-10-12-deploiement-kubernetes-helm.md) (chart `deploy/helm/geostudio`) | cluster existant |

## Compose (cas général)

```bash
git clone https://github.com/tlenenao/geostudio && cd geostudio
git checkout vX.Y.Z                 # le dépôt et les images doivent porter la même version
./scripts/install.sh                # génère .env et les secrets, pose GEOSTUDIO_VERSION, démarre
```

L'installeur : génère les secrets forts (dont la clé du coffre), configure
Keycloak (realm, URI de redirection à l'hôte public), peut activer les profils
optionnels (`export`, `appexport`, `observability`), le tunnel Tailscale Funnel (**requis par l'installeur actuel**, clé `TS_AUTHKEY` ; les modes DNS + ACME et reverse-proxy existant arrivent en v0.4) et
les **sauvegardes chiffrées** planifiées. Variables non interactives :
`INSTALL_YES=1`, `INSTALL_PROFILES`, `INSTALL_SEED_DEMO`, `INSTALL_CORE_ETL_ENABLED`,
`INSTALL_ADMIN_EMAIL`, `GEOSTUDIO_PUBLIC_HOST`, `GEOSTUDIO_S3_PUBLIC_HOST`, `GEOSTUDIO_VERSION`,
`TS_AUTHKEY` (Tailscale) et `BACKUP_S3_ENDPOINT`/`_ACCESS_KEY`/`_SECRET_KEY`/`_BUCKET`
(sauvegarde hors-site, optionnelle) — c'est ce que le playbook Ansible de Proxmox/OCI passe.

**Soumission publique (collecte)** : la preuve de travail est exigée par défaut
(`CORE_PUBLIC_SUBMIT_POW_DISABLED=0`, câblée dans le compose et le chart Helm). Ne la
désactivez (`1`) que pour des tests ou une démo fermée : les clients tiers doivent sinon
résoudre le défi `GET /v1/public/submit/{token}/challenge` (voir le `CHANGELOG.md`).

**Mise à jour d'une instance existante** : lisez d'abord les notes de rupture du
[`CHANGELOG.md`](../../CHANGELOG.md) (secrets à recréer, réglages Postgres, flags).

Vérifier l'authenticité des images avant de démarrer :
`INSTALL_VERIFY_SIGNATURES=1 ./scripts/install.sh` (exige `cosign`) — voir
[la chaîne d'approvisionnement](../supply-chain.md).

## Après l'installation

- **Santé** : `GET /health` ; `docker compose ps` doit montrer les services `healthy`.
- **Configuration validée au démarrage** : le cœur et le worker lisent toutes leurs variables une
  seule fois (`core/app/settings.py`) et refusent de démarrer sur une valeur mal typée (booléen
  inconnu, entier négatif…) ou, hors `CORE_ENV=development`, sur une valeur d'exemple
  `ChangezMoi…` de `.env.example`. Le message nomme la variable, jamais sa valeur.
- **Connecteurs propriétaires** (SQL Server, Oracle, MongoDB, RabbitMQ, stockage blob S3/GCS/Azure) :
  leurs pilotes ne sont plus dans l'image par défaut (CORE-07). Ces op sont expérimentales
  (`CORE_PIPELINE_EXPERIMENTAL_OPS_ENABLED`) ; pour les utiliser, construire l'image avec
  `--build-arg CORE_EXTRAS=connectors`. Sans pilote, le run échoue avant toute exécution avec un
  message qui nomme l'op. Snowflake, BigQuery, Databricks, Slack et CKAN (op) ont été supprimés.
- **Montée de version** : [runbook](../runbooks/2026-10-17-montee-de-version.md)
  (sauvegarde, nouveau tag, vérification, retour arrière).
- **Sauvegarde / restauration** : [runbook](../runbooks/2026-07-24-restauration-sauvegardes.md).
- **Alertes d'exploitation** : [astreinte](../runbooks/2026-10-17-astreinte-alertes.md).
- **Un seul réplica du cœur est supporté en 1.0** (décision CORE-08). Plusieurs réplicas
  fonctionnent (limiteur partagé, migrations verrouillées, MCP sans état) mais restent une
  **préversion hors support** : l'anti-rejeu de la preuve de travail, les baux SSE, les points
  de reprise de pipeline et plusieurs caches sont propres à chaque processus. La HA supportée est
  post-1.0 ; état actuel : [runbook HA bornée](../runbooks/2026-10-12-haute-disponibilite-bornee.md).
- **Keycloak existant** : [`deploy/keycloak/README.md`](../../deploy/keycloak/README.md).
- **Mode démo public** (lecture seule) : `CORE_READ_ONLY_MODE=true`.
- **Souveraineté** : `CORE_EXTERNAL_BASEMAPS_ENABLED=false` retire les fonds de carte tiers.
