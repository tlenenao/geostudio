#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -f .env ]; then
  echo ".env existe déjà — rien à faire. Supprimez-le pour regénérer." >&2
  exit 0
fi

# Vérifié avant d'écrire .env : un échec après la copie laissait les mots de passe
# d'exemple, et le relancement sortait sur « .env existe déjà » (O01).
command -v openssl >/dev/null 2>&1 || {
  echo "openssl est requis pour générer les secrets (paquet openssl), puis relancez ce script." >&2
  exit 1
}

# REV-438 : .env porte tous les secrets de la stack — lisible par son seul propriétaire.
install -m 600 .env.example .env

gen() {
  openssl rand -base64 32 | tr -dc 'A-Za-z0-9' | head -c 32
  echo
}

# Les 3 secrets HMAC de jetons sont vides par défaut dans le compose (`:-`) :
# sans génération ici, export d'app, liens de partage et passerelle admin
# sont inutilisables (P08.06).
for var in PG_PASSWORD PG_APP_PASSWORD PG_MIGRATOR_PASSWORD PG_CDC_PASSWORD PG_MONITOR_PASSWORD \
  KC_DB_PASSWORD MINIO_PASSWORD MINIO_APP_PASSWORD MINIO_EXPORT_PASSWORD MINIO_CDC_PASSWORD \
  MINIO_TITILER_PASSWORD KC_PASSWORD CORE_EXPORT_TOKEN_SECRET \
  CORE_SHARE_LINK_TOKEN_SECRET CORE_ADMIN_TOOLS_TOKEN_SECRET GRAFANA_ADMIN_PASSWORD; do
  value="$(gen)"
  sed -i.bak "s|^${var}=.*|${var}=${value}|" .env
done

# CORE_SECRETS_MASTER_KEY : contrairement aux 4 secrets ci-dessus (chaînes
# alphanumériques opaques), core/app/secrets/crypto.py::load_master_key()
# exige exactement 32 octets *décodés* depuis du base64 — gen() (tronqué à
# 32 caractères après filtrage de l'alphabet) ne le garantit pas, d'où une
# génération dédiée.
master_key="$(openssl rand -base64 32)"
sed -i.bak "s|^CORE_SECRETS_MASTER_KEY=.*|CORE_SECRETS_MASTER_KEY=${master_key}|" .env

rm -f .env.bak

echo ".env généré avec des secrets forts. Éditez ACME_EMAIL/DOMAIN si besoin d'un déploiement public."
