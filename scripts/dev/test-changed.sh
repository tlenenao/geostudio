#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# QDC-12 : ne lance que les tests du module touché.
#   scripts/dev/test-changed.sh [base]                    # défaut : origin/dev
#   scripts/dev/test-changed.sh --dry-run --files "a b"   # affiche sans lancer (tests)
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
dry=0 files="" base=""
while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) dry=1 ;;
    --files) files=$2; shift ;;
    *) base=$1 ;;
  esac
  shift
done
if [ -z "$files" ]; then
  files=$(git diff --name-only "${base:-origin/dev}"...HEAD; git diff --name-only)
fi
core_tests=() shell_files=()
for f in $files; do
  case "$f" in
    core/tests/test_*.py) core_tests+=("${f#core/}") ;;
    core/app/*/*)
      pkg=${f#core/app/}; pkg=${pkg%%/*}
      for t in core/tests/test_"$pkg"*.py; do [ -e "$t" ] && core_tests+=("${t#core/}"); done ;;
    shell/src/*) shell_files+=("${f#shell/}") ;;
  esac
done
run() { if [ "$dry" = 1 ]; then echo "$*"; else eval "$*"; fi; }
if [ ${#core_tests[@]} -eq 0 ] && [ ${#shell_files[@]} -eq 0 ]; then
  echo "Aucun test ciblé pour ces modifications."; exit 0
fi
if [ ${#core_tests[@]} -gt 0 ]; then
  run "(cd core && uv run pytest $(printf '%s\n' "${core_tests[@]}" | sort -u | tr '\n' ' ')-q --no-cov)"
fi
if [ ${#shell_files[@]} -gt 0 ]; then
  run "(cd shell && npx vitest related --run ${shell_files[*]})"
fi
