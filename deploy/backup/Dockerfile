# SPDX-License-Identifier: Apache-2.0
# NB: le paquet Alpine `mc` est Midnight Commander (gestionnaire de fichiers
# terminal), pas le client MinIO — découvert en vérifiant Step 11 (lance une
# UI interactive au lieu de configurer un alias). Le client MinIO officiel
# n'est pas empaqueté sous Alpine.
# SEC-11 : la release binaire officielle (GitHub Releases de minio/mc, dernière publiée :
# RELEASE.2025-08-13, vérifié) embarque grpc 1.71.0 (CVE-2026-33186, corrigé en 1.79.3) et la
# stdlib Go 1.24.6 (CVE-2025-68121, corrigée en 1.24.13+/1.26). Aucune release amont ne les
# corrige : on recompile le MÊME tag (commit épinglé, AUD-112) depuis github.com/minio/mc, avec
# la toolchain Go de l'image golang et grpc relevé. Cible `build` du Makefile amont
# (CGO_ENABLED=0 go build -trimpath -tags kqueue). Le binaire redistribué diffère donc de la
# release amont par ce seul relèvement de dépendance (AGPLv3 : sources = tag amont + cette ligne).
# TARGETARCH (auto-fourni par buildx) choisit l'architecture cible ; compilation croisée
# depuis $BUILDPLATFORM, jamais sous QEMU. À retirer dès qu'une release mc corrige ces deux points.
# Ne jamais repointer vers l'hébergeur historique de mc (410 Gone / licence Enterprise) — voir le
# docstring de test_backup_dockerfile_builds_mc_per_target_arch_from_agpl_source.
ARG MC_RELEASE=RELEASE.2025-08-13T08-35-41Z
ARG MC_COMMIT=7394ce0dd2a80935aded936b09fa12cbb3cb8096
ARG GRPC_VERSION=1.79.3

FROM --platform=$BUILDPLATFORM golang:1.27-bookworm@sha256:d545147393d9f53226bb60624f0f53a6173493c9d3eb456ec800e15b9152036e AS mc-build
ARG MC_RELEASE
ARG MC_COMMIT
ARG GRPC_VERSION
ARG TARGETARCH
WORKDIR /src
RUN git clone --depth 1 --branch "${MC_RELEASE}" https://github.com/minio/mc . \
    && test "$(git rev-parse HEAD)" = "${MC_COMMIT}" \
    && go get google.golang.org/grpc@v${GRPC_VERSION} \
    && CGO_ENABLED=0 GOARCH="${TARGETARCH}" go build -trimpath -tags kqueue \
         --ldflags "$(go run buildscripts/gen-ldflags.go)" -o /out/mc

# 3.22 : dernière Alpine à fournir postgresql16-client (serveur PG 16, cf. dependabot.yml).
FROM alpine:3.22@sha256:49340b346798875b5592e5d420241f2f9cfba5f47e62ebb1446a1b34734e898f
RUN apk add --no-cache postgresql16-client age curl jq bash tzdata python3
COPY --from=mc-build /out/mc /usr/local/bin/mc
RUN /usr/local/bin/mc --version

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
