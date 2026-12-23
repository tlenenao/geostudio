#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# O04 : drill PITR — rejoue la §2 du runbook docs/runbooks/2026-12-06-pitr-archivage-wal.md sur la
# vraie surcouche deploy/pitr/docker-compose.pitr.yml : rangée 1, sauvegarde de base réelle
# (deploy/pitr/base-backup.sh), rangée 2, instant T, rangée 3, WAL chiffré par pg-wal-ship, puis
# restauration à T depuis l'archive CHIFFRÉE seule. Attendu : rangées 1 et 2 présentes, 3 absente.
#
# DESTRUCTIF mais CONFINÉ : projet compose dédié (PITR_DRILL_PROJECT, défaut `pitr-drill`), .env et
# clé age jetables générés sous .replay-results/pitr-drill, `down -v` en sortie. Aucun port publié.
#   scripts/replay/pitr-drill.sh                     # images publiées `edge` (DRILL_IMAGE_TAG)
#   PITR_DRILL_FALSIFY=1 scripts/replay/pitr-drill.sh  # cible après la rangée 3 : DOIT échouer
set -euo pipefail
cd "$(dirname "$0")/../.."

PROJECT="${PITR_DRILL_PROJECT:-pitr-drill}"
case "$PROJECT" in geostudio | "") echo "refus : projet '$PROJECT' = stack de référence" >&2; exit 2 ;; esac
# shellcheck source=scripts/lib/common.sh
. scripts/lib/common.sh

OUT="$PWD/.replay-results/pitr-drill"
mkdir -p "$OUT"
ENVF="$OUT/env"; KEY="$OUT/age-key.txt"
TAG="${DRILL_IMAGE_TAG:-edge}"
BK_IMAGE="ghcr.io/tlenenao/geostudio-backup:$TAG"
# Variables lues par `docker compose` ET par deploy/pitr/base-backup.sh (qui l'appelle nu).
export COMPOSE_PROJECT_NAME="$PROJECT"
export COMPOSE_FILE="docker-compose.yml:deploy/pitr/docker-compose.pitr.yml"
export COMPOSE_ENV_FILES="$ENVF"
DC=(docker --log-level error compose)

cleanup() {
  local rc=$?
  "${DC[@]}" down -v --remove-orphans >/dev/null 2>&1 || true
  rm -f "$KEY" "$ENVF"   # clé jetable et mots de passe générés : jamais conservés
  return $rc
}
trap cleanup EXIT

docker pull -q "$BK_IMAGE" >/dev/null
docker run --rm --entrypoint age-keygen "$BK_IMAGE" >"$KEY" 2>/dev/null
RECIPIENT="$(awk '/^# public key:/ {print $4}' "$KEY")"
[ -n "$RECIPIENT" ] || { echo "[pitr-drill] clé age non générée" >&2; exit 1; }
cat >"$ENVF" <<EOF
GEOSTUDIO_VERSION=$TAG
PG_PASSWORD=$(random_secret)
$(role_password_lines)
BACKUP_AGE_RECIPIENT=$RECIPIENT
EOF

psql() { "${DC[@]}" exec -T postgis psql -U gis -d gis -XAtqv ON_ERROR_STOP=1 -c "$1"; }
wait_pg() {
  local i
  for ((i = 0; i < ${1:-120}; i += 2)); do
    psql "SELECT 1" >/dev/null 2>&1 && return 0
    sleep 2
  done
  echo "[pitr-drill] postgis ne répond pas" >&2; "${DC[@]}" logs --tail=60 postgis >&2; return 1
}

T_START=$SECONDS
echo "[pitr-drill] 1 : surcouche PITR ($TAG), projet $PROJECT"
"${DC[@]}" pull --quiet postgis pg-wal-ship
"${DC[@]}" up -d postgis pg-wal-ship
wait_pg
psql "CREATE TABLE pitr_drill (id int PRIMARY KEY, at timestamptz NOT NULL DEFAULT clock_timestamp());
      INSERT INTO pitr_drill (id) VALUES (1)"

echo "[pitr-drill] 2 : sauvegarde de base réelle (deploy/pitr/base-backup.sh)"
deploy/pitr/base-backup.sh

