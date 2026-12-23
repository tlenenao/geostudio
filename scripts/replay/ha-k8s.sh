#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# O08 : rejeu RÉEL du runbook HA (docs/runbooks/2026-10-14-haute-disponibilite-reelle.md) sur
# Kubernetes avec le chart Helm, pendant de scripts/replay/ha-failover.sh (compose).
#   cluster kind jetable (1 control-plane + 2 workers), PostGIS/MinIO jetables, rôles SEC-02
#   (scripts.db_roles bootstrap), `helm install --set core.replicas=2 --set cdcWorker.replicas=2`, puis :
#   1. répartition du Service sur les 2 pods core (NodePort, connexion neuve par requête) ;
#   2. budget du limiteur partagé (groupe sql, 10/min) à travers les 2 pods ;
#   3. perte brutale d'un pod core (SIGKILL du conteneur) ; 4. suppression gracieuse (kubectl delete) ;
#   5. redémarrage progressif (rollout restart) sous sonde ;
#   6. perte d'un pod core SOUS ÉCRITURE : 0 écriture acquittée perdue ;
#   7. cdc-worker x2 : un seul leader, reprise < 30 s à la perte du leader.
# Sortie : .replay-results/ha-k8s/result.json ; code 1 si une mesure dépasse sa borne.
# Prérequis : docker, kind, helm, kubectl (KIND/HELM/KUBECTL pour d'autres chemins). Contexte kubectl
# FORCÉ sur le cluster jetable (jamais le contexte courant de l'opérateur). HA_K8S_KEEP=1 conserve le cluster.
set -euo pipefail
cd "$(dirname "$0")/../.."

KIND="${KIND:-kind}"; HELM="${HELM:-helm}"; KUBECTL="${KUBECTL:-kubectl}"
CLUSTER="${HA_K8S_CLUSTER:-gs-ha}"
case "$CLUSTER" in gs-ha*) ;; *) echo "refus : cluster '$CLUSTER' (préfixe gs-ha obligatoire, cluster jetable)" >&2; exit 2 ;; esac
PORT="${HA_K8S_PORT:-18200}"
CORE_IMAGE="${HA_K8S_CORE_IMAGE:-ghcr.io/tlenenao/geostudio-core:edge}"   # docker build -t ... core
TAG="${CORE_IMAGE##*:}"
SHELL_IMAGE="ghcr.io/tlenenao/geostudio-shell:${HA_K8S_SHELL_TAG:-edge}"
PG_IMAGE="${HA_K8S_PG_IMAGE:-ghcr.io/tlenenao/geostudio-postgis:edge}"
MINIO_IMAGE="${HA_K8S_MINIO_IMAGE:-ghcr.io/tlenenao/geostudio-minio:edge}"
OUT="$PWD/.replay-results/ha-k8s"; mkdir -p "$OUT"
if ss -ltn "sport = :$PORT" | grep -q LISTEN; then echo "refus : port $PORT occupé (HA_K8S_PORT)" >&2; exit 2; fi

K=("$KUBECTL" --context "kind-$CLUSTER")
H=("$HELM" --kube-context "kind-$CLUSTER")
FAILS=()
fail() { echo "[ha-k8s] ÉCHEC : $*" >&2; FAILS+=("$*"); }
cleanup() {
  local rc=$?
  [ "${HA_K8S_KEEP:-0}" = 1 ] && { echo "[ha-k8s] HA_K8S_KEEP=1 : cluster $CLUSTER conservé" >&2; return; }
  "$KIND" delete cluster --name "$CLUSTER" >/dev/null 2>&1 || true
  return $rc
}
trap cleanup EXIT

echo "[ha-k8s] 0 : cluster kind $CLUSTER (3 nœuds), images, dépendances"
"$KIND" create cluster --name "$CLUSTER" --wait 180s --config - <<EOF
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
  - role: control-plane
    extraPortMappings: [{containerPort: 30200, hostPort: $PORT, listenAddress: "127.0.0.1"}]
  - role: worker
  - role: worker
