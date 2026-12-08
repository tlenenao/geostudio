# SPDX-License-Identifier: Apache-2.0
"""SEC-07 : client JWKS borné, partagé par les trois surfaces qui valident un JWT Keycloak
(REST, /mcp, copilote). Module feuille (contrat « forbidden » de pyproject.toml) : importable
par app.auth, app.copilot et app.mcp sans croiser leurs couches.

- `kid` inconnu (jeton forgé) : au plus un rechargement par JWKS_REFRESH_COOLDOWN_S
  (cooldown natif de PyJWT >= 2.15) ;
- IdP injoignable : au plus un essai réseau par JWKS_FAILURE_BACKOFF_S (le cooldown natif
  ne démarre qu'après un succès) ;
- délai réseau court : un Keycloak lent ne gèle pas les threads du cœur."""

import time
from typing import Any

import jwt

JWKS_LIFESPAN_S = 600
JWKS_REFRESH_COOLDOWN_S = 60
JWKS_TIMEOUT_S = 5
JWKS_FAILURE_BACKOFF_S = 10


class BoundedJWKClient(jwt.PyJWKClient):
    def __init__(self, uri: str) -> None:
        super().__init__(
            uri,
            lifespan=JWKS_LIFESPAN_S,
            cooldown_duration=JWKS_REFRESH_COOLDOWN_S,
            timeout=JWKS_TIMEOUT_S,
        )
        self._last_failure: float | None = None

    def fetch_data(self) -> Any:
        if (
            self._last_failure is not None
            and time.monotonic() - self._last_failure < JWKS_FAILURE_BACKOFF_S
        ):
            raise jwt.PyJWKClientConnectionError("JWKS indisponible : nouvel essai différé")
        try:
            data = super().fetch_data()
        except jwt.PyJWKClientConnectionError:
            self._last_failure = time.monotonic()
            raise
        self._last_failure = None
        return data


def make_jwks_client(jwks_url: str) -> jwt.PyJWKClient:
    return BoundedJWKClient(jwks_url)
