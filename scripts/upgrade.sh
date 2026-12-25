#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Montée de version GeoStudio (OPS-07, porte V5). Lancer DEPUIS LE CHECKOUT DE LA VERSION CIBLE :
#   git fetch --tags && git checkout vX.Y.Z && ./scripts/upgrade.sh vX.Y.Z
# Sauvegarde forcée → compose épinglé + signatures → pull → up → migrations à la tête → fumée
# → durcissement du realm Keycloak (exige jq).
# Version sans Release GitHub (edge) : GEOSTUDIO_ALLOW_UNPINNED=1 (images tirées par tag).
# Rétrogradation refusée sauf GEOSTUDIO_ALLOW_DOWNGRADE=1. Délai d'attente du cœur :
# GEOSTUDIO_WAIT_TRIES (60 essais de 5 s). Une montée interrompue laisse .upgrade-in-progress :
# relancer la même commande reprend sans nouvelle sauvegarde ;
# après une restauration manuelle : scripts/upgrade.sh --abandon.
# Montée supportée depuis v0.2.0 (D14). Aucun retour arrière automatique après le redémarrage :
# une migration appliquée ne se défait pas sans restauration
# (docs/runbooks/2026-07-24-restauration-sauvegardes.md).
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=scripts/lib/common.sh
. scripts/lib/common.sh

if [ "${1:-}" = "--abandon" ]; then
  # À utiliser APRÈS une restauration manuelle (runbook) : lève le marqueur et les .prev périmés.
  if [ ! -f .upgrade-in-progress ]; then
    echo "Aucune montée en cours (pas de .upgrade-in-progress) : rien à abandonner."
    exit 0
  fi
  echo "Marqueur levé — sauvegarde à avoir restaurée :"
  grep -E '^(backup|from|target)=' .upgrade-in-progress | sed 's/^/  /' || true
  afrom="$(sed -n 's/^from=//p' .upgrade-in-progress)"
  rm -f .upgrade-in-progress
  # Retour vers une v0.2/v0.3 : la base `keycloak` créée par la montée est périmée dès que la
  # restauration remet Keycloak dans `gis`. La garder ferait repartir la montée suivante sur des
  # comptes obsolètes (check-keycloak la croirait migrée). Au mieux : postgis doit tourner.
  case "$afrom" in
    v0.2.*|v0.3.*)
      # Garde : ne supprimer que si `gis` porte encore le realm (la restauration v0.2 a bien remis
      # Keycloak dans `gis`). Sinon la base `keycloak` est peut-être la SEULE copie des comptes.
      gis_realm="$(docker compose exec -T postgis psql -U gis -d gis -Atc \
        "SELECT count(*) FROM realm WHERE name = 'geostudio'" 2>/dev/null || true)"
      # Fail-closed : seule une valeur entière >= 1 autorise le DROP (sortie vide ou non numérique : non).
      if ! [[ "$gis_realm" =~ ^[0-9]+$ ]] || [ "$gis_realm" -lt 1 ]; then
        echo "  ✗ base 'keycloak' conservée : 'gis' ne contient pas le realm geostudio (restauration v0.2 non faite ou postgis arrêté) ; elle peut être la seule copie des comptes." >&2
      elif docker compose exec -T postgis psql -U gis -d postgres -v ON_ERROR_STOP=1 -qc \
        'DROP DATABASE IF EXISTS keycloak WITH (FORCE)' >/dev/null 2>&1; then
        echo "  base 'keycloak' supprimée (Keycloak est de nouveau dans 'gis')"
      else
        echo "  ⚠ base 'keycloak' non supprimée : la supprimer avant la prochaine montée (runbook montee-de-version § 4)." >&2
      fi
      here="$(git describe --tags --exact-match 2>/dev/null || true)"
      [ "$here" = "$afrom" ] || echo "  ⚠ checkout actuel (${here:-hors tag}) ≠ ${afrom} : le compose de la montée lancerait db-init sur une image ${afrom} qui n'a pas db_roles.py." >&2 ;;
  esac
  for f in docker-compose.digests.yml.prev docker-compose.pitr-digests.yml.prev; do
    if [ -f "$f" ]; then rm -f "$f"; echo "  retiré : $f"; fi
  done
  echo "✓ Montée abandonnée (l'état doit avoir été restauré à la main)."
  exit 0
