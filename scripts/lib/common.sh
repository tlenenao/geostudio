#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Fonctions partagées par scripts/install.sh et scripts/upgrade.sh. Sourcé (jamais exécuté),
# toujours depuis la racine du dépôt : .env est relatif.

set_env_var() {
  # $1 = nom, $2 = valeur — jamais d'écrasement d'une AUTRE variable que
  # celle ciblée (même précaution que bootstrap-env.sh : sed -i.bak, ligne
  # exacte "^NAME=", suffixe .bak supprimé immédiatement après).
  # Upsert : un `.env` d'un déploiement antérieur à l'ajout d'une variable
  # (ex. OTEL_EXPORTER_OTLP_ENDPOINT, SP-19) n'a pas encore la ligne —
  # `ensure_env_file` conserve ce `.env` tel quel (idempotent), donc un
  # `sed` pur remplacement resterait un no-op silencieux dans ce cas
  # (trouvé en revue finale, contre-exemple réel sur ce poste).
  if grep -q "^${1}=" .env; then
    # awk + ENVIRON, jamais sed : la valeur (secret S3, TS_AUTHKEY…) peut
    # contenir `&`, `\`, `|` ou `/`, que sed interprète dans le remplacement
    # (P08.02). `cat >` préserve le mode/propriétaire de .env.
    # La copie porte tous les secrets : mktemp la crée en 600, quel que soit l'umask (#391).
    local tmp
    tmp="$(mktemp .env.XXXXXX)"
    NAME="$1" VALUE="$2" awk 'BEGIN { n = ENVIRON["NAME"] "="; v = ENVIRON["VALUE"] }
      index($0, n) == 1 { print n v; next } { print }' .env >"$tmp"
    cat "$tmp" >.env
    rm -f "$tmp"
  else
    printf '%s=%s\n' "${1}" "${2}" >>.env
  fi
}

# Dernière valeur de NAME dans .env (vide si absente) — .env reste une donnée, jamais sourcé.
env_value() {
  grep "^${1}=" .env 2>/dev/null | tail -n 1 | cut -d= -f2- || true
}

# Complète dans .env les clés ABSENTES du préréglage $1 (deploy/sizing/presets.env) ; une valeur déjà
# posée, même à la main, n'est jamais touchée. Une instance existante reçoit ainsi les clés ajoutées
# aux préréglages après son installation (ex. ETL_WORKER_MEM_LIMIT en standard). Affiche le nombre.
fill_missing_preset_keys() {
  local file=deploy/sizing/presets.env line n=0
  [ -f "$file" ] || return 0
  while IFS= read -r line; do
    case "$line" in "${1}."*=*) ;; *) continue ;; esac
    line="${line#"${1}".}"
    case "${line%%=*}" in *_MIB) continue ;; esac
    grep -q "^${line%%=*}=" .env && continue
    set_env_var "${line%%=*}" "${line#*=}"
    n=$((n + 1))
  done <"$file"
  if [ "$n" -gt 0 ]; then echo "✓ Dimensionnement : ${n} clé(s) du préréglage ${1} complétée(s) dans .env."; fi
}

# M01 : bundle cosign du compose épinglé (release.yml signe chaque asset), vérifié AVANT adoption :
# un fichier remplacé (digests d'une autre version, rétrogradation) est refusé. Fermé par défaut : un
# bundle absent (404) n'est toléré que pour les releases <= LAST_UNSIGNED_RELEASE (antérieures à M01)
# ou sur opt-out explicite GEOSTUDIO_ALLOW_UNSIGNED_DIGESTS=1 ; une erreur réseau/5xx arrête toujours.
# Même opt-out global que verify_signatures. $1 = URL du compose, $2 = version visée.
LAST_UNSIGNED_RELEASE=v0.6.0
verify_digests_bundle() {
  local bundle=docker-compose.digests.yml.sigstore.json rc=0 code
  if [ "${GEOSTUDIO_VERIFY_SIGNATURES:-${INSTALL_VERIFY_SIGNATURES:-$(env_value GEOSTUDIO_VERIFY_SIGNATURES)}}" = "0" ]; then
    return 0
  fi
  code="$(curl -sSL -o "$bundle" -w '%{http_code}' "$1.sigstore.json")" || code="${code:-000}"
  if [ "$code" = 404 ]; then
    rm -f "$bundle"
    if [ "${GEOSTUDIO_ALLOW_UNSIGNED_DIGESTS:-0}" = "1" ] ||
      [ "$(printf '%s\n' "$2" "$LAST_UNSIGNED_RELEASE" | sort -V | tail -n 1)" = "$LAST_UNSIGNED_RELEASE" ]; then
      echo "⚠ docker-compose.digests.yml non signé (release antérieure à la signature des assets)." >&2
      return 0
    fi
    echo "✗ docker-compose.digests.yml de ${2} sans bundle de signature (attendu après ${LAST_UNSIGNED_RELEASE}) : arrêt." >&2
    echo "  Fichier possiblement remplacé (rétrogradation) ; GEOSTUDIO_ALLOW_UNSIGNED_DIGESTS=1 pour passer outre." >&2
    return 1
  fi
  if [ "$code" != 200 ]; then
    rm -f "$bundle"
    echo "✗ Bundle de signature de docker-compose.digests.yml injoignable (HTTP ${code}) : arrêt, relancez plus tard." >&2
    return 1
  fi
  cosign verify-blob --bundle "$bundle" \
    --certificate-identity-regexp '^https://github\.com/tlenenao/geostudio/\.github/workflows/release\.yml@refs/tags/v.+$' \
    --certificate-oidc-issuer https://token.actions.githubusercontent.com \
    docker-compose.digests.yml.new >/dev/null 2>&1 || rc=$?
  rm -f "$bundle"
  [ "$rc" = 0 ] || echo "✗ Signature de docker-compose.digests.yml invalide ou cosign introuvable (https://docs.sigstore.dev/cosign/system_config/installation/) : arrêt." >&2
  return "$rc"
}

