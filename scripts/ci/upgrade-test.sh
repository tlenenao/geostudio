#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Porte V5 : installe <from-tag> sur images publiées, seed (stack-smoke de N-1), empreintes,
# scripts/upgrade.sh vers <to-image-tag> depuis le checkout <to-ref>, empreintes identiques,
# puis stack-smoke de N. Runner jetable : projet compose dédié, `down -v` en sortie.
# N-1 est installé par TAG (v0.2.0 n'a pas de docker-compose.digests.yml en asset).
# Usage : scripts/ci/upgrade-test.sh v0.2.0 <sha|tag> <tag d'images : vX.Y.Z|edge>
set -euo pipefail
[ "$#" -eq 3 ] || { echo "usage : $0 <from-tag> <to-ref> <to-image-tag>" >&2; exit 2; }
FROM="$1"; TO_REF="$2"; TO_TAG="$3"
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
WORK="$(mktemp -d)"
OUT="$REPO/.replay-results/upgrade"
OVERRIDE="$REPO/deploy/upgrade/docker-compose.upgrade-test.yml"
mkdir -p "$OUT"
export COMPOSE_PROJECT_NAME=upgtest
cleanup() {
  (cd "$WORK/to" 2>/dev/null && docker compose down -v --remove-orphans) || true
  (cd "$WORK/from" 2>/dev/null && docker compose down -v --remove-orphans) || true
  git -C "$REPO" worktree remove --force "$WORK/from" 2>/dev/null || true
  git -C "$REPO" worktree remove --force "$WORK/to" 2>/dev/null || true
}
trap cleanup EXIT
t0=$SECONDS

git -C "$REPO" worktree add --detach "$WORK/from" "$FROM"
git -C "$REPO" worktree add --detach "$WORK/to" "$TO_REF"

# ── N-1 : instance « prod » sur images publiées ──
cd "$WORK/from"
./scripts/bootstrap-env.sh
age_out="$(docker run --rm --entrypoint age-keygen "ghcr.io/tlenenao/geostudio-backup:${FROM}" 2>/dev/null)"
age_pub="$(printf '%s\n' "$age_out" | sed -n 's/^# public key: //p')"
[ -n "$age_pub" ] || { echo "✗ clé age non générée" >&2; exit 1; }
# CORE_ETL_ENABLED par .env et non par l'override : etl-worker (v0.4) n'existe pas en N-1, une
# entrée de service dans l'override y casserait `docker compose config`.
sed -i -e "s|^GEOSTUDIO_VERSION=.*|GEOSTUDIO_VERSION=${FROM}|" \
       -e "s|^BACKUP_AGE_RECIPIENT=.*|BACKUP_AGE_RECIPIENT=${age_pub}|" \
       -e "s|^CORE_ETL_ENABLED=.*|CORE_ETL_ENABLED=true|" .env
cat >> .env <<EOF2
COMPOSE_PROJECT_NAME=upgtest
GEOSTUDIO_PUBLIC_HOST=upgrade.test
TS_AUTHKEY=unused
CORE_APPEXPORT_ENABLED=true
S3_PUBLIC_ENDPOINT_URL=http://localhost:9000
EOF2
# v0.2.x : pas de COMPOSE_FILE ; le tunnel (Tailscale) n'est pas démarré.
FROM_FILES=(-f docker-compose.yml -f docker-compose.prod.yml -f "$OVERRIDE")
services="$(docker compose "${FROM_FILES[@]}" config --services | grep -vx -e tunnel)"
# shellcheck disable=SC2086 # liste de services
docker compose "${FROM_FILES[@]}" up -d $services
docker compose "${FROM_FILES[@]}" --profile appexport run --rm appexport-runtime-builder
"$WORK/from/scripts/ci/stack-smoke.sh"

DSN="postgresql+psycopg://gis:$(grep '^PG_PASSWORD=' .env | cut -d= -f2-)@127.0.0.1:55432/gis"
(cd "$REPO/core" && uv run python scripts/upgrade_snapshot.py snapshot "$DSN" "$OUT/before.json")

# ── Montée depuis le checkout cible, même .env, mêmes volumes ──
cp .env "$WORK/to/.env"
cd "$WORK/to"
# COMPOSE_FILE seul (pas de tunnel en CI) : les profils (appexport, raster pour titiler) sont
# déduits par upgrade.sh, comme sur une vraie instance v0.2/v0.3 (revue finale OPS I1).
cat >> .env <<EOF2
COMPOSE_FILE=docker-compose.yml:docker-compose.prod.yml:deploy/ingress/proxy.yml:${OVERRIDE}
TRUSTED_PROXY_IPS=127.0.0.1/32
GEOSTUDIO_HTTP_BIND=127.0.0.1:8080
EOF2
# Une image `edge` n'a pas de Release GitHub, et la Release de vX.Y.Z est créée APRÈS ce test :
# images tirées par tag ; la vérification cosign reste active.
GEOSTUDIO_ALLOW_UNPINNED=1 ./scripts/upgrade.sh "$TO_TAG"

(cd "$REPO/core" && uv run python scripts/upgrade_snapshot.py verify "$DSN" "$OUT/before.json" \
  --allow "$WORK/to/deploy/upgrade/expected-changes.json" --version "$TO_TAG")
"$WORK/to/scripts/ci/stack-smoke.sh"

printf '{"from":"%s","to":"%s","images":"%s","seconds":%d,"result":"ok"}\n' \
  "$FROM" "$TO_REF" "$TO_TAG" "$((SECONDS - t0))" > "$OUT/result.json"
echo "✓ Montée ${FROM} → ${TO_TAG} : données identiques, fumée verte."
