# SPDX-License-Identifier: Apache-2.0
"""UX-16 (D2) : référentiels français chargeables. Les communes ADMIN EXPRESS (IGN, licence
Etalab 2.0) d'un département sont lues sur le WFS de la Géoplateforme puis importées par
l'importeur commun (`run_import` : même chemin qu'un import utilisateur, quotas compris).
Egress : garde du géocodage (même hôte data.geopf.fr, allowlist CORE_GEOCODING_EGRESS_ALLOWLIST).
Champ de filtre vérifié le 2026-12-08 par DescribeFeatureType : `code_insee_du_departement`
(le brief supposait `insee_dep`, refusé par le service).
ponytail: import synchrone dans la requête (≈ 300 à 700 communes, quelques Mo) ; passer en job
si un référentiel national est ajouté. Chaque appel crée une collection (pas d'idempotence) : le
délai du shell dépasse donc la borne d'ici (REFERENTIEL_TIMEOUT_MS, test_referentiels*)."""

import re
import time
from collections.abc import Callable
from urllib.parse import urlencode

from sqlalchemy.orm import Session

from app.audit.writer import write_audit
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.geocoding.egress import build_guarded_client
from app.ingestion.importer import ImportResult, run_import
from app.ingestion.parsers import EmptyImportError, IngestionParseError

WFS_URL = "https://data.geopf.fr/wfs/ows"
TYPENAME = "ADMINEXPRESS-COG-CARTO.LATEST:commune"
MAX_BYTES = 50 * 1024 * 1024
READ_TIMEOUT_SECONDS = 30.0  # par lecture
TOTAL_TIMEOUT_SECONDS = 60.0  # délai total, pas seulement par lecture (anti goutte-à-goutte)
_DEPARTEMENT = re.compile(r"^(?:0[1-9]|[1-8]\d|9[0-5]|2A|2B|97[1-6])$")


def communes_url(departement: str) -> str:
    query = {
        "SERVICE": "WFS",
        "VERSION": "2.0.0",
        "REQUEST": "GetFeature",
        "TYPENAMES": TYPENAME,
        "OUTPUTFORMAT": "application/json",
        "SRSNAME": "EPSG:4326",
        "COUNT": "5000",
        "CQL_FILTER": f"code_insee_du_departement='{departement}'",
    }
    return f"{WFS_URL}?{urlencode(query)}"


def fetch_geojson(url: str) -> bytes:
    # Lecture en flux : le plafond s'applique AVANT d'avoir tout chargé en mémoire.
    guarded = build_guarded_client(timeout=READ_TIMEOUT_SECONDS)
    with guarded as client, client.stream("GET", url) as response:
        response.raise_for_status()
        buf = bytearray()
        deadline = time.monotonic() + TOTAL_TIMEOUT_SECONDS
        for chunk in response.iter_bytes():
            buf += chunk
            if time.monotonic() > deadline:
                raise ApiError(502, ErrorCode.BAD_GATEWAY, "Géoplateforme trop lente")
            if len(buf) > MAX_BYTES:
                raise ApiError(413, ErrorCode.CONTENT_TOO_LARGE, "référentiel trop volumineux")
        return bytes(buf)


def load_communes(
    session: Session,
    *,
    tenant_id: str,
    user_id: str,
    departement: str,
    fetch: Callable[[str], bytes],
) -> ImportResult:
    dep = departement.strip().upper()
    if not _DEPARTEMENT.match(dep):  # avant toute requête : le code entre dans un filtre CQL
        raise ApiError(
            422, ErrorCode.UNPROCESSABLE_CONTENT, f"code de département invalide : {departement!r}"
        )
    content = fetch(communes_url(dep))
    try:  # run_import parse une seule fois (JSON invalide ou vide -> IngestionParseError)
        result = run_import(
            session,
            tenant_id=tenant_id,
            created_by=user_id,
            filename=f"communes-{dep}.geojson",
            content=content,
            collection_title=f"Communes du département {dep} (ADMIN EXPRESS, © IGN)",
            lat_field=None,
            lon_field=None,
        )
    except EmptyImportError as exc:
        raise ApiError(
            404, ErrorCode.NOT_FOUND, f"aucune commune pour le département {dep}"
        ) from exc
    except IngestionParseError as exc:
        raise ApiError(502, ErrorCode.BAD_GATEWAY, "réponse de la Géoplateforme illisible") from exc
    write_audit(
        session,
        tenant_id=tenant_id,
        actor_id=user_id,
        actor_kind="user",
        action="referentiel.load",
        object_type="collection",
        object_id=result.collection_id,
        payload={"referentiel": "admin-express-communes", "departement": dep},
    )
    return result
