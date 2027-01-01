# Chaîne d'approvisionnement : ce qui est garanti, comment le vérifier

## À la publication (CI)

- Actions GitHub **épinglées par SHA**.
- Images `ghcr.io/tlenenao/geostudio-*` construites par `_build-and-push.yml`, **signées
  par cosign en mode keyless** (identité = les workflows de ce dépôt) ; releases :
  SBOM + attestation, scan Trivy : rapport CRITICAL/HIGH dans l'onglet *Security* et **porte
  bloquante sur toute CVE CRITICAL corrigeable** (exceptions : `.trivyignore`, raison + date).
- Chaque **Release GitHub** joint `docker-compose.digests.yml` (images épinglées par digest), les SBOM CycloneDX de chaque image et le chart Helm ; le chart est aussi publié en OCI (`helm pull oci://ghcr.io/tlenenao/charts/geostudio --version X.Y.Z`).
- Dépendances Python figées par `core/uv.lock` — **toutes** les images Python, export-worker
  compris — et auditées par `pip-audit --strict` ; npm par `npm audit` (seuil *high*).
- **Licences** : `core/scripts/check_licenses.py` et `shell/scripts/check-licenses.mjs`
  refusent GPL/AGPL ; une LGPL doit être déclarée avec sa raison dans
  `core/license-exceptions.json` (lien dynamique uniquement).
- Dependabot : Python, npm (shell), Actions, Dockerfiles, **images des compose** et **chart
  Helm** (desktop-etl gelé : entrées cargo/npm retirées, ses verrous restent scannés).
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
- **Trivy ne bloque que sur CRITICAL corrigeable** (`ignore-unfixed`) : une CVE sans correctif
  amont ne bloque pas une release qu'aucune action de notre part ne débloque ; HIGH et
  non corrigées restent au rapport, examiné à chaque release.
- **Canal `edge`** : image signée mais sans SBOM ni scan (coût) ; ne pas l'utiliser en production.
- **Extensions DuckDB** (`httpfs`, `spatial`, `h3` communautaire) téléchargées au build, absentes
  du SBOM.
- Keycloak et pgbouncer sont suivis par Dependabot (compose) mais leur montée
  de version reste une décision manuelle.

## Alertes Dependabot sans correctif : rejets motivés (R09, 2026-12-23)

Une alerte ouverte au tag bloque la release ; sans correctif amont, elle est rejetée sur GitHub
avec la raison ci-dessous (à réexaminer avant le 2027-03-01, même échéance que `PIP_AUDIT_EXPIRES`).

| Alertes | Paquet (verrou) | Raison du rejet |
|---|---|---|
| GHSA-x24x-6cph-g679 (critique), GHSA-8w9h-qcf8-jg86, GHSA-xx49-6mph-j9xm | orjson ≤ 3.13.0, `core/uv.lock` | Aucun correctif publié. Transitif de dlt, qui l'importe en dur (impossible à exclure du verrou) ; `app/pipelines/__init__.py` force `DLT_USE_JSON=simplejson`, donc les données des connecteurs ne passent jamais par orjson (`test_dlt_never_uses_orjson`). Rejet : risque toléré, atténué. |
| GHSA-rr9w-vmjp-9cg9 | pillow ≤ 13.0.0, `core/uv.lock` | Aucun correctif publié. Défaut limité à `ImageMath` ; `app/` n'utilise que `Image` et `ImageDraw` (rendu WMS). Rejet : code vulnérable non utilisé. |
| GHSA-67qx-9g9r-35qr, -42h4-gpjh-8xhf, -qx47-vpjg-465w, -f3vc-4w2g-4762, -5pwf-qwq7-cwxj, -pvqx-4ghw-x6gp (domutils) ; GHSA-wp8c-jm64-5g84 (parse5) ; GHSA-2xp8-p559-r942, -4x64-245j-54h4, -9j36-46c5-8qff (css-what) | `desktop-etl/e2e/package-lock.json` | Correctifs seulement dans de nouvelles majeures que cheerio 1.2.0 (via webdriverio 10) n'accepte pas. Harnais de test WebdriverIO de desktop-etl, gelé, Windows seulement, déclenché à la main, jamais livré ; il ne parse que le DOM de notre propre application. Dénis de service sur HTML/sélecteurs hostiles : inatteignables. Rejet : risque toléré. |

### Avis RustSec de l'application de bureau (2026-12-26)

Signalés par Scorecard (contrôle « Vulnerabilities »), tous transitifs de Tauri dans
`desktop-etl/src-tauri/Cargo.lock`. L'application est gelée, en préversion et construite pour Windows seulement.

| Avis | Paquet | Lecture |
|---|---|---|
| RUSTSEC-2024-0429 | glib 0.18.5 (corrigé en 0.20.0) | Bibliothèque GTK : absente du binaire Windows. |
| RUSTSEC-2026-0717 | tao 0.35.3 (corrigé en 0.37.2) | Plantage sans écran X11 : Linux seulement. À lever avec la prochaine montée de Tauri. |
| RUSTSEC-2024-0370, -2025-0075, -0080, -0081, -0098, -0100, -2026-0543 | proc-macro-error, unic-*, chrono | Paquets non maintenus, sans faille connue par ces avis. |
