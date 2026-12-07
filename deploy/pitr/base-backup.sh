#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# D9 (option PITR) : sauvegarde de base chiffrée, puis purge de rétention (wal-ship.sh commit-base).
# À lancer sur l'hôte depuis la racine du dépôt, par cron (runbook 2026-12-06-pitr-archivage-wal.md) :
#   0 2 * * * cd /opt/geostudio && deploy/pitr/base-backup.sh >>/var/log/geostudio-pitr.log 2>&1
# pg_basebackup tourne DANS postgis (socket local) : le pg_hba de l'image n'ouvre pas le protocole
# de réplication physique au réseau, et cette option ne l'élargit pas.
set -euo pipefail
cd "$(dirname "$0")/../.."

# Segment courant AVANT la sauvegarde : le départ réel (point de reprise du checkpoint) est au-delà,
# la purge garde donc toujours tout ce que la base exige.
start="$(docker compose exec -T postgis psql -U gis -d gis -XAtc "SELECT pg_walfile_name(pg_current_wal_lsn())")"
name="base-$(date -u +%Y%m%dT%H%M%SZ)-${start}"
docker compose exec -T postgis pg_basebackup -U gis -D - -Ft -X none \
  | docker compose exec -T pg-wal-ship bash /pitr/wal-ship.sh store-base "$name"
docker compose exec -T pg-wal-ship bash /pitr/wal-ship.sh commit-base "$name"
echo "[pitr] sauvegarde de base ${name} chiffrée ; rétention appliquée"
