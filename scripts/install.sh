#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
cd "$(dirname "$0")/.."

# shellcheck source=scripts/lib/common.sh
. scripts/lib/common.sh

# Fichiers compose de cette instance : base + prod + entrée réseau (choose_ingress).
# Persistés dans .env (COMPOSE_FILE) pour que `docker compose …` sans -f et
# scripts/upgrade.sh visent la même configuration.
COMPOSE_FILES_LIST=(docker-compose.yml docker-compose.prod.yml)
compose_cmd() {
  COMPOSE="docker compose"
  local f
  for f in "${COMPOSE_FILES_LIST[@]}"; do COMPOSE+=" -f $f"; done
}
compose_cmd

# Confirmation interactive — jamais d'action destructive/installante sans
# accord explicite (spec SP-Deploy §5.1). INSTALL_YES=1 permet un mode
# non-interactif pour les Steps de vérification de ce plan (jamais utilisé
# pour un vrai déploiement humain).
confirm() {
  if [ "${INSTALL_YES:-0}" = "1" ]; then
    echo "$1 [y/N] → y (INSTALL_YES=1)"
    return 0
  fi
  read -r -p "$1 [y/N] " reply
  case "$reply" in
    [yY]|[yY][eE][sS]) return 0 ;;
    *) return 1 ;;
  esac
}

echo "═══ GeoStudio — installeur guidé ═══"

ensure_docker() {
  if command -v docker >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then
    echo "✓ Docker + Docker Compose détectés ($(docker compose version --short))."
    return 0
  fi

  echo "✗ Docker (avec le plugin Compose v2) est requis et n'a pas été détecté."
  case "$(uname -s)" in
    Linux)
      if confirm "Installer Docker via le script officiel et ajouter l'utilisateur au groupe docker ?"; then
        curl -fsSL https://get.docker.com | sh
        sudo usermod -aG docker "$USER"
        echo "Docker installé. Déconnectez-vous/reconnectez-vous (ou lancez 'newgrp docker')"
        echo "pour que l'appartenance au groupe docker prenne effet, puis relancez ce script."
        exit 0
      fi
      echo "Installation annulée — relancez ce script une fois Docker installé manuellement."
      exit 1
      ;;
    Darwin)
      echo "macOS : installez Docker Desktop manuellement : https://www.docker.com/products/docker-desktop/"
      echo "Relancez ce script une fois Docker Desktop démarré."
      exit 1
      ;;
    *)
      echo "OS non reconnu automatiquement : installez Docker manuellement"
      echo "(https://docs.docker.com/get-docker/), puis relancez ce script."
      exit 1
      ;;
  esac
}

ensure_docker

ensure_jq() {
  if command -v jq >/dev/null 2>&1; then
    echo "✓ jq détecté ($(jq --version))."
    return 0
  fi

  echo "✗ jq (parseur JSON) est requis et n'a pas été détecté."
  case "$(uname -s)" in
    Linux)
      if confirm "Installer jq via le gestionnaire de paquets du système ?"; then
        if command -v apt-get >/dev/null 2>&1; then
          sudo apt-get install -y jq
        elif command -v dnf >/dev/null 2>&1; then
          sudo dnf install -y jq
        elif command -v pacman >/dev/null 2>&1; then
          sudo pacman -S --noconfirm jq
        else
          echo "Gestionnaire de paquets non reconnu automatiquement : installez jq manuellement"
          echo "(https://jqlang.org/download/), puis relancez ce script."
          exit 1
        fi
        echo "jq installé."
        return 0
      fi
      echo "Installation annulée — relancez ce script une fois jq installé manuellement."
      exit 1
      ;;
    Darwin)
      echo "macOS : installez jq manuellement : brew install jq (ou https://jqlang.org/download/)."
      echo "Relancez ce script une fois jq installé."
      exit 1
      ;;
    *)
      echo "OS non reconnu automatiquement : installez jq manuellement"
      echo "(https://jqlang.org/download/), puis relancez ce script."
      exit 1
      ;;
  esac
}

ensure_jq

