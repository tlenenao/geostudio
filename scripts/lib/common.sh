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
