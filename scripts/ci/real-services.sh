#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Conteneurs des tests contre services réels (DATA-08). Usage :
#   scripts/ci/real-services.sh up <famille>    # démarre et attend la santé
#   scripts/ci/real-services.sh env <famille>   # imprime les export CORE_TEST_*_URL=…
#   scripts/ci/real-services.sh down <famille>
# Familles : geo, sql, nosql-mq, mail-ftp, ogc. Les certificats de test (CA + serveur
# localhost/127.0.0.1) sont générés dans $REALSVC_DIR ; bundle.pem = certifi + CA, à exporter
# dans SSL_CERT_FILE et REQUESTS_CA_BUNDLE pour que ftplib/smtplib/pika/httpx fassent confiance.
set -euo pipefail

DIR="${REALSVC_DIR:-${RUNNER_TEMP:-/tmp}/realsvc}"
mkdir -p "$DIR"
PREFIX=gs-rs

certs() {
  [ -f "$DIR/server.pem" ] && return 0
  openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj "/CN=geostudio-test-ca" \
    -keyout "$DIR/ca.key" -out "$DIR/ca.pem" >/dev/null 2>&1
  openssl req -newkey rsa:2048 -nodes -subj "/CN=localhost" \
    -keyout "$DIR/server.key" -out "$DIR/server.csr" >/dev/null 2>&1
  printf 'subjectAltName=DNS:localhost,IP:127.0.0.1\n' >"$DIR/san.ext"
  openssl x509 -req -in "$DIR/server.csr" -CA "$DIR/ca.pem" -CAkey "$DIR/ca.key" \
    -CAcreateserial -days 2 -extfile "$DIR/san.ext" -out "$DIR/server.pem" >/dev/null 2>&1
  cat "$DIR/server.pem" "$DIR/server.key" >"$DIR/server-combined.pem"
  chmod 644 "$DIR"/*.pem "$DIR"/*.key
  cat "$(python3 -m certifi 2>/dev/null || uv run --project core python -m certifi)" "$DIR/ca.pem" >"$DIR/bundle.pem"
}

# wait_for <description> <secondes> <commande…> — utilisé par les up_<famille> des tâches 4 à 9.
# shellcheck disable=SC2329
wait_for() {
  local what=$1 budget=$2
  shift 2
  for _ in $(seq 1 "$budget"); do
    if "$@" >/dev/null 2>&1; then
      echo "✓ $what"
      return 0
    fi
    sleep 1
  done
  echo "✗ $what : pas prêt après ${budget}s" >&2
  docker ps -a --filter "name=$PREFIX" --format '{{.Names}} {{.Status}}' >&2
  return 1
}

# shellcheck disable=SC2329
up_geo() {
  # Extrait OSM de Monaco (~700 Ko). Images épinglées (tags vérifiés contre les registres le
  # 2026-12-07). Les deux services chargent le même PBF ; Valhalla construit ses tuiles au 1er lancement.
  local pbf=https://download.geofabrik.de/europe/monaco-latest.osm.pbf
  docker run -d --name "$PREFIX-geo-nominatim" -p 8088:8080 \
    -e PBF_URL="$pbf" -e REPLICATION_URL= -e IMPORT_STYLE=address -e THREADS=2 \
    mediagis/nominatim:5.3.3-2026-10-26T11-48 >/dev/null
  docker run -d --name "$PREFIX-geo-valhalla" -p 8002:8002 \
    -e tile_urls="$pbf" -e serve_tiles=True -e build_elevation=False -e build_admins=False \
    -e build_time_zones=False -e force_rebuild=False \
    ghcr.io/gis-ops/docker-valhalla/valhalla:3.5.1 >/dev/null
  wait_for "Nominatim" 1200 curl -fs "http://localhost:8088/search?q=Monaco&format=json"
  wait_for "Valhalla" 600 curl -fs "http://localhost:8002/status"
}
# shellcheck disable=SC2329
up_sql() { echo "famille sql : remplie par la tâche 6" >&2; return 1; }
# shellcheck disable=SC2329
up_nosql_mq() { echo "famille nosql-mq : remplie par la tâche 7" >&2; return 1; }
# shellcheck disable=SC2329
up_mail_ftp() { echo "famille mail-ftp : remplie par la tâche 8" >&2; return 1; }
# shellcheck disable=SC2329
up_ogc() { echo "famille ogc : remplie par la tâche 9" >&2; return 1; }

env_of() {
  case "$1" in
    geo) echo "export CORE_TEST_NOMINATIM_URL=http://localhost:8088 CORE_TEST_VALHALLA_URL=http://localhost:8002" ;;
    sql) ;;
    nosql-mq) ;;
    mail-ftp) ;;
    ogc) ;;
    *) echo "famille inconnue : $1" >&2; return 2 ;;
  esac
  echo "export SSL_CERT_FILE=$DIR/bundle.pem REQUESTS_CA_BUNDLE=$DIR/bundle.pem"
}

down() { docker ps -aq --filter "name=$PREFIX-$1" | xargs -r docker rm -f >/dev/null; }

cmd=${1:?usage: real-services.sh up|env|down <famille>}
family=${2:?famille manquante}
case "$cmd" in
  up) certs; "up_${family//-/_}" ;;
  env) env_of "$family" ;;
  down) down "$family" ;;
  *) echo "commande inconnue : $cmd" >&2; exit 2 ;;
esac
