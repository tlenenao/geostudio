# SPDX-License-Identifier: Apache-2.0
"""Signature v2 horodatée des webhooks sortants (V11) ; la v1 reste inchangée."""

import hashlib
import hmac

from app.webhook_signing import sign_v1, signature_headers


def test_v1_is_unchanged_and_v2_signs_timestamp_dot_body():
    body = b'{"a":1}'
    h = signature_headers(body, "k", now=1_700_000_000)
    assert (
        h["X-GeoStudio-Signature"] == "sha256=" + hmac.new(b"k", body, hashlib.sha256).hexdigest()
    )
    assert h["X-GeoStudio-Signature"] == sign_v1(body, "k")
    assert h["X-GeoStudio-Timestamp"] == "1700000000"
    expected = hmac.new(b"k", b'1700000000.{"a":1}', hashlib.sha256).hexdigest()
    assert h["X-GeoStudio-Signature-V2"] == f"v2={expected}"


def test_v2_changes_with_timestamp_so_a_replayed_body_needs_a_fresh_signature():
    a = signature_headers(b"x", "k", now=1)["X-GeoStudio-Signature-V2"]
    b = signature_headers(b"x", "k", now=2)["X-GeoStudio-Signature-V2"]
    assert a != b
