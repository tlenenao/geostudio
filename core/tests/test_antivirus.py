# SPDX-License-Identifier: Apache-2.0
"""REV-451 : client clamd (INSTREAM) — éteint par défaut, fermé dès qu'il est configuré."""

import io
import socket

import pytest

from app import antivirus
from app.errors import ApiError
from tests.conftest import EICAR


def test_without_address_nothing_is_scanned(monkeypatch):
    monkeypatch.delenv("CORE_CLAMAV_ADDRESS", raising=False)

    def _boom(*_a, **_k):
        raise AssertionError("aucune connexion attendue")

    monkeypatch.setattr(socket, "create_connection", _boom)
    antivirus.scan_bytes(EICAR)  # pas d'antivirus configuré : rien n'est refusé


def test_a_clean_stream_passes_and_is_sent_whole(fake_clamd):
    data = b"a" * (antivirus.CHUNK_BYTES * 2 + 7)  # plusieurs blocs INSTREAM
    antivirus.scan_bytes(data)
    assert fake_clamd.streams == [data]


def test_an_infected_stream_raises_with_its_signature(fake_clamd):
    with pytest.raises(antivirus.InfectedFile) as exc:
        antivirus.scan_bytes(b"prefix " + EICAR)
    assert exc.value.signature == "Eicar-Test-Signature"


def test_a_file_is_streamed_from_disk(fake_clamd, tmp_path):
    path = tmp_path / "f.bin"
    path.write_bytes(EICAR)
    with pytest.raises(antivirus.InfectedFile):
        antivirus.scan_file(path)


def test_an_s3_body_is_read_lazily(fake_clamd):
    reads = []

    class _S3:
        def get_object(self, *, Bucket, Key):  # noqa: N803 - signature boto3
            reads.append(Key)
            return {"Body": io.BytesIO(EICAR)}

    chunks = antivirus.s3_object_chunks(_S3(), bucket="b", key="k")
    assert reads == []  # rien n'est lu tant que l'analyse ne consomme pas le flux
    with pytest.raises(antivirus.InfectedFile):
        antivirus.scan_chunks(chunks)
    assert reads == ["k"]


def test_an_unreachable_clamd_fails_closed(monkeypatch):
    with socket.create_server(("127.0.0.1", 0)) as s:
        port = s.getsockname()[1]  # port libéré à la sortie : connexion refusée
    monkeypatch.setenv("CORE_CLAMAV_ADDRESS", f"127.0.0.1:{port}")
    with pytest.raises(antivirus.AntivirusUnavailable):
        antivirus.scan_bytes(b"clean")


@pytest.mark.parametrize("address", ["clamav", "clamav:port"])
def test_a_malformed_address_fails_closed(monkeypatch, address):
    monkeypatch.setenv("CORE_CLAMAV_ADDRESS", address)
    with pytest.raises(antivirus.AntivirusUnavailable):
        antivirus.scan_bytes(b"clean")


def test_a_clamd_error_reply_fails_closed(fake_clamd):
    fake_clamd.reply = b"stream: ERROR\0"
    with pytest.raises(antivirus.AntivirusUnavailable):
        antivirus.scan_bytes(b"clean")


def test_a_stream_over_stream_max_length_is_a_dedicated_refusal(fake_clamd):
    """REV-599 : refus déterministe (413), pas un « indisponible, réessayer » (503)."""
    fake_clamd.reply = b"INSTREAM size limit exceeded. ERROR\0"
    with pytest.raises(antivirus.ScanTooLarge):
        antivirus.scan_bytes(b"clean")
    with pytest.raises(ApiError) as exc:
        antivirus.scan_or_reject([b"clean"])
    assert (exc.value.status_code, exc.value.code) == (413, "file_too_large")


def test_reject_maps_to_api_errors_and_discards_only_infected(fake_clamd):
    discarded = []
    with pytest.raises(ApiError) as exc:
        antivirus.scan_or_reject([EICAR], discard=lambda: discarded.append(1))
    assert (exc.value.status_code, exc.value.code) == (422, "file_infected")
    assert discarded == [1]

    fake_clamd.reply = b"stream: ERROR\0"
    with pytest.raises(ApiError) as exc:
        antivirus.scan_or_reject([b"clean"], discard=lambda: discarded.append(2))
    assert (exc.value.status_code, exc.value.code) == (503, "antivirus_unavailable")
    assert discarded == [1]  # indisponible : l'objet reste, un nouvel essai est possible
