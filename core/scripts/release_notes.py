#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""OPS-05 : notes de la Release GitHub = section de la version dans CHANGELOG.md (Keep a
Changelog). Une préversion (vX.Y.Z-rcN) reprend la section X.Y.Z.

Usage : release_notes.py <CHANGELOG.md> <vX.Y.Z>"""

import pathlib
import re
import sys


def section(changelog: str, tag: str) -> str:
    version = tag.removeprefix("v").split("-")[0]
    match = re.search(
        rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|\Z)",
        changelog,
        re.MULTILINE | re.DOTALL,
    )
    if not match:
        raise SystemExit(f"CHANGELOG.md : section [{version}] introuvable")
    body = match.group(1).strip()
    if not body:
        raise SystemExit(f"CHANGELOG.md : section [{version}] vide")
    return body + "\n"


def main() -> int:
    path, tag = sys.argv[1:3]
    sys.stdout.write(section(pathlib.Path(path).read_text(), tag))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
