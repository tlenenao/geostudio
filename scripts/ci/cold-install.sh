#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Porte V4 : machine vierge (runner) → install.sh sur images publiées (aucun build) → login OIDC
# réel → création de carte, chronométré (budget 900 s). Entrée réseau `proxy` derrière un Caddy
# TLS local (certificats internes) qui joue le reverse-proxy d'une DSI. Prouve aussi la chaîne
# d'alerte : une alerte injectée dans l'Alertmanager de Grafana arrive au webhook configuré.
# Usage : scripts/ci/cold-install.sh <tag> <checkout du tag>
set -euo pipefail
[ "$#" -eq 2 ] || { echo "usage : $0 <tag> <checkout du tag>" >&2; exit 2; }
TAG="$1"; DIR="$(cd "$2" && pwd)"
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="$REPO/.replay-results/cold-install"
HOST=geostudio.test
BUDGET="${COLD_INSTALL_BUDGET_S:-900}"
ADMIN=admin@geostudio.test
mkdir -p "$OUT"; : > "$OUT/alerts.jsonl"; rm -f "$OUT/result.json"
t0=$SECONDS
fail() { echo "✗ $*" >&2; exit 1; }

grep -q " ${HOST}\$" /etc/hosts || echo "127.0.0.1 ${HOST}" | sudo tee -a /etc/hosts >/dev/null
python3 "$REPO/scripts/ci/alert-sink.py" "$OUT/alerts.jsonl" 18099 &
trap 'kill $! 2>/dev/null || true; docker rm -f cold-caddy >/dev/null 2>&1 || true' EXIT
# Grafana (conteneur) joint le puits de l'hôte par la passerelle du pont Docker par défaut.
GW="$(docker network inspect bridge -f '{{(index .IPAM.Config 0).Gateway}}')"
# `bind` : un service du runner GitHub tient parfois 127.0.0.2:443, qui interdit 0.0.0.0:443.
printf '%s {\n  bind 127.0.0.1\n  tls internal\n  reverse_proxy 127.0.0.1:8080\n}\n' "$HOST" > "$OUT/Caddyfile"
docker run -d --name cold-caddy --network host -v "$OUT/Caddyfile:/etc/caddy/Caddyfile:ro" caddy:2.11.9 >/dev/null

cd "$DIR"
INSTALL_YES=1 INSTALL_INGRESS=proxy INSTALL_HTTP_BIND=127.0.0.1:8080 \
INSTALL_TRUSTED_PROXY_IPS="127.0.0.1/32,172.16.0.0/12" \
GEOSTUDIO_PUBLIC_HOST="$HOST" GEOSTUDIO_VERSION="$TAG" \
INSTALL_PROFILES=observability INSTALL_SEED_DEMO=0 INSTALL_CORE_ETL_ENABLED=0 \
INSTALL_ADMIN_EMAIL="$ADMIN" INSTALL_ALERT_WEBHOOK_URL="http://${GW}:18099/alert" BACKUP_S3_ENDPOINT="" \
  ./scripts/install.sh 2>&1 | tee "$OUT/install.log"

# Aucune image construite sur l'hôte, toutes épinglées par digest (COMPOSE_FILE est dans .env).
# Sorties capturées avant grep -q : sous pipefail, un SIGPIPE de l'émetteur (grep -q sort tôt)
# rendrait le pipeline faux et masquerait le défaut.
images="$(docker compose ps --format '{{.Image}}')"
if grep -q ':local$' <<<"$images"; then fail "image :local démarrée (build sur l'hôte)"; fi
pinned=true
unpinned="$(docker compose config --images | grep 'ghcr.io/tlenenao/' | grep -v '@sha256:' || true)"
if [ -n "$unpinned" ]; then
  pinned=false
  [ "${COLD_ALLOW_UNPINNED:-0}" = "1" ] || fail "image GeoStudio non épinglée par digest"
fi

