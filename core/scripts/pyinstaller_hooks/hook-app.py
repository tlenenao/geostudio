# SPDX-License-Identifier: Apache-2.0
"""Données lues par le cœur à côté de ses modules (app/configs/*.json, app/looks, app/starter) :
sans elles le binaire gelé s'arrête à l'import. `--collect-data app` ne convient pas : il exige
que `app` soit importable par PyInstaller lui-même (PYTHONPATH), sinon il est ignoré."""

from pathlib import Path

_CORE = Path(__file__).resolve().parents[2]
datas = [
    (str(f), str(f.parent.relative_to(_CORE)))
    for pattern in ("*.json", "*.geojson")
    for f in (_CORE / "app").rglob(pattern)
]
