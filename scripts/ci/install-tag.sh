#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Tag de release à installer par cold-install.yml (#313). Un tag explicite (release publiée,
# dispatch) est rendu tel quel : s'il n'a pas d'images, l'installation doit échouer. Sans tag
# (run planifié), la dernière release stable dont les images sont publiques sur ghcr.io : un tag
# poussé dont la porte de release a échoué n'a aucune image, l'installer ne mesurerait rien.
# Sort vide (code 0) si aucune release n'est publiée. Pull anonyme, sans `docker login`.
# Usage : scripts/ci/install-tag.sh [tag]
set -euo pipefail
if [ -n "${1:-}" ]; then echo "$1"; exit 0; fi
for tag in $(git tag --list 'v*' --sort=-v:refname); do
  case "$tag" in *-*) continue ;; esac
  if docker manifest inspect "ghcr.io/tlenenao/geostudio-core:${tag}" >/dev/null 2>&1; then
    echo "$tag"; exit 0
  fi
  echo "Release ${tag} sans images publiées sur ghcr.io : ignorée." >&2
done
echo "Aucune release stable publiée : rien à mesurer." >&2
