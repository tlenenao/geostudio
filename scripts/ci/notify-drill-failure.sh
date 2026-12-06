#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# OPS-03 : rend visible un échec du drill de restauration hebdomadaire. Une seule issue
# ouverte (label restore-drill) ; chaque nouvel échec la commente au lieu d'en ouvrir une autre.
set -euo pipefail
title="Drill de restauration en échec"
body="Le drill de restauration a échoué : ${RUN_URL}"
gh label create restore-drill --color B60205 \
  --description "Drill de restauration hebdomadaire (OPS-03)" --force >/dev/null
open="$(gh issue list --label restore-drill --state open --json number --jq '.[0].number // empty')"
if [ -n "$open" ]; then
  gh issue comment "$open" --body "$body"
else
  gh issue create --title "$title" --label restore-drill --body "$body"
fi
