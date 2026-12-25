# SPDX-License-Identifier: Apache-2.0
"""Rate limiting en mémoire process, par (clé d'appelant, groupe de route)
— design SP-26 §3.4. Clé d'appelant = sujet d'un jeton déjà validé (SEC-07), sinon IP ;
ce middleware ne valide jamais le JWT lui-même : il tourne AVANT l'injection de dépendances
FastAPI (donc avant get_current_user), et /mcp est un mount ASGI brut sans
dépendances du tout — décoder/vérifier le JWT ici dupliquerait toute la
logique de app.auth.dependency pour un usage qui n'a besoin que d'une clé
stable, pas d'une identité vérifiée. Limite assumée : ne tient pas
multi-process (pas de --workers aujourd'hui côté uvicorn, cf. C2/vague 0)."""

import functools
import hashlib
import ipaddress
import logging
import re
import threading
import time
from collections import OrderedDict, defaultdict, deque

from sqlalchemy import Engine, create_engine, text

from app.settings import get_settings

logger = logging.getLogger(__name__)

_SQL_RE = re.compile(r"^/v1/analytics/sql$")
# REV-336 : /aggregate, /profile et /export (agrégat) lancent du DuckDB (coût réel) — groupe dédié,
# budget plus large que "sql" car un tableau de bord émet un aggregate par widget.
_ANALYTICS_RE = re.compile(r"^/v1/collections/[^/]+/(aggregate|analysis|profile|export)$")
_LLM_RE = re.compile(r"^/mcp$|^/v1/copilot/turn(/stream)?$")
# Ne couvre QUE les routes /harvest/* à coût réel (écriture, ou déclenchement
# d'un job de moissonnage externe) — trouvé en revue finale SP-26 (I1) :
# couvrir tout /harvest/* incluait GET /harvest/layers et
# GET /harvest/feature-layers, deux lectures pures (déjà enregistrées en
# base, aucun appel externe) que shell/src/map/LayerPicker.tsx interroge à
# CHAQUE frappe sans debounce — une recherche de 11 caractères épuisait le
# budget en quelques secondes, et Promise.allSettled côté shell avale le 429
# en silence (les couches externes disparaissent du sélecteur sans erreur
# visible). Les 4 routes de lecture (list_sources, list_layers,
# list_feature_layers, get_source) sont toutes des GET ; les 4 routes à coût
# réel (create/patch/delete/run) sont toutes des POST/PATCH/DELETE — la
# distinction se fait donc par méthode, pas seulement par chemin.
_HARVEST_RE = re.compile(r"^/v1/harvest/")
# GAP-58 (SP-45) : POST /collections/empty exécute un vrai CREATE TABLE
# PostGIS (DDL), accessible à tout utilisateur muni du privilège
# data.manage (pas seulement Administrateur) — aucun groupe existant ne le
# couvrait avant ce correctif.
_COLLECTIONS_EMPTY_RE = re.compile(r"^/v1/collections/empty$")
# Revue L5 I6 : POST /pipelines/target-collection fait le même CREATE TABLE (plus un aperçu
# DuckDB) — même budget ; les deux aperçus de pipeline (DuckDB) rejoignent "analytics".
_PIPELINE_TARGET_COLLECTION_RE = re.compile(r"^/v1/pipelines/target-collection$")
_PIPELINE_PREVIEW_RE = re.compile(r"^/v1/pipelines/([^/]+/)?preview$")
# GAP-61.b (SP-45) : les 2 routes de lecture ArcGIS live-query, seules
# authentiquement échappées au rate limiter (analyse-gaps.md affirmait 4,
# corrigé — 2 des 4 étaient déjà couvertes par _EXPORT_PATH_RE/"jobs").
# Peu importe la méthode HTTP (contrairement à _HARVEST_RE) : les deux
# déclenchent un appel sortant vers un service ArcGIS tiers, y compris la
# lecture GET .../items.
_ARCGIS_LIVE_QUERY_RE = re.compile(r"^/v1/datasets/[^/]+/arcgis/(items|aggregate)$")
# GAP-24, SP-53 : la seule route sans Depends(get_current_user) de tout le
# dépôt — un secret bearer par pipeline la protège à la place, mais elle
# doit aussi être son propre groupe de rate limiting (un appelant externe,
# CI ou capteur, peut avoir un profil d'appel différent des groupes
# existants).
_WEBHOOK_TRIGGER_RE = re.compile(r"^/v1/pipelines/[^/]+/trigger$")
# REV-275 (e) : GET /v1/share-links/{token} — route PUBLIQUE dont le jeton est
# dans le chemin ; clé IP seule (cf. caller_key), sinon varier le jeton
# contournerait le budget (même raisonnement que webhook-trigger, j06b-011).
_SHARE_LINK_RE = re.compile(r"^/v1/share-links/[^/]+$")
# P10, suivi revue t15 : sous-requête nginx de chaque /embed/:token, budget propre (même clé
# IP seule) pour qu'une page d'intégration ne coûte pas 2 jetons share-link.
_FRAME_POLICY_RE = re.compile(r"^/v1/share-links/[^/]+/frame-policy$")
# REV-102 : GET /v1/geocode déclenche un appel sortant vers la Géoplateforme
# (BAN, 50 req/s/IP côté amont) — budget propre, le shell n'appelle qu'à la
# soumission du formulaire, jamais à la frappe.
# AUD-156 : POST /v1/geocode/jobs (lot asynchrone) aussi ; le sondage GET /jobs/{id} non.
# UX-16 : import synchrone de plusieurs Mo depuis la Géoplateforme, budget propre.
_REFERENTIELS_RE = re.compile(r"^/v1/referentiels/")
_GEOCODE_RE = re.compile(r"^/v1/geocode(/batch|/reverse|/jobs)?$")
# AUD-155 : lectures anonymes coûteuses (rendu PIL, count exact, proxy TiTiler).
# ponytail: 600/min par appelant tolère un panoramique rapide ; à resserrer si la
# saturation est mesurée. Les tuiles vecteur du cœur restent hors budget (exclues à dessein).
# AUD-056 : tuiles vecteur du cœur, groupe propre au budget large (une carte en
# émet des dizaines par vue) mais borné, anonymes sur collection publique compris.
# ponytail: 3000/min par appelant ; à resserrer si la saturation est mesurée.
# getTile OGC API Tiles (`/tiles/{tms}/{z}/{y}/{x}`, GEO-11) : même groupe.
_CORE_TILES_RE = re.compile(r"^/v1/collections/[^/]+/tiles/(\d+/\d+/\d+\.mvt|[^/]+/\d+/\d+/\d+)$")
_OGC_READ_RE = re.compile(r"^/v1/ows/|^/v1/(raster|terrain3d)/[^/]+/tiles/")
# AUD-095 : catalogues de découverte (STAC/DCAT/Records), lisibles en anonyme, qui scannent
# chaque collection (ST_Extent) — budget propre, toute méthode (STAC /search accepte POST).
_DISCOVERY_RE = re.compile(r"^/v1/(stac|dcat|records)(/|$)")
# AUD-157 : calcul zonal (lecture raster en mémoire).
_ZONAL_RE = re.compile(r"^/v1/raster/[^/]+/zonal-stats$")
# AUD-154 : soumission publique anonyme — budget propre, indexé sur l'IP (/64 en
# IPv6) quel que soit l'en-tête Authorization présenté.
_PUBLIC_SUBMIT_RE = re.compile(r"^/v1/public/submit/[^/]+$")
# L8 : kit et défi PoW de la page de collecte, même budget par IP que le POST.
_PUBLIC_SUBMIT_READ_RE = re.compile(r"^/v1/public/submit/[^/]+/(kit|challenge)$")
# REV-490 (Z06) : lecture de config par item, servie aussi en anonyme (carte publiée, site
# public) — sondage d'ids borné. Une app en charge en lit une poignée, 300/min reste large.
_CONFIG_READ_RE = re.compile(r"^/v1/(public/)?configs/by-item/[^/]+$")

