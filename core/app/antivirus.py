# SPDX-License-Identifier: Apache-2.0
"""REV-451 (ASVS V5.4.3) : analyse antivirus optionnelle des fichiers téléversés.

Client du protocole INSTREAM de clamd (ClamAV, GPL-2.0, service séparé du profil compose
`antivirus`, ADR 0045) : socket de la bibliothèque standard, aucune dépendance Python.
`CORE_CLAMAV_ADDRESS` vide (défaut) = aucune analyse. Dès qu'elle est posée, l'analyse est
fermée par défaut : clamd injoignable, en erreur ou réponse illisible = refus, jamais un
fichier accepté sans analyse."""

import socket
import struct
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Any

from app import observability
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.settings import get_settings

CHUNK_BYTES = 1024 * 1024  # bloc INSTREAM, bien sous StreamMaxLength de clamd
# ponytail: délai fixe par opération de socket (l'analyse d'un gros fichier se fait entre le
# dernier bloc et la réponse) ; à rendre réglable si une instance le mesure trop court.
_TIMEOUT_S = 300.0


class InfectedFile(Exception):
    def __init__(self, signature: str) -> None:
        super().__init__(f"fichier refusé par l'antivirus ({signature})")
        self.signature = signature


class AntivirusUnavailable(Exception):
    """clamd configuré mais injoignable, en erreur ou réponse illisible (détail en cause)."""

    def __init__(self) -> None:
        super().__init__("analyse antivirus indisponible, réessayer plus tard")


class ScanTooLarge(AntivirusUnavailable):
    """REV-599 : le flux dépasse `StreamMaxLength` de clamd. Refus déterministe (réessayer ne
    sert à rien) ; sous-classe d'AntivirusUnavailable : les appelants qui attrapent celle-ci
    (workers raster, terrain, import) continuent de refuser sans changement."""

    def __init__(self) -> None:
        super().__init__()
        self.args = ("fichier trop volumineux pour l'analyse antivirus (StreamMaxLength de clamd)",)


def _address() -> tuple[str, int] | None:
    raw = get_settings().core_clamav_address.strip()
    if not raw:
        return None
    host, _, port = raw.rpartition(":")
    if not host or not port.isdigit():
        raise AntivirusUnavailable() from ValueError(f"CORE_CLAMAV_ADDRESS invalide : {raw!r}")
    return host, int(port)


def scan_chunks(chunks: Iterable[bytes]) -> None:
    """Analyse un flux ; lève InfectedFile ou AntivirusUnavailable. Sans adresse : rien."""
    address = _address()
    if address is None:
        return
    reply = b""
    try:
        with socket.create_connection(address, timeout=_TIMEOUT_S) as sock:
            sock.sendall(b"zINSTREAM\0")
            for chunk in chunks:
                for i in range(0, len(chunk), CHUNK_BYTES):
                    part = chunk[i : i + CHUNK_BYTES]
                    sock.sendall(struct.pack("!I", len(part)) + part)
            sock.sendall(struct.pack("!I", 0))
            while not reply.endswith(b"\0") and (data := sock.recv(4096)):
                reply += data
    except OSError as exc:
        raise AntivirusUnavailable() from exc
    text = reply.rstrip(b"\0").decode("utf-8", "replace")
    if text.startswith("stream: ") and text.endswith(" FOUND"):
        signature = text.removeprefix("stream: ").removesuffix(" FOUND")
        observability.security_event("upload.infected", signature=signature)
        raise InfectedFile(signature)
    if "size limit exceeded" in text:
        raise ScanTooLarge() from RuntimeError(f"réponse clamd : {text[:200]!r}")
    if text != "stream: OK":
        raise AntivirusUnavailable() from RuntimeError(f"réponse clamd : {text[:200]!r}")


def scan_bytes(data: bytes) -> None:
    scan_chunks((data,))


def file_chunks(path: Path) -> Iterator[bytes]:
    with path.open("rb") as f:
        while chunk := f.read(CHUNK_BYTES):
            yield chunk


def scan_file(path: Path) -> None:
    scan_chunks(file_chunks(path))


def s3_object_chunks(s3: Any, *, bucket: str, key: str) -> Iterator[bytes]:
    """Flux paresseux d'un objet S3 : rien n'est lu si l'analyse est éteinte."""
    body = s3.get_object(Bucket=bucket, Key=key)["Body"]
    while chunk := body.read(CHUNK_BYTES):
        yield chunk


def scan_or_reject(chunks: Iterable[bytes], *, discard: Callable[[], None] | None = None) -> None:
    """Variante des routes : 422 `file_infected` (après `discard`, la quarantaine du fichier
    est sa suppression), 413 `file_too_large` (au-delà de StreamMaxLength) ou 503
    `antivirus_unavailable` (objet gardé : nouvel essai possible)."""
    try:
        scan_chunks(chunks)
    except InfectedFile as exc:
        if discard is not None:
            discard()
        raise ApiError(422, ErrorCode.FILE_INFECTED, str(exc)) from exc
    except ScanTooLarge as exc:  # REV-599 : pas « réessayer plus tard », le refus est définitif
        raise ApiError(413, ErrorCode.FILE_TOO_LARGE, str(exc)) from exc
    except AntivirusUnavailable as exc:
        raise ApiError(503, ErrorCode.ANTIVIRUS_UNAVAILABLE, str(exc)) from exc
