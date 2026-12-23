#!/bin/bash
set -euo pipefail

# P27.07 : codes de sortie — 0 = tout est fait ; 75 (EX_TEMPFAIL, jamais un code d outil : tar/pg_dump rendent 2) = archive locale écrite et
# rotée mais envoi hors-site en échec (l'entrypoint ne relance alors que
# `--upload-only`, sans refaire de dump ni dupliquer d'archive) ; autre = échec.
# /backup/archives/.last_success n'est touché qu'après un succès complet : c'est
# la sonde de fraîcheur du healthcheck (docker-compose.prod.yml).
ARCHIVES_DIR="${BACKUP_ARCHIVES_DIR:-/backup/archives}"
UPLOAD_ONLY=0
[ "${1:-}" = "--upload-only" ] && UPLOAD_ONLY=1

upload_offsite() {
  [ -n "${BACKUP_S3_ENDPOINT:-}" ] || return 0
  mc alias set offsite "$BACKUP_S3_ENDPOINT" "$BACKUP_S3_ACCESS_KEY" "$BACKUP_S3_SECRET_KEY" >/dev/null \
    && mc cp --quiet "${ARCHIVES_DIR}/$1" "offsite/${BACKUP_S3_BUCKET}/" \
    && echo "[backup] envoyé vers offsite/${BACKUP_S3_BUCKET}/$1"
}

if [ "$UPLOAD_ONLY" = 1 ]; then
  LATEST="$(cd "$ARCHIVES_DIR" && ls -1 *.tar.gz.age 2>/dev/null | sort | tail -n 1 || true)"
  [ -n "$LATEST" ] || { echo "[backup] ERREUR: aucune archive locale à envoyer" >&2; exit 1; }
  if upload_offsite "$LATEST"; then
    touch "${ARCHIVES_DIR}/.last_success"
    exit 0
  fi
  echo "[backup] ERREUR: envoi hors-site de ${LATEST} en échec" >&2
  exit 75
fi

# Refus AVANT tout dump (AUD-034) : sans destinataire, l'ancien contrôle
# n'intervenait qu'à l'étape 4, après des heures de dump et de miroir.
if [ -z "${BACKUP_AGE_RECIPIENT:-}" ]; then
  echo "[backup] ERREUR: BACKUP_AGE_RECIPIENT non défini — refus de stocker un backup en clair" >&2
  exit 1
fi

# SEC-01 (D4) : clé de test générée le 2026-07-24 pour un exercice de restauration, dont la
# clé PRIVÉE reste lisible dans l'historique public (commits 0b4733a1, b4402f6c). Toute
# archive chiffrée pour elle est lisible par n'importe qui : refus explicite.
REVOKED_AGE_RECIPIENTS=(age17n65zwd5drve2uahu22lcsd9s83x820mrhmdzyd9mku7rtm0wptsvgndy6)
for revoked in "${REVOKED_AGE_RECIPIENTS[@]}"; do
  if [[ "$BACKUP_AGE_RECIPIENT" == *"$revoked"* ]]; then
    echo "[backup] ERREUR: BACKUP_AGE_RECIPIENT est une clé révoquée (SEC-01 : clé privée publique) — générez une nouvelle paire avec age-keygen" >&2
    exit 1
  fi
done

# Hôtes réglables (Helm, base externe) ; défauts = services du compose.
PG_HOST="${PG_HOST:-postgis}"
PG_PORT="${PG_PORT:-5432}"
MINIO_URL="${BACKUP_MINIO_URL:-http://minio:9000}"

DATE="$(date -u +%Y%m%d-%H%M%S)"
WORK_ROOT="${BACKUP_WORK_DIR:-/backup/work}"
WORKDIR="${WORK_ROOT}/${DATE}"
PARTIAL="${ARCHIVES_DIR}/${DATE}.tar.gz.age.partial"
# Purge systématique du répertoire de travail en clair (dump Postgres, export
# Keycloak, miroir MinIO) et d'une archive chiffrée incomplète, quelle que soit
# l'issue du script (succès, échec sous `set -e`, signal) — cf. plan §4.1 : le
# contenu en clair ne doit jamais survivre au-delà de cette exécution.
trap 'rm -rf "$WORKDIR" "$PARTIAL"' EXIT
mkdir -p "$WORKDIR" "$ARCHIVES_DIR"

