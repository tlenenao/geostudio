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
  command -v curl >/dev/null || { echo "✗ curl introuvable : installez-le (apt install curl) puis relancez." >&2; return 1; }
  if curl -fsSL -o docker-compose.digests.yml.new "$url"; then
    mv -f docker-compose.digests.yml.new docker-compose.digests.yml
    echo "✓ Images épinglées par digest (docker-compose.digests.yml de ${1})."
    return 0
  fi
  rm -f docker-compose.digests.yml.new docker-compose.digests.yml docker-compose.pitr-digests.yml
  if [ "${GEOSTUDIO_ALLOW_UNPINNED:-0}" = "1" ]; then
    echo "⚠ Compose épinglé introuvable pour ${1} : images tirées par tag (GEOSTUDIO_ALLOW_UNPINNED=1)." >&2
    return 2
  fi
  echo "✗ docker-compose.digests.yml introuvable pour ${1} (${url})." >&2
  echo "  Vérifiez GEOSTUDIO_VERSION, ou GEOSTUDIO_ALLOW_UNPINNED=1 pour une version sans Release GitHub." >&2
  return 1
}

# pg-wal-ship (surcouche PITR) tourne sur l'image backup : épinglé au même digest, dans un fichier
# chargé seulement avec la surcouche (dans docker-compose.digests.yml, le service existerait sans
# elle : conteneur fantôme). $1 = version.
pin_pitr_overlay() {
  local img
  img="$(awk '/^  backup:$/ { f = 1; next } f && $1 == "image:" { print $2; exit }' docker-compose.digests.yml)"
  [ -n "$img" ] || { echo "✗ image backup absente de docker-compose.digests.yml" >&2; return 1; }
  printf '# geostudio-version: %s\nservices:\n  pg-wal-ship:\n    image: %s\n' "$1" "$img" >docker-compose.pitr-digests.yml
}

# AUD-113 : signature cosign keyless de chaque image, par digest si le compose épinglé existe.
# Opt-out explicite (GEOSTUDIO_VERIFY_SIGNATURES=0) persisté dans .env : une relance le garde.
verify_signatures() {
  local want="${GEOSTUDIO_VERIFY_SIGNATURES:-${INSTALL_VERIFY_SIGNATURES:-}}"
  [ -z "$want" ] || set_env_var GEOSTUDIO_VERIFY_SIGNATURES "$want"
  if [ "${want:-$(env_value GEOSTUDIO_VERIFY_SIGNATURES)}" = "0" ]; then
    echo "⚠ Vérification des signatures cosign désactivée (GEOSTUDIO_VERIFY_SIGNATURES=0 dans .env)." >&2
    return 0
  fi
  bash scripts/verify-images.sh "$1" || {
    echo "✗ Signatures d'images invalides ou cosign absent (https://docs.sigstore.dev/cosign/system_config/installation/) : arrêt." >&2
    return 1
  }
}

# Le cœur répond (base comprise : /health la vérifie). Ni curl ni wget dans l'image core :
# l'interpréteur Python du conteneur fait la requête (même écueil que launch_stack d'install.sh).
wait_core() {

  for _ in $(seq 1 "${GEOSTUDIO_WAIT_TRIES:-60}"); do
    if docker compose exec -T core python -c \
        "import urllib.request; urllib.request.urlopen('http://localhost:8200/health', timeout=5)" \
        >/dev/null 2>&1; then
      return 0
    fi
    sleep 5
  done
  return 1
}

# Instance d'avant v0.4 (aucune ligne COMPOSE_PROFILES dans .env) : l'installeur passait les profils
# en --profile sans les persister, et titiler tournait sans profil (raster depuis OPS-09). Déduits des
# capacités de .env (posées par l'installeur pour chaque profil) et des conteneurs du projet, tous
# profils actifs pour les voir ; sortie : liste triée, séparée par des virgules.
legacy_compose_profiles() {
  local svc p
  {
    [ "$(env_value CORE_EXPORT_ENABLED)" = true ] && echo export
    [ "$(env_value CORE_APPEXPORT_ENABLED)" = true ] && echo appexport
    [ "$(env_value CORE_RASTER_ENABLED)" = true ] && echo raster
    [ "$(env_value CORE_TERRAIN3D_ENABLED)" = true ] && echo raster
    [ "$(env_value CORE_ROUTING_URL)" = "http://valhalla:8002" ] && echo routing
    [ -n "$(env_value OTEL_EXPORTER_OTLP_ENDPOINT)" ] && echo observability
    { COMPOSE_PROFILES='*' docker compose ps -a --services 2>/dev/null || true; } | while read -r svc; do
      p=""
      case "$svc" in
        titiler) p=raster ;;
        export-worker) p="export" ;;
        appexport-runtime-builder) p=appexport ;;
        valhalla) p=routing ;;
        otel-lgtm) p=observability ;;
        postgres-exporter) p=observability ;;
      esac
      [ -z "$p" ] || echo "$p"
    done
  } | sort -u | paste -sd, -
}

# SEC-02 : mots de passe des rôles Postgres séparés (alphanumériques, insérés dans des URL).
ROLE_PASSWORD_VARS="PG_APP_PASSWORD PG_MIGRATOR_PASSWORD PG_CDC_PASSWORD PG_MONITOR_PASSWORD KC_DB_PASSWORD"

random_secret() { openssl rand -base64 48 | tr -dc 'A-Za-z0-9' | head -c 40; }

# `VAR=valeur` pour chacun des mots de passe de rôle : .env de drills (drill.sh, ha-failover.sh).
role_password_lines() {
  local var
  for var in $ROLE_PASSWORD_VARS; do printf '%s=%s\n' "$var" "$(random_secret)"; done
}

# Génère les secrets absents de .env, sans toucher à une valeur déjà posée (install.sh ET
# upgrade.sh : une instance antérieure à la v0.4 n'a pas les mots de passe des rôles, et db-init
# sort en erreur sans eux). Secrets HMAC des jetons : un .env antérieur à bootstrap-env.sh les a
# vides (P08.06). Les mots de passe de rôle recopiés de .env.example (`ChangezMoi…`) sont
# regénérés : db-init resynchronise le rôle à chaque démarrage, aucune donnée n'en dépend.
ensure_generated_secrets() {
  local var value
  for var in CORE_EXPORT_TOKEN_SECRET CORE_SHARE_LINK_TOKEN_SECRET CORE_ADMIN_TOOLS_TOKEN_SECRET CORE_IDENTITY_SYNC_CLIENT_SECRET \
    GRAFANA_ADMIN_PASSWORD $ROLE_PASSWORD_VARS; do
    value="$(env_value "$var")"
    case "$ROLE_PASSWORD_VARS" in *"$var"*) case "${value,,}" in *changezmoi*) value="" ;; esac ;; esac
    if [ -z "$value" ]; then
      set_env_var "$var" "$(random_secret)"
    fi
  done
}
