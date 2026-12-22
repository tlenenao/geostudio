# SPDX-License-Identifier: Apache-2.0
"""Scriptable local OpenAI-compatible provider for tests (127.0.0.1, ephemeral port)."""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


@dataclass
class Response:
    """body: dict/list/None are sent as JSON; bytes/str are sent raw."""
    status: int
    body: object = None
    headers: dict = field(default_factory=dict)
    delay: float = 0.0


@dataclass
class Received:
    method: str
    path: str
    headers: object  # http.client.HTTPMessage: case-insensitive lookup
    body: object     # parsed JSON when possible, raw bytes otherwise


def _encode(body: object) -> bytes:
    if isinstance(body, bytes):
        return body
    if isinstance(body, str):
        return body.encode("utf-8")
    return json.dumps(body).encode("utf-8")


class FakeProvider:
    def __init__(self, script: list):
        self.script = list(script)
        self.requests: list[Received] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):  # keep test output pristine
                pass

            def _serve(self):
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                try:
                    body = json.loads(raw) if raw else None
                except ValueError:
                    body = raw
                outer.requests.append(Received(self.command, self.path, self.headers, body))
                r = outer.script.pop(0) if outer.script else Response(500, {"error": "script exhausted"})
                if r.delay:
                    time.sleep(r.delay)
                data = _encode(r.body)
                try:
                    self.send_response(r.status)
                    headers = {"Content-Type": "application/json", **r.headers}
                    for k, v in headers.items():
                        self.send_header(k, v)
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                except OSError:  # client gave up (timeout tests)
                    pass

            do_GET = do_POST = _serve

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        self.base_url = f"http://127.0.0.1:{self._server.server_address[1]}"
        self._thread = threading.Thread(target=self._server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=5)
