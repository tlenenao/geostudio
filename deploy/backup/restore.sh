#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
#
# Scripte les étapes 3 (Postgres) et 4 (MinIO) du runbook
# docs/runbooks/2026-07-24-restauration-sauvegardes.md — l'étape 1
# (récupération+déchiffrement de l'archive offsite) reste une opération
# préalable documentée en commandes (spec SP-59 §3.2) : c'est elle qui
# produit le répertoire monté ici en lecture seule.
#
# Invocation (patron backup.sh, image `backup` déjà publiée) :
#   docker compose run --rm \
#     -v "$(pwd)/<horodatage>:/backup/restore:ro" \
#     --entrypoint /usr/local/bin/restore.sh backup <horodatage>
#
# La liste des buckets vient de buckets.sh, partagée avec backup.sh et le drill
# (OPS-03) : plus de copie à maintenir.
set -eu

TS="$1"
# RESTORE_DIR est surchargeable (tests avec doubles) — la valeur de
# production reste /backup/restore (montage du runbook/de l'invocation
# ci-dessus), inchangée par défaut.
RESTORE_DIR="${RESTORE_DIR:-/backup/restore}"
# Mêmes hôtes réglables que backup.sh (AUD-034) ; défauts = services du compose.
PG_HOST="${PG_HOST:-postgis}"
PG_PORT="${PG_PORT:-5432}"
MINIO_URL="${BACKUP_MINIO_URL:-http://minio:9000}"

echo "[restore] ${TS} — début"

# --- Postgres : base applicative ---
# Les rôles gis_rls/gis_rls_masked sont globaux au cluster : absents du dump
# (migrations 0008/0042) et du volume neuf d'un sinistre, ils font échouer
# tous les GRANT du dump (REV-164). Recréés ici, comme le font les migrations.
for role in gis_rls gis_rls_masked; do
  PGPASSWORD="$PG_PASSWORD" psql -h "$PG_HOST" -p "$PG_PORT" -U gis -d gis -v ON_ERROR_STOP=1 -q -c \
    "DO \$\$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '${role}') THEN CREATE ROLE ${role} NOLOGIN; END IF; END \$\$; GRANT ${role} TO current_user"
done
PGPASSWORD="$PG_PASSWORD" pg_restore -h "$PG_HOST" -p "$PG_PORT" -U gis -d gis \
  --clean --if-exists --no-owner "${RESTORE_DIR}/postgres.dump"
# `--clean` recrée PostGIS avec de nouveaux OID : une connexion gardée par PgBouncer a les anciens en
# cache et toute tuile y répond 500. On ferme les connexions restantes, PgBouncer les rouvre.
PGPASSWORD="$PG_PASSWORD" psql -h "$PG_HOST" -p "$PG_PORT" -U gis -d gis -v ON_ERROR_STOP=1 -Atqc \
  "SELECT count(pg_terminate_backend(pid)) FROM pg_stat_activity WHERE datname = 'gis' AND backend_type = 'client backend' AND pid <> pg_backend_pid()" >/dev/null
echo "[restore] postgres.dump restauré."

# --- Keycloak : base dédiée depuis la v0.4 (absente d'une archive v0.2 : Keycloak était dans postgres.dump).
# Objets restaurés propriété de `gis` (--no-owner) côté base applicative : le service db-init
# (core/scripts/db_roles.py) rend leur propriété au migrateur au prochain `docker compose up`. ---
if [ -f "${RESTORE_DIR}/keycloak.dump" ]; then
  PGPASSWORD="$PG_PASSWORD" psql -h "$PG_HOST" -p "$PG_PORT" -U gis -d postgres -v ON_ERROR_STOP=1 -Atc \
    "SELECT 1 FROM pg_database WHERE datname = 'keycloak'" | grep -q 1 \
    || { echo "[restore] base 'keycloak' absente : lancer d'abord 'docker compose run --rm db-init'." >&2; exit 1; }
  PGPASSWORD="$PG_PASSWORD" pg_restore -h "$PG_HOST" -p "$PG_PORT" -U gis -d keycloak \
    --clean --if-exists --no-owner --role=keycloak "${RESTORE_DIR}/keycloak.dump"
  echo "[restore] keycloak.dump restauré."
else
  echo "[restore] archive sans keycloak.dump (v0.2) : les données Keycloak sont dans postgres.dump (base gis)."
  echo "[restore] Les déplacer ensuite avec scripts/keycloak-move-db.sh avant de démarrer keycloak."
fi