# Budgets par groupe de coût réel (requêtes / 60s). Réutilise _EXPORT_PATH_RE
# de app.main pour le groupe "jobs" plutôt que de le redéfinir ici.
_BUDGETS = {
    "sql": 10,
    "analytics": 120,
    # Un tour de copilote coûte >= 4 requêtes (le tour + initialize/initialized/
    # list_tools en loopback /mcp, même clé Authorization) : 20 plafonnait à 5
    # tours/min puis 429 -> 502 (vu par l'e2e-oidc, 28 tours). 120 = ~30 tours/min.
    "llm": 120,
    "jobs": 15,
    "harvest": 10,
    "collections_empty": 5,
    "webhook-trigger": 30,
    "share-link": 60,
    "share-link-frame": 60,
    "geocode": 60,
    "referentiels": 5,
    "public-submit": 20,
    "ogc-read": 600,
    "discovery": 120,
    "tiles": 3000,
    "zonal": 10,
    # ARC-34 : compté par appel amont Valhalla (REST, MCP, ops de pipeline), pas par route ;
    # route_group ne le renvoie jamais, seul app.routing.client le consomme.
    "routing": 100,
    "config-read": 300,
}
WINDOW_SECONDS = 60.0
# Z06 : groupe jumeau « plafond agrégé du tenant » (budget appelant x multiplicateur).
TENANT_SUFFIX = ":tenant"


