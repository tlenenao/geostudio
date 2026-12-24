#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""REV-457 : jetons forgés contre la validation OIDC réelle du cœur (stack Keycloak).

Chaque cas présente au cœur un jeton qui doit être refusé (401) ; le jeton valide doit
passer (200). Les cas audience, émetteur et expiration sont signés par la vraie clé du
realm (clients `geostudio-dast*` créés par scripts/audit/seed-personas.sh) : ils
attaquent la vérification de la revendication, pas seulement la signature.

Stdlib seule. Variables : CORE_URL, KC_URL, KC_ALT_URL (même Keycloak, autre hôte, donc
autre `iss` quand le hostname n'est pas figé), DAST_USER, DAST_PASSWORD, DAST_OTP_SECRET.
Sortie 0 si tous les cas tiennent ; imprime le jeton valide sur fd 3 si --emit-token.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import struct
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

CORE = os.environ.get("CORE_URL", "http://localhost:8200")
KC = os.environ.get("KC_URL", "http://localhost:8180")
KC_ALT = os.environ.get("KC_ALT_URL", "http://127.0.0.1:8180")
USER = os.environ.get("DAST_USER", "audit-admin")
# Fixtures d'audit de scripts/audit/seed-personas.sh (concordance : core/tests/test_dast_oidc.py).
PASSWORD = os.environ.get("DAST_PASSWORD", "Demo1234!Audit-15")
# S05 : audit-admin a un OTP enrôlé, le cœur refuse un administrateur sans `amr` otp.
OTP_SECRET = os.environ.get("DAST_OTP_SECRET", "geostudio-audit-admin-otp")
AUDIENCE = "geostudio-core"


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def unb64(part: str) -> dict:
    return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))


def totp(secret: str) -> str:
    """RFC 6238 (SHA-1, 6 chiffres, 30 s), clé = octets du secret comme dans Keycloak."""
    step = struct.pack(">Q", int(time.time() // 30))
    mac = hmac.new(secret.encode(), step, hashlib.sha1).digest()
    off = mac[-1] & 15
    return f"{(struct.unpack('>I', mac[off : off + 4])[0] & 0x7FFFFFFF) % 1_000_000:06d}"


def token(client_id: str, kc: str = KC) -> str:
    form = {"grant_type": "password", "client_id": client_id, "username": USER}
    form |= {"password": PASSWORD, "totp": totp(OTP_SECRET)}
    body = urllib.parse.urlencode(form).encode()
    url = f"{kc}/realms/geostudio/protocol/openid-connect/token"
    with urllib.request.urlopen(url, body, timeout=30) as r:
        return json.load(r)["access_token"]


def status(tok: str) -> int:
    req = urllib.request.Request(f"{CORE}/v1/me", headers={"Authorization": f"Bearer {tok}"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def reforge(tok: str, header: dict | None = None, claims: dict | None = None, sig=None) -> str:
    """Réécrit en-tête et/ou charge d'un jeton ; sig : None garde la signature d'origine,
    une fonction reçoit l'entrée signée et rend la nouvelle signature."""
    h, p, s = tok.split(".")
    new_h = b64(json.dumps({**unb64(h), **(header or {})}).encode()) if header else h
    new_p = b64(json.dumps({**unb64(p), **(claims or {})}).encode()) if claims else p
    signing_input = f"{new_h}.{new_p}"
    return f"{signing_input}.{s if sig is None else sig(signing_input)}"


def main() -> int:
    valid = token("geostudio-dast")
    claims = unb64(valid.split(".")[1])
    noaud = token("geostudio-dast-noaud")
    other_iss = token("geostudio-dast", KC_ALT)
    short = token("geostudio-dast-short")

    # Préconditions : un cas qui ne forge pas ce qu'il prétend est une erreur, pas un succès.
    aud = unb64(noaud.split(".")[1]).get("aud")
    assert AUDIENCE not in (aud if isinstance(aud, list) else [aud]), f"noaud porte {aud}"
    alt_iss = unb64(other_iss.split(".")[1])["iss"]
    assert alt_iss != claims["iss"], f"KC_ALT_URL rend le même iss ({alt_iss})"
    short_claims = unb64(short.split(".")[1])
    assert short_claims["exp"] - short_claims["iat"] <= 10, "client court : durée de vie > 10 s"
    time.sleep(max(0, short_claims["exp"] - time.time()) + 2)

    hs256 = lambda si: b64(hmac.new(b"dast", si.encode(), hashlib.sha256).digest())  # noqa: E731
    cases = [
        ("jeton valide", valid, 200),
        ("audience absente (signé par le realm)", noaud, 401),
        (f"émetteur {alt_iss} (signé par le realm)", other_iss, 401),
        ("expiré (signé par le realm)", short, 401),
        ("alg none, sans signature", reforge(valid, {"alg": "none"}, sig=lambda si: ""), 401),
        ("alg HS256 (confusion de clé)", reforge(valid, {"alg": "HS256"}, sig=hs256), 401),
        ("charge altérée (sub), signature d'origine", reforge(valid, claims={"sub": "x"}), 401),
        ("audience réécrite, signature d'origine", reforge(valid, claims={"aud": "x"}), 401),
        ("exp repoussé sur un jeton expiré", reforge(short, claims={"exp": 4102444800}), 401),
    ]
    failed = 0
    for name, tok, want in cases:
        got = status(tok)
        ok = got == want
        failed += not ok
        print(f"{'ok ' if ok else 'KO '} {name} : {got} (attendu {want})")
    if "--emit-token" in sys.argv and not failed:
        os.write(3, valid.encode())
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
