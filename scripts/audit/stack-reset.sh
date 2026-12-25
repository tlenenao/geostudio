#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
#
# Snapshot / reset de la stack locale entre deux agents d'audit Playwright
# (spec 2026-09-29 §5). Un seul tenant `default` existe : l'isolation entre
# agents passe par la restauration de la base (qui contient aussi Keycloak)
# et des 7 buckets MinIO — même voie que deploy/backup/restore.sh (SP-59).
#
#   scripts/audit/stack-reset.sh snapshot
#   scripts/audit/stack-reset.sh reset [--auth mock|oidc]
set -euo pipefail

cd "$(dirname "$0")/../.."
SNAP="${AUDIT_SNAPSHOT_DIR:-$PWD/.audit-snapshot}"
NET="${AUDIT_COMPOSE_NETWORK:-geostudio_gis-net}"
BUCKETS=(geostudio-thumbnails geostudio-uploads geostudio-cdc geostudio-tileset3d
         geostudio-terrain3d geostudio-mapicons geostudio-attachments)

set -a
# shellcheck disable=SC1091
. ./.env
set +a

# #311 : l'image Docker Hub du client mc n'est plus publiée (« not found »). On construit
# deploy/backup (mc épinglé par version + sha256, release AGPL) une seule fois.
MC_IMAGE="${AUDIT_MC_IMAGE:-geostudio-backup:audit}"
mc_run() { # $1 = commande shell exécutée avec le client mc, dossier snapshot monté sur /snap
  docker image inspect "$MC_IMAGE" >/dev/null 2>&1 || docker build -q -t "$MC_IMAGE" deploy/backup >/dev/null
  mkdir -p "$SNAP/minio"
  docker run --rm --network "$NET" --user "$(id -u):$(id -g)" -e MC_CONFIG_DIR=/tmp/mc \
    -v "$SNAP/minio:/snap" -e MINIO_USER="$MINIO_USER" -e MINIO_PASSWORD="$MINIO_PASSWORD" \
    --entrypoint sh "$MC_IMAGE" -c \
    "mc alias set l http://minio:9000 \"\$MINIO_USER\" \"\$MINIO_PASSWORD\" >/dev/null && $1"
}

cmd_snapshot() {
  mkdir -p "$SNAP/minio"
  docker compose exec -T -e PGPASSWORD="$PG_PASSWORD" postgis \
    pg_dump -h localhost -U gis -Fc gis > "$SNAP/postgres.dump"
  for b in "${BUCKETS[@]}"; do
    mc_run "mc mb --ignore-existing l/$b >/dev/null && mkdir -p /snap/$b && mc mirror --overwrite --remove --quiet l/$b /snap/$b"
  done
  echo "[audit] snapshot écrit dans $SNAP ($(du -sh "$SNAP" | cut -f1))"
}

