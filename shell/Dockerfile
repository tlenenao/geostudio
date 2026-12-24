# --platform=$BUILDPLATFORM : `dist/` est du JS/CSS statique, indépendant de l'arch. Node ne
# tourne donc jamais sous QEMU pour la leg arm64, où il meurt par intermittence en SIGILL
# (exit 132, publish-edge 51316736326) ; garde : core/tests/test_supply_chain_guards.py.
FROM --platform=$BUILDPLATFORM node:26-slim@sha256:0266f6c9d930c7e62881a56f737231ea23fc02b0e96703da0784a09032f71389 AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# Build-time public config; override at build with --build-arg as needed.
ARG VITE_CORE_URL=http://localhost:8200
ARG VITE_OIDC_AUTHORITY=http://localhost:8180/realms/geostudio
ARG VITE_OIDC_CLIENT_ID=geostudio-shell
ARG VITE_OIDC_REDIRECT_URI=http://localhost:8300/
ENV VITE_CORE_URL=$VITE_CORE_URL \
    VITE_OIDC_AUTHORITY=$VITE_OIDC_AUTHORITY \
    VITE_OIDC_CLIENT_ID=$VITE_OIDC_CLIENT_ID \
    VITE_OIDC_REDIRECT_URI=$VITE_OIDC_REDIRECT_URI
# Ni manifeste de build ni fixtures E2E (public/fixtures) dans l'image servie.
RUN npm run build && rm -rf dist/.vite dist/fixtures

FROM nginx:1.29-alpine@sha256:5616878291a2eed594aee8db4dade5878cf7edcb475e59193904b198d9b830de
# SEC-11 : brotli-libs 1.2.0-r0 (CVE-2026-111497, corrigé en 1.2.1-r0) est livré par l'image de
# base ; retirer cette ligne quand le digest ci-dessus embarque déjà >= 1.2.1-r0.
RUN apk upgrade --no-cache brotli-libs
# P10/SEC-17 : gabarit rendu par l'envsubst de l'entrypoint officiel (20-envsubst-on-templates.sh)
# dans /etc/nginx/conf.d (d'où le chown ci-dessous) ; 15-local-resolvers.envsh exporte
# NGINX_LOCAL_RESOLVERS quand NGINX_ENTRYPOINT_LOCAL_RESOLVERS est posé. Défauts = compose.
COPY nginx.conf /etc/nginx/templates/default.conf.template
ENV SHELL_CORE_INTERNAL_URL=http://core:8200 \
    NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1
COPY nginx-security-headers.conf /etc/nginx/snippets/security-headers.conf
COPY nginx-security-headers-embed.conf /etc/nginx/snippets/security-headers-embed.conf
COPY nginx-security-headers.conf /etc/nginx/snippets/security-headers-sandbox.conf
COPY --from=build /app/dist /usr/share/nginx/html
COPY env-config.template.js /usr/share/nginx/html/env-config.template.js
COPY docker-entrypoint.d/40-render-runtime-config.sh /docker-entrypoint.d/40-render-runtime-config.sh
# nginx:alpine crée déjà un utilisateur système `nginx` (uid/gid 101) pour
# ses workers — réutilisé directement plutôt qu'un nouvel utilisateur.
# /usr/share/nginx/html doit rester inscriptible par cet utilisateur :
# 40-render-runtime-config.sh y écrit env-config.js à CHAQUE démarrage de
# conteneur (docker-entrypoint.d tourne avant que nginx ne serve), et ce
# script s'exécute désormais lui aussi sous USER nginx (plus root). /run
# (alias /var/run) ajouté au chown — trouvé empiriquement (SP-26/3.6) : le
# master nginx écrit son pidfile dans /run/nginx.pid (directive `pid` de
# /etc/nginx/nginx.conf) et échouait en `open() "/run/nginx.pid" failed
# (13: Permission denied)` sous USER nginx sans ce chown, alors que
# l'image nginx:alpine ne le prévoit que pour un master root qui, lui,
# droppe seulement ses workers en `nginx` (directive `user nginx;`).
RUN chown -R nginx:nginx /usr/share/nginx/html /var/cache/nginx /run /etc/nginx/conf.d
USER nginx
EXPOSE 8300