def effective_budgets() -> dict[str, int]:
    """Budgets par minute en vigueur : par appelant (sujet vérifié, clé d'API, ou IP), puis,
    si CORE_RATELIMIT_TENANT_MULTIPLIER > 0, `<groupe>:tenant` pour l'agrégat d'un tenant."""
    s = get_settings()
    budgets = {**_BUDGETS, "share-link": s.core_ratelimit_share_link_per_min}
    if s.core_ratelimit_tenant_multiplier > 0:
        budgets |= {
            g + TENANT_SUFFIX: n * s.core_ratelimit_tenant_multiplier for g, n in budgets.items()
        }
    return budgets


def ip_bucket(host: str | None) -> str:
    """AUD-154 : une IPv6 compte pour son /64 (un abonné en a des milliards)."""
    if not host:
        return "unknown"
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return host
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return str(ip.ipv4_mapped)
        return str(ipaddress.ip_network(f"{ip}/64", strict=False))
    return str(ip)


# SEC-07 : jetons déjà validés par l'authentification -> sujet. Le limiteur (middleware,
# AVANT l'authentification) ne fait confiance qu'à ce registre : un jeton jamais validé est
# compté sur l'IP, donc varier le jeton ne donne plus de budget neuf, et tous les jetons
# rafraîchis d'un même utilisateur partagent un budget. Aucune validation ici (pas de JWKS).
# REV-404 : en backend Postgres, le registre est aussi partagé entre réplicas
# (`rate_limit_verified_tokens`, SHA-256 du jeton seulement) ; le registre mémoire reste le
# premier niveau, la base n'est lue qu'à son défaut et écrite à la 1re validation par process.
_VERIFIED_MAX = 10_000
_VERIFIED_TTL_S = 300.0
_verified: OrderedDict[str, tuple[str, str | None, str | None, float]] = OrderedDict()
_verified_lock = threading.Lock()


def _token_digest(auth_header: str) -> str:
    return hashlib.sha256(auth_header.encode()).hexdigest()


def _remember_locally(
    key: str, subject: str, tenant_id: str | None, owner: str | None, ttl: float
) -> None:
    with _verified_lock:
        _verified[key] = (subject, tenant_id, owner, time.monotonic() + ttl)
        _verified.move_to_end(key)
        while len(_verified) > _VERIFIED_MAX:
            _verified.popitem(last=False)