cmd_reset() {
  local auth="mock" state=none rc ver left
  while [ $# -gt 0 ]; do
    case "$1" in
      --auth) auth="$2"; shift 2 ;;
      *) echo "option inconnue: $1" >&2; exit 2 ;;
    esac
  done
  [ -f "$SNAP/postgres.dump" ] || { echo "aucun snapshot : lancer 'snapshot' d'abord" >&2; exit 1; }

  # cdc-worker arrêté aussi. Attention : un slot de réplication INACTIF retient
  # le WAL (il ne « ignore » rien) ; le worker recrée son slot au démarrage
  # (consumer.ensure_replication_slot, idempotent) puis refait un backfill.
  # On supprime donc le slot inactif avant de relancer, pour repartir propre.
  docker compose stop shell core worker etl-worker cdc-worker keycloak
  psql_admin() {
    docker compose exec -T -e PGPASSWORD="$PG_PASSWORD" postgis \
      psql -h localhost -U gis -d gis -v ON_ERROR_STOP=1 -q -tA -c "$1" 2>&1 \
      | { grep -v -e 'collation version' -e '^DETAIL:' -e '^HINT:' || true; }
    return "${PIPESTATUS[0]}"
  }
  # `pg_restore --clean` ne supprime QUE les objets présents dans le dump : une
  # table créée après le snapshot survivrait (constaté par l'auto-test). On
  # repart donc de schémas vides ; les extensions sont recréées par le dump.
  psql_admin "SET client_min_messages=warning; SELECT pg_drop_replication_slot(slot_name) FROM pg_replication_slots WHERE slot_name='geostudio_cdc_slot' AND NOT active; DROP PUBLICATION IF EXISTS geostudio_cdc; DROP SCHEMA IF EXISTS public, tiger, tiger_data, topology CASCADE; CREATE SCHEMA public;" >/dev/null \
    || { echo "[audit] échec du nettoyage des schémas" >&2; exit 1; }
  left=$(psql_admin "SELECT count(*) FROM pg_replication_slots WHERE slot_name='geostudio_cdc_slot'") \
    || { echo "[audit] échec lecture des slots" >&2; exit 1; }
  [ "$left" = "0" ] || { echo "[audit] slot CDC encore présent (actif ?) : $left" >&2; exit 1; }
  # Les erreurs d'objets d'extension postgis sont attendues avec --clean sur un
  # schéma vidé ; on compte les erreurs mais le code de sortie de pg_restore
  # (transmis par docker exec) reste fatal, comme les contrôles positifs ci-dessous.
  rc=0
  docker compose exec -T -e PGPASSWORD="$PG_PASSWORD" postgis \
    pg_restore -h localhost -U gis -d gis --clean --if-exists --no-owner --exit-on-error \
    < "$SNAP/postgres.dump" >/dev/null 2>"$SNAP/.restore.err" || rc=$?
  if [ "$rc" -ne 0 ]; then
    echo "[audit] pg_restore a échoué (code $rc) :" >&2; head -20 "$SNAP/.restore.err" >&2; exit 1
  fi
  rm -f "$SNAP/.restore.err"
  ver=$(psql_admin "SELECT count(*) FROM alembic_version") \
    || { echo "[audit] alembic_version absent après restauration" >&2; exit 1; }
  [ "${ver:-0}" -ge 1 ] || { echo "[audit] alembic_version vide après restauration" >&2; exit 1; }
  echo "[audit] pg_restore OK (alembic_version: $ver ligne)"
  # Le dump restaure `REVOKE USAGE ON SCHEMA public FROM PUBLIC` : les rôles
  # gis_rls/gis_rls_masked perdent alors l'accès au schéma et toute lecture RLS
  # répond 500 (« permission denied for schema public », trouvé par j01-004,
  # confirmé : 500 avant, 200 après le GRANT). Rétabli ici pour l'audit.
  psql_admin "GRANT USAGE ON SCHEMA public TO PUBLIC" >/dev/null \
    || { echo "[audit] échec du GRANT USAGE sur public" >&2; exit 1; }
  # PostGIS vient d'être recréé avec de nouveaux OID : les connexions gardées par PgBouncer ont les
  # anciens en cache et ST_AsMVT y échoue (« Column 'geom' is not of geometry type »).
  psql_admin "SELECT count(pg_terminate_backend(pid)) FROM pg_stat_activity WHERE datname='gis' AND backend_type='client backend' AND pid <> pg_backend_pid()" >/dev/null \
    || { echo "[audit] échec de la fermeture des connexions" >&2; exit 1; }
  for b in "${BUCKETS[@]}"; do
    [ -d "$SNAP/minio/$b" ] || continue
    mc_run "mc mb --ignore-existing l/$b >/dev/null && mc mirror --overwrite --remove --quiet /snap/$b l/$b"
  done

  if [ "$auth" = "oidc" ] && [ -f "$SNAP/personas.env" ]; then
    set -a
    # shellcheck disable=SC1091
    . "$SNAP/personas.env"
    set +a
  fi
  CORE_AUTH_MODE="$auth" VITE_AUTH_MODE="$auth" CORE_ENV=development \
    docker compose up -d keycloak core worker etl-worker cdc-worker shell
  # Remonte aussi tout service arrêté par un agent (ex. worker/minio par t02) :
  # le `up` ciblé ci-dessus ne redémarre que ses cinq services.
  CORE_AUTH_MODE="$auth" VITE_AUTH_MODE="$auth" CORE_ENV=development \
    docker compose up -d

  for svc in core worker etl-worker cdc-worker shell keycloak; do
    for _ in $(seq 1 60); do
      state=$(docker inspect "$(docker compose ps -q "$svc")" --format '{{.State.Health.Status}}' 2>/dev/null || echo none)
      [ "$state" = "healthy" ] && break
      sleep 3
    done
    [ "$state" = "healthy" ] || { echo "[audit] $svc jamais healthy (état: $state)" >&2; exit 1; }
  done
  echo "[audit] stack restaurée, mode auth=$auth"
}

case "${1:-}" in
  snapshot) cmd_snapshot ;;
  reset) shift; cmd_reset "$@" ;;
  mc) mc_run "$2" ;;
  *) echo "usage: $0 snapshot | reset [--auth mock|oidc] | mc '<commande mc>'" >&2; exit 2 ;;
esac
