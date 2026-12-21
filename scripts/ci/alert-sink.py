#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Puits de webhooks pour la CI : chaque POST est ajouté, en une ligne JSON, au fichier donné.
Usage : alert-sink.py <fichier.jsonl> <port>"""

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

OUT, PORT = sys.argv[1], int(sys.argv[2])


class Sink(BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802 (API de http.server)
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        try:
            line = json.dumps(json.loads(body or b"null"))
        except ValueError:
            line = json.dumps({"raw": body.decode(errors="replace")})
        with open(OUT, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args):
        pass


ThreadingHTTPServer(("0.0.0.0", PORT), Sink).serve_forever()
