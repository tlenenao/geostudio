# SPDX-License-Identifier: Apache-2.0
"""REV-424 : identifiant de clé (`kid`) sur les jetons HS256 maison et
préfixe de version authentifié sur les chiffrés du coffre."""

import base64
import os

import jwt
import pytest
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.admin_tools.tokens import mint_launch_token, mint_session_token
from app.auth.export_tokens import mint_export_token
from app.hmac_jwt import decode_hs256, encode_hs256, hmac_key_id
from app.secrets import crypto
from app.sharing.share_links import mint_share_link_token

_SECRET_A = "test-kid-secret-a-padding-0123456789"
_SECRET_B = "test-kid-secret-b-padding-0123456789"
_VAULT_KEY = bytes(range(32))


def test_key_id_is_stable_distinct_and_does_not_leak_the_secret():
    assert hmac_key_id(_SECRET_A) == hmac_key_id(_SECRET_A)
    assert hmac_key_id(_SECRET_A) != hmac_key_id(_SECRET_B)
    assert len(hmac_key_id(_SECRET_A)) == 16
    assert hmac_key_id(_SECRET_A) not in _SECRET_A


def test_encode_sets_kid_header_and_decode_round_trips():
    token = encode_hs256({"a": 1}, _SECRET_A)
    assert jwt.get_unverified_header(token)["kid"] == hmac_key_id(_SECRET_A)
    assert decode_hs256(token, _SECRET_A)["a"] == 1


def test_decode_rejects_a_token_whose_kid_names_another_key():
    # Même signature valide, mais kid d'une autre clé : refus explicite.
    forged = jwt.encode(
        {"a": 1}, _SECRET_A, algorithm="HS256", headers={"kid": hmac_key_id(_SECRET_B)}
    )
    with pytest.raises(jwt.InvalidKeyError):
        decode_hs256(forged, _SECRET_A)


def test_decode_accepts_legacy_token_without_kid():
    # Jetons émis avant REV-424 (liens de partage jusqu'à 30 jours).
    legacy = jwt.encode({"a": 1}, _SECRET_A, algorithm="HS256")
    assert decode_hs256(legacy, _SECRET_A)["a"] == 1


@pytest.mark.parametrize(
    ("env", "mint"),
    [
        (
            "CORE_EXPORT_TOKEN_SECRET",
            lambda: mint_export_token(tenant_id="t", user_id="u", job_id="j", item_id="i"),
        ),
        (
            "CORE_SHARE_LINK_TOKEN_SECRET",
            lambda: mint_share_link_token(
                share_link_id="s", tenant_id="t", item_id="i", ttl_seconds=60
            ),
        ),
        ("CORE_ADMIN_TOOLS_TOKEN_SECRET", lambda: mint_launch_token(sub="u", tool="titiler")),
        ("CORE_ADMIN_TOOLS_TOKEN_SECRET", lambda: mint_session_token(sub="u")),
    ],
)
def test_every_home_made_token_carries_the_kid_of_its_secret(monkeypatch, env, mint):
    monkeypatch.setenv(env, _SECRET_A)
    assert jwt.get_unverified_header(mint())["kid"] == hmac_key_id(_SECRET_A)


def test_vault_ciphertext_carries_version_and_key_id_prefix():
    ciphertext, nonce = crypto.encrypt({"token": "x"}, key=_VAULT_KEY)
    assert ciphertext.startswith(crypto.VAULT_FORMAT_V1)
    assert ciphertext[len(crypto.VAULT_FORMAT_V1) :].startswith(crypto.vault_key_id(_VAULT_KEY))
    assert crypto.decrypt(ciphertext, nonce, key=_VAULT_KEY) == {"token": "x"}


def test_vault_prefix_is_authenticated():
    ciphertext, nonce = crypto.encrypt({"token": "x"}, key=_VAULT_KEY)
    header_len = len(crypto.VAULT_FORMAT_V1) + len(crypto.vault_key_id(_VAULT_KEY))
    # kid altéré : le préfixe est la donnée associée de GCM, donc refus.
    tampered = ciphertext[: header_len - 1] + b"\x00" + ciphertext[header_len:]
    with pytest.raises(InvalidTag):
        crypto.decrypt(tampered, nonce, key=_VAULT_KEY)


def test_vault_still_decrypts_legacy_unprefixed_ciphertext():
    nonce = os.urandom(12)
    legacy = AESGCM(_VAULT_KEY).encrypt(nonce, b'{"token": "old"}', None)
    assert crypto.decrypt(legacy, nonce, key=_VAULT_KEY) == {"token": "old"}


def test_vault_key_id_differs_per_key():
    other = base64.b64decode(base64.b64encode(bytes(range(1, 33))))
    assert crypto.vault_key_id(_VAULT_KEY) != crypto.vault_key_id(other)
