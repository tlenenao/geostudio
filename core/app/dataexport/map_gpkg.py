# SPDX-License-Identifier: Apache-2.0
"""E07 : GET /v1/maps/{item_id}/export/gpkg — une carte enregistrée en un GeoPackage :
une table par couche de collection (dans l'ordre de la carte, visibles ou non) et une
table `layer_styles` (convention QGIS) portant le style de chaque couche en QML (appliqué
par QGIS au chargement) et en SLD 1.1. Même lecture que l'export d'une collection :
`can()` sur la carte, `get_collection_for_read` par couche, `rls_scope` (RLS + limites
géographiques), masquage des champs sensibles. Les couches illisibles ou sans géométrie
sont sautées et signalées dans `X-Skipped-Layers` (`id:raison`, ordre de la carte ; `id`
percent-encodé, car libre : hors latin-1, CR/LF, `,` et `:` casseraient l'en-tête)."""

import re
import tempfile
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.analytics.export import EXPORT_MEDIA_TYPES, _frame, export_filename, export_sync_max
from app.audit.writer import write_audit
from app.auth.dependency import get_current_user
from app.collections.introspection import TableNotFound, UnsupportedTable, hide_sensitive_columns
from app.collections.routes import get_collection_for_read, get_introspector
from app.collections.sensitive import may_read_sensitive
from app.configs import repository as configs_repo
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.features.routes import get_features_repo, get_rls_scope
from app.items import repository as items_repo
from app.sharing.authorization import can
from app.styles.model import GeometryKind, kind_of_geometry_type, style_from_symbology
from app.styles.qml import style_to_qml
from app.styles.sld import style_to_sld
from app.users.models import User

router = APIRouter()

PAGE_SIZE = 1000
# GeoPackage : noms de tables réservés par le format (fichier produit, pas une base du cœur).
_RESERVED = re.compile(r"^(gpkg_|rtree_|sqlite_)|^layer_styles$")  # GPKG-RESERVED
_TYPE = {
    "point": "Point",
    "line": "Line",
    "polygon": "Polygon",
}  # QgsWkbTypes::geometryDisplayString


@dataclass(frozen=True)
class ExportLayer:
    table: str
    title: str
    kind: GeometryKind
    symbology: Any
    features: list[dict[str, Any]]


def layer_table_names(titles: list[str]) -> list[str]:
    """Noms de tables GeoPackage sûrs (ASCII, minuscules) et uniques, dans l'ordre."""
    seen: set[str] = set()
    out = []
    for title in titles:
        ascii_ = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
        base = re.sub(r"[^a-z0-9]+", "_", ascii_.lower()).strip("_")[:50] or "layer"
        if _RESERVED.match(base):
            base = f"l_{base}"
        name, n = base, 1
        while name in seen:
            n += 1
            name = f"{base}_{n}"
        seen.add(name)
        out.append(name)
    return out


def write_map_gpkg(path: Path, layers: list[ExportLayer]) -> None:
    import pandas as pd
    import pyogrio

    styles = []
    for layer in layers:
        _frame(layer.features).to_file(
            path, layer=layer.table, driver="GPKG", engine="pyogrio", GEOMETRY_NAME="geom"
        )
        style = style_from_symbology(layer.symbology, layer.kind)
        styles.append(
            {
                "f_table_catalog": "",
                "f_table_schema": "",
                "f_table_name": layer.table,
                "f_geometry_column": "geom",
                "styleName": layer.title[:30],
                "styleQML": style_to_qml(style),
                "styleSLD": style_to_sld(style, layer_name=layer.table, title=layer.title),
                "useAsDefault": True,
                "description": "GeoStudio",
                "owner": "",
                "ui": "",
                "type": _TYPE[layer.kind],
            }
        )
    pyogrio.write_dataframe(pd.DataFrame(styles), path, layer="layer_styles", driver="GPKG")


