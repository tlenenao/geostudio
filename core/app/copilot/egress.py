# SPDX-License-Identifier: Apache-2.0
"""Garde d'egress SSRF sur l'appel LLM sortant du copilote (GAP-02, SP-45).

`app.copilot` est légalement au-dessus d'`app.harvest` dans le contrat de
couches (`uv run lint-imports` autoriserait un import direct de
`app.harvest.egress.assert_egress_allowed`), mais ce module garde sa propre
allowlist (le contrôle lui-même est commun, `app.egress_guard`, AUD-124) :
`app.harvest.egress` lit son allowlist depuis `CORE_HARVEST_EGRESS_ALLOWLIST`,
câblée en pratique sur les sources de moissonnage créées par n'importe quel utilisateur privilégié.
Réutiliser cette même fonction coifferait silencieusement l'allowlist du
copilote (réglage opérateur, un seul hébergeur LLM) sur celle du moissonnage
(surface multi-utilisateurs) — un opérateur qui autoriserait un hôte de
moissonnage autoriserait de facto le LLM à y poster, et réciproquement. Même
patron que `app.alerts.egress`/`app.pipelines.egress` : chacun sa propre
variable d'environnement, pour la même raison qu'eux.

Différence technique avec les 3 gardes synchrones existantes : le provider
LLM utilise `httpx.AsyncClient` par contrat (`LLMProvider.chat` est async — un
appel bloquant gèlerait la boucle d'événements du process, qui tourne sans
`--workers`). La garde enveloppe donc un `httpx.AsyncBaseTransport`, pas un
`httpx.BaseTransport`. La fonction de validation elle-même
(`assert_egress_allowed`, résolution DNS incluse) reste synchrone comme dans
les trois autres gardes : c'est un appel rapide (un seul `socket.getaddrinfo`),
même compromis qu'ailleurs.

DNS-rebinding TOCTOU fermé par REV-273d (comme `app.harvest.egress`) : le
transport connecte sur l'IP validée (`app.net_pin.send_pinned_async`)."""

import logging
from urllib.parse import urlparse

import httpx

from app.egress_guard import check_url
from app.net_pin import ValidatedIp, send_pinned_async
from app.settings import get_settings

logger = logging.getLogger(__name__)

_DEFAULT_TIMEOUT_SECONDS = 10.0
_ALLOWLIST_ENV = "CORE_LLM_EGRESS_ALLOWLIST"


class EgressBlockedError(Exception):
    """Cible réseau interdite (plage interne ou hors allowlist)."""


def _private_llm_endpoints() -> frozenset[tuple[str, int]]:
    """D7b : le couple (hôte, port effectif) de CORE_LLM_API_URL, si l'opérateur a opté pour un
    point d'accès privé (vLLM auto-hébergé). Aucun autre hôte ni port n'en bénéficie."""
    settings = get_settings()
    if not settings.core_llm_allow_private_endpoint:
        return frozenset()
    parsed = urlparse(settings.core_llm_api_url or "")
    if not parsed.hostname:
        return frozenset()
    return frozenset({(parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80))})


def assert_egress_allowed(url: str, *, instance: bool = False) -> ValidatedIp:
    """`instance=True` : fournisseur d'instance seul (CORE_LLM_API_URL, posée par l'opérateur) ;
    un fournisseur par tenant (URL saisie par un admin de tenant) n'a jamais l'exception privée."""
    # AUD-124 : logique commune dans app.egress_guard ; seule l'allowlist est propre au domaine.
    return check_url(
        url,
        allowlist_env=_ALLOWLIST_ENV,
        error=EgressBlockedError,
        allow_internal_endpoints=_private_llm_endpoints() if instance else frozenset(),
    )


class _GuardedAsyncTransport(httpx.AsyncBaseTransport):
    def __init__(self, inner: httpx.AsyncBaseTransport, *, instance: bool = False):
        self._inner = inner
        self._instance = instance

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        return await send_pinned_async(
            self._inner.handle_async_request,
            request,
            assert_egress_allowed(str(request.url), instance=self._instance),
        )


def build_guarded_async_client(
    timeout: float = _DEFAULT_TIMEOUT_SECONDS, *, instance: bool = False
) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=_GuardedAsyncTransport(httpx.AsyncHTTPTransport(), instance=instance),
        timeout=timeout,
    )
