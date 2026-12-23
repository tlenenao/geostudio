#!/usr/bin/env bash
# T01 : lance `npm run e2e:visual` (arguments transmis, ex. --update-snapshots) dans l'image
# Playwright de la version du lockfile, celle du job CI shell-visual.
set -euo pipefail
cd "$(dirname "$0")/.."
v=$(node -p 'require("./package-lock.json").packages["node_modules/@playwright/test"].version')
nm=$(readlink -f node_modules) # suit le lien symbolique d'un worktree
exec docker run --rm --ipc=host --user "$(id -u):$(id -g)" -e HOME=/tmp -e CI=1 \
  -v "$PWD/..:$PWD/.." -v "$nm:$nm" -w "$PWD" \
  "mcr.microsoft.com/playwright:v$v-noble" npm run e2e:visual -- "$@"
