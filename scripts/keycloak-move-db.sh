#!/usr/bin/env bash
# SEC-02/OPS-15 : déplace les données Keycloak d'une instance v0.2 (tables dans la base `gis`)
# vers la base dédiée `keycloak`, en conservant les identifiants d'utilisateurs (= `sub` OIDC).
# Export/import officiels de Keycloak (kc.sh), jamais une copie de tables.
# Usage : scripts/keycloak-move-db.sh [--yes]   (COMPOSE surchargeable, comme install.sh)
set -euo pipefail
cd "$(dirname "$0")/.."
COMPOSE="${COMPOSE:-docker compose}"
VOLUME="geostudio-keycloak-move"
KC="/opt/keycloak/bin/kc.sh"
DIR="/opt/keycloak/data/move"
# export/import tournent en profil `nonserver`, où Keycloak impose `validate` : un schéma écrit par
# une version antérieure (v0.2 = 26.8.2) est refusé. `update` le migre en place, comme le ferait un
# démarrage normal ; retour arrière = restauration de la sauvegarde d'avant montée.
MIGRATE="--spi-connections-jpa--quarkus--migration-strategy=update"
if [ "${1:-}" != "--yes" ]; then
  read -r -p "Arrêter Keycloak et déplacer ses données vers la base 'keycloak' ? [o/N] " answer
  [ "$answer" = "o" ] || exit 1
fi
# Lu ligne exacte, jamais `source .env` (même précaution qu'install.sh).
PG_PASSWORD="$(grep '^PG_PASSWORD=' .env | cut -d= -f2-)"
[ -n "$PG_PASSWORD" ] || { echo "[keycloak-move] PG_PASSWORD absent de .env" >&2; exit 1; }

count_users() { # count_users <base> -> nombre d'utilisateurs du realm geostudio
  $COMPOSE exec -T postgis psql -U gis -d "$1" -Atc \
    "SELECT count(*) FROM user_entity WHERE service_account_client_link IS NULL AND realm_id = (SELECT id FROM realm WHERE name = 'geostudio')"
}

# Le volume d'export (condensats de mots de passe, secrets, clés du realm) ne survit à aucune sortie.
# REV-458 : `run -u 0` monte aussi `keycloak-data` (volume du service) : tout ce que root y a créé
# (dont le point de montage de $DIR) rendrait ce volume illisible pour keycloak (uid 1000) au
# redémarrage. Rendu à 1000:0 sur toute sortie ; `-writable` écarte les montages en lecture seule.
fix_owner() {
  $COMPOSE run --rm --no-deps -u 0 --entrypoint find keycloak /opt/keycloak/data \
    -user 0 -writable -exec chown 1000:0 {} + >/dev/null 2>&1 \
    || echo "[keycloak-move] AVERTISSEMENT : chown 1000:0 de keycloak-data impossible, à faire à la main." >&2
}
trap 'fix_owner; docker volume rm -f "$VOLUME" >/dev/null 2>&1 || true' EXIT

$COMPOSE stop keycloak >/dev/null 2>&1 || true
$COMPOSE up -d postgis
$COMPOSE run --rm db-init
before="$(count_users gis)"
echo "[keycloak-move] ${before} utilisateur(s) dans l'ancienne base."

# 1. Export depuis l'ancienne base `gis` (mot de passe passé par l'environnement, jamais en argument).
KC_DB_PASSWORD="$PG_PASSWORD" $COMPOSE run --rm --no-deps -u 0 --entrypoint "$KC" \
  -e KC_DB_URL=jdbc:postgresql://postgis:5432/gis -e KC_DB_USERNAME=gis -e KC_DB_PASSWORD \
  -v "$VOLUME:$DIR" keycloak export --dir "$DIR" --realm geostudio --users realm_file "$MIGRATE"

# 2. Import dans la base dédiée (variables KC_DB_* du service = base `keycloak`).
# `--override false` ignore un realm déjà présent : si la base `keycloak` porte le realm mais 0
# utilisateur (réimport à neuf du realm livré) alors que l'ancienne en avait, il faut écraser.
override=false
if [ "$($COMPOSE exec -T postgis psql -U gis -d keycloak -Atc \
  "SELECT to_regclass('public.realm') IS NOT NULL")" = "t" ] \
  && [ "$($COMPOSE exec -T postgis psql -U gis -d keycloak -Atc \
    "SELECT count(*) FROM realm WHERE name = 'geostudio'")" -ge 1 ] \
  && [ "$(count_users keycloak)" = "0" ] && [ "$before" -gt 0 ]; then
  override=true
  echo "[keycloak-move] realm présent sans utilisateur dans 'keycloak' : import avec --override true."
fi
$COMPOSE run --rm --no-deps -u 0 --entrypoint "$KC" -v "$VOLUME:$DIR" keycloak \
  import --dir "$DIR" --override "$override" "$MIGRATE"

after="$(count_users keycloak)"
if [ "$before" != "$after" ]; then
  echo "[keycloak-move] ÉCHEC : ${after} utilisateur(s) importé(s) sur ${before}. Rien n'est supprimé." >&2
  exit 1
fi
echo "[keycloak-move] ${after} utilisateur(s) migré(s). Tables héritées laissées dans 'gis' (jamais grantées)."
echo "[keycloak-move] Pour les supprimer après vérification d'une connexion :"
echo "  $COMPOSE run --rm db-init python -m scripts.db_roles list-foreign --sql"