echo "[pitr-drill] 3 : rangée 2, instant T, rangée 3, bascule et expédition chiffrée du WAL"
psql "INSERT INTO pitr_drill (id) VALUES (2)"
sleep 1
T="$(psql "SELECT to_char(clock_timestamp() AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS.US') || '+00'")"
sleep 1
psql "INSERT INTO pitr_drill (id) VALUES (3)"
if [ "${PITR_DRILL_FALSIFY:-0}" = 1 ]; then
  sleep 1
  T="$(psql "SELECT to_char(clock_timestamp() AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS.US') || '+00'")"
  sleep 1
  psql "INSERT INTO pitr_drill (id) VALUES (4)"   # la recovery doit pouvoir s'arrêter après T
fi
LAST="$(psql "SELECT pg_walfile_name(pg_switch_wal())")"
for ((i = 0; ; i += 2)); do
  [ "$(psql "SELECT coalesce(last_archived_wal >= '$LAST', false) FROM pg_stat_archiver")" = t ] && break
  [ "$i" -lt 120 ] || { echo "[pitr-drill] segment $LAST jamais archivé" >&2; exit 1; }
  sleep 2
done
# Boucle arrêtée d'abord : deux expéditeurs concurrents écriraient le même .tmp.
"${DC[@]}" stop pg-wal-ship
"${DC[@]}" run --rm --no-deps pg-wal-ship once
# La restauration ne doit lire que l'archive chiffrée : plus aucun segment en clair.
[ -z "$("${DC[@]}" run --rm --no-deps --entrypoint find pg-wal-ship /wal-archive -maxdepth 1 -type f)" ] \
  || { echo "[pitr-drill] segments en clair restants après expédition" >&2; exit 1; }

echo "[pitr-drill] 4 : restauration à T=$T (runbook §2)"
T0=$SECONDS
"${DC[@]}" stop pg-wal-ship postgis
"${DC[@]}" run --rm --no-deps --user 0 -v "$KEY:/key:ro" --entrypoint bash pg-wal-ship -c '
  set -euo pipefail; shopt -s nullglob; mkdir -p /wal-archive/restore
  for f in /wal-archive/enc/*.gz.age; do n=${f##*/}; case $n in base-*) continue;; esac
    age -d -i /key "$f" | gunzip > /wal-archive/restore/${n%.gz.age}; done
  b=$(ls -1 /wal-archive/enc/base-*.tar.gz.age | sort | tail -n 1)
  age -d -i /key "$b" | gunzip > /wal-archive/restore/base.tar'
"${DC[@]}" run --rm --no-deps -e T="$T" --entrypoint bash postgis -c '
  set -e; D=/var/lib/postgresql/data
  rm -rf $D/* && tar -xf /wal-archive/restore/base.tar -C $D &&
  chown -R postgres:postgres $D && chmod 700 $D && touch $D/recovery.signal &&
  printf "%s\n" "restore_command = '\''cp /wal-archive/restore/%f %p 2>/dev/null || cp /wal-archive/%f %p'\''" \
    "recovery_target_time = '\''$T'\''" \
    "recovery_target_action = '\''promote'\''" >> $D/postgresql.auto.conf'
"${DC[@]}" up -d --no-deps postgis
wait_pg 300
for ((i = 0; ; i += 2)); do
  [ "$(psql "SELECT pg_is_in_recovery()")" = f ] && break
  [ "$i" -lt 120 ] || { echo "[pitr-drill] jamais promu" >&2; exit 1; }
  sleep 2
done
T_RESTORE=$((SECONDS - T0))

echo "[pitr-drill] 5 : vérification"
GOT="$(psql "SELECT string_agg(id::text, ',' ORDER BY id) FROM pitr_drill")"
"${DC[@]}" logs postgis | grep -q "recovery stopping before" \
  || { echo "[pitr-drill] ÉCHEC : la recovery ne s'est pas arrêtée sur la cible" >&2; exit 1; }
cat >"$OUT/result.json" <<EOF
{"project": "$PROJECT", "images": "$TAG", "target": "$T", "rows": "$GOT", "restore_s": $T_RESTORE, "total_s": $((SECONDS - T_START))}
EOF
cat "$OUT/result.json"
[ "$GOT" = "1,2" ] || { echo "[pitr-drill] ÉCHEC : rangées restaurées $GOT, attendu 1,2" >&2; exit 1; }
echo "[pitr-drill] OK : restauration à T, rangée postérieure absente (${T_RESTORE} s)"
