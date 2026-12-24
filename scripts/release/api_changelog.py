#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Journal public des changements d'API (X07, porte V2) : `docs/reference/changements-api.md`.

Une section par version publiée (tag `vX.Y.Z`), produite par `oasdiff changelog` entre le
`core/openapi.json` du tag précédent et celui du tag. Les préversions (`-rc…`) sont ignorées.

  scripts/release/api_changelog.py --write                 # régénère depuis les tags
  scripts/release/api_changelog.py --write --next v0.7.0   # avant de poser le tag v0.7.0 :
                                                           # core/openapi.json courant = v0.7.0
  scripts/release/api_changelog.py --check                 # 1 si la page est périmée (CI)

`--check` reprend la version préparée par `--next` (première section absente des tags), pour que
le commit de préparation reste vert avant le tag. Binaire : `$OASDIFF` (défaut `oasdiff`)."""

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAGE = ROOT / "docs" / "reference" / "changements-api.md"
_FINAL = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")
_SECTION = re.compile(r"^## (v\d+\.\d+\.\d+) ", re.M)
TITLE = "# Journal des changements de l'API\n\n"
BANNER = (
    "> Fichier **généré** par `scripts/release/api_changelog.py` (oasdiff) — ne pas l'éditer ; "
    "le job CI `api-breaking` échoue s'il est périmé. Une section par version publiée, de la plus "
    "récente à la plus ancienne ; les routes `x-experimental` y figurent aussi (hors contrat, "
    "ADR 0030).\n\n"
)


def _key(tag: str) -> tuple[int, ...]:
    m = _FINAL.match(tag)
    assert m, tag
    return tuple(int(g) for g in m.groups())


def release_tags(tags: list[str]) -> list[str]:
    return sorted((t for t in tags if _FINAL.match(t)), key=_key)


def section(version: str, base: str | None, diff: str) -> str:
    if base is None:
        return f"## {version}\n\nPremière version publiée du contrat : pas de diff.\n"
    body = diff.split("\n", 1)[1] if diff.startswith("# ") else diff  # titre oasdiff (info.version)
    body = re.sub(r"^#", "##", body, flags=re.M)  # sous la section de version
    return f"## {version} (depuis {base})\n\n{body.strip()}\n"


def render(sections: list[str]) -> str:
    return TITLE + BANNER + "\n".join(reversed(sections))


def pending_version(page: str, tags: list[str]) -> str | None:
    """Version préparée par `--next` : première section, plus récente que le dernier tag."""
    m = _SECTION.search(page)
    if not m or m.group(1) in tags:
        return None
    last = release_tags(tags)
    return m.group(1) if not last or _key(m.group(1)) > _key(last[-1]) else None


def _oasdiff(base: Path, rev: Path) -> str:
    cmd = [os.environ.get("OASDIFF", "oasdiff"), "changelog", str(base), str(rev)]
    cmd += ["--format", "markdown", "--allow-external-refs=false"]
    return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout


def build(next_version: str | None) -> str:
    tags = release_tags(subprocess.check_output(["git", "-C", str(ROOT), "tag"], text=True).split())
    with tempfile.TemporaryDirectory() as tmp:
        specs = []
        for tag in tags:
            path = Path(tmp) / f"{tag}.json"
            spec = f"{tag}:core/openapi.json"
            path.write_bytes(subprocess.check_output(["git", "-C", str(ROOT), "show", spec]))
            specs.append((tag, path))
        if next_version and next_version not in tags:
            specs.append((next_version, ROOT / "core" / "openapi.json"))
        sections = [section(specs[0][0], None, "")] if specs else []
        sections += [
            section(v, base, _oasdiff(base_path, p))
            for (base, base_path), (v, p) in zip(specs, specs[1:], strict=False)
        ]
        return render(sections)


def main(argv: list[str]) -> int:
    next_version = argv[argv.index("--next") + 1] if "--next" in argv else None
    if next_version and not _FINAL.match(next_version):
        print(f"--next attend vX.Y.Z, reçu {next_version!r}", file=sys.stderr)
        return 2
    if "--write" in argv:
        PAGE.write_text(build(next_version), encoding="utf-8")
        return 0
    current = PAGE.read_text(encoding="utf-8") if PAGE.exists() else ""
    tags = subprocess.check_output(["git", "-C", str(ROOT), "tag"], text=True).split()
    if current != build(pending_version(current, tags)):
        print(
            "périmé : docs/reference/changements-api.md — "
            "scripts/release/api_changelog.py --write [--next vX.Y.Z]"
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
