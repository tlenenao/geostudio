# SPDX-License-Identifier: Apache-2.0
"""CLI `gs` (X03) : santé, import et export par l'API du cœur ; sauvegarde et restauration
par le service `backup` du compose de production (mêmes commandes que le runbook
docs/runbooks/2026-07-24-restauration-sauvegardes.md).

URL du cœur : `--url` ou `GS_URL`. Jeton : `GS_TOKEN` seulement (jamais en argument, il
serait lisible dans la liste des processus)."""

import argparse
import json
import mimetypes
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from urllib.request import Request, build_opener

from . import ApiError, Client, _NoRedirect

POLL_SECONDS = 2.0
_DONE = {"done"}
_FAILED = {"error", "failed", "cancelled"}
_PROD_FILES = ["-f", "docker-compose.yml", "-f", "docker-compose.prod.yml"]
_opener = build_opener(_NoRedirect)


def _client(args: argparse.Namespace) -> Client:
    if not args.url:
        raise SystemExit("gs: URL du cœur requise (--url ou GS_URL)")
    return Client(args.url, token=os.environ.get("GS_TOKEN"), timeout=args.timeout)


def _presigned(url: str, method: str, data: bytes | None = None, ctype: str = "") -> bytes:
    # URL fournie par le serveur : http(s) seulement (sinon file:// lirait un fichier local),
    # et jamais de jeton Bearer (signature dans l'URL).
    if urlsplit(url).scheme not in ("http", "https"):
        raise ValueError(f"URL présignée refusée : {url!r}")
    headers = {"Content-Type": ctype} if ctype else {}
    with _opener.open(Request(url, data=data, headers=headers, method=method)) as response:
        body: bytes = response.read()
        return body


def _wait(poll: Any, deadline: float) -> dict[str, Any]:
    while True:
        job: dict[str, Any] = poll()
        if job["status"] in _DONE | _FAILED:
            return job
        if time.monotonic() > deadline:
            raise TimeoutError(f"job toujours « {job['status']} »")
        time.sleep(POLL_SECONDS)


def cmd_health(args: argparse.Namespace) -> int:
    client = _client(args)
    client.token = None  # route publique
    health = client.health_health_get()
    print(json.dumps(health))
    return 0 if health.get("status") == "ok" and health.get("database") == "ok" else 1


def cmd_import(args: argparse.Namespace) -> int:
    client, path = _client(args), Path(args.file)
    data = path.read_bytes()
    ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    presign = client.presign_upload_v1_uploads_presign_post(
        body={"filename": path.name, "contentType": ctype, "size": len(data)}
    )
    _presigned(presign["uploadUrl"], "PUT", data, ctype)
    body = {"key": presign["key"], "filename": path.name}
    if args.collection:
        body["collectionId"] = args.collection
    body["collectionTitle"] = args.title or path.stem
    job_id = client.create_upload_job_v1_uploads_post(body=body)["jobId"]
    job = _wait(
        lambda: client.get_upload_job_v1_uploads__job_id__get(job_id),
        time.monotonic() + args.timeout,
    )
    print(json.dumps(job))
    return 0 if job["status"] in _DONE else 1


def cmd_export(args: argparse.Namespace) -> int:
    client, out = _client(args), Path(args.output)
    result = client.export_collection_items_v1_collections__collection_id__export_items_get(
        args.collection, format=args.format, bbox=args.bbox
    )
    if isinstance(result, dict) and set(result) == {"jobId"}:  # 202 : export asynchrone
        poll = (
            client.get_collection_export_job_v1_collections__collection_id__export_jobs__job_id__get
        )
        job = _wait(lambda: poll(args.collection, result["jobId"]), time.monotonic() + args.timeout)
        if job["status"] not in _DONE:
            print(json.dumps(job), file=sys.stderr)
            return 1
        result = _presigned(job["resultUrl"], "GET")
    out.write_bytes(result if isinstance(result, bytes) else json.dumps(result).encode())
    print(out)
    return 0


def _compose() -> list[str]:
    # Le service `backup` n'existe que dans l'overlay de production ; COMPOSE_FILE prime.
    return ["docker", "compose", *([] if os.environ.get("COMPOSE_FILE") else _PROD_FILES)]


def _run(argv: list[str]) -> int:
    return subprocess.run(argv).returncode


def cmd_backup(args: argparse.Namespace) -> int:
    return _run([*_compose(), "run", "--rm", "--entrypoint", "/usr/local/bin/backup.sh", "backup"])


def cmd_restore(args: argparse.Namespace) -> int:
    archive = Path(args.directory).resolve()
    if not (archive / "postgres.dump").is_file():
        print(f"gs: {archive}/postgres.dump absent (archive déchiffrée attendue)", file=sys.stderr)
        return 2
    if not args.yes:
        print(
            "gs: restauration destructive (pg_restore --clean), relancer avec --yes",
            file=sys.stderr,
        )
        return 2
    return _run(
        [
            *_compose(),
            "run",
            "--rm",
            "-v",
            f"{archive}:/backup/restore:ro",
            "--entrypoint",
            "/usr/local/bin/restore.sh",
            "backup",
            archive.name,
        ]
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="gs", description="Exploitation de GeoStudio.")
    parser.add_argument("--url", default=os.environ.get("GS_URL"), help="URL du cœur (GS_URL)")
    parser.add_argument("--timeout", type=float, default=3600.0, help="attente maximale (s)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("health", help="santé du cœur (0 si API et base OK)").set_defaults(
        func=cmd_health
    )
    p = sub.add_parser("import", help="importer un fichier (nouvelle collection ou ajout)")
    p.add_argument("file")
    p.add_argument("--title", help="titre de la nouvelle collection (défaut : nom du fichier)")
    p.add_argument("--collection", help="ajouter à cette collection existante")
    p.set_defaults(func=cmd_import)
    p = sub.add_parser("export", help="exporter les entités d'une collection")
    p.add_argument("collection")
    p.add_argument("--format", required=True, help="geojson, csv, gpkg…")
    p.add_argument("--bbox")
    p.add_argument("-o", "--output", required=True)
    p.set_defaults(func=cmd_export)
    sub.add_parser("backup", help="sauvegarde complète (service backup)").set_defaults(
        func=cmd_backup
    )
    p = sub.add_parser("restore", help="restaurer une archive déchiffrée (runbook §3-4)")
    p.add_argument("directory", help="répertoire <horodatage>/ déchiffré")
    p.add_argument("--yes", action="store_true", help="confirmer l'écrasement des données")
    p.set_defaults(func=cmd_restore)
    args = parser.parse_args(argv)
    try:
        code: int = args.func(args)
    except (ApiError, ValueError, TimeoutError, OSError) as error:
        print(f"gs: {error}", file=sys.stderr)
        return 1
    return code


if __name__ == "__main__":
    sys.exit(main())
