# SPDX-License-Identifier: Apache-2.0
"""POST /v1/styles/sld (ARC-28) : exporte une symbologie déclarative en SLD 1.1.
Fonction pure (aucune lecture de données) ; authentifié pour ne pas offrir de CPU
anonyme. Le style MapLibre s'exporte côté shell (`mapLibreStyle.ts`), là où vit
`buildMapPaint`, pour que le rendu rechargé soit identique par construction."""

from typing import Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field

from app.auth.dependency import get_current_user
from app.errors import ApiError, code_for_status
from app.input_model import InputModel
from app.styles.model import style_from_symbology
from app.styles.qgs_import import MAX_QGS_CHARS, QgsImportError, qgs_to_layers
from app.styles.sld import style_to_sld
from app.styles.sld_import import MAX_SLD_CHARS, SldImportError, sld_to_paint
from app.users.models import User

router = APIRouter(prefix="/styles", tags=["styles"])


class SldExportBody(InputModel):
    symbology: dict | None = None
    geometryKind: Literal["point", "line", "polygon"] = "polygon"
    name: str = Field(default="layer", min_length=1, max_length=100)
    title: str | None = Field(default=None, max_length=200)


@router.post(
    "/sld",
    response_class=Response,
    responses={200: {"content": {"application/vnd.ogc.sld+xml": {}}}},
)
def export_sld(body: SldExportBody, _user: User = Depends(get_current_user)) -> Response:
    style = style_from_symbology(body.symbology, body.geometryKind)
    xml = style_to_sld(style, layer_name=body.name, title=body.title)
    return Response(
        content=xml,
        media_type="application/vnd.ogc.sld+xml; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="style.sld"'},
    )


class SldImportBody(InputModel):
    sld: str = Field(min_length=1, max_length=MAX_SLD_CHARS)
    geometryKind: Literal["point", "line", "polygon"] = "polygon"


class SldImportResult(BaseModel):
    paint: dict
    skipped: list[str]


@router.post("/sld/import", response_model=SldImportResult)
def import_sld(body: SldImportBody, _user: User = Depends(get_current_user)) -> SldImportResult:
    """UX-24 : SLD -> paint MapLibre (fonction pure, aucune écriture)."""
    try:
        paint, skipped = sld_to_paint(body.sld, body.geometryKind)
    except SldImportError as exc:
        raise ApiError(422, code_for_status(422), str(exc)) from exc
    return SldImportResult(paint=paint, skipped=skipped)


class QgsImportBody(InputModel):
    qgs: str = Field(min_length=1, max_length=MAX_QGS_CHARS)


class QgsLayer(BaseModel):
    name: str
    visible: bool
    kind: Literal["raster", "vector"]
    tilesUrl: str | None = None
    geometryKind: Literal["point", "line", "polygon"] | None = None
    paint: dict | None = None
    sourceName: str | None = None
    skipped: list[str] = []


class QgsImportResult(BaseModel):
    layers: list[QgsLayer]
    skipped: list[str]


@router.post("/qgs/import", response_model=QgsImportResult)
def import_qgs(body: QgsImportBody, _user: User = Depends(get_current_user)) -> QgsImportResult:
    """REV-541 : projet QGIS -> couches transportables (fonction pure, aucune écriture)."""
    try:
        layers, skipped = qgs_to_layers(body.qgs)
    except QgsImportError as exc:
        raise ApiError(422, code_for_status(422), str(exc)) from exc
    return QgsImportResult(layers=[QgsLayer(**lyr) for lyr in layers], skipped=skipped)
