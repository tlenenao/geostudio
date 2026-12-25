#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# T2.3 : latence p95 des 6 routes chaudes sur la stack de fumée (mêmes conteneurs que le job
# stack-smoke de ci.yml). Rejoue stack-smoke.sh (qui amorce collection et carte) puis mesure.
# Usage : scripts/ci/api-bench.sh [sortie.json]   (CORE_URL surchargeable)
set -euo pipefail
cd "$(dirname "$0")/../.."
out="${1:-api-bench.json}"
# La route « export » n'existe que capacité allumée ; seule sa soumission (202) est mesurée.
CORE_EXPORT_ENABLED=true docker compose up -d --no-deps core worker
state="$(mktemp)"; trap 'rm -f "$state"' EXIT
SMOKE_STATE="$state" scripts/ci/stack-smoke.sh
python3 scripts/ci/api_bench.py --core "${CORE_URL:-http://localhost:8200}" \
  --state "$state" --budgets scripts/ci/api-bench-budgets.json --out "$out"