def remember_verified_caller(
    auth_header: str, subject: str, tenant_id: str | None = None, owner: str | None = None
) -> None:
    """Appelée APRÈS validation du jeton (app.auth.dependency.get_current_user). `tenant_id`
    rattache l'appelant au plafond agrégé de son tenant (Z06). `owner` : créateur d'une clé
    d'API, dont le budget est AUSSI consommé (sinon N clés = N budgets pour un seul compte).
    I/O bloquante en backend Postgres (1re validation du jeton par process, REV-404) : jamais
    sur la boucle."""
    key = _token_digest(auth_header)
    with _verified_lock:
        entry = _verified.get(key)
    known = (
        entry is not None
        and entry[3] >= time.monotonic()
        and entry[:3] == (subject, tenant_id, owner)
    )
    _remember_locally(key, subject, tenant_id, owner, _VERIFIED_TTL_S)
    engine = shared_engine()
    if known or engine is None:
        return
    try:
        with engine.begin() as conn:
            conn.execute(text("SET LOCAL statement_timeout = 250"))
            # ponytail: purge des expirés à chaque écriture (une par jeton et par process) ;
            # index sur expires_at si la table grossit au point de le mesurer.
            conn.execute(text("DELETE FROM rate_limit_verified_tokens WHERE expires_at < now()"))
            conn.execute(
                text(
                    "INSERT INTO rate_limit_verified_tokens "
                    "(token_hash, subject, tenant, owner, expires_at) "
                    "VALUES (:k, :s, :t, :o, now() + make_interval(secs => :ttl)) "
                    "ON CONFLICT (token_hash) DO UPDATE "
                    "SET subject = EXCLUDED.subject, tenant = EXCLUDED.tenant, "
                    "owner = EXCLUDED.owner, expires_at = EXCLUDED.expires_at"
                ),
                {"k": key, "s": subject, "t": tenant_id, "o": owner, "ttl": _VERIFIED_TTL_S},
            )
    except Exception:
        logger.warning("ratelimit: registre partagé des jetons indisponible", exc_info=True)


def _verified_entry(auth_header: str) -> tuple[str, str | None, str | None] | None:
    """(sujet, tenant, créateur) d'un jeton déjà validé : registre local, sinon (backend
    Postgres) registre partagé entre réplicas, avec tenant et créateur (Z06 × REV-404)."""
    key = _token_digest(auth_header)
    with _verified_lock:
        entry = _verified.get(key)
    if entry is not None and entry[3] >= time.monotonic():
        return entry[0], entry[1], entry[2]
    engine = shared_engine()
    if engine is None:
        return None
    try:
        with engine.begin() as conn:
            conn.execute(text("SET LOCAL statement_timeout = 250"))
            row = conn.execute(
                text(
                    "SELECT subject, tenant, owner, EXTRACT(EPOCH FROM expires_at - now()) "
                    "FROM rate_limit_verified_tokens WHERE token_hash = :k AND expires_at > now()"
                ),
                {"k": key},
            ).first()
    except Exception:
        logger.warning("ratelimit: registre partagé des jetons indisponible", exc_info=True)
        return None
    if row is None:
        return None
    _remember_locally(key, row[0], row[1], row[2], float(row[3]))
    return str(row[0]), row[1], row[2]


def _verified_subject(auth_header: str) -> str | None:
    entry = _verified_entry(auth_header)
    return entry[0] if entry else None


def caller_key(
    auth_header: str | None,
    client_host: str | None,
    group: str | None = None,
    path: str | None = None,
) -> str:
    """Clé d'appelant : le sujet d'un jeton déjà validé par l'authentification
    (SEC-07), sinon l'IP réelle (/64 en IPv6) — jamais l'en-tête brut, qui
    donnait un budget neuf à chaque faux jeton. Exceptions : webhook-trigger
    (IP + chemin), share-link et public-submit (IP seule)."""
    bucket = ip_bucket(client_host)
    if group == "public-submit":
        return f"submit:{bucket}"
    if group == "webhook-trigger":
        return f"trigger:{bucket}:{path}"
    if group == "share-link":
        return f"share:{bucket}"
    if group == "share-link-frame":
        return f"frame:{bucket}"
    if auth_header:
        subject = _verified_subject(auth_header)
        if subject is not None:
            return f"user:{subject}"
    return f"anon:{bucket}"


