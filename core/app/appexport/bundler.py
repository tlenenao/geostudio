# SPDX-License-Identifier: Apache-2.0
"""Assemble le zip d'export : runtime prébâti (jamais reconstruit par ce
job) + config sérialisée en JSON, lue au runtime par
shell/src/staticExport/entry.tsx via un fetch relatif — aucune invocation
Node/Vite ici.

Mode Statique (SP-18a) : `connection=None`, le fichier geostudio-app-
config.json contient la config déjà gelée (freeze_config) par l'appelant.
Mode Connecté (SP-18b) : `connection={"coreUrl": ...}`, la config passée
n'est PAS gelée (elle garde ses DataSources "features"/"statistics"
d'origine) — un second fichier geostudio-connection.json embarque l'URL du
cœur d'origine ; sa présence/absence dans le zip est le seul signal dont
entry.tsx a besoin pour choisir createItemClient (réseau réel) vs
createStaticItemClient (aucun réseau)."""

import json
import os
import tempfile
import zipfile
from typing import IO

from app.configs.schemas import BuilderConfig
from app.settings import get_settings

# En mémoire jusqu'à 8 Mio, sur disque au-delà : le zip n'est jamais matérialisé en RAM.
_SPOOL_BYTES = 8 * 1024 * 1024


def _spooled_zip(fill) -> IO[bytes]:
    """Construit un zip dans un fichier temporaire, rembobiné ; l'appelant le ferme."""
    spool = tempfile.SpooledTemporaryFile(max_size=_SPOOL_BYTES)  # noqa: SIM115
    try:
        with zipfile.ZipFile(spool, "w", zipfile.ZIP_DEFLATED) as zf:
            fill(zf)
        spool.seek(0)
    except BaseException:
        spool.close()
        raise
    return spool


def build_bundle_zip(
    config: BuilderConfig,
    *,
    runtime_dir: str,
    connection: dict | None = None,
) -> IO[bytes]:
    entry_path = os.path.join(runtime_dir, "index.export.html")
    if not os.path.isfile(entry_path):
        raise FileNotFoundError(f"export runtime not found at {entry_path}")

    def fill(zf: zipfile.ZipFile) -> None:
        zf.write(entry_path, "index.html")
        assets_dir = os.path.join(runtime_dir, "assets")
        if os.path.isdir(assets_dir):
            for name in os.listdir(assets_dir):
                zf.write(os.path.join(assets_dir, name), f"assets/{name}")
        # Frame et pont de la sandbox des extensions (D6) : sans eux, un widget d'extension
        # isolé ne se monte pas dans le zip exporté (publicDir de Vite → dist-export/sandbox).
        # Copie récursive (suivi revue t14) : un sous-dossier ne casse ni ne se perd.
        sandbox_dir = os.path.join(runtime_dir, "sandbox")
        for root, _dirs, files in os.walk(sandbox_dir):
            for name in files:
                path = os.path.join(root, name)
                rel = os.path.relpath(path, sandbox_dir).replace(os.sep, "/")
                zf.write(path, f"sandbox/{rel}")
        zf.writestr("geostudio-app-config.json", config.model_dump_json(by_alias=True))
        if connection is not None:
            zf.writestr("geostudio-connection.json", json.dumps(connection))

    return _spooled_zip(fill)


_STANDALONE_COMPOSE = """\
services:
  app:
    image: ghcr.io/tlenenao/geostudio-appexport-standalone:{tag}
    ports:
      - "8090:8000"
    volumes:
      - ./data:/data:ro
    restart: unless-stopped
"""

_STANDALONE_README = """\
# App GeoStudio exportée (mode Autoporté)

## Démarrer

    docker compose up -d

Puis ouvrir http://localhost:8090

## Contenu

- `data/geostudio-app-config.json` : configuration de l'app (figée à l'export).
- `data/manifest.json` : métadonnées des collections figées.
- `data/snapshot/` : instantané des données au format GeoParquet.

Le conteneur est strictement en lecture seule : aucune donnée n'est jamais
écrite. Un ré-export manuel depuis GeoStudio est nécessaire pour rafraîchir
l'instantané.
"""


def build_standalone_bundle_zip(config: BuilderConfig, *, snapshot_dir: str) -> IO[bytes]:
    if not os.path.isdir(snapshot_dir):
        raise FileNotFoundError(f"snapshot directory not found at {snapshot_dir}")

    def fill(zf: zipfile.ZipFile) -> None:
        zf.writestr("data/geostudio-app-config.json", config.model_dump_json(by_alias=True))
        for root, _dirs, files in os.walk(snapshot_dir):
            for name in files:
                full = os.path.join(root, name)
                rel = os.path.relpath(full, snapshot_dir)
                zf.write(full, arcname=f"data/{rel}")
        # Image épinglée à la version du cœur exportateur (j10b-009) ; « latest »
        # seulement hors déploiement versionné (GEOSTUDIO_VERSION absente, dev).
        tag = get_settings().geostudio_version or "latest"
        zf.writestr("docker-compose.yml", _STANDALONE_COMPOSE.replace("{tag}", tag))
        zf.writestr("README.md", _STANDALONE_README)

    return _spooled_zip(fill)
