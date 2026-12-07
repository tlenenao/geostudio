#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# D12 : chaque commit d'une PR externe porte « Signed-off-by: <auteur> » (DCO 1.1,
# https://developercertificate.org). Usage : check-dco.sh <base> <head>
# Aucune exemption par trailer (un tiers pourrait l'imiter) : le flux interne des agents est exclu
# en amont, par la condition du workflow dco.yml (PR du propriétaire), pas ici.
set -euo pipefail
base=${1:?base}
head=${2:?head}
bad=0
while read -r sha; do
  author=$(git log -1 --format='%an <%ae>' "$sha")
  case "$author" in *"[bot]"*) continue ;; esac
  if ! git log -1 --format='%B' "$sha" | grep -Fqx "Signed-off-by: $author"; then
    echo "x $sha ($author) : ligne « Signed-off-by: $author » absente (git commit -s)"
    bad=1
  fi
done < <(git rev-list --no-merges "$base..$head")
[ "$bad" -eq 0 ] && echo "OK DCO : tous les commits sont signés"
exit "$bad"