def route_group(
    path: str,
    method: str,
    export_path_re: re.Pattern[str],
    has_share_token: bool = False,
) -> str | None:
    if _SQL_RE.match(path):
        return "sql"
    if _ANALYTICS_RE.match(path):
        return "analytics"
    if _LLM_RE.match(path):
        return "llm"
    if export_path_re.match(path):
        return "jobs"
    if method == "POST" and (
        _COLLECTIONS_EMPTY_RE.match(path) or _PIPELINE_TARGET_COLLECTION_RE.match(path)
    ):
        return "collections_empty"
    if method == "POST" and _PIPELINE_PREVIEW_RE.match(path):
        return "analytics"
    if _ARCGIS_LIVE_QUERY_RE.match(path):
        return "harvest"
    if _HARVEST_RE.match(path) and method != "GET":
        return "harvest"
    if _WEBHOOK_TRIGGER_RE.match(path) and method == "POST":
        return "webhook-trigger"
    if _SHARE_LINK_RE.match(path) and method == "GET":
        return "share-link"
    if _FRAME_POLICY_RE.match(path) and method == "GET":
        return "share-link-frame"
    if method == "POST" and _REFERENTIELS_RE.match(path):
        return "referentiels"
    if _GEOCODE_RE.match(path) and (method != "GET" or not path.endswith("/jobs")):
        return "geocode"
    if method == "GET" and _OGC_READ_RE.match(path):
        return "ogc-read"
    if _DISCOVERY_RE.match(path):
        return "discovery"
    if method == "GET" and _CORE_TILES_RE.match(path):
        return "tiles"
    if method == "POST" and _ZONAL_RE.match(path):
        return "zonal"
    if method == "GET" and _CONFIG_READ_RE.match(path):
        return "config-read"
    if (method == "POST" and _PUBLIC_SUBMIT_RE.match(path)) or (
        method == "GET" and _PUBLIC_SUBMIT_READ_RE.match(path)
    ):
        return "public-submit"
    # REV-299 (c) : le jeton invité X-Share-Link-Token est aussi présenté en
    # en-tête sur les routes d'items/configs — même budget par IP que la route publique.
    # Les GET (tuiles MVT, items, configs, GeoJSON d'un embed) en sont exclus : une
    # carte en charge en émet des dizaines par vue et un 429 trouerait l'embed.
    if has_share_token and method != "GET":
        return "share-link"
    return None


# Périodicité du balayage complet (I4) : un passage sur tout `_hits` toutes
# les `_SWEEP_INTERVAL` requêtes, pas à chaque appel — un balayage complet
# à chaque requête serait O(nombre de clés distinctes vues récemment) sur
# le chemin chaud de CHAQUE requête HTTP, alors qu'un balayage occasionnel
# suffit à borner la croissance (les entrées périmées s'accumulent entre
# deux balayages, mais ne survivent jamais indéfiniment).
_SWEEP_INTERVAL = 50


class RateLimiter:
    """Compteur glissant par (clé, groupe) — deque d'horodatages, purgée à
    chaque appel pour la clé courante. Un balayage périodique (toutes les
    `_SWEEP_INTERVAL` requêtes, cf. `_sweep`) purge en plus TOUTES les
    autres entrées et retire du dict celles dont la deque retombe à vide —
    trouvé en revue finale SP-26 (I4) : sous une vraie rotation de jeton
    OIDC, la clé d'appelant (par jeton tant qu'il n'est pas validé) change à chaque
    refresh, quelques minutes ; purger seulement la deque de la clé
    courante ne suffit pas, une clé qui n'est plus jamais réutilisée après
    rotation ne serait plus jamais purgée du tout et resterait dans `_hits`
    pour toujours. Limite documentée qui reste, elle, réelle : ce compteur
    est par-process, sans partage entre répliques (pas de --workers
    aujourd'hui côté uvicorn, cf. C2/vague 0) — un déploiement
    multi-instance ne voit qu'une fraction du trafic par instance."""

    def __init__(self) -> None:
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        # REV-299 (b) : seuil share-link réglable (défaut 60/min) ; Z06 : plafonds de tenant.
        self._budgets = effective_budgets()
        self._calls_since_sweep = 0

    def _purge(self, bucket: deque[float], now: float) -> None:
        while bucket and now - bucket[0] > WINDOW_SECONDS:
            bucket.popleft()

    def _sweep(self, now: float) -> None:
        stale_keys = []
        for bucket_key, bucket in self._hits.items():
            self._purge(bucket, now)
            if not bucket:
                stale_keys.append(bucket_key)
        for bucket_key in stale_keys:
            del self._hits[bucket_key]

    def allow(self, key: str, group: str) -> bool:
        budget = self._budgets[group]
        now = time.monotonic()
        bucket_key = (key, group)
        bucket = self._hits[bucket_key]
        self._purge(bucket, now)
        if len(bucket) >= budget:
            allowed = False
        else:
            bucket.append(now)
            allowed = True
        # bucket_key n'est jamais candidat au balayage ci-dessous : soit
        # `allowed` est False et bucket contient encore >= budget entrées
        # (jamais vide), soit `allowed` est True et `now` vient d'y être
        # ajouté (jamais vide non plus) — sûr d'appeler _sweep() après coup
        # sans risquer de supprimer l'entrée qu'on vient de peupler.
        self._calls_since_sweep += 1
        if self._calls_since_sweep >= _SWEEP_INTERVAL:
            self._sweep(now)
            self._calls_since_sweep = 0
        return allowed


