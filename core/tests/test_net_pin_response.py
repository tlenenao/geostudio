# SPDX-License-Identifier: Apache-2.0
"""#392 : la réponse d'un hôte distant est bornée à la racine de toute session gardée."""

import socket
import threading
import time

import pytest
import requests
from requests.adapters import HTTPAdapter

from app.net_pin import pinned_adapter


def _serve(chunks, pause):
    """Serveur d'une seule connexion : envoie `chunks` un à un, puis garde la socket ouverte."""
    server = socket.create_server(("127.0.0.1", 0))
    done = threading.Event()

    def run():
        client, _ = server.accept()
        client.recv(65536)
        try:
            for chunk in chunks:
                client.sendall(chunk)
                if done.wait(pause):
                    break
            done.wait(10)
        except OSError:
            pass
        client.close()
        server.close()

    threading.Thread(target=run, daemon=True).start()
    return f"http://127.0.0.1:{server.getsockname()[1]}/", done


def _session():
    session = requests.Session()
    session.mount("http://", pinned_adapter(HTTPAdapter, lambda host: None)())
    return session


def test_redirect_body_is_never_read():
    head = (
        b"HTTP/1.1 302 Found\r\nLocation: http://example.invalid/\r\n"
        b"Content-Length: 10000000\r\n\r\n"
    )
    url, done = _serve([head], 0)
    try:
        response = _session().get(url, stream=True, allow_redirects=False, timeout=1)
        assert response.status_code == 302 and response.content == b""
    finally:
        done.set()


def test_headers_dripped_byte_by_byte_hit_a_total_deadline():
    url, done = _serve([b"HTTP/1.1 200 OK\r\nX-Slow: "] + [b"a"] * 60, 0.2)
    started = time.monotonic()
    try:
        with pytest.raises(requests.RequestException):
            _session().get(url, stream=True, timeout=0.5)
        assert time.monotonic() - started < 6  # sans échéance totale : 12 s et plus
    finally:
        done.set()
