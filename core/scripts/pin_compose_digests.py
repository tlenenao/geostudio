#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Génère, au release, l'override compose qui épingle les images GeoStudio par digest
(ADR 0014) : `COMPOSE_FILE="$(grep ^COMPOSE_FILE= .env | cut -d= -f2-):docker-compose.digests.yml"
docker compose up` (l'overlay digests s'ajoute à COMPOSE_FILE de .env : un `-f` ferait ignorer
l'overlay d'entrée réseau). Les digests viennent des fichiers
`<image>.digest` écrits par `_build-and-push.yml` — jamais écrits à la main.
Depuis OPS-04 les images vivent dans la base ET la prod : les deux sont lues.
N'y passer QUE des compose toujours chargés (base, prod, entrée réseau) : un service déclaré ici
existe même sans sa surcouche (revue T11 : pg-wal-ship fantôme sans PITR). L'épinglage de la
surcouche PITR est dérivé à l'installation (scripts/lib/common.sh, pin_pitr_overlay).
La 1re ligne porte la version (`# geostudio-version: vX.Y.Z`) : verify-images.sh refuse un fichier
d'une autre version que GEOSTUDIO_VERSION (montée de version sans re-téléchargement).

Usage : pin_compose_digests.py <version> <dossier digests> <sortie.yml> <compose>..."""

import pathlib
import sys

import yaml

PREFIX = "ghcr.io/tlenenao/"


class _ComposeLoader(yaml.SafeLoader):
    """docker-compose.prod.yml utilise les tags de fusion Compose (`!reset`, `!override`)."""


_ComposeLoader.add_multi_constructor("!", lambda loader, suffix, node: None)


def load_compose(path: pathlib.Path) -> dict:
    return yaml.load(path.read_text(), Loader=_ComposeLoader)  # noqa: S506


def load_services(paths: list[pathlib.Path]) -> dict:
    """Services fusionnés clé par clé dans l'ordre des fichiers (comme `-f a -f b`) : pour ce
    qui compte ici, la dernière `image:` déclarée l'emporte."""
    merged: dict[str, dict] = {}
    for path in paths:
        for name, svc in (load_compose(path).get("services") or {}).items():
            merged.setdefault(name, {}).update(svc or {})
    return {"services": merged}


def build_override(prod: dict, digests: dict[str, str]) -> str:
    services = {}
    for name, svc in prod["services"].items():
        image = svc.get("image") or ""
        if image.startswith(PREFIX):
            base = image[len(PREFIX) :].split(":")[0]
            # KeyError voulu si un digest manque : jamais de repli silencieux sur le tag.
            services[name] = {"image": f"{PREFIX}{base}@{digests[base]}"}
    return yaml.safe_dump({"services": services}, sort_keys=True)


def main() -> int:
    version = sys.argv[1]
    digests_dir, out, *composes = map(pathlib.Path, sys.argv[2:])
    digests = {p.stem: p.read_text().strip() for p in digests_dir.glob("*.digest")}
    header = f"# geostudio-version: {version}\n"
    out.write_text(header + build_override(load_services(composes), digests))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
