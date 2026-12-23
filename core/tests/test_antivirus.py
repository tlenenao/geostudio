# SPDX-License-Identifier: Apache-2.0
"""REV-451 (S13) : client clamd INSTREAM, éteint tant que CORE_CLAMAV_ADDRESS est vide."""

import socket
import struct
import threading

import pytest

from app import antivirus


class _FakeClamd:
    """Serveur clamd minimal : enregistre ce qu'il reçoit, répond `reply`."""

    def __init__(self, reply: bytes):
        self.reply = reply
        self.received = b""
        self.sock = socket.create_server(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _read_exact(self, conn, n):
        buf = b""
        while len(buf) < n:
            chunk = conn.recv(n - len(buf))
            if not chunk:
                raise ConnectionError
            buf += chunk
        return buf

    def _serve(self):
        conn, _ = self.sock.accept()
        with conn:
            self.received = self._read_exact(conn, len(b"zINSTREAM\0"))
            while True:
                size = struct.unpack(">I", self._read_exact(conn, 4))[0]
                self.received += struct.pack(">I", size)
                if size == 0:
                    break
                self.received += self._read_exact(conn, size)
            conn.sendall(self.reply)
        self.sock.close()


def _use(monkeypatch, server):
    monkeypatch.setenv("CORE_CLAMAV_ADDRESS", f"127.0.0.1:{server.port}")


def test_disabled_by_default_never_connects(monkeypatch):
    monkeypatch.delenv("CORE_CLAMAV_ADDRESS", raising=False)
    assert antivirus.enabled() is False
    assert antivirus.scan([b"anything"]) is None


def test_clean_stream_is_framed_per_instream_protocol(monkeypatch):
    server = _FakeClamd(b"stream: OK\0")
    _use(monkeypatch, server)
    assert antivirus.scan([b"abc", b"", b"de"]) is None
    server.thread.join(2)
    assert server.received == (
        b"zINSTREAM\0"
        + struct.pack(">I", 3)
        + b"abc"
        + struct.pack(">I", 2)
        + b"de"
        + struct.pack(">I", 0)
    )


def test_infected_stream_returns_the_signature(monkeypatch):
    server = _FakeClamd(b"stream: Eicar-Test-Signature FOUND\0")
    _use(monkeypatch, server)
    assert antivirus.scan([b"X5O!P%@AP"]) == "Eicar-Test-Signature"


def test_scanner_error_is_unavailable_never_clean(monkeypatch):
    server = _FakeClamd(b"INSTREAM size limit exceeded. ERROR\0")
    _use(monkeypatch, server)
    with pytest.raises(antivirus.ScannerUnavailable):
        antivirus.scan([b"x"])


def test_unreachable_scanner_fails_closed(monkeypatch):
    s = socket.create_server(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    monkeypatch.setenv("CORE_CLAMAV_ADDRESS", f"127.0.0.1:{port}")
    with pytest.raises(antivirus.ScannerUnavailable):
        antivirus.scan([b"x"])
