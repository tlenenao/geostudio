# SPDX-License-Identifier: Apache-2.0
"""Signatures des webhooks sortants (outbox, alertes, rapports).

v1 (`X-GeoStudio-Signature: sha256=<hex>`) : HMAC-SHA256 du corps seul — inchangée, rejouable
indéfiniment. v2 (REV-383 / décision V11) : HMAC-SHA256 de `"<timestamp>.<corps>"`, l'horodatage
(secondes Unix) voyageant dans `X-GeoStudio-Timestamp` ; le récepteur borne la fenêtre (cf.
docs/guides/webhooks-signature.md). Les deux sont envoyées en parallèle."""

import hashlib
import hmac
import time


def sign_v1(body: bytes, key: str) -> str:
    return "sha256=" + hmac.new(key.encode(), body, hashlib.sha256).hexdigest()


def sign_v2(body: bytes, key: str, timestamp: int) -> str:
    message = f"{timestamp}.".encode() + body
    return "v2=" + hmac.new(key.encode(), message, hashlib.sha256).hexdigest()


def signature_headers(body: bytes, key: str, *, now: int | None = None) -> dict[str, str]:
    """En-têtes v1 + v2 pour `body` ; `now` injectable (tests)."""
    ts = int(time.time()) if now is None else now
    return {
        "X-GeoStudio-Signature": sign_v1(body, key),
        "X-GeoStudio-Timestamp": str(ts),
        "X-GeoStudio-Signature-V2": sign_v2(body, key, ts),
    }
