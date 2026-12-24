# Déployer GeoStudio

Quatre cibles, toutes à partir des **images publiées** `ghcr.io/tlenenao/geostudio-*`
(pas de build sur l'hôte). Le tag est toujours explicite : `GEOSTUDIO_VERSION` est
**obligatoire** dans `.env` (le compose de production refuse de démarrer sans, il n'y
a plus de repli sur `latest`).

| Cible | Point d'entrée | Quand |
|---|---|---|
| Docker Compose sur un hôte | `scripts/install.sh` (installeur guidé) | une VM ou un serveur, le cas courant |
| Proxmox | [`deploy/proxmox/README.md`](https://github.com/tlenenao/geostudio/blob/main/deploy/proxmox/README.md) | VM provisionnée par OpenTofu + Ansible |
| Oracle Cloud (Ampere A1, arm64, tier gratuit) | [`deploy/oci/README.md`](https://github.com/tlenenao/geostudio/blob/main/deploy/oci/README.md) | cloud, arm64 |
| Kubernetes | [runbook Helm](https://github.com/tlenenao/geostudio/blob/main/docs/runbooks/2026-10-12-deploiement-kubernetes-helm.md) (chart `deploy/helm/geostudio`) | cluster existant |

**Une organisation = une instance** (une instance = un tenant, ADR 0037) : toutes les
requêtes d'une instance appartiennent au tenant `default`, rien ne choisit un autre tenant.
L'isolation entre organisations est celle de deux déploiements distincts ; servir une
nouvelle organisation, c'est installer une nouvelle instance.

## Compose (cas général)

```bash
git clone https://github.com/tlenenao/geostudio && cd geostudio
git checkout vX.Y.Z                 # le dépôt et les images doivent porter la même version
./scripts/install.sh                # génère .env et les secrets, pose GEOSTUDIO_VERSION, démarre
```

L'installeur demande d'abord **l'entrée réseau** (`INSTALL_INGRESS`) :

| Mode | Pour qui | Ce qu'il faut |
|---|---|---|
| `acme` (défaut) | serveur exposé, DNS public | un enregistrement DNS vers l'hôte, ports 80/443, `INSTALL_ACME_EMAIL` |
| `proxy` | DSI avec reverse-proxy existant (certificats RGS…) | le proxy termine TLS et transmet `Host`, `X-Forwarded-For`, `X-Forwarded-Proto: https` vers `INSTALL_HTTP_BIND` (défaut `127.0.0.1:8080`) ; ses IP dans `INSTALL_TRUSTED_PROXY_IPS` |
| `tailscale` | aucun port ouvrable | un compte Tailscale, `TS_AUTHKEY` (Funnel) |

Il génère ensuite les secrets forts (dont la clé du coffre), configure Keycloak, active les
profils optionnels (`raster`, `routing`, `export`, `appexport`, `observability`, `antivirus`) et les
**sauvegardes chiffrées**, puis écrit `COMPOSE_FILE` et `COMPOSE_PROFILES` dans `.env` : un
`docker compose …` sans `-f` vise ensuite la même configuration. Variables non interactives :
`INSTALL_YES=1`, `INSTALL_INGRESS`, `INSTALL_ACME_EMAIL`, `INSTALL_HTTP_BIND`,
`INSTALL_TRUSTED_PROXY_IPS`, `INSTALL_PROFILES`, `INSTALL_SEED_DEMO`, `INSTALL_CORE_ETL_ENABLED`,
`INSTALL_LLM_PROVIDER` (`none`, `openai` = API compatible OpenAI, ou `vllm` = vLLM auto-hébergé
sur le réseau privé, clé facultative, cf. [guide MCP](mcp.md#fournisseur-llm-auto-hébergé-vllm)),
`INSTALL_LLM_API_URL`, `INSTALL_LLM_API_KEY`, `INSTALL_LLM_MODEL`,
`INSTALL_ADMIN_EMAIL`, `GEOSTUDIO_PUBLIC_HOST`, `GEOSTUDIO_S3_PUBLIC_HOST`, `GEOSTUDIO_VERSION`,
`TS_AUTHKEY` (mode `tailscale` seulement) et `BACKUP_S3_ENDPOINT`/`_ACCESS_KEY`/`_SECRET_KEY`/`_BUCKET`
(sauvegarde hors-site, optionnelle) — c'est ce que le playbook Ansible de Proxmox/OCI passe
(`geostudio_ingress`, `tailscale` par défaut pour ces deux cibles).

**Sauvegarde et alertes, sans contournement silencieux** :

- L'installeur génère une paire de clés `age` et n'écrit que la clé publique dans `.env`
  (`BACKUP_AGE_RECIPIENT`). La clé privée (`AGE-SECRET-KEY-…`) est **affichée une seule fois**
  et stockée nulle part : copiez-la hors de la machine, sans elle aucune sauvegarde n'est
  restaurable. En non interactif, conservez la sortie de l'installeur dans un coffre.
- Un **webhook d'alerte** (Slack, Mattermost, ntfy…) reçoit l'échec de la sauvegarde quotidienne
  et les alertes Grafana (profil `observability`) : `INSTALL_ALERT_WEBHOOK_URL`. Il est
  **obligatoire** en non interactif ; y renoncer exige `INSTALL_NO_ALERT_WEBHOOK=1` (avertissement
  affiché, choix mémorisé dans `.env`). Le playbook Ansible le lit dans `vault_alert_webhook_url`.

**Soumission publique (collecte)** : la preuve de travail est exigée par défaut
(`CORE_PUBLIC_SUBMIT_POW_DISABLED=0`, câblée dans le compose et le chart Helm). Ne la
désactivez (`1`) que pour des tests ou une démo fermée : les clients tiers doivent sinon
résoudre le défi `GET /v1/public/submit/{token}/challenge` (voir le `CHANGELOG.md`).

**Mise à jour d'une instance existante** : lisez d'abord les notes de rupture du
[`CHANGELOG.md`](https://github.com/tlenenao/geostudio/blob/main/CHANGELOG.md) (secrets à recréer, réglages Postgres, flags).

Vérifier l'authenticité des images avant de démarrer :
`INSTALL_VERIFY_SIGNATURES=1 ./scripts/install.sh` (exige `cosign`) — voir
[la chaîne d'approvisionnement](https://github.com/tlenenao/geostudio/blob/main/docs/supply-chain.md).

## Dimensionnement

Deux préréglages, choisis par `GEOSTUDIO_SIZE` (table unique : [`deploy/sizing/presets.env`](https://github.com/tlenenao/geostudio/blob/main/deploy/sizing/presets.env)) :

| Préréglage | VM | postgis | core | worker (concurrence) | cdc-worker | Keycloak | MinIO | Réservé à `etl-worker` |
|---|---|---|---|---|---|---|---|---|
| `mini` (défaut) | 8 Go / 40 Go / 4 vCPU | 1280 Mo | 1 Go | 1 Go (2) | 640 Mo | 1 Go | 384 Mo | 1,5 Go |
| `standard` | 16 Go / 100 Go / 8 vCPU | 3 Go | 1,5 Go | 2 Go (4) | 2 Go | 1,5 Go | 512 Mo | 2,5 Go |

Les plafonds couvrent les services lancés sans profil ; chaque profil ajouté coûte de la mémoire
en plus (`raster` +1 Go, `export` +1 Go, `observability` ~1,5 Go, `antivirus` ~1,5 Go, `routing` selon l'extrait OSM) :
en `mini`, au plus un profil lourd. Le préréglage fixe aussi `PG_SHARED_BUFFERS`,
`PG_EFFECTIVE_CACHE_SIZE`, `PG_MAX_SLOT_WAL_KEEP_SIZE`, `CORE_WORKER_CONCURRENCY` et les `*_CPUS`.

**Changer de préréglage** : passer `GEOSTUDIO_SIZE` à `standard` (ou `mini`) dans `.env`, relancer
`scripts/install.sh` (il réécrit tous les plafonds du préréglage ; en non interactif :
`GEOSTUDIO_SIZE=standard scripts/install.sh`), puis `docker compose up -d`. Relancer l'installeur
avec le même préréglage ne touche pas aux plafonds : un réglage manuel (`PG_MEM_LIMIT=…`) survit,
mais est écrasé au changement de préréglage. Au-delà de 16 Go, relever d'abord `PG_MEM_LIMIT` avec
`PG_SHARED_BUFFERS` (~25 %) et `PG_EFFECTIVE_CACHE_SIZE`, puis `WORKER_MEM_LIMIT`.

## Après l'installation

- **Santé** : `GET /health` ; `docker compose ps` doit montrer les services `healthy`.
- **Configuration validée au démarrage** : le cœur et le worker lisent toutes leurs variables une
  seule fois (`core/app/settings.py`) et refusent de démarrer sur une valeur mal typée (booléen
  inconnu, entier négatif…) ou, hors `CORE_ENV=development`, sur une valeur d'exemple
  `ChangezMoi…` de `.env.example`. Le message nomme la variable, jamais sa valeur.
- **Connecteurs propriétaires** (SQL Server, Oracle, MongoDB, RabbitMQ et stockage S3) :
  leurs pilotes ne sont plus dans l'image par défaut (CORE-07). Pour les utiliser, construire l'image avec
  `--build-arg CORE_EXTRAS=connectors`. Sans pilote, le run échoue avant toute exécution avec un
  message qui nomme l'op. Snowflake, BigQuery, Databricks, Azure Blob, GCS, Slack et CKAN (op)
  ont été supprimés ; `reader.connector.blob` ne lit plus que `s3://`.
- **Standards OGC en lecture** (ADR 0033) : WFS 2.0, OGC API Tiles, WMS 1.3.0 et WMTS 1.0.0 sont actifs par défaut
  (`CORE_OWS_ENABLED`, `CORE_OWS_WMS_ENABLED`), y compris sous Helm. Rien n'est exposé tant qu'une collection n'est pas
  publiée (`owsEnabled`) ; pour tout éteindre, poser les deux variables à `false`.
  Le WFS est en lecture seule : WFS-T est hors périmètre (ADR 0046), l'écriture passe par OGC API Features
  Part 4 (`/v1/collections/{id}/items`).
- **Montée de version** : [guide](montee-de-version.md)
  (sauvegarde, nouveau tag, vérification, retour arrière).
- **Sauvegarde / restauration** : [runbook](https://github.com/tlenenao/geostudio/blob/main/docs/runbooks/2026-07-24-restauration-sauvegardes.md).
- **Alertes d'exploitation** : [astreinte](https://github.com/tlenenao/geostudio/blob/main/docs/runbooks/2026-10-17-astreinte-alertes.md).
- **Un seul réplica du cœur est supporté en 1.0** (décision CORE-08). Plusieurs réplicas
  fonctionnent (limiteur partagé, migrations verrouillées, MCP sans état) mais restent une
  **préversion hors support** : l'anti-rejeu de la preuve de travail, les baux SSE, les points
  de reprise de pipeline et plusieurs caches sont propres à chaque processus. La HA supportée est
  post-1.0 ; état actuel : [runbook HA bornée](https://github.com/tlenenao/geostudio/blob/main/docs/runbooks/2026-10-12-haute-disponibilite-bornee.md).
- **Keycloak existant** : [`deploy/keycloak/README.md`](https://github.com/tlenenao/geostudio/blob/main/deploy/keycloak/README.md).
- **Mode démo public** (lecture seule) : `CORE_READ_ONLY_MODE=true`.
- **Souveraineté** : `CORE_EXTERNAL_BASEMAPS_ENABLED=false` retire les fonds de carte tiers.