# Mot de passe admin définitif (l'installeur crée un mot de passe temporaire).
# Politique du realm : 15 caractères au moins, hors liste de mots de passe refusés (REV-418).
ADMIN_PW="$(openssl rand -hex 16)"
# S02/REV-414 : `admin` du realm master a l'OTP imposé ; client de service de l'installeur.
# shellcheck disable=SC2016 # variables développées dans le conteneur
printf '%s\n%s\n' "$(grep '^KC_AUTOMATION_CLIENT_SECRET=' .env | cut -d= -f2-)" "$ADMIN_PW" | docker compose exec -T keycloak sh -c \
  'IFS= read -r KC_CLI_CLIENT_SECRET; IFS= read -r NEW; export KC_CLI_CLIENT_SECRET
   "$0" config credentials --server http://localhost:8080/auth --realm master --client geostudio-automation &&
   "$0" set-password -r geostudio --username "$1" --new-password "$NEW"' \
  /opt/keycloak/bin/kcadm.sh "$ADMIN" >/dev/null

# R07 : install.sh rend la main quand le cœur répond ; Traefik ne route le shell qu'une fois sain
# (premier healthcheck à 30 s) : la spec tomberait sur un 404 sans jamais rediriger vers le login.
timeout 120 sh -c "until curl -fsk -o /dev/null https://${HOST}/; do sleep 2; done" \
  || fail "https://${HOST}/ ne répond pas 120 s après l'installation"
# Certificats internes de Caddy : la spec ignore les erreurs TLS (ignoreHTTPSErrors).
(cd "$REPO/shell" && OIDC_SHELL_URL="https://${HOST}" COLD_ADMIN_USER="$ADMIN" COLD_ADMIN_PASSWORD="$ADMIN_PW" \
  npx playwright test -c playwright.oidc.config.ts e2e-oidc/cold-install.spec.ts)
elapsed=$((SECONDS - t0))
[ "$elapsed" -le "$BUDGET" ] || fail "installation + premier parcours en ${elapsed} s > ${BUDGET} s"

# Chaîne d'alerte : règle sonde toujours en alerte (label slo → politique → webhook). Grafana 13
# n'accepte aucun POST d'alerte sur son Alertmanager interne (R07, premier rejeu réel : 400).
# shellcheck disable=SC2016
docker compose exec -T -e GRAFANA_ADMIN_PASSWORD="$(grep '^GRAFANA_ADMIN_PASSWORD=' .env | cut -d= -f2-)" otel-lgtm sh -c '
  g() { curl -fsS -u "admin:${GRAFANA_ADMIN_PASSWORD}" -H "Content-Type: application/json" "$@"; }
  G=http://localhost:3000/admin/grafana/api
  g -X POST "$G/folders" -d "{\"uid\":\"cold-install\",\"title\":\"cold-install\"}" &&
  g -X PUT "$G/v1/provisioning/folder/cold-install/rule-groups/probe" -d "{
    \"title\":\"probe\",\"interval\":10,\"rules\":[{\"uid\":\"cold-install-probe\",\"title\":\"cold-install-probe\",
    \"condition\":\"B\",\"for\":\"0s\",\"noDataState\":\"Alerting\",\"execErrState\":\"Alerting\",
    \"labels\":{\"slo\":\"probe\"},\"data\":[
      {\"refId\":\"A\",\"datasourceUid\":\"prometheus\",\"relativeTimeRange\":{\"from\":60,\"to\":0},
       \"model\":{\"expr\":\"vector(1)\",\"instant\":true,\"refId\":\"A\"}},
      {\"refId\":\"B\",\"datasourceUid\":\"__expr__\",\"model\":{\"type\":\"threshold\",\"expression\":\"A\",
       \"conditions\":[{\"evaluator\":{\"type\":\"gt\",\"params\":[0]}}],\"refId\":\"B\"}}]}]}"' >/dev/null
alert=false
for _ in $(seq 1 36); do
  grep -q cold-install-probe "$OUT/alerts.jsonl" && { alert=true; break; }
  sleep 5
done
[ "$alert" = true ] || fail "alerte sonde jamais reçue par le webhook (180 s)"

printf '{"tag":"%s","seconds":%d,"pinned":%s,"alert_received":%s}\n' "$TAG" "$elapsed" "$pinned" "$alert" > "$OUT/result.json"
echo "✓ Installation à froid ${TAG} : ${elapsed} s (budget ${BUDGET} s), alerte reçue."
