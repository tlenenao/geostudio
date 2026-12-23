# Chaîne d'approvisionnement : ce qui est garanti, comment le vérifier

## À la publication (CI)

- Actions GitHub **épinglées par SHA**.
- Images `ghcr.io/tlenenao/geostudio-*` construites par `_build-and-push.yml`, **signées
  par cosign en mode keyless** (identité = les workflows de ce dépôt) ; releases :
  SBOM SPDX + attestation, scan Trivy (informatif, déposé dans l'onglet *Security*).
- Chaque **Release GitHub** joint `docker-compose.digests.yml` (images épinglées par digest), les SBOM CycloneDX de chaque image et le chart Helm ; le chart est aussi publié en OCI (`helm pull oci://ghcr.io/tlenenao/charts/geostudio --version X.Y.Z`).
- Dépendances Python figées par `core/uv.lock` — **toutes** les images Python, export-worker
  compris — et auditées par `pip-audit --strict` ; npm par `npm audit` (seuil *high*).
- **Licences** : `core/scripts/check_licenses.py` et `shell/scripts/check-licenses.mjs`
  refusent GPL/AGPL ; une LGPL doit être déclarée avec sa raison dans
  `core/license-exceptions.json` (lien dynamique uniquement).
- Dependabot : Python, npm, Actions, Dockerfiles, **cargo** (sidecar desktop), **npm
  desktop**, **images des compose** et **chart Helm**.
- Binaire `mc` (image de sauvegarde, AGPL) vérifié par **sha256** au build.
- Compose de production : pas de repli `latest` — `GEOSTUDIO_VERSION` est requis.

- **Provenance SLSA v1** (M01) : chaque image (edge compris) porte une attestation de provenance
  `actions/attest` poussée au registre à côté de son digest ; `verify-published` la vérifie
  (`check_published_images.py --verify-provenance`). Le chart Helm OCI est signé par cosign au
  digest. Chaque asset de la Release a une provenance (API d'attestations GitHub) et un bundle
  cosign `<asset>.sigstore.json` joint à la Release.

## Côté consommateur : vérifier avant de déployer

```bash
./scripts/verify-images.sh vX.Y.Z      # exige cosign ; chaque image du compose de production
# `install.sh` le fait par défaut : il télécharge le docker-compose.digests.yml de la Release,
# l'ajoute à COMPOSE_FILE et vérifie chaque image par digest avant tout démarrage.
# Échappatoires explicites : GEOSTUDIO_ALLOW_UNPINNED=1 (version sans Release, images par tag),
# GEOSTUDIO_VERIFY_SIGNATURES=0 (alias historique : INSTALL_VERIFY_SIGNATURES=0), persisté dans
# .env. Le fichier porte sa version en 1re ligne : verify-images.sh refuse un fichier d'une autre
# version que celle vérifiée. Avec la surcouche PITR, install.sh dérive
# docker-compose.pitr-digests.yml (pg-wal-ship = image backup, même digest).
# M01 : le fichier est signé (bundle cosign docker-compose.digests.yml.sigstore.json, identité
# release.yml sur un tag) et vérifié avant adoption ; sa 1re ligne porte la version, une
# rétrogradation par un ancien fichier signé est donc refusée. Bundle absent : refusé pour toute
# version > v0.6.0 (dernière release non signée), sauf GEOSTUDIO_ALLOW_UNSIGNED_DIGESTS=1 ;
# simple avertissement pour v0.6.0 et avant (sans garantie contre la rétrogradation). Bundle
# injoignable (réseau, 5xx) : arrêt. La CI signe avec cosign v3 : utiliser cosign v3 pour vérifier.
```

Équivalent manuel pour une image :

```bash
cosign verify \
  --certificate-identity-regexp '^https://github\.com/tlenenao/geostudio/\.github/workflows/(release|_build-and-push|publish-edge)\.yml@refs/(tags/v.+|heads/main)$' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  ghcr.io/tlenenao/geostudio-core:vX.Y.Z
```

Pour épingler par digest : `COMPOSE_FILE="$(grep ^COMPOSE_FILE= .env | cut -d= -f2-):docker-compose.digests.yml"
docker compose up -d` avec le fichier joint à la Release GitHub (l'installeur le fait seul ; jamais `-f` : il ferait ignorer
l'overlay d'entrée réseau de `COMPOSE_FILE`).

Provenance et assets (M01) :

```bash
gh attestation verify oci://ghcr.io/tlenenao/geostudio-core:vX.Y.Z --repo tlenenao/geostudio
gh attestation verify geostudio-X.Y.Z.tgz --repo tlenenao/geostudio      # tout asset téléchargé
cosign verify-blob --bundle geostudio-X.Y.Z.tgz.sigstore.json \
  --certificate-identity-regexp '^https://github\.com/tlenenao/geostudio/\.github/workflows/release\.yml@refs/tags/v.+$' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com geostudio-X.Y.Z.tgz
cosign verify --certificate-identity-regexp '^https://github\.com/tlenenao/geostudio/\.github/workflows/release\.yml@refs/tags/v.+$' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com ghcr.io/tlenenao/charts/geostudio:X.Y.Z
```

Le SBOM CycloneDX d'une image (attesté au digest, joint à la Release sous
`<image>-sbom.cdx.json`) se vérifie avec `gh attestation verify oci://ghcr.io/tlenenao/geostudio-core:vX.Y.Z
--repo tlenenao/geostudio --predicate-type https://cyclonedx.org/bom`. La porte `verify-published` de
`release.yml` le vérifie pour chacune des 9 images (`check_published_images.py --verify-sbom`, M02) :
une image sans SBOM attesté bloque le compose épinglé et la Release.

## Limites connues (décisions assumées)

- **Images de base sans digest** (`python:3.12-slim`, `node:22-slim`, `nginx`, `debian`…) : tags
  flottants au sein d'une branche mineure ; l'épinglage par digest sera fait avec Dependabot
  Docker une fois la cadence de mises à jour acceptée. Les images GeoStudio **publiées** sont,
  elles, reproductibles par digest.
- **Trivy ne bloque pas** la publication (une CVE d'image de base ne doit pas empêcher un
  correctif) ; le rapport est examiné à chaque release.
- **Canal `edge`** : image signée mais sans SBOM ni scan (coût) ; ne pas l'utiliser en production.
- **Extensions DuckDB** (`httpfs`, `spatial`, `h3` communautaire) téléchargées au build, absentes
  du SBOM.
- Keycloak 24.0.5 et pgbouncer sont suivis par Dependabot (compose) mais leur montée
  de version reste une décision manuelle.
