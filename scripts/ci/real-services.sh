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
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

certs() {
  # REV-579 : un cache issu d'une version antérieure du script (CA sans keyUsage, refusée en
  # VERIFY_X509_STRICT) n'est pas réutilisable même s'il n'est pas expiré.
  openssl x509 -checkend 3600 -noout -in "$DIR/server.pem" >/dev/null 2>&1 \
    && openssl x509 -noout -ext keyUsage -in "$DIR/ca.pem" 2>/dev/null | grep -q "Certificate Sign" \
    && return 0
  # Python ≥ 3.13 vérifie en VERIFY_X509_STRICT : la CA doit porter basicConstraints et keyUsage.
  openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj "/CN=geostudio-test-ca" \
    -addext "basicConstraints=critical,CA:TRUE" \
    -addext "keyUsage=critical,keyCertSign,cRLSign" \
    -keyout "$DIR/ca.key" -out "$DIR/ca.pem" >/dev/null 2>&1
  openssl req -newkey rsa:2048 -nodes -subj "/CN=localhost" \
    -keyout "$DIR/server.key" -out "$DIR/server.csr" >/dev/null 2>&1
  printf '%s\n' 'subjectAltName=DNS:localhost,IP:127.0.0.1' \
    'keyUsage=critical,digitalSignature,keyEncipherment' 'extendedKeyUsage=serverAuth' \
    'authorityKeyIdentifier=keyid' >"$DIR/san.ext"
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
  # Extrait OSM de Monaco (~700 Ko) versionné dans le dépôt (ODbL, © contributeurs OpenStreetMap,
  # extrait Geofabrik) : aucun téléchargement tiers au run, une panne de download.geofabrik.de ne
  # peut plus faire rougir la CI. Images épinglées (tags vérifiés contre les registres le
  # 2026-12-07). Le PBF est copié dans les conteneurs (docker cp) : pas de montage, donc pas de
  # souci de droits (Valhalla écrit dans /custom_files ; Nominatim lit /nominatim/data.osm.pbf).
  local pbf="$ROOT/core/tests/realservice/fixtures/monaco.osm.pbf"
  echo "92561b6b7dcb5daae14169a8af2bbc9e1d234afbd80ddd718bec4426fa66ee27  $pbf" | sha256sum -c -
  docker create --name "$PREFIX-geo-nominatim" -p 8088:8080 \
    -e PBF_PATH=/nominatim/data.osm.pbf -e REPLICATION_URL= -e IMPORT_STYLE=address -e THREADS=2 \
    mediagis/nominatim:5.3.3-2026-10-26T11-48 >/dev/null
  docker cp "$pbf" "$PREFIX-geo-nominatim:/nominatim/data.osm.pbf"
  docker start "$PREFIX-geo-nominatim" >/dev/null
  # Valhalla construit ses tuiles au 1er lancement depuis /custom_files (aucune tile_urls).
  docker create --name "$PREFIX-geo-valhalla" -p 8002:8002 \
    -e serve_tiles=True -e build_elevation=False -e build_admins=False \
    -e build_time_zones=False -e force_rebuild=False \
    ghcr.io/gis-ops/docker-valhalla/valhalla:3.5.1 >/dev/null
  docker cp "$pbf" "$PREFIX-geo-valhalla:/custom_files/monaco.osm.pbf"
  docker start "$PREFIX-geo-valhalla" >/dev/null
  wait_for "Nominatim" 1200 curl -fs "http://localhost:8088/search?q=Monaco&format=json"
  wait_for "Valhalla" 600 curl -fs "http://localhost:8002/status"
}
# shellcheck disable=SC2329
up_sql() {
  # SQL Server et Oracle Free (~2 Go chacun) : lancés l'un après l'autre en local si la machine
  # est juste. Tags exacts vérifiés au registre le 2026-12-07.
  docker run -d --name "$PREFIX-sql-mssql" -p 1433:1433 -e ACCEPT_EULA=Y \
    -e MSSQL_SA_PASSWORD='GsReal_Test-2026' -e MSSQL_PID=Developer \
    mcr.microsoft.com/mssql/server:2022-CU27-ubuntu-22.04 >/dev/null
  wait_for "SQL Server" 180 docker exec "$PREFIX-sql-mssql" /opt/mssql-tools18/bin/sqlcmd \
    -C -S localhost -U sa -P 'GsReal_Test-2026' -Q "SELECT 1"
  docker run -d --name "$PREFIX-sql-oracle" -p 1521:1521 -e ORACLE_PASSWORD=gs \
    -e APP_USER=gs -e APP_USER_PASSWORD=gs gvenzl/oracle-free:23.26.4-slim-faststart >/dev/null
  wait_for "Oracle Free" 900 docker exec "$PREFIX-sql-oracle" healthcheck.sh
}
# shellcheck disable=SC2329
up_nosql_mq() {
  # MongoDB et RabbitMQ exigent TLS (le reader et le writer refusent le clair) : certificat de test
  # monté en lecture seule. Tags exacts vérifiés au registre le 2026-12-07.
  docker run -d --name "$PREFIX-nosql-mq-mongo" -p 27017:27017 -v "$DIR:/certs:ro" \
    -e MONGO_INITDB_ROOT_USERNAME=gs -e MONGO_INITDB_ROOT_PASSWORD=gs \
    mongo:8.3.17 --tlsMode requireTLS --tlsCertificateKeyFile /certs/server-combined.pem \
    --tlsCAFile /certs/ca.pem --tlsAllowConnectionsWithoutCertificates >/dev/null
  cat >"$DIR/rabbitmq.conf" <<'EOF'
listeners.ssl.default = 5671
ssl_options.cacertfile = /certs/ca.pem
ssl_options.certfile = /certs/server.pem
ssl_options.keyfile = /certs/server.key
ssl_options.verify = verify_none
ssl_options.fail_if_no_peer_cert = false
default_user = gs
default_pass = gs
EOF
  docker run -d --name "$PREFIX-nosql-mq-rabbit" -p 5671:5671 \
    -v "$DIR:/certs:ro" -v "$DIR/rabbitmq.conf:/etc/rabbitmq/conf.d/90-gs.conf:ro" \
    rabbitmq:4.1.8 >/dev/null
  wait_for "MongoDB" 90 docker exec "$PREFIX-nosql-mq-mongo" mongosh --quiet --tls \
    --tlsCAFile /certs/ca.pem --host localhost -u gs -p gs --authenticationDatabase admin \
    --eval "db.runCommand({ping:1})"
  # `--user rabbitmq` est la cause racine du « eacces » intermittent : un `docker exec` est root
  # par défaut, et `rabbitmq-diagnostics` lancé avant que le serveur ait créé son cookie écrit un
  # `/var/lib/rabbitmq/.erlang.cookie` appartenant à root, que le serveur (uid rabbitmq) ne peut
  # plus lire — le conteneur sort alors en 1. Course gagnée ou perdue selon la vitesse du runner.
  wait_for "RabbitMQ" 120 docker exec --user rabbitmq "$PREFIX-nosql-mq-rabbit" \
    rabbitmq-diagnostics -q check_port_connectivity
}
# shellcheck disable=SC2329
up_mail_ftp() {
  # Mailpit exige STARTTLS (le secret smtp du writer refuse le clair hors localhost, et Mailpit
  # refuse AUTH/MAIL sans TLS) ; Pure-FTPd en FTPS explicite obligatoire (--tls=2), plage passive
  # 30000-30009. Tags exacts vérifiés au registre le 2026-12-07.
  docker run -d --name "$PREFIX-mail-ftp-mailpit" -p 1025:1025 -p 8025:8025 -v "$DIR:/certs:ro" \
    -e MP_SMTP_TLS_CERT=/certs/server.pem -e MP_SMTP_TLS_KEY=/certs/server.key \
    -e MP_SMTP_REQUIRE_STARTTLS=true -e MP_SMTP_AUTH_ACCEPT_ANY=true \
    axllent/mailpit:v1.34.1 >/dev/null
  docker run -d --name "$PREFIX-mail-ftp-ftps" -p 21:21 -p 30000-30009:30000-30009 \
    -v "$DIR/server-combined.pem:/etc/ssl/private/pure-ftpd.pem:ro" \
    -e PUBLICHOST=localhost -e FTP_USER_NAME=gs -e FTP_USER_PASS=gs -e FTP_USER_HOME=/home/gs \
    -e ADDED_FLAGS="--tls=2" stilliard/pure-ftpd:bookworm-1.0.50 >/dev/null
  wait_for "Mailpit" 60 curl -fs http://localhost:8025/api/v1/info
  wait_for "FTPS" 90 bash -c "exec 3<>/dev/tcp/localhost/21"
}
# shellcheck disable=SC2329
up_ogc() {
  # GeoServer (données de démonstration topp:states, nurc:Arc_Sample) + MinIO construit depuis les
  # sources AGPL (deploy/minio) : la publication d'un raster (imageFetch → webMapTiler) exige S3.
  # Tag GeoServer vérifié au registre le 2026-12-07.
  local root
  root="$(git rev-parse --show-toplevel)"
  docker run -d --name "$PREFIX-ogc-geoserver" -p 8080:8080 \
    -e SKIP_DEMO_DATA=false -e CORS_ENABLED=false docker.osgeo.org/geoserver:2.26.2 >/dev/null
  if ! docker image inspect geostudio-minio-ci:latest >/dev/null 2>&1; then
    docker build -t geostudio-minio-ci:latest "$root/deploy/minio" >/dev/null
  fi
  docker run -d --name "$PREFIX-ogc-minio" -p 9000:9000 -e MINIO_ROOT_USER=ci-minio-user \
    -e MINIO_ROOT_PASSWORD=ci-minio-password geostudio-minio-ci:latest server /data >/dev/null
  wait_for "MinIO" 60 curl -fs http://localhost:9000/minio/health/live
  wait_for "GeoServer" 300 curl -fs "http://localhost:8080/geoserver/ows?service=WFS&request=GetCapabilities"
}

