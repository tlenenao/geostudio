# SPDX-License-Identifier: Apache-2.0
"""Import d'un projet QGIS (.qgs, ou .qgz zippé) -> couches de carte (REV-541, UX-24).

Seules les sources TRANSPORTABLES deviennent des couches : tuiles XYZ et WMS (raster), GeoJSON
distant (feature). Un fichier du poste, une base PostGIS/SpatiaLite locale, une source
authentifiée (`authcfg`, identifiants, en-tête `http-header:*`, paramètre d'URL `key`/`token`...)
ou un protocole non rendu (WMTS, WFS, ArcGIS...) est listé dans `skipped` avec sa raison : rien
n'est deviné. Ordre et visibilité suivent l'arbre des couches de QGIS ;
la symbologie vectorielle passe par l'import SLD existant.
Fonction pure ; XML non fiable lu avec defusedxml (pas d'entités, pas de DTD)."""

import base64
import binascii
import io
import uuid
import zipfile
from typing import Any, Literal
from urllib.parse import parse_qsl, quote, unquote, urlparse

from defusedxml import ElementTree as ET
from defusedxml.common import DefusedXmlException

MAX_QGS_BYTES = 10_000_000
MAX_QGS_B64_CHARS = 4 * (MAX_QGS_BYTES // 3 + 1)
MAX_LAYERS = 500
SkipReason = Literal["local_source", "authentication", "unsupported"]
# Paramètres d'URL qui portent un identifiant : recopiés, ils fuiraient dans la MapConfig partagée.
# ponytail: liste nominative ; un nom exotique (`k=`, `x-api`) passe, l'étendre au besoin.
CREDENTIAL_PARAMS = frozenset(
    {"key", "apikey", "api_key", "api-key", "token", "access_token", "accesstoken", "auth",
     "authkey", "password", "passwd", "secret", "client_secret", "sig", "signature",
     "subscription-key", "subscription_key", "ticket", "session", "sessionid"}
)  # fmt: skip


class QgsImportError(ValueError):
    pass


def _xml_bytes(data_b64: str) -> bytes:
    try:
        raw = base64.b64decode(data_b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise QgsImportError("contenu base64 illisible") from exc
    if not raw.startswith(b"PK"):
        return raw
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            member = next((n for n in zf.namelist() if n.lower().endswith(".qgs")), None)
            if member is None:
                raise QgsImportError("archive .qgz sans fichier .qgs")
            # Lecture bornée : la taille déclarée d'une entrée zip n'est pas fiable (bombe).
            with zf.open(member) as f:
                xml = f.read(MAX_QGS_BYTES + 1)
    except zipfile.BadZipFile as exc:
        raise QgsImportError("archive .qgz illisible") from exc
    if len(xml) > MAX_QGS_BYTES:
        raise QgsImportError("projet trop volumineux")
    return xml


def _kvp(datasource: str) -> dict[str, str]:
    """Paramètres `clé=valeur&...` d'une source QGIS ; clés répétées jointes par virgule
    (`layers=a&layers=b`). `unquote` et non `parse_qsl` : un `+` d'URL n'est pas un espace."""
    out: dict[str, str] = {}
    for part in datasource.split("&"):
        key, _, value = part.partition("=")
        key, value = unquote(key), unquote(value)
        out[key] = f"{out[key]},{value}" if key in out else value
    return out


def _http_url(url: str) -> bool:
    p = urlparse(url)
    return p.scheme in ("http", "https") and bool(p.netloc)


def _url_has_credentials(url: str) -> bool:
    p = urlparse(url)
    if p.username or p.password:
        return True
    return any(
        k.lower() in CREDENTIAL_PARAMS for k, _ in parse_qsl(p.query, keep_blank_values=True)
    )


def _raster_url(params: dict[str, str]) -> tuple[str | None, SkipReason | None]:
    url = params.get("url", "")
    if (
        params.get("authcfg")
        or params.get("username")
        or params.get("password")
        or any(k.lower().startswith("http-header:") for k in params)
    ):
        return None, "authentication"
    if not _http_url(url):
        return None, "unsupported"
    if _url_has_credentials(url):
        return None, "authentication"
    kind = params.get("type", "")
    if kind == "xyz":
        # {-y} (TMS inversé) et {q} (quadkey) ne sont pas des gabarits MapLibre.
        return (None, "unsupported") if "{-y}" in url or "{q}" in url else (url, None)
    if kind or "tileMatrixSet" in params or not params.get("layers"):
        return None, "unsupported"  # WMTS, MBTiles, vector tiles... : non rendus
    q = {
        "SERVICE": "WMS",
        "VERSION": "1.3.0",
        "REQUEST": "GetMap",
        "LAYERS": params["layers"],
        "STYLES": params.get("styles", ""),
        "FORMAT": params.get("format") or "image/png",
        "TRANSPARENT": "true",
        "CRS": "EPSG:3857",
        "WIDTH": "256",
        "HEIGHT": "256",
    }
    query = "&".join(f"{k}={quote(v, safe=',:/')}" for k, v in q.items())
    # {bbox-epsg-3857} est substitué par MapLibre : il ne doit pas être encodé.
    sep = "&" if "?" in url else "?"
    return f"{url}{sep}{query}&BBOX={{bbox-epsg-3857}}", None


def _tree_order(root: Any) -> list[tuple[str, bool]]:
    """(id, visible) des couches dans l'ordre de l'arbre QGIS (première = dessus)."""
    out: list[tuple[str, bool]] = []
    tree = next((e for e in root if e.tag == "layer-tree-group"), None)

    def walk(node: Any, parent_visible: bool) -> None:
        for child in node:
            visible = parent_visible and child.get("checked", "Qt::Checked") == "Qt::Checked"
            if child.tag == "layer-tree-layer" and child.get("id"):
                out.append((child.get("id"), visible))
            elif child.tag == "layer-tree-group":
                walk(child, visible)

    if tree is not None:
        walk(tree, True)
    return out


def _opacity(maplayer: Any) -> float:
    renderer = maplayer.find("pipe/rasterrenderer")
    try:
        value = float(renderer.get("opacity", "1")) if renderer is not None else 1.0
    except ValueError:
        return 1.0
    return min(max(value, 0.0), 1.0)


def qgs_to_layers(data_b64: str) -> tuple[list[dict], list[dict]]:
    """Projet QGIS (octets en base64, .qgs ou .qgz) -> (couches MapLayer, couches ignorées).
    Couches dans l'ordre de rendu de GeoStudio (la dernière est dessinée au-dessus)."""
    try:
        root = ET.fromstring(_xml_bytes(data_b64))
    except (ET.ParseError, DefusedXmlException) as exc:
        raise QgsImportError("projet QGIS illisible") from exc
    if root.tag != "qgis":
        raise QgsImportError("ce fichier n'est pas un projet QGIS")
    maplayers = {(m.findtext("id") or ""): m for m in root.iterfind("projectlayers/maplayer")}
    if len(maplayers) > MAX_LAYERS:
        raise QgsImportError(f"trop de couches (max {MAX_LAYERS})")
    order = _tree_order(root)
    seen = {layer_id for layer_id, _ in order}
    order += [(lid, True) for lid in maplayers if lid not in seen]

    layers: list[dict] = []
    skipped: list[dict] = []
    for layer_id, visible in order:
        m = maplayers.get(layer_id)
        if m is None:
            continue
        title = (m.findtext("layername") or layer_id or "QGIS")[:200]
        provider = (m.findtext("provider") or "").strip().lower()
        source = (m.findtext("datasource") or "").strip()
        reason: SkipReason | None = "unsupported"
        layer: dict[str, Any] | None = None
        if provider == "wms":
            tiles_url, reason = _raster_url(_kvp(source))
            if tiles_url:
                layer = {"kind": "raster", "tilesUrl": tiles_url, "opacity": _opacity(m)}
        elif provider == "ogr" and _http_url(source.split("|", 1)[0]):
            url, *options = source.split("|")
            if _url_has_credentials(url) or any(o.startswith("authcfg=") for o in options):
                reason = "authentication"
            elif urlparse(url).path.lower().endswith((".geojson", ".json")):
                layer = {"kind": "feature", "url": url}
        elif provider in ("ogr", "gdal", "postgres", "spatialite", "delimitedtext", "memory"):
            reason = "local_source"
        if layer is None:
            skipped.append({"title": title, "provider": provider, "reason": reason})
            continue
        layers.append({"id": str(uuid.uuid4()), "title": title, "visible": visible, **layer})
    layers.reverse()  # QGIS : première = dessus ; MapConfig : dernière = dessus
    return layers, skipped
