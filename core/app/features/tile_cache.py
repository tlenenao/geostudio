# SPDX-License-Identifier: Apache-2.0
"""Cache serveur des tuiles MVT (GEO-06).

Clé = hash de TOUT ce qui détermine les octets visibles (tenant, version des données, rôle
masqué GAP-22, colonnes projetées, limites géographiques appliquées par le scope RLS, tuile,
binning, réglages d'agrégation). L'utilisateur n'y est pas : deux appelants aux facteurs égaux
voient les mêmes octets. La route consulte le cache APRÈS l'autorisation de la collection.
Fail-closed : scope RLS dont on ne sait pas lire les limites, ou version absente => pas de cache.

Deux niveaux (O06, REV-494) : LRU mémoire du processus (bornée en octets ET en entrées), puis
table Postgres UNLOGGED `tile_cache_entries` partagée entre processus et réplicas (bornée en
octets, éviction des plus anciennes). Le niveau partagé est lu et écrit dans la session de la
requête, sous savepoint, hors scope RLS : une panne de ce niveau ne casse jamais une tuile.

ponytail: éviction FIFO (pas LRU) du niveau partagé, balayée toutes les _TRIM_EVERY écritures
par processus ; LRU partagée si le taux de hit mesuré le demande."""

import hashlib
import json
import logging
import threading
from collections import OrderedDict
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy import text

from app.collections.introspection import TableInfo
from app.settings import get_settings

logger = logging.getLogger(__name__)

KEY_SCHEMA = 1  # à incrémenter si la sémantique de la clé change
# Borne d'entrées : une tuile vide (0 octet) ne consomme pas le budget en octets, sans cette
# borne le dictionnaire pourrait croître sans limite.
MAX_ENTRIES = 4096
_ENTRY_OVERHEAD = 200  # octets comptés par entrée en plus du contenu (clé, objet, dict)
_TRIM_EVERY = 64  # écritures partagées entre deux balayages du budget partagé (par processus)


@dataclass(frozen=True)
class CachedTile:
    content: bytes  # b"" = 204
    aggregated: bool
    truncated: bool


_LOCK = threading.Lock()
_CACHE: "OrderedDict[str, CachedTile]" = OrderedDict()
_bytes = 0
_puts_since_trim = 0


def _budget() -> int:
    return get_settings().core_tile_cache_bytes


def _cost(tile: CachedTile) -> int:
    return len(tile.content) + _ENTRY_OVERHEAD


def _shared_budget() -> int:
    # CORE_TILE_CACHE_BYTES=0 coupe tout le cache, niveau partagé compris.
    return get_settings().core_tile_cache_shared_bytes if _budget() > 0 else 0


def enabled() -> bool:
    return _budget() > 0


def scope_geo_limits(rls: Any) -> tuple[bool, Mapping[str, list[Any]] | None]:
    """Limites que le scope RLS de la requête APPLIQUERA (get_rls_scope = functools.partial(
    rls_scope, geo_limits=...)). Lire la même valeur que celle qui filtre garantit que la clé ne
    peut pas diverger de la visibilité réelle. Scope sans ce mot-clé : (False, None)."""
    kw = getattr(rls, "keywords", None)
    if not isinstance(kw, dict) or "geo_limits" not in kw:
        return False, None
    return True, kw["geo_limits"]


def tile_cache_key(
    *,
    tenant_id: str,
    collection_id: str,
    version: int,
    masked: bool,
    info: TableInfo,
    geo_limits: Mapping[str, list[Any]] | None,
    z: int,
    x: int,
    y: int,
    bin: str | None,  # noqa: A002
    stat: str,
    field: str | None,
    bins: int,
    agg_max_zoom: int,
    max_features: int,
) -> str:
    payload = {
        "schema": KEY_SCHEMA,
        "tenant": tenant_id,
        "table": info.table_name,
        "collection": collection_id,
        "data": version,
        "masked": masked,
        "columns": [[c.name, c.type] for c in info.columns],
        "geom": [info.geometry_column, info.geometry_type, info.srid, info.pk_column],
        # Seule l'entrée de CETTE table compte ; [] (anonyme sur collection limitée) != absent.
        "geo_limit": (geo_limits or {}).get(info.table_name),
        "tile": [z, x, y],
        "bin": [bin, stat, field, bins],
        "agg": [agg_max_zoom, max_features],
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode()).hexdigest()


