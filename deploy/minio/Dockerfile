# deploy/minio/Dockerfile
# quay.io/minio/minio ET minio/minio (Docker Hub) sont verrouillés en pull
# anonyme sur TOUS les tags (401 Unauthorized / pull access denied,
# vérifié le 2026-09-25). Les recettes Docker officielles de l'amont sont
# elles-mêmes cassées : son Dockerfile top-level fait `FROM
# minio/minio:latest` (circulaire — dépend du dépôt verrouillé). Seule sa
# cible Makefile `build` (un simple `go build` d'un module Go pur, sans
# dépendance à un registre) reste reproductible — c'est elle que ce
# Dockerfile reproduit, PAS `make docker`.
ARG MINIO_RELEASE=RELEASE.2025-10-15T17-29-55Z
# AUD-182 : commit attendu pour ce tag (ls-remote, 2026-10-23). Un tag déplacé ou réécrit
# en amont fait échouer le build au lieu de compiler un autre code.
# Changer MINIO_RELEASE exige de changer MINIO_COMMIT.
ARG MINIO_COMMIT=9e49d5e7a648f00e26f2246f4dc28e6b07f8c84a

FROM --platform=$BUILDPLATFORM golang:1.27-bookworm@sha256:d545147393d9f53226bb60624f0f53a6173493c9d3eb456ec800e15b9152036e AS build
ARG MINIO_RELEASE
ARG MINIO_COMMIT
ARG TARGETARCH
# SEC-11 : la release 2025-10-15 (dernière publiée, vérifié) embarque grpc 1.72.0 (CVE-2026-33186,
# corrigé en 1.79.3) et amqp091-go 1.10.0 (CVE-2026-77405/77408/77411, corrigés en 1.13.0). Aucune
# release amont ne les corrige : on relève ces deux modules avant compilation. À retirer dès qu'une
# release MinIO les embarque.
ARG GRPC_VERSION=1.79.3
ARG AMQP091_VERSION=1.13.0
WORKDIR /src
# MINIO_RELEASE=RELEASE (variable d'environnement lue par
# buildscripts/gen-ldflags.go, distincte de l'ARG Docker de même nom
# ci-dessus) fait porter au binaire un préfixe de version
# "RELEASE.<tag>" au lieu de "DEVELOPMENT.<tag>" par défaut — vérifié :
# sans cette variable, `minio --version` affiche
# DEVELOPMENT.2025-10-15T17-29-55Z. Cosmétique (le binaire est identique)
# mais trompeur en diagnostic d'incident ; l'amont ne publie pas la
# recette CI exacte qui positionne cette variable pour ses propres builds
# de release — reconstituée ici par lecture de
# buildscripts/gen-ldflags.go.
RUN git clone --depth 1 --branch "${MINIO_RELEASE}" https://github.com/minio/minio . \
    && test "$(git rev-parse HEAD)" = "${MINIO_COMMIT}" \
    && go get google.golang.org/grpc@v${GRPC_VERSION} \
               github.com/rabbitmq/amqp091-go@v${AMQP091_VERSION} \
    && MINIO_RELEASE=RELEASE CGO_ENABLED=0 GOARCH="${TARGETARCH}" \
       go build -tags kqueue -trimpath \
       --ldflags "$(MINIO_RELEASE=RELEASE go run buildscripts/gen-ldflags.go)" \
       -o /out/minio

FROM debian:bookworm-slim@sha256:7ff6ba31527b9e336162fa061746c366c4b2032f4d2cff2078bea43f78efe3f8
# ca-certificates : TLS sortant (un déploiement peut pointer ce MinIO en
# mode passerelle/réplication vers un vrai S3). curl : le healthcheck
# compose existant (curl -f .../minio/health/live) reste inchangé.
# Binaire standalone (CGO_ENABLED=0) : aucune autre dépendance runtime.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl \
    && rm -rf /var/lib/apt/lists/*
COPY --from=build /out/minio /usr/bin/minio
COPY --from=build /src/dockerscripts/docker-entrypoint.sh /usr/bin/docker-entrypoint.sh
RUN chmod +x /usr/bin/minio /usr/bin/docker-entrypoint.sh
# AUD-179 : non-root. uid/gid 10001 figés : `minio-data-init` (docker-compose.yml) aligne la
# propriété du volume /data sur cet uid avant le démarrage (un volume créé par une version
# antérieure appartient à root).
RUN groupadd --system --gid 10001 minio \
    && useradd --system --uid 10001 --gid 10001 --no-create-home minio \
    && mkdir -p /data && chown 10001:10001 /data
USER 10001:10001

# Cette image DISTRIBUE ET EXPOSE COMME SERVICE RÉSEAU un binaire AGPL —
# contrairement à deploy/backup/Dockerfile (mc, invoqué en sous-processus,
# jamais servi sur le réseau), voir LICENSE-MINIO.md pour l'analyse
# complète de la clause réseau AGPL §13, qui s'applique directement ici.
COPY --from=build /src/LICENSE /licenses/LICENSE
COPY --from=build /src/CREDITS /licenses/CREDITS
COPY LICENSE-MINIO.md /LICENSE-MINIO.md
LABEL org.opencontainers.image.licenses="AGPL-3.0-or-later AND Apache-2.0"
LABEL org.opencontainers.image.source="https://github.com/tlenenao/geostudio"
LABEL org.opencontainers.image.description="Serveur MinIO (stockage objet S3) recompile depuis les sources AGPL officielles (github.com/minio/minio) car quay.io/minio/minio et minio/minio sont verrouilles en pull anonyme. Voir /LICENSE-MINIO.md."

EXPOSE 9000 9001
ENTRYPOINT ["/usr/bin/docker-entrypoint.sh"]
CMD ["minio"]
