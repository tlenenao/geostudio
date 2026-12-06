#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# D9 (option PITR) : expéditeur du WAL archivé, service `pg-wal-ship` de la surcouche
# deploy/pitr/docker-compose.pitr.yml (image geostudio-backup : age, gzip, mc).
#   Postgres dépose chaque segment EN CLAIR et atomiquement dans /wal-archive (archive_command) ;
#   ce script le compresse et le chiffre (age, BACKUP_AGE_RECIPIENT — la clé de la sauvegarde
#   quotidienne) dans /wal-archive/enc, supprime le clair, puis copie enc/ hors site (BACKUP_S3_*).
#   La copie hors site n'efface jamais rien côté distant, sauf les fichiers que la rétention vient de
#   purger en local, nommément (une archive locale vidée ne vide pas le bucket).
# Sous-commandes : (aucune) boucle | once | store-base NOM | commit-base NOM | purge | health.
# Runbook : docs/runbooks/2026-12-06-pitr-archivage-wal.md.
set -euo pipefail
shopt -s nullglob

A="${PITR_ARCHIVE_DIR:-/wal-archive}"
E="$A/enc"
RETENTION_DAYS="${PG_WAL_ARCHIVE_RETENTION_DAYS:-7}"
MAX_USE="${PG_WAL_ARCHIVE_MAX_USE_PERCENT:-80}"
BASE_MAX_AGE_MIN=1560  # 26 h : cron quotidien attendu ; aussi la grâce avant la première base
REVOKED_SOURCE="${WAL_SHIP_REVOKED_SOURCE:-/usr/local/bin/backup.sh}"  # surchargé par les tests
OFFSITE="offsite/${BACKUP_S3_BUCKET:-geostudio-backups}/pitr"
BASE_RE='^base-[0-9]{8}T[0-9]{6}Z-[0-9A-F]{24}$'
mkdir -p "$E"
# Mise en service : départ de la grâce avant la première base (health, règle Grafana ops-pitr-archive).
[ -e "$E/.since" ] || touch "$E/.since"

offsite_alias() {
  mc alias set offsite "$BACKUP_S3_ENDPOINT" "$BACKUP_S3_ACCESS_KEY" "$BACKUP_S3_SECRET_KEY" >/dev/null
}

# stdin → $1 chiffré, atomique (.tmp + fsync + mv) : jamais de fichier final tronqué.
put() {
  # Chaîné par && : appelé sous `put … && rm`, où set -e ne s'applique plus.
  gzip -c | age -r "$BACKUP_AGE_RECIPIENT" >"$1.tmp" && sync "$1.tmp" && mv "$1.tmp" "$1"
}

ship_once() {
  local f n
  for f in "$A"/*; do
    n="${f##*/}"
    # .tmp = copie en cours (ou interrompue, reprise par Postgres) : jamais expédiée.
    [ -f "$f" ] && [[ "$n" != *.tmp ]] || continue
    put "$E/$n.gz.age" <"$f" && rm -f "$f"
  done
  if [ -n "${BACKUP_S3_ENDPOINT:-}" ]; then
    # Jamais --remove : un volume local recréé ou vidé effacerait la seule copie hors site.
    offsite_alias && mc mirror --quiet --overwrite --exclude "*.tmp" --exclude ".*" "$E" "$OFFSITE" \
      || { echo "[wal-ship] ERREUR: envoi hors site en échec (nouvel essai au prochain passage)" >&2; return 1; }
  fi
  # Seulement après un passage complet : un hors-site en échec vieillit .ship_ok (health, Grafana).
  touch "$E/.ship_ok"
}

# Rétention : garder la dernière base antérieure à (maintenant − RETENTION_DAYS) — c'est elle qui
# permet de restaurer jusqu'au début de la fenêtre — et toutes les suivantes ; supprimer les bases
# plus anciennes et les segments WAL antérieurs au segment de départ de la plus ancienne gardée.
# Nom d'une base : base-<AAAAMMJJTHHMMSSZ>-<segment WAL courant avant pg_basebackup>.tar.gz.age.
purge() {
  local bases b oldest cutoff seg f n purged=()
  bases=("$E"/base-*.tar.gz.age)
  [ "${#bases[@]}" -gt 0 ] || return 0
  cutoff="$(date -u -d "@$(($(date +%s) - RETENTION_DAYS * 86400))" +%Y%m%dT%H%M%SZ)"
  oldest="${bases[0]##*/}"
  for b in "${bases[@]}"; do
    b="${b##*/}"
    [[ "${b:5:16}" > "$cutoff" ]] || oldest="$b"
  done
  seg="${oldest:22:24}"
  for f in "$E"/*.gz.age; do
    n="${f##*/}"
    case "$n" in
      base-*) [[ "$n" < "$oldest" ]] || continue ;;
      *.history.gz.age) continue ;;  # minuscules, nécessaires au changement de timeline
      # Comparaison sans la timeline (8 premiers caractères), comme pg_archivecleanup.
      *) [[ "${n:8:16}" < "${seg:8:16}" ]] || continue ;;
    esac
    rm -f "$f" && purged+=("$n")
  done
  # La rétention se reporte hors site, nommément.
  # ponytail: un `mc rm` en échec laisse ces fichiers hors site pour toujours (leur copie locale
  # n'existe plus) ; règle de cycle de vie du bucket si ça compte.
  if [ "${#purged[@]}" -gt 0 ] && [ -n "${BACKUP_S3_ENDPOINT:-}" ]; then
    (offsite_alias && for n in "${purged[@]}"; do mc rm --quiet "$OFFSITE/$n" >/dev/null || exit 1; done) \
      || echo "[wal-ship] ERREUR: purge hors site incomplète" >&2
  fi
  return 0
}