def _require_map(session: Session, user: User, item_id: str):
    facts = items_repo.get_access_facts(session, tenant_id=user.tenant_id, item_id=item_id)
    if facts is None or not can(session, user_id=user.id, action="read", item=facts):
        raise ApiError(404, ErrorCode.NOT_FOUND, "not found")
    cfg = configs_repo.get_config_by_item(session, item_id)
    if cfg is None or cfg.kind != "map" or cfg.config.map is None:
        raise ApiError(422, ErrorCode.UNPROCESSABLE_CONTENT, "not a map item")
    return cfg.config.map


@router.get(
    "/maps/{item_id}/export/gpkg",
    response_class=Response,
    responses={200: {"content": {"application/geopackage+sqlite3": {}}}},
)
def export_map_gpkg(
    item_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    introspect=Depends(get_introspector),
    repo=Depends(get_features_repo),
    rls=Depends(get_rls_scope),
) -> Response:
    mapcfg = _require_map(session, user, item_id)
    # ponytail: export synchrone en mémoire plafonné à export_sync_max() entités (toutes
    # couches) ; passer par un job (comme export/items) si les cartes dépassent ce plafond.
    cap = export_sync_max()
    total = 0
    skipped: list[str] = []
    picked: list[tuple[Any, str, GeometryKind, list[dict[str, Any]]]] = []
    for layer in mapcfg.layers:
        if not layer.collectionId:
            skipped.append(f"{quote(layer.id, safe='')}:unsupported")
            continue
        try:
            col = get_collection_for_read(session, user, layer.collectionId)
        except HTTPException:
            skipped.append(f"{quote(layer.id, safe='')}:unavailable")
            continue
        try:
            info = introspect(session, col.table_name)
        except (TableNotFound, UnsupportedTable):
            info = None
        if info is None or info.geometry_column is None:
            skipped.append(f"{quote(layer.id, safe='')}:unsupported")
            continue
        masked = not may_read_sensitive(session, user, col)
        if masked:
            info = hide_sensitive_columns(info, col.sensitive_fields)
        features: list[dict[str, Any]] = []
        cursor = None
        while True:
            with rls(session, col.tenant_id, masked=masked):
                page = repo.select_features(
                    session, info, limit=PAGE_SIZE, offset=0, after=cursor, count_mode="none"
                )
            features.extend(page.features)
            total += len(page.features)
            if total > cap:
                raise ApiError(
                    413,
                    ErrorCode.TOO_MANY_ENTITIES_MATCHED_REFINE_YOUR_FILTERS,
                    "too many entities matched, refine your filters",
                )
            cursor = page.next_cursor
            if cursor is None:
                break
        kind = layer.geometryKind or kind_of_geometry_type(col.geometry_type)
        picked.append((layer, col.id, kind, features))
    if not picked:
        raise ApiError(422, ErrorCode.UNPROCESSABLE_CONTENT, "no exportable collection layer")

    tables = layer_table_names([ly.title for ly, *_ in picked])
    layers = [
        ExportLayer(t, ly.title, kind, ly.symbology, feats)
        for t, (ly, _, kind, feats) in zip(tables, picked, strict=True)
    ]
    with tempfile.TemporaryDirectory(prefix="gs-export-") as scratch:
        out = Path(scratch) / "map.gpkg"
        write_map_gpkg(out, layers)
        content = out.read_bytes()
    item = items_repo.get_item(session, tenant_id=user.tenant_id, item_id=item_id)
    write_audit(
        session,
        tenant_id=user.tenant_id,
        actor_id=user.id,
        actor_kind="user",
        action="export.run",
        object_type="item",
        object_id=item_id,
        payload={"format": "gpkg", "mode": "map", "collections": [c for _, c, *_ in picked]},
    )
    session.commit()
    filename = export_filename(item.title if item else "carte", format="gpkg")
    return Response(
        content=content,
        media_type=EXPORT_MEDIA_TYPES["gpkg"],
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Skipped-Layers": ",".join(skipped),
        },
    )
