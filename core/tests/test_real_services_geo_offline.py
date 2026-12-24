# SPDX-License-Identifier: Apache-2.0
"""Garde : les conteneurs geo ne téléchargent rien de tiers au run (PBF Monaco versionné).
Cause racine d'un rouge CI : `curl: (7)` vers download.geofabrik.de depuis les conteneurs."""

import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "ci" / "real-services.sh"
PBF = ROOT / "core" / "tests" / "realservice" / "fixtures" / "monaco.osm.pbf"


def _up_geo() -> str:
    text = SCRIPT.read_text(encoding="utf-8")
    body = text.split("up_geo() {", 1)[1].split("\n}\n", 1)[0]
    return "\n".join(ln for ln in body.splitlines() if not ln.lstrip().startswith("#"))


def test_up_geo_has_no_runtime_download():
    body = _up_geo()
    assert "geofabrik" not in body and "PBF_URL" not in body and "tile_urls" not in body
    assert "PBF_PATH=" in body and "docker cp" in body


def test_pinned_sha256_matches_fixture():
    pinned = re.search(r"\b([0-9a-f]{64})\b", _up_geo())
    assert pinned, "sha256 épinglé absent"
    assert hashlib.sha256(PBF.read_bytes()).hexdigest() == pinned.group(1)