# --- MinIO : liste partagée (buckets.sh), sourcée avant la boucle. ---
mc alias set local "$MINIO_URL" "$MINIO_USER" "$MINIO_PASSWORD" >/dev/null
# shellcheck source=deploy/backup/buckets.sh
. "$(dirname "$0")/buckets.sh"
# shellcheck disable=SC2086 # découpage voulu : un nom de bucket par mot
for bucket in $BACKUP_BUCKETS; do
  mc mb --ignore-existing "local/${bucket}"
  b="${RESTORE_DIR}/minio/${bucket}"
  # Garde contre le glob vide (bug déjà rencontré et documenté par le
  # runbook, §1.2 de la spec) : si l'archive ne contient aucun fichier pour
  # ce bucket (jamais utilisé avant le sinistre), son répertoire est absent
  # — sans cette garde, `mc mirror` recevrait un chemin littéral inexistant
  # et échouerait.
  [ -d "$b" ] || continue
  mc mirror --overwrite --quiet "$b" "local/${bucket}"
done
echo "[restore] buckets MinIO recréés et repeuplés."

# --- Garde base <-> bucket (REV-268) : toute clé que la base restaurée
# référence doit exister dans son bucket. Une base et des buckets issus de
# sauvegardes de dates différentes donnent des pièces jointes/tuiles/icônes
# fantômes que rien ne signalerait. On liste tout puis on sort non nul. ---
CHECK_TMP="$(mktemp -d)"
trap 'rm -rf "$CHECK_TMP"' EXIT
MISSING_TOTAL=0
check_refs() {
  bucket="$1"
  sql="$2"
  PGPASSWORD="$PG_PASSWORD" psql -h "$PG_HOST" -p "$PG_PORT" -U gis -d gis -v ON_ERROR_STOP=1 -At -c "$sql" \
    | sort -u > "${CHECK_TMP}/refs"
  [ -s "${CHECK_TMP}/refs" ] || return 0
  mc find "local/${bucket}" | sed "s#^local/${bucket}/##" | sort -u > "${CHECK_TMP}/have"
  comm -23 "${CHECK_TMP}/refs" "${CHECK_TMP}/have" > "${CHECK_TMP}/missing"
  if [ -s "${CHECK_TMP}/missing" ]; then
    n="$(wc -l < "${CHECK_TMP}/missing" | tr -d ' ')"
    echo "[restore] ERREUR : ${n} objet(s) référencé(s) en base absent(s) de ${bucket} :" >&2
    sed 's/^/[restore]   /' "${CHECK_TMP}/missing" >&2
    MISSING_TOTAL=$((MISSING_TOTAL + n))
  fi
}
check_refs "${S3_UPLOADS_BUCKET:-geostudio-uploads}" \
  "SELECT source_key FROM ingestion_jobs WHERE status IN ('pending','running','cancel_requested') AND created_at > now() - interval '7 days'"
check_refs "${S3_ATTACHMENTS_BUCKET:-geostudio-attachments}" \
  "SELECT s3_key FROM attachments"
check_refs "${S3_MAPICONS_BUCKET:-geostudio-mapicons}" \
  "SELECT s3_key FROM map_icons"
check_refs "${S3_TILESET3D_BUCKET:-geostudio-tileset3d}" \
  "SELECT source_key FROM tileset3d_jobs WHERE status = 'done' AND item_id IN (SELECT id FROM items)"
check_refs "${S3_TERRAIN3D_BUCKET:-geostudio-terrain3d}" \
  "SELECT converted_key FROM terrain3d_jobs WHERE status = 'done' AND converted_key IS NOT NULL AND item_id IN (SELECT id FROM items)"
check_refs "${S3_RASTER_BUCKET:-geostudio-raster}" \
  "SELECT source_key FROM raster_assets WHERE item_id IN (SELECT id FROM items)"
if [ "$MISSING_TOTAL" -gt 0 ]; then
  echo "[restore] ${TS} — ÉCHEC : ${MISSING_TOTAL} objet(s) référencé(s) manquant(s) (base et buckets incohérents)." >&2
  exit 1
fi
echo "[restore] cohérence base <-> buckets vérifiée."

echo "[restore] ${TS} — restauration Postgres + MinIO terminée."
echo "[restore] Étapes restantes (manuelles, hors périmètre de ce script) :"
echo "[restore]   1. docker compose ... up -d   (démarrer le reste de la stack)."
echo "[restore]   2. Vérifier la reconnexion OIDC réelle — voir le runbook, section OIDC."