choose_ingress() {
  local mode="${INSTALL_INGRESS:-}" persisted=""
  # Relance : l'entrée déjà persistée (COMPOSE_FILE → deploy/ingress/<mode>.yml) est le défaut.
  case ":$(env_value COMPOSE_FILE):" in
    *:deploy/ingress/acme.yml:*) persisted=acme ;;
    *:deploy/ingress/proxy.yml:*) persisted=proxy ;;
    *:deploy/ingress/tailscale.yml:*) persisted=tailscale ;;
  esac
  if [ -z "$mode" ] && [ "${INSTALL_YES:-0}" = "1" ]; then
    mode="$persisted"
    [ -n "$mode" ] || { echo "✗ INSTALL_INGRESS requis en mode non interactif (acme, proxy ou tailscale)." >&2; exit 1; }
  fi
  if [ -z "$mode" ]; then
    echo ""
    echo "── Entrée réseau (D5) ──"
    echo "  acme      : DNS public + certificat Let's Encrypt (ports 80/443 ouverts sur cet hôte)"
    echo "  proxy     : derrière un reverse-proxy existant qui termine TLS"
    echo "  tailscale : tunnel Tailscale Funnel (aucun port ouvert, compte Tailscale requis)"
    read -r -p "Mode [${persisted:-acme}] : " mode
    mode="${mode:-${persisted:-acme}}"
  fi
  case "$mode" in
    acme|proxy|tailscale) ;;
    *) echo "✗ INSTALL_INGRESS inconnu : '${mode}' (acme, proxy ou tailscale)." >&2; exit 1 ;;
  esac
  INGRESS="$mode"
  COMPOSE_FILES_LIST+=("deploy/ingress/${mode}.yml")
  # Surcouches ajoutées à la main (PITR deploy/pitr, …) : conservées à la relance.
  local f extra
  IFS=: read -ra extra <<<"$(env_value COMPOSE_FILE)"
  for f in "${extra[@]}"; do
    case "$f" in
      ""|docker-compose.yml|docker-compose.prod.yml|docker-compose.digests.yml|docker-compose.pitr-digests.yml|deploy/ingress/*) ;;
      *)
        # Fichier disparu : le garder ferait échouer toute commande compose, y compris cette relance.
        [ -f "$f" ] || { echo "⚠ COMPOSE_FILE : $f n'existe plus, entrée retirée" >&2; continue; }
        COMPOSE_FILES_LIST+=("$f") ;;
    esac
  done
  compose_cmd
  echo "✓ Entrée réseau : ${INGRESS}"
}

choose_ingress

profile_label() {
  case "$1" in
    observability) echo "Observabilité (Grafana/Loki/Tempo/Prometheus)" ;;
    raster) echo "Rasters COG hébergés (TiTiler, ~1 Go)" ;;
    routing) echo "Calcul d'itinéraires (Valhalla, extrait OSM à fournir)" ;;
    export) echo "Exports PDF/PNG (Chromium, ~1 Go)" ;;
    appexport) echo "Export d'applications autonomes" ;;
    *) echo "$1" ;;
  esac
}

SELECTED_PROFILES=()
SEED_DEMO=false

prompt_profiles() {
  local available
  local label
  local compose_err
  compose_err="$(mktemp)"
  # base + prod seulement, volontairement : les overlays d'entrée ont des `:?` (TS_AUTHKEY,
  # ACME_EMAIL…) que `config` refuserait avant que ces valeurs soient demandées. Conséquence :
  # un overlay deploy/ingress/*.yml ne doit jamais déclarer de `profiles:` (gardé par test).
  if ! available="$(docker compose -f docker-compose.yml -f docker-compose.prod.yml config --profiles 2>"$compose_err")"; then
    echo "✗ Impossible de lire la configuration Docker Compose :" >&2
    cat "$compose_err" >&2
    rm -f "$compose_err"
    exit 1
  fi
  rm -f "$compose_err"

  echo ""
  echo "── Profils disponibles ──"
  # Relance : les profils déjà persistés sont repris (non interactif) ou proposés par défaut.
  local persisted_profiles
  persisted_profiles="$(env_value COMPOSE_PROFILES)"
  if [ -z "${INSTALL_PROFILES+x}" ] && [ -n "$persisted_profiles" ] && [ "${INSTALL_YES:-0}" = "1" ]; then
    INSTALL_PROFILES="$persisted_profiles"
  fi
  if [ -n "${INSTALL_PROFILES+x}" ]; then
    echo "INSTALL_PROFILES=\"${INSTALL_PROFILES}\" — sélection non-interactive."
    while IFS= read -r profile; do
      [ -z "$profile" ] && continue
      label="$(profile_label "$profile")"
      if [[ ",${INSTALL_PROFILES}," == *",${profile},"* ]]; then
        echo "  ✓ ${label}"
        SELECTED_PROFILES+=("$profile")
      else
        echo "  ✗ ${label}"
      fi
    done <<< "$available"
  else
    while IFS= read -r profile; do
      [ -z "$profile" ] && continue
      label="$(profile_label "$profile")"
      if [[ ",${persisted_profiles}," == *",${profile},"* ]]; then
        read -r -p "Activer : ${label} ? [Y/n] " reply
        case "$reply" in [nN]*) ;; *) SELECTED_PROFILES+=("$profile") ;; esac
      elif confirm "Activer : ${label} ?"; then
        SELECTED_PROFILES+=("$profile")
      fi
    done <<< "$available"
  fi

  echo ""
  if [ -n "${INSTALL_SEED_DEMO+x}" ]; then
    if [ "$INSTALL_SEED_DEMO" = "1" ]; then
      SEED_DEMO=true
    fi
    echo "INSTALL_SEED_DEMO=${INSTALL_SEED_DEMO} — démo $([ "$SEED_DEMO" = true ] && echo activée || echo désactivée)."
  elif confirm "Charger des données de démo (collections incidents/points_interet, publiques, éditables) ?"; then
    SEED_DEMO=true
  fi
}

prompt_profiles

ensure_env_file() {
  if [ ! -f .env ]; then
    ./scripts/bootstrap-env.sh
  else
    echo "✓ .env existe déjà — secrets conservés (idempotent)."
  fi
}

ensure_env_file

refuse_example_secrets() {
  # Rapport 02 § 5 : un .env recopié à la main depuis .env.example garde des mots de passe
  # publics. Refus plutôt que régénération : si la stack a déjà tourné, Postgres/MinIO/Keycloak
  # ont été initialisés avec cette valeur et la changer seule les rendrait injoignables.
  local var value
  for var in PG_PASSWORD MINIO_PASSWORD KC_PASSWORD; do
    value="$(env_value "$var")"
    case "${value,,}" in
      ""|*changezmoi*)
        echo "✗ ${var} vaut une valeur d'exemple ou vide dans .env." >&2
        echo "  Remplacez-la par un secret fort (openssl rand -base64 32) ; si la stack a déjà" >&2
        echo "  tourné avec elle, changez-la aussi dans le service concerné avant de relancer." >&2
        exit 1
        ;;
    esac
  done
}

refuse_example_secrets

persist_compose_settings() {
  set_env_var COMPOSE_FILE "$(IFS=:; echo "${COMPOSE_FILES_LIST[*]}")"
  set_env_var COMPOSE_PROFILES "$(IFS=,; echo "${SELECTED_PROFILES[*]+"${SELECTED_PROFILES[*]}"}")"
}

persist_compose_settings

ensure_generated_secrets

ensure_image_version() {
  # Le tag d'images et la révision du dépôt doivent être solidaires (P08.01) :
  # l'appelant (playbook Ansible) passe GEOSTUDIO_VERSION = le tag qu'il vient
  # de checkout ; sinon on garde celui de .env. Absent ou `latest` = pas
  # reproductible (et un compose récent contre d'anciennes images échoue en
  # `manifest unknown`).
  if [ -n "${GEOSTUDIO_VERSION:-}" ]; then
    set_env_var GEOSTUDIO_VERSION "$GEOSTUDIO_VERSION"
  fi
  local v
  v="$(grep '^GEOSTUDIO_VERSION=' .env | cut -d= -f2- || true)"
  if [ -z "$v" ] || [ "$v" = "latest" ]; then
    echo "⚠ GEOSTUDIO_VERSION vaut '${v:-<vide>}' dans .env — images non reproductibles ; fixez un tag de release (cf. .env.example)." >&2
  fi
}

ensure_image_version

pin_and_verify_images() {
  # Avant TOUT pull/run : rien ne tourne qui ne soit épinglé puis vérifié.
  local v rc=0
  v="$(env_value GEOSTUDIO_VERSION)"
  fetch_digests "$v" || rc=$?
  [ "$rc" = 1 ] && exit 1
  if [ "$rc" = 0 ]; then
    COMPOSE_FILES_LIST+=(docker-compose.digests.yml)
    case " ${COMPOSE_FILES_LIST[*]} " in
      *" deploy/pitr/docker-compose.pitr.yml "*)
        pin_pitr_overlay "$v" || exit 1
        COMPOSE_FILES_LIST+=(docker-compose.pitr-digests.yml) ;;
      *) rm -f docker-compose.pitr-digests.yml ;;
    esac
    compose_cmd
    persist_compose_settings
  fi
  verify_signatures "$v" || exit 1
}

pin_and_verify_images

apply_sizing_preset() {
  # OPS-12 (X1-bis) : préréglage de dimensionnement. Source unique des valeurs :
  # deploy/sizing/presets.env (`<préréglage>.<VARIABLE>=<valeur>`). Choix : GEOSTUDIO_SIZE
  # (non interactif), sinon question (INSTALL_YES=1 : on garde celui de .env, `mini` à défaut).
  # Les plafonds ne sont réécrits QUE si le préréglage change (un réglage manuel survit aux
  # relances du même préréglage). Un `.env` d'avant les préréglages (sans GEOSTUDIO_SIZE ; un
  # .env neuf le tient de .env.example) garde ses plafonds sauf GEOSTUDIO_SIZE explicite : `mini`
  # ne complète que les clés absentes (revue finale OPS I2).
  local file=deploy/sizing/presets.env
  local current wanted names fill_only=0
  current="$(grep '^GEOSTUDIO_SIZE=' .env | tail -1 | cut -d= -f2- || true)"
  names="$(sed -n 's/^\([a-z]*\)\.BUDGET_MIB=.*/\1/p' "$file" | paste -sd'|' -)"
  wanted="${GEOSTUDIO_SIZE:-}"
  if [ -z "$wanted" ] && [ -z "$current" ]; then
    wanted=mini
    fill_only=1
  elif [ -z "$wanted" ]; then
    wanted="${current:-mini}"
    if [ "${INSTALL_YES:-0}" != "1" ]; then
      echo ""
      read -r -p "Dimensionnement (${names//|/ / }; mini = VM 8 Go, standard = VM 16 Go) [${wanted}] : " reply
      wanted="${reply:-$wanted}"
    fi
  fi
  if ! grep -q "^${wanted}\.BUDGET_MIB=" "$file"; then
    echo "✗ GEOSTUDIO_SIZE='${wanted}' inconnu (attendu : ${names//|/, })." >&2
    exit 1
  fi
  if [ "$wanted" != "$current" ]; then
    local line
    while IFS= read -r line; do
      case "$line" in "${wanted}."*=*) ;; *) continue ;; esac
      line="${line#"${wanted}".}"
      case "${line%%=*}" in *_MIB) continue ;; esac
      if [ "$fill_only" = 1 ] && grep -q "^${line%%=*}=" .env; then continue; fi
      set_env_var "${line%%=*}" "${line#*=}"
    done <"$file"
    set_env_var GEOSTUDIO_SIZE "$wanted"
    if [ "$fill_only" = 1 ]; then
      echo "⚠ Dimensionnement : plafonds existants de .env conservés, clés absentes complétées par le préréglage mini." >&2
      echo "  Pour appliquer un préréglage complet : GEOSTUDIO_SIZE=<${names}> ./scripts/install.sh" >&2
    else
      echo "✓ Dimensionnement : préréglage ${wanted} appliqué à .env (docker compose up -d pour en tenir compte)."
    fi
  else
    echo "✓ Dimensionnement : préréglage ${wanted} (inchangé)."
  fi
}