health() {
  local use
  use="$(df -P "$A" | awk 'NR==2 {sub("%", "", $5); print $5}')"
  [ "$use" -lt "$MAX_USE" ] || { echo "volume d'archive WAL rempli au-delà de ${MAX_USE}%"; return 1; }
  [ -n "$(find "$E/.ship_ok" -mmin -10 2>/dev/null)" ] || { echo "expédition du WAL arrêtée depuis plus de 10 min"; return 1; }
  # Sans aucune base : grâce de 26 h après la mise en service (.since), pas d'alerte à l'installation.
  local ref=.since
  [ -z "$(find "$E" -maxdepth 1 -name 'base-*.tar.gz.age' -print -quit)" ] || ref='base-*.tar.gz.age'
  [ -n "$(find "$E" -maxdepth 1 -name "$ref" -mmin "-$BASE_MAX_AGE_MIN")" ] \
    || { echo "aucune sauvegarde de base de moins de 26 h (deploy/pitr/base-backup.sh)"; return 1; }
}

check_name() { [[ "$1" =~ $BASE_RE ]] || { echo "[wal-ship] nom de base invalide : $1" >&2; exit 2; }; }

case "${1:-run}" in
  once) ship_once ;;
  purge) purge ;;
  health) health ;;
  store-base) check_name "${2:-}"; gzip -c | age -r "$BACKUP_AGE_RECIPIENT" >"$E/$2.tar.gz.age.tmp" ;;
  commit-base)
    check_name "${2:-}"
    sync "$E/$2.tar.gz.age.tmp"
    mv "$E/$2.tar.gz.age.tmp" "$E/$2.tar.gz.age"
    rm -f "$E"/base-*.tmp  # bases interrompues
    purge
    ;;
  run)
    [ -n "${BACKUP_AGE_RECIPIENT:-}" ] || { echo "[wal-ship] ERREUR: BACKUP_AGE_RECIPIENT non défini — refus d'expédier le WAL en clair" >&2; exit 1; }
    # SEC-01 : clés révoquées lues dans backup.sh de l'image (source unique).
    # Format verrouillé par test_wal_ship_refuses_every_key_revoked_in_backup_sh.
    for revoked in $(sed -n 's/^REVOKED_AGE_RECIPIENTS=(\(.*\))$/\1/p' "$REVOKED_SOURCE" 2>/dev/null); do
      [[ "$BACKUP_AGE_RECIPIENT" != *"$revoked"* ]] \
        || { echo "[wal-ship] ERREUR: BACKUP_AGE_RECIPIENT est une clé révoquée (SEC-01)" >&2; exit 1; }
    done
    alerted=""
    while true; do
      ship_once || echo "[wal-ship] ERREUR: passage d'expédition en échec" >&2
      # Une alerte par cause : rien de neuf tant que le même message dure, une 2e cause alerte.
      if msg="$(health)"; then
        alerted=""
      elif [ "$msg" != "$alerted" ]; then
        echo "[wal-ship] ALERTE: $msg" >&2
        alerted="$msg"
        [ -z "${BACKUP_ALERT_WEBHOOK_URL:-}" ] || curl -fsS -m 10 -H 'Content-Type: application/json' \
          -d "{\"text\":\"[GeoStudio] PITR : ${msg}\"}" "$BACKUP_ALERT_WEBHOOK_URL" >/dev/null \
          || echo "[wal-ship] ERREUR: alerte webhook non délivrée" >&2
      fi
      sleep 60
    done
    ;;
  *) echo "usage: $0 [once|purge|health|store-base NOM|commit-base NOM]" >&2; exit 2 ;;
esac