# OPS-05 : compose épinglé par digest joint à la Release GitHub de VERSION (release.yml).
# 0 = épinglé ; 2 = absent mais GEOSTUDIO_ALLOW_UNPINNED=1 (images tirées par tag) ; 1 = échec.
fetch_digests() {
  local url="https://github.com/tlenenao/geostudio/releases/download/${1}/docker-compose.digests.yml"
  command -v curl >/dev/null || { echo "✗ curl introuvable : installez-le (apt install curl) puis relancez." >&2; return 1; }
  if curl -fsSL -o docker-compose.digests.yml.new "$url"; then
    verify_digests_bundle "$url" "$1" || {
      rm -f docker-compose.digests.yml.new docker-compose.digests.yml docker-compose.pitr-digests.yml
      return 1
    }
    mv -f docker-compose.digests.yml.new docker-compose.digests.yml
    echo "✓ Images épinglées par digest (docker-compose.digests.yml de ${1})."
    return 0
  fi
  rm -f docker-compose.digests.yml.new docker-compose.digests.yml docker-compose.pitr-digests.yml
  if [ "${GEOSTUDIO_ALLOW_UNPINNED:-0}" = "1" ]; then
    echo "⚠ Compose épinglé introuvable pour ${1} : images tirées par tag (GEOSTUDIO_ALLOW_UNPINNED=1)." >&2
    return 2
  fi
  echo "✗ docker-compose.digests.yml introuvable pour ${1} (${url})." >&2
  echo "  Vérifiez GEOSTUDIO_VERSION, ou GEOSTUDIO_ALLOW_UNPINNED=1 pour une version sans Release GitHub." >&2
  return 1
}

# pg-wal-ship (surcouche PITR) tourne sur l'image backup : épinglé au même digest, dans un fichier
# chargé seulement avec la surcouche (dans docker-compose.digests.yml, le service existerait sans
# elle : conteneur fantôme). $1 = version.
pin_pitr_overlay() {
  local img
  img="$(awk '/^  backup:$/ { f = 1; next } f && $1 == "image:" { print $2; exit }' docker-compose.digests.yml)"
  [ -n "$img" ] || { echo "✗ image backup absente de docker-compose.digests.yml" >&2; return 1; }
  printf '# geostudio-version: %s\nservices:\n  pg-wal-ship:\n    image: %s\n' "$1" "$img" >docker-compose.pitr-digests.yml
}

# AUD-113 : signature cosign keyless de chaque image, par digest si le compose épinglé existe.
# Opt-out explicite (GEOSTUDIO_VERIFY_SIGNATURES=0) persisté dans .env : une relance le garde.
verify_signatures() {
  local want="${GEOSTUDIO_VERIFY_SIGNATURES:-${INSTALL_VERIFY_SIGNATURES:-}}"
  [ -z "$want" ] || set_env_var GEOSTUDIO_VERIFY_SIGNATURES "$want"
  if [ "${want:-$(env_value GEOSTUDIO_VERIFY_SIGNATURES)}" = "0" ]; then
    echo "⚠ Vérification des signatures cosign désactivée (GEOSTUDIO_VERIFY_SIGNATURES=0 dans .env)." >&2
    return 0
  fi
  bash scripts/verify-images.sh "$1" || {
    echo "✗ Signatures d'images invalides ou cosign absent (https://docs.sigstore.dev/cosign/system_config/installation/) : arrêt." >&2
    return 1
  }
}

# Le cœur répond (base comprise : /health la vérifie). Ni curl ni wget dans l'image core :
# l'interpréteur Python du conteneur fait la requête (même écueil que launch_stack d'install.sh).
wait_core() {

  for _ in $(seq 1 "${GEOSTUDIO_WAIT_TRIES:-60}"); do
    if docker compose exec -T core python -c \
        "import urllib.request; urllib.request.urlopen('http://localhost:8200/health', timeout=5)" \
        >/dev/null 2>&1; then
      return 0
    fi
    sleep 5
  done
  return 1
}

# Instance d'avant v0.4 (aucune ligne COMPOSE_PROFILES dans .env) : l'installeur passait les profils
# en --profile sans les persister, et titiler tournait sans profil (raster depuis OPS-09). Déduits des
# capacités de .env (posées par l'installeur pour chaque profil) et des conteneurs du projet, tous
# profils actifs pour les voir ; sortie : liste triée, séparée par des virgules.
legacy_compose_profiles() {
  local svc p
  {
    [ "$(env_value CORE_EXPORT_ENABLED)" = true ] && echo export
    [ "$(env_value CORE_APPEXPORT_ENABLED)" = true ] && echo appexport
    [ "$(env_value CORE_RASTER_ENABLED)" = true ] && echo raster
    [ "$(env_value CORE_TERRAIN3D_ENABLED)" = true ] && echo raster
    [ "$(env_value CORE_ROUTING_URL)" = "http://valhalla:8002" ] && echo routing
    [ -n "$(env_value OTEL_EXPORTER_OTLP_ENDPOINT)" ] && echo observability
    { COMPOSE_PROFILES='*' docker compose ps -a --services 2>/dev/null || true; } | while read -r svc; do
      p=""
      case "$svc" in
        titiler) p=raster ;;
        export-worker) p="export" ;;
        appexport-runtime-builder) p=appexport ;;
        valhalla) p=routing ;;
        clamav) p=antivirus ;;
        otel-lgtm) p=observability ;;
        postgres-exporter) p=observability ;;
      esac
      [ -z "$p" ] || echo "$p"
    done
  } | sort -u | paste -sd, -
}