EOF
# `kind load` échoue sur une image tirée d'un index multi-arch (contenu des autres plateformes absent du
# magasin containerd de Docker : « content digest ... not found ») : copie locale mono-plateforme. Le
# shell prend le tag du cœur (image.tag est commun à tous les workloads du chart).
localize() { printf 'FROM %s\n' "$1" | docker build -q -t "$2" - >/dev/null; }
localize "$SHELL_IMAGE" "ghcr.io/tlenenao/geostudio-shell:$TAG"
localize "$PG_IMAGE" gs-ha-k8s/postgis:local; localize "$MINIO_IMAGE" gs-ha-k8s/minio:local
for img in "$CORE_IMAGE" "ghcr.io/tlenenao/geostudio-shell:$TAG" gs-ha-k8s/postgis:local gs-ha-k8s/minio:local; do
  "$KIND" load docker-image "$img" --name "$CLUSTER"
done
sed -e "s#ghcr.io/tlenenao/geostudio-postgis:[^ ]*#gs-ha-k8s/postgis:local#" -e "s#ghcr.io/tlenenao/geostudio-minio:[^ ]*#gs-ha-k8s/minio:local#" \
  deploy/helm/ci/smoke-deps.yaml | "${K[@]}" apply -f -
"${K[@]}" rollout status deploy/postgis deploy/minio --timeout=300s

# SEC-02 : rôles à moindre privilège, comme db-init du compose (recette de values.yaml).
pw() { openssl rand -hex 12; }
APP_PW=$(pw); MIG_PW=$(pw); CDC_PW=$(pw)
"${K[@]}" run gs-db-init --image "$CORE_IMAGE" --image-pull-policy=Never --restart=Never \
  --env CORE_DB_SUPERUSER_URL=postgresql://gis:gis@postgis:5432/gis --env PG_APP_PASSWORD="$APP_PW" \
  --env PG_MIGRATOR_PASSWORD="$MIG_PW" --env PG_CDC_PASSWORD="$CDC_PW" --env PG_MONITOR_PASSWORD="$(pw)" \
  --env KC_DB_PASSWORD="$(pw)" -- python -m scripts.db_roles bootstrap >/dev/null
"${K[@]}" wait --for=jsonpath='{.status.phase}'=Succeeded pod/gs-db-init --timeout=180s \
  || { "${K[@]}" logs gs-db-init >&2; exit 1; }
"${K[@]}" create secret generic gs-secrets \
  --from-literal=DATABASE_URL="postgresql+psycopg://geostudio_app:$APP_PW@postgis:5432/gis" \
  --from-literal=CORE_MIGRATION_DATABASE_URL="postgresql+psycopg://geostudio_migrator:$MIG_PW@postgis:5432/gis" \
  --from-literal=CDC_DATABASE_URL="postgresql://geostudio_cdc:$CDC_PW@postgis:5432/gis" \
  --from-literal=CORE_SECRETS_MASTER_KEY="$(head -c 32 /dev/urandom | base64)" \
  --from-literal=S3_ACCESS_KEY=smoke-user --from-literal=S3_SECRET_KEY=smoke-password >/dev/null

echo "[ha-k8s] 1 : helm install, core x2 + cdc-worker x2"
T0=$SECONDS
"${H[@]}" install gs deploy/helm/geostudio --wait --timeout 15m \
  --set secrets.existingSecret=gs-secrets --set image.tag="$TAG" --set image.pullPolicy=Never \
  --set core.replicas=2 --set cdcWorker.replicas=2 \
  --set config.CORE_AUTH_MODE=mock --set config.CORE_ENV=development --set shell.env.VITE_AUTH_MODE=mock \
  --set worker.resources.requests.cpu=50m --set etlWorker.resources.requests.cpu=50m \
  --set core.resources.requests.cpu=100m --set cdcWorker.resources.requests.cpu=50m
T_UP=$((SECONDS - T0))
SEL=app.kubernetes.io/component=core
"${K[@]}" apply -f - >/dev/null <<EOF
apiVersion: v1
kind: Service
metadata: {name: gs-core-nodeport}
spec:
  type: NodePort
  selector: {app.kubernetes.io/instance: gs, app.kubernetes.io/component: core}
  ports: [{port: 8200, targetPort: http, nodePort: 30200}]
EOF
BASE="http://127.0.0.1:$PORT"
for _ in $(seq 1 30); do curl -fsS -o /dev/null "$BASE/health" && break; sleep 2; done

