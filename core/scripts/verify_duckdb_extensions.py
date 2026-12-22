# SPDX-License-Identifier: Apache-2.0
"""Vérifie (build des images) que les extensions DuckDB installées sont celles du manifeste
`duckdb-extensions.lock.json` (#302) : version de DuckDB et sha256 par fichier.

    python verify_duckdb_extensions.py [--lock F] [nom ...]   # vérifie (défaut : toutes)
    python verify_duckdb_extensions.py --refresh              # réécrit les sha256 depuis les dépôts

Stdlib + duckdb uniquement : tourne dans les Dockerfile avant la copie de `app/`."""

import argparse
import gzip
import hashlib
import json
import pathlib
import sys
import urllib.request

import duckdb

PLATFORMS = ("linux_amd64", "linux_arm64")
HOSTS = {"core": "extensions.duckdb.org", "community": "community-extensions.duckdb.org"}


def installed_path(name: str, version: str, platform: str) -> pathlib.Path:
    return (
        pathlib.Path.home()
        / ".duckdb/extensions"
        / f"v{version}"
        / platform
        / f"{name}.duckdb_extension"
    )


def verify(lock: dict, names: list[str], platform: str, version: str) -> list[str]:
    errors = []
    if version != lock["duckdb"]:
        errors.append(f"duckdb {version} != {lock['duckdb']} du manifeste")
    for name in names or list(lock["extensions"]):
        want = lock["extensions"][name]["sha256"].get(platform)
        path = installed_path(name, version, platform)
        if want is None:
            errors.append(f"{name}: pas de hash pour {platform}")
        elif not path.is_file():
            errors.append(f"{name}: {path} absent")
        elif (got := hashlib.sha256(path.read_bytes()).hexdigest()) != want:
            errors.append(f"{name}: sha256 {got} != {want}")
    return errors


def refresh(lock: dict) -> None:
    for name, ext in lock["extensions"].items():
        for platform in PLATFORMS:
            url = f"https://{HOSTS[ext['repository']]}/v{lock['duckdb']}/{platform}/{name}.duckdb_extension.gz"
            req = urllib.request.Request(url, headers={"User-Agent": "curl/8"})
            with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310 - https fixe
                ext["sha256"][platform] = hashlib.sha256(gzip.decompress(r.read())).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--lock", default=str(pathlib.Path(__file__).parent.parent / "duckdb-extensions.lock.json")
    )
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("names", nargs="*")
    args = ap.parse_args()
    lock_path = pathlib.Path(args.lock)
    lock = json.loads(lock_path.read_text())
    if args.refresh:
        lock["duckdb"] = duckdb.__version__
        refresh(lock)
        lock_path.write_text(json.dumps(lock, indent=2, ensure_ascii=False) + "\n")
        return 0
    platform = duckdb.connect().execute("PRAGMA platform").fetchone()[0]
    errors = verify(lock, args.names, platform, duckdb.__version__)
    for e in errors:
        print(f"duckdb-extensions: {e}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
