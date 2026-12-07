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
list=()
if [ -n "$files" ]; then
  read -ra list <<<"$files"
else
  base=${base:-origin/dev}
  git rev-parse --verify --quiet "$base^{commit}" >/dev/null ||
    { echo "Base '$base' introuvable (git fetch ? ou passez une base en argument)." >&2; exit 2; }
  committed=$(git diff --name-only --diff-filter=d "$base"...HEAD) ||
    { echo "git diff a échoué contre '$base'." >&2; exit 2; }
  dirty=$(git diff --name-only --diff-filter=d) || { echo "git diff a échoué." >&2; exit 2; }
  mapfile -t list < <(printf '%s\n%s\n' "$committed" "$dirty" | sed '/^$/d')
fi
core_tests=() shell_files=()
for f in "${list[@]}"; do
  [ -e "$f" ] || [ "$dry" = 1 ] || continue # fichier supprimé
  case "$f" in
    core/tests/test_*.py) core_tests+=("${f#core/}") ;;
    core/app/*/*)
      pkg=${f#core/app/}; pkg=${pkg%%/*}
      for t in core/tests/test_"$pkg"*.py; do [ -e "$t" ] && core_tests+=("${t#core/}"); done ;;
    shell/src/*) shell_files+=("${f#shell/}") ;;
  esac
done
if [ ${#core_tests[@]} -eq 0 ] && [ ${#shell_files[@]} -eq 0 ]; then
  echo "Aucun test ciblé pour ces modifications."; exit 0
fi
if [ ${#core_tests[@]} -gt 0 ]; then
  mapfile -t uniq < <(printf '%s\n' "${core_tests[@]}" | sort -u)
  if [ "$dry" = 1 ]; then echo "(cd core && uv run pytest ${uniq[*]} -q --no-cov)"
  else (cd core && uv run pytest "${uniq[@]}" -q --no-cov); fi
fi
if [ ${#shell_files[@]} -gt 0 ]; then
  if [ "$dry" = 1 ]; then echo "(cd shell && npx vitest related --run ${shell_files[*]})"
  else (cd shell && npx vitest related --run "${shell_files[@]}"); fi
fi
