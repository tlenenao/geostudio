#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# T07 : tests de chaos — arrêt brutal (`docker kill`) du worker, de PgBouncer et de MinIO
# EN PLEIN import, puis vérification que la plateforme se rétablit seule (détail du
# scénario et des invariants : scripts/replay/chaos_probe.py).
#
# DESTRUCTIF mais CONFINÉ : projet compose dédié (CHAOS_PROJECT, défaut `chaos`), volumes,
# réseau et .env générés (.replay-results/chaos/env). Ne lit ni ne modifie ./.env ; refuse le
# projet `geostudio` et les ports occupés. Réutilise la surcouche de ports du drill.
#
#   scripts/replay/chaos.sh                          # 3 cibles, images publiées `edge`
#   CHAOS_TARGETS="pgbouncer" scripts/replay/chaos.sh
#   CHAOS_PORT_OFFSET=10000 CHAOS_BUILD=1 scripts/replay/chaos.sh   # poste de dev, sources
#   scripts/replay/chaos.sh --list                   # cibles disponibles
#
# Sortie : .replay-results/chaos/result.json ; code != 0 si un scénario échoue.
set -euo pipefail
TARGETS=(worker pgbouncer minio)
[ "${1:-}" = --list ] && { printf '%s\n' "${TARGETS[@]}"; exit 0; }
cd "$(dirname "$0")/../.."

PROJECT="${CHAOS_PROJECT:-chaos}"
case "$PROJECT" in geostudio | "") echo "refus : projet '$PROJECT' = stack de référence" >&2; exit 2 ;; esac
# shellcheck source=scripts/lib/common.sh
. scripts/lib/common.sh
read -r -a RUN_TARGETS <<< "${CHAOS_TARGETS:-${TARGETS[*]}}"
OFF="${CHAOS_PORT_OFFSET:-0}"
OUT="$PWD/.replay-results/chaos"; mkdir -p "$OUT"; ENVF="$OUT/env"
CORE_PORT=$((8200 + OFF)); MINIO_PORT=$((9000 + OFF)); MINIO_CONSOLE_PORT=$((9001 + OFF))
for p in $CORE_PORT $MINIO_PORT $MINIO_CONSOLE_PORT; do
  if ss -ltn "sport = :$p" | grep -q LISTEN; then echo "refus : port $p occupé (CHAOS_PORT_OFFSET)" >&2; exit 2; fi
done

cat > "$ENVF" <<EOF
GEOSTUDIO_VERSION=${CHAOS_IMAGE_TAG:-edge}
PG_PASSWORD=$(openssl rand -hex 12)
MINIO_USER=chaos-$(openssl rand -hex 4)
MINIO_PASSWORD=$(openssl rand -hex 12)
KC_PASSWORD=$(openssl rand -hex 12)
$(role_password_lines)
DOMAIN=localhost
CORE_AUTH_MODE=mock
CORE_ENV=development
CORE_SECRETS_MASTER_KEY=AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=
CORE_BASE_URL=http://localhost:$CORE_PORT
S3_PUBLIC_ENDPOINT_URL=http://localhost:$MINIO_PORT
CORE_LLM_PROVIDER=
DRILL_CORE_PORT=$CORE_PORT
DRILL_MINIO_PORT=$MINIO_PORT
DRILL_MINIO_CONSOLE_PORT=$MINIO_CONSOLE_PORT
DRILL_KC_PORT=$((8180 + OFF))
DRILL_SHELL_PORT=$((8300 + OFF))
DRILL_REALM_FILE=$PWD/deploy/keycloak/geostudio-realm.json
EOF
DC=(docker compose -p "$PROJECT" --env-file "$ENVF" -f docker-compose.yml)
[ "${CHAOS_BUILD:-0}" = 1 ] && DC+=(-f docker-compose.build.yml)
DC+=(-f deploy/drill/docker-compose.drill.yml)

cleanup() {
  local rc=$?
  [ "${CHAOS_KEEP:-0}" = 1 ] && { echo "[chaos] CHAOS_KEEP=1 : projet $PROJECT conservé" >&2; return; }
  "${DC[@]}" down -v --remove-orphans >/dev/null 2>&1 || true
  rm -f "$ENVF"
  return $rc
}
trap cleanup EXIT

echo "[chaos] 0 : démarrage du projet $PROJECT (ports +$OFF)"
if [ "${CHAOS_BUILD:-0}" = 1 ]; then "${DC[@]}" build postgis minio core >/dev/null
else "${DC[@]}" pull --quiet postgis minio core; fi
"${DC[@]}" up -d core worker
for _ in $(seq 1 90); do curl -sf "http://localhost:$CORE_PORT/health" >/dev/null && break; sleep 5; done
curl -sf "http://localhost:$CORE_PORT/health" >/dev/null || { echo "[chaos] cœur jamais prêt" >&2; exit 1; }
# Le worker applique le schéma de la file au démarrage : avant, tout import répond 503.
worker_ok() { [ "$("${DC[@]}" ps --format '{{.Health}}' worker)" = healthy ]; }
for _ in $(seq 1 60); do worker_ok && break; sleep 3; done
worker_ok || { echo "[chaos] worker jamais sain" >&2; exit 1; }

RESULTS=()
RC=0
for t in "${RUN_TARGETS[@]}"; do
  echo "[chaos] arrêt brutal de '$t' en plein import"
  set +e
  res="$(python3 scripts/replay/chaos_probe.py --core "http://localhost:$CORE_PORT" \
    --compose "${DC[*]}" --target "$t" --features "${CHAOS_FEATURES:-150000}")"; rc=$?
  set -e
  echo "[chaos]    $res"
  [ "$rc" -eq 0 ] || RC=1
  [ -n "$res" ] || res="$(printf '{"target":"%s","failures":["sonde en erreur (%s)"]}' "$t" "$rc")"
  RESULTS+=("$res")
done
( IFS=,; echo "[${RESULTS[*]}]" ) | python3 -m json.tool > "$OUT/result.json"
[ "$RC" -eq 0 ] && echo "[chaos] OK" || echo "[chaos] ÉCHEC (cf. $OUT/result.json)" >&2
exit "$RC"
