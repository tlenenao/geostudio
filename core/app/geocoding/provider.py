# SPDX-License-Identifier: Apache-2.0
"""Fournisseur de géocodage (REV-102). Une petite interface (Geocoder) et deux
fournisseurs : la BAN servie par la Géoplateforme (data.geopf.fr, défaut ;
api-adresse.data.gouv.fr est déprécié, sunset 2026-01-31, et redirige) ou
Nominatim (CORE_GEOCODING_PROVIDER=nominatim). L'opérateur règle ensemble
fournisseur, CORE_GEOCODING_URL et CORE_GEOCODING_EGRESS_ALLOWLIST."""

import time
from collections.abc import Callable
from typing import Protocol

import httpx
from pydantic import BaseModel

from app.error_codes import ErrorCode
from app.errors import ApiError
from app.geocoding.egress import build_guarded_client
from app.settings import get_settings

DEFAULT_GEOCODING_URL = "https://data.geopf.fr/geocodage/search"
DEFAULT_NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"


# Borne de taille de la reponse amont (10 resultats = quelques Kio) ; refusee
# apres lecture (ValueError -> 502). ponytail: pas de lecture en flux, la
# garde d'egress + timeout 10 s limitent deja l'exposition.
MAX_RESPONSE_BYTES = 1_048_576


def _checked_json(response: httpx.Response):
    response.raise_for_status()
    if len(response.content) > MAX_RESPONSE_BYTES:
        raise ValueError("réponse de géocodage trop volumineuse")
    return response.json()


class GeocodeResult(BaseModel):
    label: str
    lon: float
    lat: float
    # K06 : confiance de l'appariement (0..1), BAN `properties.score` ; None si le
    # fournisseur n'en donne pas (Nominatim : `importance` n'est pas une confiance).
    score: float | None = None


class Geocoder(Protocol):
    def search(self, q: str, limit: int) -> list[GeocodeResult]: ...

    def reverse(self, lon: float, lat: float) -> GeocodeResult | None: ...


def _reverse_url(search_url: str) -> str:
    # Même hôte que /search : la garde d'egress (allowlist) s'applique telle quelle.
    return search_url.rsplit("/", 1)[0] + "/reverse"


class BanGeocoder:
    def __init__(
        self, base_url: str, client_factory: Callable[[], httpx.Client] = build_guarded_client
    ):
        self._url = base_url
        self._client_factory = client_factory

    def search(self, q: str, limit: int) -> list[GeocodeResult]:
        with self._client_factory() as client:
            response = client.get(self._url, params={"q": q, "limit": limit})
        return [
            GeocodeResult(
                label=f["properties"]["label"],
                lon=f["geometry"]["coordinates"][0],
                lat=f["geometry"]["coordinates"][1],
                score=f["properties"].get("score"),
            )
            for f in _checked_json(response)["features"]
        ]

    def reverse(self, lon: float, lat: float) -> GeocodeResult | None:
        with self._client_factory() as client:
            response = client.get(
                _reverse_url(self._url), params={"lon": lon, "lat": lat, "limit": 1}
            )
        features = _checked_json(response)["features"]
        if not features:
            return None
        f = features[0]
        return GeocodeResult(
            label=f["properties"]["label"],
            lon=f["geometry"]["coordinates"][0],
            lat=f["geometry"]["coordinates"][1],
        )


# Cache global (processus) des réponses Nominatim : la politique d'usage OSM
# impose <= 1 req/s, une même adresse n'a pas à retourner à l'amont.
# ponytail: par processus, FIFO borné ; cache partagé si plusieurs réplicas pèsent.
_NOMINATIM_CACHE_TTL_S = 3600
_NOMINATIM_CACHE_MAX = 512
_nominatim_cache: dict[tuple[str, str, int], tuple[float, list[GeocodeResult]]] = {}


def nominatim_user_agent() -> str:
    return get_settings().core_geocoding_user_agent or "GeoStudio/1 (geocoding)"


class NominatimGeocoder:
    def __init__(
        self, base_url: str, client_factory: Callable[[], httpx.Client] = build_guarded_client
    ):
        self._url = base_url
        self._client_factory = client_factory

    def search(self, q: str, limit: int) -> list[GeocodeResult]:
        key = (self._url, q.strip().lower(), limit)
        hit = _nominatim_cache.get(key)
        if hit and time.monotonic() - hit[0] < _NOMINATIM_CACHE_TTL_S:
            return hit[1]
        with self._client_factory() as client:
            response = client.get(
                self._url,
                params={"q": q, "format": "jsonv2", "limit": limit},
                # Nominatim (politique d'usage OSM) exige un User-Agent identifiant :
                # CORE_GEOCODING_USER_AGENT (contact de l'opérateur), sinon un défaut.
                headers={"User-Agent": nominatim_user_agent()},
            )
        results = [
            GeocodeResult(label=i["display_name"], lon=float(i["lon"]), lat=float(i["lat"]))
            for i in _checked_json(response)
        ]
        if len(_nominatim_cache) >= _NOMINATIM_CACHE_MAX:
            _nominatim_cache.pop(next(iter(_nominatim_cache)))
        _nominatim_cache[key] = (time.monotonic(), results)
        return results

    def reverse(self, lon: float, lat: float) -> GeocodeResult | None:
        with self._client_factory() as client:
            response = client.get(
                _reverse_url(self._url),
                params={"format": "jsonv2", "lon": lon, "lat": lat},
                headers={"User-Agent": nominatim_user_agent()},
            )
        body = _checked_json(response)
        if "error" in body:
            return None
        return GeocodeResult(
            label=body["display_name"], lon=float(body["lon"]), lat=float(body["lat"])
        )


def get_geocoder() -> Geocoder:
    provider = get_settings().core_geocoding_provider
    if provider not in ("ban", "nominatim"):
        raise ApiError(
            503,
            ErrorCode.FOURNISSEUR_DE_G_OCODAGE_INCONNU_ATTENDU_BAN_OU_NOMINATIM,
            f"Fournisseur de géocodage inconnu : {provider!r} (attendu : ban ou nominatim).",
        )
    if provider == "nominatim" and not get_settings().core_geocoding_url:
        # Pas de repli silencieux sur l'instance publique OSM (REV-323 B) :
        # l'opérateur choisit son instance (la publique = DEFAULT_NOMINATIM_URL).
        raise ApiError(
            503,
            ErrorCode.CORE_GEOCODING_URL_EST_REQUIS_AVEC_LE_FOURNISSEUR_NOMINATIM,
            "CORE_GEOCODING_URL est requis avec le fournisseur nominatim.",
        )
    url = get_settings().core_geocoding_url
    if url is None:  # posée vide = géocodage désactivé ; absente = défaut
        url = DEFAULT_GEOCODING_URL
    if not url:
        raise ApiError(
            503,
            ErrorCode.G_OCODAGE_D_SACTIV_SUR_CETTE_INSTANCE,
            "Géocodage désactivé sur cette instance.",
        )
    return NominatimGeocoder(url) if provider == "nominatim" else BanGeocoder(url)
