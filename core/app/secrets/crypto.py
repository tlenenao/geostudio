# SPDX-License-Identifier: Apache-2.0
"""Chiffrement applicatif AES-256-GCM des secrets connecteurs (design
SP-15e §2/§4 —
docs/archive/v0/superpowers/specs/2026-08-06-sp15e-connector-secrets-store-design.md).
La clé maître ne doit JAMAIS être loguée, incluse dans un message d'erreur,
un span OTel ou une entrée audit_log."""

import base64
import hashlib
import json
import os
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.settings import get_settings

_NONCE_SIZE_BYTES = 12
_KEY_SIZE_BYTES = 32
# REV-424 (ASVS V11.2.2) : tout chiffré porte en tête la version du format
# (v1 = AES-256-GCM, nonce 96 bits) puis l'identifiant de la clé maître ; cet
# en-tête est la donnée associée de GCM, donc authentifié. Les chiffrés
# antérieurs, sans en-tête, restent lisibles et passent au format v1 à la
# prochaine rotation (`rotation.py`) ou mise à jour du secret.
VAULT_FORMAT_V1 = b"GSv1"


def decode_key_material(raw: str, *, source: str) -> bytes:
    """Factorise la validation déjà faite par `load_master_key()` — décodage
    base64 puis longueur exacte 32 octets. `source` sert uniquement au
    message d'erreur (nom de la variable d'origine), jamais la valeur
    elle-même (design §4 : la clé ne doit jamais apparaître dans un message
    d'erreur)."""
    try:
        key = base64.b64decode(raw, validate=True)
    except Exception as exc:
        raise RuntimeError(f"{source} must be valid base64") from exc
    if len(key) != _KEY_SIZE_BYTES:
        raise RuntimeError(f"{source} must decode to {_KEY_SIZE_BYTES} bytes, got {len(key)}")
    return key


def load_master_key() -> bytes:
    """Lit CORE_SECRETS_MASTER_KEY (32 octets encodés base64). Lève
    `KeyError` si absente, `RuntimeError` si mal formée — échec rapide,
    jamais un défaut silencieux (design §4)."""
    raw = get_settings().required("core_secrets_master_key")
    return decode_key_material(raw, source="CORE_SECRETS_MASTER_KEY")


def vault_key_id(key: bytes) -> bytes:
    """Empreinte de 8 octets de la clé maître, séparée par domaine : nomme la
    clé sans rien en révéler d'exploitable."""
    return hashlib.sha256(b"geostudio-vault-kid-v1:" + key).digest()[:8]


def encrypt(payload: dict[str, Any], key: bytes | None = None) -> tuple[bytes, bytes]:
    key = key if key is not None else load_master_key()
    nonce = os.urandom(_NONCE_SIZE_BYTES)
    plaintext = json.dumps(payload).encode("utf-8")
    header = VAULT_FORMAT_V1 + vault_key_id(key)
    ciphertext = header + AESGCM(key).encrypt(nonce, plaintext, header)
    return ciphertext, nonce


def decrypt(ciphertext: bytes, nonce: bytes, key: bytes | None = None) -> dict[str, Any]:
    key = key if key is not None else load_master_key()
    header_len = len(VAULT_FORMAT_V1) + 8
    plaintext: bytes | None = None
    if ciphertext.startswith(VAULT_FORMAT_V1):
        header = ciphertext[:header_len]
        try:
            plaintext = AESGCM(key).decrypt(nonce, ciphertext[header_len:], header)
        except InvalidTag:
            # Chiffré hérité dont les 4 premiers octets aléatoires valent
            # « GSv1 » par hasard (2^-32) : on retombe sur le format sans
            # en-tête, qui lève InvalidTag à son tour si rien ne colle.
            plaintext = None
    if plaintext is None:
        plaintext = AESGCM(key).decrypt(nonce, ciphertext, None)
    doc: dict[str, Any] = json.loads(plaintext)
    return doc
