# SPDX-License-Identifier: Apache-2.0
"""Résolveur aiohttp épinglé (REV-273d), séparé d'app.pipelines.egress : aiohttp n'arrive
qu'avec l'extra `connectors` (s3fs/adlfs/gcsfs, CORE-07) ; ce module n'est importé que par le
lecteur blob, au moment de construire sa configuration fsspec."""

import asyncio
import socket

from aiohttp.abc import AbstractResolver, ResolveResult

from app.net_pin import candidate_ips
from app.pipelines.egress import _pin_ip


class PinnedAioResolver(AbstractResolver):
    """Résolveur aiohttp (donc aiobotocore/s3fs, endpoint S3 compatible) qui
    n'accepte que les adresses validées par la garde d'egress au moment même de
    la connexion (REV-273d). `hostname` reste le nom d'origine : SNI et
    vérification de certificat inchangés. aiohttp (connector._resolve_host)
    n'appelle pas le résolveur pour un littéral IP : celui-ci est validé en
    amont par assert_egress_allowed(endpointUrl). Le cache DNS d'aiohttp
    (use_dns_cache, 10 s) ne réutilise que des réponses déjà validées."""

    async def resolve(
        self, host: str, port: int = 0, family: socket.AddressFamily = socket.AF_INET
    ) -> list[ResolveResult]:
        ip = await asyncio.to_thread(_pin_ip, host)  # getaddrinfo bloquant hors boucle
        # Toutes les adresses validées : aiohttp essaie la suivante si la 1re
        # est injoignable (double pile, REV-273d).
        return [
            {
                "hostname": host,
                "host": addr,
                "port": port,
                "family": socket.AF_INET6 if ":" in addr else socket.AF_INET,
                "proto": 0,
                "flags": socket.AI_NUMERICHOST,
            }
            for addr in candidate_ips(ip)
        ]

    async def close(self) -> None:
        return None