# SEC-02 : mots de passe des rôles Postgres séparés (alphanumériques, insérés dans des URL).
# REV-438 : comptes MinIO par service, resynchronisés par minio-init à chaque démarrage.
ROLE_PASSWORD_VARS="PG_APP_PASSWORD PG_MIGRATOR_PASSWORD PG_CDC_PASSWORD PG_MONITOR_PASSWORD KC_DB_PASSWORD \
MINIO_APP_PASSWORD MINIO_EXPORT_PASSWORD MINIO_CDC_PASSWORD MINIO_TITILER_PASSWORD"

random_secret() { openssl rand -base64 48 | tr -dc 'A-Za-z0-9' | head -c 40; }

# `VAR=valeur` pour chacun des mots de passe de rôle : .env de drills (drill.sh, ha-failover.sh).
role_password_lines() {
  local var
  for var in $ROLE_PASSWORD_VARS; do printf '%s=%s\n' "$var" "$(random_secret)"; done
}

# Le JWKS du cœur vient-il du Keycloak de la stack ? (vide = défaut du compose = oui)
uses_bundled_keycloak() {
  case "$(env_value CORE_OIDC_JWKS_URL)" in "" | http://keycloak:8080/*) return 0 ;; *) return 1 ;; esac
}

# Génère les secrets absents de .env, sans toucher à une valeur déjà posée (install.sh ET
# upgrade.sh : une instance antérieure à la v0.4 n'a pas les mots de passe des rôles, et db-init
# sort en erreur sans eux). Secrets HMAC des jetons : un .env antérieur à bootstrap-env.sh les a
# vides (P08.06). Les mots de passe de rôle recopiés de .env.example (`ChangezMoi…`) sont
# regénérés : db-init resynchronise le rôle à chaque démarrage, aucune donnée n'en dépend.
ensure_generated_secrets() {
  local var value
  for var in CORE_EXPORT_TOKEN_SECRET CORE_SHARE_LINK_TOKEN_SECRET CORE_ADMIN_TOOLS_TOKEN_SECRET CORE_IDENTITY_SYNC_CLIENT_SECRET KC_AUTOMATION_CLIENT_SECRET \
    GRAFANA_ADMIN_PASSWORD $ROLE_PASSWORD_VARS; do
    value="$(env_value "$var")"
    # REV-462 : IdP externe = pas de client de synchro à créer ; vide reste vide (synchro coupée).
    [ "$var" = CORE_IDENTITY_SYNC_CLIENT_SECRET ] && ! uses_bundled_keycloak && continue
    case "$ROLE_PASSWORD_VARS" in *"$var"*) case "${value,,}" in *changezmoi*) value="" ;; esac ;; esac
    if [ -z "$value" ]; then
      set_env_var "$var" "$(random_secret)"
    fi
  done
  chmod 600 .env # REV-438 : .env porte tous les secrets de la stack
}

# ---- Realm Keycloak (SEC-05/SEC-08) : partagé par install.sh et upgrade.sh -------------------------
# kcadm doit être authentifié (kc_login). --import-realm n'écrase jamais un realm existant : une
# instance déjà installée reçoit le durcissement par ces fonctions, idempotentes.
: "${COMPOSE:=docker compose}"

KC_AUTOMATION_CLIENT="geostudio-automation"

kc_auth() { # kc_auth <kcadm> <variable lue par kcadm> <valeur> <options de config credentials…>
  local kc="$1" var="$2" value="$3"
  shift 3
  # Valeur sur stdin, jamais en argument de `docker compose exec` (P08.04). Keycloak 26 : kcadm ne
  # lit plus stdin sans console (vérifié contre 26.8.2 en V7) ; un `sh` du conteneur lit la ligne et
  # l'exporte sous le nom que kcadm consulte (KC_CLI_PASSWORD, KC_CLI_CLIENT_SECRET).
  # shellcheck disable=SC2016 # variables développées dans le conteneur
  printf '%s\n' "$value" | $COMPOSE exec -T keycloak sh -c 'IFS= read -r v; export "$1=$v"; shift; exec "$@"' \
    sh "$var" "$kc" config credentials --server http://localhost:8080/auth --realm master "$@" >/dev/null 2>&1
}

kc_login() { # kc_login <kcadm> : attend Keycloak et authentifie kcadm (30 essais de 2 s)
  # S02/REV-414 : les scripts passent par le client de service `geostudio-automation` (rôle admin du
  # realm master) ; le compte humain `admin` reçoit l'OTP (ensure_master_admin_otp) et ne sert
  # plus qu'au premier passage, qui crée le client. Appelée sous `if !` (install.sh) : `set -e`
  # n'y joue pas, chaque étape est chaînée.
  local kc="$1" secret password _
  # .env reste une donnée, jamais sourcé : on lit la ligne exacte.
  secret="$(env_value KC_AUTOMATION_CLIENT_SECRET)"
  password="$(env_value KC_PASSWORD)" # absent : le login échoue
  [ -n "$secret" ] || { echo "✗ KC_AUTOMATION_CLIENT_SECRET vide dans .env." >&2; return 1; }
  for _ in $(seq 1 30); do
    if kc_auth "$kc" KC_CLI_CLIENT_SECRET "$secret" --client "$KC_AUTOMATION_CLIENT"; then
      return 0
    fi
    if kc_auth "$kc" KC_CLI_PASSWORD "$password" --user admin --client admin-cli; then
      ensure_automation_client "$kc" "$secret" \
        && kc_auth "$kc" KC_CLI_CLIENT_SECRET "$secret" --client "$KC_AUTOMATION_CLIENT"
      return
    fi
    sleep 2
  done
  return 1
}

