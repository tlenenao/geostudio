# SPDX-License-Identifier: Apache-2.0
"""Garde-fou de déployabilité (SP-21, vague 1 du plan d'action 2026-08-20).

Ces tests ne testent pas `core/app/` : ils testent le **dépôt** —
`docker-compose.yml`, l'overlay de production, `release.yml`, `.env.example`
et `deploy/backup/backup.sh`. Entorse assumée au découpage : `core/` est le
seul répertoire du dépôt qui possède déjà un runner Python et une place dans
la CI (`uv run pytest` du job `core`), et la propriété vérifiée ici —
« toute capacité livrée est déployable » — n'a pas d'autre foyer.

Raison d'être : quatre capacités livrées, testées et mergées se sont révélées
non câblées dans la stack packagée (SP-17a, SP-17b, tileset3d, et
`CORE_ETL_ENABLED` trouvée en écrivant ces tests). Chaque règle ci-dessous
correspond à une de ces découvertes, et échoue sur le dépôt tel qu'il était
avant SP-21.

Écrire ces règles en a trouvé quatre instances de plus de la même classe, à
garder dans la raison d'être — ce fichier ne documente pas un incident clos
mais un mode d'échec qui se reproduit :

- trois allowlists d'egress SSRF (`CORE_PIPELINES_/HARVEST_/
  ALERTS_EGRESS_ALLOWLIST`) câblées sur zéro service, deux des trois pourtant
  documentées dans `.env.example` — même piège de lecture que
  `CORE_ETL_ENABLED` (trouvées en passant la règle 3 d'un grep à un résolveur
  AST, tâche 3) ;
- `titiler` qui écoute sur le port 80 alors que `core` proxifie chaque tuile
  de terrain 3D vers `titiler:8000` — le terrain 3D hébergé ne pouvait pas
  fonctionner du tout en stack packagée (trouvée en posant sa sonde,
  tâche 7) ;
- `S3_EXPORTS_BUCKET`/`S3_APPEXPORTS_BUCKET` lues par `core` et par `worker`
  (file `etl`) mais câblées seulement sur `worker`/`export-worker`/
  `appexport-runtime-builder` — sans effet visible, le défaut applicatif
  coïncidant avec la valeur du compose (revue finale SP-21) ;
- sept noms de `.env.example` (identifiants et buckets S3) présentés comme
  réglables alors qu'aucun n'est substitué nulle part, plus `MARTIN_SECRET`,
  généré par `scripts/bootstrap-env.sh` et lu par personne (revue finale
  SP-21, d'où la règle `test_every_documented_env_var_is_wired_or_declared_inert`).

Deux limites de périmètre à connaître avant de lire un test vert comme une
preuve plus large qu'elle n'est :

- les règles qui lisent du code source ne lisent que `core/app/`. La moitié
  shell d'une capacité n'est pas couverte : SP-17a, par exemple, a aussi
  besoin de `VITE_CORE_URL`/`SHELL_BASE_URL` côté `shell`, et c'est
  précisément par là que sa revue finale a trouvé deux variables inertes.
  Couvrir `shell/` demanderait de résoudre les lectures
  `import.meta.env.VITE_*` — non fait ;
- ces règles lisent des fichiers YAML. Elles ne démarrent rien, ne prouvent
  pas qu'un tag existe réellement au registre (seul `docker manifest
  inspect`, à la main, le fait) et ne prouvent pas qu'un
  `docker compose pull && up` de l'overlay complet aboutisse.
"""

import ast
import base64
import json
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import tomllib

import pytest
import yaml

REPO = pathlib.Path(__file__).resolve().parents[2]
BASE = REPO / "docker-compose.yml"
PROD = REPO / "docker-compose.prod.yml"
RELEASE = REPO / ".github/workflows/release.yml"
BUILD_AND_PUSH = REPO / ".github/workflows/_build-and-push.yml"
PUBLISH_EDGE = REPO / ".github/workflows/publish-edge.yml"
ENV_EXAMPLE = REPO / ".env.example"
BOOTSTRAP_ENV_SH = REPO / "scripts/bootstrap-env.sh"
BACKUP_SH = REPO / "deploy/backup/backup.sh"
RESTORE_SH = REPO / "deploy/backup/restore.sh"
BUCKETS_SH = REPO / "deploy/backup/buckets.sh"
INSTALL_SH = REPO / "scripts/install.sh"
CORE_APP = REPO / "core/app"
BOOTSTRAP_ENV_SH = REPO / "scripts/bootstrap-env.sh"
KEYCLOAK_REALM_JSON = REPO / "deploy/keycloak/geostudio-realm.json"
POSTGIS_DOCKERFILE = REPO / "deploy" / "postgis" / "Dockerfile"
POSTGIS_INITDB_SCRIPT = REPO / "deploy" / "postgis" / "10_postgis.sh"
TITILER_DOCKERFILE = REPO / "deploy" / "titiler" / "Dockerfile"
MINIO_DOCKERFILE = REPO / "deploy" / "minio" / "Dockerfile"
BUILD_OVERLAY = REPO / "docker-compose.build.yml"
PITR_OVERLAY = REPO / "deploy" / "pitr" / "docker-compose.pitr.yml"
INGRESS = {mode: REPO / "deploy" / "ingress" / f"{mode}.yml" for mode in ("acme", "proxy", "tailscale")}

# Préfixe des images que nous publions nous-mêmes.
# AUD-112 : plus de repli `:-latest` — la version est exigée (install.sh la pose toujours).
GEOSTUDIO_VERSION_REQUIRED = (
    "${GEOSTUDIO_VERSION:?GEOSTUDIO_VERSION requis (tag de release, cf. .env.example)}"
)
OWN_IMAGE_RE = re.compile(r"ghcr\.io/[^/]+/(geostudio-[a-z0-9-]+)")


class Reset:
    """Sentinel modélisant `!reset` appliqué à un scalaire nul (`build:
    !reset null`) : la clé est *supprimée* par la fusion Compose — ce n'est
    pas la même chose qu'une clé simplement absente, qui n'affirme rien sur
    l'intention de l'overlay. `build_target()` traite les deux comme
    "pas de build", mais une règle qui a besoin de vérifier que l'overlay
    reset *explicitement* le `build:` du fichier de base (au lieu de ne pas
    en parler du tout) doit pouvoir distinguer les deux — d'où ce sentinel
    plutôt qu'un simple `None`."""

    def __repr__(self):  # pragma: no cover - confort de debug uniquement
        return "<reset>"


RESET = Reset()


class ComposeLoader(yaml.SafeLoader):
    """`docker-compose.prod.yml` utilise les tags de fusion propres à Compose
    (`ports: !reset []`, `build: !reset null`) — `yaml.safe_load` lève un
    ConstructorError dessus. Ces tags disent *comment* fusionner : pour une
    séquence/mapping (`!reset []`, `!override […]`), on résout à la valeur
    nue, aucune règle d'ici n'en dépend. Pour un scalaire nul sous `!reset`
    (`build: !reset null`), on résout au sentinel `RESET` plutôt qu'à la
    chaîne littérale `'null'` — sans quoi `build_target()` verrait un
    contexte de build valide au lieu d'une absence de build."""


def _drop_tag(loader, suffix, node):
    if (
        suffix == "reset"
        and isinstance(node, yaml.nodes.ScalarNode)
        and node.value in ("null", "~", "")
    ):
        return RESET
    if isinstance(node, yaml.nodes.SequenceNode):
        return loader.construct_sequence(node)
    if isinstance(node, yaml.nodes.MappingNode):
        return loader.construct_mapping(node)
    return node.value


ComposeLoader.add_multi_constructor("!", _drop_tag)


def load_yaml(path: pathlib.Path) -> dict:
    return yaml.load(path.read_text(), Loader=ComposeLoader) or {}


def services(path: pathlib.Path) -> dict:
    return load_yaml(path).get("services") or {}


def build_target(service: dict) -> tuple[str, str] | None:
    """(contexte, dockerfile) normalisé, ou None si le service n'a pas de
    `build:` (absent, ou explicitement `!reset` par l'overlay). La forme
    courte (`build: ./core`) et la forme longue (`build: {context,
    dockerfile}`) donnent le même couple."""
    build = service.get("build")
    if build is None or build is RESET:
        return None
    if isinstance(build, str):
        return (build, "Dockerfile")
    return (build.get("context", "."), build.get("dockerfile", "Dockerfile"))


def release_matrix() -> list[dict]:
    return load_yaml(BUILD_AND_PUSH)["jobs"]["build-and-push"]["strategy"]["matrix"]["include"]


def test_build_and_push_matrix_lives_in_the_reusable_workflow():
    """§2 de la spec 2026-09-19 : la matrice des 9 images doit vivre dans un
    SEUL fichier (`_build-and-push.yml`, réutilisable par `release.yml` ET
    par `publish-edge.yml`) — jamais recopiée, sous peine de dériver
    silencieusement entre les deux (classe de bug déjà payée sur ce dépôt,
    cf. CLAUDE.md piège n°2)."""
    assert BUILD_AND_PUSH.exists(), (
        "attendu : .github/workflows/_build-and-push.yml (workflow réutilisable)"
    )
    doc = yaml.safe_load(BUILD_AND_PUSH.read_text())
    # PyYAML résout la clé `on:` non quotée en booléen `True` (YAML 1.1),
    # pas en chaîne "on" — vérifié empiriquement contre release.yml réel
    # (`list(doc.keys())` donne `['name', True, 'jobs']`).
    assert "workflow_call" in doc[True], (
        "_build-and-push.yml doit être déclenchable via `on: workflow_call`"
    )
    matrix = doc["jobs"]["build-and-push"]["strategy"]["matrix"]["include"]
    images = {e["image"] for e in matrix}
    assert images == {
        "geostudio-core",
        "geostudio-shell",
        "geostudio-postgis",
        "geostudio-titiler",
        "geostudio-appexport-standalone",
        "geostudio-export-worker",
        "geostudio-appexport-runtime-builder",
        "geostudio-backup",
        "geostudio-minio",
    }, f"matrice inattendue : {images}"


def test_release_yml_calls_the_reusable_build_workflow():
    """release.yml ne doit plus déclarer la matrice en dur — seulement
    appeler le workflow réutilisable, avec les deux tags historiques
    (le tag poussé + `latest`) et les scans activés."""
    doc = yaml.safe_load(RELEASE.read_text())
    job = doc["jobs"]["build-and-push"]
    assert job.get("uses") == "./.github/workflows/_build-and-push.yml", (
        f"release.yml build-and-push.uses = {job.get('uses')!r}, "
        "attendu './.github/workflows/_build-and-push.yml'"
    )
    assert job["needs"] == ["test-gate", "test-gate-arm64"] or set(job["needs"]) == {
        "test-gate",
        "test-gate-arm64",
    }
    with_inputs = job["with"]
    assert with_inputs["also_tag_latest"] is True
    assert with_inputs["run_scans"] is True


def test_postgis_dockerfile_uses_multiarch_base_with_pgdg_packages():
    """Portage arm64 : `postgis/postgis:16-3.4` est mono-arch amd64 (confirmé
    via `docker manifest inspect` sur ce tag et les tags récents — aucun n'a
    d'arm64). Rebase sur `postgres:16-bookworm` (image officielle, multi-arch)
    + les 4 paquets PGDG installés nous-mêmes — élimine au passage le flake
    `bullseye-security` (Debian 11, dépôt de sécurité au Valid-Until expiré,
    observé le 2026-09-12)."""
    text = POSTGIS_DOCKERFILE.read_text()
    assert "FROM postgres:16-bookworm" in text, (
        "deploy/postgis/Dockerfile doit partir de postgres:16-bookworm "
        "(multi-arch), pas de postgis/postgis:16-3.4 (mono-arch amd64)."
    )
    for package in (
        "postgresql-16-postgis-3",
        "postgresql-16-postgis-3-scripts",
        "postgresql-16-pgvector",
        "postgresql-16-wal2json",
    ):
        assert package in text, f"deploy/postgis/Dockerfile doit installer {package}"
    assert "Check-Valid-Until=false" not in text, (
        "le contournement bullseye-security n'a plus lieu d'être une fois "
        "rebasé sur bookworm-pgdg (dépôt PGDG activement maintenu)."
    )


def test_postgis_dockerfile_restores_the_extension_bootstrap_the_old_base_did():
    """Revue finale de branche du portage arm64 : `postgis/postgis` créait
    l'extension `postgis` dans $POSTGRES_DB au premier démarrage via son
    propre /docker-entrypoint-initdb.d/10_postgis.sh. `postgres:16-bookworm`
    n'a AUCUN script de ce genre — installer les paquets PGDG rend
    l'extension disponible, jamais créée. Sans ce script, tout `docker run`
    nu de cette image (CI core/ogc-conformance, release.yml
    test-gate + test-gate-arm64) démarre avec un
    Postgres nu, pas un PostGIS (confirmé empiriquement :
    `type "geometry" does not exist` sur une image fraîchement construite
    avant ce correctif)."""
    dockerfile_text = POSTGIS_DOCKERFILE.read_text()
    assert "10_postgis.sh" in dockerfile_text and (
        "COPY" in dockerfile_text
    ), (
        "deploy/postgis/Dockerfile doit copier un script d'initialisation "
        "dans /docker-entrypoint-initdb.d/ pour recréer l'extension postgis "
        "au premier démarrage — postgres:16-bookworm n'en fournit aucun."
    )
    assert "/docker-entrypoint-initdb.d/10_postgis.sh" in dockerfile_text, (
        "le script doit être copié dans /docker-entrypoint-initdb.d/, seul "
        "répertoire que l'image officielle postgres exécute automatiquement "
        "contre $POSTGRES_DB au premier démarrage."
    )
    assert POSTGIS_INITDB_SCRIPT.exists(), (
        "deploy/postgis/10_postgis.sh doit exister à côté du Dockerfile."
    )
    script_text = POSTGIS_INITDB_SCRIPT.read_text()
    assert "CREATE EXTENSION IF NOT EXISTS postgis" in script_text, (
        "deploy/postgis/10_postgis.sh doit recréer l'extension postgis "
        "(CREATE EXTENSION IF NOT EXISTS postgis) — c'est exactement ce que "
        "faisait l'ancienne base postgis/postgis automatiquement."
    )


def test_titiler_dockerfile_pins_the_currently_deployed_version():
    """deploy/titiler/Dockerfile rapatrie EXACTEMENT la version consommée
    aujourd'hui (0.18.4) depuis la recette officielle (base
    ghcr.io/vincentsarago/uvicorn-gunicorn) — ce chantier ne monte pas de
    version titiler, il change seulement sa publication (image tierce
    mono-arch -> construite par nous, multi-arch)."""
    text = TITILER_DOCKERFILE.read_text()
    assert "ghcr.io/vincentsarago/uvicorn-gunicorn" in text, (
        "deploy/titiler/Dockerfile doit repartir de la même base que la "
        "recette officielle titiler (multi-arch)."
    )
    for package in (
        "titiler.core==0.18.4",
        "titiler.extensions[cogeo,stac]==0.18.4",
        "titiler.mosaic==0.18.4",
        "titiler.application==0.18.4",
    ):
        assert package in (TITILER_DOCKERFILE.parent / "requirements.in").read_text().splitlines()


def test_minio_dockerfile_builds_from_pinned_agpl_source_not_broken_upstream_recipes():
    """quay.io/minio/minio (401 sur TOUS les tags, sur quay.io ET Docker
    Hub, vérifié le 2026-09-25) est totalement injoignable en pull anonyme
    — la propre distribution binaire de MinIO (dl.min.io) répond aussi 410
    Gone (même rupture que celle déjà rencontrée sur `mc`, cf.
    deploy/backup/Dockerfile). La cible `make docker` de l'amont est
    elle-même cassée : son Dockerfile top-level fait `FROM
    minio/minio:latest` (circulaire — dépend du dépôt verrouillé) et son
    Dockerfile.release télécharge depuis dl.min.io (mort). Seule la cible
    Makefile `build` (un simple `go build` d'un module Go pur, sans
    dépendance à un registre) reste reproductible — c'est elle que ce
    Dockerfile doit reproduire, jamais `make docker`."""
    text = MINIO_DOCKERFILE.read_text()
    assert "github.com/minio/minio" in text, (
        "deploy/minio/Dockerfile doit cloner les sources officielles "
        "(github.com/minio/minio), pas une image binaire tierce."
    )
    assert re.search(r"RELEASE\.\d{4}-\d{2}-\d{2}T\d{2}-\d{2}-\d{2}Z", text), (
        "deploy/minio/Dockerfile doit épingler un tag RELEASE.* précis, "
        "jamais une branche mouvante (main/master/latest)."
    )
    assert "dl.min.io" not in text, (
        "dl.min.io ne sert plus de binaire MinIO exploitable (410 Gone) — "
        "et y repointer a déjà cassé deploy/backup/Dockerfile une première "
        "fois (le remplacement /aistor/ sert une licence Enterprise, pas "
        "AGPL). Ne jamais y revenir."
    )
    assert "FROM minio/minio" not in text, (
        "le Dockerfile top-level de l'amont (FROM minio/minio:latest) est "
        "circulaire : il dépend du dépôt d'image verrouillé que ce "
        "Dockerfile a justement pour but de remplacer."
    )
    assert "-tags kqueue" in text and "go build" in text, (
        "deploy/minio/Dockerfile doit reproduire la cible `build` du "
        "Makefile amont (go build -tags kqueue ...), pas make docker."
    )
    # L'assertion faible `"MINIO_RELEASE=RELEASE" in text` est satisfaite par
    # la seule ligne ARG MINIO_RELEASE=RELEASE.2025-10-15T... (préfixe littéral),
    # donc ne détecterait pas une régression qui supprimerait les deux
    # occurrences réelles du bloc RUN. Vérifier les deux contextes distincts :
    # (1) avant CGO_ENABLED=0 et (2) avant `go run buildscripts/gen-ldflags.go`.
    assert re.search(r"MINIO_RELEASE=RELEASE\s+CGO_ENABLED", text), (
        "le bloc RUN doit positionner MINIO_RELEASE=RELEASE avant CGO_ENABLED "
        "pour que minio --version affiche RELEASE.<tag> (pas DEVELOPMENT.<tag>)"
    )
    assert re.search(r"MINIO_RELEASE=RELEASE\s+go run", text), (
        "le bloc RUN doit positionner MINIO_RELEASE=RELEASE avant "
        "`go run buildscripts/gen-ldflags.go` (le compilateur émet-il le ldflags "
        "avec le préfixe RELEASE? vérifié empiriquement en préparant ce plan)."
    )


def test_every_build_service_has_a_released_image():
    """Tout service construit depuis les sources doit avoir une image
    publiée par la CI de release. Sinon, déployer la capacité exige de
    cloner le dépôt sur l'hôte de production et d'y compiler Chromium ou
    QGIS — ce que l'en-tête de l'overlay prod prétend justement éviter."""
    published = {(e["context"], e["dockerfile"]) for e in release_matrix()}
    missing = {}
    for path in (BASE, PROD, BUILD_OVERLAY):
        for name, service in services(path).items():
            target = build_target(service)
            if target and target not in published:
                missing[f"{path.name}:{name}"] = target
    assert not missing, (
        "services construits depuis les sources sans image publiée dans "
        f"release.yml : {missing}. Ajouter une entrée à la matrice "
        "build-and-push avec exactement ce couple (context, dockerfile)."
    )


def test_every_referenced_ghcr_image_is_released():
    """Miroir de la règle précédente, dans l'autre sens : un service qui
    référence une de nos images GHCR doit la trouver publiée. Sans cette
    règle, remplacer un `build:` par un `image:` (tâche 2) supprimerait le
    contrôle au lieu de le satisfaire."""
    published = {e["image"] for e in release_matrix()}
    missing = {}
    for path in (BASE, PROD):
        for name, service in services(path).items():
            match = OWN_IMAGE_RE.match(service.get("image") or "")
            if match and match.group(1) not in published:
                missing[f"{path.name}:{name}"] = match.group(1)
    assert not missing, f"images GHCR référencées mais jamais publiées : {missing}."


def test_base_and_prod_never_build_and_the_build_overlay_mirrors_base_images():
    """OPS-04 : le compose de base (« Essayer ») et l'overlay de production consomment les
    images publiées ; seule la surcouche de développement construit. Chaque service construit
    par la surcouche existe dans la base avec l'image GHCR de même nom, et réciproquement :
    sinon le `docker compose up` d'un contributeur et celui d'un essai divergent en silence."""
    for path in (BASE, PROD):
        builders = [name for name, svc in services(path).items() if build_target(svc)]
        assert not builders, f"{path.name} construit encore depuis les sources : {builders}"
    own = {}
    for name, svc in services(BASE).items():
        match = OWN_IMAGE_RE.match(svc.get("image") or "")
        if match:
            own[name] = match.group(1)
    overlay = services(BUILD_OVERLAY)
    assert set(overlay) == set(own), sorted(set(overlay) ^ set(own))
    for name, svc in overlay.items():
        assert build_target(svc), f"{name} : la surcouche de dev doit porter un build:"
        assert svc["image"] == f"{own[name]}:local", (name, svc["image"])


# Variables lues par le cœur mais légitimement absentes du compose de ce
# dépôt. Liste fermée : toute variable nouvelle est soit câblée, soit
# ajoutée ici avec sa raison — c'est cette contrainte qui a de la valeur.
ENV_WIRING_EXEMPTIONS = {
    # AUD-192 : dérogation ponctuelle posée à la main sur la commande `alembic downgrade`
    # (jamais en service) — la câbler dans un compose la rendrait permanente.
    "GEOSTUDIO_ALLOW_DESTRUCTIVE_DOWNGRADE",
    # Couture de test : permet de lire des partitions CDC depuis le disque
    # local au lieu de S3 (tests analytiques). Jamais réglée en production.
    "S3_CDC_BUCKET_BASE_URI",
    # Lues par l'image mini-serveur de l'export autoporté (SP-18c), dont le
    # docker-compose est **généré** par build_standalone_bundle_zip et livré
    # dans le zip — pas celui de ce dépôt.
    "APPEXPORT_STANDALONE_DATA_DIR",
    "APPEXPORT_STANDALONE_RUNTIME_DIR",
    # AUD-115/099 : réglages optionnels à défaut sûr (langue fr, plafond SQL 60 s) ;
    # non câblés par défaut, un opérateur les ajoute à `core` s'il veut les changer.
    "CORE_DEFAULT_LOCALE",
    # CORE-06 : lus par app/tile_proxy.py via un nom calculé (invisibles à l'AST jusqu'ici) ;
    # réglages optionnels à défaut sûr, non câblés par défaut.
    "CORE_TILE_PROXY_CACHE_BYTES",
    "CORE_TILE_PROXY_CONCURRENCY",
}


