#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# AUD-113 : vérifie côté consommateur la signature cosign keyless de chaque image
# ghcr.io/tlenenao/geostudio-*, au digest du compose épinglé ou au tag GEOSTUDIO_VERSION
# (ou en argument). Voir docs/supply-chain.md. Exige `cosign` et `docker compose`.
set -euo pipefail

tag="${1:-${GEOSTUDIO_VERSION:-}}"
[ -n "$tag" ] || { echo "usage : verify-images.sh <tag>  (ou GEOSTUDIO_VERSION)" >&2; exit 2; }
command -v cosign >/dev/null || { echo "cosign introuvable (https://docs.sigstore.dev/cosign/)" >&2; exit 2; }

# Nos 3 workflows de publication seulement, sur un tag de release ou main (publish-edge : un digest
# déjà signé par edge n'est pas re-signé à la release, scripts/ci/sign-image.sh).
identity='^https://github\.com/tlenenao/geostudio/\.github/workflows/(release|_build-and-push|publish-edge)\.yml@refs/(tags/v.+|heads/main)$'
issuer='https://token.actions.githubusercontent.com'

# OPS-05 : par digest quand le compose épinglé de la release est présent (posé par install.sh /
# upgrade.sh), sinon par tag sur les images déclarées dans les compose (base, prod, entrée
# réseau, surcouches PITR).
if [ -f docker-compose.digests.yml ]; then
  # Montée de version sans re-téléchargement : l'ancien fichier surchargerait le nouveau tag.
  pinned="$(sed -n '1s/^# geostudio-version: //p' docker-compose.digests.yml)"
  [ "$pinned" = "$tag" ] || {
    echo "docker-compose.digests.yml est celui de ${pinned:-<version inconnue>}, pas de ${tag} : relancez scripts/install.sh (re-télécharge le compose épinglé)." >&2
    exit 2
  }
  refs="$(grep -ohE 'ghcr\.io/tlenenao/geostudio-[a-z0-9-]+@sha256:[0-9a-f]{64}' docker-compose.digests.yml | sort -u)"
else
  files=(docker-compose.yml docker-compose.prod.yml)
  for f in deploy/ingress/*.yml deploy/pitr/*.yml; do [ -f "$f" ] && files+=("$f"); done
  refs="$(grep -ohE 'ghcr\.io/tlenenao/geostudio-[a-z0-9-]+' "${files[@]}" | sort -u | sed "s|\$|:${tag}|")"
fi
[ -n "$refs" ] || { echo "aucune image GeoStudio à vérifier" >&2; exit 2; }
fail=0
for ref in $refs; do
  if cosign verify --certificate-identity-regexp "$identity" \
      --certificate-oidc-issuer "$issuer" "$ref" >/dev/null 2>&1; then
    echo "OK   $ref"
  else
    echo "FAIL $ref" >&2
    fail=1
  fi
done
exit "$fail"