apply_sizing_preset

configure_otel_export() {
  # docker-compose.yml exporte inconditionnellement core/worker/cdc-worker
  # vers otel-lgtm:4318 — sans le profil `observability` démarré, cet hôte
  # n'existe pas et les trois services retentent l'export en boucle
  # (bruit de log permanent, constaté en déploiement réel). Positionner
  # l'endpoint seulement quand ce profil est sélectionné.
  local enabled=false
  for p in "${SELECTED_PROFILES[@]+"${SELECTED_PROFILES[@]}"}"; do
    [ "$p" = "observability" ] && enabled=true
  done
  if [ "$enabled" = true ]; then
    set_env_var OTEL_EXPORTER_OTLP_ENDPOINT "http://otel-lgtm:4318"
  else
    set_env_var OTEL_EXPORTER_OTLP_ENDPOINT ""
  fi
}

configure_otel_export

configure_capability_flags() {
  # REV-355 : un profil compose démarre le conteneur, pas la capacité — sans
  # CORE_EXPORT_ENABLED / CORE_APPEXPORT_ENABLED / CORE_RASTER_ENABLED le cœur refuse la
  # capacité (même classe que CORE_ETL_ENABLED, piège n°2). Un flag par profil.
  local p export_enabled=false appexport_enabled=false raster_enabled=false routing=false
  for p in "${SELECTED_PROFILES[@]+"${SELECTED_PROFILES[@]}"}"; do
    [ "$p" = "export" ] && export_enabled=true
    [ "$p" = "appexport" ] && appexport_enabled=true
    [ "$p" = "raster" ] && raster_enabled=true
    [ "$p" = "routing" ] && routing=true
  done
  set_env_var CORE_EXPORT_ENABLED "$export_enabled"
  set_env_var CORE_APPEXPORT_ENABLED "$appexport_enabled"
  # OPS-09 : TiTiler est opt-in. Un .env déjà réglé à la main (raster ou terrain 3D, qui
  # passe aussi par TiTiler) sans le profil : on avertit et on ajoute le profil, jamais de
  # coupure silencieuse de la capacité.
  if [ "$raster_enabled" = false ] \
    && { [ "$(grep '^CORE_RASTER_ENABLED=' .env | tail -1 | cut -d= -f2-)" = true ] \
      || [ "$(grep '^CORE_TERRAIN3D_ENABLED=' .env | tail -1 | cut -d= -f2-)" = true ]; }; then
    echo "⚠ CORE_RASTER_ENABLED/CORE_TERRAIN3D_ENABLED=true sans profil raster : profil raster ajouté (TiTiler)." >&2
    SELECTED_PROFILES+=("raster")
    raster_enabled=true
  fi
  set_env_var CORE_RASTER_ENABLED "$raster_enabled"
  # Terrain 3D passe par TiTiler : jamais actif sans le profil (il n'est pas allumé ici, seulement coupé).
  [ "$raster_enabled" = true ] || set_env_var CORE_TERRAIN3D_ENABLED false
  # Sans le profil, seule l'URL posée par ce script est vidée ; une URL externe est conservée.
  if [ "$routing" = true ]; then
    set_env_var CORE_ROUTING_URL "http://valhalla:8002"
  elif [ "$(grep '^CORE_ROUTING_URL=' .env | tail -1 | cut -d= -f2-)" = "http://valhalla:8002" ]; then
    set_env_var CORE_ROUTING_URL ""
  fi
}

configure_capability_flags

prompt_etl_engine() {
  echo ""
  local etl_enabled=false
  if [ -n "${INSTALL_CORE_ETL_ENABLED+x}" ]; then
    if [ "$INSTALL_CORE_ETL_ENABLED" = "1" ]; then
      etl_enabled=true
    fi
    echo "INSTALL_CORE_ETL_ENABLED=${INSTALL_CORE_ETL_ENABLED} — moteur de pipelines $([ "$etl_enabled" = true ] && echo activé || echo désactivé)."
  elif [ "${INSTALL_YES:-0}" != "1" ] && confirm "Activer le moteur de pipelines no-code (CORE_ETL_ENABLED — reader.connector, DuckDB) ?"; then
    etl_enabled=true
  fi
  set_env_var CORE_ETL_ENABLED "$etl_enabled"
}

prompt_etl_engine

configure_s3_public_host() {
  # REV-315 : en production MinIO n'a aucun port hôte ; exports asynchrones,
  # app-exports et tilesets sont servis par liens présignés, qui exigent un
  # hostname S3 dédié routé par Traefik (S3_PUBLIC_HOST) et signé dans
  # S3_PUBLIC_ENDPOINT_URL (https://<hôte>). Non interactif : GEOSTUDIO_S3_PUBLIC_HOST
  # (Ansible : geostudio_s3_public_host). Absent/vide = inchangé (un .env déjà
  # réglé est conservé), avec un rappel de ce que cela désactive en pratique.
  local s3_host="${GEOSTUDIO_S3_PUBLIC_HOST:-}"
  if [ -n "$s3_host" ]; then
    set_env_var S3_PUBLIC_HOST "$s3_host"
    set_env_var S3_PUBLIC_ENDPOINT_URL "https://${s3_host}"
    echo "✓ Hôte S3 public : ${s3_host} (à faire pointer par DNS vers Traefik)"
  elif ! grep -q '^S3_PUBLIC_ENDPOINT_URL=.' .env || grep -Eq '^S3_PUBLIC_ENDPOINT_URL=https?://(localhost|127\.0\.0\.1)' .env; then
    # .env.example fournit http://localhost:9000 (défaut de dev, REV-315) : inutilisable en production.
    echo "⚠ S3_PUBLIC_ENDPOINT_URL non défini pour la production : les exports asynchrones et téléchargements présignés" >&2
    echo "  pointeront sur localhost ou minio:9000 (injoignable). Définissez GEOSTUDIO_S3_PUBLIC_HOST (cf. .env.example)." >&2
  fi
}