def _string_literal(node: ast.AST) -> str | None:
    """Valeur si `node` est une constante chaîne littérale (`"CORE_FOO"`) —
    None pour tout le reste (f-string, concaténation, appel, nom non
    résolu)."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _module_string_constants(tree: ast.Module) -> dict[str, str]:
    """Résout les affectations de niveau module d'une constante chaîne à un
    nom simple (`_ALLOWLIST_ENV = "CORE_FOO"`) — motif réel de
    `app/pipelines/egress.py`, `app/harvest/egress.py`, `app/alerts/egress.py`.
    Une seule passe sur le corps du module, sans suivi de ré-affectation ni
    de flux de contrôle : une deuxième affectation au même nom plus bas dans
    le fichier écrase la première (comme à l'exécution), une affectation à
    l'intérieur d'une fonction ou d'une classe n'est pas vue."""
    constants: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Name):
                value = _string_literal(node.value)
                if value is not None:
                    constants[target.id] = value
    return constants


def _is_os_attr(node: ast.AST, attr: str) -> bool:
    """Vrai pour `os.<attr>` — reconnaît seulement le nom de module littéral
    `os` (pas un alias d'import comme `import os as o`, pas `getattr(os,
    ...)`)."""
    return (
        isinstance(node, ast.Attribute)
        and node.attr == attr
        and isinstance(node.value, ast.Name)
        and node.value.id == "os"
    )


def _env_key_node(node: ast.AST) -> ast.AST | None:
    """Si `node` est un appel/accès qui lit une variable d'environnement
    (`os.environ.get(KEY, ...)`, `os.getenv(KEY, ...)`, `os.environ[KEY]`),
    renvoie le nœud de la clé — sinon None."""
    if isinstance(node, ast.Call):
        func = node.func
        if _is_os_attr(func, "getenv") and node.args:
            return node.args[0]
        if (
            isinstance(func, ast.Attribute)
            and func.attr == "get"
            and _is_os_attr(func.value, "environ")
            and node.args
        ):
            return node.args[0]
        return None
    # `os.environ[KEY] = …` est une écriture (ex. DLT_USE_JSON forcé par app.pipelines), pas une
    # lecture à câbler ni à déclarer dans Settings.
    if (
        isinstance(node, ast.Subscript)
        and _is_os_attr(node.value, "environ")
        and not isinstance(node.ctx, ast.Store)
    ):
        return node.slice
    return None


def core_env_vars() -> set[str]:
    """Toute variable d'environnement lue par `core/app/`, littéralement
    (`os.environ.get("CORE_FOO")`) ou par indirection via une constante de
    niveau module (`_ALLOWLIST_ENV = "CORE_FOO"` puis
    `os.environ.get(_ALLOWLIST_ENV)`) — motif des trois gardes d'egress SSRF
    (pipelines/harvest/alerts). Parcourt l'AST plutôt qu'une regex : une
    regex sur le texte ne peut pas voir qu'un nom désigne une constante,
    l'AST le peut. Limites assumées, pas couvertes : une valeur calculée
    (f-string, concaténation, retour de fonction), une indirection plus
    profonde qu'un nom simple (attribut d'objet, `getattr`, alias d'import
    de `os`), ou une clé passée par un nom réaffecté ailleurs qu'au niveau
    module. Un futur lecteur ne doit pas sur-faire confiance à cette
    fonction au-delà de ce périmètre."""
    found = set()
    for module in CORE_APP.rglob("*.py"):
        tree = ast.parse(module.read_text())
        constants = _module_string_constants(tree)
        for node in ast.walk(tree):
            key_node = _env_key_node(node)
            if key_node is None:
                continue
            literal = _string_literal(key_node)
            if literal is not None:
                found.add(literal)
            elif isinstance(key_node, ast.Name) and key_node.id in constants:
                found.add(constants[key_node.id])
    from app.settings import env_names

    return found | env_names()


def _wired_env_vars() -> set[str]:
    wired = set()
    for path in (BASE, PROD, *INGRESS.values(), PITR_OVERLAY):
        for service in services(path).values():
            env = service.get("environment") or {}
            if isinstance(env, dict):
                wired |= set(env)
            elif isinstance(env, list):  # forme liste : "VAR=valeur"
                wired |= {item.split("=", 1)[0] for item in env}
            # Sinon (ex. `environment: !reset null` → sentinel RESET,
            # truthy mais non itérable) : traité comme absent plutôt que de
            # lever un TypeError sur `for item in env`.
    return wired


def test_every_core_env_var_is_wired_to_a_service():
    """Une variable lue par le cœur mais absente de l'environnement de tout
    service est un réglage inatteignable : l'opérateur la met dans son .env,
    rien ne change, aucun signal. C'est le mode d'échec de SP-17a, SP-17b,
    tileset3d — et de CORE_ETL_ENABLED, trouvée par cette règle.

    Limite assumée (revue finale SP-21, item 5) : `_wired_env_vars()` fait
    l'union de l'`environment:` de TOUS les services — la règle sait que la
    variable est câblée *quelque part*, jamais sur quel process précis. Elle
    a donc laissé passer `S3_EXPORTS_BUCKET`/`S3_APPEXPORTS_BUCKET`, lues par
    `core` (app/main.py, app/export/routes.py, app/reports/routes.py,
    app/appexport/routes.py) mais câblées jusqu'ici seulement sur
    `worker`/`export-worker`/`appexport-runtime-builder` — sans effet visible
    puisque le défaut applicatif coïncidait avec la valeur du compose, mais
    un accident du même genre que cette règle existe pour éliminer. Un
    lecteur futur ne doit pas sur-interpréter un test vert ici comme « câblé
    sur le bon process » : il faudrait une carte site-de-lecture→service
    pour ça, qui n'existe pas."""
    unwired = core_env_vars() - _wired_env_vars() - ENV_WIRING_EXEMPTIONS
    assert not unwired, (
        f"variables lues par core/app/ et câblées sur aucun service : "
        f"{sorted(unwired)}. Les ajouter à l'`environment` du service qui "
        "les lit, ou à ENV_WIRING_EXEMPTIONS avec la raison écrite."
    )


def compose_substitutions() -> set[str]:
    """Tout nom apparaissant dans une substitution `${VAR}` du compose de
    base ou de l'overlay de production."""
    substitutions = set()
    for path in (BASE, PROD, *INGRESS.values()):
        substitutions |= set(re.findall(r"\$\{([A-Z0-9_]+)", path.read_text()))
    return substitutions


def documented_env_vars(include_commented: bool = True) -> set[str]:
    """Noms de variable présents dans .env.example. Par défaut (
    `include_commented=True`), voit aussi les lignes commentées
    (`#S3_CDC_BUCKET=…`) — la convention établie tâche 4 pour « découvrable,
    pas réglable ». `include_commented=False` ne renvoie que les lignes
    ACTIVES (`VAR=valeur`, sans `#` en tête) : celles qu'un opérateur lira
    comme un réglage possible."""
    pattern = r"^#?\s*([A-Z0-9_]+)=" if include_commented else r"^([A-Z0-9_]+)="
    return set(re.findall(pattern, ENV_EXAMPLE.read_text(), re.MULTILINE))


def test_every_compose_substitution_is_documented():
    """Toute valeur que l'opérateur doit fournir (`${VAR}`) doit être
    découvrable dans .env.example. La règle ne porte QUE sur les
    substitutions : les valeurs dérivées calculées dans le compose
    (DATABASE_URL, OTEL_*) n'ont rien à y faire — les y mettre inviterait à
    les régler à la main."""
    undocumented = compose_substitutions() - documented_env_vars()
    assert not undocumented, (
        f"substitutions de compose absentes de .env.example : {sorted(undocumented)}."
    )


# Lues par le seul mini-serveur de l'export autoporté (image séparée, compose généré) : hors de
# app.settings, documentées par build_standalone_bundle_zip.
STANDALONE_ONLY_ENV_VARS = {"APPEXPORT_STANDALONE_DATA_DIR", "APPEXPORT_STANDALONE_RUNTIME_DIR"}


def test_every_env_var_read_is_declared_in_settings_and_documented():
    """CORE-06 : toute variable lue par core/app/ est un champ d'app.settings.Settings, et chaque
    champ apparaît dans .env.example (ligne active ou commentée `#VAR=`)."""
    from app.settings import env_names

    undeclared = core_env_vars() - env_names() - STANDALONE_ONLY_ENV_VARS
    assert not undeclared, f"variables lues mais absentes de Settings : {sorted(undeclared)}"
    undocumented = env_names() - documented_env_vars()
    assert not undocumented, (
        f"champs de Settings absents de .env.example : {sorted(undocumented)} — ajouter une "
        "ligne (commentée `#VAR=valeur` si elle est posée par le compose)."
    )


# Noms activement documentés dans .env.example (donc, aux yeux d'un
# opérateur, réglables) mais légitimement substitués nulle part dans aucun
# des deux compose. Liste fermée, comme ENV_WIRING_EXEMPTIONS/
# BACKUP_EXCLUDED_BUCKETS ci-dessus : une nouvelle entrée est une décision
# écrite, jamais un oubli qui se glisse en silence.
# Vide depuis SP-45 (GAP-41) : MARTIN_SECRET, seule occupante depuis SP-21,
# a été retirée des 3 emplacements (bootstrap-env.sh, .env.example, ici)
# plutôt que câblée — l'accès à Martin est déjà protégé par
# admin-auth@docker (forwardAuth Traefik), une seconde protection par
# secret partagé aurait été redondante. Le mécanisme reste déclaré, pas
# retiré : point d'extension pour une future dérive de même classe (nom
# documenté, jamais consommé).
# GEOSTUDIO_SIZE (OPS-12) : lue par scripts/install.sh, qui écrit les plafonds du préréglage ;
# aucun service compose ne la consomme.
DOCUMENTED_BUT_UNWIRED_EXEMPTIONS: set[str] = {"GEOSTUDIO_SIZE"}


def test_every_documented_env_var_is_wired_or_declared_inert():
    """Sens inverse de la règle précédente (revue finale SP-21, item 3) :
    `test_every_compose_substitution_is_documented` ne vérifie que
    ${VAR} ⇒ documenté. Rien ne vérifiait documenté ⇒
    substitué-ou-explicitement-inerte — la direction qui compte pour
    l'illusion « documenté donc câblé » (le nom existe dans .env.example,
    donc l'opérateur croit pouvoir le régler).

    Deux des six instances de la classe de bug que ce fichier existe pour
    arrêter ont exactement cette forme (un nom actif de .env.example
    substitué nulle part) plutôt que la forme « câblé sur le mauvais
    service » des autres : `CORE_ETL_ENABLED` (la découverte fondatrice qui
    a fait naître ce fichier de tests) et les identifiants/buckets S3 +
    `MARTIN_SECRET` corrigés par l'item 2 de cette même revue finale (7 noms
    passés en ligne commentée, 1 exempté ci-dessus). Sans cette règle,
    chacune de ces découvertes restait un jugement humain non outillé,
    aussi reproductible à l'identique par le prochain bucket ou identifiant
    documenté par erreur comme réglable.

    Une ligne commentée (`#S3_CDC_BUCKET=…`) n'est PAS une ligne active :
    `documented_env_vars(include_commented=False)` ne la voit pas, donc le
    correctif de l'item 2 (commenter ces lignes) satisfait cette règle au
    lieu d'avoir besoin d'une exemption — c'est précisément la distinction
    que `DOCUMENTED_BUT_UNWIRED_EXEMPTIONS` n'a pas besoin de porter pour
    elles."""
    active = documented_env_vars(include_commented=False)
    unwired = active - compose_substitutions() - DOCUMENTED_BUT_UNWIRED_EXEMPTIONS
    assert not unwired, (
        f"noms actifs (non commentés) de .env.example jamais substitués "
        f"dans un compose : {sorted(unwired)}. Soit ce nom doit être câblé "
        "(`${...}` dans docker-compose.yml/.prod.yml), soit il est "
        "légitimement inerte et doit passer en ligne commentée "
        "(`#VAR=valeur`, convention tâche 4) ou rejoindre "
        "DOCUMENTED_BUT_UNWIRED_EXEMPTIONS avec sa raison écrite."
    )


def test_martin_secret_is_fully_removed():
    """GAP-41 : MARTIN_SECRET était générée par bootstrap-env.sh et
    documentée dans .env.example sans jamais être consommée par le service
    martin (docker-compose.yml) — dérive connue depuis SP-1d3, jamais
    corrigée avant ce test. Retirée plutôt que câblée : l'accès à Martin
    est déjà protégé par admin-auth@docker (forwardAuth Traefik), une
    seconde protection par secret partagé serait redondante et n'aurait
    jamais rien protégé de plus (spec SP-45 §2)."""
    assert "MARTIN_SECRET" not in ENV_EXAMPLE.read_text()
    assert "MARTIN_SECRET" not in BOOTSTRAP_ENV_SH.read_text()
    assert "MARTIN_SECRET" not in DOCUMENTED_BUT_UNWIRED_EXEMPTIONS


def _resolve_effective_value(raw: str, var: str) -> str:
    """Valeur que le service `core` recevrait pour `var` si aucune variable
    d'environnement n'était positionnée (aucun `.env` fourni) — c'est-à-dire
    la valeur *résolue*, pas seulement la syntaxe de substitution.

    Gère `${VAR}`/`${VAR:-défaut}` (résout au défaut, `""` s'il n'y en a
    pas) ET le cas où la valeur est écrite en dur dans le compose sans
    passer par aucune substitution (`CORE_ENV: development` littéral) — un
    grep ciblant uniquement `${VAR:-...}` laisserait passer ce second cas en
    silence. Revue finale SP-26 round 2 (M1) : c'est exactement cette
    seconde forme de régression que l'ancienne version de ce test (basée sur
    `_substitution_default`, qui ne reconnaissait que `${VAR:-...}`) ne
    pouvait pas attraper — un `CORE_ENV: development` codé en dur aurait
    fait retourner `None` à l'ancien extracteur, et `None != "development"`
    passait le test."""
    match = re.fullmatch(rf"\$\{{{var}(:-(?P<default>[^}}]*))?\}}", raw)
    if match:
        return match.group("default") or ""
    return raw


def test_core_env_default_cannot_silently_satisfy_the_mock_mode_guard():
    """Revue finale SP-26 (I2) : le service `core` de docker-compose.yml
    câblait CORE_AUTH_MODE avec un défaut "mock" ET CORE_ENV avec un défaut
    "development" — quiconque démarre ce fichier sans `.env` obtenait donc
    les deux par défaut, et la garde de démarrage
    core/app/auth/dependency.py::reject_mock_outside_development() (qui ne
    refuse `mock` que si CORE_ENV != "development") ne se déclenchait
    jamais, exactement le déploiement qu'elle existe pour attraper. Épingle
    que CORE_ENV ne résout plus à une valeur qui satisfasse la garde tant
    que CORE_AUTH_MODE peut par défaut valoir "mock" — le flux documenté
    (.env.example -> scripts/bootstrap-env.sh -> .env) reste inchangé, lui,
    puisqu'il fixe CORE_ENV=development explicitement dans le `.env`
    généré, jamais via ce défaut de compose.

    Assertion sur la valeur RÉSOLUE (`_resolve_effective_value`), pas
    seulement sur la syntaxe `${CORE_ENV:-...}` — sans quoi un
    `CORE_ENV: development` codé en dur directement dans docker-compose.yml
    (au lieu d'une substitution) rouvrirait exactement le défaut d'origine
    sans faire échouer ce test (M1, revue finale SP-26 round 2)."""
    core_env = services(BASE)["core"]["environment"]
    auth_mode_raw = core_env["CORE_AUTH_MODE"]
    env_raw = core_env["CORE_ENV"]
    auth_mode_effective = _resolve_effective_value(auth_mode_raw, "CORE_AUTH_MODE")
    env_effective = _resolve_effective_value(env_raw, "CORE_ENV")
    assert auth_mode_effective == "mock", (
        f"ce test suppose CORE_AUTH_MODE résolu à 'mock' (raw={auth_mode_raw!r}) "
        "pour que le scénario testé (aucun .env fourni) soit réel."
    )
    assert env_effective != "development", (
        "CORE_ENV résout à 'development' pour le service `core` quand aucun "
        ".env n'est fourni (que ce soit via un défaut de substitution "
        "${CORE_ENV:-...} ou une valeur littérale codée en dur) : combiné au "
        "défaut 'mock' de CORE_AUTH_MODE ci-dessus, ceci désarme "
        "silencieusement reject_mock_outside_development()."
    )


def test_every_service_validating_settings_receives_core_env():
    """CORE-06 : un process qui charge app.jobs/app.main/app.cdc.main valide Settings au démarrage
    (`reject_example_values`). Sans CORE_ENV il se croit « hors développement » et refuse les
    valeurs d'exemple que `core` accepte — boucle de redémarrage sur une stack de dev."""
    entry_points = ("app.jobs", "app.main", "app.cdc.main", "scripts.run_worker")  # run_worker -> app.jobs
    checked = []
    for name, svc in services(BASE).items():
        command = svc.get("command")
        command = " ".join(command) if isinstance(command, list) else str(command or "")
        if any(point in command for point in entry_points):
            checked.append(name)
            assert "CORE_ENV" in (svc.get("environment") or {}), (
                f"le service `{name}` valide Settings mais ne reçoit pas CORE_ENV"
            )
    assert {"core", "worker", "export-worker", "cdc-worker"} <= set(checked)


def test_ows_flag_is_wired_to_core_and_on_by_default():
    """ARC-11 / ADR 0018 : CORE_OWS_ENABLED est câblée sur `core` (qui monte les
    routes WFS/Tiles) et la valeur RÉSOLUE sans .env est « true » : services OGC en
    lecture actifs par défaut (ADR 0033, piège n°2, par valeur)."""
    raw = services(BASE)["core"]["environment"]["CORE_OWS_ENABLED"]
    assert _resolve_effective_value(raw, "CORE_OWS_ENABLED") == "true"


def test_wms_flag_is_wired_to_core_and_on_by_default():
    """ARC-20 / ADR 0020 : CORE_OWS_WMS_ENABLED est câblée sur `core` et la valeur
    RÉSOLUE sans .env est « true » (ADR 0033, piège n°2, par valeur)."""
    raw = services(BASE)["core"]["environment"]["CORE_OWS_WMS_ENABLED"]
    assert _resolve_effective_value(raw, "CORE_OWS_WMS_ENABLED") == "true"


def test_public_submit_pow_is_required_by_default_and_wired():
    """C3 (décision 2026-10-23) : la preuve de travail de la soumission publique est exigée
    par défaut — valeur RÉSOLUE du compose sans .env = « 0 » (jamais « 1 »), nom documenté
    dans .env.example et présent dans les valeurs du chart Helm (piège n°2)."""
    raw = services(BASE)["core"]["environment"]["CORE_PUBLIC_SUBMIT_POW_DISABLED"]
    assert _resolve_effective_value(raw, "CORE_PUBLIC_SUBMIT_POW_DISABLED") == "0"
    assert "CORE_PUBLIC_SUBMIT_POW_DISABLED" in documented_env_vars(include_commented=False)
    values = (REPO / "deploy/helm/geostudio/values.yaml").read_text()
    assert 'CORE_PUBLIC_SUBMIT_POW_DISABLED: "0"' in values


def test_lake_snapshot_is_on_by_default():
    """AUD-013 : sans snapshot, la lecture du lac retombe sur la fenêtre complète (lente)."""
    raw = services(BASE)["worker"]["environment"]["CORE_LAKE_SNAPSHOT_ENABLED"]
    assert _resolve_effective_value(raw, "CORE_LAKE_SNAPSHOT_ENABLED") == "true"


def test_worker_has_a_resolved_memory_limit():
    """REV-275 (d) : borner la mémoire du PROCESS worker (t03b-008 ne borne que
    l'écrivain). Vérifie la valeur RÉSOLUE sans `.env` (piège n°2 : une
    substitution déclarée mais jamais appliquée ne prouve rien) ET que le nom
    est documenté pour l'opérateur."""
    raw = services(BASE)["worker"].get("mem_limit")
    assert raw is not None, "service `worker` sans mem_limit"
    assert _resolve_effective_value(str(raw), "WORKER_MEM_LIMIT") == "1024m"
    assert "WORKER_MEM_LIMIT" in documented_env_vars(include_commented=False)


# AUD-031/184 puis OPS-12 : bornes par défaut taillées pour la VM de référence (8 Go / 40 Go).
MEM_LIMITS = {
    "postgis": ("PG_MEM_LIMIT", "1280m"),
    "core": ("CORE_MEM_LIMIT", "1024m"),
    "worker": ("WORKER_MEM_LIMIT", "1024m"),
    "etl-worker": ("ETL_WORKER_MEM_LIMIT", "1536m"),
    "export-worker": ("EXPORT_WORKER_MEM_LIMIT", "1g"),
    "cdc-worker": ("CDC_WORKER_MEM_LIMIT", "640m"),
    "keycloak": ("KEYCLOAK_MEM_LIMIT", "1024m"),
    "minio": ("MINIO_MEM_LIMIT", "384m"),
    "titiler": ("TITILER_MEM_LIMIT", "1g"),
}


@pytest.mark.parametrize("service", sorted(MEM_LIMITS))
def test_long_running_services_have_a_resolved_documented_memory_limit(service):
    """AUD-184 : seul `worker` était borné ; un OOM ailleurs (core sur un
    zonal-stats, Keycloak, postgis) pouvait faire tuer n'importe quel process
    de l'hôte. Valeur RÉSOLUE sans `.env` + nom documenté (piège n°2)."""
    var, default = MEM_LIMITS[service]
    raw = services(BASE)[service].get("mem_limit")
    assert raw is not None, f"service `{service}` sans mem_limit"
    assert _resolve_effective_value(str(raw), var) == default
    assert var in documented_env_vars(include_commented=False)


def test_postgis_memory_settings_are_tunable_and_fit_its_limit():
    """AUD-031 : shared_buffers=2GB/effective_cache_size=6GB en dur sur une
    VM de 8 Go partagée par toute la stack. Réglables, défauts sous la borne."""
    cmd = str(services(BASE)["postgis"]["command"])
    for flag, var in (
        ("shared_buffers", "PG_SHARED_BUFFERS"),
        ("effective_cache_size", "PG_EFFECTIVE_CACHE_SIZE"),
        ("max_connections", "PG_MAX_CONNECTIONS"),
        ("work_mem", "PG_WORK_MEM"),
        ("max_parallel_workers_per_gather", "PG_MAX_PARALLEL_WORKERS_PER_GATHER"),
    ):
        assert f"-c {flag}=${{{var}:-" in cmd, flag
        assert var in documented_env_vars(include_commented=False), var
    assert "${PG_SHARED_BUFFERS:-384MB}" in cmd
    # Revue finale SP-L3 (I3) : 64MB × 4 parallèles sous une borne de 2g.
    assert "${PG_WORK_MEM:-16MB}" in cmd
    assert "${PG_MAX_PARALLEL_WORKERS_PER_GATHER:-2}" in cmd


def test_postgis_bounds_the_wal_a_replication_slot_can_retain():
    """AUD-012 : sans max_slot_wal_keep_size, un cdc-worker arrêté retient le WAL sans
    limite jusqu'à saturer pg-data. Valeur RÉSOLUE sans .env (piège n°2) + documentée."""
    cmd = str(services(BASE)["postgis"]["command"])
    match = re.search(r"-c max_slot_wal_keep_size=(\S+)", cmd)
    assert match, "postgis sans max_slot_wal_keep_size"
    assert _resolve_effective_value(match.group(1), "PG_MAX_SLOT_WAL_KEEP_SIZE") == "4GB"
    assert "PG_MAX_SLOT_WAL_KEEP_SIZE" in documented_env_vars(include_commented=False)


# Source unique des préréglages (OPS-12/X1-bis) : lue aussi par scripts/install.sh.
SIZING_PRESETS = REPO / "deploy/sizing/presets.env"


def _preset(name: str) -> dict[str, str]:
    out = {}
    for line in SIZING_PRESETS.read_text().splitlines():
        if line.startswith(f"{name}."):
            key, value = line[len(name) + 1 :].split("=", 1)
            out[key] = value
    return out


def test_mini_preset_is_what_compose_and_env_example_ship():
    """Le préréglage par défaut (mini) = défauts du compose = valeurs de .env.example (copié par
    bootstrap-env.sh) : trois lieux, une seule table."""
    env = dict(re.findall(r"^([A-Z0-9_]+)=(.*)$", ENV_EXAMPLE.read_text(), re.MULTILINE))
    assert env["GEOSTUDIO_SIZE"] == "mini"
    for key, value in _preset("mini").items():
        if key != "BUDGET_MIB" and not key.endswith("_CPUS"):  # CPUS : lignes commentées
            assert env.get(key) == value, f".env.example {key}={env.get(key)} ≠ mini {value}"
    for name, svc in services(BASE).items():
        cpus = str(svc.get("cpus", ""))
        var = re.search(r"\$\{(\w+_CPUS):-", cpus)
        if var and var.group(1) in _preset("mini"):
            assert _resolve_effective_value(cpus, var.group(1)) == _preset("mini")[var.group(1)]
    for name, (var, default) in MEM_LIMITS.items():
        if name in DEFAULT_SERVICES:
            assert _preset("mini")[var] == default, var


@pytest.mark.parametrize("size", ["mini", "standard"])
def test_default_memory_limits_fit_the_reference_vm(size):
    """OPS-12 : la somme des plafonds du préréglage pour les services lancés SANS profil (etl-worker
    compris, X1) tient dans la VM du préréglage (mini : 8 Go ; standard : 16 Go)."""
    preset = _preset(size)
    total = 0
    for name in sorted(DEFAULT_SERVICES & set(MEM_LIMITS)):
        total += _bytes(preset[MEM_LIMITS[name][0]])
    budget = int(preset["BUDGET_MIB"])
    assert total <= budget * 2**20, f"{size}: {total / 2**20:.0f} Mio > budget {budget}"


def test_cdc_wal_alert_fires_before_the_slot_is_invalidated():
    """OPS-12 : à 4 Go retenus, Postgres invalide le slot (le lac perd des changements) ;
    l'alerte doit sonner avant ce plafond."""
    cmd = str(services(BASE)["postgis"]["command"])
    cap = _bytes(_resolve_effective_value(
        re.search(r"-c max_slot_wal_keep_size=(\S+)", cmd).group(1), "PG_MAX_SLOT_WAL_KEEP_SIZE"))
    rule = _alert_rules()["ops-cdc-slot-wal"]
    threshold = next(d for d in rule["data"] if d["refId"] == "B")["model"]["conditions"][0][
        "evaluator"]["params"][0]
    assert threshold < cap, (threshold, cap)


_UNITS = {"k": 2**10, "kb": 2**10, "m": 2**20, "mb": 2**20, "g": 2**30, "gb": 2**30}


def _bytes(size: str) -> int:
    m = re.fullmatch(r"(\d+)\s*([a-z]*)", size.strip().lower())
    assert m, size
    return int(m.group(1)) * _UNITS.get(m.group(2), 1)


@pytest.mark.parametrize("service", ["core", "worker"])
def test_duckdb_memory_limit_is_well_below_the_container_limit(service):
    """Revue finale SP-L3 (I2) : DuckDB à 2GB par connexion sous un core borné à
    1536m = OOM du conteneur avant que DuckDB ne déborde sur disque. Défaut
    compose ET valeur de .env.example (copiée par bootstrap-env) ≤ moitié."""
    svc = services(BASE)[service]
    var, _ = MEM_LIMITS[service]
    duck = _resolve_effective_value(
        str(svc["environment"]["CORE_DUCKDB_MEMORY_LIMIT"]), "CORE_DUCKDB_MEMORY_LIMIT"
    )
    limit = _resolve_effective_value(str(svc["mem_limit"]), var)
    assert _bytes(duck) * 2 <= _bytes(limit), (duck, limit)
    env = dict(re.findall(r"^([A-Z0-9_]+)=(.*)$", ENV_EXAMPLE.read_text(), re.MULTILINE))
    assert _bytes(env["CORE_DUCKDB_MEMORY_LIMIT"]) * 2 <= _bytes(env[var])


def test_cdc_worker_is_bounded_by_default_and_titiler_concurrency_is_pinned():
    """Revue finale SP-L3 (C1/I1) puis AUD-184. cdc-worker : plafond par défaut 640m
    (wal2json v2 : une ligne par message, backfill en flux). titiler : gunicorn = 1 worker par cœur de l'hôte sans WEB_CONCURRENCY."""
    assert _resolve_effective_value(
        str(services(BASE)["cdc-worker"]["mem_limit"]), "CDC_WORKER_MEM_LIMIT"
    ) == "640m"
    env = services(BASE)["titiler"]["environment"]
    assert _resolve_effective_value(str(env["WEB_CONCURRENCY"]), "TITILER_WEB_CONCURRENCY") == "2"
    assert "GDAL_CACHEMAX" in env
    for var in ("TITILER_WEB_CONCURRENCY", "TITILER_GDAL_CACHEMAX"):
        assert var in documented_env_vars(include_commented=False), var


PIDS_DEFAULTS = {"postgis": "1024", "core": "1024", "worker": "1024", "etl-worker": "1024",
                 "export-worker": "2048",
                 "cdc-worker": "512", "keycloak": "1024", "minio": "1024", "titiler": "512"}


@pytest.mark.parametrize("service", sorted(MEM_LIMITS))
def test_long_running_services_have_documented_cpu_and_pids_limits(service):
    """REV-385 (AUD-184) : mémoire seule ne borne ni un fork bomb ni la saturation CPU.
    `cpus` et `pids_limit` à valeur RÉSOLUE sans `.env` + noms documentés (piège n°2)."""
    svc = services(BASE)[service]
    prefix = MEM_LIMITS[service][0].removesuffix("_MEM_LIMIT")
    assert svc.get("cpus") is not None, f"service `{service}` sans cpus"
    assert float(_resolve_effective_value(str(svc["cpus"]), f"{prefix}_CPUS")) > 0
    assert svc.get("pids_limit") is not None, f"service `{service}` sans pids_limit"
    pids = _resolve_effective_value(str(svc["pids_limit"]), f"{prefix}_PIDS_LIMIT")
    assert pids == PIDS_DEFAULTS[service]
    for var in (f"{prefix}_CPUS", f"{prefix}_PIDS_LIMIT"):
        assert var in documented_env_vars(include_commented=True), var


OTEL_ENTRYPOINTS = ("app.main", "app.jobs", "app.cdc", "scripts.run_worker")  # run_worker importe app.jobs


def test_every_otel_process_exports_telemetry():
    """AUD-037 : export-worker appelle observability.setup() (via app.jobs) mais
    ne recevait ni endpoint ni nom de service — aucune trace, aucune métrique.
    Tout service dont le process importe app.main/app.jobs/app.cdc doit porter
    l'endpoint, un nom geostudio-<service> et la version (AUD-040)."""
    checked = []
    for name, svc in services(BASE).items():
        cmd = svc.get("command")
        cmd = " ".join(cmd) if isinstance(cmd, list) else str(cmd or "")
        if not any(ep in cmd for ep in OTEL_ENTRYPOINTS):
            continue
        env = svc.get("environment") or {}
        assert env.get("OTEL_EXPORTER_OTLP_ENDPOINT") == "${OTEL_EXPORTER_OTLP_ENDPOINT:-}", name
        assert env.get("OTEL_SERVICE_NAME") == f"geostudio-{name}", name
        # Revue finale SP-L3 (M4) : le fichier de base construit depuis les sources ;
        # le GEOSTUDIO_VERSION de .env (tag de release copié par bootstrap-env) y
        # ferait annoncer v0.1.0 et épinglerait les bundles autoportés dessus.
        assert "GEOSTUDIO_VERSION" not in env, name
        prod_env = services(PROD)[name].get("environment") or {}
        assert prod_env.get("GEOSTUDIO_VERSION") == GEOSTUDIO_VERSION_REQUIRED, name
        checked.append(name)
    assert {"core", "worker", "etl-worker", "export-worker", "cdc-worker"} <= set(checked), checked


def test_otel_lgtm_data_is_persisted():
    """AUD-038 : Prometheus/Loki/Tempo/Grafana écrivent sous /data dans
    l'image ; sans volume nommé, chaque redéploiement efface l'historique."""
    base = load_yaml(BASE)
    assert "otel-lgtm-data:/data" in base["services"]["otel-lgtm"]["volumes"]
    assert "otel-lgtm-data" in base["volumes"]


def test_sh_c_commands_have_no_orphan_option_line():
    """j05b-006 : `command: >` + `sh -c "… worker -c 4\\n -q file1,file2"` — la
    ligne plus indentée garde son saut de ligne (scalaire plié YAML) : le shell
    termine alors la commande avant `-q`, qui ne s'exécute jamais (« -q: not
    found », masqué car le worker bloque). Le worker écoutait TOUTES les files,
    `export` comprise, et volait les jobs de rendu sans CORE_EXPORT_TOKEN_SECRET
    (KeyError opaque). Un script `sh -c` ne doit jamais avoir de ligne qui
    commence par une option."""
    offenders = []
    for name, svc in services(BASE).items():
        cmd = svc.get("command")
        if not isinstance(cmd, str):
            continue
        argv = shlex.split(cmd)
        if argv[:2] != ["sh", "-c"] or len(argv) < 3:
            continue
        for line in argv[2].splitlines()[1:]:
            if line.strip().startswith("-"):
                offenders.append(f"{name}: {line.strip()!r}")
    assert not offenders, offenders


def test_worker_listens_on_explicit_queues_without_export():
    """La file `export` appartient à `export-worker` (Playwright, jeton d'export) :
    le worker générique doit lister ses files avec `-q` sur la MÊME ligne shell."""
    argv = shlex.split(services(BASE)["worker"]["command"])
    script = argv[2]
    line = next(ln for ln in script.splitlines() if "scripts.run_worker" in ln)
    assert re.search(r"\s-q\s+\S+", line), line
    queues = re.search(r"\s-q\s+(\S+)", line).group(1).split(",")  # type: ignore[union-attr]
    assert "export" not in queues


CI = REPO / ".github/workflows/ci.yml"


def _postgres_run_flags(workflow: pathlib.Path, job: str) -> set[str]:
    """Flags `-c cle=valeur` passés à l'image Postgres par l'étape « Start
    Postgres » d'un job donné. Lit le `run:` de l'étape plutôt que d'exécuter
    quoi que ce soit — même parti que le reste du fichier."""
    doc = yaml.safe_load(workflow.read_text())
    steps = doc["jobs"][job]["steps"]
    scripts = [st.get("run", "") for st in steps if st.get("name") == "Start Postgres"]
    assert scripts, f"{workflow.name}: le job {job} n'a plus d'étape « Start Postgres »"
    flags = set()
    for script in scripts:
        flags |= set(re.findall(r"-c\s+([A-Za-z0-9_]+=[^\s\\]+)", script))
    return flags


def test_release_gate_starts_postgres_like_ci():
    """La porte de test de `release.yml` doit démarrer Postgres avec au moins
    les réglages du job `core` de `ci.yml`. Sinon la CI est verte et la
    release échoue — ou, pire, passe en n'exécutant pas les mêmes tests.

    Écrite en réaction à un échec réel : le tag `v0.1.0` a échoué sur
    `logical decoding requires wal_level >= logical`, deux tests
    `@pytest.mark.postgis` du consommateur CDC (SP-11) que `ci.yml` exécute et
    que cette porte n'exécutait pas, faute des flags. La dérive était
    invisible parce que la dernière release taguée (`v0.1.0-rc1`, 2026-07-15)
    précède ces tests : la porte ne les avait jamais rencontrés. C'est la
    forme « chemin de release jamais exercé » de la classe de bug que ce
    fichier existe pour arrêter, un cran au-dessus du compose."""
    ci_flags = _postgres_run_flags(CI, "core-tests")
    release_flags = _postgres_run_flags(RELEASE, "test-gate")
    missing = ci_flags - release_flags
    assert not missing, (
        f"release.yml (test-gate) démarre Postgres sans les réglages que "
        f"ci.yml (core) lui donne : {sorted(missing)}. La porte de release "
        "n'exécute donc pas les mêmes tests que la CI."
    )


def test_release_matrix_declares_multiarch_platforms_for_every_image():
    """Portage arm64 : chaque entrée de la matrice build-and-push doit
    déclarer `platforms: linux/amd64,linux/arm64`. Sans ce garde-fou, un
    futur ajout d'entrée de matrice pourrait silencieusement omettre
    `platforms:` (docker/build-push-action retombe alors sur l'arch native
    du runner seule, amd64). L'ancienne exception mono-arch
    (`geostudio-qgis-worker`, base qgis/qgis:release-3_34) a disparu avec
    le retrait du sidecar QGIS — plus aucune image de la matrice n'est
    mono-arch."""
    matrix = release_matrix()
    missing = [e["image"] for e in matrix if not e.get("platforms")]
    assert not missing, f"entrées de matrice sans `platforms:` : {missing}"
    by_image = {e["image"]: e["platforms"] for e in matrix}
    not_multiarch = {
        img: plats for img, plats in by_image.items() if plats != "linux/amd64,linux/arm64"
    }
    assert not not_multiarch, f"entrées non multi-arch : {not_multiarch}"


def test_build_and_push_needs_both_test_gates():
    """`build-and-push` ne doit publier qu'après le succès des DEUX portes de
    test — amd64 (`test-gate`) ET arm64 (`test-gate-arm64`, ce chantier).
    Sans ceci, une image cassée sur arm64 (postgis/titiler) pourrait être
    publiée dès que la seule porte amd64 est verte."""
    doc = yaml.safe_load(RELEASE.read_text())
    needs = doc["jobs"]["build-and-push"]["needs"]
    needed = {needs} if isinstance(needs, str) else set(needs)
    assert needed == {"test-gate", "test-gate-arm64"}, (
        f"build-and-push.needs = {needs!r}, attendu test-gate ET test-gate-arm64"
    )


def test_release_gate_arm64_runs_on_native_arm_runner():
    """`test-gate-arm64` doit tourner sur `ubuntu-24.04-arm` (runner GitHub
    natif, gratuit pour les dépôts publics) — jamais sous émulation QEMU,
    qui ne prouverait rien de fiable sur le comportement réel de
    Postgres/PostGIS (temporisations, I/O). Vérifie aussi la présence d'une
    fumée titiler (`/healthz`) sur ce même job."""
    doc = yaml.safe_load(RELEASE.read_text())
    job = doc["jobs"].get("test-gate-arm64")
    assert job is not None, "release.yml n'a plus de job `test-gate-arm64`"
    assert job.get("runs-on") == "ubuntu-24.04-arm", (
        f"test-gate-arm64 tourne sur {job.get('runs-on')!r}, attendu "
        "'ubuntu-24.04-arm' (runner natif)."
    )
    runs = " ".join(st.get("run", "") for st in job["steps"])
    assert "healthz" in runs, (
        "test-gate-arm64 n'a plus de fumée titiler (aucune étape n'appelle "
        "/healthz)."
    )


def test_release_gate_arm64_starts_postgres_like_ci():
    """Miroir arm64 de `test_release_gate_starts_postgres_like_ci` : la
    porte arm64 doit démarrer Postgres avec au moins les réglages du job
    `core` de ci.yml, pour la même raison (sinon elle n'exécute pas les
    mêmes tests que la CI amd64)."""
    ci_flags = _postgres_run_flags(CI, "core-tests")
    release_flags = _postgres_run_flags(RELEASE, "test-gate-arm64")
    missing = ci_flags - release_flags
    assert not missing, (
        "release.yml (test-gate-arm64) démarre Postgres sans les réglages "
        f"que ci.yml (core) lui donne : {sorted(missing)}."
    )


def test_release_gate_arm64_smoke_tests_minio_health():
    """Miroir de test_release_gate_arm64_runs_on_native_arm_runner pour
    minio : le binaire recompilé (Task 1, deploy/minio/Dockerfile) doit
    démarrer réellement sur du matériel arm64 natif, pas seulement passer
    docker buildx sous QEMU."""
    doc = yaml.safe_load(RELEASE.read_text())
    job = doc["jobs"]["test-gate-arm64"]
    runs = " ".join(st.get("run", "") for st in job["steps"])
    assert "deploy/minio" in runs, (
        "test-gate-arm64 doit builder ./deploy/minio (aucune étape ne le "
        "référence)."
    )
    assert "minio/health/live" in runs, (
        "test-gate-arm64 n'a pas de fumée minio (aucune étape n'appelle "
        "/minio/health/live)."
    )


# Buckets volontairement hors sauvegarde, avec la raison. `exports` et
# `appexports` ne contiennent que des artefacts régénérables : un PDF de
# rapport ou un bundle d'app se re-demande en un clic.
BACKUP_EXCLUDED_BUCKETS = {
    "S3_EXPORTS_BUCKET",
    "S3_APPEXPORTS_BUCKET",
    # AUD-092/121 : journal d'effacement RGPD, volontairement HORS sauvegarde — restaurer une
    # base ancienne ne doit pas rétrograder le journal qui sert à rejouer les effacements
    # postérieurs à cette sauvegarde (cf. app/compliance/replay.py).
    "S3_COMPLIANCE_BUCKET",
}


def test_backup_covers_every_bucket_the_core_uses():
    """Un bucket utilisé par le cœur et absent de la sauvegarde produit le
    pire mode d'échec possible : après restauration, l'item réapparaît
    intact en pointant sur une clé S3 disparue — cassé pour toujours, sans
    erreur au moment de la restauration. Le cas réel est `tileset3d` : un
    tileset uploadé est un objet S3 jamais extrait, sans autre copie."""
    used = {v for v in core_env_vars() if v.startswith("S3_") and v.endswith("_BUCKET")}
    mirrored = set(re.findall(r"\$\{(S3_[A-Z0-9_]*_BUCKET)", BUCKETS_SH.read_text()))
    missing = used - mirrored - BACKUP_EXCLUDED_BUCKETS
    assert not missing, (
        f"buckets utilisés par le cœur et jamais sauvegardés : {sorted(missing)}. "
        "Les ajouter à la boucle de miroir de deploy/backup/backup.sh, ou à "
        "BACKUP_EXCLUDED_BUCKETS avec la raison écrite."
    )


def test_restore_recreates_every_bucket_backup_mirrors():
    """Miroir de test_backup_covers_every_bucket_the_core_uses, dans l'autre
    sens : un bucket sauvegardé par backup.sh et absent de restore.sh
    produirait une restauration incomplète et silencieuse (spec SP-59
    §1.2b — trouvé réellement dérivé au moment de l'écriture de cette
    spec, entre backup.sh et le runbook manuel : 5 buckets recréés contre 7
    réellement sauvegardés)."""
    backed_up = set(re.findall(r"\$\{(S3_[A-Z0-9_]*_BUCKET)", BUCKETS_SH.read_text()))
    restored = set(re.findall(r"\$\{(S3_[A-Z0-9_]*_BUCKET)", BUCKETS_SH.read_text()))
    missing = backed_up - restored
    assert not missing, (
        f"buckets sauvegardés par backup.sh et jamais recréés par restore.sh : "
        f"{sorted(missing)}."
    )


def test_backup_restore_and_drill_read_the_single_bucket_list():
    """OPS-03 : trois copies de la liste ont déjà divergé (drill rouge 5 semaines)."""
    for script in (BACKUP_SH, RESTORE_SH):
        text = script.read_text()
        assert '. "$(dirname "$0")/buckets.sh"' in text, script.name
        assert "for bucket in $BACKUP_BUCKETS" in text, script.name
        assert 'for bucket in "${S3_' not in text, script.name
    drill = (REPO / "scripts/replay/drill.sh").read_text()
    assert ". deploy/backup/buckets.sh" in drill
    assert "attendus" not in drill


def test_backup_image_ships_the_bucket_list():
    dockerfile = (REPO / "deploy/backup/Dockerfile").read_text()
    assert "COPY buckets.sh /usr/local/bin/buckets.sh" in dockerfile


# SEC-01 (D4) : clé publique de la clé de test dont la clé PRIVÉE reste lisible dans
# l'historique public (commits 0b4733a1, b4402f6c). Révoquée, jamais réécrite.
REVOKED_AGE_RECIPIENT = "age17n65zwd5drve2uahu22lcsd9s83x820mrhmdzyd9mku7rtm0wptsvgndy6"


def test_revoked_age_recipient_is_configured_nowhere():
    """Aucune configuration livrée (env, compose, deploy/) ne doit chiffrer pour la clé
    révoquée ; seul backup.sh la nomme, pour la refuser."""
    surfaces = [ENV_EXAMPLE, *REPO.glob("docker-compose*.yml"), *(REPO / "deploy").rglob("*")]
    offenders = sorted(
        str(p.relative_to(REPO))
        for p in surfaces
        if p.is_file()
        and p != BACKUP_SH
        and REVOKED_AGE_RECIPIENT in p.read_text(errors="ignore")
    )
    assert offenders == [], offenders


def test_security_md_documents_every_revoked_age_recipient_with_proof():
    """REV-171 / S01 : la révocation est écrite, pas seulement codée. Chaque clé refusée par
    backup.sh figure dans SECURITY.md avec sa preuve de correspondance (age-keygen -y)."""
    line = next(
        line
        for line in BACKUP_SH.read_text().splitlines()
        if line.startswith("REVOKED_AGE_RECIPIENTS=")
    )
    revoked = line.split("(", 1)[1].rstrip(")").split()
    security = (REPO / "SECURITY.md").read_text()
    assert revoked and REVOKED_AGE_RECIPIENT in revoked
    assert [r for r in revoked if r not in security] == []
    assert "age-keygen -y" in security


# Mots-clés de tags mouvants : comme `latest`, ils avancent à chaque nouvelle
# publication sans jamais changer de nom — même classe de danger.
FLOATING_WORD_TAGS = {
    "latest",
    "stable",
    "edge",
    "main",
    "master",
    "dev",
    "nightly",
    "release",
}

# Un tag « flottant » : v3.0 suit tous les patchs à venir, 24.0 aussi, et un
# tag majeur seul (v3, 3) suit en plus tous les mineurs à venir. La règle est
# une liste noire volontaire (absence de tag, mot-clé mouvant, majeur/mineur
# flottant) et non une exigence de forme : des tags parfaitement pinnés ne
# sont pas semver (minio publie RELEASE.2025-09-07T16-13-09Z, pgbouncer
# 1.22.1-p0), et une exigence de forme les rejetterait à tort.
FLOATING_TAG_RE = re.compile(r"^v?\d+(\.\d+)?$")


def unpinned_reason(image: str) -> str | None:
    """Classe une référence d'image Docker telle qu'écrite dans un fichier
    compose (donc potentiellement porteuse d'une substitution `${...}` non
    résolue) : None si elle est pinnée de façon reproductible, une raison
    lisible sinon. Extrait de `test_images_are_pinned` pour être testable
    directement sur une chaîne, sans passer par un fichier compose.

    Trois cas particuliers, chacun corrigeant un écart entre le docstring de
    `test_images_are_pinned` et ce qu'elle vérifiait réellement avant ce
    correctif (aucun des trois n'était vivant dans ce dépôt) :

    - une image derrière une substitution (`${VAR}`) n'est exemptée que si
      c'est une des nôtres (`OWN_IMAGE_RE`, pinnée par le tag de release CI) —
      une image tierce hypothétique derrière une variable reste un tag fourni
      par l'opérateur, invérifiable ici, donc signalée plutôt qu'exemptée ;
    - un digest (`image@sha256:…`) est le pin le plus fort possible, accepté
      sans lire de tag ;
    - le tag n'est résolu que dans le dernier segment de chemin, pour qu'un
      hôte de registre avec port (`host:5000/img`) ne fasse pas passer une
      image sans tag pour pinnée.
    """
    if "${" in image:
        if OWN_IMAGE_RE.match(image):
            return None  # nos propres images : pinnées par le tag de release
        return f"{image} (image tierce derrière une substitution, invérifiable ici)"
    if "@sha256:" in image:
        return None  # digest : le pin le plus fort possible
    last_segment = image.rpartition("/")[2]
    _, _, tag = last_segment.rpartition(":")
    if tag == last_segment or not tag:
        return f"{image} (aucun tag)"
    if tag in FLOATING_WORD_TAGS:
        return f"{image} ({tag})"
    if FLOATING_TAG_RE.fullmatch(tag):
        kind = "mineur flottant" if "." in tag else "majeur flottant"
        return f"{image} ({kind})"
    return None


def test_prod_compose_has_no_latest_fallback():
    """AUD-112 : sans GEOSTUDIO_VERSION, `compose up` doit échouer au lieu de tirer `latest`.
    Depuis OPS-04 les images maison sont déclarées dans la base (9) ; la prod garde `backup`
    et les GEOSTUDIO_VERSION d'environnement (core, worker, cdc-worker, export-worker)."""
    text = BASE.read_text() + PROD.read_text()
    assert ":-latest" not in text
    assert text.count(GEOSTUDIO_VERSION_REQUIRED) >= 14


def _is_third_party(image: str) -> bool:
    """Hors `ghcr.io/tlenenao/` (nos images, pinnées par le tag de release) et hors `:local`."""
    return not image.startswith("ghcr.io/tlenenao/") and not image.endswith(":local")


def test_helm_third_party_images_are_pinned_by_digest():
    """REV-392 : les images tierces du chart (otel-lgtm, valhalla) portent aussi un digest, sous
    `image: dépôt:tag@sha256:…` comme sous `repository:` + `tag:` (+ `digest:`). La clé `digest:`
    est acceptée ici mais n'est pas lue par Dependabot helm."""
    values = yaml.safe_load((REPO / "deploy/helm/geostudio/values.yaml").read_text())
    assert len(_helm_third_party_images(values)) >= 2
    assert [i for i in _helm_third_party_images(values) if not _DIGEST_END.search(i)] == []


_DIGEST_END = re.compile(r"@sha256:[0-9a-f]{64}$")


def _helm_third_party_images(node) -> list[str]:
    found: list[str] = []
    if isinstance(node, dict):
        img, repo, tag = node.get("image"), node.get("repository"), node.get("tag")
        if isinstance(img, str):
            found.append(img)
        if isinstance(repo, str) and isinstance(tag, str):
            digest = node.get("digest")
            found.append(f"{repo}:{tag}" + (f"@{digest}" if isinstance(digest, str) else ""))
        for v in node.values():
            found += _helm_third_party_images(v)
    elif isinstance(node, list):
        for v in node:
            found += _helm_third_party_images(v)
    return [i for i in found if _is_third_party(i)]


def test_helm_pin_check_also_reads_repository_and_tag():
    pinned = "sha256:" + "a" * 64
    values = {
        "a": {"image": {"repository": "busybox", "tag": "1.38.0"}},
        "b": {"image": {"repository": "busybox", "tag": "1.38.0", "digest": pinned}},
        "c": [{"repository": "redis", "tag": f"8.0@{pinned}"}],
    }
    images = _helm_third_party_images(values)
    assert [i for i in images if not _DIGEST_END.search(i)] == ["busybox:1.38.0"]
    assert len(images) == 3


def test_dependabot_no_longer_watches_frozen_desktop():
    assert "/desktop-etl" not in (REPO / ".github/dependabot.yml").read_text()


def test_images_are_pinned():
    """Une image sans tag, en `latest`, en tag mouvant (`stable`/`edge`/…),
    ou pinnée au majeur/mineur, change sous les pieds de l'opérateur : deux
    `docker compose pull` à un mois d'écart ne donnent pas la même stack, et
    un incident devient irreproductible. Un digest (`@sha256:…`) est
    toujours accepté — c'est le pin le plus fort. Seule une des nôtres
    (`ghcr.io/<owner>/geostudio-*`) est exemptée derrière une substitution
    `${VAR}`, parce qu'elle est alors pinnée par le tag de release CI plutôt
    que par ce fichier — une image tierce derrière une substitution reste un
    tag fourni par l'opérateur, invérifiable ici, et donc signalée."""
    unpinned = {}
    for path in (BASE, PROD, PITR_OVERLAY, *INGRESS.values()):
        for name, service in services(path).items():
            image = service.get("image")
            if not image:
                continue
            reason = unpinned_reason(image)
            if reason is None and _is_third_party(image) and "@sha256:" not in image:
                reason = f"{image} (image tierce sans digest, OPS-18)"
            if reason:
                unpinned[f"{path.name}:{name}"] = reason
    assert not unpinned, (
        f"images non pinnées : {unpinned}. Résoudre le tag exact contre le "
        "registre — jamais l'inventer (précédent SP-15d : qgis/qgis:latest "
        "pointait vers un build 4.3.0-master instable)."
    )


# Les huit références d'images tierces réellement présentes dans les deux
# compose, recopiées telles quelles. Le durcissement du regex flottant est
# la seule chose qui pourrait les rejeter à tort : aucune n'est du semver
# canonique (`RELEASE.2025-…`, `1.22.1-p0`), et le chemin de registre
# multi-segment (`ghcr.io/maplibre/…`) est précisément ce que la résolution
# du tag par dernier segment doit traverser sans se tromper.
@pytest.mark.parametrize(
    "image",
    [
        "edoburu/pgbouncer:v1.26.1-p0",
        "ghcr.io/maplibre/martin:1.16.1",
        "ghcr.io/developmentseed/titiler:0.18.4",
        "grafana/otel-lgtm:0.42.0",
        "prometheuscommunity/postgres-exporter:v0.20.1",
        "traefik:v3.0.4",
        "quay.io/keycloak/keycloak:26.8.2",
        "tailscale/tailscale:v1.102.3",
    ],
)
def test_unpinned_reason_accepts_real_pinned_tags(image):
    assert unpinned_reason(image) is None


def test_unpinned_reason_registry_port_is_not_read_as_a_tag():
    """Fix 1 : `host:5000/img` sans tag doit être signalé comme non pinné,
    pas silencieusement accepté parce que `5000/img` ressemble à un tag."""
    reason = unpinned_reason("myregistry.example.com:5000/myimage")
    assert reason is not None
    assert "aucun tag" in reason


@pytest.mark.parametrize("image", ["myimage:3", "myimage:v3"])
def test_unpinned_reason_flags_major_only_tags(image):
    """Fix 2 : un tag majeur seul (`:3`, `:v3`) flotte sur tous les mineurs
    et patchs à venir, tout comme `:3.0` flotte sur tous les patchs."""
    assert unpinned_reason(image) is not None


@pytest.mark.parametrize(
    "image",
    [
        "myimage:stable",
        "myimage:edge",
        "myimage:main",
        "myimage:master",
        "myimage:dev",
        "myimage:nightly",
        "myimage:release",
    ],
)
def test_unpinned_reason_flags_word_based_moving_tags(image):
    """Fix 2 : ces mots-clés bougent sous les pieds de l'opérateur exactement
    comme `latest`, que la règle rejette déjà par son nom."""
    assert unpinned_reason(image) is not None


def test_unpinned_reason_accepts_digest_pin():
    """Un pin par digest est le pin le plus fort possible — toujours
    accepté, même si aucune image du dépôt n'en utilise à ce jour."""
    assert (
        unpinned_reason(
            "myimage@sha256:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        )
        is None
    )


def test_unpinned_reason_rejects_third_party_image_behind_substitution():
    """Fix 3 : seules nos propres images ghcr.io/<owner>/geostudio-* sont
    pinnées par le tag de release et donc exemptées ici — une image tierce
    hypothétique derrière une substitution reste un tag fourni par
    l'opérateur, impossible à vérifier depuis ce fichier, et doit être
    signalée plutôt que silencieusement acceptée."""
    reason = unpinned_reason("somevendor/something:${SOMEVENDOR_TAG}")
    assert reason is not None


def test_unpinned_reason_accepts_own_image_behind_substitution():
    """Miroir du cas précédent : une de nos propres images GHCR derrière une
    substitution reste exemptée, comme avant ce fix."""
    assert unpinned_reason("ghcr.io/tlenenao/geostudio-core:" + GEOSTUDIO_VERSION_REQUIRED) is None


# Revue finale SP-26 (C1) : core/Dockerfile (service `worker`, même image que
# `core`) écrit/lit des fichiers dans le volume nommé `etl-scratch:/scratch`
# (docker-compose.yml) via l'utilisateur `app`. Seul
# `core/app/terrain3d/jobs.py` (`_TERRAIN3D_SCRATCH_ROOT = "/scratch"`, ligne
# 29) dépend structurellement de ce chemin en dur — `core/app/pipelines/
# runtime.py` (reader.file/writer.file) n'y touche pas : ses répertoires
# autorisés (`extra_allowed_dirs`) sont des chemins arbitraires fournis par
# l'auteur du pipeline, jamais `/scratch` (vérifié contre `_prepare()`/
# `_lock_down()`, revue Task 29 du retrait qgis-worker, 2026-09-23). Le
# sidecar QGIS qui partageait autrefois ce volume (uid convergent avec
# `app`, garde anti-PermissionError) a été retiré en entier (même Task 29) :
# la convergence d'uid entre deux Dockerfiles n'a plus d'objet, seul le test
# ci-dessous (création/chown de /scratch dans core/Dockerfile lui-même,
# pour terrain3d) reste pertinent.

CORE_DOCKERFILE = REPO / "core" / "Dockerfile"


def _useradd_uid(dockerfile: pathlib.Path) -> str | None:
    match = re.search(r"useradd\s+[^\n]*--uid[= ]+(\d+)", dockerfile.read_text())
    return match.group(1) if match else None


SCRATCH_DOCKERFILES = [
    pytest.param(CORE_DOCKERFILE, "app", id="core"),
]


@pytest.mark.parametrize("dockerfile,user_name", SCRATCH_DOCKERFILES)
def test_dockerfile_creates_and_chowns_scratch_before_switching_user(dockerfile, user_name):
    """core/Dockerfile doit créer et chown `/scratch` (volume `etl-scratch`)
    avant de passer à l'utilisateur non-root, sans quoi la conversion
    terrain3D (`app/terrain3d/jobs.py`, `_TERRAIN3D_SCRATCH_ROOT = "/scratch"`
    en dur) échouerait en PermissionError. `reader.file`/`writer.file`
    (`app/pipelines/runtime.py`) n'en dépendent pas : leurs répertoires
    autorisés sont fournis par l'auteur du pipeline (`extra_allowed_dirs`),
    jamais `/scratch` par défaut."""
    text = dockerfile.read_text()
    mkdir_pos = text.find("mkdir -p /scratch")
    user_pos = text.find(f"\nUSER {user_name}")
    assert mkdir_pos != -1, f"{dockerfile} doit créer /scratch avant USER {user_name}"
    assert user_pos != -1, f"{dockerfile} doit passer USER {user_name}"
    assert mkdir_pos < user_pos, "/scratch doit être créé avant le passage non-root"
    chown_line = re.search(r"^RUN .*chown[^\n]*$", text, re.MULTILINE)
    assert chown_line is not None and "/scratch" in chown_line.group(0), (
        f"{dockerfile} doit chown /scratch vers l'utilisateur `{user_name}`"
    )


# ─── Gate admin-tools (Traefik /admin/<tool>) ──────────────────────────
#
# Revue finale du plan Traefik admin-tools (2026-09-01, finding I4) : aucune
# règle de ce fichier ne couvrait le câblage Traefik du gate — trois
# routeurs (martin/titiler/grafana) tous gardés par le même middleware
# forwardauth `admin-auth`, avec une exception délibérée pour grafana (pas
# de stripprefix, contrairement à martin/titiler — Grafana attend le
# préfixe conservé, vérifié empiriquement contre l'image réelle, cf.
# commentaire du service `otel-lgtm` dans docker-compose.yml). Rien ne
# vérifiait mécaniquement que cette exception reste correcte, que les trois
# routeurs restent bien gardés, ni que l'overlay prod ne diverge pas du
# fichier de base sur ces noms.

ADMIN_TOOL_ROUTERS = ("titiler", "grafana")


def _traefik_labels(service: dict) -> dict[str, str]:
    """`labels:` d'un service Traefik en dict `clé=valeur` — les labels
    Traefik n'ont jamais de `=` dans la clé elle-même, `split("=", 1)`
    suffit. `ComposeLoader` a déjà résolu `!override`/`!override […]` à une
    liste nue (cf. `_drop_tag` plus haut), donc `service["labels"]` est
    toujours une liste de chaînes ici, jamais un objet `!override`."""
    return dict(label.split("=", 1) for label in service.get("labels") or [])


def _router_middlewares(labels: dict[str, str], router: str) -> list[str]:
    raw = labels.get(f"traefik.http.routers.{router}.middlewares", "")
    return [m for m in raw.split(",") if m]


@pytest.mark.parametrize("compose", [BASE, PROD], ids=["base", "prod"])
def test_grafana_router_has_no_stripprefix_middleware(compose):
    """Exception délibérée à la recette martin/titiler (design admin-tools
    §3, vérifié contre `grafana/otel-lgtm:0.42.0` réel) : Grafana sert déjà
    ses assets avec le préfixe `/admin/grafana` conservé
    (GF_SERVER_SERVE_FROM_SUB_PATH=true) — un stripprefix Traefik devant lui
    casserait le routage. Aucun middleware `stripprefix` (quel que soit le
    service qui le DÉFINIT — Traefik fusionne les labels `@docker`
    globalement à travers tous les conteneurs, cf. docstring de
    `test_admin_auth_forwardauth_middleware_defined_exactly_once` — donc un
    `strip-admin-grafana` déclaré sur `core` mais référencé par le
    routeur `grafana` échapperait à un scan limité à `otel-lgtm`) ne doit
    être référencé par le routeur grafana."""
    all_labels = {
        name: _traefik_labels(service) for name, service in services(compose).items()
    }
    stripprefix_middleware_names = {
        key.split(".")[3]
        for labels in all_labels.values()
        for key in labels
        if key.startswith("traefik.http.middlewares.") and ".stripprefix." in key
    }
    middlewares = _router_middlewares(all_labels["otel-lgtm"], "grafana")
    referenced_stripprefix = [
        m for m in middlewares if m.split("@", 1)[0] in stripprefix_middleware_names
    ]
    assert not referenced_stripprefix, (
        f"le routeur grafana ({compose.name}) référence un middleware "
        f"stripprefix ({referenced_stripprefix}) — Grafana attend le "
        "préfixe conservé, contrairement à martin/titiler."
    )


@pytest.mark.parametrize("compose", [BASE, PROD], ids=["base", "prod"])
@pytest.mark.parametrize("tool", ADMIN_TOOL_ROUTERS)
def test_admin_tool_router_is_gated_by_admin_auth(compose, tool):
    """Les deux outils (titiler, grafana) doivent tous passer par
    le même gate — un routeur qui perdrait `admin-auth@docker` de sa liste
    de middlewares deviendrait accessible sans authentification admin,
    silencieusement (Traefik ne refuse pas de démarrer pour ça)."""
    service_name = "otel-lgtm" if tool == "grafana" else tool
    labels = _traefik_labels(services(compose)[service_name])
    middlewares = _router_middlewares(labels, tool)
    assert "admin-auth@docker" in middlewares, (
        f"le routeur {tool} ({compose.name}) doit référencer "
        f"admin-auth@docker dans ses middlewares, a trouvé : {middlewares}"
    )


@pytest.mark.parametrize("compose", [BASE, PROD], ids=["base", "prod"])
def test_admin_auth_forwardauth_middleware_defined_exactly_once(compose):
    """Le middleware `admin-auth` (forwardauth) n'est déclaré que sur le
    service `core` (toujours présent, et cible elle-même du forwardAuth) — titiler/grafana le RÉFÉRENCENT
    (`admin-auth@docker` dans leurs `middlewares`) sans le redéfinir.
    Compose fusionne les labels Traefik globalement à travers tous les
    services d'un même provider (`@docker`) : une redéfinition sur un
    second service serait soit redondante soit, pire, silencieusement
    divergente (une autre `address`) selon l'ordre de découverte des
    conteneurs. Vérifie aussi que la seule définition existante pointe bien
    vers `/admin-tools/verify`, la cible réelle du forwardAuth Traefik
    (`core/app/admin_tools/routes.py::verify_admin_tool_session`)."""
    defining_services = {}
    for name, service in services(compose).items():
        labels = _traefik_labels(service)
        if "traefik.http.middlewares.admin-auth.forwardauth.address" in labels:
            defining_services[name] = labels["traefik.http.middlewares.admin-auth.forwardauth.address"]
    assert list(defining_services) == ["core"], (
        f"le middleware admin-auth.forwardauth.address doit être défini "
        f"exactement une fois, sur le service core — trouvé sur : "
        f"{sorted(defining_services)} ({compose.name})"
    )
    address = defining_services["core"]
    assert address.endswith("/admin-tools/verify"), (
        f"admin-auth.forwardauth.address ({compose.name}) doit cibler "
        f"/admin-tools/verify, a trouvé : {address!r}"
    )


_TRAEFIK_NAME_RE = re.compile(r"^traefik\.http\.(routers|services|middlewares)\.([^.]+)\.")


def _traefik_names(labels: dict[str, str]) -> set[tuple[str, str]]:
    """Ensemble de couples (routers|services|middlewares, nom) référencés
    par un jeu de labels — pas les clés complètes : `entrypoints`,
    `priority`, `tls.certresolver` diffèrent légitimement entre base et
    prod (base seule a l'ACME letsencrypt, cf. commentaires !override dans
    docker-compose.prod.yml), seuls les NOMS doivent coïncider."""
    names = set()
    for key in labels:
        match = _TRAEFIK_NAME_RE.match(key)
        if match:
            names.add((match.group(1), match.group(2)))
    return names


def test_base_and_prod_agree_on_admin_tool_router_names():
    """Base et overlay prod redéfinissent entièrement `labels:` pour
    martin/titiler/grafana (`!override`, cf. commentaires en tête de chaque
    bloc dans docker-compose.prod.yml) : rien ne garantit mécaniquement que
    les deux copies gardent les mêmes noms de routeur/service/middleware —
    une faute de frappe dans l'un des deux fichiers désynchroniserait
    silencieusement le routage entre dev et prod (le routeur mal nommé
    n'existerait tout simplement pas, 404 silencieux)."""
    base_services = services(BASE)
    prod_services = services(PROD)
    for tool in ADMIN_TOOL_ROUTERS:
        service_name = "otel-lgtm" if tool == "grafana" else tool
        base_names = _traefik_names(_traefik_labels(base_services[service_name]))
        prod_names = _traefik_names(_traefik_labels(prod_services[service_name]))
        assert base_names == prod_names, (
            f"noms de routeur/service/middleware Traefik divergents pour "
            f"{tool} entre base et prod : seulement en base = "
            f"{sorted(base_names - prod_names)}, seulement en prod = "
            f"{sorted(prod_names - base_names)}"
        )


# ─── SP-42, lot infra critical (F-infra-ci-01 / F-infra-ci-02) ─────────


def test_bootstrap_env_generates_a_well_formed_core_secrets_master_key(tmp_path):
    """SP-42/F-infra-ci-01 (critical) : `scripts/bootstrap-env.sh` (et donc
    `scripts/install.sh`, qui l'invoque via `ensure_env_file()` puis ne
    référence plus jamais cette variable) ne générait aucune valeur pour
    `CORE_SECRETS_MASTER_KEY` — elle restait à la chaîne vide de
    `.env.example`, que `core/app/secrets/crypto.py::load_master_key()`
    refuse dès le premier appel de `create_app()` (`core/app/main.py`),
    avant même la connexion DB : le cœur crash-loop sur toute installation
    neuve suivant le flux documenté. Exécuté dans un répertoire jetable
    (jamais le `.env` réel du dépôt) reproduisant la structure attendue par
    le script (`scripts/bootstrap-env.sh` à côté de `.env.example`, appelé
    depuis la racine)."""
    (tmp_path / "scripts").mkdir()
    shutil.copy(BOOTSTRAP_ENV_SH, tmp_path / "scripts" / "bootstrap-env.sh")
    shutil.copy(ENV_EXAMPLE, tmp_path / ".env.example")
    subprocess.run(
        ["bash", "scripts/bootstrap-env.sh"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    )
    env_text = (tmp_path / ".env").read_text()
    match = re.search(r"^CORE_SECRETS_MASTER_KEY=(.*)$", env_text, re.MULTILINE)
    assert match is not None, ".env généré doit contenir CORE_SECRETS_MASTER_KEY"
    value = match.group(1).strip()
    assert value, "CORE_SECRETS_MASTER_KEY ne doit pas être vide après bootstrap-env.sh"
    try:
        decoded = base64.b64decode(value, validate=True)
    except Exception as exc:
        pytest.fail(f"CORE_SECRETS_MASTER_KEY générée n'est pas du base64 valide : {exc}")
    assert len(decoded) == 32, (
        "CORE_SECRETS_MASTER_KEY doit décoder en 32 octets (exigence de "
        "core/app/secrets/crypto.py::load_master_key()), a décodé en "
        f"{len(decoded)} octet(s)"
    )


def test_bootstrap_env_without_openssl_fails_before_writing_env(tmp_path):
    """O01 (#272) : openssl manquant faisait échouer le script après `cp .env.example .env` ;
    le .env laissé avec les mots de passe d'exemple rendait le second lancement muet
    (« .env existe déjà »). Prérequis vérifié d'abord, aucun .env écrit."""
    (tmp_path / "scripts").mkdir()
    shutil.copy(BOOTSTRAP_ENV_SH, tmp_path / "scripts" / "bootstrap-env.sh")
    shutil.copy(ENV_EXAMPLE, tmp_path / ".env.example")
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    for tool in ("cp", "sed", "tr", "head", "rm", "dirname"):
        (bin_ / tool).symlink_to(shutil.which(tool))
    r = subprocess.run(
        [shutil.which("bash"), "scripts/bootstrap-env.sh"],
        cwd=tmp_path,
        env={"PATH": str(bin_)},
        capture_output=True,
        text=True,
    )
    assert r.returncode != 0 and "openssl" in r.stderr, r
    assert not (tmp_path / ".env").exists()


def test_keycloak_router_carries_security_and_rate_limit_middlewares():
    """SP-42/F-infra-ci-02 (critical) : le routeur `keycloak` en production
    ne portait aucun middleware — ni `security-headers@docker` (en-têtes de
    sécurité sur la page de login : HSTS, nosniff, frame-deny, referrer-
    policy), ni `rate-limit@docker` (frein de débit sur l'endpoint de
    connexion/token OIDC, `POST .../protocol/openid-connect/token`) —
    contrairement à tous les autres routeurs publics de cet overlay
    (core/shell/martin/titiler/grafana). Keycloak n'est routé par Traefik
    qu'en production — le fichier de base ne l'expose que par le port hôte
    8180, sans aucun label Traefik — ce test ne porte donc que sur l'overlay
    prod, contrairement aux règles admin-tools ci-dessus qui couvrent aussi
    `base`."""
    labels = _traefik_labels(services(PROD)["keycloak"])
    middlewares = _router_middlewares(labels, "keycloak")
    for required in ("security-headers@docker", "rate-limit@docker"):
        assert required in middlewares, (
            f"le routeur keycloak (prod) doit référencer {required} dans "
            f"ses middlewares, a trouvé : {middlewares}"
        )


def test_prod_minio_is_routable_on_a_dedicated_s3_hostname():
    """Prod sans port hôte MinIO : sans routeur, S3_PUBLIC_ENDPOINT_URL n'a
    aucune cible et tout lien signé (export, rapport, envoi présigné) est
    mort. Pas de stripprefix possible (la signature SigV4 couvre le chemin)."""
    labels = _traefik_labels(services(PROD)["minio"])
    assert "S3_PUBLIC_HOST" in labels["traefik.http.routers.minio-s3.rule"]
    assert labels["traefik.http.services.minio-s3.loadbalancer.server.port"] == "9000"
    # REV-432 : en-têtes de sécurité, mais ni CSP ni frein de débit (téléchargements/envois signés).
    assert labels["traefik.http.routers.minio-s3.middlewares"] == "security-headers@docker"
    assert "S3_PUBLIC_HOST" in documented_env_vars(include_commented=True)


@pytest.mark.parametrize("compose", [BASE, PROD], ids=["base", "prod"])
@pytest.mark.parametrize("router", ["core", "shell"])
def test_public_app_router_carries_security_and_rate_limit_middlewares(compose, router):
    """REV-073/F-tests-03 : les routeurs core et shell portent aujourd'hui
    security-headers@docker et rate-limit@docker (vérifié par grep direct
    sur les deux fichiers compose), mais aucun test ne le garantissait —
    contrairement au routeur keycloak (test au-dessus) et aux 3 routeurs
    admin. Une régression qui retirerait un de ces deux middlewares d'un
    des deux routeurs serait aujourd'hui invisible."""
    labels = _traefik_labels(services(compose)[router])
    middlewares = _router_middlewares(labels, router)
    for required in ("security-headers@docker", "rate-limit@docker"):
        assert required in middlewares, (
            f"le routeur {router} ({compose.name}) doit référencer {required} "
            f"dans ses middlewares, a trouvé : {middlewares}"
        )


def test_security_headers_middleware_defines_the_expected_directives():
    """Complément REV-073 : le routeur peut référencer security-headers@docker
    sans que la définition elle-même porte les 4 directives attendues (par
    ex. si un futur refactor renomme les clés de label sans y penser)."""
    labels = _traefik_labels(services(PROD)["core"])
    assert labels["traefik.http.middlewares.security-headers.headers.stsSeconds"] == "31536000"
    assert labels["traefik.http.middlewares.security-headers.headers.contentTypeNosniff"] == "true"
    assert labels["traefik.http.middlewares.security-headers.headers.frameDeny"] == "true"
    assert (
        "traefik.http.middlewares.security-headers.headers.referrerPolicy" in labels
    )


@pytest.mark.parametrize("compose", [BASE, PROD], ids=["base", "prod"])
def test_hsts_covers_subdomains_on_every_header_middleware(compose):
    """REV-432 (ASVS V3.4.1) : HSTS sans includeSubDomains laissait les sous-domaines en clair."""
    labels = {**_traefik_labels(services(compose)["core"]), **_traefik_labels(services(compose)["shell"])}
    for mw in ("security-headers", "security-headers-embed"):
        assert labels[f"traefik.http.middlewares.{mw}.headers.stsIncludeSubdomains"] == "true", mw


def test_prod_grafana_and_mcp_discovery_carry_a_csp():
    """REV-432 : Grafana pose sa propre CSP (la CSP du shell casserait son UI) ; la découverte
    MCP reçoit la CSP dynamique comme le routeur du cœur."""
    assert services(BASE)["otel-lgtm"]["environment"]["GF_SECURITY_CONTENT_SECURITY_POLICY"] == "true"
    labels = _traefik_labels(services(PROD)["core"])
    assert "csp-dynamic@file" in _router_middlewares(labels, "mcp-discovery")


def test_rate_limit_middleware_defines_average_and_burst():
    """Complément REV-073, symétrique au test ci-dessus pour rate-limit."""
    labels = _traefik_labels(services(PROD)["core"])
    assert labels["traefik.http.middlewares.rate-limit.ratelimit.average"] == "100"
    assert labels["traefik.http.middlewares.rate-limit.ratelimit.burst"] == "200"


def test_keycloak_realm_enables_brute_force_protection():
    """SP-42/F-infra-ci-02 (critical, second volet) :
    `deploy/keycloak/geostudio-realm.json` déclarait `bruteForceProtected:
    false` — aucune protection native contre le bourrage d'identifiants
    côté Keycloak lui-même, indépendamment du rate-limit Traefik vérifié
    ci-dessus (défense en profondeur : le edge et l'IdP protègent contre
    des choses différentes). Seul ce bit d'activation change ici — tous les
    réglages associés que ce realm porte déjà (`failureFactor: 30`,
    `maxFailureWaitSeconds: 900`, `minimumQuickLoginWaitSeconds: 60`,
    `waitIncrementSeconds: 60`, `quickLoginCheckMilliSeconds: 1000`,
    `maxDeltaTimeSeconds: 43200`) sont les valeurs par défaut de Keycloak
    lui-même (export d'un realm jamais réglé sur ce point) : ce garde-fou
    n'introduit aucune politique de verrouillage plus agressive.
    `permanentLockout` doit rester `false` — un verrouillage permanent
    (nécessitant une intervention admin pour débloquer un compte) serait
    une décision produit distincte, non prise ici."""
    realm = json.loads(KEYCLOAK_REALM_JSON.read_text())
    assert realm.get("bruteForceProtected") is True, (
        "deploy/keycloak/geostudio-realm.json doit activer "
        "bruteForceProtected — aucune protection anti-bourrage native sur "
        "l'endpoint de login sinon."
    )
    assert realm.get("permanentLockout") is False, (
        "permanentLockout ne doit pas passer à true par ce garde-fou — "
        "verrouillage permanent = décision produit distincte, hors périmètre."
    )


def test_ropc_never_reaches_a_production_realm():
    """SEC-08 + revue finale sec (I1) : le grant password (ROPC) contourne le flux
    navigateur (OTP, PKCE). Le realm livré ne l'ouvre sur aucun client applicatif ;
    `admin-cli` est le client intégré de Keycloak (jetons sans audience
    `geostudio-core`, refusés par le cœur). Les parcours API des tests utilisent un
    client dédié `geostudio-e2e`, créé seulement par `scripts/audit/seed-personas.sh`
    (stack d'audit/dev) : aucun autre fichier de déploiement ne doit le créer ni
    rouvrir ROPC."""
    realm = json.loads(KEYCLOAK_REALM_JSON.read_text())
    ropc = {c["clientId"] for c in realm["clients"] if c.get("directAccessGrantsEnabled")}
    assert ropc == set(), ropc  # REV-421 : admin-cli du realm applicatif compris
    assert "geostudio-e2e" not in {c["clientId"] for c in realm["clients"]}
    install = (REPO / "scripts/install.sh").read_text()
    common = (REPO / "scripts/lib/common.sh").read_text()
    assert 'sync_shell_client "$kc"' in install
    assert "-s directAccessGrantsEnabled=false" in common  # sync_shell_client (S03)
    allowed = {REPO / "scripts/audit/seed-personas.sh", KEYCLOAK_REALM_JSON}  # realm : vérifié ci-dessus
    roots = [REPO / "scripts", REPO / "deploy", REPO / ".github"]
    files = [p for r in roots for p in r.rglob("*") if p.is_file()]
    files += list(REPO.glob("docker-compose*.yml"))
    offenders = []
    for path in files:
        if path in allowed or path.suffix not in {".sh", ".json", ".yml", ".yaml", ".tpl", ".py"}:
            continue
        text = path.read_text(errors="ignore")
        if "geostudio-e2e" in text or re.search(r"directAccessGrantsEnabled\"?\s*[=:]\s*true", text):
            offenders.append(str(path.relative_to(REPO)))
    assert offenders == [], offenders
    seed = (REPO / "scripts/audit/seed-personas.sh").read_text()
    assert '"clientId":"geostudio-e2e"' in seed and '"standardFlowEnabled":false' in seed


def test_traefik_has_a_restart_policy():
    """GAP-79 : traefik (point d'entrée public unique) était le seul
    service durablement actif sans restart:, dans docker-compose.yml comme
    dans son overlay prod (hérité, non redéclaré) — un crash de l'ingress
    laissait toute l'instance publique indisponible jusqu'à intervention
    manuelle."""
    assert services(BASE)["traefik"].get("restart") == "unless-stopped"


SEO_ROUTERS = ("seo-static", "seo-bots")


@pytest.mark.parametrize("compose", [BASE, PROD], ids=["base", "prod"])
@pytest.mark.parametrize("router", SEO_ROUTERS)
def test_seo_router_priority_above_shell_catch_all_and_distinct_from_admin(compose, router):
    """SP-55 GAP-07 (chantier 4.10) : sitemap.xml/robots.txt/aperçu social
    doivent gagner contre le catch-all shell (priorité 1) — une régression
    de priorité les ferait silencieusement absorber par le SPA (200 sur le
    HTML de l'app plutôt que le XML/texte/HTML minimal attendu). Distincte
    aussi de 15 (routeurs admin martin/titiler/grafana) : Traefik ne
    refuserait pas de démarrer sur une collision, le comportement de
    départage deviendrait juste non documenté."""
    labels = _traefik_labels(services(compose)["core"])
    priority = int(labels[f"traefik.http.routers.{router}.priority"])
    assert priority > 1, f"{router} ({compose.name}) doit primer sur le catch-all shell (priorité 1)"
    assert priority != 15, f"{router} ({compose.name}) ne doit pas collisionner avec les routeurs admin (15)"


@pytest.mark.parametrize("compose", [BASE, PROD], ids=["base", "prod"])
@pytest.mark.parametrize("router", SEO_ROUTERS)
def test_seo_router_is_not_gated_by_admin_auth(compose, router):
    """Contrairement aux routeurs admin (martin/titiler/grafana), les
    routes SEO sont PUBLIQUES par construction (sitemap/robots/aperçu
    social sont faits pour être lus par des robots anonymes) — une
    régression qui leur ajouterait admin-auth@docker les rendrait
    inaccessibles à ces robots, silencieusement (Traefik démarre quand
    même)."""
    labels = _traefik_labels(services(compose)["core"])
    middlewares = _router_middlewares(labels, router)
    assert "admin-auth@docker" not in middlewares, (
        f"{router} ({compose.name}) ne doit jamais référencer admin-auth@docker "
        f"(route publique), a trouvé : {middlewares}"
    )


@pytest.mark.parametrize("compose", [BASE, PROD], ids=["base", "prod"])
def test_seo_static_router_serves_sitemap_slices(compose):
    """REV-289a : /sitemap-N.xml (tranches de l'index) doit atteindre le cœur,
    sinon le catch-all shell répond le HTML de la SPA aux robots."""
    labels = _traefik_labels(services(compose)["core"])
    assert "sitemap-[0-9]+" in labels["traefik.http.routers.seo-static.rule"]
    prefix = "traefik.http.middlewares.seo-static-rewrite.replacepathregex"
    regex = labels[f"{prefix}.regex"].replace("$$", "$")
    replacement = labels[f"{prefix}.replacement"].replace("$$1", r"\1")
    for path in ("/sitemap.xml", "/sitemap-3.xml", "/robots.txt"):
        assert re.sub(regex, replacement, path) == f"/v1/public{path}", path


@pytest.mark.parametrize("compose", [BASE, PROD], ids=["base", "prod"])
def test_embed_router_is_exempted_from_frame_deny(compose):
    """GAP-19 : /embed/:token doit rester chargeable dans l'<iframe> d'un
    site tiers. security-headers (frameDeny=true, sur le routeur shell
    catch-all) s'applique à TOUTE réponse du shell, sans distinction de
    chemin — sans un routeur dédié qui l'exempte, X-Frame-Options: DENY
    bloquerait la fonctionnalité entière dans n'importe quel navigateur
    réel, alors que tous les tests unitaires/E2E de ce chantier passent
    (aucun ne traverse Traefik). Vérifié une fois découvert que ce n'était
    pas câblé, avant toute clôture de branche (piège CLAUDE.md n°2)."""
    labels = _traefik_labels(services(compose)["shell"])
    embed_middlewares = _router_middlewares(labels, "shell-embed")
    assert embed_middlewares, f"shell-embed ({compose.name}) introuvable ou sans middlewares"
    assert "security-headers-embed@docker" in embed_middlewares, (
        f"shell-embed ({compose.name}) doit référencer security-headers-embed@docker, "
        f"a trouvé : {embed_middlewares}"
    )
    assert "security-headers@docker" not in embed_middlewares, (
        f"shell-embed ({compose.name}) ne doit jamais référencer security-headers@docker "
        "(frameDeny=true) — ce serait exactement le bug que ce routeur existe pour corriger"
    )
    assert (
        labels.get("traefik.http.middlewares.security-headers-embed.headers.frameDeny") != "true"
    ), f"security-headers-embed ({compose.name}) ne doit jamais poser frameDeny=true"
    shell_priority = int(labels["traefik.http.routers.shell.priority"])
    embed_priority = int(labels["traefik.http.routers.shell-embed.priority"])
    assert embed_priority > shell_priority, (
        f"shell-embed ({compose.name}) doit primer sur le catch-all shell "
        f"(priorité {shell_priority}), a trouvé {embed_priority}"
    )
    rule = labels["traefik.http.routers.shell-embed.rule"]
    assert "/embed/" in rule, f"shell-embed ({compose.name}) doit border /embed/, a trouvé : {rule}"


@pytest.mark.parametrize("compose", [BASE, PROD], ids=["base", "prod"])
def test_only_the_embed_router_drops_frame_ancestors(compose):
    """AUD-089 : la CSP dynamique porte `frame-ancestors 'self'` (middleware
    csp-dynamic) sauf sur /embed/. P10/SEC-17 : le routeur `shell-embed` ne porte
    AUCUN middleware `csp-dynamic*` — sa CSP (avec le `frame-ancestors` du lien)
    vient du cœur via nginx, et un `customResponseHeaders` Traefik l'écraserait."""
    for name, service in services(compose).items():
        labels = _traefik_labels(service)
        routers = {
            key.split(".")[3]
            for key in labels
            if key.startswith("traefik.http.routers.") and key.endswith(".middlewares")
        }
        for router in routers:
            mws = _router_middlewares(labels, router)
            if router == "shell-embed":
                assert not [m for m in mws if m.startswith("csp-dynamic")], (compose.name, mws)
            else:
                assert "csp-dynamic-embed@file" not in mws, (compose.name, name, router)
            if router != "shell-sandbox":
                assert "csp-dynamic-sandbox@file" not in mws, (compose.name, name, router)


@pytest.mark.parametrize("compose", [BASE, PROD], ids=["base", "prod"])
def test_sandbox_router_is_exempted_from_frame_deny_and_uses_its_csp(compose):
    """D6 : /sandbox/frame.html (document des extensions isolées) est cadré par le shell ET par
    /embed/ chez un tiers : ni X-Frame-Options (security-headers, frameDeny=true) ni la CSP du
    shell (frame-ancestors 'self') ; CSP dédiée à origines explicites (csp-dynamic-sandbox).
    Jumelle de test_embed_router_is_exempted_from_frame_deny (piège n°14)."""
    labels = _traefik_labels(services(compose)["shell"])
    rule = labels.get("traefik.http.routers.shell-sandbox.rule", "")
    assert "PathPrefix(`/sandbox/`)" in rule, (compose.name, rule)
    assert labels["traefik.http.routers.shell-sandbox.service"] == "shell"
    mws = _router_middlewares(labels, "shell-sandbox")
    assert "security-headers-embed@docker" in mws, (compose.name, mws)
    assert "security-headers@docker" not in mws, (compose.name, mws)
    assert "csp-dynamic-sandbox@file" in mws, (compose.name, mws)
    assert "csp-dynamic@file" not in mws and "csp-dynamic-embed@file" not in mws
    assert int(labels["traefik.http.routers.shell-sandbox.priority"]) > int(
        labels["traefik.http.routers.shell.priority"]
    )
    # Mêmes entrées/TLS que le routeur catch-all (sinon /sandbox/ tomberait sur `shell`).
    for suffix in ("entrypoints", "tls.certresolver"):
        assert labels.get(f"traefik.http.routers.shell-sandbox.{suffix}") == labels.get(
            f"traefik.http.routers.shell.{suffix}"
        ), (compose.name, suffix)


@pytest.mark.parametrize("compose", [BASE, PROD], ids=["base", "prod"])
@pytest.mark.parametrize("var", ["PUBLIC_BASE_URL", "CORE_EXTENSIONS_TRUSTED_ORIGINS"])
def test_worker_receives_what_the_sandbox_csp_needs(compose, var):
    """La CSP de /sandbox/ (origine explicite du shell) et le partage trusted/sandbox du
    script-src sont calculés par le worker : sans ces variables il écrirait localhost et
    rangerait toute extension `trusted` en sandbox (piège n°2). Valeur effective = base +
    surcouche."""
    env = dict(services(BASE)["worker"].get("environment") or {})
    if compose == PROD:
        env.update(services(PROD)["worker"].get("environment") or {})
    assert var in env, (compose.name, var)
    if compose == PROD and var == "PUBLIC_BASE_URL":
        assert env[var] == "https://${GEOSTUDIO_PUBLIC_HOST}"


def test_shell_nginx_serves_the_sandbox_without_framing_headers():
    """D6 : /sandbox/ a son propre snippet (le chart Helm y pose une CSP à origines explicites,
    sans X-Frame-Options ni frame-ancestors), embarqué dans l'image ; jamais de repli SPA."""
    conf = (REPO / "shell/nginx.conf").read_text()
    block = conf.split("location /sandbox/ {")[1].split("}")[0]
    assert "include /etc/nginx/snippets/security-headers-sandbox.conf;" in block
    assert "try_files $uri =404;" in block
    assert "security-headers.conf" not in block
    dockerfile = (REPO / "shell/Dockerfile").read_text()
    assert "/etc/nginx/snippets/security-headers-sandbox.conf" in dockerfile


def test_embed_location_only_matches_jwt_shaped_tokens_and_closes_on_core_failure():
    """REV-570 : le jeton est un JWT (3 segments base64url) ; `.` et `..` ne matchent pas.
    REV-569 : un statut inattendu du cœur (auth_request => 500) tombe sur une page fermée."""
    conf = (REPO / "shell" / "nginx.conf").read_text()
    m = re.search(r"location ~ \^/embed/\(\?<gs_embed_token>(.+?)\)/\?\$ \{", conf)
    assert m, "location regex de /embed/ introuvable"
    jwt = re.compile(m.group(1))
    assert jwt.fullmatch("eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ4In0.c2ln-_x")
    for bad in (".", "..", "a.b", "a..c", "...", "a.b.c.d", "a.b.c~"):
        assert not jwt.fullmatch(bad), bad
    embed = conf[conf.index("location ~ ^/embed/") :]
    embed = embed[: embed.index("\n  }\n")]
    assert "error_page 500 = @embed_closed;" in embed
    closed = conf.split("location @embed_closed {")[1].split("}")[0]
    assert "frame-ancestors 'none'" in closed and "X-Frame-Options DENY" in closed
    assert "return 503;" in closed


def test_embed_csp_comes_from_the_core_through_nginx():
    """P10/SEC-17 : `location` de /embed/:token → `auth_request` vers la route
    `frame-policy` du cœur ; frame-ancestors du lien en CSP séparée (toujours
    appliquée), CSP de base posée par le snippet de l'image (enforce ou
    report-only selon `X-Embed-Csp-Mode`). Vérifié sur nginx réel le 2026-12-08."""
    conf = (REPO / "shell" / "nginx.conf").read_text()
    embed = conf[conf.index("location ~ ^/embed/") :]
    embed = embed[: embed.index("\n  }\n")]
    assert "auth_request /_gs_frame_policy;" in embed
    for var in ("csp", "csp_mode", "frame_ancestors"):
        assert f"auth_request_set $gs_embed_{var} $upstream_http_x_embed_{var};" in embed
    assert "add_header Content-Security-Policy $gs_embed_frame_ancestors always;" in embed
    assert "/v1/share-links/$gs_embed_token/frame-policy" in conf
    snippet = (REPO / "shell" / "nginx-security-headers-embed.conf").read_text()
    assert "add_header Content-Security-Policy $gs_csp_enforce always;" in snippet
    assert "add_header Content-Security-Policy-Report-Only $gs_csp_report always;" in snippet
    dockerfile = (REPO / "shell" / "Dockerfile").read_text()
    assert "COPY nginx.conf /etc/nginx/templates/default.conf.template" in dockerfile
    assert (
        "COPY nginx-security-headers-embed.conf /etc/nginx/snippets/security-headers-embed.conf"
        in dockerfile
    )
    assert "/etc/nginx/conf.d" in dockerfile.split("RUN chown")[1].splitlines()[0]


@pytest.mark.parametrize("files", [[BASE], [BASE, PROD]], ids=["base", "prod"])
def test_shell_reaches_the_core_internally_for_the_embed_csp(files):
    """P10 : piège n°2 — vérifié PAR VALEUR sur `docker compose … config` résolu."""
    if shutil.which("docker") is None:
        pytest.skip("docker indisponible")
    required = re.findall(r"\$\{([A-Z0-9_]+):\?", "".join(f.read_text() for f in files))
    env = {k: "x" for k in required} | {"GEOSTUDIO_VERSION": "v0.0.0", "PATH": os.environ["PATH"]}
    args = [a for f in files for a in ("-f", str(f))]
    res = subprocess.run(
        ["docker", "compose", *args, "config", "--format", "json"],
        capture_output=True,
        text=True,
        env=env,
        cwd=REPO,
    )
    if res.returncode != 0:
        pytest.skip(f"docker compose config indisponible : {res.stderr[:200]}")
    resolved = json.loads(res.stdout)["services"]
    shell_env = resolved["shell"]["environment"]
    assert shell_env.get("SHELL_CORE_INTERNAL_URL") == "http://core:8200", shell_env
    assert shell_env.get("NGINX_ENTRYPOINT_LOCAL_RESOLVERS") == "1", shell_env
    # La CSP de /embed/ (cœur) et celle du reste du shell (worker → Traefik) ont le même mode.
    modes = {svc: resolved[svc]["environment"].get("CORE_CSP_MODE") for svc in ("core", "worker")}
    assert modes["core"] == modes["worker"] is not None, modes


# ─── SP-48/GAP-72 : CSP calculée dynamiquement, poussée par Traefik via un
# provider fichier additif au provider Docker existant ───────────────────


def test_csp_dynamic_conf_volume_is_shared_between_worker_and_traefik():
    assert "csp-dynamic-conf" in (load_yaml(BASE).get("volumes") or {})
    worker_volumes = services(BASE)["worker"].get("volumes") or []
    traefik_volumes = services(BASE)["traefik"].get("volumes") or []
    assert any("csp-dynamic-conf" in v for v in worker_volumes), (
        f"worker (base) doit monter csp-dynamic-conf, a trouvé : {worker_volumes}"
    )
    assert any("csp-dynamic-conf" in v for v in traefik_volumes), (
        f"traefik (base) doit monter csp-dynamic-conf, a trouvé : {traefik_volumes}"
    )


def test_csp_dynamic_conf_has_an_ownership_init_service():
    """Un volume Docker nommé est peuplé (et donc son propriétaire fixé) par
    le PREMIER conteneur qui l'utilise — traefik (root) ou worker (uid
    1001, cf. core/Dockerfile) selon lequel démarre en premier, un ordre
    non déterministe. Constaté en déploiement réel : traefik a gagné la
    course, `worker` ne pouvait plus écrire
    (`PermissionError: [Errno 13] Permission denied`) et la CSP dynamique
    ne s'est jamais mise à jour. Un service d'init dédié, dont `worker`
    dépend avec `service_completed_successfully`, élimine la course."""
    base = load_yaml(BASE)
    init = base["services"].get("csp-dynamic-conf-init")
    assert init is not None, (
        "docker-compose.yml doit déclarer un service "
        "`csp-dynamic-conf-init` qui chown le volume avant `worker`"
    )
    assert any("csp-dynamic-conf" in v for v in (init.get("volumes") or [])), (
        f"csp-dynamic-conf-init doit monter csp-dynamic-conf, a trouvé : {init.get('volumes')}"
    )
    assert init.get("restart") in (None, "no"), (
        "csp-dynamic-conf-init doit s'exécuter une seule fois et sortir "
        f"(restart: {init.get('restart')!r} le ferait boucler)"
    )

    worker_depends_on = services(BASE)["worker"].get("depends_on") or {}
    init_dep = worker_depends_on.get("csp-dynamic-conf-init")
    assert init_dep is not None, (
        "worker doit dépendre de csp-dynamic-conf-init dans docker-compose.yml"
    )
    assert init_dep.get("condition") == "service_completed_successfully", (
        f"worker.depends_on.csp-dynamic-conf-init.condition = {init_dep.get('condition')!r}, "
        "attendu 'service_completed_successfully'"
    )


def test_traefik_command_enables_file_provider_with_watch():
    command = services(BASE)["traefik"]["command"]
    assert "--providers.file.watch=true" in command
    assert any(c.startswith("--providers.file.directory=") for c in command)


def test_prod_traefik_command_also_enables_file_provider():
    """docker-compose.prod.yml déclare son propre bloc traefik: command: —
    la fusion Compose remplace cette liste entièrement plutôt que de la
    concaténer (vérifié contre `docker compose config` réel, cf. ledger de
    session) : ce bloc doit donc recopier --providers.docker=true/
    --entrypoints.web.address=:80 en plus des 2 nouvelles entrées, sinon
    l'overlay prod perdrait silencieusement le provider Docker (piège
    CLAUDE.md n°2)."""
    command = services(PROD)["traefik"]["command"]
    assert "--providers.file.watch=true" in command
    assert any(c.startswith("--providers.file.directory=") for c in command)
    assert "--providers.docker=true" in command, (
        "l'overlay prod ne doit jamais perdre --providers.docker=true en "
        "ajoutant le provider fichier (command: remplace, ne fusionne pas)"
    )


@pytest.mark.parametrize("compose", [BASE, PROD], ids=["base", "prod"])
def test_martin_is_gone(compose):
    """GEO-23 : Martin se connectait en propriétaire (RLS et masquage contournés) et
    auto-publiait toutes les tables, pour aucun usage produit depuis SP-24."""
    assert "martin" not in services(compose)
    assert not (REPO / "martin-config.yaml").exists()


def test_dev_tooling_host_ports_bind_loopback_only():
    """REV-274d : Grafana (Viewer anonyme), OTLP et TiTiler ne
    doivent pas être joignables depuis le réseau sur un poste de dev."""
    svc = services(BASE)
    for name in ("titiler", "otel-lgtm"):
        for port in svc[name].get("ports", []):
            assert str(port).startswith("127.0.0.1:"), f"{name}: port {port!r} exposé sur 0.0.0.0"


def test_core_port_binds_loopback_in_dev_and_is_unpublished_in_prod():
    """AUD-101 : le cœur fait confiance à X-Forwarded-For de toute la plage RFC 1918 ;
    publié sur 0.0.0.0, n'importe quel poste du réseau local forgeait son IP."""
    ports = services(BASE)["core"].get("ports", [])
    assert ports and all(str(p).startswith("127.0.0.1:") for p in ports), ports
    prod = services(PROD)["core"].get("ports")
    assert prod is RESET or not prod, prod


def test_titiler_is_internal_only():
    """ARC-33 (ADR 0024) : TiTiler ne publie AUCUN port hôte (ni base ni prod) et ne rejoint que
    le réseau interne ; seule la passerelle admin-auth (/admin/titiler) y mène de l'extérieur."""
    for path in (BASE, PROD):
        svc = services(path)["titiler"]
        assert not svc.get("ports"), f"{path.name}: titiler publie des ports {svc.get('ports')}"
    assert services(BASE)["titiler"]["networks"] == ["gis-net"]


def test_raster_capability_is_wired_by_value():
    """Piège n°2 : CORE_RASTER_ENABLED (défaut false) et le bucket dans `core`, bucket + plafonds
    + file `raster` dans `worker` — une variable documentée mais non câblée n'active rien."""
    core_env = services(BASE)["core"]["environment"]
    assert core_env["CORE_RASTER_ENABLED"] == "${CORE_RASTER_ENABLED:-false}"
    assert core_env["S3_RASTER_BUCKET"] == "geostudio-raster"
    worker = services(BASE)["worker"]
    assert worker["environment"]["S3_RASTER_BUCKET"] == "geostudio-raster"
    assert "CORE_RASTER_MAX_UPLOAD_BYTES" in worker["environment"]
    assert "raster" in shlex.split(worker["command"])[2].split("-q ")[1].split()[0].split(",")


# Mode « mini » (OPS § 5) : ce qui tourne sans profil. Le lac (cdc-worker) en fait partie :
# il alimente les agrégats des widgets (même image que core/worker, ~1 Go borné).
# L'etl-worker (voie ETL, X1 : D8, ETL actif par défaut) en fait partie aussi.
DEFAULT_SERVICES = {
    "postgis", "pgbouncer", "minio", "core", "worker", "etl-worker", "cdc-worker", "keycloak", "shell",
    "traefik", "docker-socket-proxy", "csp-dynamic-conf-init", "minio-data-init", "minio-init", "db-init",
    "keycloak-db-check",
}


def test_default_services_are_the_mini_set():
    default = {name for name, svc in services(BASE).items() if not svc.get("profiles")}
    assert default == DEFAULT_SERVICES, sorted(default ^ DEFAULT_SERVICES)


def test_titiler_runs_only_with_the_raster_profile_aligned_on_the_flag():
    """OPS-09 : TiTiler (1 Go) tournait par défaut alors que CORE_RASTER_ENABLED=false.
    Le profil démarre le conteneur, l'installeur allume la capacité (même patron qu'export)."""
    assert services(BASE)["titiler"]["profiles"] == ["raster"]
    install = INSTALL_SH.read_text()
    assert '[ "$p" = "raster" ] && raster_enabled=true' in install
    assert 'set_env_var CORE_RASTER_ENABLED "$raster_enabled"' in install
    assert 'set_env_var CORE_ROUTING_URL "http://valhalla:8002"' in install
    # terrain 3D passe par TiTiler : coupé sans le profil, et l'audit active `raster` avec lui
    assert "set_env_var CORE_TERRAIN3D_ENABLED false" in install
    flags = (REPO / "scripts/audit/enable-flags.sh").read_text()
    assert "CORE_TERRAIN3D_ENABLED" in flags
    assert "COMPOSE_PROFILES export,appexport,observability,raster" in flags


def test_no_default_service_depends_on_a_profiled_service():
    """Compose refuse de démarrer un service dont une dépendance dure est sous un profil inactif."""
    svcs = services(BASE)
    profiled = {name for name, svc in svcs.items() if svc.get("profiles")}
    for name, svc in svcs.items():
        if svc.get("profiles"):
            continue
        deps = set(svc.get("depends_on") or [])
        assert not deps & profiled, f"{name} dépend de {sorted(deps & profiled)} (profil inactif)"


def test_prod_traefik_api_entrypoint_is_loopback_only():
    """REV-281g : l'entrypoint `traefik` (:8080, /ping) partage le réseau
    tailscale en prod — il doit écouter sur la boucle locale seulement."""
    assert "--entrypoints.traefik.address=127.0.0.1:8080" in services(PROD)["traefik"]["command"]


def test_prod_traefik_volumes_also_carries_csp_dynamic_conf():
    """docker-compose.prod.yml déclare traefik: volumes: !override — un
    remplacement intégral (pas une fusion) : csp-dynamic-conf doit donc être
    redéclaré explicitement ici, sinon traefik (prod) perdrait
    silencieusement l'accès au fragment de CSP calculée que worker écrit."""
    traefik_volumes = services(PROD)["traefik"].get("volumes") or []
    assert any("csp-dynamic-conf" in v for v in traefik_volumes), (
        f"traefik (prod) doit monter csp-dynamic-conf, a trouvé : {traefik_volumes}"
    )


CSP_DYNAMIC_ROUTERS = (
    (BASE, "core"),
    (BASE, "shell"),
    (BASE, "seo-static"),
    (BASE, "seo-bots"),
    (BASE, "titiler"),
    # grafana volontairement absent : ses scripts en ligne seraient bloqués
    # (P17.05, test_grafana_router_is_not_under_dynamic_csp).
    (PROD, "core"),
    (PROD, "shell"),
    (PROD, "seo-static"),
    (PROD, "seo-bots"),
    (PROD, "titiler"),
    (PROD, "keycloak"),
)


@pytest.mark.parametrize(("compose_path", "router"), CSP_DYNAMIC_ROUTERS)
def test_every_router_carrying_security_headers_also_carries_csp_dynamic(compose_path, router):
    """Chaque routeur qui référence déjà security-headers@docker aujourd'hui
    doit gagner csp-dynamic@file — même périmètre, pas une nouvelle
    décision de portée (GAP-72 ne change pas QUI est protégé, seulement
    COMMENT la CSP est calculée). `grafana` est un routeur défini sur le
    service `otel-lgtm` (labels), d'où la recherche par nom de routeur
    plutôt que par nom de service, comme test_grafana_router_has_no_stripprefix_middleware
    ci-dessus."""
    all_labels = {name: _traefik_labels(svc) for name, svc in services(compose_path).items()}
    labels = next(
        l for l in all_labels.values() if f"traefik.http.routers.{router}.middlewares" in l
    )
    middlewares = _router_middlewares(labels, router)
    assert "security-headers@docker" in middlewares, (
        f"{router} ({compose_path.name}) doit toujours référencer "
        f"security-headers@docker (non-régression), a trouvé : {middlewares}"
    )
    assert "csp-dynamic@file" in middlewares, (
        f"{router} ({compose_path.name}) doit référencer csp-dynamic@file, "
        f"a trouvé : {middlewares}"
    )


def test_prod_overlay_no_longer_hardcodes_a_static_csp_header():
    """SP-48/GAP-72 : la valeur Content-Security-Policy-Report-Only fixée en
    dur sur security-headers (docker-compose.prod.yml, posée à SP-26/3.3)
    est retirée — remplacée par la valeur calculée dynamiquement portée par
    csp-dynamic@file (cf. tests ci-dessus)."""
    labels = _traefik_labels(services(PROD)["core"])
    assert not any(
        "Content-Security-Policy" in k and "customResponseHeaders" in k for k in labels
    ), "la CSP doit venir de csp-dynamic@file, plus d'une valeur statique sur security-headers"


def test_prod_overlay_defaults_csp_mode_to_enforce():
    env = services(PROD)["worker"].get("environment") or {}
    assert env.get("CORE_CSP_MODE") == "${CORE_CSP_MODE:-enforce}", (
        f"worker (prod) doit fixer CORE_CSP_MODE à enforce par défaut "
        f"(rollback opérateur possible via .env.prod), a trouvé : {env.get('CORE_CSP_MODE')!r}"
    )


def test_env_example_does_not_override_prod_csp_enforce():
    """Revue t15 (a) : `.env` naît de `.env.example` (bootstrap-env.sh) ; une ligne active
    `CORE_CSP_MODE=report-only` y écrasait le défaut `enforce` de l'overlay prod. Le mode reste
    documenté en commentaire, chaque compose garde son défaut (base report-only, prod enforce)."""
    active = documented_env_vars(include_commented=False)
    assert "CORE_CSP_MODE" not in active, (
        ".env.example ne doit pas fixer CORE_CSP_MODE (ligne commentée seulement)"
    )


def test_base_worker_defaults_csp_mode_to_report_only():
    env = services(BASE)["worker"].get("environment") or {}
    assert env.get("CORE_CSP_MODE") == "${CORE_CSP_MODE:-report-only}", (
        f"worker (base) doit fixer CORE_CSP_MODE à report-only par défaut "
        f"(GAP-72 ne visait que l'overlay prod), a trouvé : {env.get('CORE_CSP_MODE')!r}"
    )


def test_shell_nginx_conf_no_longer_hardcodes_its_own_csp():
    """SP-48/GAP-72 blocage 4 : shell/nginx.conf portait sa propre valeur
    Content-Security-Policy-Report-Only, reconnue fausse par son propre
    commentaire pour la topologie 'ports publiés directement' du fichier
    de base — retirée plutôt que resynchronisée indéfiniment avec la
    valeur Traefik (spec §3). Traefik (base et prod, cf. tests ci-dessus)
    est désormais la seule source de CSP dans toute topologie qui passe
    par lui — la seule documentée par ce dépôt."""
    content = (REPO / "shell/nginx.conf").read_text()
    # P10/SEC-17 : seule exception, la CSP de /embed/:token — jamais une valeur codée en dur,
    # toujours une variable alimentée par le cœur (auth_request_set).
    csp_lines = [ln.strip() for ln in content.splitlines() if "Content-Security-Policy" in ln]
    csp_lines = [ln for ln in csp_lines if not ln.startswith("#")]
    # Suivi revue t15 : + repli FERMÉ, constant, pour /embed/ hors alphabet du jeton.
    assert csp_lines == [
        "add_header Content-Security-Policy $gs_embed_frame_ancestors always;",
        "add_header Content-Security-Policy \"default-src 'none'; frame-ancestors 'none'\" always;",
        # REV-569 : même page fermée pour @embed_closed (échec du cœur).
        "add_header Content-Security-Policy \"default-src 'none'; frame-ancestors 'none'\" always;",
    ]


def test_embed_paths_outside_the_token_alphabet_fall_back_closed():
    """Suivi revue t15 : sous compose, le routeur Traefik `shell-embed` ne pose ni CSP ni
    X-Frame-Options ; un /embed/<x>/<y> qui ne passe pas par auth_request doit répondre
    fermé (404, CSP `frame-ancestors 'none'`, X-Frame-Options DENY). Vérifié sur nginx réel."""
    conf = (REPO / "shell" / "nginx.conf").read_text()
    block = conf[conf.index("location /embed/ {") :]
    block = block[: block.index("\n  }\n")]
    assert "add_header X-Frame-Options DENY always;" in block
    assert "frame-ancestors 'none'" in block
    assert "return 404;" in block


def test_shell_nginx_serves_mjs_cache_and_404_for_assets():
    """RC-4 (P04) : sans type `.mjs`, le worker MapLibre part en
    application/octet-stream + nosniff et ne démarre jamais (j12-001) ; sans
    `try_files =404` sous /assets/, un chunk périmé répond index.html en 200
    (t03-003) ; manifeste et fixtures E2E ne doivent pas être servis (t03-004).
    Vérifié empiriquement sur l'image construite (curl) ; ce test garde la
    configuration statique contre toute régression."""
    conf = (REPO / "shell/nginx.conf").read_text()
    assert "include /etc/nginx/mime.types;" in conf
    assert "text/javascript mjs;" in conf
    gzip_types = next(ln for ln in conf.splitlines() if "gzip_types" in ln)
    assert "text/javascript" in gzip_types
    assets = conf.split("location /assets/ {")[1].split("}")[0]
    assert "try_files $uri =404;" in assets
    immutable = next(ln for ln in assets.splitlines() if "immutable" in ln)
    assert "max-age=31536000, immutable" in immutable
    assert "always" not in immutable, "un 404 ne doit pas porter Cache-Control: immutable"
    assert 'Cache-Control "no-cache"' in conf
    # un add_header de location masque ceux du server : réinclure les en-têtes de sécurité
    snippet = "include /etc/nginx/snippets/security-headers.conf;"
    embed = "include /etc/nginx/snippets/security-headers-embed.conf;"
    sandbox = "include /etc/nginx/snippets/security-headers-sandbox.conf;"
    assert (
        conf.count(snippet) + conf.count(embed) + conf.count(sandbox)
        == conf.count("add_header Cache-Control") + 1
    )
    embed_block = conf.split("location ~ ^/embed/")[1].split("\n  }")[0]
    assert embed in embed_block
    # Repli terminal = redirection interne vers `location /` et ses en-têtes
    # (X-Frame-Options DENY en Helm) : /index.html doit rester non terminal.
    assert "try_files $uri /index.html =404;" in embed_block
    assert "rm -rf dist/.vite dist/fixtures" in (REPO / "shell/Dockerfile").read_text()


def test_shell_service_worker_is_never_cached_and_allowed_by_the_csp():
    """L8 (PWA de collecte) : un `sw.js` servi avec le Cache-Control du reste du shell (ou
    pire, `immutable`) figerait les clients sur un ancien shell — c'est le seul fichier dont la
    revalidation fait la mise à jour. Et la CSP (Traefik, puis Helm) doit autoriser le worker
    même origine : sans `worker-src 'self'`, le navigateur refuse l'enregistrement en silence."""
    conf = (REPO / "shell/nginx.conf").read_text()
    block = conf.split("location = /sw.js {")[1].split("}")[0]
    assert 'add_header Cache-Control "no-cache" always;' in block
    assert "immutable" not in block
    assert 'add_header Service-Worker-Allowed "/" always;' in block
    assert "include /etc/nginx/snippets/security-headers.conf;" in block, (
        "un add_header de location masque ceux du server : réinclure les en-têtes de sécurité"
    )
    assert "try_files $uri =404;" in block, "jamais de repli SPA (index.html) à la place du SW"
    # Le SW est émis dans dist/ (donc dans l'image) ; son manifeste aussi.
    assert (REPO / "shell/sw/sw.template.js").exists()
    assert (REPO / "shell/public/manifest.webmanifest").exists()
    from app.security.traefik_render import CspAllowlist, build_csp_value

    csp = build_csp_value(CspAllowlist(), frame_ancestors=True)
    assert "worker-src 'self'" in csp
    assert "default-src 'self'" in csp  # couvre manifest-src
    values = (REPO / "deploy/helm/geostudio/values.yaml").read_text()
    assert "worker-src 'self'" in values


def test_core_env_vars_extractor_has_not_silently_regressed_to_empty():
    """REV-076/F-tests-04 : core_env_vars() est la clé de voûte de
    test_every_core_env_var_is_wired_to_a_service — si elle régressait vers
    l'ensemble vide, ce test resterait vert par construction
    (unwired = vide - vide - exemptions = vide). Plancher choisi
    confortablement sous la mesure réelle (68 au 2026-09-06), jamais un
    nombre exact fragile."""
    found = core_env_vars()
    assert len(found) >= 60, (
        f"core_env_vars() n'a trouvé que {len(found)} variable(s) — "
        "régression probable de l'extraction AST, pas une baisse légitime "
        "du nombre de variables lues par core/app/"
    )
    for sentinel in ("CORE_AUTH_MODE", "S3_ATTACHMENTS_BUCKET"):
        assert sentinel in found, f"{sentinel} doit apparaître dans core_env_vars()"


def test_compose_substitutions_extractor_has_not_silently_regressed_to_empty():
    """Même garde que ci-dessus pour compose_substitutions(), clé de voûte
    de test_every_compose_substitution_is_documented."""
    found = compose_substitutions()
    assert len(found) >= 55, (
        f"compose_substitutions() n'a trouvé que {len(found)} variable(s) — "
        "régression probable de la regex ${VAR}, pas une baisse légitime"
    )


def test_documented_env_vars_extractor_has_not_silently_regressed_to_empty():
    """Même garde pour documented_env_vars(), y compris commentées."""
    found = documented_env_vars(include_commented=True)
    assert len(found) >= 65, (
        f"documented_env_vars() n'a trouvé que {len(found)} variable(s) — "
        "régression probable de la regex sur .env.example"
    )


def test_feature_health_gate_runs_in_ci():
    """SP-61 : un garde-fou qui n'est pas câblé dans la CI ne garde rien —
    piège n°2 de CLAUDE.md, « livré + testé + mergé ≠ câblé ».

    `"feature_health_cli.py" in ci` et `"--check" in ci` séparément ne
    prouvent rien : `--check` est un sous-texte banal qui apparaît ailleurs
    dans ce même fichier (`uv run ruff format --check .`), sans rapport avec
    ce job — falsifié en revue finale en changeant l'invocation réelle en
    `--write` : le test restait vert. Il faut les deux tokens sur la **même
    ligne**, dans l'invocation réelle du script."""
    ci = CI.read_text()
    lines_invoking_cli = [
        line for line in ci.splitlines() if "feature_health_cli.py" in line
    ]
    assert lines_invoking_cli, "aucune ligne n'invoque feature_health_cli.py dans la CI"
    assert any("--check" in line for line in lines_invoking_cli), (
        "feature_health_cli.py est invoqué en CI mais aucune de ses invocations "
        f"ne porte --check : {lines_invoking_cli}"
    )


def test_install_sh_writes_an_env_var_that_core_actually_reads_back():
    """`scripts/install.sh` crée le premier compte admin Keycloak et écrit son
    sub OIDC dans `.env` (`set_env_var CORE_ADMIN_SUBS "$ADMIN_SUB"`,
    core/tests/test_install_script.py couvre ce comportement en détail via un
    double docker/jq). Cette variable n'a de sens que si `core/app/` la relit
    au démarrage (`app/auth/dependency.py::admin_subs()`) : un renommage d'un
    seul des deux côtés romprait silencieusement le bootstrap du premier
    admin — aucune erreur, juste un compte jamais reconnu comme admin. Même
    classe de bug que test_every_core_env_var_is_wired_to_a_service, mais
    ancrée nommément sur `scripts/install.sh` : c'est cette référence
    littérale, dans le corps de ce test, à la constante `INSTALL_SH` que
    `scripts/feature_health/coverage_facts.py::deployability_rules()` sait
    reconnaître — sans elle, les deux fonctionnalités « premier compte admin »
    et « installeur guidé » de l'inventaire (`preuve: ["scripts/install.sh"]`)
    restent invisibles au sous-score `tests` quel que soit le nombre de tests
    de comportement écrits ailleurs (limite documentée en tête de
    coverage_facts.py : seule une règle de CE fichier compte pour une preuve
    `scripts/`)."""
    install_text = INSTALL_SH.read_text()
    written = set(re.findall(r'set_env_var\s+([A-Z0-9_]+)\s+"\$ADMIN_SUB"', install_text))
    assert written, (
        "install.sh ne semble plus écrire de variable d'environnement pour le "
        "sub admin créé (set_env_var ... \"$ADMIN_SUB\" introuvable) — "
        "régression du script ou de la regex de ce test"
    )
    read_back = core_env_vars()
    missing = written - read_back
    assert not missing, (
        f"install.sh écrit {sorted(written)} dans .env mais core/app/ ne les "
        f"relit jamais (os.environ.get(...)) : {sorted(missing)} — le "
        "bootstrap du premier admin serait silencieusement cassé"
    )


CODEQL_WORKFLOW = REPO / ".github/workflows/codeql.yml"
GITLEAKS_WORKFLOW = REPO / ".github/workflows/gitleaks.yml"
PROXMOX_PLAYBOOK = REPO / "deploy" / "ansible" / "playbook.yml"
SLO_RULES = REPO / "deploy" / "observability" / "grafana" / "provisioning" / "alerting" / "rules.yaml"
BACKUP_DOCKERFILE = REPO / "deploy" / "backup" / "Dockerfile"


def test_codeql_workflow_runs_on_push_and_pr_with_security_events_write():
    doc = yaml.safe_load(CODEQL_WORKFLOW.read_text())
    # Piège YAML 1.1 : une clé nue `on:` est résolue par PyYAML comme le
    # booléen True, jamais la chaîne "on" — vérifié empiriquement
    # (`yaml.safe_load` sur ce fichier donne `doc.keys() ==
    # ['name', True, 'jobs']`).
    on = doc[True]
    assert set(on["push"]["branches"]) >= {"main", "dev"}
    assert "pull_request" in on
    job = doc["jobs"]["analyze"]
    assert job["permissions"]["security-events"] == "write"
    assert set(job["strategy"]["matrix"]["language"]) == {"python", "javascript-typescript"}
    uses = [step.get("uses", "") for step in job["steps"]]
    assert any(u.startswith("github/codeql-action/init@") for u in uses)
    assert any(u.startswith("github/codeql-action/analyze@") for u in uses)


def test_gitleaks_workflow_scans_worktree_only_never_git_history():
    doc = yaml.safe_load(GITLEAKS_WORKFLOW.read_text())
    on = doc[True]
    assert set(on.keys()) == {"push", "pull_request"}, (
        "gitleaks.yml ne doit déclencher que sur push/pull_request — un "
        "schedule/workflow_dispatch inviterait à basculer `dir .` vers un "
        "scan d'historique qui retrouverait la clé age de test toujours "
        "présente dans l'historique public (cf. commentaire du fichier)."
    )
    scan_step = next(s for s in doc["jobs"]["scan"]["steps"] if "run" in s)
    run = scan_step["run"]
    assert "dir ." in run
    assert "git ." not in run
    assert scan_step.get("continue-on-error") is not True


def test_proxmox_playbook_provisions_and_deploys_geostudio():
    doc = yaml.safe_load(PROXMOX_PLAYBOOK.read_text())
    play = doc[0]
    assert play["hosts"] == "geostudio"
    tasks = [s for t in play["tasks"] for s in t.get("block", [t])]
    task_names = [t["name"] for t in tasks if "name" in t]
    install_tasks = [
        t for t in tasks if t.get("ansible.builtin.command", {}).get("cmd") == "./scripts/install.sh"
    ]
    assert len(install_tasks) == 2, (
        f"le playbook doit lancer scripts/install.sh en deux passes (avant/"
        f"après le reset de connexion post-installation Docker) : {task_names}"
    )
    assert any(
        t.get("ansible.builtin.git", {}).get("repo") == "{{ geostudio_repo_url }}"
        for t in play["tasks"]
    )


def test_playbook_shows_the_installer_output_when_a_pass_fails():
    """Revue T9 : les passes sont en `no_log` ; sans `rescue`, un échec après la génération de la
    clé age la cache (perdue : une relance dit « déjà configurée »)."""
    play = yaml.safe_load(PROXMOX_PLAYBOOK.read_text())[0]
    block = next(t for t in play["tasks"] if "block" in t)
    assert [t.get("register") for t in block["block"] if t.get("register")] == [
        "install_pass1",
        "install_pass2",
    ]
    shown = str(block["rescue"][0]["ansible.builtin.debug"]["msg"])
    for var in ("install_pass1.stdout_lines", "install_pass2.stdout_lines"):
        assert var in shown, var
    assert "ansible.builtin.fail" in block["rescue"][-1]


def test_backup_dockerfile_creates_and_chowns_backup_dir_before_switching_user():
    text = BACKUP_DOCKERFILE.read_text()
    mkdir_pos = text.find("mkdir -p /backup/archives /backup/work")
    user_pos = text.find("\nUSER backup")
    assert mkdir_pos != -1, "deploy/backup/Dockerfile doit créer /backup/{archives,work}"
    assert user_pos != -1, "deploy/backup/Dockerfile doit passer USER backup"
    assert mkdir_pos < user_pos, "/backup doit être créé/chown avant le passage non-root"
    chown_line = re.search(r"^RUN .*chown[^\n]*$", text, re.MULTILINE)
    assert chown_line is not None and "/backup" in chown_line.group(0)


def test_backup_dockerfile_builds_mc_per_target_arch_from_agpl_source():
    """SEC-11 : la release binaire de minio/mc (dernière publiée) embarque grpc 1.71.0 et la
    stdlib Go 1.24.6, tous deux CRITICAL corrigeables (CVE-2026-33186, CVE-2025-68121) ; aucune
    release amont ne les corrige, donc `mc` est recompilé depuis le MÊME tag (commit épinglé,
    AUD-112), grpc relevé, cross-compilé par $TARGETARCH (jamais sous QEMU). Historique conservé :
    dl.min.io répond 410 Gone, et son remplaçant /aistor/ sert un binaire « MinIO Enterprise
    License », en contradiction avec LICENSE-BACKUP.md et le LABEL de licence AGPL."""
    text = BACKUP_DOCKERFILE.read_text()
    assert "TARGETARCH" in text and "--platform=$BUILDPLATFORM" in text
    assert "dl.min.io" not in text, (
        "dl.min.io ne sert plus de binaire mc AGPL (410 Gone / licence Enterprise)."
    )
    assert "https://github.com/minio/mc" in text, "mc doit être compilé depuis github.com/minio/mc."
    assert re.search(r"^ARG MC_COMMIT=[0-9a-f]{40}$", text, re.M)
    assert 'test "$(git rev-parse HEAD)" = "${MC_COMMIT}"' in text
    assert re.search(r"^ARG GRPC_VERSION=1\.(79\.[3-9]|[89]\d)", text, re.M), "grpc >= 1.79.3"
    assert "releases/download" not in text, "le binaire amont embarque les CVE corrigées ici"


def test_slo_rules_cover_the_four_documented_slos_and_are_active():
    doc = yaml.safe_load(SLO_RULES.read_text())
    slo_group = next(g for g in doc["groups"] if g["name"] == "SLO")
    rules_by_uid = {r["uid"]: r for r in slo_group["rules"]}
    expected = {
        "slo-api-features-latency-p95": 200,
        "slo-core-tiles-latency-p95": 250,
        "slo-jobs-backlog": 50,
        "slo-api-5xx-rate": 0.01,
    }
    assert set(expected) <= set(rules_by_uid), sorted(set(expected) - set(rules_by_uid))
    for uid, threshold in expected.items():
        rule = rules_by_uid[uid]
        assert rule["isPaused"] is False, f"{uid} ne doit pas être en pause"
        assert "slo" in rule["labels"], f"{uid} doit porter un label slo (routage policies.yaml)"
        threshold_expr = next(d for d in rule["data"] if d["refId"] == "B")
        params = threshold_expr["model"]["conditions"][0]["evaluator"]["params"]
        expr = next(d for d in rule["data"] if d["refId"] == "A")["model"]["expr"]
        if "histogram_quantile" in expr:  # seuil porté par `> bool` (NaN déterministe)
            assert expr.endswith(f"> bool {threshold}") and params == [0], f"{uid}: {expr} / {params}"
        else:
            assert params == [threshold], f"{uid}: seuil attendu {threshold}, trouvé {params}"


OPENAPI = REPO / "core" / "openapi.json"
DASHBOARDS = REPO / "deploy/observability/grafana/provisioning/dashboards/custom"


def _alert_rules() -> dict:
    doc = yaml.safe_load(SLO_RULES.read_text())
    return {r["uid"]: r for g in doc["groups"] for r in g["rules"]}


def _observability_exprs() -> list[str]:
    exprs = [
        d["model"]["expr"]
        for r in _alert_rules().values()
        for d in r["data"]
        if "expr" in d.get("model", {})
    ]
    for f in DASHBOARDS.glob("*.json"):
        for panel in json.loads(f.read_text())["panels"]:
            exprs += [t["expr"] for t in panel.get("targets", []) if "expr" in t]
    return exprs


def test_http_label_filters_match_real_routes():
    """AUD-017 : FastAPIInstrumentor (semconv « old ») pose `http.target` =
    gabarit de route, jamais `http.route` (mesuré in-process, cf. plan
    SP-L3) ; et toute route vit sous /v1 depuis SP-57b. Un matcher `=~`
    Prometheus est ancré : une regex qui ne matche aucun chemin réel donne
    une série vide, donc une alerte muette pour toujours."""
    paths = list(json.loads(OPENAPI.read_text())["paths"])
    exprs = _observability_exprs()
    assert not any("http_route" in e for e in exprs), "libellé inexistant, utiliser http_target"
    regexes = [rx for e in exprs for rx in re.findall(r'http_target=~"([^"]+)"', e)]
    assert regexes, "au moins le SLO Features filtre sur http_target"
    for rx in regexes:
        assert any(re.fullmatch(rx, p) for p in paths), f"{rx} ne matche aucune route de l'OpenAPI"


# OPS-11 : plus aucune règle en `noDataState: OK`. Exception (décision du contrôleur, re-revue
# T9) : les latences sont en KeepLast — leur série naît au premier appel de la route, donc
# disparaît à CHAQUE redémarrage de core ; en Alerting elles sonnaient après chaque montée de
# version. La panne de core reste couverte par ops-service-up et slo-api-5xx-rate (Alerting).
NO_DATA_KEEP_LAST_RULES = {"slo-api-features-latency-p95", "slo-core-tiles-latency-p95"}


def test_latency_slos_never_mask_a_missing_series():
    """Revue T9 : `histogram_quantile(...) or vector(0)` répond 0 quand la série disparaît. Re-revue :
    trafic nul = NaN ; `> bool` le rend 0 quel que soit le traitement des NaN par Grafana (pas de
    `dropNN`, qui ferait de NaN un NoData). Pas d'évaluateur PromQL local : test structurel."""
    latency = {
        uid: next(d for d in rule["data"] if d["refId"] == "A")["model"]["expr"]
        for uid, rule in _alert_rules().items()
        if "histogram_quantile" in str(rule["data"])
    }
    assert set(latency) == NO_DATA_KEEP_LAST_RULES
    for uid, expr in latency.items():
        assert "or vector(" not in expr, uid
        assert re.search(r"\) > bool \d+$", expr), uid
        assert "dropNN" not in str(_alert_rules()[uid]), uid


def test_no_always_firing_test_rule_ships_in_production_rules():
    """§ 5 : la preuve du pipeline d'alerte est une alerte INJECTÉE pendant le job
    d'installation à froid (scripts/ci/cold-install.sh, Task 16 du plan v0.4-C, à venir), plus une
    règle `1 == 1` en pause."""
    doc = yaml.safe_load(SLO_RULES.read_text())
    assert [g["name"] for g in doc["groups"]] == ["SLO"]
    assert not any(r["labels"].get("severity") == "test" for r in _alert_rules().values())


def test_outage_rules_alert_on_no_data():
    """AUD-018 : 5 règles en `noDataState: OK` = core arrêté, aucune alerte. Aucune en OK."""
    for uid, rule in _alert_rules().items():
        expected = "KeepLast" if uid in NO_DATA_KEEP_LAST_RULES else "Alerting"
        assert rule["noDataState"] == expected, f"{uid}: noDataState={rule['noDataState']}"


def test_ops_rules_cover_cdc_lag_slot_wal_and_jobs():
    """AUD-035 : retard CDC, WAL retenu par le slot, échecs et âge des jobs."""
    rules = _alert_rules()
    for uid in ("ops-cdc-slot-inactive", "ops-cdc-slot-wal", "ops-jobs-failed", "ops-jobs-oldest-age"):
        assert uid in rules, uid
        assert rules[uid]["isPaused"] is False, uid
        assert "slo" in rules[uid]["labels"], f"{uid} : routage policies.yaml sur le label slo"


OTELCOL = REPO / "deploy" / "observability" / "otelcol-config.yaml"


def test_availability_rule_covers_scraped_targets_and_http_probes():
    """OPS-11 : core/worker poussent en OTLP, aucun `up` Prometheus ne les couvre ; le collecteur
    sonde donc leurs /health (httpcheck) et la règle unit `up` (cibles scrapées) et ces sondes."""
    rule = _alert_rules()["ops-service-up"]
    expr = next(d for d in rule["data"] if d["refId"] == "A")["model"]["expr"]
    assert "up{" in expr
    # Revue T10 : nom et label mesurés (otel-lgtm 0.42.0, pas de `_ratio`) ; fenêtre bornée, sinon
    # la série 2xx de la panne (sans http_status_code) restait à 0 cinq minutes après le retour.
    assert 'last_over_time(httpcheck_status{http_status_class="2xx"}[1m])' in expr
    assert "_ratio" not in expr and "__name__" not in expr
    threshold = next(d for d in rule["data"] if d["refId"] == "B")["model"]["conditions"][0]["evaluator"]
    assert threshold == {"type": "lt", "params": [1]}
    assert rule["noDataState"] == "Alerting" and rule["isPaused"] is False
    cfg = yaml.safe_load(OTELCOL.read_text())
    endpoints = {t["endpoint"] for t in cfg["receivers"]["httpcheck/geostudio"]["targets"]}
    assert {"http://core:8200/health", "http://shell:8300/", "http://minio:9000/minio/health/live"} <= endpoints
    assert "httpcheck/geostudio" in cfg["service"]["pipelines"]["metrics"]["receivers"]


ASTREINTE_RUNBOOK = REPO / "docs/runbooks/2026-10-17-astreinte-alertes.md"


def test_every_alert_rule_links_to_its_runbook_section():
    """AUD-039 : une alerte sans consigne réveille quelqu'un qui ne sait pas
    quoi faire. Chaque règle active pointe vers sa section du runbook, qui
    existe."""
    sections = set(re.findall(r"^## (\S+)$", ASTREINTE_RUNBOOK.read_text(), re.M))
    prefix = (
        "https://github.com/tlenenao/geostudio/blob/main/docs/runbooks/"
        f"{ASTREINTE_RUNBOOK.name}#"
    )
    for uid, rule in _alert_rules().items():
        if rule.get("isPaused"):
            continue
        assert rule["annotations"].get("runbook_url") == prefix + uid, uid
        assert uid in sections, f"section « ## {uid} » absente du runbook"


ALERT_DRILL_SH = REPO / "scripts/replay/alert-drill.sh"


def test_alert_drill_replays_the_real_alerting_provisioning():
    """O10 : le runbook d'astreinte proposait un POST sur l'Alertmanager de Grafana, refusé par
    Grafana 13 (400, R07) : la vérification de bout en bout ne marchait pas. Le drill passe par une
    règle sonde (label slo → politique → contact point) avec le provisioning réel du compose."""
    script = ALERT_DRILL_SH.read_text()
    compose = yaml.safe_load(BASE.read_text())
    mounts = [v for v in compose["services"]["otel-lgtm"]["volumes"] if "/alerting" in v]
    assert mounts and all(f'"$PWD/{m.removeprefix("./")}"' in script for m in mounts)
    assert "rule-groups/probe" in script and '\\"slo\\":\\"probe\\"' in script
    assert "ALERT_DRILL_FALSIFY" in script and "delay_s" in script
    runbook = ASTREINTE_RUNBOOK.read_text()
    assert "api/v2/alerts" not in runbook
    assert "scripts/replay/alert-drill.sh" in runbook


def test_publish_edge_triggers_only_on_merge_to_main():
    """Rebuild sur CHAQUE exécution de CI (chaque push, chaque PR) inonderait
    le registre d'images pour des commits jamais mergés — vérifié contre
    `release.yml` réel que rien de tel n'existe aujourd'hui (déclenché
    seulement par `push: tags:`, jamais par `branches:`), ce qui a
    précisément laissé geostudio-titiler sans jamais être construit.
    Décision actée (arbitrage utilisateur, plus resserrée que la spec §2.3
    qui envisageait dev+main) : un tag `edge` reconstruit sur MERGE vers
    `main` UNIQUEMENT — `dev` (branche de travail quotidienne, cf.
    CLAUDE.md) reste hors de ce déclencheur pour ne pas rebuild les 9
    images à chaque commit de la journée, seulement à chaque promotion
    réelle vers `main`."""
    assert PUBLISH_EDGE.exists(), "attendu : .github/workflows/publish-edge.yml"
    doc = yaml.safe_load(PUBLISH_EDGE.read_text())
    # PyYAML résout la clé `on:` non quotée en booléen `True` (YAML 1.1) —
    # vérifié empiriquement contre release.yml réel, cf. commentaire de
    # test_build_and_push_matrix_lives_in_the_reusable_workflow ci-dessus.
    on = doc[True]
    branches = set(on["push"]["branches"])
    assert branches == {"main"}, f"déclencheur inattendu : {branches}"
    assert "pull_request" not in on, (
        "publish-edge.yml ne doit jamais se déclencher sur une PR — "
        "seulement sur un merge réel vers main"
    )


def test_publish_edge_calls_the_reusable_workflow_with_the_edge_tag():
    doc = yaml.safe_load(PUBLISH_EDGE.read_text())
    job = doc["jobs"]["build-and-push"]
    assert job.get("uses") == "./.github/workflows/_build-and-push.yml"
    with_inputs = job["with"]
    assert with_inputs["image_tag"] == "edge"
    assert with_inputs["also_tag_latest"] is False
    assert with_inputs["run_scans"] is False


def test_publish_edge_verifies_all_images_landed():
    doc = yaml.safe_load(PUBLISH_EDGE.read_text())
    verify = doc["jobs"].get("verify-published")
    assert verify is not None, "publish-edge.yml doit avoir un job verify-published"
    assert verify["needs"] == "build-and-push" or "build-and-push" in verify["needs"]
    runs = " ".join(step.get("run", "") for step in verify["steps"])
    assert "check_published_images.py edge" in runs


def test_release_yml_verifies_all_images_landed_under_the_pushed_tag():
    """geostudio-titiler était déclaré dans la matrice mais jamais publié
    sous v0.1.0 (404 anonyme réel sur GHCR) — aucune étape de release.yml
    ne le détectait avant ce garde-fou."""
    doc = yaml.safe_load(RELEASE.read_text())
    verify = doc["jobs"].get("verify-published")
    assert verify is not None, "release.yml doit avoir un job verify-published"
    assert verify["needs"] == "build-and-push" or "build-and-push" in verify["needs"]
    runs = " ".join(step.get("run", "") for step in verify["steps"])
    envs = " ".join(str(step.get("env", "")) for step in verify["steps"])
    assert "check_published_images.py" in runs
    # `github.ref_name` est passé par `env:` (revue finale, M1 : éviter
    # d'interpoler une expression GitHub directement dans un `run:` shell)
    # plutôt qu'interpolé en dur dans le script.
    assert "github.ref_name" in envs
    assert "IMAGE_TAG" in runs


_GITHUB_PERMISSION_LEVELS = {"none": 0, "read": 1, "write": 2}


def _permissions_shortfall(caller: dict, callee: dict) -> list[str]:
    """Retourne les scopes où `caller` accorde moins que ce que `callee`
    déclare — GitHub refuse un appel `uses:` réutilisable dont le job
    appelé demande plus de permissions que l'appelant n'en accorde,
    validation statique au démarrage du run (avant l'exécution de la
    moindre étape). Trouvé en revue finale (C1) : `publish-edge.yml`
    n'accordait pas `security-events: write`, requis par
    `_build-and-push.yml` (utilisé seulement quand `run_scans: true`, mais
    la validation ne tient pas compte des `if:` conditionnels)."""
    shortfall = []
    for scope, required_level in callee.items():
        granted_level = _GITHUB_PERMISSION_LEVELS.get(caller.get(scope, "none"), 0)
        if granted_level < _GITHUB_PERMISSION_LEVELS.get(required_level, 0):
            shortfall.append(scope)
    return shortfall


def test_every_caller_of_build_and_push_grants_at_least_its_permissions():
    callee_permissions = load_yaml(BUILD_AND_PUSH)["jobs"]["build-and-push"]["permissions"]

    for caller_path in (RELEASE, PUBLISH_EDGE):
        doc = yaml.safe_load(caller_path.read_text())
        caller_permissions = doc["jobs"]["build-and-push"].get("permissions") or {}
        shortfall = _permissions_shortfall(caller_permissions, callee_permissions)
        assert shortfall == [], (
            f"{caller_path.name} n'accorde pas assez de permissions au job "
            f"build-and-push de {BUILD_AND_PUSH.name} : manque {shortfall}"
        )


# ─── Câblage du worker (RC-2, P02) ───────────────────────────────────────
# OPS-14 : les workers passent par scripts.run_worker (mêmes options que le CLI procrastinate).
_WORKER_Q_RE = re.compile(
    r"(?:procrastinate\s+--app\s+app\.jobs\.app\s+worker|scripts\.run_worker)\b[^\"]*?-q\s+([a-z0-9,]+)"
)


def _task_decorators() -> list[tuple[pathlib.Path, str, dict]]:
    """(module, nom de fonction, kwargs littéraux) de chaque `@app.task(...)`
    de `core/app/` ; `periodic=True` si la fonction porte aussi `@app.periodic`."""
    found = []
    for module in CORE_APP.rglob("*.py"):
        for node in ast.walk(ast.parse(module.read_text())):
            if not isinstance(node, ast.FunctionDef):
                continue
            kwargs, periodic = None, False
            for dec in node.decorator_list:
                if not isinstance(dec, ast.Call) or not isinstance(dec.func, ast.Attribute):
                    continue
                if dec.func.attr == "task":
                    kwargs = {k.arg: ast.literal_eval(k.value) for k in dec.keywords}
                elif dec.func.attr == "periodic":
                    periodic = True
            if kwargs is not None:
                found.append((module, node.name, {**kwargs, "periodic": periodic}))
    return found


def _consumed_queues(*compose_paths: pathlib.Path) -> set[str]:
    consumed: set[str] = set()
    for path in compose_paths:
        for service in services(path).values():
            command = service.get("command")
            if isinstance(command, list):
                command = " ".join(command)
            for m in _WORKER_Q_RE.finditer(command if isinstance(command, str) else ""):
                consumed |= set(m.group(1).split(","))
    return consumed


def test_every_declared_queue_is_consumed_by_a_deployed_worker():
    """c02-003 : la file `harvest` n'avait aucun consommateur — le
    moissonnage restait `pending` pour toujours."""
    declared = {kw["queue"] for _, _, kw in _task_decorators() if "queue" in kw}
    missing = declared - _consumed_queues(BASE)
    assert not missing, f"files déclarées par une tâche mais sur aucun `-q` du compose : {sorted(missing)}"


def test_etl_queue_carries_only_pipeline_runs():
    """AUD-029 : la file `etl` est consommée par le seul `etl-worker` (runs isolés,
    mémoire bornée) ; une tâche de maintenance qui s'y glisse partagerait son budget."""
    offenders = [
        f"{module.relative_to(CORE_APP)}:{name}"
        for module, name, kw in _task_decorators()
        if kw.get("queue") == "etl" and module != CORE_APP / "pipelines/jobs.py"
    ]
    assert not offenders, offenders


def test_every_task_module_is_registered_in_the_worker_import_paths():
    """c02-004 : `app.compliance.jobs` absent d'`import_paths` — la tâche
    était déférable par l'API mais inconnue du worker."""
    tree = ast.parse((CORE_APP / "jobs/__init__.py").read_text())
    registered = {
        elt.value
        for node in ast.walk(tree)
        if isinstance(node, ast.keyword) and node.arg == "import_paths"
        for elt in node.value.elts
    }
    modules = {
        ".".join(m.relative_to(CORE_APP.parent).with_suffix("").parts)
        for m, _, _ in _task_decorators()
    }
    assert not modules - registered, f"modules de tâches hors import_paths : {sorted(modules - registered)}"


def test_worker_environment_mirrors_core_for_task_flags():
    """j06b-005 : un run de connecteur à secret, un e-mail d'alerte, un
    rapport planifié tournent dans `worker` — qui ne recevait pas ces
    variables, que `core` a."""
    worker_env = services(BASE)["worker"]["environment"]
    for var in (
        "CORE_SECRETS_MASTER_KEY",
        "CORE_EXPORT_ENABLED",
        "CORE_READ_ONLY_MODE",
        "CORE_PIPELINE_FILE_IO_ENABLED",
        "CORE_PIPELINE_EXPERIMENTAL_OPS_ENABLED",
    ):
        assert var in worker_env, f"`worker` ne reçoit pas {var}"


def test_worker_runs_jobs_concurrently():
    """c09-001/t03b-002 : concurrence 1 = un run long bloque tous les jobs."""
    command = services(BASE)["worker"]["command"]
    assert re.search(r"worker\s+(-c|--concurrency)\s+\S+", command), "worker sans `-c`"


@pytest.mark.parametrize("name", ["worker", "etl-worker", "export-worker"])
def test_workers_get_a_long_stop_grace_period_and_a_shorter_graceful_timeout(name):
    """AUD-027 : le `stop_grace_period` par défaut de Compose (10 s) SIGKILL un
    job long en plein SIGTERM. Valeur résolue (piège n°2), et le délai de
    graceful de procrastinate reste sous la période de grâce du conteneur."""
    svc = services(BASE)[name]
    grace = re.sub(r"\$\{CORE_WORKER_STOP_GRACE:-(\d+)\}", r"\1", str(svc.get("stop_grace_period")))
    assert grace.endswith("s") and int(grace[:-1]) >= 300, grace
    cmd = svc["command"]
    cmd = cmd if isinstance(cmd, str) else " ".join(cmd)
    m = re.search(r"worker\s[^\n]*--shutdown-graceful-timeout\s+(\S+)", cmd)
    assert m, f"{name}: worker sans --shutdown-graceful-timeout sur la ligne `worker`"
    assert int(_resolve_effective_value(m.group(1), "CORE_WORKER_GRACEFUL")) < int(grace[:-1])
    documented = documented_env_vars(include_commented=False)
    assert {"CORE_WORKER_STOP_GRACE", "CORE_WORKER_GRACEFUL"} <= documented


def test_sh_c_worker_commands_exec_procrastinate_so_sigterm_reaches_it():
    """AUD-027 : sans `exec`, `sh` reste PID 1 et ignore SIGTERM -> l'arrêt gracieux
    ne s'applique jamais (SIGKILL au bout du délai)."""
    offenders, checked = [], set()
    for compose in (BASE, PROD):
        for name, svc in services(compose).items():
            cmd = svc.get("command")
            if not isinstance(cmd, str):
                continue
            argv = shlex.split(cmd)
            if argv[:2] == ["sh", "-c"] and "scripts.run_worker" in argv[2]:
                checked.add(name)
                if not re.search(r"exec (env -u \S+ )*python -m scripts\.run_worker", argv[2]):
                    offenders.append(f"{compose.name}:{name}")
    assert not offenders, offenders
    assert {"worker", "etl-worker"} <= checked, checked  # jamais vacant (OPS-14)


MIGRATOR_ENV = "CORE_MIGRATION_DATABASE_URL"


def _drops_migrator_before_exec(cmd: object) -> bool:
    """Le processus long est lancé par `exec env -u CORE_MIGRATION_DATABASE_URL …` (toutes
    les occurrences de `exec`, au moins une) : seule l'étape de démarrage voit le DSN."""
    text = " ".join(cmd) if isinstance(cmd, list) else str(cmd or "")
    execs = re.findall(r"\bexec\s+(\S+(?:\s+\S+){0,2})", text)
    return bool(execs) and all(e == f"env -u {MIGRATOR_ENV}" for e in execs)


def test_long_running_processes_drop_the_migrator_credentials():
    """Revue finale sec (I2) : `geostudio_migrator` possède audit_log (DISABLE TRIGGER, DROP).
    core (alembic), worker et etl-worker (ensure_procrastinate_schema) n'en ont besoin qu'au
    démarrage ; uvicorn, procrastinate et les sous-processus ETL ne doivent pas en hériter."""
    base, prod = services(BASE), services(PROD)
    offenders, holders = [], []
    for name in base.keys() | prod.keys():
        env = {**_env_of(base.get(name, {})), **_env_of(prod.get(name, {}))}
        if not env.get(MIGRATOR_ENV):
            continue
        holders.append(name)
        cmd = prod.get(name, {}).get("command") or base.get(name, {}).get("command")
        if not _drops_migrator_before_exec(cmd):
            offenders.append(name)
    assert {"core", "worker", "etl-worker"} <= set(holders), holders
    assert offenders == [], offenders


def test_periodic_tasks_carry_a_queueing_lock():
    """c09-002 : sans `queueing_lock`, un tick en retard s'empile derrière
    le précédent (les ticks périodiques s'accumulent sous charge)."""
    unlocked = [
        f"{m.name}:{n}"
        for m, n, kw in _task_decorators()
        if kw["periodic"] and not kw.get("queueing_lock")
    ]
    assert not unlocked, f"tâches périodiques sans queueing_lock : {unlocked}"


def test_public_s3_endpoint_wired_wherever_links_are_signed():
    """RC-13 : dès qu'un export (rapports/export classique, export d'app) est
    allumable, `core` et `worker` — qui signent les liens remis au navigateur
    ou à un destinataire externe — reçoivent S3_PUBLIC_ENDPOINT_URL ; sinon les
    liens sont signés sur http://minio:9000. Et MinIO porte son CORS global
    (RC-3 : pas d'API PutBucketCors)."""
    services_ = services(BASE)
    for name in ("core", "worker", "export-worker"):
        assert "S3_PUBLIC_ENDPOINT_URL" in services_[name]["environment"], name
    assert "MINIO_API_CORS_ALLOW_ORIGIN" in services_["minio"]["environment"]
    assert {"S3_PUBLIC_ENDPOINT_URL", "MINIO_CORS_ALLOW_ORIGIN"} <= documented_env_vars()


def test_every_empty_default_secret_is_generated_by_bootstrap_env():
    """P08 / RC-3 : un `*_SECRET: ${X:-}` du compose (défaut vide) lu par une
    route active doit être généré par scripts/bootstrap-env.sh, sinon la
    capacité (liens de partage, export d'app, passerelle admin) est morte sur
    toute installation standard (j13-001)."""
    text = BASE.read_text() + PROD.read_text()
    empty_default = set(re.findall(r"^\s*(\w+_SECRET):\s*\$\{\1:-\}", text, re.MULTILINE))
    assert {
        "CORE_EXPORT_TOKEN_SECRET",
        "CORE_SHARE_LINK_TOKEN_SECRET",
        "CORE_ADMIN_TOOLS_TOKEN_SECRET",
    } <= empty_default
    # SEC-05 : vide = synchro Keycloak coupée, état voulu hors install.sh. Ce secret n'a de sens
    # qu'avec le client `geostudio-identity-sync`, créé par install.sh/upgrade.sh
    # (scripts/lib/common.sh), qui le génère alors ; bootstrap-env.sh ne crée pas ce client.
    empty_default -= {"CORE_IDENTITY_SYNC_CLIENT_SECRET"}
    assert "CORE_IDENTITY_SYNC_CLIENT_SECRET" in (REPO / "scripts/lib/common.sh").read_text()
    bootstrap = BOOTSTRAP_ENV_SH.read_text()
    missing = sorted(v for v in empty_default if v not in bootstrap)
    assert not missing, f"secrets à défaut vide non générés par bootstrap-env.sh : {missing}"


def test_grafana_admin_password_is_generated_and_wired():
    """L'image otel-lgtm garde admin/admin sans GF_SECURITY_ADMIN_PASSWORD (joignable derrière la
    passerelle /admin/grafana) ; l'API d'alerting (alerte injectée de la CI) en a besoin."""
    env = services(BASE)["otel-lgtm"]["environment"]
    assert env["GF_SECURITY_ADMIN_PASSWORD"] == "${GRAFANA_ADMIN_PASSWORD:-}"
    assert "GRAFANA_ADMIN_PASSWORD" in BOOTSTRAP_ENV_SH.read_text()
    assert "GRAFANA_ADMIN_PASSWORD" in (REPO / "scripts/lib/common.sh").read_text()
    assert "GRAFANA_ADMIN_PASSWORD" in documented_env_vars(include_commented=False)


def test_release_tag_images_and_deployed_revision_move_together():
    """P08.01 : le playbook clone le tag `geostudio_version` (pas `main`), le
    passe à l'installeur, les group_vars suivent GEOSTUDIO_VERSION de
    .env.example, et release.yml refuse un tag qui n'a pas bumpé cette valeur."""
    env_version = re.search(r"^GEOSTUDIO_VERSION=(\S+)$", ENV_EXAMPLE.read_text(), re.MULTILINE)
    assert env_version, ".env.example doit fixer GEOSTUDIO_VERSION"
    for target in ("oci", "proxmox"):
        gv = yaml.safe_load((REPO / f"deploy/{target}/ansible/group_vars/all.yml").read_text())
        assert gv["geostudio_version"] == env_version.group(1), target
    playbook = (REPO / "deploy/ansible/playbook.yml").read_text()
    assert 'version: "{{ geostudio_version }}"' in playbook
    assert "version: main" not in playbook
    assert 'GEOSTUDIO_VERSION: "{{ geostudio_version }}"' in playbook
    doc = yaml.safe_load(RELEASE.read_text())
    for job in ("test-gate", "test-gate-arm64"):
        assert doc["jobs"][job]["needs"] == "verify-tag", job
    steps = " ".join(s.get("run", "") for s in doc["jobs"]["verify-tag"]["steps"])
    # la porte délègue à check_versions.py, qui lit GEOSTUDIO_VERSION de .env.example (CORE-15)
    assert "scripts/check_versions.py" in steps and "merge-base --is-ancestor" in steps
    assert "GEOSTUDIO_VERSION" in (REPO / "scripts/check_versions.py").read_text()
    assert "ci.yml" in steps


def test_traefik_reaches_docker_only_through_an_isolated_read_only_socket_proxy():
    """P08.07 : seul le proxy monte docker.sock, dans le fichier de base comme en production ;
    il n'est joignable que par Traefik (réseau interne dédié) : `inspect` expose l'environnement,
    donc les secrets, de tous les conteneurs."""
    base = services(BASE)
    for path in (BASE, PROD):
        for name, svc in services(path).items():
            mounts = [v for v in svc.get("volumes", []) if "docker.sock" in str(v)]
            assert not mounts or name == "docker-socket-proxy", f"{path.name}: {name}"
    for path in (BASE, PROD):
        command = services(path)["traefik"]["command"]
        assert "--providers.docker.endpoint=tcp://docker-socket-proxy:2375" in command, path.name
    proxy = base["docker-socket-proxy"]
    assert not proxy.get("ports")
    env = {k: str(v) for k, v in proxy["environment"].items()}
    assert env["CONTAINERS"] == "1" and env["POST"] == "0"
    assert not {"EXEC", "IMAGES", "VOLUMES", "NETWORKS", "SERVICES"} & env.keys()
    assert proxy["networks"] == ["docker-api"]
    members = {n for n, s in base.items() if "docker-api" in s.get("networks", [])}
    assert members == {"docker-socket-proxy", "traefik"}
    assert load_yaml(BASE)["networks"]["docker-api"]["internal"] is True
    for name in members:  # l'overlay ne doit pas rouvrir le réseau
        assert "networks" not in services(PROD).get(name, {})


def test_every_base_host_port_is_closed_to_the_network_by_default():
    """« Essayer en cinq minutes » tourne en auth mock avec des comptes de démo : rien ne doit
    être joignable depuis le réseau sans choix explicite (GEOSTUDIO_BIND_ADDRESS)."""
    closed = ("127.0.0.1:", "${GEOSTUDIO_BIND_ADDRESS:-127.0.0.1}:")
    for name, svc in services(BASE).items():
        for port in svc.get("ports", []):
            assert str(port).startswith(closed), f"{name}: port {port!r} exposé sur 0.0.0.0"


def test_env_file_copies_are_private_and_ignored_by_git(tmp_path):
    """#391 : `.env` porte tous les secrets — ses copies temporaires aussi."""
    for name in (".env.new", ".env.bak", ".env.Xy12ab"):
        assert subprocess.run(["git", "check-ignore", "-q", name], cwd=REPO).returncode == 0, name
    assert subprocess.run(["git", "check-ignore", "-q", ".env.example"], cwd=REPO).returncode == 1
    (tmp_path / ".env").write_text("A=1\n")
    script = (
        f'umask 022; . "{REPO}/scripts/lib/common.sh"; '
        'awk() { stat -Lc %a /proc/self/fd/1 >&2; command awk "$@"; }; set_env_var A 2'
    )
    run = subprocess.run(
        ["bash", "-c", script], cwd=tmp_path, check=True, capture_output=True, text=True
    )
    assert run.stderr.strip() == "600"
    assert (tmp_path / ".env").read_text() == "A=2\n"
    assert sorted(p.name for p in tmp_path.iterdir()) == [".env"]


def test_keycloak_realm_scopes_dynamic_client_registration_with_trusted_hosts():
    """REV-415 : DCR anonyme fermé par défaut (aucun hôte de confiance, hôte émetteur exigé :
    Keycloak répond « Host not trusted » à toute demande, vérifié sur 26.8.2) ; l'ouverture est
    un opt-in de l'opérateur (KEYCLOAK_MCP_DCR_TRUSTED_HOSTS, ligne commentée), documenté."""
    realm = json.loads(KEYCLOAK_REALM_JSON.read_text())
    policies = realm["components"][
        "org.keycloak.services.clientregistration.policy.ClientRegistrationPolicy"
    ]
    trusted = [
        p for p in policies if p["providerId"] == "trusted-hosts" and p["subType"] == "anonymous"
    ]
    assert len(trusted) == 1
    config = trusted[0]["config"]
    assert config.get("trusted-hosts", []) == []
    assert config["host-sending-registration-request-must-match"] == ["true"]
    assert config["client-uris-must-match"] == ["true"]
    assert "KEYCLOAK_MCP_DCR_TRUSTED_HOSTS" not in documented_env_vars(include_commented=False)
    assert "KEYCLOAK_MCP_DCR_TRUSTED_HOSTS" in documented_env_vars()
    assert "KEYCLOAK_MCP_DCR_TRUSTED_HOSTS" in (REPO / "deploy/keycloak/README.md").read_text()


# ─── P17 : passerelle d'administration (RC-14) ─────────────────────────


def _env_of(service: dict) -> dict[str, str]:
    env = service.get("environment") or {}
    if isinstance(env, list):
        env = dict(e.split("=", 1) for e in env)
    return {k: str(v) for k, v in env.items()}


@pytest.mark.parametrize("compose", [BASE, PROD], ids=["base", "prod"])
def test_no_service_behind_admin_auth_exposes_anonymous_admin(compose):
    """j09b-007 : un service derrière `admin-auth@docker` ne doit pas ouvrir
    un rôle anonyme Admin. Grafana (otel-lgtm) est anonyme-Admin par défaut
    dans son image : le rôle doit être posé explicitement et != Admin."""
    for name, service in services(compose).items():
        labels = _traefik_labels(service)
        gated = any("admin-auth@docker" in v for k, v in labels.items() if k.endswith(".middlewares"))
        if not gated:
            continue
        # l'overlay prod hérite l'environnement de la base (fusion par clé)
        role = {**_env_of(services(BASE).get(name, {})), **_env_of(service)}.get(
            "GF_AUTH_ANONYMOUS_ORG_ROLE"
        )
        if name == "otel-lgtm":
            assert role not in (None, "Admin"), f"{name} ({compose.name}) : rôle anonyme {role!r}"
        else:
            assert role != "Admin", f"{name} ({compose.name}) expose un rôle anonyme Admin"


@pytest.mark.parametrize("compose", [BASE, PROD], ids=["base", "prod"])
def test_grafana_router_is_not_under_dynamic_csp(compose):
    """j09b-008 : Grafana embarque des scripts en ligne, `script-src 'self'` les bloque."""
    labels = _traefik_labels(services(compose)["otel-lgtm"])
    assert "csp-dynamic@file" not in _router_middlewares(labels, "grafana")


@pytest.mark.parametrize("compose", [BASE, PROD], ids=["base", "prod"])
def test_core_redirects_admin_launch_to_gateway_origin(compose):
    """j08b-006 : sans origine de passerelle, le lancement retombe sur le cœur (404)."""
    assert _env_of(services(compose)["core"]).get("CORE_ADMIN_TOOLS_GATEWAY_URL", "").startswith("https://")


def test_minio_console_flag_matches_published_port():
    """j08b-009 : le lien console MinIO n'est affiché que si le port est publié."""
    assert services(BASE)["minio"].get("ports")
    assert _env_of(services(BASE)["core"])["CORE_MINIO_CONSOLE_PUBLISHED"] == "true"
    assert not services(PROD)["minio"].get("ports")
    assert _env_of(services(PROD)["core"])["CORE_MINIO_CONSOLE_PUBLISHED"] == "false"


def test_titiler_landing_is_patched_for_starlette_1():
    """j08b-005 : sans correctif, starlette 1.x casse la landing de titiler 0.18.4 (500) ;
    starlette 0.x garde des failles « high »."""
    pins = (REPO / "deploy/titiler/requirements.txt").read_text()
    if "titiler-application==0.18.4" in pins:
        assert re.search(r"^starlette==[1-9]", pins, re.M)
        assert "TemplateResponse(\\n        request," in (REPO / "deploy/titiler/Dockerfile").read_text()


# P27.14 : un service long-vivant sans restart ni sonde plante en silence.
# Exemptions = tâches one-shot, ou images sans shell (aucune sonde CMD possible).
LONG_LIVED_EXEMPTIONS = {
    "appexport-runtime-builder": "one-shot (build du runtime, aucun restart voulu)",
    "csp-dynamic-conf-init": "one-shot (init de propriété du volume)",
    "minio-data-init": "one-shot (chown du volume minio-data, AUD-179)",
    "minio-init": "one-shot (comptes MinIO par service, REV-438)",
    "db-init": "one-shot (rôles Postgres à moindre privilège, SEC-02)",
    "keycloak-db-check": "one-shot (garde de migration de la base Keycloak, SEC-02)",
    "docker-socket-proxy": "image sans shell ni wget : sonde impossible (restart seul)",
}


def test_every_long_lived_service_has_restart_and_healthcheck():
    base, prod = services(BASE), services(PROD)
    missing = []
    for name in sorted(set(base) | set(prod)):
        if name in LONG_LIVED_EXEMPTIONS:
            continue
        merged = {**base.get(name, {}), **prod.get(name, {})}
        if merged.get("restart") != "unless-stopped":
            missing.append(f"{name}: restart")
        if "healthcheck" not in merged:
            missing.append(f"{name}: healthcheck")
    assert not missing, missing


def test_backup_healthcheck_probes_last_success_freshness():
    hc = services(PROD)["backup"]["healthcheck"]["test"]
    assert ".last_success" in " ".join(hc) and "-mmin -1560" in " ".join(hc)
    assert ".last_success" in BACKUP_SH.read_text()


def test_worker_gets_the_same_quota_env_as_core():
    """P26.03 (RC-12) : les jobs du worker créent items/collections ; sans
    ces variables sur `worker`, le quota ne s'y applique jamais."""
    svc = services(BASE)
    for var in (
        "CORE_QUOTAS_ENABLED",
        "CORE_QUOTA_MAX_ITEMS_PER_TENANT",
        "CORE_QUOTA_MAX_COLLECTIONS_PER_TENANT",
        "CORE_QUOTA_MAX_STORAGE_BYTES_PER_TENANT",
        "CORE_QUOTA_MAX_USERS_PER_TENANT",
        "CORE_QUOTA_MAX_ACTIVE_RUNS_PER_TENANT",
    ):
        for name in ("core", "worker"):
            assert var in (svc[name].get("environment") or {}), f"{var} absent de `{name}`"


def test_core_trusted_proxies_is_wired_documented_and_not_a_wildcard(monkeypatch):
    """REV-299a (piège n°2) : la variable est dans l'environment: du service
    core, documentée dans .env.example, et sa valeur résolue n'est jamais
    « * » (X-Forwarded-For forgeable)."""
    raw = services(BASE)["core"]["environment"]["CORE_TRUSTED_PROXIES"]
    value = _resolve_effective_value(str(raw), "CORE_TRUSTED_PROXIES")
    assert value and value != "*"
    assert "10.0.0.0/8" in value
    # REV-323 A : réseau Docker en IPv6 (ULA fc00::/7) ; défaut du code identique.
    assert "fc00::/7" in value
    from app.main import trusted_proxy_hosts

    monkeypatch.delenv("CORE_TRUSTED_PROXIES", raising=False)
    assert value == trusted_proxy_hosts()
    assert "CORE_TRUSTED_PROXIES" in documented_env_vars()


def test_s3_public_endpoint_has_a_dev_default_and_a_startup_guard():
    """REV-315 : `.env.example` fournit une URL publique utilisable en dev, et le
    cœur refuse de démarrer sans elle hors CORE_ENV=development ; chaque service
    qui signe des liens (core, worker, export-worker) la reçoit."""
    env = (REPO / ".env.example").read_text()
    assert re.search(r"^S3_PUBLIC_ENDPOINT_URL=https?://\S+", env, re.M)
    assert "require_public_s3_endpoint()" in (REPO / "core/app/main.py").read_text()
    for name in ("core", "worker", "export-worker"):
        assert "S3_PUBLIC_ENDPOINT_URL" in services(BASE)[name]["environment"], name


def test_env_example_dev_env_and_localhost_s3_are_labelled_dev_only():
    """REV-315 : `.env.example` est copié tel quel en `.env` ; `CORE_ENV=development`
    neutralise la garde S3. Tant qu'il porte les deux défauts de dev (CORE_ENV=development
    + S3 localhost), un « DEV UNIQUEMENT » doit les précéder, et install.sh repasse
    CORE_ENV en production (test_install_script)."""
    lines = (REPO / ".env.example").read_text().splitlines()
    for key in ("CORE_ENV=development", "S3_PUBLIC_ENDPOINT_URL=http://localhost"):
        i = next(n for n, line in enumerate(lines) if line.startswith(key))
        window = "\n".join(lines[max(0, i - 12) : i])
        assert "DEV UNIQUEMENT" in window, key


def test_core_start_period_covers_migrations():
    """REV-320 : le cœur applique Alembic avant de servir (90 s observé sur base
    vide)."""
    start = services(BASE)["core"]["healthcheck"]["start_period"]
    assert int(str(start).rstrip("s")) >= 180, start


def test_playbook_forwards_the_public_s3_host_to_the_installer():
    """REV-315 : le playbook partagé Proxmox/OCI transmet l'hôte S3 public à
    install.sh, qui l'écrit dans .env (S3_PUBLIC_HOST + S3_PUBLIC_ENDPOINT_URL)."""
    playbook = (REPO / "deploy/ansible/playbook.yml").read_text()
    assert "GEOSTUDIO_S3_PUBLIC_HOST:" in playbook
    install = INSTALL_SH.read_text()
    assert "set_env_var S3_PUBLIC_HOST" in install
    assert "set_env_var S3_PUBLIC_ENDPOINT_URL" in install
    for target in ("proxmox", "oci"):
        vars_ = (REPO / f"deploy/{target}/ansible/group_vars/all.yml").read_text()
        assert "geostudio_s3_public_host:" in vars_, target


def test_playbook_forwards_the_ingress_mode_and_keeps_tailscale_for_existing_targets():
    """OPS-01 : Proxmox/OCI étaient installés en Tailscale ; le mode est explicite et conservé."""
    playbook = (REPO / "deploy/ansible/playbook.yml").read_text()
    assert 'INSTALL_INGRESS: "{{ geostudio_ingress }}"' in playbook
    for target in ("proxmox", "oci"):
        gv = yaml.safe_load((REPO / f"deploy/{target}/ansible/group_vars/all.yml").read_text())
        assert gv["geostudio_ingress"] == "tailscale", target


def test_routing_is_wired_by_value_and_valhalla_is_profile_gated_and_unpublished():
    """ARC-34 : CORE_ROUTING_URL dans core ET worker (transform.isochrone/route s'exécutent
    dans le worker), vide par défaut ; Valhalla derrière le profil `routing`, jamais publié."""
    svc = services(BASE)
    for name in ("core", "worker"):
        assert svc[name]["environment"]["CORE_ROUTING_URL"] == "${CORE_ROUTING_URL:-}", name
    assert svc["valhalla"]["profiles"] == ["routing"]
    assert not svc["valhalla"].get("ports")
    assert "CORE_ROUTING_URL" in documented_env_vars()


def test_antivirus_is_wired_by_value_and_clamav_is_profile_gated_and_unpublished():
    """REV-451 : CORE_CLAMAV_ADDRESS dans core ET worker (l'import analyse sa source dans le
    worker ; etl-worker hérite de l'ancre), vide par défaut ; clamd derrière le profil
    `antivirus`, jamais publié, plafonds de flux au moins égaux au plafond d'import."""
    svc = services(BASE)
    for name in ("core", "worker", "etl-worker"):
        assert svc[name]["environment"]["CORE_CLAMAV_ADDRESS"] == "${CORE_CLAMAV_ADDRESS:-}", name
    clamav = svc["clamav"]
    assert clamav["profiles"] == ["antivirus"]
    assert not clamav.get("ports")
    assert clamav["environment"]["CLAMD_CONF_StreamMaxLength"] == "512M"
    assert "@sha256:" in clamav["image"]
    assert "CORE_CLAMAV_ADDRESS" in documented_env_vars()


def test_experimental_ops_flag_is_wired_by_value_and_off_by_default():
    """Piège n°2 (lot 9) : CORE_PIPELINE_EXPERIMENTAL_OPS_ENABLED dans `core` (catalogue,
    écriture) ET `worker` (exécution), défaut éteint, documenté et présent dans le chart Helm."""
    expected = "${CORE_PIPELINE_EXPERIMENTAL_OPS_ENABLED:-false}"
    for name in ("core", "worker"):
        env = services(BASE)[name]["environment"]
        assert env["CORE_PIPELINE_EXPERIMENTAL_OPS_ENABLED"] == expected, name
    assert "CORE_PIPELINE_EXPERIMENTAL_OPS_ENABLED=false" in (REPO / ".env.example").read_text()
    values = (REPO / "deploy/helm/geostudio/values.yaml").read_text()
    assert 'CORE_PIPELINE_EXPERIMENTAL_OPS_ENABLED: "false"' in values


@pytest.mark.parametrize("compose", [BASE, PROD], ids=["base", "prod"])
def test_mcp_oauth_discovery_is_routed_to_core_unstripped(compose):
    """AUD-135 : le SDK MCP publie le document RFC 9728 à la racine de l'hôte
    (/.well-known/oauth-protected-resource/api/mcp), hors /api — sans routeur
    dédié, le catch-all du shell répondait 405 et aucun client MCP ne
    découvrait Keycloak."""
    labels = _traefik_labels(services(compose)["core"])
    rule = labels.get("traefik.http.routers.mcp-discovery.rule", "")
    assert "PathPrefix(`/.well-known/oauth-protected-resource`)" in rule
    assert labels.get("traefik.http.routers.mcp-discovery.service") == "core"
    assert int(labels["traefik.http.routers.mcp-discovery.priority"]) > 1  # > shell
    assert "strip-api@docker" not in _router_middlewares(labels, "mcp-discovery")


def test_dev_cors_origin_is_the_quickstart_shell_and_prod_clears_it():
    """AUD-132 : README = shell :8300 + cœur :8200 (cross-origin)."""
    raw = services(BASE)["core"]["environment"]["CORE_CORS_ALLOWED_ORIGINS"]
    assert _resolve_effective_value(raw, "CORE_CORS_ALLOWED_ORIGINS") == "http://localhost:8300"
    assert services(PROD)["core"]["environment"]["CORE_CORS_ALLOWED_ORIGINS"] == ""


# ─── Couloir B (AUD-178/179/181/182/183/184/187) ────────────────────────────

DOCKERFILES = sorted(
    p
    for p in [REPO / "core/Dockerfile", REPO / "shell/Dockerfile", *REPO.glob("deploy/*/Dockerfile")]
    if p.is_file()
)


@pytest.mark.parametrize("dockerfile", DOCKERFILES, ids=lambda p: str(p.relative_to(REPO)))
def test_every_base_image_is_pinned_by_digest(dockerfile):
    """AUD-178 : un tag flottant change sous les pieds d'un build « reproductible »."""
    stages = set()
    for line in dockerfile.read_text().splitlines():
        m = re.match(r"FROM\s+(?:--platform=\S+\s+)?(\S+)(?:\s+AS\s+(\S+))?", line, re.I)
        if not m:
            continue
        image, stage = m.groups()
        if image not in stages and image != "scratch":
            assert re.search(r"@sha256:[0-9a-f]{64}$", image), f"{dockerfile}: {image}"
        if stage:
            stages.add(stage)


def test_dependabot_watches_every_dockerfile_directory():
    cfg = yaml.safe_load((REPO / ".github/dependabot.yml").read_text())
    docker = next(u for u in cfg["updates"] if u["package-ecosystem"] == "docker")
    watched = {d.strip("/") for d in docker["directories"]}
    assert {str(p.parent.relative_to(REPO)) for p in DOCKERFILES} <= watched


def test_dependabot_groups_minor_and_patch_on_every_ecosystem():
    """M05 : une PR groupée par écosystème pour les montées mineures/correctives ; une version
    majeure reste isolée (sa casse ne bloque pas tout le lot)."""
    cfg = yaml.safe_load((REPO / ".github/dependabot.yml").read_text())
    bad = []
    for u in cfg["updates"]:
        groups = u.get("groups") or {}
        types = [g.get("update-types") for g in groups.values()]
        if not groups or any(t != ["minor", "patch"] for t in types):
            bad.append(u["package-ecosystem"])
    assert bad == []


def test_ci_runs_every_job_on_dependabot_pull_requests():
    """M05 : le test de montée d'une PR Dependabot groupée EST la CI complète (migrations,
    suites, stack-smoke construite depuis les sources). Aucun job ne doit l'écarter."""
    wf = yaml.safe_load(CI.read_text())
    triggers = wf.get("on", wf.get(True))
    assert "pull_request" in triggers
    assert "paths" not in (triggers["pull_request"] or {})
    skipping = [n for n, j in wf["jobs"].items() if "dependabot" in str(j.get("if", ""))]
    assert skipping == []


def test_minio_build_verifies_the_upstream_commit():
    """AUD-182 : un tag amont déplacé ne doit pas compiler un autre code en silence."""
    text = (REPO / "deploy/minio/Dockerfile").read_text()
    assert re.search(r"^ARG MINIO_COMMIT=[0-9a-f]{40}$", text, re.M)
    assert 'test "$(git rev-parse HEAD)" = "${MINIO_COMMIT}"' in text


def test_appexport_standalone_pins_its_pip_dependencies_and_has_a_healthcheck():
    """AUD-181."""
    text = (REPO / "deploy/appexport-standalone/Dockerfile").read_text()
    uv_lock = (REPO / "core/uv.lock").read_text()
    reqs = (REPO / "deploy/appexport-standalone/requirements.txt").read_text()
    pins = re.findall(r"^([a-z0-9-]+)(?:\[[a-z]+\])?==([^\s;]+)", reqs, re.M)
    assert {"fastapi", "uvicorn", "pydantic", "duckdb", "sqlalchemy"} <= {name for name, _ in pins}
    for name, version in pins:
        assert f'name = "{name}"\nversion = "{version}"' in uv_lock, f"{name} dérive de uv.lock"
    assert "\nHEALTHCHECK " in text


@pytest.mark.parametrize("image", ["appexport-standalone", "titiler"])
def test_pip_installs_are_locked_by_hash(image):
    text = (REPO / f"deploy/{image}/Dockerfile").read_text()
    installs = [line for line in text.splitlines() if "pip install" in line]
    assert installs and all("--require-hashes" in line for line in installs), installs


@pytest.mark.parametrize("dockerfile", ["deploy/minio/Dockerfile", "deploy/titiler/Dockerfile"])
def test_minio_and_titiler_images_run_as_a_non_root_user(dockerfile):
    """AUD-179 (postgis : l'entrypoint officiel abandonne lui-même les privilèges)."""
    text = (REPO / dockerfile).read_text()
    users = re.findall(r"^USER\s+(\S+)", text, re.M)
    assert users and users[-1].split(":")[0] not in ("root", "0"), users


def test_minio_data_volume_is_chowned_before_minio_starts():
    """AUD-179 : un volume créé en root par une version antérieure serait illisible."""
    svcs = services(BASE)
    init = svcs["minio-data-init"]
    assert "10001" in " ".join(init["command"])
    assert any(str(v).startswith("minio-data:") for v in init["volumes"])
    assert svcs["minio"]["depends_on"]["minio-data-init"]["condition"] == (
        "service_completed_successfully"
    )


LIMITS = {
    "postgis": "PG",
    "core": "CORE",
    "worker": "WORKER",
    "etl-worker": "ETL_WORKER",
    "export-worker": "EXPORT_WORKER",
    "cdc-worker": "CDC_WORKER",
    "keycloak": "KEYCLOAK",
    "minio": "MINIO",
    "titiler": "TITILER",
}


@pytest.mark.parametrize("service", sorted(LIMITS))
def test_long_running_services_have_resolved_cpu_and_pids_limits(service):
    """AUD-184 : valeurs RÉSOLUES sans .env (piège n°2), bornées par la VM de référence (4 vCPU)."""
    prefix = LIMITS[service]
    svc = services(BASE)[service]
    cpus = float(_resolve_effective_value(str(svc["cpus"]), f"{prefix}_CPUS"))
    pids = int(_resolve_effective_value(str(svc["pids_limit"]), f"{prefix}_PIDS_LIMIT"))
    assert 0 < cpus <= 2
    assert 256 <= pids <= 4096


def test_production_overlay_does_not_mount_the_demo_init_sql():
    """AUD-183 : sql/init.sql (tables de démo sans tenant_id/RLS) hors production.
    Statique (l'overlay remplace la liste) puis, si Docker est là, par valeur sur la
    configuration résolue `docker compose -f … -f … config`."""
    prod_volumes = services(PROD)["postgis"]["volumes"]
    assert prod_volumes == ["pg-data:/var/lib/postgresql/data"]
    assert "volumes: !override" in PROD.read_text()
    if shutil.which("docker") is None:
        return
    required = re.findall(r"\$\{([A-Z0-9_]+):\?", BASE.read_text() + PROD.read_text())
    env = {k: "x" for k in required}
    env["GEOSTUDIO_VERSION"] = "v0.0.0"
    env["PATH"] = os.environ["PATH"]
    res = subprocess.run(
        ["docker", "compose", "-f", str(BASE), "-f", str(PROD), "config", "--format", "json"],
        capture_output=True,
        text=True,
        env=env,
        cwd=REPO,
    )
    if res.returncode != 0:
        pytest.skip(f"docker compose config indisponible : {res.stderr[:200]}")
    resolved = json.loads(res.stdout)["services"]["postgis"]["volumes"]
    assert [v["source"] for v in resolved] == ["pg-data"], resolved


@pytest.mark.parametrize("dockerfile", ["core/Dockerfile", "deploy/export-worker/Dockerfile"])
def test_production_images_do_not_embed_the_whole_scripts_directory(dockerfile):
    """AUD-187 : liste blanche, jamais spike_*/measure_*/audit_*."""
    text = (REPO / dockerfile).read_text().replace("\\\n", " ")  # lignes continuées jointes
    assert not re.search(r"^COPY\s+scripts\s+\./scripts/?\s*$", text, re.M)
    copied = [ln for ln in text.splitlines() if ln.startswith("COPY scripts/")]
    assert copied, dockerfile
    for name in re.findall(r"scripts/(\S+\.py)", copied[0]):
        assert not name.startswith(("spike_", "measure_", "audit_")), name
        assert (REPO / "core/scripts" / name).is_file(), name


REALM_JSON = REPO / "deploy/keycloak/geostudio-realm.json"


def test_realm_declares_mcp_write_as_an_optional_consented_scope():
    """GEO-05 : écrire via /mcp exige `mcp:write`, consenti explicitement par un agent
    externe ; jamais un scope par défaut (sinon tout client l'aurait sans le demander)."""
    realm = json.loads(REALM_JSON.read_text())
    scope = next(s for s in realm["clientScopes"] if s["name"] == "mcp:write")
    assert scope["protocol"] == "openid-connect"
    assert scope["attributes"]["include.in.token.scope"] == "true"
    assert scope["attributes"]["display.on.consent.screen"] == "true"
    assert "mcp:write" in realm["defaultOptionalClientScopes"]
    assert "mcp:write" not in realm["defaultDefaultClientScopes"]
    shell = next(c for c in realm["clients"] if c["clientId"] == "geostudio-shell")
    assert "mcp:write" in shell["optionalClientScopes"]


DRIVER_DISTRIBUTIONS = {"pymssql", "oracledb", "pymongo", "pika", "s3fs", "playwright"}


def _dist_names(requirements: list[str]) -> set[str]:
    return {re.split(r"[<>=!~\[; ]", r, maxsplit=1)[0].strip().lower() for r in requirements}


def test_default_core_image_ships_no_optional_driver():
    """CORE-07 : pilotes des op expérimentales hors image par défaut ; extras `connectors`
    (image construite avec CORE_EXTRAS=connectors) et `export` (export-worker)."""
    project = tomllib.loads((REPO / "core/pyproject.toml").read_text())
    assert not _dist_names(project["project"]["dependencies"]) & DRIVER_DISTRIBUTIONS
    extras = project["project"]["optional-dependencies"]
    assert _dist_names(extras["connectors"]) | _dist_names(extras["export"]) == DRIVER_DISTRIBUTIONS
    # Les développeurs et la CI gardent tout (uv sync installe le groupe dev par défaut).
    assert DRIVER_DISTRIBUTIONS <= _dist_names(project["dependency-groups"]["dev"])
    core_dockerfile = (REPO / "core/Dockerfile").read_text()
    assert "--all-extras" not in core_dockerfile and "ARG CORE_EXTRAS" in core_dockerfile
    assert "--extra export" in (REPO / "deploy/export-worker/Dockerfile").read_text()
def _prod_traefik_flags() -> list[str]:
    return list(services(PROD)["traefik"]["command"])


@pytest.mark.parametrize("mode", ["acme", "proxy"])
def test_ingress_traefik_command_keeps_every_prod_flag(mode):
    """`command:` est remplacé en entier par la fusion Compose : une surcouche d'entrée qui
    oublierait le provider Docker par le proxy de socket ou le provider fichier (CSP) casserait
    tout le routage en silence (piège n°2). Seule l'adresse de `web` peut changer (ACME : :443)."""
    cmd = services(INGRESS[mode])["traefik"]["command"]
    for flag in _prod_traefik_flags():
        if mode == "acme" and flag == "--entrypoints.web.address=:80":
            continue
        assert flag in cmd, f"{mode}: {flag} manquant"


def test_acme_overlay_terminates_tls_on_the_web_entrypoint():
    """OPS-01/SEC-23 : tous les routeurs de l'overlay prod sont sur `web` ; en ACME, `web`
    écoute :443 avec le résolveur Let's Encrypt par défaut. REV-434 : :80 ne redirige que le
    shell ; l'API (/api, dont /mcp), la découverte MCP et S3 (autre hôte) n'y ont aucun routeur
    (404 en clair) : un client qui y envoie un jeton doit échouer, pas être redirigé en silence."""
    traefik = services(INGRESS["acme"])["traefik"]
    cmd = traefik["command"]
    for flag in (
        "--entrypoints.web.address=:443",
        "--entrypoints.web.http.tls.certresolver=letsencrypt",
        "--entrypoints.http.address=:80",
        "--certificatesresolvers.letsencrypt.acme.tlschallenge=true",
    ):
        assert flag in cmd, flag
    assert not any("redirections" in f for f in cmd)
    labels = _traefik_labels(traefik)
    rule = labels["traefik.http.routers.http-to-https.rule"]
    assert rule.startswith("Host(`${GEOSTUDIO_PUBLIC_HOST}`)")
    assert "!PathPrefix(`/api`)" in rule and "!PathPrefix(`/.well-known`)" in rule
    assert labels["traefik.http.routers.http-to-https.entrypoints"] == "http"
    assert labels["traefik.http.routers.http-to-https.service"] == "noop@internal"
    assert _router_middlewares(labels, "http-to-https") == ["https-redirect"]
    assert labels["traefik.http.middlewares.https-redirect.redirectscheme.scheme"] == "https"
    assert any(f.startswith("--certificatesresolvers.letsencrypt.acme.email=${ACME_EMAIL:?") for f in cmd)
    assert traefik["ports"] == ["80:80", "443:443"]
    assert "traefik-certs:/certs" in traefik["volumes"]


def test_proxy_overlay_trusts_only_declared_upstreams_on_a_loopback_default():
    """D5 : derrière un proxy existant, X-Forwarded-Proto n'est cru que depuis les IP déclarées
    (sinon Keycloak reconstruit des URL http://) ; écoute par défaut sur la boucle locale."""
    traefik = services(INGRESS["proxy"])["traefik"]
    cmd = traefik["command"]
    assert any(
        f.startswith("--entrypoints.web.forwardedHeaders.trustedIPs=${TRUSTED_PROXY_IPS:?") for f in cmd
    )
    assert not any("insecure=true" in f for f in cmd)
    assert traefik["ports"] == ["${GEOSTUDIO_HTTP_BIND:-127.0.0.1:8080}:80"]


def test_tunnel_lives_only_in_the_tailscale_overlay():
    """D5 : Tailscale devient optionnel — le tunnel n'est plus dans l'overlay prod."""
    assert "tunnel" not in services(PROD)
    tunnel = services(INGRESS["tailscale"])["tunnel"]
    assert tunnel["network_mode"] == "service:traefik"
    assert tunnel["environment"]["TS_AUTHKEY"] == "${TS_AUTHKEY:?TS_AUTHKEY requis en mode tailscale}"


def test_trusted_proxy_ips_default_is_not_the_whole_lan():
    """OPS-01 (I1) : le défaut de TRUSTED_PROXY_IPS ne cède pas X-Forwarded-* à tout le LAN."""
    line = next(l for l in (REPO / ".env.example").read_text().splitlines() if l.startswith("TRUSTED_PROXY_IPS="))
    assert "10.0.0.0/8" not in line and "192.168.0.0/16" not in line


def test_pitr_overlay_keeps_every_base_postgres_flag_and_archives_wal():
    """D9 : option PITR. `command:` est remplacé en entier par la fusion : la surcouche recopie
    chaque `-c` de la base (sinon wal_level=logical disparaîtrait et le CDC s'arrêterait)."""
    base_flags = re.findall(r"-c (\S+)", str(services(BASE)["postgis"]["command"]))
    pitr = services(PITR_OVERLAY)
    cmd = str(pitr["postgis"]["command"])
    for flag in base_flags:
        assert f"-c {flag}" in cmd, flag
    assert "-c archive_mode=on" in cmd and "/wal-archive/%f" in cmd
    assert "pg-wal-archive:/wal-archive" in pitr["postgis"]["volumes"]
    init = pitr["pg-wal-archive-init"]
    assert init["image"].startswith("busybox:1.38.0@sha256:")
    assert (
        pitr["postgis"]["depends_on"]["pg-wal-archive-init"]["condition"]
        == "service_completed_successfully"
    )


PITR_SHIP = REPO / "deploy" / "pitr" / "wal-ship.sh"


def _pitr_postgres_args():
    return shlex.split(services(PITR_OVERLAY)["postgis"]["command"])


def test_pitr_archive_command_is_one_atomic_argument_and_timeout_is_tunable():
    """Revue T8 (I3) : copie .tmp + fsync + mv, un seul argument postgres ; archive_timeout réglable."""
    args = _pitr_postgres_args()
    archive = [a for a in args if a.startswith("archive_command=")]
    assert len(archive) == 1, archive
    assert "archive_timeout=${PG_ARCHIVE_TIMEOUT:-900}" in args
    cmd = archive[0].removeprefix("archive_command=")
    assert ".tmp" in cmd and "sync " in cmd and "mv " in cmd


def _run_archive_command(tmp_path, segment_bytes, name="000000010000000000000003"):
    cmd = next(a for a in _pitr_postgres_args() if a.startswith("archive_command="))
    cmd = cmd.removeprefix("archive_command=")
    archive = tmp_path / "wal-archive"
    archive.mkdir(exist_ok=True)
    src = tmp_path / "pg_wal" / name
    src.parent.mkdir(exist_ok=True)
    src.write_bytes(segment_bytes)
    cmd = cmd.replace("/wal-archive", str(archive)).replace("%p", str(src)).replace("%f", name)
    return subprocess.run(["sh", "-c", cmd]).returncode, archive / name


def test_pitr_archive_command_survives_a_leftover_tmp_and_a_retried_segment(tmp_path):
    """Un .tmp résiduel (copie interrompue) ne bloque pas ; un segment déjà archivé à l'identique
    réussit (relance après crash) ; un segment différent du même nom échoue (doc Postgres)."""
    (tmp_path / "wal-archive").mkdir()
    (tmp_path / "wal-archive" / "000000010000000000000003.tmp").write_bytes(b"tronq")
    rc, archived = _run_archive_command(tmp_path, b"segment")
    assert rc == 0 and archived.read_bytes() == b"segment"
    assert not (tmp_path / "wal-archive" / "000000010000000000000003.tmp").exists()
    assert _run_archive_command(tmp_path, b"segment")[0] == 0
    assert _run_archive_command(tmp_path, b"autre")[0] != 0


def test_pitr_overlay_ships_wal_encrypted_with_the_backup_key():
    """Revue T8 (I2/I4) : l'image postgis n'a pas `age` (vérifié) ; le service pg-wal-ship (image
    de sauvegarde) chiffre, mire hors site, borne la rétention et surveille le disque."""
    pitr = services(PITR_OVERLAY)
    ship = pitr["pg-wal-ship"]
    assert ship["image"] == services(PROD)["backup"]["image"]
    assert ship["user"] == "999:999"  # propriétaire des segments déposés par postgres
    env = ship["environment"]
    for var in ("BACKUP_AGE_RECIPIENT", "BACKUP_S3_ENDPOINT", "BACKUP_ALERT_WEBHOOK_URL"):
        assert env[var] == f"${{{var}:-}}", var
    assert env["PG_WAL_ARCHIVE_RETENTION_DAYS"] == "${PG_WAL_ARCHIVE_RETENTION_DAYS:-7}"
    assert env["PG_WAL_ARCHIVE_MAX_USE_PERCENT"] == "${PG_WAL_ARCHIVE_MAX_USE_PERCENT:-80}"
    assert "pg-wal-archive:/wal-archive" in ship["volumes"]
    assert "./deploy/pitr/wal-ship.sh:/pitr/wal-ship.sh:ro" in ship["volumes"]
    assert ship["healthcheck"]["test"] == ["CMD", "bash", "/pitr/wal-ship.sh", "health"]
    assert ship["mem_limit"]
    example = (REPO / ".env.example").read_text()
    assert "#PG_WAL_ARCHIVE_RETENTION_DAYS=7" in example
    assert "#PG_WAL_ARCHIVE_MAX_USE_PERCENT=80" in example


def _fake(fakebin, name, body):
    fakebin.mkdir(exist_ok=True)
    (fakebin / name).write_text("#!/bin/bash\n" + body)
    (fakebin / name).chmod(0o755)


def _wal_ship(tmp_path, *args, stdin=None, **env_over):
    fakebin = tmp_path / "bin"
    _fake(fakebin, "age", "exec cat\n")  # chiffrement simulé
    env = {
        **os.environ,
        "PATH": f"{fakebin}:{os.environ['PATH']}",
        "PITR_ARCHIVE_DIR": str(tmp_path / "a"),
        "BACKUP_AGE_RECIPIENT": "age1test",
        "BACKUP_S3_ENDPOINT": "",
        "WAL_SHIP_REVOKED_SOURCE": str(tmp_path / "absent"),
        **env_over,
    }
    return subprocess.run(
        ["bash", str(PITR_SHIP), *args], env=env, capture_output=True, text=True, input=stdin, timeout=60
    )


def test_wal_ship_encrypts_segments_removes_the_clear_copy_and_skips_tmp(tmp_path):
    archive = tmp_path / "a"
    archive.mkdir()
    (archive / "000000010000000000000003").write_bytes(b"wal")
    (archive / "000000010000000000000004.tmp").write_bytes(b"en cours")
    r = _wal_ship(tmp_path, "once")
    assert r.returncode == 0, r.stderr
    assert not (archive / "000000010000000000000003").exists()
    assert (archive / "000000010000000000000004.tmp").exists()
    import gzip

    assert gzip.decompress((archive / "enc/000000010000000000000003.gz.age").read_bytes()) == b"wal"


def test_wal_ship_purge_keeps_the_window_anchor_base_and_the_wal_it_needs(tmp_path):
    """Rétention (I2) : la dernière base antérieure à la fenêtre est gardée (restauration au début
    de la fenêtre), les plus anciennes et les WAL antérieurs à son segment de départ sont purgés."""
    import datetime

    enc = tmp_path / "a" / "enc"
    enc.mkdir(parents=True)
    now = datetime.datetime.now(datetime.UTC)

    def stamp(days):
        return (now - datetime.timedelta(days=days)).strftime("%Y%m%dT%H%M%SZ")

    bases = {
        20: f"base-{stamp(20)}-000000010000000000000002.tar.gz.age",
        10: f"base-{stamp(10)}-000000010000000000000005.tar.gz.age",
        1: f"base-{stamp(1)}-000000020000000000000009.tar.gz.age",
    }
    wal = [
        "000000010000000000000003.gz.age",
        "000000010000000000000004.00000028.backup.gz.age",
        "000000010000000000000005.gz.age",
        "000000020000000000000009.gz.age",
        "00000002.history.gz.age",
    ]
    for n in [*bases.values(), *wal]:
        (enc / n).write_bytes(b"x")
    r = _wal_ship(tmp_path, "purge")
    assert r.returncode == 0, r.stderr
    left = {p.name for p in enc.iterdir()} - {".since"}
    assert left == {bases[10], bases[1], *wal[2:]}


def _age(path, minutes):
    t = path.stat().st_mtime - minutes * 60
    os.utime(path, (t, t))


def _healthy_archive(tmp_path):
    enc = tmp_path / "a" / "enc"
    enc.mkdir(parents=True)
    for n in (".since", ".ship_ok", "base-20261206T000000Z-000000010000000000000002.tar.gz.age"):
        (enc / n).write_bytes(b"")
    return enc


def test_wal_ship_health_flags_disk_stalled_shipping_and_missing_base(tmp_path):
    """Re-revue T8 (I3) : les trois branches de la sonde, et la grâce avant la première base."""
    enc = _healthy_archive(tmp_path)
    assert _wal_ship(tmp_path, "health").returncode == 0
    r = _wal_ship(tmp_path, "health", PG_WAL_ARCHIVE_MAX_USE_PERCENT="0")
    assert r.returncode == 1 and "rempli au-delà de 0%" in r.stdout
    _age(enc / ".ship_ok", 11)
    r = _wal_ship(tmp_path, "health")
    assert r.returncode == 1 and "expédition" in r.stdout
    (enc / ".ship_ok").touch()
    base = next(enc.glob("base-*"))
    _age(base, 27 * 60)
    r = _wal_ship(tmp_path, "health")
    assert r.returncode == 1 and "base de moins de 26 h" in r.stdout, r.stdout
    # Sans aucune base : grâce de 26 h depuis la mise en service (.since), puis alerte.
    base.unlink()
    assert _wal_ship(tmp_path, "health").returncode == 0
    _age(enc / ".since", 27 * 60)
    assert _wal_ship(tmp_path, "health").returncode == 1


def test_wal_ship_store_then_commit_base_applies_retention(tmp_path):
    enc = _healthy_archive(tmp_path)
    name = "base-20261206T020000Z-000000010000000000000009"
    assert _wal_ship(tmp_path, "store-base", name, stdin="tar").returncode == 0
    assert (enc / f"{name}.tar.gz.age.tmp").exists() and not (enc / f"{name}.tar.gz.age").exists()
    (enc / "base-20261205T020000Z-000000010000000000000008.tar.gz.age.tmp").write_bytes(b"interrompue")
    assert _wal_ship(tmp_path, "commit-base", name).returncode == 0
    import gzip

    assert gzip.decompress((enc / f"{name}.tar.gz.age").read_bytes()) == b"tar"
    assert not list(enc.glob("*.tmp"))
    assert _wal_ship(tmp_path, "store-base", "../evil", stdin="x").returncode == 2


def test_base_backup_commits_only_when_the_whole_pipeline_succeeded(tmp_path):
    """Re-revue T8 (I3) : base-backup.sh réel, faux `docker` ; un maillon du pipe en échec ⇒ pas de
    commit-base (donc ni base tronquée ni purge)."""
    repo = tmp_path / "repo"
    (repo / "deploy" / "pitr").mkdir(parents=True)
    shutil.copy(REPO / "deploy/pitr/base-backup.sh", repo / "deploy/pitr/base-backup.sh")
    log = tmp_path / "docker.log"
    _fake(
        tmp_path / "bin",
        "docker",
        f'echo "$*" >>{log}\n'
        'case "$*" in\n'
        '  *psql*) echo 000000010000000000000007 ;;\n'
        '  *pg_basebackup*) [ -z "$FAIL_BASEBACKUP" ] || exit 1; echo tar ;;\n'
        '  *store-base*) cat >/dev/null; [ -z "$FAIL_STORE" ] || exit 1 ;;\n'
        "esac\n",
    )
    run = lambda **e: subprocess.run(  # noqa: E731
        ["bash", str(repo / "deploy/pitr/base-backup.sh")],
        env={**os.environ, "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}", **e},
        capture_output=True,
        text=True,
    )
    r = run()
    assert r.returncode == 0, r.stderr
    calls = log.read_text()
    assert re.search(r"store-base base-\d{8}T\d{6}Z-000000010000000000000007\n", calls)
    assert "commit-base base-" in calls
    for failing in ("FAIL_BASEBACKUP", "FAIL_STORE"):
        log.write_text("")
        assert run(**{failing: "1"}).returncode != 0, failing
        assert "commit-base" not in log.read_text(), failing


def _fake_mc(tmp_path, fail=""):
    log = tmp_path / "mc.log"
    _fake(tmp_path / "bin", "mc", f'echo "$*" >>{log}\ncase "$1" in {fail or "__none__"}) exit 1 ;; esac\n')
    return log


S3 = {"BACKUP_S3_ENDPOINT": "https://s3.test", "BACKUP_S3_ACCESS_KEY": "k", "BACKUP_S3_SECRET_KEY": "s"}


def test_wal_ship_offsite_copy_never_deletes_remotely_and_failure_is_not_success(tmp_path):
    """Re-revue T8 (I1) : `mc mirror` sans --remove (un volume local vidé effaçait le bucket) ;
    (Minor 3) .ship_ok n'est touché que si la copie hors site a réussi."""
    enc = tmp_path / "a" / "enc"
    log = _fake_mc(tmp_path)
    assert _wal_ship(tmp_path, "once", **S3).returncode == 0
    mirror = next(l for l in log.read_text().splitlines() if l.startswith("mirror"))
    assert "--remove" not in mirror and mirror.endswith("offsite/geostudio-backups/pitr")
    (enc / ".ship_ok").unlink()
    _fake_mc(tmp_path, fail="mirror")
    assert _wal_ship(tmp_path, "once", **S3).returncode != 0
    assert not (enc / ".ship_ok").exists()


def test_wal_ship_purge_removes_offsite_only_what_it_purged_locally(tmp_path):
    enc = tmp_path / "a" / "enc"
    enc.mkdir(parents=True)
    old, new = (
        "base-20200101T000000Z-000000010000000000000002.tar.gz.age",
        "base-20200102T000000Z-000000010000000000000005.tar.gz.age",
    )
    for n in (old, new, "000000010000000000000003.gz.age", "000000010000000000000005.gz.age"):
        (enc / n).write_bytes(b"x")
    log = _fake_mc(tmp_path)
    assert _wal_ship(tmp_path, "purge", **S3).returncode == 0
    removed = sorted(l.split()[-1] for l in log.read_text().splitlines() if l.startswith("rm"))
    p = "offsite/geostudio-backups/pitr/"
    assert removed == [p + "000000010000000000000003.gz.age", p + old]


def test_wal_ship_offsite_purge_continues_after_a_failure_and_retries_next_pass(tmp_path):
    """Revue groupée (I1) : le 1er `rm` hors site en échec n'abandonne pas les suivants, et le
    nom non purgé est retenté au passage suivant ; un objet jamais expédié (ls vide) est soldé."""
    enc = tmp_path / "a" / "enc"
    enc.mkdir(parents=True)
    old, new = (
        "base-20200101T000000Z-000000010000000000000002.tar.gz.age",
        "base-20200102T000000Z-000000010000000000000005.tar.gz.age",
    )
    seg3, seg4 = "000000010000000000000003.gz.age", "000000010000000000000004.gz.age"
    for n in (old, new, seg3, seg4, "000000010000000000000005.gz.age"):
        (enc / n).write_bytes(b"x")
    log, state = tmp_path / "mc.log", tmp_path / "rm-fails"
    state.write_text("1")
    _fake(
        tmp_path / "bin",
        "mc",
        f'echo "$*" >>{log}\n'
        f'if [ "$1" = rm ] && [ -f {state} ] && [[ "$*" == *{seg3}* ]]; then exit 1; fi\n'
        f'if [ "$1" = ls ] && [[ "$*" == *{seg3}* ]]; then echo "[2026] 1B {seg3}"; fi\n'
        f'if [ "$1" = rm ] && [[ "$*" == *{old}* ]]; then exit 1; fi\n'  # jamais expédié
        "exit 0\n",
    )
    assert _wal_ship(tmp_path, "purge", **S3).returncode == 0
    rms = [l.split()[-1].rsplit("/", 1)[1] for l in log.read_text().splitlines() if l.startswith("rm")]
    assert set(rms) == {old, seg3, seg4}  # seg4 tenté malgré l'échec de l'ancien
    assert (enc / ".offsite-purge").read_text().split() == [seg3]  # old : ls vide = soldé
    state.unlink()
    assert _wal_ship(tmp_path, "purge", **S3).returncode == 0
    assert (enc / ".offsite-purge").read_text() == ""


def test_wal_ship_offsite_purge_keeps_the_name_queued_when_rm_and_ls_both_fail(tmp_path):
    enc = tmp_path / "a" / "enc"
    enc.mkdir(parents=True)
    seg = "000000010000000000000003.gz.age"
    (enc / ".offsite-purge").write_text(seg + "\n")
    _fake_mc(tmp_path, fail="rm|ls")
    assert _wal_ship(tmp_path, "purge", **S3).returncode == 0
    assert (enc / ".offsite-purge").read_text().split() == [seg]


def _run_loop(tmp_path, iterations, on_sleep="", **env):
    """Boucle `run` réelle : un faux `sleep` arrête le script au N-ième tour (set -e)."""
    count = tmp_path / "sleeps"
    _fake(
        tmp_path / "bin",
        "sleep",
        f'n=$(( $(cat {count} 2>/dev/null || echo 0) + 1 )); echo $n >{count}\n{on_sleep}\n[ $n -lt {iterations} ]\n',
    )
    hooks = tmp_path / "hooks.log"
    _fake(tmp_path / "bin", "curl", f'printf "%s\\n" "$*" >>{hooks}\n')
    r = _wal_ship(tmp_path, BACKUP_ALERT_WEBHOOK_URL="https://hook.test", **env)
    return r, (hooks.read_text().splitlines() if hooks.exists() else [])


def test_wal_ship_loop_refuses_to_ship_without_a_recipient(tmp_path):
    r, hooks = _run_loop(tmp_path, 3, BACKUP_AGE_RECIPIENT="")
    assert r.returncode == 1 and "BACKUP_AGE_RECIPIENT non défini" in r.stderr and hooks == []


def test_wal_ship_refuses_every_key_revoked_in_backup_sh(tmp_path):
    """Minor 2 : la garde lit REVOKED_AGE_RECIPIENTS dans backup.sh (source unique). Les clés sont
    extraites ici en évaluant la ligne en bash, indépendamment du `sed` de wal-ship.sh : si le format
    de backup.sh change, l'une des deux extractions casse et ce test échoue."""
    line = next(l for l in BACKUP_SH.read_text().splitlines() if l.startswith("REVOKED_AGE_RECIPIENTS="))
    keys = subprocess.run(
        ["bash", "-c", f'{line}\nprintf "%s\\n" "${{REVOKED_AGE_RECIPIENTS[@]}}"'],
        capture_output=True, text=True, check=True,
    ).stdout.split()
    assert keys, "aucune clé révoquée lue dans backup.sh"
    for key in keys:
        r, _ = _run_loop(tmp_path, 3, BACKUP_AGE_RECIPIENT=key, WAL_SHIP_REVOKED_SOURCE=str(BACKUP_SH))
        assert r.returncode == 1 and "clé révoquée" in r.stderr, key


def test_wal_ship_loop_alerts_once_per_cause_and_again_after_recovery(tmp_path):
    """Une alerte par cause (pas une par minute), une nouvelle quand la cause change ou revient."""
    enc = _healthy_archive(tmp_path)
    base = next(enc.glob("base-*"))
    _age(base, 27 * 60)  # tours 1-2 : base trop vieille
    on_sleep = (
        f'[ $n -eq 2 ] && touch {base}\n'  # tour 3 : rétabli
        f'[ $n -eq 3 ] && touch -d "-2 days" {base}\n'  # tour 4 : la même cause revient
        "true"
    )
    r, hooks = _run_loop(tmp_path, 4, on_sleep=on_sleep)
    assert r.returncode == 1, r.stderr  # arrêt par le faux sleep
    assert len(hooks) == 2 and all("base de moins de 26 h" in h for h in hooks), hooks


def test_pitr_alerting_does_not_live_only_in_pg_wal_ship():
    """Re-revue T8 (I2) : pg-wal-ship arrêté/en boucle/OOM est vu de l'extérieur — healthcheck de
    postgis (segment en clair > 10 min) et requête postgres-exporter → règle ops-pitr-archive."""
    pitr = services(PITR_OVERLAY)
    test = pitr["postgis"]["healthcheck"]["test"]
    assert test[0] == "CMD-SHELL" and "pg_isready" in test[1] and "-mmin +10" in test[1]
    # Revue finale C1 : les séries pg_pitr_* viennent de la BASE (pas de la surcouche) — sans
    # elles, la règle serait NoData → Alerting à vie sur toute instance observability sans PITR.
    assert "postgres-exporter" not in pitr
    exporter = services(BASE)["postgres-exporter"]
    assert exporter["profiles"] == ["observability"]
    path = exporter["environment"]["PG_EXPORTER_EXTEND_QUERY_PATH"]
    assert f"./deploy/pitr/postgres-exporter-queries.yaml:{path}:ro" in exporter["volumes"]
    queries = yaml.safe_load((REPO / "deploy/pitr/postgres-exporter-queries.yaml").read_text())
    metrics = {f"{ns}_{m}" for ns, q in queries.items() for d in q["metrics"] for m in d}
    rule = _alert_rules()["ops-pitr-archive"]
    expr = next(d for d in rule["data"] if d["refId"] == "A")["model"]["expr"]
    assert metrics == {"pg_pitr_ship_age", "pg_pitr_base_age"} and all(m in expr for m in metrics)
    assert "pg_stat_archiver_failed_count" in expr
    assert rule["noDataState"] == "Alerting" and rule["isPaused"] is False


def test_pitr_postgis_healthcheck_flags_only_a_stale_clear_segment(tmp_path):
    cmd = services(PITR_OVERLAY)["postgis"]["healthcheck"]["test"][1]
    cmd = cmd.split("&&", 1)[1].replace("$$", "$").replace("/wal-archive", str(tmp_path))
    run = lambda: subprocess.run(["sh", "-c", cmd]).returncode  # noqa: E731
    (tmp_path / "enc").mkdir()
    (tmp_path / "000000010000000000000003").write_bytes(b"")
    (tmp_path / "000000010000000000000004.tmp").write_bytes(b"")
    _age(tmp_path / "000000010000000000000004.tmp", 30)
    assert run() == 0
    _age(tmp_path / "000000010000000000000003", 11)
    assert run() == 1


DRILL_SH = REPO / "scripts" / "replay" / "drill.sh"


def test_restore_drill_runs_on_published_images_by_default():
    """OPS-03 : le drill hebdomadaire prouve la restauration DES IMAGES LIVRÉES ; construire depuis
    les sources n'est qu'un mode développeur explicite (DRILL_BUILD=1)."""
    text = DRILL_SH.read_text()
    assert 'DRILL_IMAGE_TAG="${DRILL_IMAGE_TAG:-edge}"' in text
    assert '"${DC[@]}" pull' in text
    assert "ghcr.io/tlenenao/geostudio-backup:${DRILL_IMAGE_TAG}" in text
    build_lines = [ln for ln in text.splitlines() if " build " in ln and not ln.lstrip().startswith("#")]
    assert build_lines
    assert all("docker build" in ln or '"${DC[@]}" build' in ln for ln in build_lines)
    assert '[ "${DRILL_BUILD:-0}" = "1" ] && DC+=(-f docker-compose.build.yml)' in text
    assert '"images"' in text
    wf = (REPO / ".github/workflows/restore-drill.yml").read_text()
    assert "DRILL_BUILD" not in wf
    assert "DRILL_IMAGE_TAG: edge" in wf


PITR_DRILL_SH = REPO / "scripts" / "replay" / "pitr-drill.sh"


def test_pitr_drill_refuses_the_reference_project_before_touching_docker(tmp_path):
    """O04 : le drill PITR détruit son projet ; jamais celui de la stack de référence."""
    log = tmp_path / "docker.log"
    _fake(tmp_path / "bin", "docker", f'echo "$*" >>{log}\n')
    r = subprocess.run(
        ["bash", str(PITR_DRILL_SH)],
        env={**os.environ, "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}", "PITR_DRILL_PROJECT": "geostudio"},
        capture_output=True,
        text=True,
    )
    assert r.returncode == 2 and "refus" in r.stderr
    assert not log.exists()


def test_pitr_drill_replays_the_runbook_on_the_real_overlay_weekly():
    """O04 : le drill suit le runbook (sauvegarde de base réelle, déchiffrement age, recovery.signal,
    cible temporelle) sur la vraie surcouche ; une rangée écrite après T doit être absente, et le
    drill lui-même est falsifiable. Il tourne chaque semaine avec le drill quotidien."""
    text = PITR_DRILL_SH.read_text()
    for needle in (
        "docker-compose.yml:deploy/pitr/docker-compose.pitr.yml",
        "deploy/pitr/base-backup.sh",
        "pg-wal-ship once",
        "age -d -i /key",
        "recovery.signal",
        "recovery_target_time",
        "recovery_target_action = '\\''promote'\\''",
        "PITR_DRILL_FALSIFY",
        "down -v",
    ):
        assert needle in text, needle
    runbook = (REPO / "docs/runbooks/2026-12-06-pitr-archivage-wal.md").read_text()
    assert "scripts/replay/pitr-drill.sh" in runbook
    assert "non couverte par le drill hebdomadaire" not in runbook
    wf = yaml.safe_load((REPO / ".github/workflows/restore-drill.yml").read_text())
    steps = wf["jobs"]["pitr"]["steps"]
    assert any(s.get("run", "").startswith("scripts/replay/pitr-drill.sh") for s in steps)
    assert any("notify-drill-failure.sh" in s.get("run", "") and s.get("if") == "failure()" for s in steps)


# ─── SEC-02 : moindre privilège en base (v0.4, couloir D) ───────────────────────

SUPERUSER_CLIENTS = {"postgis", "db-init", "keycloak-db-check", "backup"}
DB_CONSUMERS = ("core", "worker", "etl-worker", "export-worker", "cdc-worker", "pgbouncer", "keycloak")
ROLE_PASSWORD_VARS = (
    "PG_APP_PASSWORD",
    "PG_MIGRATOR_PASSWORD",
    "PG_CDC_PASSWORD",
    "PG_MONITOR_PASSWORD",
    "KC_DB_PASSWORD",
)


def _env(service: dict) -> dict:
    env = service.get("environment") or {}
    if isinstance(env, list):
        env = dict(item.split("=", 1) for item in env)
    return {k: str(v) for k, v in env.items()}


def test_only_bootstrap_services_connect_as_the_postgres_superuser():
    """SEC-02 : le superutilisateur `gis` (POSTGRES_USER) ne sert plus qu'à l'initialisation."""
    offenders = []
    for path in (BASE, PROD):
        for name, svc in services(path).items():
            if name in SUPERUSER_CLIENTS:
                continue
            for key, value in _env(svc).items():
                if "://gis:" in value or (key in ("KC_DB_USERNAME", "DB_USER") and value == "gis"):
                    offenders.append(f"{path.name}:{name}.{key}")
    assert offenders == [], offenders


def test_runtime_services_use_the_least_privilege_roles():
    s = services(BASE)
    for name in ("core", "worker", "etl-worker", "export-worker"):
        assert "://geostudio_app:${PG_APP_PASSWORD}@pgbouncer:6432/gis" in _env(s[name])["DATABASE_URL"], name
    for name in ("core", "worker", "etl-worker"):
        assert "://geostudio_migrator:${PG_MIGRATOR_PASSWORD}@postgis:5432/gis" in _env(s[name])[
            "CORE_MIGRATION_DATABASE_URL"
        ], name
    assert _env(s["cdc-worker"])["CDC_DATABASE_URL"].startswith(
        "postgresql://geostudio_cdc:${PG_CDC_PASSWORD}@postgis:5432/gis"
    )
    assert _env(s["pgbouncer"])["DB_USER"] == "geostudio_app"
    assert "geostudio_monitor" in _env(s["postgres-exporter"])["DATA_SOURCE_NAME"]


def test_keycloak_has_its_own_database_and_role():
    env = _env(services(BASE)["keycloak"])
    assert env["KC_DB_URL"] == "jdbc:postgresql://postgis:5432/keycloak"
    assert env["KC_DB_USERNAME"] == "keycloak"
    assert env["KC_DB_PASSWORD"] == "${KC_DB_PASSWORD}"


def test_db_consumers_wait_for_db_init():
    s = services(BASE)
    for name in DB_CONSUMERS:
        deps = s[name].get("depends_on") or {}
        assert isinstance(deps, dict), f"{name}: depends_on doit être un mapping"
        target = "keycloak-db-check" if name == "keycloak" else "db-init"
        assert deps.get(target, {}).get("condition") == "service_completed_successfully", name
    assert (s["keycloak-db-check"].get("depends_on") or {}).get("db-init", {}).get(
        "condition"
    ) == "service_completed_successfully"


def test_db_init_services_are_one_shot_and_run_the_roles_script():
    s = services(BASE)
    for name, sub in (("db-init", "bootstrap"), ("keycloak-db-check", "check-keycloak")):
        assert s[name].get("restart") in (None, "no"), name
        assert s[name]["command"] == ["python", "-m", "scripts.db_roles", sub], name
        assert _env(s[name])["CORE_DB_SUPERUSER_URL"] == "postgresql://gis:${PG_PASSWORD}@postgis:5432/gis"
    for var in ROLE_PASSWORD_VARS:
        assert _env(s["db-init"])[var] == "${" + var + "}", var
    assert "scripts/db_roles.py" in (REPO / "core/Dockerfile").read_text()


def test_role_passwords_are_generated_by_every_script_that_writes_an_env():
    """SEC-02 : install.sh et upgrade.sh (via common.sh), bootstrap-env.sh, et les .env de drills."""
    bootstrap_sh = BOOTSTRAP_ENV_SH.read_text()
    common_sh = (REPO / "scripts/lib/common.sh").read_text()
    for var in ROLE_PASSWORD_VARS:
        assert var in bootstrap_sh, f"bootstrap-env.sh ne génère pas {var}"
        assert var in common_sh, f"common.sh ne génère pas {var}"
    for name in ("install.sh", "upgrade.sh"):
        text = (REPO / "scripts" / name).read_text()
        assert re.search(r"^\s*ensure_generated_secrets$", text, flags=re.M), name
    for name in ("drill.sh", "ha-failover.sh", "chaos.sh"):
        assert "$(role_password_lines)" in (REPO / "scripts/replay" / name).read_text(), name


@pytest.mark.parametrize(
    ("jwks_url", "generated"),
    [
        ("", True),
        ("http://keycloak:8080/realms/geostudio/protocol/openid-connect/certs", True),
        ("https://idp.example.org/realms/x/protocol/openid-connect/certs", False),
    ],
)
def test_identity_sync_secret_stays_empty_with_an_external_idp_rev462(tmp_path, jwks_url, generated):
    (tmp_path / ".env").write_text(f"CORE_OIDC_JWKS_URL={jwks_url}\n")
    script = f"set -euo pipefail; . {REPO}/scripts/lib/common.sh; ensure_generated_secrets"
    subprocess.run(["bash", "-c", script], cwd=tmp_path, check=True, capture_output=True)
    env = dict(line.split("=", 1) for line in (tmp_path / ".env").read_text().splitlines())
    assert bool(env.get("CORE_IDENTITY_SYNC_CLIENT_SECRET")) is generated
    assert env["CORE_EXPORT_TOKEN_SECRET"] and env["PG_APP_PASSWORD"]


def test_prod_keycloak_never_runs_start_dev():
    """§ 5 du rapport 02 : `start-dev` reste dans le compose de dev, jamais en production."""
    command = " ".join(services(PROD)["keycloak"]["command"])
    assert "kc.sh start " in command and "start-dev" not in command


def test_stack_smoke_env_defines_the_role_passwords():
    ci = (REPO / ".github/workflows/ci.yml").read_text()
    for var in ROLE_PASSWORD_VARS:
        assert f"{var}=" in ci, var


def test_backup_dumps_both_databases():
    text = BACKUP_SH.read_text()
    assert re.search(r"pg_dump [^\n]*-d gis", text)
    assert re.search(r"pg_dump [^\n]*-d keycloak", text) and "keycloak.dump" in text


def test_restore_restores_keycloak_into_its_own_database_as_its_role():
    text = RESTORE_SH.read_text()
    assert re.search(r"pg_restore [^\n]*-d keycloak", text)
    assert "--role=keycloak" in text


def test_keycloak_move_script_exports_with_users_and_never_passes_a_password_as_an_argument():
    text = (REPO / "scripts/keycloak-move-db.sh").read_text()
    assert "export --dir" in text and "--users realm_file" in text
    assert "import --dir" in text
    # Le mot de passe passe par l'environnement du conteneur (`-e KC_DB_PASSWORD` sans valeur).
    assert re.search(r"-e KC_DB_PASSWORD( |$)", text, flags=re.M)
    assert not re.search(r"KC_DB_PASSWORD=\S*\$", text.replace('KC_DB_PASSWORD="$PG_PASSWORD" $COMPOSE', ""))


KEYCLOAK_USERS_JSON = REPO / "deploy/keycloak/geostudio-users-0.json"


def _realm() -> dict:
    return json.loads(KEYCLOAK_REALM_JSON.read_text())


def test_shipped_realm_is_hardened():
    realm = _realm()
    assert realm["sslRequired"] == "external"
    policy = realm.get("passwordPolicy", "")
    for rule in ("notUsername", "notEmail", "passwordHistory"):
        assert rule in policy, rule
    assert "users" not in realm, "comptes de démonstration dans le realm livré"
    shell = next(c for c in realm["clients"] if c["clientId"] == "geostudio-shell")
    assert shell["directAccessGrantsEnabled"] is False


PASSWORD_BLACKLIST = REPO / "deploy/keycloak/password-blacklists/geostudio-passwords.txt"
PASSWORD_BLACKLIST_MOUNT = (
    "./deploy/keycloak/password-blacklists/geostudio-passwords.txt:"
    "/opt/keycloak/data/password-blacklists/geostudio-passwords.txt:ro"
)


def test_password_policy_follows_asvs_v6_2():
    """REV-418 : longueur (15 min., 64 caractères au moins acceptés), ni règle de composition
    (V6.2.5), mots de passe courants et divulgués refusés (V6.2.4, V6.2.12). Le realm livré et
    la resynchronisation d'install.sh/upgrade.sh portent la même politique."""
    policy = _realm()["passwordPolicy"]
    rules = dict(re.findall(r"(\w+)\(([^)]*)\)", policy))
    assert int(rules["length"]) >= 15
    assert int(rules["maxLength"]) >= 64
    assert not {"upperCase", "lowerCase", "digits", "specialChars"} & rules.keys()
    assert rules["passwordBlacklist"] == PASSWORD_BLACKLIST.name
    common = (REPO / "scripts/lib/common.sh").read_text()
    assert f'REALM_PASSWORD_POLICY="{policy}"' in common


def test_password_blacklist_is_lowercase_and_mounted_wherever_keycloak_runs():
    """Keycloak compare en minuscules et refuse une politique dont le fichier manque : chaque
    définition du service le monte (le prod remplace la liste des volumes par `!override`)."""
    words = PASSWORD_BLACKLIST.read_text().splitlines()
    assert len(words) > 10_000
    assert all(w and w == w.lower() and w.strip() == w for w in words)
    assert {"123456", "password", "1qaz2wsx3edc4rfv"} <= set(words)
    for path in (BASE, PROD, REPO / "deploy/drill/docker-compose.drill.yml"):
        assert PASSWORD_BLACKLIST_MOUNT in services(path)["keycloak"]["volumes"], path.name


def test_realm_signing_key_is_rsa_4096():
    """REV-425 : clé de signature RSA 4096 (ASVS V11.2.3) au realm livré ; une instance
    existante reçoit une nouvelle clé prioritaire du même nom (rotation sans coupure)."""
    providers = _realm()["components"]["org.keycloak.keys.KeyProvider"]
    rsa = [p for p in providers if p["providerId"] == "rsa-generated"]
    assert rsa and all(p["config"].get("keySize") == ["4096"] for p in rsa)
    common = (REPO / "scripts/lib/common.sh").read_text()
    assert f"name={rsa[0]['name']}" in common and """'config.keySize=["4096"]'""" in common


REV421_SHELL_SCOPES_OUT = {"address", "phone", "offline_access", "microprofile-jwt"}


def test_realm_clients_and_tokens_are_hardened():
    """REV-421 (ASVS V7.3.2, V10.4.1, V10.4.5, V10.4.8, V10.4.11) : redirections exactes, refresh
    tournés à usage unique, sessions hors ligne bornées, aucun client à portée pleine. Une instance
    existante reçoit les mêmes réglages (sync_realm_hardening, sync_shell_client)."""
    realm = _realm()
    assert realm["revokeRefreshToken"] is True and realm["refreshTokenMaxReuse"] == 0
    assert realm["offlineSessionMaxLifespanEnabled"] is True
    assert 0 < realm["offlineSessionMaxLifespan"] <= 60 * 86400
    for client in realm["clients"]:
        # Keycloak remet fullScopeAllowed à true sur admin-cli et security-admin-console à
        # l'import (vérifié sur 26.8.2) : seuls nos clients sont contraints ici.
        if client["clientId"].startswith("geostudio-"):
            assert client["fullScopeAllowed"] is False, client["clientId"]
        # Seuls les chemins relatifs des consoles intégrées de Keycloak gardent un joker.
        absolute = [u for u in client.get("redirectUris", []) if not u.startswith("/")]
        assert not [u for u in absolute if "*" in u], client["clientId"]
        assert "*" not in client.get("attributes", {}).get("post.logout.redirect.uris", "")
    shell = next(c for c in realm["clients"] if c["clientId"] == "geostudio-shell")
    assert shell["redirectUris"] == ["http://localhost:8300/"]
    # REV-423 : Keycloak notifie le cœur (réseau interne) des déconnexions hors du shell.
    assert (
        shell["attributes"]["backchannel.logout.url"]
        == "http://core:8200/v1/auth/backchannel-logout"
    )
    assert not REV421_SHELL_SCOPES_OUT & set(shell["optionalClientScopes"])
    common = (REPO / "scripts/lib/common.sh").read_text()
    for knob in (
        "revokeRefreshToken=true",
        "refreshTokenMaxReuse=0",
        "offlineSessionMaxLifespanEnabled=true",
        "clientId=admin-cli",
        "fullScopeAllowed=false",
    ):
        assert knob in common, knob
    assert all(name in common for name in REV421_SHELL_SCOPES_OUT)


def test_realm_records_login_and_admin_events():
    """REV-430 (ASVS V16.3.1) : événements de connexion (succès, échec) et d'administration
    conservés 90 jours ; une instance existante les reçoit aussi (sync_realm_hardening).
    `enabledEventTypes` vide = jeu par défaut de Keycloak (LOGIN, LOGIN_ERROR, LOGOUT… vérifié
    sur 26.8.2)."""
    realm = _realm()
    assert realm["eventsEnabled"] is True and realm["adminEventsEnabled"] is True
    assert realm["eventsExpiration"] == 90 * 86400
    assert realm["enabledEventTypes"] == []
    common = (REPO / "scripts/lib/common.sh").read_text()
    assert "-s eventsEnabled=true -s eventsExpiration=7776000 -s adminEventsEnabled=true" in common


def test_shipped_realm_requires_otp_by_role_and_maps_amr():
    """S05/REV-419 (ASVS V6.3.3, V6.5.5, V10.3.4) : OTP exigé de geostudio-mfa-required (inclus
    dans geostudio-admin, attribuable à tout rôle ou groupe), référence `otp` sur les deux
    formulaires OTP, `amr` dans le jeton (lu par le cœur), aucune fenêtre d'anticipation."""
    realm = _realm()
    assert realm["otpPolicyLookAheadWindow"] == 0
    roles = {r["name"]: r for r in realm["roles"]["realm"]}
    assert "geostudio-mfa-required" in roles
    assert roles["geostudio-admin"]["composites"]["realm"] == ["geostudio-mfa-required"]
    configs = {c["alias"]: c["config"] for c in realm["authenticatorConfig"]}
    flows = {f["alias"]: f for f in realm["authenticationFlows"]}
    for flow in ("geostudio admin OTP", "geostudio browser Browser - Conditional OTP"):
        execs = {e.get("authenticator"): e for e in flows[flow]["authenticationExecutions"]}
        role = configs[execs["conditional-user-role"]["authenticatorConfig"]]
        assert role["condUserRole"] == "geostudio-mfa-required", flow
        otp = configs[execs["auth-otp-form"]["authenticatorConfig"]]
        assert otp["default.reference.value"] == "otp", flow
        # Keycloak (AmrUtils.isAmrValid) : maxAge absent = 0, `amr` ne vaut que la seconde de
        # saisie ; l'admin recevait 403 dès l'échange du code ou le premier renouvellement.
        assert int(otp["default.reference.maxAge"]) >= realm["ssoSessionMaxLifespan"], flow
    acr = next(s for s in realm["clientScopes"] if s["name"] == "acr")
    assert "oidc-amr-mapper" in {m["protocolMapper"] for m in acr["protocolMappers"]}
    assert "acr" in realm["defaultDefaultClientScopes"]


def test_backup_exports_the_realm_with_the_automation_client():
    """REV-414 : l'OTP imposé au compte `admin` du realm master coupe le grant mot de passe ;
    la sauvegarde passe par le client de service, secret hors de la ligne de commande."""
    env = services(PROD)["backup"]["environment"]
    assert env["KEYCLOAK_CLIENT_ID"] == "geostudio-automation"
    assert env["KEYCLOAK_CLIENT_SECRET"] == "${KC_AUTOMATION_CLIENT_SECRET}"
    assert "KEYCLOAK_ADMIN_PASSWORD" not in env
    assert "KC_AUTOMATION_CLIENT_SECRET=" in ENV_EXAMPLE.read_text()
    text = BACKUP_SH.read_text()
    assert "grant_type=client_credentials" in text
    assert "client_secret=${KEYCLOAK_CLIENT_SECRET" not in text


def test_admins_must_pass_an_otp():
    realm = _realm()
    flows = {f["alias"]: f for f in realm["authenticationFlows"]}
    assert realm["browserFlow"] == "geostudio browser"
    assert any(r["name"] == "geostudio-admin" for r in realm["roles"]["realm"])
    admin_otp = flows["geostudio admin OTP"]
    by_auth = {e.get("authenticator"): e for e in admin_otp["authenticationExecutions"]}
    assert by_auth["conditional-user-role"]["requirement"] == "REQUIRED"
    assert by_auth["auth-otp-form"]["requirement"] == "REQUIRED"
    configs = {c["alias"]: c["config"] for c in realm["authenticatorConfig"]}
    assert configs[by_auth["conditional-user-role"]["authenticatorConfig"]] == {
        "condUserRole": "geostudio-mfa-required",  # S05 : composite de geostudio-admin
        "negate": "false",
    }
    reachable = {
        e.get("flowAlias")
        for alias in ("geostudio browser", "geostudio browser forms")
        for e in flows[alias]["authenticationExecutions"]
    }
    assert {"geostudio browser forms", "geostudio admin OTP"} <= reachable
    ids = [f["id"] for f in realm["authenticationFlows"] if f.get("id")]
    assert len(set(ids)) == len(ids), "identifiants de flux dupliqués"


def test_demo_users_are_mounted_in_dev_only():
    users = json.loads(KEYCLOAK_USERS_JSON.read_text())
    assert users["realm"] == "geostudio"
    assert {u["username"] for u in users["users"]} == {"alice", "bob"}
    assert all("geostudio-admin" not in (u.get("realmRoles") or []) for u in users["users"])
    base_volumes = " ".join(services(BASE)["keycloak"]["volumes"])
    prod_volumes = " ".join(services(PROD)["keycloak"]["volumes"])
    assert "geostudio-users-0.json" in base_volumes
    assert "geostudio-users-0.json" not in prod_volumes


def test_identity_sync_is_wired_to_the_worker():
    """SEC-05 : la synchro Keycloak tourne dans le worker (app.compliance.identity_sync)."""
    env = _env(services(BASE)["worker"])
    assert env["CORE_IDENTITY_SYNC_CLIENT_SECRET"] == "${CORE_IDENTITY_SYNC_CLIENT_SECRET:-}"
    assert "/protocol/openid-connect/certs" in env["CORE_OIDC_JWKS_URL"]
    # Fusion CORE+ETL+SEC : l'ancre `worker-env` le propage à etl-worker, qui le vide.
    assert _env(services(BASE)["etl-worker"])["CORE_IDENTITY_SYNC_CLIENT_SECRET"] == ""
    prod = _env(services(PROD)["worker"])
    assert prod["CORE_OIDC_JWKS_URL"] == "http://keycloak:8080/auth/realms/geostudio/protocol/openid-connect/certs"


def _queues_of(service: dict) -> set[str]:
    command = service.get("command")
    command = " ".join(command) if isinstance(command, list) else str(command or "")
    return {q for m in _WORKER_Q_RE.finditer(command) for q in m.group(1).split(",")}


def test_etl_queue_is_consumed_only_by_the_etl_worker():
    """AUD-029 : un run de pipeline ne tourne jamais dans le worker généraliste
    (ingestion, export, raster) — un OOM n'y emporte plus que son run."""
    consumers = {name for name, svc in services(BASE).items() if "etl" in _queues_of(svc)}
    assert consumers == {"etl-worker"}
    assert _queues_of(services(BASE)["etl-worker"]) == {"etl"}
    assert services(BASE)["etl-worker"]["environment"]["HEALTHCHECK_QUEUE"] == "etl"


def test_etl_worker_inherits_the_whole_worker_environment():
    """Parité (RC-2) : le run de pipeline lit les mêmes secrets, egress, S3, géocodage,
    raster et points de reprise que le worker — par ancre YAML, jamais recopiés."""
    worker_env = services(BASE)["worker"]["environment"]
    etl_env = services(BASE)["etl-worker"]["environment"]
    assert set(worker_env) <= set(etl_env), sorted(set(worker_env) - set(etl_env))
    assert "&worker-env" in BASE.read_text() and "<<: *worker-env" in BASE.read_text()


def _etl_run_budget_mib(run_mb: int, duck: str) -> int:
    """Mémoire qu'un run peut prendre : le plafond RLIMIT_DATA s'il est posé, sinon (défaut,
    décision 2026-12-07 : RLIMIT_DATA ne tient pas sous ~1,2 Go) DuckDB × 2 (le reste : pandas,
    Shapely, Python) — la borne dure est alors la limite mémoire du conteneur."""
    return run_mb if run_mb > 0 else 2 * _bytes(duck) // 2**20


def _assert_etl_budget(conc: int, run_mb: int, duck: str, limit: str) -> None:
    assert run_mb >= 0
    if run_mb > 0:
        assert _bytes(duck) * 2 <= run_mb * 2**20, (duck, run_mb)
    budget = _etl_run_budget_mib(run_mb, duck)
    assert (conc * budget + 512) * 2**20 <= _bytes(limit), (conc, budget, limit)


def test_etl_worker_runs_isolated_within_a_coherent_memory_budget():
    """AUD-029/DATA-11 : sous-processus par run, concurrence × budget d'un run + 512 Mo de
    superviseur ≤ borne du conteneur, DuckDB ≤ moitié du budget d'un run (valeurs RÉSOLUES,
    piège n°2) ; même règle sur les deux préréglages qu'écrit l'installeur."""
    svc = services(BASE)["etl-worker"]
    env = svc["environment"]
    assert env["CORE_ETL_RUN_ISOLATION"] == "subprocess"
    assert env["OPENBLAS_NUM_THREADS"] == "1"
    run_mb = int(_resolve_effective_value(str(env["CORE_ETL_RUN_MEMORY_MB"]), "CORE_ETL_RUN_MEMORY_MB"))
    duck = _resolve_effective_value(str(env["CORE_DUCKDB_MEMORY_LIMIT"]), "CORE_ETL_DUCKDB_MEMORY_LIMIT")
    limit = _resolve_effective_value(str(svc["mem_limit"]), "ETL_WORKER_MEM_LIMIT")
    conc_raw = re.search(r"worker\s+-c\s+(\S+)", str(svc["command"])).group(1)  # type: ignore[union-attr]
    conc = int(_resolve_effective_value(conc_raw, "CORE_ETL_WORKER_CONCURRENCY"))
    assert (run_mb, duck, limit, conc) == (0, "512MB", "1536m", 1)
    _assert_etl_budget(conc, run_mb, duck, limit)
    for size in ("mini", "standard"):
        p = _preset(size)
        _assert_etl_budget(int(p["CORE_ETL_WORKER_CONCURRENCY"]), int(p["CORE_ETL_RUN_MEMORY_MB"]),
                           p["CORE_ETL_DUCKDB_MEMORY_LIMIT"], p["ETL_WORKER_MEM_LIMIT"])
    documented = documented_env_vars(include_commented=False)
    for var in ("CORE_ETL_RUN_MEMORY_MB", "CORE_ETL_DUCKDB_MEMORY_LIMIT", "CORE_ETL_WORKER_CONCURRENCY",
                "CORE_ETL_KILL_GRACE_S", "ETL_WORKER_MEM_LIMIT"):
        assert var in documented, var


def test_scripts_that_restart_workers_restart_the_etl_worker():
    """Piège n°14 (jumelles) : un script qui relance `core worker` sans `etl-worker`
    laisse les runs de pipeline en file pour toujours."""
    for path in (REPO / "scripts/audit/stack-reset.sh", REPO / ".github/workflows/ci.yml",
                 REPO / "scripts/replay/ha-failover.sh"):
        for line in path.read_text().splitlines():
            if re.search(r"\bcore worker\b", line):
                assert "etl-worker" in line, f"{path.name}: {line.strip()}"


@pytest.mark.parametrize("service", ["core", "worker", "etl-worker"])
def test_etl_is_enabled_by_default_once_isolated(service):
    """D8 (2026-12-06) : pipeline actif dans l'installation standard, une fois les runs
    isolés (AUD-029). Valeur RÉSOLUE sans .env + valeur copiée par bootstrap-env."""
    raw = services(BASE)[service]["environment"]["CORE_ETL_ENABLED"]
    assert _resolve_effective_value(str(raw), "CORE_ETL_ENABLED") == "true"
    env = dict(re.findall(r"^([A-Z0-9_]+)=(.*)$", ENV_EXAMPLE.read_text(), re.MULTILINE))
    assert env["CORE_ETL_ENABLED"] == "true"


def test_etl_worker_duckdb_threads_is_a_whole_number_independent_of_fractional_cpus():
    """Revue T8 m1 : `cpus` accepte 1.5, `CORE_DUCKDB_THREADS` (PositiveInt) non — ne jamais
    dériver l'un de l'autre, sinon etl-worker redémarre en boucle."""
    raw = str(services(BASE)["etl-worker"]["environment"]["CORE_DUCKDB_THREADS"])
    assert "ETL_WORKER_CPUS" not in raw
    assert raw.strip().isdigit() or re.fullmatch(r"\$\{CORE_ETL_DUCKDB_THREADS:-\d+\}", raw)


def test_worker_renders_csp_dynamic_conf_before_serving():
    """Revue t15 (b) : la tâche périodique n'est re-déférée qu'au créneau suivant (≤ 5 min) si
    l'ancien worker a déjà pris le créneau courant ; après une montée, `csp-dynamic-sandbox`
    manquerait à Traefik (routeur `/sandbox/` en erreur). Le worker rend la conf au démarrage."""
    script = shlex.split(services(BASE)["worker"]["command"])[2]
    render = script.find("python -m scripts.refresh_csp_dynamic_conf")
    assert 0 <= render < script.find("exec env -u"), script


def test_scripts_never_pull_the_unpublished_minio_mc_image():
    """#311 : `minio/mc` n'est plus publié sur Docker Hub (« not found », nocturne du
    2026-12-22) — même verrouillage que minio/minio. Les scripts d'audit construisent
    le client `mc` compilé par deploy/backup/Dockerfile (commit épinglé, AGPL)."""
    offenders = []
    for path in [*(REPO / "scripts").rglob("*.sh"), *(REPO / ".github").rglob("*.yml")]:
        for line in path.read_text().splitlines():
            if re.search(r"(?<![\w./-])minio/mc\b(?!/releases)", line):
                offenders.append(f"{path.relative_to(REPO)}: {line.strip()}")
    assert offenders == [], offenders
    reset = (REPO / "scripts/audit/stack-reset.sh").read_text()
    assert "deploy/backup" in reset, "stack-reset.sh doit construire mc depuis deploy/backup"


def test_sec11_trivy_fixes_stay_in_the_dockerfiles():
    """SEC-11 : correctifs à la source des CRITICAL corrigeables relevés par la porte Trivy de
    release v0.6.0 (aucune exception dans .trivyignore). Retirer une garde en même temps que
    le correctif, une fois l'amont à jour."""
    postgis = (REPO / "deploy/postgis/Dockerfile").read_text()
    assert "COPY --from=gosu /out/gosu /usr/local/bin/gosu" in postgis
    assert re.search(r"^ARG GOSU_COMMIT=[0-9a-f]{40}$", postgis, re.M)
    minio = (REPO / "deploy/minio/Dockerfile").read_text()
    assert re.search(r"^ARG GRPC_VERSION=1\.79\.[3-9]|^ARG GRPC_VERSION=1\.[89]\d", minio, re.M)
    assert re.search(r"^ARG AMQP091_VERSION=1\.1[3-9]", minio, re.M)
    assert "go get google.golang.org/grpc@v${GRPC_VERSION}" in minio
    assert "apk upgrade --no-cache brotli-libs" in (REPO / "shell/Dockerfile").read_text()
    titiler = (REPO / "deploy/titiler/Dockerfile").read_text()
    assert "apt-get -y --no-install-recommends upgrade" in titiler
    assert "anyio>=4.14.2" in (REPO / "deploy/titiler/requirements.in").read_text().splitlines()
    ignores = [
        line for line in (REPO / ".trivyignore").read_text().splitlines()
        if line.strip() and not line.startswith("#")
    ]
    assert ignores == [], "SEC-11 : aucune exception tant qu'un correctif existe"


def test_shell_bundle_carries_no_gcp_service_account_literal():
    """SEC-11 : `{"type": "service_account", …}` en placeholder i18n déclenchait la règle de
    secret gcp-service-account de Trivy (CRITICAL) sur dist-export, donc sur 2 images."""
    offenders = [
        str(p.relative_to(REPO))
        for p in (REPO / "shell/src").rglob("*.ts*")
        if re.search(r'"type":\s*"service_account"', p.read_text()) and "test" not in p.name
    ]
    assert offenders == [], offenders


def test_keycloak_move_script_hands_the_data_volume_back_to_uid_1000():
    """REV-458 : `run -u 0` monte keycloak-data ; ce que root y crée doit être rendu à 1000:0
    sur toute sortie (trap EXIT), sinon keycloak ne relit plus son volume."""
    script = (REPO / "scripts/keycloak-move-db.sh").read_text()
    assert "-u 0" in script
    trap = next(ln for ln in script.splitlines() if ln.startswith("trap "))
    assert "fix_owner" in trap and "EXIT" in trap
    body = script.split("fix_owner() {")[1].split("\n}\n")[0]
    assert "chown 1000:0" in body and "/opt/keycloak/data" in body and "-writable" in body


def test_stack_smoke_probes_trace_and_cl_te_framing():
    """REV-436 : TRACE refusé (404 ou 405) et Content-Length + Transfer-Encoding -> 400 sur shell et cœur."""
    smoke = (REPO / "scripts/ci/stack-smoke.sh").read_text()
    assert "-X TRACE" in smoke and "(404 ou 405 attendu)" in smoke
    assert "Transfer-Encoding: chunked" in smoke and "(400 attendu)" in smoke


def test_tenant_look_stylesheet_and_look_fonts_are_allowed_by_the_prod_csp():
    """Marque blanche (T14) et look d'app `tenant` : `<VITE_CORE_URL>/v1/looks/tenant-<id>.css` est
    chargé en `<link>` sous la CSP `csp-dynamic` (style-src 'self'), et les polices des looks
    (IBM Plex Sans de la marque comprise) sous `default-src 'self'` faute de font-src. Tenu tant
    que le cœur est servi sur l'origine du shell (`/api`) et que ces feuilles ne pointent jamais
    ailleurs ; Helm (deux origines) : test_helm_chart, style-src élargi au seul cœur."""
    from app.security.service import CspAllowlist
    from app.security.traefik_render import build_csp_value

    prod = services(PROD)
    host = "Host(`${GEOSTUDIO_PUBLIC_HOST}`)"
    assert prod["shell"]["environment"]["VITE_CORE_URL"] == "https://${GEOSTUDIO_PUBLIC_HOST}/api"
    core_rule = _traefik_labels(prod["core"])["traefik.http.routers.core.rule"]
    assert core_rule == f"{host} && PathPrefix(`/api`)"
    assert _traefik_labels(prod["shell"])["traefik.http.routers.shell.rule"] == host
    empty = CspAllowlist()
    csp = dict(
        d.strip().split(" ", 1) for d in build_csp_value(empty, frame_ancestors=True).split(";")
    )
    assert csp["default-src"] == "'self'" and "font-src" not in csp
    assert "'self'" in csp["style-src"].split()
    # Polices auto-hébergées : aucune feuille de polices ne référence une autre origine.
    fonts = [REPO / "shell/src/styles/fonts.css", *(REPO / "shell/src/styles/fonts").glob("*.css")]
    assert any(f.name == "plex-sans.css" for f in fonts)
    for sheet in fonts:
        for url in re.findall(r"url\(([^)]+)\)", sheet.read_text(encoding="utf-8")):
            assert not re.match(r"""["']?(https?:)?//""", url), (sheet.name, url)
