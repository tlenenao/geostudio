#!/usr/bin/env bash
# SEC-12 (D10) : DAST de l'API du cœur — schemathesis génère des requêtes depuis l'OpenAPI servie
# et échoue sur toute réponse 5xx. Bloquant dans le job CI `stack-smoke` (stack en mode mock :
# couvre les routes) et dans la nocturne via dast-oidc.sh (jeton Keycloak réel, REV-457). Défauts connus : dast-known-failures.txt, chacun
# suivi par un REV-nnn du backlog (test_every_known_dast_failure_is_tracked_in_the_backlog).
# Usage : scripts/ci/dast.sh [--dry-run]
#   --dry-run : affiche la commande schemathesis (un argument par ligne) sans l'exécuter.
#   Surchargeables : DAST_TOKEN (défaut « dast », accepté en mode mock), DAST_BASE_URL, DAST_MAX_EXAMPLES, SCHEMATHESIS_VERSION, DAST_KNOWN_FAILURES.
set -euo pipefail
BASE_URL="${DAST_BASE_URL:-http://localhost:8200}"
VERSION="${SCHEMATHESIS_VERSION:-4.35.0}"
KNOWN="${DAST_KNOWN_FAILURES:-$(dirname "$0")/dast-known-failures.txt}"

excludes=()
while IFS= read -r line || [ -n "$line" ]; do
  op="${line%%#*}"
  op="${op//[[:space:]]/}"
  [ -n "$op" ] && excludes+=(--exclude-operation-id "$op")
done < "$KNOWN"

# Chemins exclus (pas des défauts, donc pas de REV) :
#   /v1/compliance/ : purge de tenant et effacement RGPD, destructifs pour le reste du run ;
#   /v1/routing/ : 503 RFC 7807 documenté, Valhalla est absent de la stack de fumée ;
#   /v1/geocode{,/batch,/reverse} : appellent en direct un service tiers public (BAN), joignable
#   depuis le runner : ne pas le solliciter depuis la CI. POST /v1/geocode/jobs reste testé (le
#   worker appelle alors la BAN pour les quelques jobs créés).
# Auth : en CORE_AUTH_MODE=mock, tout Bearer est accepté (utilisateur de dev administrateur) ;
# en oidc, DAST_TOKEN porte un vrai jeton (dast-oidc.sh).
cmd=(uvx "schemathesis==${VERSION}" run "${BASE_URL}/openapi.json"
  --url "$BASE_URL"
  --checks not_a_server_error
  --max-examples "${DAST_MAX_EXAMPLES:-5}"
  --header "Authorization: Bearer ${DAST_TOKEN:-dast}"
  --exclude-path-regex '^/v1/(compliance/|routing/|geocode(/batch|/reverse)?$)'
  --request-timeout 30
  "${excludes[@]}")

if [ "${1:-}" = "--dry-run" ]; then
  printf '%s\n' "${cmd[@]}"
  exit 0
fi
exec "${cmd[@]}"
