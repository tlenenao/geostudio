#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Banc agentique réel (GEO-13) : un fournisseur par appel, depuis la racine du dépôt.
#   scripts/ci/agentic-bench.sh <label>
# Entrées par l'environnement (jamais en argument : un secret en argv apparaît dans `ps`) :
#   BENCH_DATABASE_URL (base JETABLE migrée), BENCH_LLM_MODEL, [BENCH_LLM_API_URL :
#   facultative pour anthropic/mistral], [BENCH_LLM_PROVIDER=openai|anthropic|mistral|ollama],
#   [BENCH_LLM_API_KEY], [BENCH_LLM_ALLOW_PRIVATE=1], [OUT_DIR=.]
# Écrit $OUT_DIR/<label>.json. Le code de sortie ne porte pas la porte (--floor 0) : elle
# se calcule sur les deux runs par `agentic_bench.py report`.
set -euo pipefail
label=${1:?usage: agentic-bench.sh <label>}
: "${BENCH_DATABASE_URL:?}" "${BENCH_LLM_MODEL:?}"
out="$(realpath -m "${OUT_DIR:-.}")"
mkdir -p "$out"
cd "$(dirname "$0")/../../core"
PYTHONPATH=. uv run python scripts/agentic_bench.py --label "$label" --json "$out/${label}.json" --floor 0