configure_s3_public_host

configure_ingress() {
  case "$INGRESS" in
    acme)
      local email="${INSTALL_ACME_EMAIL:-$(env_value ACME_EMAIL)}"
      [ -n "$email" ] || read -r -p "Email du compte Let's Encrypt (avis d'expiration) : " email
      case "$email" in
        ""|*@votre-domaine.fr)  # vide ou valeur d'exemple de .env.example
          echo "✗ Email ACME réel requis en mode acme (INSTALL_ACME_EMAIL) : '${email}' refusé." >&2
          exit 1 ;;
      esac
      set_env_var ACME_EMAIL "$email"
      if [ -z "${GEOSTUDIO_S3_PUBLIC_HOST:-}" ]; then
        echo "⚠ Pas d'hôte S3 public : aucun certificat demandé pour le S3 (exports/téléchargements présignés indisponibles)." >&2
      fi
      ;;
    proxy)
      local bind="${INSTALL_HTTP_BIND:-$(env_value GEOSTUDIO_HTTP_BIND)}" trusted="${INSTALL_TRUSTED_PROXY_IPS:-$(env_value TRUSTED_PROXY_IPS)}"
      bind="${bind:-127.0.0.1:8080}"
      local loopback_default="127.0.0.1/32,172.16.0.0/12"  # un proxy local arrive via la passerelle du pont Docker
      case "$bind" in
        127.*|localhost:*|\[::1\]:*) ;;
        *)
          # Le défaut loopback n'est jamais une IP de proxy distant valide (même repris du .env).
          [ "$trusted" != "$loopback_default" ] || trusted=""
          if [ -z "$trusted" ]; then
            [ "${INSTALL_YES:-0}" = "1" ] || read -r -p "IP/CIDR exact du proxy amont (écoute ${bind}) : " trusted
            [ -n "$trusted" ] || { echo "✗ INSTALL_TRUSTED_PROXY_IPS requis quand l'écoute (${bind}) sort de la boucle locale." >&2; exit 1; }
          fi ;;
      esac
      if [ -z "$trusted" ]; then
        trusted="$loopback_default"
        if [ "${INSTALL_YES:-0}" != "1" ]; then
          read -r -p "IP/CIDR du proxy amont crus pour X-Forwarded-* [${loopback_default}] : " trusted
          trusted="${trusted:-$loopback_default}"
        fi
      fi
      case ",${trusted// /}," in
        *,\*,*|*,0.0.0.0/0,*|*,::/0,*)
          echo "✗ TRUSTED_PROXY_IPS ne peut pas faire confiance à tout le monde ('${trusted}') : IP/CIDR exact du proxy." >&2
          exit 1 ;;
      esac
      set_env_var GEOSTUDIO_HTTP_BIND "$bind"
      set_env_var TRUSTED_PROXY_IPS "$trusted"
      echo "  Si le proxy est hors des réseaux privés, l'ajouter aussi à CORE_TRUSTED_PROXIES (.env)."
      ;;
  esac
}

configure_ingress

prompt_public_host() {
  echo ""
  if [ -n "${GEOSTUDIO_PUBLIC_HOST+x}" ]; then
    PUBLIC_HOST_INPUT="$GEOSTUDIO_PUBLIC_HOST"
    if [ -n "$PUBLIC_HOST_INPUT" ]; then
      echo "Nom d'hôte public : ${PUBLIC_HOST_INPUT} (GEOSTUDIO_PUBLIC_HOST)"
    elif [ "$INGRESS" = tailscale ]; then
      echo "GEOSTUDIO_PUBLIC_HOST défini vide — découverte automatique via Tailscale Funnel."
    fi
  elif [ "$INGRESS" = tailscale ]; then
    read -r -p "Nom d'hôte public (laisser vide pour le découvrir via Tailscale Funnel) : " PUBLIC_HOST_INPUT
  else
    read -r -p "Nom d'hôte public (DNS pointant vers cet hôte ou vers votre proxy) : " PUBLIC_HOST_INPUT
  fi
  if [ "$INGRESS" != tailscale ]; then
    [ -n "$PUBLIC_HOST_INPUT" ] || { echo "✗ Nom d'hôte public requis en mode ${INGRESS} (GEOSTUDIO_PUBLIC_HOST)." >&2; exit 1; }
    PUBLIC_HOST="$PUBLIC_HOST_INPUT"
    return 0
  fi
  # TS_AUTHKEY déjà exporté dans l'environnement (automatisation) : ne pas redemander.
  if [ -z "${TS_AUTHKEY:-}" ]; then
    read -r -p "Clé Tailscale (TS_AUTHKEY — https://login.tailscale.com/admin/settings/keys) : " TS_AUTHKEY
  fi
  set_env_var TS_AUTHKEY "$TS_AUTHKEY"

  # Le tunnel (service `tunnel`, derrière `traefik`) doit démarrer dans TOUS
  # les cas : l'activation du Funnel (Step suivant) en a besoin, qu'un nom
  # d'hôte ait été saisi manuellement ou découvert automatiquement — seule
  # la BOUCLE DE DÉCOUVERTE ci-dessous est spécifique au cas "pas de nom
  # fourni" (bug de la version initiale du plan : le démarrage du tunnel
  # était sauté dans le cas d'un hôte manuel, alors que l'activation du
  # Funnel juste après en a besoin dans tous les cas).
  echo "Démarrage du tunnel Tailscale..."
  $COMPOSE up -d traefik tunnel

  if [ -n "$PUBLIC_HOST_INPUT" ]; then
    PUBLIC_HOST="$PUBLIC_HOST_INPUT"
    return 0
  fi

  echo "Découverte automatique d'un nom *.ts.net..."
  local dns_name=""
  for _ in $(seq 1 30); do
    dns_name="$($COMPOSE exec -T tunnel tailscale status --json 2>/dev/null \
      | jq -r '.Self.DNSName // empty' | sed 's/\.$//')"
    [ -n "$dns_name" ] && break
    sleep 2
  done
  if [ -z "$dns_name" ]; then
    echo "✗ Impossible de découvrir automatiquement un nom *.ts.net (délai dépassé)." >&2
    echo "  Vérifiez TS_AUTHKEY, ou fournissez un nom d'hôte manuellement et relancez." >&2
    exit 1
  fi
  PUBLIC_HOST="$dns_name"
  echo "✓ Hôte découvert : ${PUBLIC_HOST}"
}