def data_version(session: Any, table_name: str) -> int | None:
    """Nombre d'écritures validées visibles de la table (journal append-only GEO-06, migration
    0280) : croît à chaque écriture validée, y compris une transaction lente validée après une
    rapide ; la compaction le conserve. À lire AVANT la requête de tuile, dans la même session :
    une écriture validée entre les deux met en cache des octets plus récents que la clé, jamais
    plus anciens. Table de plateforme sans RLS, lisible par le runtime (pas sous gis_rls)."""
    # Une seule requête (par tuile, même en hit) : somme du journal + époque de la collection.
    # Époque = création de la collection : forget_tile_versions remet la somme à 1, une table
    # recréée au même nom ne doit pas resservir d'anciennes tuiles (m1). Invariante à la
    # compaction. Table sans collection (tests, DDL nu) : époque 0. Somme < 2^40 écritures.
    total, epoch = session.execute(
        text(
            "SELECT sum(n)::bigint, (SELECT coalesce(max(extract(epoch FROM created_at) "
            "* 1000000), 0)::bigint FROM collections WHERE table_name = :t) "
            "FROM collection_tile_versions WHERE table_name = :t"
        ),
        {"t": table_name},
    ).one()
    if total is None:
        return None
    return (int(epoch or 0) << 40) + int(total)


def _local_get(key: str) -> CachedTile | None:
    with _LOCK:
        hit = _CACHE.get(key)
        if hit is not None:
            _CACHE.move_to_end(key)
        return hit


def _local_put(key: str, tile: CachedTile) -> None:
    global _bytes
    budget = _budget()
    if budget <= 0 or _cost(tile) > budget:
        return
    with _LOCK:
        old = _CACHE.pop(key, None)
        if old is not None:
            _bytes -= _cost(old)
        _CACHE[key] = tile
        _bytes += _cost(tile)
        while (_bytes > budget or len(_CACHE) > MAX_ENTRIES) and _CACHE:
            _, dropped = _CACHE.popitem(last=False)
            _bytes -= _cost(dropped)


def get(key: str, session: Any = None) -> CachedTile | None:
    hit = _local_get(key)
    if hit is not None or session is None or _shared_budget() <= 0:
        return hit
    try:
        with session.begin_nested():
            row = session.execute(
                text(
                    "SELECT content, aggregated, truncated FROM tile_cache_entries WHERE key = :k"
                ),
                {"k": key},
            ).one_or_none()
    except Exception:
        logger.warning("tile_cache: niveau partagé illisible, ignoré", exc_info=True)
        return None
    if row is None:
        return None
    hit = CachedTile(content=bytes(row[0]), aggregated=row[1], truncated=row[2])
    _local_put(key, hit)
    return hit


def trim_shared(conn: Any) -> None:
    """Supprime les entrées les plus anciennes au-delà du budget partagé (même coût par entrée
    que le niveau mémoire)."""
    conn.execute(
        text(
            "DELETE FROM tile_cache_entries WHERE key IN (SELECT key FROM (SELECT key, "
            "sum(octet_length(content) + :o) OVER (ORDER BY created_at DESC, key) AS c "
            "FROM tile_cache_entries) s WHERE c > :b)"
        ),
        {"o": _ENTRY_OVERHEAD, "b": _shared_budget()},
    )


def put(key: str, tile: CachedTile, session: Any = None, *, tenant_id: str = "") -> None:
    global _puts_since_trim
    _local_put(key, tile)
    budget = _shared_budget()
    if session is None or budget <= 0 or _cost(tile) > budget:
        return
    with _LOCK:
        _puts_since_trim += 1
        trim = _puts_since_trim >= _TRIM_EVERY
        if trim:
            _puts_since_trim = 0
    try:
        with session.begin_nested():
            session.execute(
                text(
                    "INSERT INTO tile_cache_entries "
                    "(key, tenant_id, content, aggregated, truncated, created_at) "
                    "VALUES (:k, :t, :c, :a, :tr, now()) ON CONFLICT (key) DO NOTHING"
                ),
                {"k": key, "t": tenant_id, "c": tile.content, "a": tile.aggregated,
                 "tr": tile.truncated},
            )  # fmt: skip
            if trim:
                trim_shared(session)
    except Exception:
        logger.warning("tile_cache: écriture partagée ignorée", exc_info=True)


def clear() -> None:
    """Vide le niveau mémoire du processus (le niveau partagé n'est jamais vidé ici)."""
    global _bytes
    with _LOCK:
        _CACHE.clear()
        _bytes = 0
