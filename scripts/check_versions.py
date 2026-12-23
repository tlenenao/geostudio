# SPDX-License-Identifier: Apache-2.0
"""V3 / CORE-15 / QDC-01 : une seule version pour tout le dépôt.

Référence : GEOSTUDIO_VERSION de .env.example (tag vX.Y.Z), ou le tag passé en argument.
Chaque source doit porter X.Y.Z (ou vX.Y.Z pour les champs qui décrivent un tag d'image).
Appelé par ci.yml (cohérence à chaque PR) et release.yml (référence == tag poussé).
Bibliothèque standard seule (exécuté par le python3 du runner)."""

import json
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _match(path: Path, pattern: str) -> str:
    found = re.search(pattern, path.read_text(), re.M)
    return found.group(1) if found else ""


def collect(root: Path) -> dict[str, str]:
    """Chaque source de version du dépôt -> valeur lue telle quelle."""
    tauri = root / "desktop-etl/src-tauri"
    lock = json.loads((root / "shell/package-lock.json").read_text())
    return {
        ".env.example GEOSTUDIO_VERSION": _match(
            root / ".env.example", r"^GEOSTUDIO_VERSION=(\S+)$"
        ),
        "core/pyproject.toml": tomllib.loads((root / "core/pyproject.toml").read_text())["project"][
            "version"
        ],
        "core/openapi.json info.version": json.loads((root / "core/openapi.json").read_text())[
            "info"
        ]["version"],
        "core/uv.lock geostudio-core": _match(
            root / "core/uv.lock", r'^name = "geostudio-core"\nversion = "([^"]+)"'
        ),
        "shell/package.json": json.loads((root / "shell/package.json").read_text())["version"],
        "sdk/package.json": json.loads((root / "sdk/package.json").read_text())["version"],
        "clients/python/pyproject.toml": tomllib.loads(
            (root / "clients/python/pyproject.toml").read_text()
        )["project"]["version"],
        "shell/package-lock.json": lock["version"],
        'shell/package-lock.json packages[""]': lock["packages"][""]["version"],
        "desktop-etl/src-tauri/tauri.conf.json": json.loads(
            (tauri / "tauri.conf.json").read_text()
        )["version"],
        "desktop-etl/src-tauri/Cargo.toml": tomllib.loads((tauri / "Cargo.toml").read_text())[
            "package"
        ]["version"],
        "desktop-etl/src-tauri/Cargo.lock": _match(
            tauri / "Cargo.lock", r'^name = "geostudio-desktop-etl"\nversion = "([^"]+)"'
        ),
        "deploy/helm/geostudio/Chart.yaml version": _match(
            root / "deploy/helm/geostudio/Chart.yaml", r'^version:\s*"?([^"\s]+)"?\s*$'
        ),
        "deploy/helm/geostudio/Chart.yaml appVersion": _match(
            root / "deploy/helm/geostudio/Chart.yaml", r'^appVersion:\s*"?([^"\s]+)"?\s*$'
        ),
        "deploy/proxmox/ansible/group_vars/all.yml": _match(
            root / "deploy/proxmox/ansible/group_vars/all.yml",
            r'^geostudio_version:\s*"?([^"\s]+)"?\s*$',
        ),
        "deploy/oci/ansible/group_vars/all.yml": _match(
            root / "deploy/oci/ansible/group_vars/all.yml",
            r'^geostudio_version:\s*"?([^"\s]+)"?\s*$',
        ),
    }


def mismatches(found: dict[str, str], tag: str) -> list[str]:
    want = tag.removeprefix("v")
    return [
        f"{source} = {value!r} (attendu {want} ou v{want})"
        for source, value in found.items()
        if value.removeprefix("v") != want
    ]


def node_mismatches(root: Path) -> list[str]:
    """#294 : le Node majeur de `engines` du shell (>=N) est celui de la CI, des images
    et des prérequis de README/CONTRIBUTING."""
    engines = json.loads((root / "shell/package.json").read_text()).get("engines", {})
    found = re.fullmatch(r">=(\d+)", engines.get("node", ""))
    if not found:
        return [f"shell/package.json engines.node = {engines.get('node')!r} (attendu >=N)"]
    want = found.group(1)
    errors = []
    for wf in sorted((root / ".github/workflows").glob("*.yml")):
        for major in re.findall(r"node-version:\s*['\"]?(\d+)", wf.read_text()):
            if major != want:
                rel = wf.relative_to(root)
                errors.append(f"{rel} node-version = {major!r} (attendu {want}, engines shell)")
    for dockerfile in sorted(root.glob("**/Dockerfile*")):
        if "node_modules" in dockerfile.parts:
            continue
        for major in re.findall(r"^FROM node:(\d+)", dockerfile.read_text(), re.M):
            if major != want:
                rel = dockerfile.relative_to(root)
                errors.append(f"{rel} FROM node:{major} (attendu {want}, engines shell)")
    for doc in ("README.md", "README.en.md", "CONTRIBUTING.md"):
        if not re.search(rf"\bNode(?:\.js)? {want}\b", (root / doc).read_text()):
            errors.append(f"{doc} : prérequis « Node {want} » absent (engines shell)")
    return errors


def main(argv: list[str]) -> int:
    found = collect(ROOT)
    tag = argv[1] if len(argv) > 1 else found[".env.example GEOSTUDIO_VERSION"]
    if not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
        print(f"::error::référence de version {tag!r} : attendu vX.Y.Z")
        return 1
    errors = mismatches(found, tag) + node_mismatches(ROOT)
    for error in errors:
        print(f"::error::{error}")
    if not errors:
        print(f"versions alignées sur {tag} ({len(found)} sources)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
