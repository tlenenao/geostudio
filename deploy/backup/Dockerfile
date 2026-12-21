# SPDX-License-Identifier: Apache-2.0
FROM alpine:3.20@sha256:d9e853e87e55526f6b2917df91a2115c36dd7c696a35be12163d44e6e2a4b6bc

# NB: le paquet Alpine `mc` est Midnight Commander (gestionnaire de fichiers
# terminal), pas le client MinIO — découvert en vérifiant Step 11 (lance une
# UI interactive au lieu de configurer un alias). Le client MinIO officiel
# n'est pas empaqueté sous Alpine ; on récupère le binaire statique officiel.
# TARGETARCH (auto-fourni par buildx : linux/amd64 -> "amd64", linux/arm64
# -> "arm64") choisit le binaire mc de la bonne architecture. Téléchargement
# depuis les GitHub Releases de minio/mc (toujours publiées sous AGPLv3,
# vérifié : `mc --version` y affiche `License GNU AGPLv3`). Même modèle
# d'épinglage par version que deploy/postgis/Dockerfile et
# deploy/titiler/Dockerfile : une future release mc nécessitera de
# rebasculer MC_RELEASE à la main.
# Ne jamais repointer vers l'ancien hébergeur historique de mc — voir le
# docstring de test_backup_dockerfile_downloads_mc_per_target_arch_from_agpl_source
# pour l'historique complet du bug (URL morte + piège de licence).
ARG TARGETARCH
ARG MC_RELEASE=RELEASE.2025-08-13T08-35-41Z
# AUD-112 : sha256 des binaires de CETTE release, vérifiés au build (sources :
# fichiers `.sha256sum` de la release) — à rebasculer avec MC_RELEASE.
ARG MC_SHA256_AMD64=01f866e9c5f9b87c2b09116fa5d7c06695b106242d829a8bb32990c00312e891
ARG MC_SHA256_ARM64=14c8c9616cfce4636add161304353244e8de383b2e2752c0e9dad01d4c27c12c
RUN apk add --no-cache postgresql16-client age curl jq bash tzdata python3 \
  && curl -fsSL "https://github.com/minio/mc/releases/download/${MC_RELEASE}/mc.linux-${TARGETARCH}.${MC_RELEASE}" -o /usr/local/bin/mc \
  && if [ "${TARGETARCH}" = "arm64" ]; then sha="${MC_SHA256_ARM64}"; else sha="${MC_SHA256_AMD64}"; fi \
  && echo "${sha}  /usr/local/bin/mc" | sha256sum -c - \
  && chmod +x /usr/local/bin/mc \
  && /usr/local/bin/mc --version

COPY backup.sh /usr/local/bin/backup.sh
COPY restore.sh /usr/local/bin/restore.sh
COPY buckets.sh /usr/local/bin/buckets.sh
COPY retention.py /usr/local/bin/retention.py
COPY entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod +x /usr/local/bin/backup.sh /usr/local/bin/restore.sh /usr/local/bin/entrypoint.sh

# Cette image est désormais PUBLIÉE sur ghcr.io (SP-21) — c'est un acte de
# distribution du client MinIO `mc`, sous AGPL. La notice voyage donc avec
# l'image, pas seulement dans le dépôt.
COPY LICENSE-BACKUP.md /LICENSE-BACKUP.md
LABEL org.opencontainers.image.licenses="AGPL-3.0-or-later AND Apache-2.0"
LABEL org.opencontainers.image.source="https://github.com/tlenenao/geostudio"
LABEL org.opencontainers.image.description="Image de sauvegarde GeoStudio (pg_dump chiffré age + rétention -> S3/MinIO) — contient le client MinIO mc (AGPL). Voir /LICENSE-BACKUP.md."

# uid/gid FIXE à 1001 (revue finale SP-26 round 2, N1) — même convention que
# core/Dockerfile (`app`) et deploy/qgis-worker/Dockerfile (`qgis`, C1) :
# donne au runbook de migration non-root
# (docs/runbooks/2026-08-27-migration-conteneurs-non-root.md) un nombre
# stable à documenter pour `backup-archives`, plutôt qu'un uid laissé au
# hasard de l'allocation `-S` d'Alpine (mesuré 100:101 sans ce pin, non
# stable d'une reconstruction d'image à l'autre). Pas de contrainte de
# convergence avec `app`/`qgis` ici (aucun volume partagé avec eux) — 1001
# choisi seulement pour la cohérence documentaire. Vérifié libre dans
# alpine:3.20 au moment de ce correctif (`getent passwd 1001`/`getent group
# 1001` échouent tous les deux).
RUN addgroup -g 1001 -S backup && adduser -S -G backup -u 1001 -h /home/backup backup

# backup.sh écrit sous /backup/work (répertoire de travail éphémère, purgé
# par le trap EXIT) et /backup/archives (volume nommé `backup-archives` du
# docker-compose.prod.yml — ni $HOME ni /tmp, un troisième cas non couvert
# par la checklist du plan, vérifié empiriquement : un volume nommé fraîchement
# monté hérite de l'utilisateur root si le point de montage n'existe pas déjà
# dans l'image avec le bon propriétaire — sans ce mkdir+chown ici, un
# `touch` non-root dans /backup/archives échoue en Permission denied
# (reproduit avant ce correctif). /home/backup existe déjà avec la bonne
# propriété via `adduser -h`, donc `mc alias set` (config sous $HOME/.mc)
# n'a besoin d'aucun réglage supplémentaire.
RUN mkdir -p /backup/archives /backup/work && chown -R backup:backup /backup
USER backup

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