prompt_public_host
# export, pas seulement set_env_var : docker compose priorise une variable
# de shell déjà définie (même vide) sur `.env` pour la substitution
# ${GEOSTUDIO_PUBLIC_HOST} — sans cet export, un appelant qui fixe la
# variable à "" pour déclencher la découverte automatique (Ansible,
# playbook.yml) la voit rester vide pour tous les `$COMPOSE up` suivants
# de ce process, malgré la valeur découverte correctement écrite dans
# `.env` juste en dessous (trouvé en redéploiement Proxmox réel, keycloak
# démarrait avec KC_HOSTNAME vide et crash-loopait).
export GEOSTUDIO_PUBLIC_HOST="$PUBLIC_HOST"
set_env_var GEOSTUDIO_PUBLIC_HOST "$PUBLIC_HOST"

configure_core_env() {
  # REV-315 : .env.example copie CORE_ENV=development (dev local), ce qui
  # neutralise la garde S3 du cœur (require_public_s3_endpoint) ; un hôte
  # public non local doit donc produire un .env de production.
  case "$PUBLIC_HOST" in
    localhost|127.*|::1|*.localhost)
      echo "⚠ Hôte local (${PUBLIC_HOST}) : CORE_ENV=development conservé — ne pas exposer cette instance." >&2
      ;;
    *)
      set_env_var CORE_ENV production
      echo "✓ CORE_ENV=production"
      ;;
  esac
}

configure_core_env

activate_funnel() {
  [ "$INGRESS" = tailscale ] || return 0
  echo "Activation de Tailscale Funnel (accès public sans port ouvert)..."
  $COMPOSE exec -T tunnel tailscale funnel --bg 80
}

prompt_backup_target() {
  echo ""
  local s3_endpoint s3_access s3_secret s3_bucket
  if [ -n "${BACKUP_S3_ENDPOINT+x}" ]; then
    echo "BACKUP_S3_ENDPOINT défini — cible de sauvegarde non-interactive."
    s3_endpoint="$BACKUP_S3_ENDPOINT"
    s3_access="${BACKUP_S3_ACCESS_KEY:-}"
    s3_secret="${BACKUP_S3_SECRET_KEY:-}"
    s3_bucket="${BACKUP_S3_BUCKET:-geostudio-backups}"
  else
    read -r -p "Cible de sauvegarde hors-site (endpoint S3-compatible, optionnel — Entrée pour ignorer) : " s3_endpoint
    if [ -n "$s3_endpoint" ]; then
      read -r -p "  Access key : " s3_access
      read -r -s -p "  Secret key : " s3_secret
      echo
      read -r -p "  Bucket [geostudio-backups] : " s3_bucket
      s3_bucket="${s3_bucket:-geostudio-backups}"
    fi
  fi

  if [ -n "$s3_endpoint" ]; then
    set_env_var BACKUP_S3_ENDPOINT "$s3_endpoint"
    set_env_var BACKUP_S3_ACCESS_KEY "$s3_access"
    set_env_var BACKUP_S3_SECRET_KEY "$s3_secret"
    set_env_var BACKUP_S3_BUCKET "$s3_bucket"
  else
    echo "  Aucune cible hors-site — les sauvegardes resteront locales (avertissement du service backup à chaque exécution)."
  fi
}

prompt_alert_webhook() {
  # OPS-02/OPS-10 : un seul point de contact pour la sauvegarde abandonnée (entrypoint du
  # service backup) et les alertes Grafana (profil observability). Obligatoire : sans lui,
  # une instance « sauvegardée et surveillée » ne prévient personne.
  echo ""
  local url
  if [ -n "${INSTALL_ALERT_WEBHOOK_URL+x}" ]; then
    url="$INSTALL_ALERT_WEBHOOK_URL"
  else
    url="$(env_value BACKUP_ALERT_WEBHOOK_URL)"
    [ -n "$url" ] || read -r -p "Webhook d'alerte (Slack, Mattermost, ntfy… — sauvegarde en échec, pannes) : " url
  fi
  if [ -z "$url" ]; then
    if [ "${INSTALL_NO_ALERT_WEBHOOK:-0}" = "1" ] \
      || [ "$(env_value INSTALL_ALERT_WEBHOOK_WAIVED)" = "1" ] \
      || { [ "${INSTALL_YES:-0}" != "1" ] && confirm "Continuer SANS aucune alerte (sauvegarde en échec, panne) ?"; }; then
      set_env_var INSTALL_ALERT_WEBHOOK_WAIVED 1
      echo "⚠ Aucun webhook d'alerte : un échec de sauvegarde ou une panne ne préviendra personne." >&2
      return 0
    fi
    echo "✗ Un webhook d'alerte est requis (INSTALL_ALERT_WEBHOOK_URL), ou INSTALL_NO_ALERT_WEBHOOK=1 pour y renoncer explicitement." >&2
    exit 1
  fi
  case "${url,,}" in
    *changeme*) echo "✗ Webhook d'alerte : valeur d'exemple (vault.yml.example) à remplacer : ${url}" >&2; exit 1 ;;
    https://*|http://*) ;;
    *) echo "✗ Webhook d'alerte invalide (http(s):// attendu) : ${url}" >&2; exit 1 ;;
  esac
  # Un webhook Grafana distinct (réglé à la main, ≠ ancien webhook de sauvegarde) est conservé.
  local grafana
  grafana="$(env_value GRAFANA_ALERT_WEBHOOK_URL)"
  set_env_var INSTALL_ALERT_WEBHOOK_WAIVED 0
  if [ -z "$grafana" ] || [ "$grafana" = "$(env_value BACKUP_ALERT_WEBHOOK_URL)" ]; then
    set_env_var GRAFANA_ALERT_WEBHOOK_URL "$url"
    echo "✓ Webhook d'alerte configuré (sauvegarde + Grafana)."
  else
    echo "✓ Webhook d'alerte configuré (sauvegarde) ; webhook Grafana distinct conservé."
  fi
  set_env_var BACKUP_ALERT_WEBHOOK_URL "$url"
}

ensure_backup_key() {
  # OPS-02 : la sauvegarde quotidienne (RPO 24 h, D9) refuse de tourner sans destinataire age.
  # La paire est générée par l'image backup (age-keygen) ; seule la clé PUBLIQUE va dans .env,
  # la privée n'est jamais écrite sur disque : affichée une fois, ici même.
  if [[ "$(env_value BACKUP_AGE_RECIPIENT)" == age1* ]]; then
    echo "✓ Clé de sauvegarde age déjà configurée (BACKUP_AGE_RECIPIENT)."
    return 0
  fi
  local out recipient
  out="$($COMPOSE run --rm -T --no-deps --entrypoint age-keygen backup)" \
    || { echo "✗ Génération de la clé age impossible (image backup)." >&2; exit 1; }
  recipient="$(printf '%s\n' "$out" | sed -n 's/^# public key: //p')"
  BACKUP_SECRET_KEY_ONCE="$(printf '%s\n' "$out" | grep '^AGE-SECRET-KEY-' || true)"
  if [ -z "$recipient" ] || [ -z "$BACKUP_SECRET_KEY_ONCE" ]; then
    echo "✗ Sortie d'age-keygen inattendue : clé de sauvegarde non générée." >&2
    exit 1
  fi
  # Affichée tout de suite, AVANT de persister le destinataire : un échec plus loin puis une
  # relance (« déjà configurée ») ne doit jamais laisser une clé que personne n'a vue.
  echo ""
  echo "══ CLÉ PRIVÉE DE SAUVEGARDE — affichée UNE SEULE FOIS, stockée nulle part ══"
  echo "${BACKUP_SECRET_KEY_ONCE}"
  echo "Copiez-la maintenant dans votre gestionnaire de secrets, hors de cette machine :"
  echo "sans elle, aucune sauvegarde n'est restaurable (docs/runbooks/2026-07-24-restauration-sauvegardes.md)."
  set_env_var BACKUP_AGE_RECIPIENT "$recipient"
  echo "✓ Sauvegarde chiffrée activée (clé publique ${recipient})."
}

