#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# O10 : drill d'astreinte — une alerte de bout en bout (règle Grafana → politique → contact point
# webhook → canal), délai consigné. Grafana 13 refuse tout POST d'alerte sur son Alertmanager
# interne (R07) : on passe par une règle sonde toujours en alerte, comme scripts/ci/cold-install.sh.
#   scripts/replay/alert-drill.sh                  # Grafana jetable (image et provisioning d'alerte
#                                                  # du compose) + puits webhook local ; mesure le délai
#   ALERT_DRILL_FALSIFY=1 scripts/replay/alert-drill.sh   # webhook injoignable : DOIT échouer
#   ALERT_DRILL_STACK=1 scripts/replay/alert-drill.sh     # stack compose en cours : sonde injectée
#     dans otel-lgtm, vers le VRAI canal (GRAFANA_ALERT_WEBHOOK_URL) ; réception à constater dans le
#     canal, sonde retirée après ALERT_DRILL_HOLD_S (défaut 120 s)
set -euo pipefail
cd "$(dirname "$0")/../.."
OUT="$PWD/.replay-results/alert-drill"
TIMEOUT="${ALERT_DRILL_TIMEOUT_S:-180}"
mkdir -p "$OUT"; : > "$OUT/alerts.jsonl"; rm -f "$OUT/result.json"

# Règle sonde : vector(1) > 0, évaluée toutes les 10 s, label slo (route de policies.yaml).
probe() {
  # shellcheck disable=SC2016 # variables développées dans le conteneur
  "$@" sh -c '
    g() { curl -fsS -u "admin:${GF_PW}" -H "Content-Type: application/json" "$@"; }
    G="http://localhost:3000${GF_SUB}/api"
    g -X POST "$G/folders" -d "{\"uid\":\"alert-drill\",\"title\":\"alert-drill\"}" &&
    g -X PUT "$G/v1/provisioning/folder/alert-drill/rule-groups/probe" -d "{
      \"title\":\"probe\",\"interval\":10,\"rules\":[{\"uid\":\"alert-drill-probe\",\"title\":\"alert-drill-probe\",
      \"condition\":\"B\",\"for\":\"0s\",\"noDataState\":\"Alerting\",\"execErrState\":\"Alerting\",
      \"labels\":{\"slo\":\"probe\"},\"data\":[
        {\"refId\":\"A\",\"datasourceUid\":\"prometheus\",\"relativeTimeRange\":{\"from\":60,\"to\":0},
         \"model\":{\"expr\":\"vector(1)\",\"instant\":true,\"refId\":\"A\"}},
        {\"refId\":\"B\",\"datasourceUid\":\"__expr__\",\"model\":{\"type\":\"threshold\",\"expression\":\"A\",
         \"conditions\":[{\"evaluator\":{\"type\":\"gt\",\"params\":[0]}}],\"refId\":\"B\"}}]}]}"' >/dev/null
}
unprobe() {
  # shellcheck disable=SC2016
  "$@" sh -c 'curl -fsS -u "admin:${GF_PW}" -X DELETE \
    "http://localhost:3000${GF_SUB}/api/folders/alert-drill?forceDeleteRules=true"' >/dev/null
}

if [ "${ALERT_DRILL_STACK:-0}" = "1" ]; then
  PW="$(grep '^GRAFANA_ADMIN_PASSWORD=' .env | cut -d= -f2-)"
  EXEC=(docker compose exec -T -e GF_PW="$PW" -e GF_SUB=/admin/grafana otel-lgtm)
  probe "${EXEC[@]}"
  trap 'unprobe "${EXEC[@]}" || true' EXIT
  echo "Sonde injectée $(date -Is) : vérifier sa réception (alert-drill-probe) dans le canal configuré."
  sleep "${ALERT_DRILL_HOLD_S:-120}"
  exit 0
fi

IMAGE="$(awk '/^  otel-lgtm:/{f=1} f && /image:/{print $2; exit}' docker-compose.yml)"
NAME=alert-drill-grafana
PORT="${ALERT_DRILL_SINK_PORT:-18098}"
# host-gateway : passerelle du pont sous Docker Engine, hôte WSL sous Docker Desktop.
URL="http://host.docker.internal:${PORT}/alert"
[ "${ALERT_DRILL_FALSIFY:-0}" = "1" ] && URL="http://127.0.0.1:1/injoignable"
PW="$(openssl rand -hex 16)"
python3 scripts/ci/alert-sink.py "$OUT/alerts.jsonl" "$PORT" &
SINK=$!
trap 'kill $SINK 2>/dev/null || true; docker rm -f $NAME >/dev/null 2>&1 || true' EXIT
docker rm -f "$NAME" >/dev/null 2>&1 || true
docker run -d --name "$NAME" --add-host=host.docker.internal:host-gateway -e GRAFANA_ALERT_WEBHOOK_URL="$URL" -e GF_SECURITY_ADMIN_PASSWORD="$PW" \
  -v "$PWD/deploy/observability/grafana/provisioning/alerting:/otel-lgtm/grafana/conf/provisioning/alerting" \
  "$IMAGE" >/dev/null
EXEC=(docker exec -e GF_PW="$PW" -e GF_SUB= "$NAME")
timeout 180 sh -c "until docker exec $NAME curl -fs -o /dev/null http://localhost:3000/api/health; do sleep 2; done"
probe "${EXEC[@]}"
t0=$SECONDS
delay=""
while [ $((SECONDS - t0)) -lt "$TIMEOUT" ]; do
  if grep -q '"alertname": "alert-drill-probe"' "$OUT/alerts.jsonl" &&
     grep -q '"status": "firing"' "$OUT/alerts.jsonl"; then delay=$((SECONDS - t0)); break; fi
  sleep 1
done
[ -n "$delay" ] || { echo "✗ alerte sonde jamais reçue par le webhook (${TIMEOUT} s)" >&2; exit 1; }
printf '{"image":"%s","delay_s":%d,"at":"%s"}\n' "$IMAGE" "$delay" "$(date -Is)" > "$OUT/result.json"
echo "✓ Alerte reçue par le webhook ${delay} s après la création de la règle sonde."
