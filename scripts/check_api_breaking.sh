#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# GEO-03 / CORE-16 (ADR 0030) : refuse toute rupture du contrat REST par rapport au dernier
# tag publié, ou à la référence passée en argument. Ruptures assumées et documentées au
# CHANGELOG : core/api-breaking-accepted.txt (vidé à chaque tag de release).
set -euo pipefail
ROOT="$(git rev-parse --show-toplevel)"
BASE_REF="${1:-$(git -C "$ROOT" describe --tags --abbrev=0 --match 'v*')}"
OASDIFF="${OASDIFF:-oasdiff}"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
git -C "$ROOT" show "${BASE_REF}:core/openapi.json" > "$tmp/base.json"
echo "Contrat de référence : ${BASE_REF}"
"$OASDIFF" breaking "$tmp/base.json" "$ROOT/core/openapi.json" \
  --fail-on ERR \
  --err-ignore "$ROOT/core/api-breaking-accepted.txt" \
  --format text