activate_funnel
prompt_backup_target
prompt_alert_webhook
ensure_backup_key

REALM_PASSWORD_POLICY="length(12) and upperCase(1) and lowerCase(1) and digits(1) and notUsername(undefined) and notEmail(undefined) and passwordHistory(3)"

sync_realm_hardening() { # SEC-08 : --import-realm n'écrase jamais un realm existant.
  local kc="$1"
  $COMPOSE exec -T keycloak "$kc" update realms/geostudio -s sslRequired=external \
    -s "passwordPolicy=${REALM_PASSWORD_POLICY}" >/dev/null
  $COMPOSE exec -T keycloak "$kc" create roles -r geostudio -s name=geostudio-admin \
    -s "description=Administrateur GeoStudio : second facteur (OTP) obligatoire" >/dev/null 2>&1 || true
}

kc_flow_path() { printf '%s' "$1" | sed 's/ /%20/g'; }

kc_execution_id() { # kc_execution_id <kc> <flux> <nom affiché> -> id d'exécution
  $COMPOSE exec -T keycloak "$1" get "authentication/flows/$(kc_flow_path "$2")/executions" \
    -r geostudio | jq -r --arg n "$3" '.[] | select(.displayName == $n) | .id'
}

ensure_admin_mfa_flow() { # SEC-08 : OTP obligatoire pour geostudio-admin (mêmes noms que le realm livré).
  # Noms des sous-flux produits par la copie de `browser` (vérifiés sur Keycloak 26.8.2 : la copie
  # porte aussi un sous-flux « geostudio browser Organization », d'où des noms fixes et non un
  # filtre sur le niveau).
  local forms="geostudio browser forms" user_otp="geostudio browser Browser - Conditional OTP"
  local kc="$1" has_flow has_admin admin_exec cond_exec otp_exec neg_exec id
  # `get authentication/flows` ne liste que les flux de premier niveau (vérifié) : le sous-flux
  # « geostudio admin OTP » se cherche donc dans les exécutions de « geostudio browser ».
  # Deux gardes séparées : une exécution interrompue à mi-chemin reprend au lieu d'échouer.
  has_flow="$($COMPOSE exec -T keycloak "$kc" get authentication/flows -r geostudio \
    | jq -r '[.[].alias] | index("geostudio browser") != null')"
  if [ "$has_flow" != "true" ]; then
    $COMPOSE exec -T keycloak "$kc" create authentication/flows/browser/copy -r geostudio \
      -s "newName=geostudio browser" >/dev/null
  fi
  has_admin="$($COMPOSE exec -T keycloak "$kc" get "authentication/flows/geostudio%20browser/executions" -r geostudio \
    | jq -r '[.[].displayName] | index("geostudio admin OTP") != null')"
  if [ "$has_admin" != "true" ]; then
    $COMPOSE exec -T keycloak "$kc" create "authentication/flows/$(kc_flow_path "$forms")/executions/flow" \
      -r geostudio -s "alias=geostudio admin OTP" -s type=basic-flow -s provider=basic-flow >/dev/null
    admin_exec="$(kc_execution_id "$kc" "$forms" "geostudio admin OTP")"
    echo "{\"id\":\"${admin_exec}\",\"requirement\":\"CONDITIONAL\"}" | $COMPOSE exec -T keycloak "$kc" \
      update "authentication/flows/$(kc_flow_path "$forms")/executions" -r geostudio -f - >/dev/null
    $COMPOSE exec -T keycloak "$kc" create "authentication/flows/geostudio%20admin%20OTP/executions/execution" \
      -r geostudio -s provider=conditional-user-role >/dev/null
    $COMPOSE exec -T keycloak "$kc" create "authentication/flows/geostudio%20admin%20OTP/executions/execution" \
      -r geostudio -s provider=auth-otp-form >/dev/null
    cond_exec="$(kc_execution_id "$kc" "geostudio admin OTP" "Condition - user role")"
    otp_exec="$(kc_execution_id "$kc" "geostudio admin OTP" "OTP Form")"
    echo '{"alias":"geostudio-admin-role","config":{"condUserRole":"geostudio-admin","negate":"false"}}' \
      | $COMPOSE exec -T keycloak "$kc" create "authentication/executions/${cond_exec}/config" -r geostudio -f - >/dev/null
    for id in "$cond_exec" "$otp_exec"; do
      echo "{\"id\":\"${id}\",\"requirement\":\"REQUIRED\"}" | $COMPOSE exec -T keycloak "$kc" \
        update "authentication/flows/geostudio%20admin%20OTP/executions" -r geostudio -f - >/dev/null
    done
    # Un admin qui a déjà configuré l'OTP ne doit pas le saisir deux fois : le sous-flux OTP
    # « utilisateur » est réservé aux non-admins.
    $COMPOSE exec -T keycloak "$kc" create "authentication/flows/$(kc_flow_path "$user_otp")/executions/execution" \
      -r geostudio -s provider=conditional-user-role >/dev/null
    neg_exec="$(kc_execution_id "$kc" "$user_otp" "Condition - user role")"
    echo '{"alias":"geostudio-not-admin-role","config":{"condUserRole":"geostudio-admin","negate":"true"}}' \
      | $COMPOSE exec -T keycloak "$kc" create "authentication/executions/${neg_exec}/config" -r geostudio -f - >/dev/null
    echo "{\"id\":\"${neg_exec}\",\"requirement\":\"REQUIRED\"}" | $COMPOSE exec -T keycloak "$kc" \
      update "authentication/flows/$(kc_flow_path "$user_otp")/executions" -r geostudio -f - >/dev/null
  fi
  $COMPOSE exec -T keycloak "$kc" update realms/geostudio -s "browserFlow=geostudio browser" >/dev/null
}

