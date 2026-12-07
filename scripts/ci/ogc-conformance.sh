#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
#
# GEO-01 : conformité vérifiée par les outils officiels contre un vrai process `core`
# (auth mock, CORE_OWS_ENABLED et CORE_OWS_WMS_ENABLED allumés), sans compose.
# Prérequis (posés par le job CI) : Postgres migré dans le conteneur $PG_CONTAINER (port 5432
# de l'hôte), core sur :8200. Images ETS épinglées par digest (Docker Hub, 2026-12-06, amd64).
#
#   scripts/ci/ogc-conformance.sh            # exécute
#   scripts/ci/ogc-conformance.sh --dry-run  # affiche les étapes
set -euo pipefail
cd "$(dirname "$0")/../.."
DRY=""; [ "${1:-}" = "--dry-run" ] && DRY=1
run() { echo "+ $*"; [ -n "$DRY" ] || "$@"; }

CORE=${CORE_URL:-http://localhost:8200}
PG_CONTAINER=${PG_CONTAINER:-ci-postgres}
PG_DB=${PG_DB:-gis_conf}
OUT=${CONFORMANCE_OUT:-.conformance-results}
COLLECTION=ogc_ci_points
STAC_VALIDATOR="stac-api-validator==0.6.8"
ETS_FEATURES=ogccite/ets-ogcapi-features10@sha256:a1c1345acff1f671a6ca6aefc36a85551c855223973aff3d40c4e75611c7e55e
# JAVA_OPTS_ETS : tas réduit pour un poste de dev (défaut de l'image : -Xmx2048m).
JAVA_OPTS_ETS=${JAVA_OPTS_ETS:--Xms256m -Xmx1024m -DTE_BASE=/root/te_base}
# Surcharges d'un poste de dev où le réseau « host » de Docker n'est pas celui de la machine
# (Docker Desktop) : ETS_DOCKER_ARGS="-p 8080:8080 --add-host=host.docker.internal:host-gateway"
# et ETS_IUT=http://host.docker.internal:8200/v1/. Défauts = la CI (runner Linux natif).
ETS_DOCKER_ARGS=${ETS_DOCKER_ARGS:---network host}
ETS_IUT=${ETS_IUT:-$CORE/v1/}
mkdir -p "$OUT"

query() { python3 -c 'import sys,urllib.parse;print(urllib.parse.urlencode([tuple(a.split("=",1)) for a in sys.argv[1:]]))' "$@"; }

seed() {
  run docker exec "$PG_CONTAINER" psql -v ON_ERROR_STOP=1 -U gis -d "$PG_DB" -c "
    DROP TABLE IF EXISTS $COLLECTION;
    CREATE TABLE $COLLECTION (id serial PRIMARY KEY, name text NOT NULL, observed timestamptz,
                              geom geometry(Point, 4326));
    INSERT INTO $COLLECTION (name, observed, geom)
    SELECT 'p' || g, timestamptz '2026-01-01' + g * interval '1 day',
           ST_SetSRID(ST_MakePoint(1 + g * 0.04, 44 + g * 0.04), 4326)
    FROM generate_series(1, 50) g;"
  run curl -sf -X POST "$CORE/v1/collections" -H "Authorization: Bearer ci-conformance" \
    -H "Content-Type: application/json" -d "{\"tableName\":\"$COLLECTION\",\"isPublic\":true}"
  # PATCH sous If-Match obligatoire ? Non : /collections n'y est pas soumis (seuls configs/items).
  run curl -sf -X PATCH "$CORE/v1/collections/$COLLECTION" -H "Authorization: Bearer ci-conformance" \
    -H "Content-Type: application/json" \
    -d '{"owsEnabled":true,"license":"etalab-2.0","contact":"ci@exemple.fr"}'
}

# run_ets <ets-code> <image> <bloquant 1|0> <clé=valeur>...
run_ets() {
  local code=$1 image=$2 blocking=$3; shift 3
  # shellcheck disable=SC2086  # ETS_DOCKER_ARGS : plusieurs options, découpage voulu
  run docker run -d --rm --name "ets-$code" $ETS_DOCKER_ARGS -e JAVA_OPTS="$JAVA_OPTS_ETS" "$image"
  if [ -z "$DRY" ]; then
    for _ in $(seq 1 90); do
      curl -sf -u ogctest:ogctest -o /dev/null http://localhost:8080/teamengine/rest/suites && break
      sleep 2
    done
  fi
  run curl -sS --max-time 1800 -u ogctest:ogctest -H "Accept: application/xml" -o "$OUT/$code.xml" \
    "http://localhost:8080/teamengine/rest/suites/$code/run?$(query "$@")"
  run docker stop "ets-$code"
  [ -n "$DRY" ] && return 0
  if python3 scripts/ci/teamengine_verdict.py "$OUT/$code.xml" --suite "$code" \
       --exceptions scripts/ci/teamengine-exceptions.txt | tee "$OUT/$code.txt"; then
    return 0
  fi
  if [ "$blocking" = 1 ]; then return 1; fi
  echo "::warning::$code en échec (non bloquant), voir l'artefact conformance-results"
}

seed
# STAC API 1.0.0 : les 4 classes du registre (app/features/conformance.py), toutes bloquantes.
run uvx --from "$STAC_VALIDATOR" stac-api-validator --root-url "$CORE/v1/stac" \
  --conformance core --conformance collections --conformance features \
  --collection "$COLLECTION"
# item-search à part, après 65 s : le limiteur « discovery » (120 req/min, sans réglage) est
# partagé et les 4 classes enchaînées le saturent (429, mesuré 2026-12-07).
[ -n "$DRY" ] || sleep 65
run uvx --from "$STAC_VALIDATOR" stac-api-validator --root-url "$CORE/v1/stac" \
  --conformance item-search --collection "$COLLECTION"
# DCAT-AP (SHACL) et ISO 19139 (XSD) sur les documents réellement servis.
run sh -c "cd core && uv run python scripts/standards_validate.py --base $CORE --collection $COLLECTION"
# OGC API Features Part 1 + Part 2.
run_ets ogcapi-features-1.0 "$ETS_FEATURES" 1 "iut=$ETS_IUT" "noofcollections=-1"