def limit_request(
    limiter: RateLimiter, auth_header: str | None, caller_key_value: str, group: str
) -> bool:
    """Budget de l'appelant, puis (Z06) plafond agrégé de son tenant s'il est activé. Seul un
    appelant vérifié (`user:`) a un tenant connu : l'anonyme ne consomme jamais l'agrégat (un
    seul anonyme pourrait sinon priver tout le tenant). Un appelant déjà refusé sur son propre
    budget ne décompte pas l'agrégat : il faut `multiplicateur` appelants pour l'épuiser.
    Une clé d'API consomme aussi le budget de son créateur : multiplier les clés ne multiplie
    pas le budget d'un compte."""
    if not limiter.allow(caller_key_value, group):
        return False
    if not auth_header or not caller_key_value.startswith("user:"):
        return True
    entry = _verified_entry(auth_header)
    if entry is None:
        return True
    if entry[2] is not None and not limiter.allow(f"user:{entry[2]}", group):
        return False
    tenant_group = group + TENANT_SUFFIX
    if tenant_group not in limiter._budgets or entry[1] is None:
        return True
    return limiter.allow(f"tenant:{entry[1]}", tenant_group)


# Disjoncteur : après un échec Postgres, on reste en repli local ce nombre de secondes plutôt
# que de payer le timeout à chaque requête.
_BREAKER_SECONDS = 5.0
_UPSERT = text(
    "INSERT INTO rate_limit_counters (key_hash, grp, window_start, hits) "
    "VALUES (:k, :g, :w, 1) "
    "ON CONFLICT (key_hash, grp, window_start) DO UPDATE "
    "SET hits = rate_limit_counters.hits + 1 RETURNING hits"
)


# Compteurs « longs » (fenêtre > 60 s, REV-396/398) : le suffixe du groupe les exclut de la
# purge à fenêtre de 60 s ci-dessous ; ils se purgent eux-mêmes (`pg_long_hit`).
LONG_SUFFIX = ":long"


def pg_long_hit(engine: Engine, group: str, key: str, window: int, *, incr: bool = True) -> int:
    """Compteur partagé entre réplicas pour une fenêtre `window` (entier : heure, seconde…).
    `incr=False` lit sans compter. Lève si la base est injoignable : l'appelant se replie.
    Le groupe doit se terminer par LONG_SUFFIX."""
    assert group.endswith(LONG_SUFFIX)
    k = hashlib.sha256(key.encode()).hexdigest()
    with engine.begin() as conn:
        conn.execute(text("SET LOCAL statement_timeout = 250"))
        if not incr:
            return int(
                conn.execute(
                    text(
                        "SELECT COALESCE(SUM(hits), 0) FROM rate_limit_counters "
                        "WHERE key_hash = :k AND grp = :g AND window_start = :w"
                    ),
                    {"k": k, "g": group, "w": window},
                ).scalar_one()
            )
        hits = conn.execute(_UPSERT, {"k": k, "g": group, "w": window}).scalar_one()
        if hits == 1:  # nouvelle fenêtre : on purge les anciennes de ce groupe
            conn.execute(
                text("DELETE FROM rate_limit_counters WHERE grp = :g AND window_start < :w - 1"),
                {"g": group, "w": window},
            )
        return int(hits)