ensure_identity_sync_client() { # SEC-05 : lecture de l'état des comptes par le cœur (view-users seul).
  local kc="$1" secret client_id
  secret="$(grep '^CORE_IDENTITY_SYNC_CLIENT_SECRET=' .env | cut -d= -f2-)"
  client_id="$($COMPOSE exec -T keycloak "$kc" get clients -r geostudio -q clientId=geostudio-identity-sync \
    --fields id 2>/dev/null | jq -r '.[0].id // empty')"
  if [ -z "$client_id" ]; then
    # Secret dans le corps (stdin), jamais en argument (P08.04).
    printf '{"clientId":"geostudio-identity-sync","enabled":true,"publicClient":false,"serviceAccountsEnabled":true,"standardFlowEnabled":false,"directAccessGrantsEnabled":false,"secret":"%s"}' "$secret" \
      | $COMPOSE exec -T keycloak "$kc" create clients -r geostudio -f - >/dev/null
  else
    printf '{"secret":"%s"}' "$secret" \
      | $COMPOSE exec -T keycloak "$kc" update "clients/${client_id}" -r geostudio -f - >/dev/null
  fi
  $COMPOSE exec -T keycloak "$kc" add-roles -r geostudio --uusername service-account-geostudio-identity-sync \
    --cclientid realm-management --rolename view-users >/dev/null 2>&1 || true
}

prompt_admin() {
  echo ""
  if [ -n "${INSTALL_ADMIN_EMAIL:-}" ]; then
    ADMIN_EMAIL="$INSTALL_ADMIN_EMAIL"
    echo "Email administrateur : ${ADMIN_EMAIL} (INSTALL_ADMIN_EMAIL)"
  else
    read -r -p "Email de l'administrateur (créera un compte Keycloak) : " ADMIN_EMAIL
  fi

  echo "Démarrage de Keycloak/cœur pour créer le compte admin..."
  # SEC-02/OPS-15 : une instance v0.2 a ses données Keycloak dans la base `gis`. Les déplacer
  # AVANT le premier démarrage de Keycloak sur sa base dédiée (sinon réimport à neuf du realm :
  # nouveaux `sub`, comptes du cœur orphelins). Sortie 3 = données héritées à déplacer.
  local kc_check=0
  $COMPOSE run --rm keycloak-db-check || kc_check=$?
  if [ "$kc_check" = "3" ]; then
    bash scripts/keycloak-move-db.sh --yes
  elif [ "$kc_check" != "0" ]; then
    echo "✗ Vérification de la base Keycloak en échec (code ${kc_check})." >&2
    exit 1
  fi
  $COMPOSE up -d postgis pgbouncer minio keycloak

  # L'image quay.io/keycloak/keycloak ne fournit ni curl ni wget (vérifié
  # empiriquement) — on utilise l'outil d'admin fourni par Keycloak lui-même
  # (kcadm.sh), qui sert aussi de sonde de disponibilité : il échoue tant
  # que Keycloak n'est pas prêt à répondre, donc la boucle ci-dessous fait
  # à la fois l'attente ET l'authentification.
  local kc="/opt/keycloak/bin/kcadm.sh"
  # KC_PASSWORD n'est pas exporté dans l'environnement du script (le script
  # ne fait jamais `source .env` — .env reste une donnée, jamais du code
  # exécuté, même précaution que set_env_var) : on lit la ligne exacte.
  local kc_password
  kc_password="$(grep '^KC_PASSWORD=' .env | cut -d= -f2-)"

  echo "Attente de Keycloak et authentification à l'API Admin..."
  local authenticated=false
  for _ in $(seq 1 30); do
    # Mot de passe sur stdin, jamais en argument de `docker compose exec`,
    # donc absent de `ps` et de l'historique d'audit Docker (P08.04).
    # Keycloak 26 : kcadm ne lit plus stdin sans console (« Console is not
    # active, but password is required », vérifié contre 26.8.2 en V7) ; un
    # `sh` du conteneur lit la ligne et la passe par KC_CLI_PASSWORD.
    # shellcheck disable=SC2016 # variables développées dans le conteneur
    if printf '%s\n' "$kc_password" | $COMPOSE exec -T keycloak sh -c \
        'IFS= read -r KC_CLI_PASSWORD; export KC_CLI_PASSWORD; exec "$0" config credentials --server http://localhost:8080/auth --realm master --user admin --client admin-cli' \
        "$kc" >/dev/null 2>&1; then
      authenticated=true
      break
    fi
    sleep 2
  done
  if [ "$authenticated" != true ]; then
    echo "✗ Échec d'authentification à l'API Admin Keycloak (délai dépassé)." >&2
    exit 1
  fi

  echo "Synchronisation des URLs de redirection OIDC (idempotent, à chaque lancement)..."
  # Keycloak n'importe un realm que s'il n'existe pas déjà en base
  # (--import-realm n'écrase jamais un realm existant, vérifié
  # empiriquement) : le fichier realm régénéré par ce script à chaque
  # lancement (cf. `sed` plus haut sur GEOSTUDIO_PUBLIC_HOST) n'est donc
  # JAMAIS relu après le tout premier boot. Si ce premier import s'est
  # produit avec un hôte différent (vide, ancien domaine), les
  # redirectUris du client restent périmés pour toujours sans ce
  # correctif — réappliqué ici via l'API admin à chaque lancement.
  local shell_client_id
  shell_client_id="$($COMPOSE exec -T keycloak "$kc" get clients -r geostudio \
      -q clientId=geostudio-shell --fields id 2>/dev/null \
    | jq -r '.[0].id')"
  if [ -z "$shell_client_id" ] || [ "$shell_client_id" = "null" ]; then
    echo "✗ Client Keycloak 'geostudio-shell' introuvable dans le realm geostudio — impossible de synchroniser les URLs de redirection." >&2
    exit 1
  fi
  $COMPOSE exec -T keycloak "$kc" update "clients/${shell_client_id}" -r geostudio \
    -s "redirectUris=[\"https://${PUBLIC_HOST}/\",\"https://${PUBLIC_HOST}/*\"]" \
    -s "webOrigins=[\"+\"]" \
    -s directAccessGrantsEnabled=false \
    >/dev/null
  # AUD-132 : le realm livré porte deux comptes de démo au mot de passe public
  # (alice/bob, Demo1234!) ; le flux mot de passe sur un client public permet
  # de s'en servir sans navigateur. Désactivés à chaque lancement (idempotent ;
  # requête -q username/exact vérifiée en lecture sur Keycloak 24.0.5 puis 26.8.2).
  local demo_user demo_id
  for demo_user in alice bob; do
    demo_id="$($COMPOSE exec -T keycloak "$kc" get users -r geostudio -q "username=${demo_user}" -q "exact=true" 2>/dev/null \
      | jq -r '.[0].id // empty')"
    if [ -n "$demo_id" ]; then
      $COMPOSE exec -T keycloak "$kc" update "users/${demo_id}" -r geostudio -s enabled=false >/dev/null
      echo "✓ Compte de démonstration « ${demo_user} » désactivé."
    fi
  done
  # post.logout.redirect.uris est un attribut imbriqué dont le nom contient
  # des points — `-s attributes.post\.logout\.redirect\.uris=...` et la
  # variante avec guillemets échouent SILENCIEUSEMENT (code 0, rien
  # modifié, vérifié empiriquement contre un vrai Keycloak 24.0.5 puis 26.8.2). Seul un
  # corps JSON via `-f -` fonctionne ; kcadm fait un merge partiel côté
  # serveur, donc un corps ne contenant que `attributes` ne touche à rien
  # d'autre sur le client (vérifié : redirectUris/clientId/enabled
  # préservés).
  echo "{\"attributes\":{\"post.logout.redirect.uris\":\"https://${PUBLIC_HOST}/##https://${PUBLIC_HOST}/*\"}}" \
    | $COMPOSE exec -T keycloak "$kc" update "clients/${shell_client_id}" -r geostudio -f - \
    >/dev/null

  echo "Durcissement du realm (TLS, politique de mot de passe, OTP admin, client de synchro)..."
  sync_realm_hardening "$kc"
ensure_admin_mfa_flow "$kc"
  ensure_identity_sync_client "$kc"

  # GEO-05 : scope `mcp:write` (écriture via /mcp). Le realm n'est importé qu'au premier
  # démarrage : une instance existante ne l'a pas, et le copilote perdrait l'écriture.
  # Créé s'il manque, puis rattaché au client du shell et aux scopes optionnels par
  # défaut (clients MCP enregistrés dynamiquement : écran de consentement).
  # Vérifié sur Keycloak 26.8.2 : `create client-scopes -i` imprime l'id seul ; le
  # rattachement répond « Duplicate resource error [conflict] » (code 1) s'il existe
  # déjà : seul ce conflit est toléré (relance de l'installeur).
  local mcp_write_id attach_out
  mcp_write_id="$($COMPOSE exec -T keycloak "$kc" get client-scopes -r geostudio --fields id,name 2>/dev/null \
    | jq -r '.[] | select(.name == "mcp:write") | .id')"
  if [ -z "$mcp_write_id" ]; then
    mcp_write_id="$(printf '%s' '{"name":"mcp:write","protocol":"openid-connect","attributes":{"include.in.token.scope":"true","display.on.consent.screen":"true","consent.screen.text":"Écrire dans GeoStudio en votre nom (créer, modifier, partager, supprimer)"}}' \
      | $COMPOSE exec -T keycloak "$kc" create client-scopes -r geostudio -f - -i)"
  fi
  for attach in "clients/${shell_client_id}/optional-client-scopes/${mcp_write_id}" \
                "default-optional-client-scopes/${mcp_write_id}"; do
    attach_out="$($COMPOSE exec -T keycloak "$kc" update "$attach" -r geostudio 2>&1)" || {
      case "$attach_out" in
        *"Duplicate resource"*) ;;
        *) echo "$attach_out" >&2; exit 1 ;;
      esac
    }
  done
  echo "✓ Scope OAuth « mcp:write » présent et rattaché."

  local admin_temp_password
  admin_temp_password="$(openssl rand -base64 24 | tr -dc 'A-Za-z0-9' | head -c 21)Aa1"

  # Idempotent : si l'utilisateur existe déjà (relance de l'installeur),
  # récupérer son id plutôt que d'échouer sur un doublon.
  local existing_id
  existing_id="$($COMPOSE exec -T keycloak "$kc" get users -r geostudio -q "email=${ADMIN_EMAIL}" -q "exact=true" 2>/dev/null \
    | jq -r '.[0].id // empty')"

  if [ -n "$existing_id" ]; then
    echo "✓ Compte admin déjà existant (${ADMIN_EMAIL}) — id réutilisé."
    ADMIN_SUB="$existing_id"
  else
    $COMPOSE exec -T keycloak "$kc" create users -r geostudio \
      -s email="${ADMIN_EMAIL}" -s username="${ADMIN_EMAIL}" -s enabled=true -s emailVerified=true \
      -s "credentials=[{\"type\":\"password\",\"value\":\"${admin_temp_password}\",\"temporary\":true}]" \
      >/dev/null
    ADMIN_SUB="$($COMPOSE exec -T keycloak "$kc" get users -r geostudio -q "email=${ADMIN_EMAIL}" -q "exact=true" 2>/dev/null \
      | jq -r '.[0].id')"
    echo "✓ Compte admin créé : ${ADMIN_EMAIL} / mot de passe temporaire : ${admin_temp_password}"
    echo "  (à changer à la première connexion — non stocké par ce script au-delà de cet affichage)"
  fi

  $COMPOSE exec -T keycloak "$kc" add-roles -r geostudio --uid "$ADMIN_SUB" --rolename geostudio-admin >/dev/null

  set_env_var CORE_ADMIN_SUBS "$ADMIN_SUB"
}