ensure_automation_client() { # S02 : client de service des scripts d'exploitation (realm master).
  local kc="$1" secret="$2" id scope
  id="$($COMPOSE exec -T keycloak "$kc" get clients -r master -q "clientId=${KC_AUTOMATION_CLIENT}" \
    --fields id | jq -r '.[0].id // empty')" || return 1
  if [ -z "$id" ]; then
    # Secret dans le corps (stdin), jamais en argument (P08.04).
    printf '{"clientId":"%s","enabled":true,"publicClient":false,"serviceAccountsEnabled":true,"standardFlowEnabled":false,"directAccessGrantsEnabled":false,"secret":"%s"}' \
      "$KC_AUTOMATION_CLIENT" "$secret" \
      | $COMPOSE exec -T keycloak "$kc" create clients -r master -f - >/dev/null || return 1
    id="$($COMPOSE exec -T keycloak "$kc" get clients -r master -q "clientId=${KC_AUTOMATION_CLIENT}" \
      --fields id | jq -r '.[0].id // empty')" || return 1
  else
    printf '{"secret":"%s"}' "$secret" \
      | $COMPOSE exec -T keycloak "$kc" update "clients/${id}" -r master -f - >/dev/null || return 1
  fi
  # add-roles est idempotent (code 0 si déjà attribué, vérifié sur 26.8.2).
  $COMPOSE exec -T keycloak "$kc" add-roles -r master --uusername "service-account-${KC_AUTOMATION_CLIENT}" \
    --rolename admin >/dev/null || return 1
  # Sans la portée kc-admin-api, le jeton client_credentials reçoit 401 (26.8.2, cf. plus bas).
  scope="$($COMPOSE exec -T keycloak "$kc" get client-scopes -r master --fields id,name \
    | jq -r '.[] | select(.name == "kc-admin-api") | .id')" || return 1
  [ -n "$id" ] && [ -n "$scope" ] || { echo "✗ Client ${KC_AUTOMATION_CLIENT} ou portée kc-admin-api introuvable (realm master)." >&2; return 1; }
  $COMPOSE exec -T keycloak "$kc" update "clients/${id}/default-client-scopes/${scope}" -r master >/dev/null
}

ensure_master_admin_otp() { # S02/REV-414 : OTP imposé au compte humain `admin` du realm master.
  local kc="$1" id has_otp
  id="$($COMPOSE exec -T keycloak "$kc" get users -r master -q username=admin -q exact=true --fields id \
    | jq -r '.[0].id // empty')"
  [ -n "$id" ] || return 0 # compte renommé ou supprimé par l'exploitant : rien à imposer
  has_otp="$($COMPOSE exec -T keycloak "$kc" get "users/${id}/credentials" -r master \
    | jq -r '[.[].type] | index("otp") != null')"
  [ "$has_otp" = "true" ] && return 0
  # Action requise ajoutée aux existantes : à la prochaine connexion à la console, l'OTP est à
  # configurer ; d'ici là le grant mot de passe répond « Account is not fully set up » (26.8.2).
  $COMPOSE exec -T keycloak "$kc" get "users/${id}" -r master \
    | jq -c '{requiredActions: ((.requiredActions // []) + ["CONFIGURE_TOTP"] | unique)}' \
    | $COMPOSE exec -T keycloak "$kc" update "users/${id}" -r master -f - >/dev/null
}

ensure_signing_key_4096() { # S02/REV-425 : clé de signature RSA 4096 (ASVS V11.2.3).
  # Une instance existante garde sa clé 2048 (vérification des jetons en cours) ; la nouvelle,
  # prioritaire, signe tout jeton émis ensuite. Le cœur recharge le JWKS sur un `kid` inconnu.
  local kc="$1" id
  id="$($COMPOSE exec -T keycloak "$kc" get components -r geostudio -q name=rsa-4096-generated --fields id \
    | jq -r '.[0].id // empty')"
  [ -n "$id" ] && return 0
  $COMPOSE exec -T keycloak "$kc" create components -r geostudio -s name=rsa-4096-generated \
    -s providerId=rsa-generated -s providerType=org.keycloak.keys.KeyProvider \
    -s 'config.priority=["200"]' -s 'config.keySize=["4096"]' >/dev/null
}

# REV-418 / ASVS V6.2 : longueur sans règle de composition, 128 caractères acceptés, mots de passe
# courants et divulgués refusés (deploy/keycloak/password-blacklists/, monté dans le conteneur).
REALM_PASSWORD_POLICY="length(15) and maxLength(128) and notUsername(undefined) and notEmail(undefined) and passwordHistory(3) and passwordBlacklist(geostudio-passwords.txt)"

