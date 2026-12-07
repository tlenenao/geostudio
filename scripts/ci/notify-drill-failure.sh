#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# OPS-03 : rend visible un échec du drill de restauration hebdomadaire. Une seule issue
# ouverte (label restore-drill) ; chaque nouvel échec la commente au lieu d'en ouvrir une autre.
# Réutilisé par les autres workflows planifiés (cold-install.yml, nightly-journeys.yml) : NOTIFY_LABEL, NOTIFY_TITLE.
set -euo pipefail
label="${NOTIFY_LABEL:-restore-drill}"
title="${NOTIFY_TITLE:-Drill de restauration en échec}"
body="${title} : ${RUN_URL}"
gh label create "$label" --color B60205 \
  --description "Workflow planifié en échec (OPS-03/OPS-06)" --force >/dev/null
open="$(gh issue list --label "$label" --state open --json number --jq '.[0].number // empty')"
if [ -n "$open" ]; then
  gh issue comment "$open" --body "$body"
else
  gh issue create --title "$title" --label "$label" --body "$body"
fi