echo "[backup] ${DATE} — début"

# ── 1. Postgres (dump logique, format custom — compressé, portable) ──
PGPASSWORD="$PG_PASSWORD" pg_dump -h "$PG_HOST" -p "$PG_PORT" -U gis -d gis \
  --format=custom --file="${WORKDIR}/postgres.dump"
echo "[backup] postgres.dump: $(du -h "${WORKDIR}/postgres.dump" | cut -f1)"
# SEC-02/OPS-15 : Keycloak a sa propre base depuis la v0.4 ; dump séparé (restauration par composant).
PGPASSWORD="$PG_PASSWORD" pg_dump -h "$PG_HOST" -p "$PG_PORT" -U gis -d keycloak \
  --format=custom --file="${WORKDIR}/keycloak.dump"
echo "[backup] keycloak.dump: $(du -h "${WORKDIR}/keycloak.dump" | cut -f1)"

# ── 2. MinIO (miroir des buckets de données) ──
#
# Périmètre : les cinq buckets dont le contenu est IRREMPLAÇABLE.
#   - thumbnails/uploads : fichiers déposés par les utilisateurs ;
#   - cdc : journal de réplication, socle de tout l'analytique ;
#   - tileset3d/terrain3d : un tileset 3D ou un COG de terrain uploadé est
#     un objet S3 JAMAIS extrait, sans autre copie, dont les métadonnées
#     vivent dans BuilderConfig. Sans lui, la restauration fait réapparaître
#     l'item intact en pointant sur une clé disparue — cassé pour toujours,
#     et sans erreur au moment de la restauration (SP-21, chantier 1.3).
#
# Volontairement EXCLUS, et c'est écrit ici pour que ça ne se redécouvre
# pas : `exports` et `appexports` ne contiennent que des artefacts
# régénérables (un PDF de rapport, un bundle d'app se re-demandent). Toute
# exclusion nouvelle doit aussi être déclarée dans
# core/tests/test_deployability.py::BACKUP_EXCLUDED_BUCKETS.
mc alias set local "$MINIO_URL" "$MINIO_USER" "$MINIO_PASSWORD" >/dev/null
mkdir -p "${WORKDIR}/minio"
# shellcheck source=deploy/backup/buckets.sh
. "$(dirname "$0")/buckets.sh"
# shellcheck disable=SC2086 # découpage voulu : un nom de bucket par mot
for bucket in $BACKUP_BUCKETS; do
  if mc ls "local/${bucket}" >/dev/null 2>&1; then
    mc mirror --overwrite --quiet "local/${bucket}" "${WORKDIR}/minio/${bucket}"
  else
    echo "[backup] bucket ${bucket} absent — rien à mirorer (jamais utilisé)"
  fi
done

# ── 3. Keycloak (export du realm — filet de sécurité : la base `keycloak` est déjà couverte par
#    keycloak.dump ci-dessus ; ce JSON reste un secours portable et lisible) ──
# Préfixe /auth = overlay prod (KC_HTTP_RELATIVE_PATH) ; la stack de rejeu (compose seul) sert Keycloak
# à la racine : KEYCLOAK_BASE_URL=http://keycloak:8080 (scripts/replay/restore-oidc.sh).
KC_BASE="${KEYCLOAK_BASE_URL:-http://keycloak:8080/auth}"
# S02/REV-414 : client de service (secret sur stdin, hors de `ps`) ; le grant mot de passe ne reste
# que pour une stack sans installeur (drill), où `admin` n'a pas d'OTP imposé.
if [ -n "${KEYCLOAK_CLIENT_SECRET:-}" ]; then
  KC_TOKEN="$(printf '%s' "$KEYCLOAK_CLIENT_SECRET" | curl -sf -X POST \
    "${KC_BASE}/realms/master/protocol/openid-connect/token" \
    -d "client_id=${KEYCLOAK_CLIENT_ID:-geostudio-automation}" -d "grant_type=client_credentials" \
    --data-urlencode "client_secret@-" \
    | jq -r .access_token)"
else
  KC_TOKEN="$(curl -sf -X POST \
    "${KC_BASE}/realms/master/protocol/openid-connect/token" \
    -d "client_id=admin-cli" -d "username=${KEYCLOAK_ADMIN:-admin}" \
    -d "password=${KEYCLOAK_ADMIN_PASSWORD:-}" -d "grant_type=password" \
    | jq -r .access_token)"