fi
TARGET="${1:-}"
[ -n "$TARGET" ] || { echo "usage : scripts/upgrade.sh <vX.Y.Z|edge>  (edge : GEOSTUDIO_ALLOW_UNPINNED=1)" >&2; exit 2; }
[ -f .env ] || { echo "✗ .env absent : ce dépôt n'est pas une instance installée (scripts/install.sh)." >&2; exit 1; }
command -v jq >/dev/null 2>&1 || { echo "✗ jq est requis (durcissement du realm Keycloak en fin de montée) : l'installer puis relancer." >&2; exit 1; }
# SEC-02 : mots de passe des rôles Postgres absents d'un .env pré-v0.4 (db-init refuse de démarrer sans).
ensure_generated_secrets
CURRENT="$(env_value GEOSTUDIO_VERSION)"
MARKER=.upgrade-in-progress
BACKUP_NAME=inconnue
RESUME=0
if [ -f "$MARKER" ]; then
  mtarget="$(sed -n 's/^target=//p' "$MARKER")"
  if [ "$mtarget" != "$TARGET" ]; then
    echo "✗ Une montée vers ${mtarget} est en cours (${MARKER}) : la relancer (scripts/upgrade.sh ${mtarget}) ou, après restauration manuelle, lever le marqueur : scripts/upgrade.sh --abandon." >&2
    exit 1
  fi
  CURRENT="$(sed -n 's/^from=//p' "$MARKER")"
  BACKUP_NAME="$(sed -n 's/^backup=//p' "$MARKER")"
  RESUME=1
fi
case "$CURRENT" in
  ""|latest|v0.0.*|v0.1.*)
    echo "✗ Montée supportée depuis v0.2.0 (D14) ; version actuelle : ${CURRENT:-inconnue}." >&2
    exit 1 ;;
esac
# Rétrogradation : une migration appliquée ne se défait pas (comparaison seulement entre vX.Y.Z,
# semver : la version finale est postérieure à ses pré-releases, rc1 < rc2 < final).
semver_lt() { # $1 < $2 ?
  local a="${1#v}" b="${2#v}" ca cb
  ca="${a%%-*}"; cb="${b%%-*}"
  if [ "$ca" != "$cb" ]; then
    [ "$(printf '%s\n%s\n' "$ca" "$cb" | sort -V | head -n 1)" = "$ca" ]
    return
  fi
  [ "$a" = "$b" ] && return 1
  [ "$a" != "$ca" ] || return 1                    # a final, b pré-release : a > b
  [ "$b" = "$cb" ] && return 0                     # a pré-release, b final : a < b
  [ "$(printf '%s\n%s\n' "$a" "$b" | sort -V | head -n 1)" = "$a" ]  # rc1 / rc2
}
if [ "$RESUME" = 0 ] && [[ "$TARGET" =~ ^v[0-9] && "$CURRENT" =~ ^v[0-9] ]] \
   && semver_lt "$TARGET" "$CURRENT" \
   && [ "${GEOSTUDIO_ALLOW_DOWNGRADE:-0}" != 1 ]; then
  echo "✗ Rétrogradation ${CURRENT} → ${TARGET} refusée (les migrations ne se défont pas) ; GEOSTUDIO_ALLOW_DOWNGRADE=1 pour la forcer." >&2
  exit 1
fi

# Avant v0.4, l'installeur n'écrivait pas COMPOSE_FILE et Tailscale était le seul mode.
# Écrit dans .env seulement après la sauvegarde ; exporté d'ici là pour que `compose run` voie la prod.
PREV_COMPOSE_FILE="$(env_value COMPOSE_FILE)"
WROTE_COMPOSE=1
if [ -z "$PREV_COMPOSE_FILE" ]; then
  PREV_COMPOSE_FILE="docker-compose.yml:docker-compose.prod.yml:deploy/ingress/tailscale.yml"
  WROTE_COMPOSE=0
  export COMPOSE_FILE="$PREV_COMPOSE_FILE"
fi

# Même époque : profils jamais persistés (cf. legacy_compose_profiles), déduits AVANT la sauvegarde
# tant que les conteneurs existent, écrits avec COMPOSE_FILE.
WROTE_PROFILES=1
if ! grep -q '^COMPOSE_PROFILES=' .env; then
  LEGACY_PROFILES="$(legacy_compose_profiles)"
  WROTE_PROFILES=0
  echo "Profils de l'instance (déduits de .env et des conteneurs) : ${LEGACY_PROFILES:-aucun}"