env_of() {
  case "$1" in
    geo) echo "export CORE_TEST_NOMINATIM_URL=http://localhost:8088 CORE_TEST_VALHALLA_URL=http://localhost:8002" ;;
    sql) echo "export CORE_TEST_MSSQL_URL='mssql+pymssql://sa:GsReal_Test-2026@localhost:1433/master' CORE_TEST_ORACLE_URL='oracle+oracledb://gs:gs@localhost:1521/?service_name=FREEPDB1'" ;;
    nosql-mq) echo "export CORE_TEST_MONGODB_URL='mongodb://gs:gs@localhost:27017/?authSource=admin' CORE_TEST_RABBITMQ_URL='amqps://gs:gs@localhost:5671/'" ;;
    mail-ftp) echo "export CORE_TEST_MAILPIT_URL=smtp://localhost:1025 CORE_TEST_FTPS_URL=ftps://gs:gs@localhost:21" ;;
    ogc) echo "export CORE_TEST_GEOSERVER_URL=http://localhost:8080/geoserver CORE_TEST_S3_ENDPOINT=http://localhost:9000 CORE_TEST_S3_KEY=ci-minio-user CORE_TEST_S3_SECRET=ci-minio-password S3_ENDPOINT_URL=http://localhost:9000 S3_ACCESS_KEY=ci-minio-user S3_SECRET_KEY=ci-minio-password" ;;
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