prompt_admin

launch_stack() {
  persist_compose_settings  # SELECTED_PROFILES a pu gagner `raster` depuis le premier appel
  echo ""
  echo "Démarrage complet de la stack..."
  local profile_args=()
  for p in "${SELECTED_PROFILES[@]+"${SELECTED_PROFILES[@]}"}"; do
    profile_args+=(--profile "$p")
  done
  $COMPOSE ${profile_args[@]+"${profile_args[@]}"} up -d --remove-orphans

  echo "Attente de la disponibilité du cœur..."
  # Ni curl ni wget ne sont présents dans l'image core (python:3.12-slim +
  # uvicorn — vérifié empiriquement, même écueil que kcadm.sh/Keycloak dans
  # prompt_admin) : on interroge /v1/me avec l'interpréteur Python déjà présent
  # dans le conteneur, qui sert aussi bien à faire la requête qu'à distinguer
  # "erreur HTTP" (code renvoyé) de "pas de connexion encore" (000).
  local code="000"
  for _ in $(seq 1 30); do
    code="$($COMPOSE exec -T core python3 -c '
import urllib.request, urllib.error
try:
    urllib.request.urlopen("http://localhost:8200/v1/me", timeout=2)
    print(200)
except urllib.error.HTTPError as e:
    print(e.code)
except Exception:
    print("000")
' 2>/dev/null || echo 000)"
    [ "$code" = "401" ] && break
    sleep 2
  done
  if [ "$code" != "401" ]; then
    echo "✗ Le cœur ne répond pas comme attendu (code ${code}) — vérifiez 'docker compose logs core'." >&2
    exit 1
  fi
  echo "✓ Cœur opérationnel."

  if [ "$SEED_DEMO" = "true" ]; then
    $COMPOSE exec -T core python -m scripts.seed_demo || true
  fi
}

print_summary() {
  echo ""
  echo "═══ GeoStudio est en ligne ═══"
  echo "URL publique : https://${PUBLIC_HOST}/"
  echo "Admin        : ${ADMIN_EMAIL:-<déjà existant>}"
  echo ""
  echo "Prochaines étapes :"
  case "$INGRESS" in
    acme) echo "  - DNS : un enregistrement A/AAAA ${PUBLIC_HOST} vers cette machine, ports 80 et 443 ouverts (certificat obtenu au premier accès)." ;;
    proxy) echo "  - Proxy amont : https://${PUBLIC_HOST} → http://$(env_value GEOSTUDIO_HTTP_BIND) en transmettant Host, X-Forwarded-For et X-Forwarded-Proto: https." ;;
  esac
  echo "  - Se connecter avec le compte admin (mot de passe temporaire affiché ci-dessus, à changer)."
  echo "  - Sauvegarde quotidienne à $(env_value BACKUP_HOUR)h UTC (RPO 24 h) ; PITR en option : docs/runbooks/2026-12-06-pitr-archivage-wal.md."
  echo "  - Conserver une copie de .env en lieu sûr, hors de cette machine."
}

launch_stack
print_summary