sync_realm_hardening() { # SEC-08 : --import-realm n'écrase jamais un realm existant.
  local kc="$1"
  # REV-421 : refresh tournés à usage unique (rejeu détecté, V10.4.5), sessions hors ligne bornées
  # à 60 jours (V7.3.2, V10.4.8). REV-430 : événements de connexion et d'administration
  # conservés 90 jours (docs/securite/journalisation.md).
  $COMPOSE exec -T keycloak "$kc" update realms/geostudio -s sslRequired=external \
    -s "passwordPolicy=${REALM_PASSWORD_POLICY}" \
    -s revokeRefreshToken=true -s refreshTokenMaxReuse=0 -s otpPolicyLookAheadWindow=0 \
    -s offlineSessionMaxLifespanEnabled=true -s offlineSessionMaxLifespan=5184000 \
    -s eventsEnabled=true -s eventsExpiration=7776000 -s adminEventsEnabled=true >/dev/null
  # REV-421 (V6.3.4, V10.4.4) : client intégré admin-cli du realm applicatif sans ROPC (aucun
  # script ne s'en sert : l'administration passe par le realm master).
  local admin_cli
  admin_cli="$($COMPOSE exec -T keycloak "$kc" get clients -r geostudio -q clientId=admin-cli --fields id \
    | jq -r '.[0].id // empty')"
  [ -z "$admin_cli" ] || $COMPOSE exec -T keycloak "$kc" update "clients/${admin_cli}" -r geostudio \
    -s directAccessGrantsEnabled=false >/dev/null || return 1
  ensure_signing_key_4096 "$kc"
  ensure_master_admin_otp "$kc"
  local out
  # Seul le doublon est toléré (relance) : tout autre échec remonte.
  out="$($COMPOSE exec -T keycloak "$kc" create roles -r geostudio -s name=geostudio-admin \
    -s "description=Administrateur GeoStudio : second facteur (OTP) obligatoire" 2>&1)" || {
    case "$out" in
      *"already exists"*) ;; # texte réel de Keycloak 26.8.2 : « Role with name … already exists [Conflict] »
      *) echo "$out" >&2; return 1 ;;
    esac
  }
  sync_mcp_dcr_policy "$kc" "$(env_value KEYCLOAK_MCP_DCR_TRUSTED_HOSTS)"
}

DCR_POLICY_TYPE=org.keycloak.services.clientregistration.policy.ClientRegistrationPolicy

sync_mcp_dcr_policy() { # sync_mcp_dcr_policy <kc> <hôtes séparés par des virgules> (REV-415)
  # Enregistrement dynamique anonyme (DCR) fermé par défaut : sans hôte, Keycloak refuse toute
  # demande (« Host not trusted »). Avec des hôtes (opt-in de l'opérateur, ex. claude.ai), seules
  # les redirect_uris vers ces hôtes passent, mais un client sans redirect_uri (client_credentials)
  # passe aussi et obtient un jeton /mcp de compte de service (vérifié sur 26.8.2) : risque accepté
  # par l'opt-in, documenté dans deploy/keycloak/README.md.
  local kc="$1" hosts="$2" host id must_match=true list="" sep="" items=()
  if [ -n "$hosts" ]; then
    must_match=false # les clients MCP (claude.ai…) s'enregistrent depuis des IP arbitraires
    IFS=',' read -ra items <<<"$hosts" # tableau, jamais de globbing sur `*.domaine`
    for host in "${items[@]}"; do
      [[ "$host" =~ ^(\*\.)?[A-Za-z0-9.-]+$ ]] || {
        echo "✗ KEYCLOAK_MCP_DCR_TRUSTED_HOSTS : hôte invalide « ${host} »." >&2
        return 1
      }
      list="${list}${sep}\"${host}\""
      sep=","
    done
  fi
  # `trusted-hosts=[]` vide bien la liste (vérifié sur 26.8.2, mise à jour comme création).
  local settings=(-s "config.\"host-sending-registration-request-must-match\"=[\"${must_match}\"]"
    -s 'config."client-uris-must-match"=["true"]' -s "config.\"trusted-hosts\"=[${list}]")
  # --import-realm n'écrase jamais un realm existant : politique réalignée à chaque install/montée,
  # recréée si un opérateur l'a supprimée (sans elle, le DCR anonyme n'a plus de filtre d'hôte).
  id="$($COMPOSE exec -T keycloak "$kc" get components -r geostudio -q "type=${DCR_POLICY_TYPE}" \
    -q "name=Trusted Hosts" | jq -r '.[0].id // empty')"
  if [ -n "$id" ]; then
    $COMPOSE exec -T keycloak "$kc" update "components/${id}" -r geostudio "${settings[@]}" >/dev/null
  else
    $COMPOSE exec -T keycloak "$kc" create components -r geostudio -s "name=Trusted Hosts" \
      -s providerId=trusted-hosts -s "providerType=${DCR_POLICY_TYPE}" -s subType=anonymous \
      "${settings[@]}" >/dev/null
  fi
}

SHELL_SCOPES_OUT_FILTER='.[] | select(.name | IN("address", "phone", "offline_access", "microprofile-jwt")) | .id'

