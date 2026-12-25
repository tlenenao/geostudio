#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
#
# QDC-05 : monte une stack réelle (OIDC Keycloak) sur un runner éphémère et rejoue les
# parcours listés dans shell/e2e/journeys/nightly.txt. Même séquence que
# scripts/replay/run.sh (stage up + journeys) et le runbook 2026-10-04, sans --profile
# (piège : --profile écrase COMPOSE_PROFILES). Le code testé est celui du checkout :
# enable-flags.sh pose COMPOSE_FILE=docker-compose.yml:docker-compose.build.yml (OPS-04).
#
#   scripts/ci/nightly-journeys.sh            # exécute
#   scripts/ci/nightly-journeys.sh --dry-run  # affiche les étapes sans rien lancer
#   NIGHTLY_PERF_RUNS=3 NIGHTLY_SPECS_FILE=shell/e2e/journeys/perf-baseline.txt scripts/ci/nightly-journeys.sh
#     # mode référence (workflow perf-baseline.yml) : N rejeux, médiane écrite dans
#     # .audit-results/perf-baseline.json, aucune comparaison.
set -euo pipefail
cd "$(dirname "$0")/../.."
DRY=""; [ "${1:-}" = "--dry-run" ] && DRY=1
run() { echo "+ $*"; [ -n "$DRY" ] || "$@"; }

export COMPOSE_PROJECT_NAME=geostudio   # les helpers psql visent geostudio-postgis-1
export NIGHTLY=1                        # parcours : un repli d'environnement devient une erreur

[ -f .env ] || run scripts/bootstrap-env.sh
run scripts/audit/enable-flags.sh
set_kv() { if grep -q "^$1=" .env 2>/dev/null; then run sed -i "s|^$1=.*|$1=$2|" .env; else run sh -c "echo '$1=$2' >> .env"; fi; }
set_kv COMPOSE_FILE docker-compose.yml:docker-compose.build.yml:deploy/ci/docker-compose.runner.yml
set_kv COMPOSE_PROFILES export,appexport
set_kv CORE_AUTH_MODE oidc
set_kv VITE_AUTH_MODE oidc
set_kv CORE_ENV development
# Parcours joués LLM éteint : j11 vérifie la capacité absente et simule le reste ; rallumé avant la DAST.
set_kv CORE_LLM_PROVIDER ""
set_kv S3_PUBLIC_ENDPOINT_URL http://localhost:9000
# Deux runs de pipeline simultanés (parcours sur 3 workers Playwright). Règle de .env.example :
# 2 × (2 × 512 Mo) + 512 ≤ ETL_WORKER_MEM_LIMIT, d'où le préréglage « standard » 2560m.
set_kv CORE_ETL_WORKER_CONCURRENCY 2
set_kv ETL_WORKER_MEM_LIMIT 2560m

# `up --wait` attend aussi les services ponctuels sans healthcheck (appexport-runtime-builder) :
# attente explicite des services longs par leur santé, puis du constructeur par son code de sortie.
wait_stack() {
  local want="core worker etl-worker cdc-worker export-worker keycloak shell" n=0
  for _ in $(seq 1 120); do
    # shellcheck disable=SC2086
    n="$(docker compose ps --format '{{.Health}}' $want | grep -cx healthy || true)"
    [ "$n" -eq 7 ] && break
    sleep 5
  done
  [ "$n" -eq 7 ] || { docker compose ps -a; echo "stack non saine après 600 s" >&2; return 1; }
  docker compose wait appexport-runtime-builder >/dev/null || true
  [ "$(docker compose ps -a --format '{{.ExitCode}}' appexport-runtime-builder)" = 0 ] \
    || { echo "appexport-runtime-builder en échec" >&2; return 1; }
}

run docker compose build
# Image de l'export autoporté : hors compose (lancée par le destinataire du bundle), exigée par j10b/bundle-ui.
[ -n "${NIGHTLY_PERF_RUNS:-}" ] \
  || run docker build -f deploy/appexport-standalone/Dockerfile -t geostudio-appexport-standalone:local .
# Port hôte déjà pris (run 51739174302 : 443 refusé à Traefik) : nommer l'occupant avant de sortir.
run docker compose up -d || { sudo ss -Hltnp; docker ps --format '{{.Names}} {{.Ports}}'; exit 1; }
run wait_stack
run scripts/audit/seed-personas.sh
run scripts/audit/stack-reset.sh snapshot
run scripts/audit/stack-reset.sh reset --auth oidc
# Première connexion de chaque persona (crée les lignes users), puis rôles et nouveau snapshot.
# Sans --retries : la course du premier login (REV-413) est close et gardée par
# core/tests/test_users_first_login_concurrency.py.
run sh -c "cd shell && AUDIT_AUTH=oidc npx playwright test -c playwright.journeys.config.ts e2e/journeys/_witness/personas.spec.ts --workers=1"
run scripts/audit/seed-personas.sh --set-roles
run scripts/audit/stack-reset.sh snapshot
rc=0
specs="${NIGHTLY_SPECS_FILE:-shell/e2e/journeys/nightly.txt}"
if [ -n "${NIGHTLY_PERF_RUNS:-}" ]; then
  dirs=()
  for _ in $(seq 1 "$NIGHTLY_PERF_RUNS"); do
    run scripts/audit/run-suite.sh --lane all --specs-file "$specs" || rc=$?
    [ -n "$DRY" ] || dirs+=("$(ls -1d .audit-results/*/ | sort | tail -1)")
    sleep 1   # l'horodatage du dossier de résultats a la seconde pour résolution
  done
  [ "$rc" -eq 0 ] || { echo "un rejeu a échoué : médiane non fiable, aucune référence écrite" >&2; exit "$rc"; }
  run node shell/scripts/perf-baseline.mjs --out .audit-results/perf-baseline.json "${dirs[@]}"
  exit 0
fi
run scripts/audit/run-suite.sh --lane all --specs-file "$specs" || rc=$?

# La passe DAST qui suit (dast-oidc.sh) doit couvrir les routes du copilote, montées seulement
# avec un fournisseur : stack remise au snapshot, fournisseur factice allumé.
set_kv CORE_LLM_PROVIDER fake
run scripts/audit/stack-reset.sh reset --auth oidc || rc=1

# Q15 / V9 : LCP (4 routes) et INP (tableau de bord) comparés à la référence committée ;
# régression > 10 % (ou référence absente) = nocturne rouge. Référence proposée en artefact.
out="$(ls -1d .audit-results/*/ 2>/dev/null | sort | tail -1 || true)"
[ -n "$out" ] || out=".audit-results/absent/"   # rapport introuvable : illisible, donc rouge
run node shell/scripts/perf-report.mjs --baseline shell/e2e/journeys/t03/perf-baseline.json \
  --write-baseline "${out}perf-baseline.proposed.json" "${out}"*.json || rc=1
exit "$rc"
