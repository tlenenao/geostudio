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

## Dimensionnement

Les plafonds par défaut (`*_MEM_LIMIT` de `.env`) visent la VM de référence **8 Go / 40 Go**
(4 vCPU) en mode « mini » (sans profil) : postgis 1,5 Go, core 1 Go, worker 1,5 Go,
cdc-worker 1 Go, Keycloak 1,25 Go, MinIO 0,5 Go (6,75 Go bornés). Chaque profil ajouté
coûte de la mémoire : `raster` +1 Go, `export` +1 Go, `observability` ~1,5 Go, `routing`
selon l'extrait OSM. Au-delà de 8 Go, relever d'abord `PG_MEM_LIMIT` avec
`PG_SHARED_BUFFERS` (~25 %) et `PG_EFFECTIVE_CACHE_SIZE`, puis `WORKER_MEM_LIMIT`.

| Taille | RAM / disque | Réglages |
|---|---|---|
| S (défaut) | 8 Go / 40 Go | valeurs de `.env.example`, au plus un profil lourd |
| M | 16 Go / 100 Go | `PG_MEM_LIMIT=4g`, `PG_SHARED_BUFFERS=1GB`, `PG_EFFECTIVE_CACHE_SIZE=3GB`, `WORKER_MEM_LIMIT=3g`, `PG_MAX_SLOT_WAL_KEEP_SIZE=10GB` |
| L | 32 Go / 250 Go | `PG_MEM_LIMIT=8g`, `PG_SHARED_BUFFERS=2GB`, `PG_EFFECTIVE_CACHE_SIZE=6GB`, `WORKER_MEM_LIMIT=6g`, `CORE_MEM_LIMIT=2g`, `PG_MAX_SLOT_WAL_KEEP_SIZE=20GB` |

## Après l'installation

- **Santé** : `GET /health` ; `docker compose ps` doit montrer les services `healthy`.
- **Montée de version** : [runbook](../runbooks/2026-10-17-montee-de-version.md)
  (sauvegarde, nouveau tag, vérification, retour arrière).
- **Sauvegarde / restauration** : [runbook](../runbooks/2026-07-24-restauration-sauvegardes.md).
- **Alertes d'exploitation** : [astreinte](../runbooks/2026-10-17-astreinte-alertes.md).
- **Haute disponibilité** : [runbook](../runbooks/2026-10-12-haute-disponibilite-bornee.md).
- **Keycloak existant** : [`deploy/keycloak/README.md`](../../deploy/keycloak/README.md).
- **Mode démo public** (lecture seule) : `CORE_READ_ONLY_MODE=true`.
- **Souveraineté** : `CORE_EXTERNAL_BASEMAPS_ENABLED=false` retire les fonds de carte tiers.
