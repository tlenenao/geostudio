# SPDX-License-Identifier: Apache-2.0
"""REV-451 (S13, ADR 0046) : analyse antivirus des pièces jointes par clamd (protocole INSTREAM).

Éteint tant que `CORE_CLAMAV_ADDRESS` (hôte:port) est vide. Allumé, l'analyse est fermée par
défaut : clamd injoignable ou en erreur lève `ScannerUnavailable`, jamais « sain »."""

import logging
import socket
import struct
from collections.abc import Iterable

from app.error_codes import ErrorCode
from app.errors import ApiError
from app.settings import get_settings

logger = logging.getLogger(__name__)

_TIMEOUT_S = 60.0


class ScannerUnavailable(Exception):
    pass


def enabled() -> bool:
    return bool(get_settings().core_clamav_address)


def scan(chunks: Iterable[bytes]) -> str | None:
    """Signature si le flux est infecté ; None s'il est sain ou si l'analyse est éteinte."""
    address = get_settings().core_clamav_address
    if not address:
        return None
    host, _, port = address.rpartition(":")
    try:
        with socket.create_connection((host, int(port)), timeout=_TIMEOUT_S) as sock:
            sock.sendall(b"zINSTREAM\0")
            for chunk in chunks:
                if chunk:
                    sock.sendall(struct.pack(">I", len(chunk)) + chunk)
            sock.sendall(struct.pack(">I", 0))
            reply = b""
            while not reply.endswith(b"\0"):
                data = sock.recv(4096)
                if not data:
                    break
                reply += data
    except (OSError, ValueError) as exc:
        raise ScannerUnavailable(str(exc)) from exc
    text = reply.rstrip(b"\0").decode("utf-8", "replace").strip()
    if text.endswith(" FOUND"):
        return text.removeprefix("stream:").removesuffix(" FOUND").strip()
    if text.endswith(": OK"):
        return None
    raise ScannerUnavailable(text or "réponse vide")


def signature_or_503(chunks: Iterable[bytes]) -> str | None:
    """`scan` pour une route : clamd indisponible = 503 RFC 7807 (jamais « sain »)."""
    try:
        return scan(chunks)
    except ScannerUnavailable as exc:
        logger.warning("antivirus indisponible : %s", exc)
        raise ApiError(
            503, ErrorCode.ANTIVIRUS_UNAVAILABLE, "analyse antivirus indisponible, réessayez"
        ) from exc


def malware_error() -> ApiError:
    return ApiError(422, ErrorCode.MALWARE_DETECTED, "fichier refusé par l'analyse antivirus")
