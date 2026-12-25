#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
#
# Personas de rôle de l'audit (spec 2026-09-29 §5), realm Keycloak `geostudio`.
#
#   scripts/audit/seed-personas.sh              crée audit-{admin,creator,analyst,reader}
#                                               et écrit .audit-snapshot/personas.env
#   scripts/audit/seed-personas.sh --set-roles  pose role_id creator/reader en base
#
# Ordre requis : seed-personas.sh (stack en marche) -> stack-reset.sh snapshot ->
# stack-reset.sh reset --auth oidc -> première connexion de chaque persona ->
# seed-personas.sh --set-roles -> stack-reset.sh snapshot (les rôles survivent).
#
# CORE_ADMIN_SUBS / CORE_ANALYST_SUBS (lus dans personas.env) ne s'appliquent qu'à
# la CRÉATION de la ligne `users` (core/app/auth/dependency.py, bootstrap_admin /
# bootstrap_analyst) : le reset --auth oidc doit donc précéder la première
# connexion. Un nouvel utilisateur OIDC reçoit par défaut le rôle `CORE_DEFAULT_ROLE` (`reader`).
# La course du premier login (500 sur get_or_create_user, REV-413) est close depuis
# 892625a2f et gardée par core/tests/test_users_first_login_concurrency.py.
# Idempotent : un utilisateur existant est conservé, son mot de passe réaffirmé.
#
# S05/REV-419 : audit-admin a un OTP à secret connu (le cœur refuse un administrateur sans
# `amr` otp) ; voir plus bas.
set -euo pipefail
cd "$(dirname "$0")/../.."
set -a; . ./.env; set +a
SNAP="${AUDIT_SNAPSHOT_DIR:-$PWD/.audit-snapshot}"
mkdir -p "$SNAP"

# --set-roles : les lignes `users` n'existent qu'après la première connexion de
# chaque persona. admin/analyst passent par CORE_*_SUBS (logique de rôle,
# is_admin synchronisé) ; creator/reader sont posés ici par leur slug.
if [ "${1:-}" = "--set-roles" ]; then
  psql_q() {
    docker compose exec -T -e PGPASSWORD="$PG_PASSWORD" postgis \
      psql -h localhost -U gis -d gis -tA -c "$1" 2>&1 \
      | { grep -v -e 'collation version' -e '^DETAIL:' -e '^HINT:' || true; }
  }
  for pair in "audit-creator:creator" "audit-reader:reader"; do
    u="${pair%%:*}"; slug="${pair##*:}"
    n=$(psql_q "UPDATE users SET role_id=(SELECT id FROM roles WHERE slug='$slug' AND tenant_id='default') WHERE username='$u' AND tenant_id='default' RETURNING 1" | grep -c '^1$' || true)
    [ "$n" -ge 1 ] || { echo "[audit] $u introuvable en base : se connecter une première fois" >&2; exit 1; }
  done
  for pair in "audit-admin:admin" "audit-analyst:analyst"; do
    u="${pair%%:*}"; slug="${pair##*:}"
    got=$(psql_q "SELECT r.slug FROM users u JOIN roles r ON r.id=u.role_id WHERE u.username='$u' AND u.tenant_id='default'" | tr -d '[:space:]')
    if [ "$got" != "$slug" ]; then
      echo "[audit] $u a le rôle '${got:-<aucune ligne en base>}' au lieu de '$slug'." >&2
      echo "[audit] CORE_ADMIN_SUBS/CORE_ANALYST_SUBS ne s'appliquent qu'à la création de la ligne :" >&2
      echo "[audit] lancer scripts/audit/stack-reset.sh reset --auth oidc AVANT la première connexion des personas, puis se reconnecter, et relancer --set-roles." >&2
      exit 1
    fi
  done
  psql_q "SELECT u.username || '|' || r.slug FROM users u JOIN roles r ON r.id=u.role_id WHERE u.username LIKE 'audit-%' ORDER BY 1"
  exit 0
fi

K="docker compose exec -T keycloak /opt/keycloak/bin/kcadm.sh"
$K config credentials --server http://localhost:8080 --realm master \
  --user admin --password "$KC_PASSWORD" >/dev/null

# Client public dédié aux parcours API (grant password, j02/j03/j04/j08/j11) : le realm
# livré coupe ROPC sur geostudio-shell (SEC-08) et ne contient jamais ce client. Créé
# ici seulement, sur la stack d'audit/dev ; même audience (geostudio-core) et mêmes
# scopes optionnels MCP que geostudio-shell, sans flux navigateur.
if [ -z "$($K get clients -r geostudio -q clientId=geostudio-e2e --fields id --format csv --noquotes | tr -d '\r')" ]; then
  $K create clients -r geostudio -f - <<'JSON'
{"clientId":"geostudio-e2e","enabled":true,"publicClient":true,"standardFlowEnabled":false,
 "implicitFlowEnabled":false,"directAccessGrantsEnabled":true,"serviceAccountsEnabled":false,
 "defaultClientScopes":["web-origins","acr","roles","profile","basic","email"],
 "optionalClientScopes":["offline_access","geostudio-mcp-audience","mcp:write"],
 "protocolMappers":[{"name":"geostudio-core-audience","protocol":"openid-connect",
  "protocolMapper":"oidc-audience-mapper","consentRequired":false,
  "config":{"included.client.audience":"geostudio-core","id.token.claim":"false","access.token.claim":"true"}}]}
JSON
fi

