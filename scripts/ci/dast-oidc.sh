#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# REV-457 : DAST contre l'authentification OIDC réelle (stack de la nocturne, après
# scripts/audit/seed-personas.sh qui crée les clients geostudio-dast*). D'abord des jetons
# forgés (audience, émetteur, alg, expiration, signature) qui doivent tous rendre 401, puis
# la passe schemathesis de dast.sh avec un vrai jeton Keycloak (client geostudio-dast,
# durée de vie 1 h : couvre toute la passe).
set -euo pipefail
cd "$(dirname "$0")/../.."
token="$(python3 scripts/ci/dast_oidc_probes.py --emit-token 3>&1 1>&2)"
[ -n "$token" ] || { echo "aucun jeton valide : sondes en échec" >&2; exit 1; }
DAST_TOKEN="$token" exec scripts/ci/dast.sh
