#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# OPS-04 : « Essayer en cinq minutes » du README, mot pour mot, sur images publiées (aucune
# compilation), jusqu'à tous les services sains, dans le budget.
# Usage : scripts/ci/try-five-minutes.sh <checkout> [budget_s]
set -euo pipefail
[ "$#" -ge 1 ] || { echo "usage : $0 <checkout> [budget_s=300]" >&2; exit 2; }
cd "$1"
BUDGET="${2:-300}"
t0=$SECONDS
./scripts/bootstrap-env.sh
trap 'docker compose down -v --remove-orphans >/dev/null 2>&1 || true' EXIT
docker compose up -d --wait
if docker compose ps --format '{{.Image}}' | grep -q ':local$'; then
  echo "✗ image :local démarrée : « Essayer » a compilé" >&2; exit 1
fi
elapsed=$((SECONDS - t0))
echo "Essayer : stack saine en ${elapsed} s (budget ${BUDGET} s)"
[ "$elapsed" -le "$BUDGET" ] || { echo "✗ budget de ${BUDGET} s dépassé" >&2; exit 1; }
