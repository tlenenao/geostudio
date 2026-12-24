# deploy/titiler/Dockerfile
# Reproduit à l'identique dockerfiles/Dockerfile.gunicorn du dépôt
# developmentseed/titiler (tag 0.18.4, la version actuellement consommée —
# ce chantier ne monte PAS de version titiler, il rapatrie exactement ce qui
# est déployé aujourd'hui). L'image tierce ghcr.io/developmentseed/titiler
# est mono-arch amd64, mais sa PROPRE base,
# ghcr.io/vincentsarago/uvicorn-gunicorn (recette officielle titiler), est
# multi-arch — le blocage est une lacune de publication côté devseed, pas
# une limite technique GDAL/rasterio (rasterio 1.4.4 publie des wheels
# manylinux_2_28_aarch64 sur PyPI : pas de compilation requise ici).
#
# Épinglage par version PyPI plutôt que COPY src/titiler/ + build depuis les
# sources (comme le fait l'amont) : plus simple à maintenir dans ce dépôt,
# comportement runtime identique — titiler.application.main:app est le même
# point d'entrée. Coût de possession assumé : une future montée de version
# de titiler en amont nécessitera de rebasculer à la main ces 4 numéros de
# version — même modèle que deploy/postgis/Dockerfile (pgvector/wal2json).
ARG PYTHON_VERSION=3.11
FROM ghcr.io/vincentsarago/uvicorn-gunicorn:${PYTHON_VERSION}@sha256:6fc0dfe01f5f886002bf778121d2d53d1167dae4500d7db2c520b312d017a31e
# SEC-11 : la base épinglée (Debian 12.5) a 35 CVE CRITICAL corrigées depuis dans bookworm-security
# (git, openssl, gnutls, expat, perl, noyau headers...) : on applique les mises à jour de sécurité
# au build. Retirer quand le digest de base est relevé vers une image à jour.
RUN apt-get update \
    && apt-get -y --no-install-recommends upgrade \
    && rm -rf /var/lib/apt/lists/*
RUN python -m pip install -U pip
RUN python -m pip install --no-cache-dir \
      "titiler.core==0.18.4" \
      "titiler.extensions[cogeo,stac]==0.18.4" \
      "titiler.mosaic==0.18.4" \
      "titiler.application==0.18.4" \
      "starlette<1" \
      "anyio>=4.14.2"
# anyio>=4.14.2 : CVE-2026-63374 (usurpation de certificat TLS, SEC-11), anyio 4.3.0 livré par la
# base. Compatible starlette 0.52 (anyio>=3.6.2,<5).
# starlette 1.x change la signature de TemplateResponse : la landing `/`
# de titiler 0.18.4 répond 500 « unhashable type: 'dict' » (P17.02, j08b-005).
# Vérifié en conteneur : starlette 0.52 -> GET / = 200.
# AUD-179 : non-root (aucun volume ; le port 8000 est > 1024).
RUN groupadd --system --gid 10001 titiler \
    && useradd --system --uid 10001 --gid 10001 --no-create-home titiler
USER 10001:10001
ENV MODULE_NAME=titiler.application.main
ENV VARIABLE_NAME=app