fi

if [ "$RESUME" = 1 ]; then
  echo "── Reprise de la montée ${CURRENT} → ${TARGET} (sauvegarde d'avant montée conservée : ${BACKUP_NAME}) ──"
else
  echo "── Sauvegarde avant montée ──"
  # S02 : la sauvegarde exporte le realm via le client `geostudio-automation` (client_credentials) ;
  # sur une instance d'avant S02 il n'existe pas encore : kc_login le crée (Keycloak en place,
  # mot de passe admin) avant la sauvegarde, sinon toute montée échouerait ici.
  if ! kc_login /opt/keycloak/bin/kcadm.sh; then
    echo "✗ Connexion Keycloak (client geostudio-automation) impossible : montée annulée, rien n'a changé (Keycloak doit tourner)." >&2
    exit 1
  fi
  rc=0
  backup_out="$(mktemp)"
  # L'image N-1 (v0.2.x) a un backup.sh qui exige KEYCLOAK_ADMIN(_PASSWORD) (password grant) et
  # ignore le client de service ; le compose actuel ne les fournit plus (S02). Avant la montée le
  # compte admin n'a pas encore d'OTP (durcissement en fin de montée) : on les lui passe, mot de
  # passe par l'environnement du processus (hors de `ps`). Une image récente les ignore.
  KEYCLOAK_ADMIN_PASSWORD="$(env_value KC_PASSWORD)" docker compose run --rm --no-deps \
    -e KEYCLOAK_ADMIN=admin -e KEYCLOAK_ADMIN_PASSWORD \
    --entrypoint /usr/local/bin/backup.sh backup | tee "$backup_out" || rc=${PIPESTATUS[0]}
  BACKUP_NAME="$(sed -n 's|.*archive chiffrée: .*/||p' "$backup_out" | tail -n 1)"
  rm -f "$backup_out"
  : "${BACKUP_NAME:=inconnue}"
  case "$rc" in
    0) echo "✓ Sauvegarde faite." ;;
    75) echo "⚠ Archive locale écrite, envoi distant différé (relancé par le service backup)." ;;
    *) echo "✗ Sauvegarde en échec (code ${rc}) : montée annulée, rien n'a changé." >&2; exit 1 ;;
  esac
  printf 'from=%s\ntarget=%s\nbackup=%s\n' "$CURRENT" "$TARGET" "$BACKUP_NAME" >"$MARKER"
fi
if [ "$WROTE_COMPOSE" = 0 ]; then
  unset COMPOSE_FILE
  set_env_var COMPOSE_FILE "$PREV_COMPOSE_FILE"
fi
if [ "$WROTE_PROFILES" = 0 ]; then
  set_env_var COMPOSE_PROFILES "$LEGACY_PROFILES"
fi

echo "── Images de ${TARGET} ──"
# fetch_digests efface les fichiers épinglés en cas d'échec : on garde l'état précédent.
# Les .prev ne sont supprimés qu'après un `up` sain : un `pull` en échec doit tout restaurer.
for f in docker-compose.digests.yml docker-compose.pitr-digests.yml; do
  # Montée neuve (pas une reprise) : un .prev ancien serait celui d'une montée abandonnée.
  if [ "$RESUME" = 0 ]; then rm -f "$f.prev"; fi
  if [ -f "$f" ] && [ ! -f "$f.prev" ]; then cp "$f" "$f.prev"; fi
  # .cur : ce que COMPOSE_FILE référence déjà en reprise (.prev y est l'ancienne version).
  if [ "$RESUME" = 1 ] && [ -f "$f" ]; then cp "$f" "$f.cur"; fi
