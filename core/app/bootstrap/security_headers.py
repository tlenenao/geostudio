# SPDX-License-Identifier: Apache-2.0
"""REV-432/REV-441 : en-têtes de sécurité posés par le cœur lui-même.

En Helm, l'Ingress du cœur (`ingress.apiHost`) n'a pas de Traefik devant lui : sans cette
couche, aucune réponse de l'API ne portait nosniff, X-Frame-Options ni HSTS. Derrière Traefik
(compose), le middleware `security-headers` les remplace à l'identique. Jamais d'écrasement :
une route qui pose déjà l'en-tête garde le sien.

`Cache-Control: no-store` par défaut (ASVS V14.3.2) sur toute réponse à une requête porteuse
d'un jeton (Authorization, lien de partage, cookie) qui ne déclare pas sa propre politique de
cache : les routes d'octets (`private, max-age=…`) et les ETag (`private, no-cache`) restent
maîtresses de la leur."""

from starlette.types import ASGIApp, Message, Receive, Scope, Send

_BASELINE = (
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"strict-origin-when-cross-origin"),
)
_HSTS = (b"strict-transport-security", b"max-age=31536000; includeSubDomains")
_CREDENTIAL_HEADERS = {b"authorization", b"x-share-link-token", b"cookie"}


class SecurityHeadersMiddleware:
    """ASGI pur : ne touche qu'au `http.response.start` (flux SSE intacts)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        extra = list(_BASELINE)
        # scope["scheme"] vu après ProxyHeadersMiddleware (plus externe) : X-Forwarded-Proto
        # d'un proxy de confiance. HSTS en clair serait ignoré par le navigateur.
        if scope.get("scheme") == "https":
            extra.append(_HSTS)
        if any(name in _CREDENTIAL_HEADERS for name, _ in scope.get("headers") or []):
            extra.append((b"cache-control", b"no-store"))

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                present = {name.lower() for name, _ in headers}
                headers += [(k, v) for k, v in extra if k not in present]
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_headers)
