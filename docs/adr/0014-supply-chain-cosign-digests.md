# 0014 — Chaîne d'approvisionnement : cosign keyless, attestation SBOM, digests

Statut: acceptée — points 1, 2 et 4 implémentés (2026-10-11) et exécutés sur une vraie release depuis v0.2.0 (2026-12-05) ; compose épinglé consommé par l'installeur depuis v0.4 ; point 3 (bases épinglées par digest) : voir test_every_base_image_is_pinned_by_digest
Source : spec `docs/archive/v0/superpowers/specs/2026-10-04-cloture-backlog-38-rev-design.md` (arbitrage 281 b, QCM 2026-10-04) ; REV-281 (b) ; SP-22 (SBOM/Trivy/Dependabot), `core/scripts/check_published_images.py`.

## Contexte

Neuf images `ghcr.io/tlenenao/geostudio-*` sont publiées par `release.yml`/`publish-edge.yml` (via `_build-and-push.yml`). État réel relevé dans le dépôt le 2026-10-07 : un SBOM SPDX est généré par `anchore/sbom-action` mais **publié seulement comme artefact de run** (pas attaché à l'image) ; **aucune signature** cosign ni attestation ; aucun `@sha256:` dans les compose ni les `FROM` des Dockerfile ; Dependabot (`docker`, 9 répertoires) surveille les tags flottants des images de base. Un consommateur du compose de production s'appuie donc sur des tags mutables : rien ne prouve qu'une image tirée sort du workflow du dépôt.

## Décision

1. Chaque image publiée est **signée par cosign en mode keyless** (identité OIDC du workflow GitHub Actions, journal Rekor) et porte une **attestation SBOM** attachée au digest.
2. Le compose de production référence les images **par digest**, écrit par le workflow de release et non à la main ; le tag reste en commentaire.
3. Les images de base des `Dockerfile` sont **épinglées par digest** (`FROM image:tag@sha256:…`), mises à jour par Dependabot `docker`.
4. `check_published_images.py` vérifie en plus la signature de chaque image pour l'identité de workflow attendue.

## Conséquences

- **Implémenté et exécuté sur la release v0.2.0** (REV-281 (b)) : `_build-and-push.yml` signe chaque image par digest (`cosign sign --yes <image>@<digest>`, `sigstore/cosign-installer` épinglé par SHA) et attache l'attestation SBOM via `actions/attest` (et non `actions/attest-sbom`, déprécié) ; chaque leg exporte `digests/<image>.digest` ; le job `pin-digests` de `release.yml` génère `docker-compose.digests.yml` (override `image: …@sha256:…` de `docker-compose.prod.yml`, `core/scripts/pin_compose_digests.py`) ; `check_published_images.py --verify-signatures` (appelé par `verify-published` des deux workflows) lance `cosign verify` par digest. Le tag `edge` est signé lui aussi (les permissions du workflow appelé doivent de toute façon être accordées par l'appelant) mais reste un confort, jamais utilisé en production.
- **Point 3 fait** : les 12 `FROM` des 9 `Dockerfile` suivis (`core/`, `shell/`, `deploy/*/`) sont épinglés `@sha256:` (les alias de stage et `scratch` exclus). Garde : `core/tests/test_deployability.py::test_every_base_image_is_pinned_by_digest` (falsifiée en retirant le digest de `core/Dockerfile` : le test échoue) ; `test_dependabot_watches_every_dockerfile_directory` garantit que Dependabot `docker` surveille chaque dossier. Niveau de preuve : testé localement ; la mise à jour effective des digests par Dependabot n'est pas observée ici.
- Le workflow de release devra déclarer `id-token: write` (+ `attestations: write`) **sur le job appelé et sur l'appelant du workflow réutilisable** : spécifier une permission met les autres à `none` (incident Proxmox, historique d'exécution).
- Un opérateur pourra vérifier : `cosign verify --certificate-identity-regexp '^https://github.com/tlenenao/geostudio/.github/workflows/' --certificate-oidc-issuer https://token.actions.githubusercontent.com <image>@<digest>`.
- L'épinglage par digest fige les correctifs de sécurité des bases : Dependabot `docker` devient la seule voie de mise à jour. Le tag `edge` reste un confort non signé, jamais utilisé en production.
- Hors périmètre : signature des exports d'app (SP-18), contrôle d'admission côté cluster.

## Addendum 2026-12-22 — dépendances Python et extensions DuckDB dans les images (#301, #302)

Le point 3 épinglait les images de base ; deux contenus installés **au-dessus** restaient sans empreinte.

- **#301 — hashes de `uv.lock`.** `core/Dockerfile` et `deploy/export-worker/Dockerfile` exportent `uv.lock` **avec** ses hashes (plus de `--no-hashes`) et installent avec `uv pip install --require-hashes`. Le bootstrap `pip install uv==X` (sans hash) est remplacé par `COPY --from=uv /uv` depuis `ghcr.io/astral-sh/uv:<version>@sha256:<index multi-arch>`, patron du point 3 (digest relevé par `docker buildx imagetools inspect`, Dependabot `docker` le tient à jour). Garde : `test_python_images_install_with_hashes`. Hors périmètre : `deploy/appexport-standalone` installe une liste figée par version (AUD-181), sans lock transitif.
- **#302 — extensions DuckDB natives** (`httpfs`, `spatial`, `h3` communautaire). Le manifeste `core/duckdb-extensions.lock.json` fixe la version de DuckDB et le sha256 de chaque `.duckdb_extension` (linux_amd64 et linux_arm64, relevés sur `extensions.duckdb.org` / `community-extensions.duckdb.org`). Les trois Dockerfile installent puis lancent `scripts/verify_duckdb_extensions.py` : le build échoue si DuckDB ou un binaire dérive (`--refresh` régénère le manifeste lors d'une montée de version, à relire en revue). À l'exécution, `app/analytics/duckdb_conn.py` ne fait plus que `LOAD`, avec `autoinstall_known_extensions` et `autoload_known_extensions` à `false`, puis `allow_community_extensions=false` une fois `h3` chargé : une extension absente fait échouer la connexion (fermé) au lieu de télécharger du code natif. Le répertoire d'extensions reste `~/.duckdb/extensions` sous le `HOME` fixe de l'image (`/opt/geostudio-home`), identique au build et au runtime. Le conftest des tests installe les extensions une fois par session. Gardes : `test_app_never_installs_duckdb_extensions_at_runtime`, `test_dockerfiles_install_the_extensions_listed_in_the_manifest_and_verify_them`, `test_manifest_matches_the_locked_duckdb_version`.
- **Limites assumées.** `lock_configuration` n'est pas activé (`aggregate.py` repose `TimeZone` par requête). Les extensions n'apparaissent pas dans le SBOM Syft/Trivy ; le manifeste est leur trace dans le dépôt. La grille PROJ téléchargée par `pyproj sync` au build reste sans checksum.