done
restore_previous() {
  local f
  # En reprise, la base est déjà migrée : revenir aux anciennes images serait pire. On garde
  # seulement les fichiers épinglés de cette montée.
  if [ "$RESUME" = 1 ]; then
    for f in docker-compose.digests.yml docker-compose.pitr-digests.yml; do
      if [ -f "$f.cur" ]; then mv -f "$f.cur" "$f"; fi
    done
    return 0
  fi
  rm -f "$MARKER"
  set_env_var GEOSTUDIO_VERSION "$CURRENT"
  set_env_var COMPOSE_FILE "$PREV_COMPOSE_FILE"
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
# Clés de préréglage ajoutées depuis l'installation (ex. etl-worker en standard) ; GEOSTUDIO_SIZE
# absent = instance d'avant les préréglages, laissée à install.sh.
[ -z "$(env_value GEOSTUDIO_SIZE)" ] || fill_missing_preset_keys "$(env_value GEOSTUDIO_SIZE)"
docker compose pull || { restore_previous; echo "✗ Téléchargement des images impossible : version ${CURRENT} conservée." >&2; exit 1; }

echo "── Redémarrage (migrations appliquées par core au démarrage) ──"
reprise="  Reprise : relancer scripts/upgrade.sh ${TARGET}, ou revenir en arrière : git checkout ${CURRENT} (son compose, sinon db-init échoue sur une image sans db_roles.py), restaurer la sauvegarde d'avant montée ${BACKUP_NAME} (docs/runbooks/2026-07-24-restauration-sauvegardes.md) avec GEOSTUDIO_VERSION=${CURRENT}, puis depuis le checkout de la montée : scripts/upgrade.sh --abandon (docs/runbooks/2026-10-17-montee-de-version.md § 4)."
# SEC-02/OPS-15 : montée depuis une v0.2/v0.3, Keycloak a ses données dans `gis`. Les déplacer
# AVANT que Keycloak démarre sur sa base dédiée (sortie 3 de keycloak-db-check ; cf. install.sh).
kc_check=0
docker compose run --rm keycloak-db-check || kc_check=$?
if [ "$kc_check" = "3" ]; then
  bash scripts/keycloak-move-db.sh --yes || { echo "✗ Déplacement des données Keycloak en échec." >&2; echo "$reprise" >&2; exit 1; }
elif [ "$kc_check" != "0" ]; then
  echo "✗ Vérification de la base Keycloak en échec (code ${kc_check})." >&2
  echo "$reprise" >&2
  exit 1
fi
docker compose up -d --remove-orphans || { echo "✗ docker compose up en échec." >&2; echo "$reprise" >&2; exit 1; }
if ! wait_core; then
  if docker compose ps --status running --services 2>/dev/null | grep -qx core; then
    echo "✗ Le cœur est encore en démarrage ou en migration : patienter puis relancer scripts/upgrade.sh ${TARGET} (ou augmenter GEOSTUDIO_WAIT_TRIES, 60 essais de 5 s)." >&2
  else
    echo "✗ Le cœur n'est pas démarré après la montée (docker compose logs core)." >&2
  fi
  echo "$reprise" >&2
  exit 1
fi
# Sortie d'alembic affichée en cas d'échec : masquée, un KeyError d'env.py a passé pour « pas à la tête ».
if ! alembic_out="$(docker compose exec -T core alembic current 2>&1)" || ! grep -q "(head)" <<<"$alembic_out"; then
  echo "✗ Les migrations ne sont pas à la tête (docker compose exec core alembic current) :" >&2
  printf '%s\n' "$alembic_out" | tail -n 5 >&2
  echo "$reprise" >&2
  exit 1
fi
# SEC-05/SEC-08 : l'import du realm ne rejoue jamais sur un realm existant ; une instance
# v0.2/v0.3 reçoit ici TLS exigé, politique de mot de passe, OTP admin et client de synchro.
kc="/opt/keycloak/bin/kcadm.sh"
COMPOSE="docker compose"
# Sous-shell hors de tout `if`/`&&` : `set -e` y reste actif dans les fonctions, une étape
# intermédiaire en échec arrête donc le durcissement (dans un `if !`, bash l'ignorerait).
set +e
(
  set -e
  kc_login "$kc"
  sync_realm_hardening "$kc"
  sync_shell_client "$kc" "$(env_value GEOSTUDIO_PUBLIC_HOST)"
  ensure_admin_mfa_flow "$kc"
  ensure_identity_sync_client "$kc"
  ensure_admin_role "$kc"
)
realm_rc=$?
set -e
if [ "$realm_rc" -ne 0 ]; then
  echo "✗ Durcissement du realm Keycloak en échec (idempotent : relancer scripts/upgrade.sh ${TARGET}, ou scripts/install.sh)." >&2
  echo "$reprise" >&2
  exit 1
fi
echo "✓ Realm Keycloak durci (TLS, mots de passe, OTP admin, client de synchro)."
rm -f docker-compose.{digests,pitr-digests}.yml.{prev,cur} "$MARKER"
echo "✓ Montée ${CURRENT} → ${TARGET} vérifiée (cœur joignable, migrations à la tête)."