sync_shell_client() { # sync_shell_client <kc> <hôte public> : client du shell durci (REV-421).
  # --import-realm n'écrase jamais un realm existant : réappliqué à chaque install/montée.
  local kc="$1" host="$2" id scope
  # SHELL_CLIENT_ID (global) : réutilisé par install.sh pour rattacher mcp:write.
  id="$($COMPOSE exec -T keycloak "$kc" get clients -r geostudio -q clientId=geostudio-shell --fields id 2>/dev/null \
    | jq -r '.[0].id // empty')"
  if [ -z "$id" ]; then
    echo "✗ Client Keycloak 'geostudio-shell' introuvable dans le realm geostudio — impossible de synchroniser les URLs de redirection." >&2
    return 1
  fi
  SHELL_CLIENT_ID="$id"
  if [ -z "$host" ]; then
    # Montée d'une instance sans hôte connu : jokers de redirection laissés en place, signalés.
    echo "⚠ GEOSTUDIO_PUBLIC_HOST absent de .env : redirections de geostudio-shell non resserrées (relancer scripts/install.sh)." >&2
    $COMPOSE exec -T keycloak "$kc" update "clients/${id}" -r geostudio \
      -s directAccessGrantsEnabled=false -s fullScopeAllowed=false >/dev/null || return 1
  else
    # V10.4.1 : URI exactes, sans joker ; le shell ne revient que sur la racine (VITE_OIDC_REDIRECT_URI).
    $COMPOSE exec -T keycloak "$kc" update "clients/${id}" -r geostudio \
      -s "redirectUris=[\"https://${host}/\"]" -s 'webOrigins=["+"]' \
      -s directAccessGrantsEnabled=false -s fullScopeAllowed=false >/dev/null || return 1
    # post.logout.redirect.uris (nom à points) : seul un corps JSON via `-f -` fonctionne, kcadm
    # fusionne côté serveur sans toucher au reste (vérifié sur 24.0.5 puis 26.8.2).
    echo "{\"attributes\":{\"post.logout.redirect.uris\":\"https://${host}/\"}}" \
      | $COMPOSE exec -T keycloak "$kc" update "clients/${id}" -r geostudio -f - >/dev/null || return 1
  fi
  # REV-423 : Keycloak notifie le cœur (réseau interne du compose) d'une déconnexion faite hors du
  # shell ; le cœur révoque alors les jetons du sujet (POST /v1/auth/backchannel-logout).
  echo '{"attributes":{"backchannel.logout.url":"http://core:8200/v1/auth/backchannel-logout"}}' \
    | $COMPOSE exec -T keycloak "$kc" update "clients/${id}" -r geostudio -f - >/dev/null || return 1
  # V10.4.11 : portées optionnelles que le shell ne demande jamais.
  for scope in $($COMPOSE exec -T keycloak "$kc" get "clients/${id}/optional-client-scopes" -r geostudio \
    | jq -r "$SHELL_SCOPES_OUT_FILTER"); do
    $COMPOSE exec -T keycloak "$kc" delete "clients/${id}/optional-client-scopes/${scope}" -r geostudio >/dev/null || return 1
  done
}