core_pods() { "${K[@]}" get pods -l "$SEL" --field-selector=status.phase=Running -o jsonpath='{range .items[*]}{.metadata.name}{"\n"}{end}'; }
wait_cores() { "${K[@]}" rollout status deploy/gs-geostudio-core --timeout=300s >/dev/null && "${K[@]}" wait --for=condition=Ready pod -l "$SEL" --timeout=300s >/dev/null; }
# SIGKILL du process principal du conteneur depuis son nœud = docker kill du rejeu compose.
sigkill_cmd() { # sigkill_cmd <pod> <conteneur>
  local node cid
  node="$("${K[@]}" get pod "$1" -o jsonpath='{.spec.nodeName}')"
  cid="$("${K[@]}" get pod "$1" -o jsonpath="{.status.containerStatuses[?(@.name==\"$2\")].containerID}")"
  echo "docker exec $node sh -c \"kill -9 \$(crictl inspect --output go-template --template '{{.info.pid}}' ${cid#containerd://})\""
}

mapfile -t CORES < <(core_pods)
[ "${#CORES[@]}" -eq 2 ] || fail "${#CORES[@]} pods core au lieu de 2"
NODES="$("${K[@]}" get pods -l "$SEL" -o jsonpath='{.items[*].spec.nodeName}')"
echo "[ha-k8s]    pods core ${CORES[*]} sur les nœuds : $NODES"
PDB="$("${K[@]}" get pdb gs-geostudio-core -o jsonpath='{.spec.minAvailable}' 2>/dev/null || echo absent)"
[ "$PDB" = 1 ] || fail "PodDisruptionBudget core absent ou faux ($PDB)"

echo "[ha-k8s] 2 : répartition du Service (40 requêtes, connexion neuve chacune)"
SPREAD=()
before=(); for p in "${CORES[@]}"; do before+=("$("${K[@]}" logs "$p" | grep -c 'GET /health' || true)"); done
for _ in $(seq 1 40); do curl -sf -o /dev/null "$BASE/health" || true; done
for i in "${!CORES[@]}"; do
  n="$("${K[@]}" logs "${CORES[$i]}" | grep -c 'GET /health' || true)"; SPREAD+=($((n - before[i])))
done
echo "[ha-k8s]    requêtes /health vues par pod (sondes kubelet comprises) : ${SPREAD[*]}"
for s in "${SPREAD[@]}"; do [ "$s" -ge 8 ] || fail "répartition : un pod n'a presque rien reçu (${SPREAD[*]})"; done

echo "[ha-k8s] 3 : budget du limiteur partagé (sql, 10/min) à travers 2 pods"
ALLOWED=0; W_BEFORE=$(($(date +%s) / 60))
for _ in $(seq 1 60); do
  code="$(curl -s -o /dev/null -w '%{http_code}' -X POST -H 'Authorization: Bearer ha-k8s-limiter' -H 'Content-Type: application/json' -d '{}' "$BASE/v1/analytics/sql")"
  [ "$code" != 429 ] && ALLOWED=$((ALLOWED + 1))
done
W_AFTER=$(($(date +%s) / 60))
echo "[ha-k8s]    non limitées sur 60 : $ALLOWED (budget 10)"
[ "$W_BEFORE" != "$W_AFTER" ] || [ "$ALLOWED" -le 10 ] || fail "limiteur : $ALLOWED requêtes dans une même fenêtre (budget 10)"

PROBE=(python3 scripts/replay/ha_failover_probe.py --url "$BASE/health" --max-window 5)
probe() { # probe <nom> <commande> [args sonde...]
  local json rc
  set +e; json="$("${PROBE[@]}" --kill-cmd "$2" "${@:3}")"; rc=$?; set -e
  echo "[ha-k8s]    $1 : $json" >&2
  [ "$rc" -eq 0 ] || fail "$1 : fenêtre d'erreurs > 5 s, erreurs avant la perte ou service non rétabli"
  echo "$json"
}
echo "[ha-k8s] 4 : perte brutale d'un pod core (SIGKILL)"
KILL_JSON="$(probe kill "$(sigkill_cmd "${CORES[0]}" core)")"; wait_cores
echo "[ha-k8s] 5 : suppression gracieuse d'un pod core (kubectl delete)"
mapfile -t CORES < <(core_pods)
DELETE_JSON="$(probe delete "${K[*]} delete pod ${CORES[1]} --wait=false" --after 45)"; wait_cores
echo "[ha-k8s] 6 : redémarrage progressif (rollout restart)"
ROLL_JSON="$(probe rollout "${K[*]} rollout restart deploy/gs-geostudio-core" --after 120)"; wait_cores

echo "[ha-k8s] 7 : perte d'un pod core sous 4 fils d'écriture"
mapfile -t CORES < <(core_pods)
set +e
WRITE_JSON="$(python3 scripts/replay/ha_write_probe.py --base "$BASE" --threads 4 --kill-cmd "$(sigkill_cmd "${CORES[0]}" core)" --max-recovery 30)"; WRITE_RC=$?
set -e
echo "[ha-k8s]    écritures : $WRITE_JSON"
[ "$WRITE_RC" -eq 0 ] || fail "écritures : acquittée perdue, bascule > 30 s ou service non rétabli"
wait_cores

echo "[ha-k8s] 8 : cdc-worker x2 — un seul leader, reprise < 30 s"
CDC_KEY="$(python3 -c 'import hashlib; print(int.from_bytes(hashlib.sha256(b"geostudio.cdc-worker.leader").digest()[:8],"big")>>1)')"
PSQL=("${K[@]}" exec deploy/postgis -- psql -U gis -d gis -At)
holders() { "${PSQL[@]}" -c "select host(a.client_addr) from pg_locks l join pg_stat_activity a using(pid) where l.locktype='advisory' and l.granted and l.classid::bigint=($CDC_KEY>>32) and l.objid::bigint=($CDC_KEY & 4294967295)" | sed '/^$/d'; }
slot_active() { "${PSQL[@]}" -c "select active from pg_replication_slots where slot_name='geostudio_cdc_slot'"; }
sleep 5
mapfile -t HOLD < <(holders)
[ "${#HOLD[@]}" -eq 1 ] || fail "élection : ${#HOLD[@]} détenteurs du verrou (1 attendu)"
LEADER="$("${K[@]}" get pods -l app.kubernetes.io/component=cdc-worker -o jsonpath="{.items[?(@.status.podIP==\"${HOLD[0]:-none}\")].metadata.name}")"
TAKEOVER=""
if [ -n "$LEADER" ]; then
  echo "[ha-k8s]    leader = $LEADER"
  T_KILL=$(date +%s.%N)
  python3 -c 'import shlex, subprocess, sys; subprocess.run(shlex.split(sys.argv[1]), check=True)' "$(sigkill_cmd "$LEADER" cdc-worker)"
  for _ in $(seq 1 150); do
    mapfile -t H2 < <(holders)
    if [ "${#H2[@]}" -eq 1 ] && [ "${H2[0]}" != "${HOLD[0]}" ] && [ "$(slot_active)" = t ]; then
      TAKEOVER="$(python3 -c "import time;print(round(time.time()-$T_KILL,2))")"; break
    fi
    sleep 0.2
  done
  [ -n "$TAKEOVER" ] && echo "[ha-k8s]    reprise en ${TAKEOVER}s" || fail "cdc-worker : pas de reprise en 30 s"
else
  fail "leader CDC non identifiable (verrou tenu par ${HOLD[0]:-personne})"
fi

# JSON des sondes passé par l'environnement (kill_cmd contient des guillemets échappés).
KILL_JSON="$KILL_JSON" DELETE_JSON="$DELETE_JSON" ROLL_JSON="$ROLL_JSON" WRITE_JSON="$WRITE_JSON" \
python3 - "$OUT/result.json" "$CLUSTER" "$CORE_IMAGE" "$T_UP" "$NODES" "$PDB" "${SPREAD[*]}" "$ALLOWED" "${TAKEOVER:-}" \
  "${FAILS[@]+"${FAILS[@]}"}" <<'PY'
import json, os, sys
out, cluster, image, t_up, nodes, pdb, spread, allowed, takeover, *fails = sys.argv[1:]
j = lambda k: json.loads(os.environ[k])
json.dump({
  "cluster": cluster, "core_image": image, "seconds_helm_install": int(t_up),
  "core_nodes": nodes.split(), "pdb_min_available": pdb, "lb_health_requests_per_pod": spread.split(),
  "limiter": {"group": "sql", "budget_per_min": 10, "allowed_with_2_pods": int(allowed)},
  "failover_sigkill": j("KILL_JSON"), "failover_delete": j("DELETE_JSON"),
  "rollout_restart": j("ROLL_JSON"), "write_failover": j("WRITE_JSON"),
  "cdc_takeover_s": float(takeover) if takeover else None, "failures": fails,
}, open(out, "w"), indent=2)
PY
cat "$OUT/result.json"
[ "${#FAILS[@]}" -eq 0 ] || exit 1
echo "[ha-k8s] OK"
