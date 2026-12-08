# SPDX-License-Identifier: Apache-2.0
"""Agrégation DB de l'allowlist CSP (SP-48/GAP-72) — instance entière, pas
par tenant : la CSP protège un domaine public par installation
(GEOSTUDIO_PUBLIC_HOST), il n'existe qu'une seule origine à protéger."""

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependency import is_external_basemaps_enabled
from app.configs.models import Config, ConfigRevision
from app.extensions.models import Extension
from app.extensions.schemas import effective_isolation
from app.harvest.models import HarvestSource
from app.mapicons.models import TenantBasemap
from app.security.csp_hosts import (
    extract_basemap_hosts,
    extract_config_external_hosts,
    extract_extension_declared_hosts,
    extract_extension_hosts,
    extract_harvest_hosts,
)

# Revue L6 M8 : origines des fonds intégrés du shell (shell/src/map/basemaps.ts), y compris
# celles que leurs style.json chargent (glyphes, sprites, TileJSON et tuiles Carto, vérifié
# le 2026-10-17). Absentes quand l'instance coupe les fonds externes (AUD-122).
BUILTIN_BASEMAP_ORIGINS = frozenset(
    {
        "https://demotiles.maplibre.org",
        "https://basemaps.cartocdn.com",
        "https://*.basemaps.cartocdn.com",
        "https://data.geopf.fr",
    }
)


@dataclass
class CspAllowlist:
    img_hosts: set[str] = field(default_factory=set)
    connect_hosts: set[str] = field(default_factory=set)
    script_hosts: set[str] = field(default_factory=set)
    # D6 : origines des extensions isolées — CSP de /sandbox/ seulement, jamais celle du shell
    # (une origine dans le script-src du shell y serait exécutable avec le jeton, revue T11).
    sandbox_script_hosts: set[str] = field(default_factory=set)
    sandbox_connect_hosts: set[str] = field(default_factory=set)
    sandbox_img_hosts: set[str] = field(default_factory=set)


def _latest_map_config_bodies(session: Session) -> list[dict]:
    """Un `dict` par `MapConfig` (PAS l'enveloppe `BuilderConfig` complète)
    — `ConfigRevision.data` est `BuilderConfig.model_dump()`, qui porte le
    document carte sous la clé `"map"`. Vérifié contre
    `app/configs/schemas.py::BuilderConfig`/`MapConfig` en tâche
    d'exécution (piège CLAUDE.md n°3) : le plan initial supposait `data`
    directement égal au corps MapConfig, ce qui aurait toujours donné un
    dict vide à `extract_config_external_hosts`."""
    map_config_ids = session.scalars(select(Config.id).where(Config.kind == "map")).all()
    bodies = []
    for config_id in map_config_ids:
        revision = session.scalars(
            select(ConfigRevision)
            .where(ConfigRevision.config_id == config_id)
            .order_by(ConfigRevision.version.desc())
        ).first()
        if revision is not None:
            map_body = revision.data.get("map")
            if map_body:
                bodies.append(map_body)
    return bodies


def compute_csp_allowlist(session: Session) -> CspAllowlist:
    sources = session.scalars(select(HarvestSource)).all()
    # REV-166 : une extension désactivée n'est jamais chargée par le shell ;
    # son origine n'a donc pas à rester autorisée dans script-src.
    extensions = session.scalars(select(Extension).where(Extension.enabled.is_(True))).all()
    tile_hosts = extract_harvest_hosts(sources)
    for body in _latest_map_config_bodies(session):
        tile_hosts |= extract_config_external_hosts(body)
    # REV-367 i : fonds de carte du tenant (style.json ou gabarit raster `xyz:`).
    tile_hosts |= extract_basemap_hosts(list(session.scalars(select(TenantBasemap.style)).all()))
    if is_external_basemaps_enabled():
        tile_hosts |= BUILTIN_BASEMAP_ORIGINS
    trusted = [e for e in extensions if effective_isolation(e) == "trusted"]
    boxed = [e for e in extensions if effective_isolation(e) != "trusted"]
    ext_connect, ext_img = extract_extension_declared_hosts(trusted)
    box_connect, box_img = extract_extension_declared_hosts(boxed)
    return CspAllowlist(
        img_hosts=set(tile_hosts) | ext_img,
        connect_hosts=set(tile_hosts) | ext_connect,
        script_hosts=extract_extension_hosts(trusted),
        sandbox_script_hosts=extract_extension_hosts(boxed),
        sandbox_connect_hosts=box_connect,
        sandbox_img_hosts=box_img,
    )
