#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# OPS-04 : « Essayer en cinq minutes » du README, mot pour mot, sur images publiées (aucune
# compilation), jusqu'à tous les services sains, dans le budget.
# Usage : scripts/ci/try-five-minutes.sh <checkout> [budget_s]
set -euo pipefail
[ "$#" -ge 1 ] || { echo "usage : $0 <checkout> [budget_s=300]" >&2; exit 2; }
RUNNER_OVERLAY="$(cd "$(dirname "$0")/../.." && pwd)/deploy/ci/docker-compose.runner.yml"
cd "$1"
# Seul écart avec le README : port 443 publié sur 127.0.0.1 (cf. l'en-tête de l'overlay).
export COMPOSE_FILE="docker-compose.yml:$RUNNER_OVERLAY"
BUDGET="${2:-300}"
t0=$SECONDS
./scripts/bootstrap-env.sh
trap 'docker compose down -v --remove-orphans >/dev/null 2>&1 || true' EXIT
# --wait seul attend sans fin un service qui ne devient jamais sain : borné au budget restant.
docker compose up -d --wait --wait-timeout "$(( BUDGET - (SECONDS - t0) > 1 ? BUDGET - (SECONDS - t0) : 1 ))"
# Sortie capturée : sous pipefail, un SIGPIPE de docker (grep -q sort tôt) masquerait le défaut.
images="$(docker compose ps --format '{{.Image}}')"
if grep -q ':local$' <<<"$images"; then
  echo "✗ image :local démarrée : « Essayer » a compilé" >&2; exit 1
fi
elapsed=$((SECONDS - t0))
echo "Essayer : stack saine en ${elapsed} s (budget ${BUDGET} s)"
[ "$elapsed" -le "$BUDGET" ] || { echo "✗ budget de ${BUDGET} s dépassé" >&2; exit 1; }
