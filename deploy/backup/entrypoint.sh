#!/bin/bash
set -euo pipefail

HOUR="$(printf '%02d' "${BACKUP_HOUR:-3}")"
# P27.07 : tentatives bornées par jour, espacées (au lieu d'un dump complet
# toutes les 60 s pendant toute l'heure en échec). Passé le plafond, le jour
# est abandonné ; le healthcheck (fraîcheur de .last_success) passe unhealthy.
MAX_ATTEMPTS="${BACKUP_MAX_ATTEMPTS:-3}"
RETRY_DELAY="${BACKUP_RETRY_DELAY_SECONDS:-900}"
echo "[backup] planifié quotidiennement à ${HOUR}:00 UTC"

BACKUP_SCRIPT="${BACKUP_SCRIPT:-/usr/local/bin/backup.sh}"

run_day() {
  local rc=0 attempt
  for attempt in $(seq 1 "$MAX_ATTEMPTS"); do
    if [ "$rc" = 75 ]; then
      "$BACKUP_SCRIPT" --upload-only && return 0 || rc=$?
    else
      "$BACKUP_SCRIPT" && return 0 || rc=$?
    fi
    echo "[backup] échec (code ${rc}), tentative ${attempt}/${MAX_ATTEMPTS}" >&2
    [ "$attempt" -lt "$MAX_ATTEMPTS" ] && sleep "$RETRY_DELAY"
  done
  return 1
}

# REV-281c : alerte à la source quand un jour est abandonné (le profil
# observability ne scrape pas l'état Docker : pas de règle Grafana possible).
# Corps {"text": …} accepté par Slack, Mattermost et Rocket.Chat.
alert_abandon() {
  [ -n "${BACKUP_ALERT_WEBHOOK_URL:-}" ] || return 0
  curl -fsS -m 10 -H 'Content-Type: application/json' \
    -d "{\"text\":\"[GeoStudio] sauvegarde abandonnée pour $1 après ${MAX_ATTEMPTS} tentatives\"}" \
    "$BACKUP_ALERT_WEBHOOK_URL" >/dev/null \
    || echo "[backup] ERREUR: alerte webhook non délivrée" >&2
}

LAST_RUN_DATE=""
# O02 (#273, V5) : sauvegarde active dès l'installation. Sans aucun succès antérieur
# (.last_success absent = instance neuve ou jamais sauvegardée), un premier cycle tourne
# tout de suite au lieu d'attendre BACKUP_HOUR : un échec (clé, cible S3) se voit et
# alerte le jour de l'installation, pas 24 h plus tard. Un redémarrage ne re-dumpe pas.
if [ ! -e "${BACKUP_ARCHIVES_DIR:-/backup/archives}/.last_success" ]; then
  echo "[backup] aucune sauvegarde réussie : premier cycle immédiat"
  now_date="$(date -u +%Y-%m-%d)"
  run_day || {
    echo "[backup] ERREUR: abandon de la première sauvegarde après ${MAX_ATTEMPTS} tentatives" >&2
    alert_abandon "$now_date"
  }
  # Seulement pendant l'heure planifiée : ailleurs, le cycle du jour tourne quand même
  # (sinon jusqu'à 26 h d'écart avec la suivante, au-delà du seuil du healthcheck).
  if [ "$(date -u +%H)" = "$HOUR" ]; then LAST_RUN_DATE="$now_date"; fi
fi
while true; do
  now_date="$(date -u +%Y-%m-%d)"
  now_hour="$(date -u +%H)"
  if [ "$now_hour" = "$HOUR" ] && [ "$now_date" != "$LAST_RUN_DATE" ]; then
    run_day || {
      echo "[backup] ERREUR: abandon pour ${now_date} après ${MAX_ATTEMPTS} tentatives" >&2
      alert_abandon "$now_date"
    }
    LAST_RUN_DATE="$now_date"
  fi
  sleep 60
done
