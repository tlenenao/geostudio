# SPDX-License-Identifier: Apache-2.0
"""Garde d'egress SSRF unique (AUD-124). Module racine sans dépendance
applicative (hors liste `layers` du contrat import-linter, comme
`app.net_pin`/`app.sql_ident`) : chaque domaine n'y ajoute que sa variable
d'allowlist (périmètres de confiance distincts) et sa classe d'exception."""

import ipaddress
import socket
from urllib.parse import urlparse

from app import observability
from app.net_pin import ValidatedIp
from app.settings import get_settings

IP = ipaddress.IPv4Address | ipaddress.IPv6Address

_NAT64 = ipaddress.ip_network("64:ff9b::/96")


def embedded_ipv4(ip: IP) -> ipaddress.IPv4Address | None:
    """IPv4 transportée par une IPv6 (mappée, NAT64 bien connue, 6to4,
    IPv4-compatible dépréciée), sinon None."""
    if not isinstance(ip, ipaddress.IPv6Address):
        return None
    if ip.ipv4_mapped is not None:
        return ip.ipv4_mapped
    if ip in _NAT64:
        return ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
    if ip.sixtofour is not None:
        return ip.sixtofour
    if int(ip) >> 32 == 0 and int(ip) > 1:  # ::a.b.c.d (IPv4-compatible)
        return ipaddress.IPv4Address(int(ip))
    return None


def is_internal(ip: IP) -> bool:
    # tout ce qui n'est pas globalement routable (CGNAT 100.64/10, TEST-NET…) ;
    # fec0::/10 : is_global le laisse passer (j06-003) ; NAT64/::/96 : AUD-124.
    # Une IPv6 qui transporte une IPv4 est jugée sur cette IPv4 (déballée d'abord :
    # Python classe tout ::/8, donc 64:ff9b::/96, en is_reserved — un NAT64 public
    # derrière DNS64 doit rester joignable).
    v4 = embedded_ipv4(ip)
    if v4 is not None:
        return is_internal(v4)
    return (
        not ip.is_global or ip.is_multicast or ip.is_reserved or getattr(ip, "is_site_local", False)
    )


def allowlist(env: str) -> set[str]:
    # Défaut = celui du champ de Settings ; vide gardé (app/settings.py `_KEEP_EMPTY`).
    raw = getattr(get_settings(), env.lower())
    return {h.strip() for h in raw.split(",") if h.strip()}


def check_url(
    url: str,
    *,
    allowlist_env: str,
    error: type[Exception],
    allow_internal_endpoints: frozenset[tuple[str, int]] = frozenset(),
) -> ValidatedIp:
    parsed = urlparse(url)

    def deny(message: str) -> Exception:
        # REV-430 : refus journalisé ; motif sans sa partie variable (l'URL peut porter des
        # identifiants), hôte seul.
        observability.security_event(
            "egress.denied",
            host=parsed.hostname,
            allowlist=allowlist_env,
            reason=message.split(" : ")[0],
        )
        return error(message)

    if parsed.scheme.lower() not in {"http", "https"}:
        raise deny(f"schéma d'egress interdit : {parsed.scheme!r}")
    host = parsed.hostname
    if not host:
        raise deny(f"hôte d'egress absent dans l'URL : {url!r}")
    try:
        addresses = [ipaddress.ip_address(host)]
    except ValueError:
        try:
            infos = socket.getaddrinfo(host, None)
        except socket.gaierror as exc:
            raise deny(f"hôte non résoluble : {host!r}") from exc
        addresses = [ipaddress.ip_address(info[4][0]) for info in infos]
    if not addresses:
        raise deny(f"hôte non résoluble : {host!r}")
    port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
    for ip in addresses:
        # D7b : le couple (hôte, port) nommé explicitement par l'opérateur (fournisseur LLM
        # auto-hébergé) peut être privé ; jamais link-local (métadonnées cloud), multicast ni
        # réservé — y compris quand l'adresse est une IPv4 portée par une IPv6 (::ffff:a.b.c.d).
        probe = embedded_ipv4(ip) or ip
        if (host, port) in allow_internal_endpoints and not (
            probe.is_link_local or probe.is_multicast or probe.is_reserved or probe.is_unspecified
        ):
            continue
        if is_internal(ip):
            raise deny(f"cible réseau interne bloquée : {host!r}")
    # REV-437 : ports filtrés (80/443 par défaut) sauf couple (hôte, port) nommé par
    # l'opérateur ; allowlist d'instance appliquée en plus de celle du domaine.
    if (host, port) not in allow_internal_endpoints and str(port) not in allowlist(
        "core_egress_allowed_ports"
    ):
        raise deny(f"port d'egress interdit : {port}")
    for allowed in (allowlist(allowlist_env), allowlist("core_egress_allowlist")):
        if allowed and host not in allowed:
            raise deny(f"hôte hors allowlist d'egress : {host!r}")
    return ValidatedIp(str(addresses[0]), [str(a) for a in addresses])  # REV-273d
