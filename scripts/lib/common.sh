#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Fonctions partagées par scripts/install.sh et scripts/upgrade.sh. Sourcé (jamais exécuté),
# toujours depuis la racine du dépôt : .env est relatif.

set_env_var() {
  # $1 = nom, $2 = valeur — jamais d'écrasement d'une AUTRE variable que
  # celle ciblée (même précaution que bootstrap-env.sh : sed -i.bak, ligne
  # exacte "^NAME=", suffixe .bak supprimé immédiatement après).
  # Upsert : un `.env` d'un déploiement antérieur à l'ajout d'une variable
  # (ex. OTEL_EXPORTER_OTLP_ENDPOINT, SP-19) n'a pas encore la ligne —
  # `ensure_env_file` conserve ce `.env` tel quel (idempotent), donc un
  # `sed` pur remplacement resterait un no-op silencieux dans ce cas
  # (trouvé en revue finale, contre-exemple réel sur ce poste).
  if grep -q "^${1}=" .env; then
    # awk + ENVIRON, jamais sed : la valeur (secret S3, TS_AUTHKEY…) peut
    # contenir `&`, `\`, `|` ou `/`, que sed interprète dans le remplacement
    # (P08.02). `cat >` préserve le mode/propriétaire de .env.
    NAME="$1" VALUE="$2" awk 'BEGIN { n = ENVIRON["NAME"] "="; v = ENVIRON["VALUE"] }
      index($0, n) == 1 { print n v; next } { print }' .env >.env.new
    cat .env.new >.env
    rm -f .env.new
  else
    printf '%s=%s\n' "${1}" "${2}" >>.env
  fi
}

# Dernière valeur de NAME dans .env (vide si absente) — .env reste une donnée, jamais sourcé.
env_value() {
  grep "^${1}=" .env 2>/dev/null | tail -n 1 | cut -d= -f2- || true
}

# OPS-05 : compose épinglé par digest joint à la Release GitHub de VERSION (release.yml).
# 0 = épinglé ; 2 = absent mais GEOSTUDIO_ALLOW_UNPINNED=1 (images tirées par tag) ; 1 = échec.
fetch_digests() {
  local url="https://github.com/tlenenao/geostudio/releases/download/${1}/docker-compose.digests.yml"
  if curl -fsSL -o docker-compose.digests.yml.new "$url"; then
    mv -f docker-compose.digests.yml.new docker-compose.digests.yml
    echo "✓ Images épinglées par digest (docker-compose.digests.yml de ${1})."
    return 0
  fi
  rm -f docker-compose.digests.yml.new docker-compose.digests.yml
  if [ "${GEOSTUDIO_ALLOW_UNPINNED:-0}" = "1" ]; then
    echo "⚠ Compose épinglé introuvable pour ${1} : images tirées par tag (GEOSTUDIO_ALLOW_UNPINNED=1)." >&2
    return 2
  fi
  echo "✗ docker-compose.digests.yml introuvable pour ${1} (${url})." >&2
  echo "  Vérifiez GEOSTUDIO_VERSION, ou GEOSTUDIO_ALLOW_UNPINNED=1 pour une version sans Release GitHub." >&2
  return 1
}

# AUD-113 : signature cosign keyless de chaque image, par digest si le compose épinglé existe.
verify_signatures() {
  if [ "${GEOSTUDIO_VERIFY_SIGNATURES:-${INSTALL_VERIFY_SIGNATURES:-1}}" != "1" ]; then
    echo "⚠ Vérification des signatures cosign désactivée (GEOSTUDIO_VERIFY_SIGNATURES=0)." >&2
    return 0
  fi
  bash scripts/verify-images.sh "$1" || {
    echo "✗ Signatures d'images invalides ou cosign absent (https://docs.sigstore.dev/cosign/system_config/installation/) : arrêt." >&2
    return 1
  }
}
