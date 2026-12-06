#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Montée de version GeoStudio (OPS-07, porte V5). Lancer DEPUIS LE CHECKOUT DE LA VERSION CIBLE :
#   git fetch --tags && git checkout vX.Y.Z && ./scripts/upgrade.sh vX.Y.Z
# Sauvegarde forcée → compose épinglé + signatures → pull → up → migrations à la tête → fumée.
# Montée supportée depuis v0.2.0 (D14). Aucun retour arrière automatique après le redémarrage :
# une migration appliquée ne se défait pas sans restauration
# (docs/runbooks/2026-07-24-restauration-sauvegardes.md).
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=scripts/lib/common.sh
. scripts/lib/common.sh

TARGET="${1:-}"
[ -n "$TARGET" ] || { echo "usage : scripts/upgrade.sh <vX.Y.Z|edge>" >&2; exit 2; }
[ -f .env ] || { echo "✗ .env absent : ce dépôt n'est pas une instance installée (scripts/install.sh)." >&2; exit 1; }
CURRENT="$(env_value GEOSTUDIO_VERSION)"
case "$CURRENT" in
  ""|latest|v0.0.*|v0.1.*)
    echo "✗ Montée supportée depuis v0.2.0 (D14) ; version actuelle : ${CURRENT:-inconnue}." >&2
    exit 1 ;;
esac

# Avant v0.4, l'installeur n'écrivait pas COMPOSE_FILE et Tailscale était le seul mode.
if [ -z "$(env_value COMPOSE_FILE)" ]; then
  set_env_var COMPOSE_FILE "docker-compose.yml:docker-compose.prod.yml:deploy/ingress/tailscale.yml"
fi
PREV_COMPOSE_FILE="$(env_value COMPOSE_FILE)"

echo "── Sauvegarde avant montée ──"
rc=0
docker compose run --rm --no-deps --entrypoint /usr/local/bin/backup.sh backup || rc=$?
case "$rc" in
  0) echo "✓ Sauvegarde faite." ;;
  75) echo "⚠ Archive locale écrite, envoi distant différé (relancé par le service backup)." ;;
  *) echo "✗ Sauvegarde en échec (code ${rc}) : montée annulée, rien n'a changé." >&2; exit 1 ;;
esac

echo "── Images de ${TARGET} ──"
# fetch_digests efface les fichiers épinglés en cas d'échec : on garde l'état précédent.
for f in docker-compose.digests.yml docker-compose.pitr-digests.yml; do
  [ -f "$f" ] && cp "$f" "$f.prev"
done
restore_previous() {
  set_env_var GEOSTUDIO_VERSION "$CURRENT"
  set_env_var COMPOSE_FILE "$PREV_COMPOSE_FILE"
  local f
  for f in docker-compose.digests.yml docker-compose.pitr-digests.yml; do
    if [ -f "$f.prev" ]; then mv -f "$f.prev" "$f"; fi
  done
}

# Retire/ajoute une entrée dans COMPOSE_FILE (liste séparée par « : »).
compose_without() { printf '%s' ":$(env_value COMPOSE_FILE):" | sed "s|:$1:|:|g; s|^:||; s|:\$||"; }
compose_with() { local c; c="$(compose_without "$1")"; printf '%s:%s' "$c" "$1"; }

rc=0
fetch_digests "$TARGET" || rc=$?
if [ "$rc" = 1 ]; then restore_previous; exit 1; fi
if [ "$rc" = 0 ]; then
  set_env_var COMPOSE_FILE "$(compose_with docker-compose.digests.yml)"
  case ":$(env_value COMPOSE_FILE):" in
    *:deploy/pitr/docker-compose.pitr.yml:*)
      pin_pitr_overlay "$TARGET" || { restore_previous; exit 1; }
      set_env_var COMPOSE_FILE "$(compose_with docker-compose.pitr-digests.yml)" ;;
  esac
else
  # Version sans Release (GEOSTUDIO_ALLOW_UNPINNED=1) : plus de fichier épinglé à référencer.
  set_env_var COMPOSE_FILE "$(compose_without docker-compose.digests.yml)"
  set_env_var COMPOSE_FILE "$(compose_without docker-compose.pitr-digests.yml)"
fi
if [ "$rc" = 0 ]; then
  # Garde de version, indépendante de l'opt-out cosign : un digests d'une autre version
  # laisserait les anciennes images en place sans erreur.
  pinned="$(sed -n '1s/^# geostudio-version: //p' docker-compose.digests.yml)"
  if [ "$pinned" != "$TARGET" ]; then
    echo "✗ docker-compose.digests.yml est celui de ${pinned:-<version inconnue>}, pas de ${TARGET}." >&2
    restore_previous
    exit 1
  fi
fi
set_env_var GEOSTUDIO_VERSION "$TARGET"
if ! verify_signatures "$TARGET"; then
  restore_previous
  exit 1
fi
rm -f docker-compose.digests.yml.prev docker-compose.pitr-digests.yml.prev
docker compose pull || { restore_previous; echo "✗ Téléchargement des images impossible : version ${CURRENT} conservée." >&2; exit 1; }

echo "── Redémarrage (migrations appliquées par core au démarrage) ──"
reprise="  Reprise : restaurer la sauvegarde ci-dessus (docs/runbooks/2026-07-24-restauration-sauvegardes.md) avec GEOSTUDIO_VERSION=${CURRENT}."
docker compose up -d --remove-orphans || { echo "✗ docker compose up en échec." >&2; echo "$reprise" >&2; exit 1; }
wait_core || { echo "✗ Le cœur ne répond pas après la montée (docker compose logs core)." >&2; echo "$reprise" >&2; exit 1; }
if ! docker compose exec -T core alembic current 2>/dev/null | grep -q "(head)"; then
  echo "✗ Les migrations ne sont pas à la tête (docker compose exec core alembic current)." >&2
  echo "$reprise" >&2
  exit 1
fi
echo "✓ Montée ${CURRENT} → ${TARGET} vérifiée (cœur joignable, migrations à la tête)."
