# SPDX-License-Identifier: Apache-2.0
"""Garde d'egress SSRF pour reader.connector.rest (design SP-15f §5.1). Le
contrôle lui-même est commun (`app.egress_guard`, AUD-124) ; ce module porte
l'allowlist du domaine et les points d'application propres aux pipelines :
dlt.sources.rest_api utilise `requests`, pas `httpx` (adaptateur épinglé),
plus les DSN (le résolveur aiohttp vit dans egress_aio, CORE-07)."""

import ipaddress
import logging
from typing import Any

import requests
from sqlalchemy.engine import make_url

from app import observability
from app.egress_guard import check_url
from app.net_pin import ValidatedIp, pinned_adapter
from app.settings import get_settings

logger = logging.getLogger(__name__)

# Variable dédiée, distincte de CORE_HARVEST_EGRESS_ALLOWLIST (app.harvest) :
# chaque domaine a son périmètre de confiance (AUD-124 : seule la logique est commune).
_ALLOWLIST_ENV = "CORE_PIPELINES_EGRESS_ALLOWLIST"


def _connect_timeout_s() -> int:
    return get_settings().core_pipelines_connect_timeout_s


def _read_timeout_s() -> int:
    return get_settings().core_pipelines_query_timeout_s


class EgressBlockedError(Exception):
    """Cible réseau interdite (plage interne ou hors allowlist)."""


def assert_egress_allowed(url: str) -> ValidatedIp:
    # AUD-124 : logique commune dans app.egress_guard ; seule l'allowlist est propre au domaine.
    return check_url(url, allowlist_env=_ALLOWLIST_ENV, error=EgressBlockedError)


def _deny_dsn(reason: str) -> EgressBlockedError:
    # REV-430 : refus journalisé, comme ceux de check_url.
    observability.security_event("egress.denied", allowlist=_ALLOWLIST_ENV, reason=reason)
    return EgressBlockedError(reason)


def assert_dsn_egress_allowed(dsn: str) -> None:
    """Même garde pour l'hôte d'un DSN SQLAlchemy (P16.02) — hôte de l'URL
    et paramètres libpq `host`/`hostaddr` (peuvent être multiples)."""
    url = make_url(dsn)
    # Paramètres de pilote qui désignent un hôte hors de l'URL (mssql/oracle) :
    # non analysables de façon fiable (descripteur TNS, chaîne ODBC) → refusés.
    if {"server", "dsn", "odbc_connect", "hostname", "address"} & set(url.query):
        raise _deny_dsn("DSN : hôte porté par un paramètre de pilote, refusé")
    if not url.get_backend_name().startswith("postgresql") and {
        "host",
        "hostaddr",
        "https_proxy",
        "https_proxy_port",
        "config_dir",
    } & set(url.query):
        # pymssql/oracledb préfèrent ces paramètres à l'hôte épinglé (rebinding)
        # ou passent par un proxy non vérifié.
        raise _deny_dsn("DSN : hôte ou proxy porté par un paramètre de pilote, refusé")
    hosts = [url.host or ""]
    for key in ("host", "hostaddr"):
        val = url.query.get(key, ())
        hosts += [val] if isinstance(val, str) else list(val)
    for entry in hosts:
        for host in entry.split(","):
            if host and not host.startswith("/"):  # chemin = socket unix : pas du réseau
                assert_egress_allowed(f"http://[{host}]" if ":" in host else f"http://{host}")


def dsn_pin_connect_args(dsn: str) -> dict[str, str]:
    """REV-273d : épingle la connexion Postgres sur l'IP validée par la garde
    (paramètre libpq `hostaddr` ; `host` reste le nom → `verify-full` intact).
    `{}` quand il n'y a rien à épingler. mssql/oracle : voir `pin_dsn_host`."""
    url = make_url(dsn)
    host = url.host or ""
    if (
        not url.get_backend_name().startswith("postgresql")
        or not host
        or host.startswith("/")
        or "," in host
        or "host" in url.query
        or "hostaddr" in url.query
    ):
        return {}
    try:
        ipaddress.ip_address(host)
        return {}  # littéral : déjà validé par assert_dsn_egress_allowed
    except ValueError:
        pass
    ip = assert_egress_allowed(f"http://{host}")
    return {"hostaddr": ip} if ip else {}


def pin_dsn_host(dsn: str) -> str:
    """REV-273d : épingle l'hôte d'un DSN mssql/oracle sur l'IP validée par la
    garde (anti DNS-rebinding entre le contrôle et la connexion) en la
    substituant au nom dans l'URL. Ces pilotes n'ont pas de `hostaddr` : le
    nom est perdu pour la vérification TLS du certificat — l'opérateur qui
    l'exige indique l'hôte littéral. Oracle `protocol=tcps` n'est PAS épinglé
    (la vérification du DN du certificat porte sur l'hôte) : la garde amont
    reste appliquée, résidu TOCTOU (DNS-rebinding) assumé. ponytail: hôte unique résolu une fois
    (1re adresse validée) ; pas de repli multi-adresses pour ces pilotes."""
    url = make_url(dsn)
    host = url.host or ""
    backend = url.get_backend_name()
    if (
        not (backend.startswith("mssql") or backend.startswith("oracle"))
        or not host
        or host.startswith("/")
        or "," in host
        or str(url.query.get("protocol", "")).lower() == "tcps"
    ):
        return dsn
    try:
        ipaddress.ip_address(host)
        return dsn  # littéral : déjà validé par assert_dsn_egress_allowed
    except ValueError:
        pass
    ip = assert_egress_allowed(f"http://{host}")
    if not ip:
        return dsn  # garde neutralisée (fixtures de tests)
    # pymssql ajoute le port par `:` : un littéral IPv6 sans port explicite casse.
    port = (url.port or 1433) if backend.startswith("mssql") else url.port
    return url.set(host=str(ip), port=port).render_as_string(hide_password=False)


def _pin_ip(host: str) -> str:
    # REV-273d : la connexion vise l'IP que la garde vient de valider (anti
    # DNS-rebinding entre contrôle et connexion). Lookup du nom global à
    # l'appel : reste neutralisable par les fixtures de tests
    # (`assert_egress_allowed` remplacé par un lambda → None → pas d'épinglage).
    return assert_egress_allowed(f"http://[{host}]" if ":" in host else f"http://{host}")


class _GuardedHTTPAdapter(pinned_adapter(requests.adapters.HTTPAdapter, _pin_ip)):  # type: ignore[misc]
    def send(self, request: requests.PreparedRequest, **kwargs: Any) -> requests.Response:
        assert request.url is not None  # requête préparée, prête à l'envoi
        assert_egress_allowed(request.url)
        # requests n'a aucun délai par défaut (P16.03) : sans cela un serveur
        # lent bloque le worker indéfiniment. ponytail: délai par lecture,
        # pas un budget global ; un serveur qui goutte-à-goutte le contourne.
        if not kwargs.get("timeout"):
            kwargs["timeout"] = (_connect_timeout_s(), _read_timeout_s())
        response: requests.Response = super().send(request, **kwargs)
        return response


def build_guarded_session() -> requests.Session:
    session = requests.Session()
    adapter = _GuardedHTTPAdapter()
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    return session