fi
if [ -z "$KC_TOKEN" ] || [ "$KC_TOKEN" = "null" ]; then
  echo "[backup] ERREUR: impossible d'obtenir un token admin Keycloak" >&2
  exit 1
fi
curl -sf -X POST \
  "${KC_BASE}/admin/realms/geostudio/partial-export?exportClients=true&exportGroupsAndRoles=true" \
  -H "Authorization: Bearer ${KC_TOKEN}" -H "Content-Type: application/json" -d '{}' \
  -o "${WORKDIR}/keycloak-realm.json"
if ! jq -e '.realm == "geostudio"' "${WORKDIR}/keycloak-realm.json" >/dev/null 2>&1; then
  echo "[backup] ERREUR: export du realm Keycloak invalide/vide" >&2
  exit 1
fi

# ── 4. Empaqueter + chiffrer en flux (AUD-184 : plus d'archive en clair sur
#    /tmp, qui doublait l'espace requis dans la couche du conteneur) ──
# Borne haute de l'archive = taille du répertoire de travail (le tar.gz
# compresse) : refuser plutôt que remplir le disque des archives à mi-chemin.
need_kb="$(du -sk "$WORKDIR" | cut -f1)"
avail_kb="$(df -Pk "$ARCHIVES_DIR" | awk 'NR==2 {print $4}')"
if [ "$avail_kb" -lt $((need_kb + 1024)) ]; then  # + 1 Mio de marge (en-têtes age, métadonnées)
  echo "[backup] ERREUR: espace insuffisant dans ${ARCHIVES_DIR} (${avail_kb} Kio libres, jusqu'à ${need_kb} Kio requis)" >&2
  exit 1
fi
# `.partial` puis renommage : une archive tronquée (pipeline en échec) n'est
# jamais prise pour la dernière par --upload-only ni par la rotation.
tar -czf - -C "$WORK_ROOT" "${DATE}" | age -r "$BACKUP_AGE_RECIPIENT" -o "$PARTIAL"
mv "$PARTIAL" "${ARCHIVES_DIR}/${DATE}.tar.gz.age"
echo "[backup] archive chiffrée: ${ARCHIVES_DIR}/${DATE}.tar.gz.age"

# ── 5. Rotation locale (7 quotidiennes + 4 hebdomadaires) — AVANT l'envoi
#    hors-site : un échec réseau ne doit jamais empêcher de purger le disque ──
LOCAL_FILES="$(cd "$ARCHIVES_DIR" && ls -1 *.tar.gz.age 2>/dev/null || true)"
TO_DELETE="$(python3 /usr/local/bin/retention.py "$LOCAL_FILES")"
for f in $TO_DELETE; do
  rm -f "${ARCHIVES_DIR}/${f}"
  echo "[backup] rotation: supprimé localement ${f}"
done

# ── 6. Envoi hors-site (optionnel — avertissement clair si absent), puis
#    rotation hors-site sur la même politique — exécutée MÊME si l'envoi
#    échoue (REV-281f) : sinon le bucket distant grossit pendant toute la
#    panne. Code 75 ensuite, pour que l'entrypoint relance l'envoi seul. ──
if [ -n "${BACKUP_S3_ENDPOINT:-}" ]; then
  upload_rc=0
  upload_offsite "${DATE}.tar.gz.age" || upload_rc=$?
  for f in $TO_DELETE; do
    mc rm --quiet "offsite/${BACKUP_S3_BUCKET}/${f}" 2>/dev/null || true
  done
  if [ "$upload_rc" != 0 ]; then
    echo "[backup] ERREUR: envoi hors-site en échec — archive locale conservée" >&2
    exit 75
  fi
else
  echo "[backup] AVERTISSEMENT: aucune cible hors-site configurée (BACKUP_S3_ENDPOINT vide)." >&2
  echo "[backup] Les sauvegardes restent UNIQUEMENT sur cette machine — ne protège ni de" >&2
  echo "[backup] l'incendie, ni du vol, ni de la panne disque. Configurer BACKUP_S3_* dès que possible." >&2
fi

touch "${ARCHIVES_DIR}/.last_success"

echo "[backup] ${DATE} — terminé"