# REV-457 : clients des sondes OIDC de scripts/ci/dast-oidc.sh, même schéma que ci-dessus.
# geostudio-dast : audience du cœur, jeton d'1 h (passe schemathesis entière) ;
# -noaud : sans audience geostudio-core ; -short : jeton de 2 s (cas « expiré »).
dast_client() {  # $1 clientId, $2 durée de vie (s), $3 mappers JSON
  [ -n "$($K get clients -r geostudio -q "clientId=$1" --fields id --format csv --noquotes | tr -d '\r')" ] && return
  $K create clients -r geostudio -f - <<JSON
{"clientId":"$1","enabled":true,"publicClient":true,"standardFlowEnabled":false,
 "implicitFlowEnabled":false,"directAccessGrantsEnabled":true,"serviceAccountsEnabled":false,
 "defaultClientScopes":["web-origins","acr","roles","profile","basic","email"],
 "attributes":{"access.token.lifespan":"$2"},"protocolMappers":$3}
JSON
}
AUD_MAPPER='[{"name":"geostudio-core-audience","protocol":"openid-connect","protocolMapper":"oidc-audience-mapper","consentRequired":false,"config":{"included.client.audience":"geostudio-core","id.token.claim":"false","access.token.claim":"true"}}]'
dast_client geostudio-dast 3600 "$AUD_MAPPER"
dast_client geostudio-dast-noaud 3600 '[]'
dast_client geostudio-dast-short 2 "$AUD_MAPPER"

sub_of() { $K get users -r geostudio -q exact=true -q "username=$1" --fields id --format csv --noquotes | tr -d '\r'; }

# Repris par shell/e2e/journeys/_fixtures/env.ts et scripts/ci/dast_oidc_probes.py
# (concordance gardée par core/tests/test_dast_oidc.py).
AUDIT_PASSWORD='Demo1234!Audit-15'  # politique du realm : 15 caractères min. (REV-418)
AUDIT_OTP_SECRET="geostudio-audit-admin-otp"

# Les quatre personas en un partialImport OVERWRITE : un utilisateur existant garde son id (le
# sub de CORE_ADMIN_SUBS/CORE_ANALYST_SUBS ne change pas), ses identifiants sont réaffirmés sans
# passer par set-password, que passwordHistory(3) refuse dès le 2e passage. S05/REV-419 : le
# cœur refuse un administrateur sans `amr` otp ; audit-admin reçoit donc un OTP à secret connu
# (clé HMAC = octets du secret, comme un enrôlement Keycloak), saisi par loginOidc et passé en
# `totp` aux grants password. Aucune route d'administration n'ajoute un credential OTP.
# Vérifié sur Keycloak 26.8.2.
persona_json() {  # $1 username, $2 id existant ou vide, $3 secret OTP ou vide
  jq -nc --arg u "$1" --arg id "$2" --arg pw "$AUDIT_PASSWORD" --arg otp "$3" '
    {username: $u, enabled: true, email: "\($u)@audit.local", emailVerified: true,
     firstName: "Audit", lastName: $u,
     credentials: ([{type: "password", value: $pw, temporary: false}]
       + if $otp == "" then [] else [{type: "otp", userLabel: "audit",
           secretData: ({value: $otp} | tojson),
           credentialData: ({subType: "totp", digits: 6, counter: 0, period: 30,
                             algorithm: "HmacSHA1"} | tojson)}] end)}
    + if $id == "" then {} else {id: $id} end'
}
users=""
for u in audit-admin audit-creator audit-analyst audit-reader; do
  otp=""; [ "$u" = audit-admin ] && otp="$AUDIT_OTP_SECRET"
  users="$users$(persona_json "$u" "$(sub_of "$u")" "$otp")"
done
import="$(printf '%s' "$users" | jq -sc '{ifResourceExists: "OVERWRITE", users: .}')"
printf '%s' "$import" | $K create partialImport -r geostudio -f - >/dev/null
# Le grant password ne met `amr` otp dans le jeton que si son exécution OTP porte la
# référence `otp` (le formulaire navigateur la porte déjà dans le realm livré).
dg_otp() { $K get "authentication/flows/direct%20grant/executions" -r geostudio \
  | jq -r ".[] | select(.providerId == \"direct-grant-validate-otp\") | .$1 // empty"; }
if [ -z "$(dg_otp authenticationConfig)" ]; then
  exec_id="$(dg_otp id)"  # hors du pipe : `compose exec` y avalerait l'entrée de `create`
  echo '{"alias":"audit-direct-grant-otp-amr","config":{"default.reference.value":"otp","default.reference.maxAge":"36000"}}' \
    | $K create "authentication/executions/${exec_id}/config" -r geostudio -f - >/dev/null
fi
# Un code TOTP ne sert qu'une fois par défaut : parcours (3 workers) et sondes DAST obtiennent
# plusieurs jetons audit-admin dans la même fenêtre de 30 s. Stack d'audit seulement : le
# realm livré garde otpPolicyCodeReusable=false. Fenêtre d'un pas : un code calculé en fin de
# période arrive après son expiration (realm livré : 0, ASVS V6.5.5).
$K update realms/geostudio -s otpPolicyCodeReusable=true -s otpPolicyLookAheadWindow=1

ADMIN_SUB=$(sub_of audit-admin); ANALYST_SUB=$(sub_of audit-analyst)
if [ -z "$ADMIN_SUB" ] || [ -z "$ANALYST_SUB" ]; then
  echo "[audit] sub Keycloak vide (audit-admin='$ADMIN_SUB', audit-analyst='$ANALYST_SUB') : personas.env non écrit" >&2
  exit 1
fi
cat > "$SNAP/personas.env" <<EOT
CORE_ADMIN_SUBS=$ADMIN_SUB
CORE_ANALYST_SUBS=$ANALYST_SUB
EOT
echo "[audit] personas créées ; $SNAP/personas.env écrit"
echo "[audit] suite : stack-reset.sh snapshot && reset --auth oidc, connexions, puis --set-roles"
