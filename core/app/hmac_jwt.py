# SPDX-License-Identifier: Apache-2.0
"""Jetons HS256 maison (export, lien de partage, outils d'administration)
avec identifiant de clé (`kid`, REV-424, ASVS V11.2.2).

Le `kid` est une empreinte dérivée du secret (SHA-256 séparé par domaine,
tronqué à 64 bits) : il nomme la clé sans la révéler, si bien qu'après une
rotation un jeton signé par l'ancienne clé est refusé comme « clé inconnue »
plutôt que comme signature invalide, et les journaux disent quelle clé a
signé. Un jeton sans `kid` (émis avant REV-424) reste accepté : sa signature
est vérifiée exactement comme avant. Inventaire : docs/securite/
inventaire-cryptographique.md."""

import hashlib
from typing import Any

import jwt

_ALGORITHM = "HS256"


def hmac_key_id(secret: str) -> str:
    return hashlib.sha256(b"geostudio-hmac-kid-v1:" + secret.encode()).hexdigest()[:16]


def encode_hs256(claims: dict[str, Any], secret: str) -> str:
    return jwt.encode(claims, secret, algorithm=_ALGORITHM, headers={"kid": hmac_key_id(secret)})


def decode_hs256(token: str, secret: str, **options: Any) -> dict[str, Any]:
    """Comme `jwt.decode(token, secret, algorithms=["HS256"], **options)` ;
    lève `jwt.InvalidKeyError` (sous-classe de `PyJWTError`) si le `kid`
    présent ne nomme pas `secret`."""
    kid = jwt.get_unverified_header(token).get("kid")
    if kid is not None and kid != hmac_key_id(secret):
        raise jwt.InvalidKeyError("unknown key id")
    claims: dict[str, Any] = jwt.decode(token, secret, algorithms=[_ALGORITHM], **options)
    return claims