ensure_admin_role() { # SEC-08 : rôle geostudio-admin (OTP) aux sujets de CORE_ADMIN_SUBS, comme install.sh.
  local kc="$1" subs sub
  subs="$(grep '^CORE_ADMIN_SUBS=' .env | cut -d= -f2- || true)"
  for sub in ${subs//,/ }; do
    # Un sujet périmé (compte supprimé de Keycloak) ne bloque pas la montée : signalé seulement.
    $COMPOSE exec -T keycloak "$kc" add-roles -r geostudio --uid "$sub" --rolename geostudio-admin >/dev/null \
      || echo "⚠ Rôle geostudio-admin non attribué à ${sub} (compte introuvable dans Keycloak ?)." >&2
  done
}

kc_flow_path() { printf '%s' "$1" | sed 's/ /%20/g'; }

kc_execution_id() { # kc_execution_id <kc> <flux> <nom affiché> -> id d'exécution
  $COMPOSE exec -T keycloak "$1" get "authentication/flows/$(kc_flow_path "$2")/executions" \
    -r geostudio | jq -r --arg n "$3" '.[] | select(.displayName == $n) | .id'
}

# État final attendu du durcissement OTP (re-revue T10-12 I1) : une relance après un passage
# interrompu ne doit jamais annoncer « durci » sur un sous-flux incomplet (Keycloak traite un
# sous-flux CONDITIONAL sans condition configurée comme désactivé).
KC_ADMIN_SUBFLOW_OK='any(.[]; .displayName == "geostudio admin OTP" and .requirement == "CONDITIONAL")'
KC_ROLE_CONDITION_OK='any(.[]; .displayName == "Condition - user role" and .requirement == "REQUIRED" and (.authenticationConfig // "") != "")'
KC_OTP_FORM_OK='any(.[]; .displayName == "OTP Form" and .requirement == "REQUIRED")'

kc_flow_has() { # kc_flow_has <kc> <flux> <filtre jq> -> 0 si le filtre est vrai sur ses exécutions
  local ok
  ok="$($COMPOSE exec -T keycloak "$1" get "authentication/flows/$(kc_flow_path "$2")/executions" \
    -r geostudio | jq -r "$3")"
  [ "$ok" = "true" ]
}

ensure_admin_mfa_flow() { # SEC-08 : OTP obligatoire pour geostudio-admin (mêmes noms que le realm livré).
  # Noms des sous-flux produits par la copie de `browser` (vérifiés sur Keycloak 26.8.2 : la copie
  # porte aussi un sous-flux « geostudio browser Organization », d'où des noms fixes et non un
  # filtre sur le niveau).
  local forms="geostudio browser forms" user_otp="geostudio browser Browser - Conditional OTP"
  local kc="$1" has_flow has_admin admin_exec cond_exec otp_exec neg_exec id
  # `get authentication/flows` ne liste que les flux de premier niveau (vérifié) : le sous-flux
  # « geostudio admin OTP » se cherche donc dans les exécutions de « geostudio browser ».
  # Deux gardes séparées : une exécution interrompue à mi-chemin reprend au lieu d'échouer.
  has_flow="$($COMPOSE exec -T keycloak "$kc" get authentication/flows -r geostudio \
    | jq -r '[.[].alias] | index("geostudio browser") != null')"
  if [ "$has_flow" != "true" ]; then
    $COMPOSE exec -T keycloak "$kc" create authentication/flows/browser/copy -r geostudio \
      -s "newName=geostudio browser" >/dev/null
  fi
  has_admin="$($COMPOSE exec -T keycloak "$kc" get "authentication/flows/geostudio%20browser/executions" -r geostudio \
    | jq -r '[.[].displayName] | index("geostudio admin OTP") != null')"
  if [ "$has_admin" != "true" ]; then
    $COMPOSE exec -T keycloak "$kc" create "authentication/flows/$(kc_flow_path "$forms")/executions/flow" \
      -r geostudio -s "alias=geostudio admin OTP" -s type=basic-flow -s provider=basic-flow >/dev/null
    admin_exec="$(kc_execution_id "$kc" "$forms" "geostudio admin OTP")"
    echo "{\"id\":\"${admin_exec}\",\"requirement\":\"CONDITIONAL\"}" | $COMPOSE exec -T keycloak "$kc" \
      update "authentication/flows/$(kc_flow_path "$forms")/executions" -r geostudio -f - >/dev/null
    $COMPOSE exec -T keycloak "$kc" create "authentication/flows/geostudio%20admin%20OTP/executions/execution" \
      -r geostudio -s provider=conditional-user-role >/dev/null
    $COMPOSE exec -T keycloak "$kc" create "authentication/flows/geostudio%20admin%20OTP/executions/execution" \
      -r geostudio -s provider=auth-otp-form >/dev/null
    cond_exec="$(kc_execution_id "$kc" "geostudio admin OTP" "Condition - user role")"
    otp_exec="$(kc_execution_id "$kc" "geostudio admin OTP" "OTP Form")"
    echo '{"alias":"geostudio-admin-role","config":{"condUserRole":"geostudio-admin","negate":"false"}}' \
      | $COMPOSE exec -T keycloak "$kc" create "authentication/executions/${cond_exec}/config" -r geostudio -f - >/dev/null
    for id in "$cond_exec" "$otp_exec"; do
      echo "{\"id\":\"${id}\",\"requirement\":\"REQUIRED\"}" | $COMPOSE exec -T keycloak "$kc" \
        update "authentication/flows/geostudio%20admin%20OTP/executions" -r geostudio -f - >/dev/null
    done
    # Un admin qui a déjà configuré l'OTP ne doit pas le saisir deux fois : le sous-flux OTP
    # « utilisateur » est réservé aux non-admins.
    $COMPOSE exec -T keycloak "$kc" create "authentication/flows/$(kc_flow_path "$user_otp")/executions/execution" \
      -r geostudio -s provider=conditional-user-role >/dev/null
    neg_exec="$(kc_execution_id "$kc" "$user_otp" "Condition - user role")"
    echo '{"alias":"geostudio-not-admin-role","config":{"condUserRole":"geostudio-admin","negate":"true"}}' \
      | $COMPOSE exec -T keycloak "$kc" create "authentication/executions/${neg_exec}/config" -r geostudio -f - >/dev/null
    echo "{\"id\":\"${neg_exec}\",\"requirement\":\"REQUIRED\"}" | $COMPOSE exec -T keycloak "$kc" \
      update "authentication/flows/$(kc_flow_path "$user_otp")/executions" -r geostudio -f - >/dev/null
  elif ! { kc_flow_has "$kc" "geostudio browser" "$KC_ADMIN_SUBFLOW_OK" \
      && kc_flow_has "$kc" "geostudio admin OTP" "$KC_ROLE_CONDITION_OK" \
      && kc_flow_has "$kc" "geostudio admin OTP" "$KC_OTP_FORM_OK" \
      && kc_flow_has "$kc" "$user_otp" "$KC_ROLE_CONDITION_OK"; }; then
    echo "✗ Sous-flux OTP admin incomplet dans le realm geostudio (passage précédent interrompu) :" >&2
    echo "  supprimer le sous-flux « geostudio admin OTP » et la condition « Condition - user role »" >&2
    echo "  de « ${user_otp} » (console Keycloak, Authentication > geostudio browser), puis relancer." >&2
    return 1
  fi
  ensure_mfa_role_and_amr "$kc" || return 1
  $COMPOSE exec -T keycloak "$kc" update realms/geostudio -s "browserFlow=geostudio browser" >/dev/null
}

kc_execution_config() { # kc_execution_config <kc> <flux> <nom affiché> -> id de configuration ou vide
  $COMPOSE exec -T keycloak "$1" get "authentication/flows/$(kc_flow_path "$2")/executions" \
    -r geostudio | jq -r --arg n "$3" '.[] | select(.displayName == $n) | .authenticationConfig // empty'
}

ensure_mfa_role_and_amr() { # S05/REV-419 : OTP imposé par rôle, et `amr` lu par le cœur.
  # L'OTP est exigé de tout porteur de geostudio-mfa-required, direct, par groupe ou par rôle
  # composite (vérifié sur 26.8.2) ; geostudio-admin l'inclut. Le formulaire OTP porte la
  # référence `otp` que le mappeur `amr` (scope `acr`, par défaut sur tous les clients) met dans
  # le jeton : le cœur refuse un administrateur sans elle.
  local kc="$1" out flow alias negate amr refs cfg exec scope has
  out="$($COMPOSE exec -T keycloak "$kc" create roles -r geostudio -s name=geostudio-mfa-required \
    -s "description=Second facteur (OTP) obligatoire" 2>&1)" || {
    case "$out" in
      *"already exists"*) ;;
      *) echo "$out" >&2; return 1 ;;
    esac
  }
  # add-roles sur un rôle composite : idempotent (code 0 si déjà inclus, vérifié sur 26.8.2).
  $COMPOSE exec -T keycloak "$kc" add-roles -r geostudio --rname geostudio-admin \
    --rolename geostudio-mfa-required >/dev/null || return 1
  for flow in "geostudio admin OTP" "geostudio browser Browser - Conditional OTP"; do
    case "$flow" in
      "geostudio admin OTP") alias=geostudio-admin-role negate=false amr=geostudio-admin-otp-amr ;;
      *) alias=geostudio-not-admin-role negate=true amr=geostudio-user-otp-amr ;;
    esac
    cfg="$(kc_execution_config "$kc" "$flow" "Condition - user role")"
    [ -n "$cfg" ] || { echo "✗ Condition de rôle sans configuration dans « ${flow} »." >&2; return 1; }
    printf '{"id":"%s","alias":"%s","config":{"condUserRole":"geostudio-mfa-required","negate":"%s"}}' \
      "$cfg" "$alias" "$negate" \
      | $COMPOSE exec -T keycloak "$kc" update "authentication/config/${cfg}" -r geostudio -f - >/dev/null \
      || return 1
    # maxAge (s) = ssoSessionMaxLifespan du realm : absent, il vaut 0 et `amr` disparaît du jeton dès
    # la seconde qui suit la saisie (échange du code, renouvellement). Réaffirmé sur un realm existant.
    refs='"config":{"default.reference.value":"otp","default.reference.maxAge":"36000"}'
    cfg="$(kc_execution_config "$kc" "$flow" "OTP Form")"
    if [ -n "$cfg" ]; then
      printf '{"id":"%s","alias":"%s",%s}' "$cfg" "$amr" "$refs" \
        | $COMPOSE exec -T keycloak "$kc" update "authentication/config/${cfg}" -r geostudio -f - \
        >/dev/null || return 1
    else
      exec="$(kc_execution_id "$kc" "$flow" "OTP Form")"
      printf '{"alias":"%s",%s}' "$amr" "$refs" \
        | $COMPOSE exec -T keycloak "$kc" create "authentication/executions/${exec}/config" -r geostudio -f - \
        >/dev/null || return 1
    fi
  done
  scope="$($COMPOSE exec -T keycloak "$kc" get client-scopes -r geostudio --fields id,name \
    | jq -r '.[] | select(.name == "acr") | .id')"
  [ -n "$scope" ] || { echo "✗ Portée « acr » introuvable dans le realm geostudio." >&2; return 1; }
  has="$($COMPOSE exec -T keycloak "$kc" get "client-scopes/${scope}/protocol-mappers/models" -r geostudio \
    | jq -r '[.[].protocolMapper] | index("oidc-amr-mapper") != null')"
  [ "$has" = "true" ] && return 0
  $COMPOSE exec -T keycloak "$kc" create "client-scopes/${scope}/protocol-mappers/models" -r geostudio \
    -s name=amr -s protocol=openid-connect -s protocolMapper=oidc-amr-mapper \
    -s 'config."id.token.claim"=true' -s 'config."access.token.claim"=true' \
    -s 'config."introspection.token.claim"=true' >/dev/null
}

