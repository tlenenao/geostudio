# SPDX-License-Identifier: Apache-2.0
"""Fichiers servis par plages d'octets dans un processus séparé, pour les lectures GDAL distantes.

GDAL garde le verrou Python pendant ses requêtes : un serveur du même processus ne peut lui
répondre qu'une fois son délai écoulé (20 s par requête)."""

import pathlib
import re
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LOG = "requests.log"


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    root: pathlib.Path

    def _serve(self, *, body: bool) -> None:
        path = self.root / self.path.lstrip("/")
        if not path.is_file():
            self.send_error(404)
            return
        data = path.read_bytes()
        asked = self.headers.get("Range")
        match = re.match(r"bytes=(\d+)-(\d*)", asked or "")
        start = int(match[1]) if match else 0
        end = int(match[2]) if match and match[2] else len(data) - 1
        chunk = data[start : end + 1]
        with (self.root / LOG).open("a") as log:
            log.write(f"{asked}\n")
        self.send_response(206 if match else 200)
        if match:
            self.send_header("Content-Range", f"bytes {start}-{start + len(chunk) - 1}/{len(data)}")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(len(chunk)))
        self.end_headers()
        if body:
            self.wfile.write(chunk)

    def do_GET(self) -> None:
        self._serve(body=True)

    def do_HEAD(self) -> None:
        self._serve(body=False)

    def log_message(self, format: str, *args: object) -> None:
        pass


class RangeServer:
    def __init__(self, root: pathlib.Path) -> None:
        self.root = root
        root.mkdir(parents=True, exist_ok=True)
        self.process = subprocess.Popen(
            [sys.executable, __file__, str(root)], stdout=subprocess.PIPE, text=True
        )
        assert self.process.stdout is not None
        self.port = int(self.process.stdout.readline())

    def serve(self, name: str, data: bytes) -> str:
        """Publie (ou remplace) `name` et renvoie son URL."""
        (self.root / name).write_bytes(data)
        return f"http://127.0.0.1:{self.port}/{name}"

    def ranges(self) -> list[str]:
        log = self.root / LOG
        lines = log.read_text().splitlines() if log.exists() else []
        return [line for line in lines if line != "None"]

    def close(self) -> None:
        self.process.terminate()
        self.process.wait(timeout=10)
        if self.process.stdout is not None:
            self.process.stdout.close()


if __name__ == "__main__":
    _Handler.root = pathlib.Path(sys.argv[1])
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    print(server.server_address[1], flush=True)
    server.serve_forever()
