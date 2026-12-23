#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# REV-438 : un compte MinIO par service, borné par une politique ; le compte root ne sort plus
# du couple minio/minio-init. Idempotent (rejoué à chaque `up`) : `user add` remet le secret
# de .env, `policy create` remplace le document. Lancé par le service `minio-init`
# (image geostudio-backup, qui embarque `mc`).
set -eu

: "${MINIO_ROOT_USER:?}" "${MINIO_ROOT_PASSWORD:?}"
: "${MINIO_APP_PASSWORD:?}" "${MINIO_EXPORT_PASSWORD:?}" "${MINIO_CDC_PASSWORD:?}" "${MINIO_TITILER_PASSWORD:?}"
MINIO_URL="${MINIO_URL:-http://minio:9000}"
export MC_CONFIG_DIR="${MC_CONFIG_DIR:-/tmp/mc}"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

# Secret root sur stdin, jamais en argument (visible dans ps).
printf '%s\n' "$MINIO_ROOT_PASSWORD" | mc alias set geostudio "$MINIO_URL" "$MINIO_ROOT_USER" >/dev/null

rw() { # rw <ressources JSON> : tout sur les buckets nommés
  printf '{"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Action": ["s3:*"], "Resource": [%s]}' "$1"
}

# geostudio-app (core, worker, etl-worker) : tous les buckets de l'application, sauf les
# sauvegardes (un cœur compromis ne doit pas pouvoir effacer ce qui sert à le restaurer).
{ rw '"arn:aws:s3:::geostudio-*", "arn:aws:s3:::geostudio-*/*"'
  printf ', {"Effect": "Deny", "Action": ["s3:*"], "Resource": ["arn:aws:s3:::geostudio-backups*"]}]}'
} > "$work/geostudio-app.json"
{ rw '"arn:aws:s3:::geostudio-exports", "arn:aws:s3:::geostudio-exports/*"'; printf ']}'; } > "$work/geostudio-export.json"
{ rw '"arn:aws:s3:::geostudio-cdc", "arn:aws:s3:::geostudio-cdc/*"'; printf ']}'; } > "$work/geostudio-cdc.json"
# titiler ne fait que lire les COG publiés.
printf '%s' '{"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Action": ["s3:GetObject", "s3:ListBucket", "s3:GetBucketLocation"], "Resource": ["arn:aws:s3:::geostudio-raster", "arn:aws:s3:::geostudio-raster/*", "arn:aws:s3:::geostudio-terrain3d", "arn:aws:s3:::geostudio-terrain3d/*"]}]}' \
  > "$work/geostudio-titiler.json"

account() { # account <utilisateur = nom de politique> <secret>
  mc admin policy create geostudio "$1" "$work/$1.json" >/dev/null
  mc admin user add geostudio "$1" "$2" >/dev/null
  # MinIO refuse d'attacher une politique déjà attachée : seul `user info` tranche.
  if ! mc admin policy attach geostudio "$1" --user "$1" >/dev/null 2>&1; then
    mc admin user info geostudio "$1" | grep -q "^PolicyName:.*$1" || {
      echo "✗ politique $1 non attachée au compte $1" >&2
      exit 1
    }
  fi
  echo "✓ compte MinIO $1"
}

account geostudio-app "$MINIO_APP_PASSWORD"
account geostudio-export "$MINIO_EXPORT_PASSWORD"
account geostudio-cdc "$MINIO_CDC_PASSWORD"
account geostudio-titiler "$MINIO_TITILER_PASSWORD"