ensure_identity_sync_client() { # SEC-05 : lecture de l'état des comptes par le cœur (view-users seul).
  local kc="$1" secret client_id
  secret="$(env_value CORE_IDENTITY_SYNC_CLIENT_SECRET)"
  [ -n "$secret" ] || return 0 # REV-462 : synchro coupée (IdP externe)
  client_id="$($COMPOSE exec -T keycloak "$kc" get clients -r geostudio -q clientId=geostudio-identity-sync \
    --fields id 2>/dev/null | jq -r '.[0].id // empty')"
  if [ -z "$client_id" ]; then
    # Secret dans le corps (stdin), jamais en argument (P08.04).
    printf '{"clientId":"geostudio-identity-sync","enabled":true,"publicClient":false,"serviceAccountsEnabled":true,"standardFlowEnabled":false,"directAccessGrantsEnabled":false,"secret":"%s"}' "$secret" \
      | $COMPOSE exec -T keycloak "$kc" create clients -r geostudio -f - >/dev/null
  else
    printf '{"secret":"%s"}' "$secret" \
      | $COMPOSE exec -T keycloak "$kc" update "clients/${client_id}" -r geostudio -f - >/dev/null
  fi
  local out
  # Re-revue T10-12 m5 : seul le doublon est toléré ; un rattachement en échec laisserait le
  # worker sur des 403 silencieux.
  out="$($COMPOSE exec -T keycloak "$kc" add-roles -r geostudio --uusername service-account-geostudio-identity-sync \
    --cclientid realm-management --rolename view-users 2>&1)" || {
    case "$out" in
      *"already exists"*) ;;
      *) echo "$out" >&2; return 1 ;;
    esac
  }
  # Keycloak 26.8 exige l'audience de l'API d'administration (portée intégrée `kc-admin-api`,
  # rattachée seulement aux clients d'administration) : sans elle, le jeton client_credentials,
  # même muni de view-users, reçoit 401 sur /admin/realms (reproduit sur 26.8.2). Le PUT de
  # rattachement est idempotent (204).
  local admin_scope_id
  client_id="$($COMPOSE exec -T keycloak "$kc" get clients -r geostudio -q clientId=geostudio-identity-sync \
    --fields id 2>/dev/null | jq -r '.[0].id // empty')"
  admin_scope_id="$($COMPOSE exec -T keycloak "$kc" get client-scopes -r geostudio --fields id,name 2>/dev/null \
    | jq -r '.[] | select(.name == "kc-admin-api") | .id')"
  if [ -z "$client_id" ] || [ -z "$admin_scope_id" ]; then
    echo "✗ Client de synchro ou portée kc-admin-api introuvable dans le realm geostudio." >&2
    return 1
  fi
  $COMPOSE exec -T keycloak "$kc" update "clients/${client_id}/default-client-scopes/${admin_scope_id}" \
    -r geostudio >/dev/null
}