class PgRateLimiter(RateLimiter):
    """Limiteur partagé entre réplicas `core` (ARC-32) : compteur à fenêtre fixe de 60 s en
    UPSERT Postgres, un aller-retour par requête limitée. La clé (sujet vérifié ou IP)
    n'est jamais stockée, seulement son SHA-256. Base lente ou injoignable : timeout court puis
    repli sur le compteur mémoire du process (budget par réplica, comportement ADR 0019) avec
    disjoncteur — la limitation ne doit jamais rendre l'API indisponible.
    ponytail: fenêtre fixe (jusqu'à 2x le budget à cheval sur deux fenêtres), fenêtre glissante
    pondérée si le besoin est mesuré."""

    def __init__(self, engine: Engine, *, timeout_ms: int = 250) -> None:
        super().__init__()
        self._engine = engine
        self._timeout_ms = timeout_ms
        self._open_until = 0.0
        self._calls_since_purge = 0
        # Le repli mémoire est appelé depuis le threadpool (run_in_threadpool) : RateLimiter n'est
        # pas thread-safe (_sweep itère _hits).
        self._local_lock = threading.Lock()

    @property
    def engine(self) -> Engine:
        return self._engine

    @property
    def degraded(self) -> bool:
        return time.monotonic() < self._open_until

    def _allow_pg(self, key: str, group: str, budget: int) -> bool:
        window = int(time.time() // WINDOW_SECONDS)
        key_hash = hashlib.sha256(key.encode()).hexdigest()
        with self._engine.begin() as conn:
            conn.execute(text(f"SET LOCAL statement_timeout = {int(self._timeout_ms)}"))
            hits = conn.execute(_UPSERT, {"k": key_hash, "g": group, "w": window}).scalar_one()
            self._calls_since_purge += 1
            if self._calls_since_purge >= 500:
                self._calls_since_purge = 0
                conn.execute(
                    text(
                        "DELETE FROM rate_limit_counters "
                        "WHERE window_start < :w AND grp NOT LIKE :l"
                    ),
                    {"w": window - 1, "l": "%" + LONG_SUFFIX},
                )
        return bool(hits <= budget)

    def allow(self, key: str, group: str) -> bool:
        if not self.degraded:
            try:
                return self._allow_pg(key, group, self._budgets[group])
            except Exception:
                logger.warning("ratelimit: Postgres indisponible, repli local", exc_info=True)
                self._open_until = time.monotonic() + _BREAKER_SECONDS
        with self._local_lock:
            return super().allow(key, group)


@functools.cache
def _shared_engine(backend: str, database_url: str) -> Engine | None:
    limiter = make_rate_limiter(database_url) if backend == "postgres" else None
    return limiter.engine if isinstance(limiter, PgRateLimiter) else None


def shared_engine() -> Engine | None:
    """Moteur du limiteur Postgres pour un process hors `create_app` (worker, MCP) ; None en
    backend mémoire. Mis en cache par (backend, URL)."""
    s = get_settings()
    return _shared_engine(s.core_ratelimit_backend, s.database_url or "")


def make_rate_limiter(database_url: str) -> RateLimiter:
    """CORE_RATELIMIT_BACKEND=postgres : budget partagé entre réplicas (ARC-32), sur un
    moteur dédié au pool minuscule (jamais en concurrence avec le pool des requêtes)."""
    if get_settings().core_ratelimit_backend == "postgres" and database_url.startswith(
        "postgresql"
    ):
        engine = create_engine(
            database_url,
            pool_size=2,
            max_overflow=2,
            pool_timeout=0.25,
            pool_pre_ping=True,
            # PgBouncer en mode transaction : pas de requêtes préparées côté serveur (psycopg 3
            # en pose une dès la 5e exécution) — vu au rejeu HA, repli mémoire silencieux sinon.
            connect_args={"prepare_threshold": None},
        )
        return PgRateLimiter(engine)
    return RateLimiter()
