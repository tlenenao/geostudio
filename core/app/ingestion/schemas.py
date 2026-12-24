# SPDX-License-Identifier: Apache-2.0
from typing import Literal

from pydantic import BaseModel, Field

from app.input_model import InputModel


class PresignRequest(InputModel):
    filename: str = Field(min_length=1, max_length=255)
    contentType: str = Field(min_length=1, max_length=100)
    # AUD-090 : taille annoncée, signée dans l'URL (S3 refuse tout autre Content-Length).
    size: int = Field(ge=1)


class PresignResponse(BaseModel):
    uploadUrl: str
    key: str


class IngestionJobCreate(InputModel):
    key: str = Field(min_length=1)
    filename: str = Field(min_length=1, max_length=255)
    collectionTitle: str = Field(min_length=1)
    latField: str | None = None
    lonField: str | None = None
    layerName: str | None = None
    wktField: str | None = None
    geometryMode: Literal["latlon", "wkt", "none"] | None = None
    # ARC-13 : ajoute les lignes à cette collection existante (domaines/règles appliqués,
    # lignes refusées dans `report`) au lieu d'en créer une.
    collectionId: str | None = None


class IngestionJobCreated(BaseModel):
    jobId: str


class IngestionJobStatus(BaseModel):
    status: str
    errorMessage: str | None
    collectionId: str | None
    itemId: str | None
    itemResourceType: str | None = None
    report: dict | None = None


class InspectRequest(InputModel):
    key: str = Field(min_length=1)
    filename: str = Field(min_length=1, max_length=255)
    layerName: str | None = None


class LayerInfoOut(BaseModel):
    name: str
    featureCount: int
    geometryType: str


class InspectResponse(BaseModel):
    layers: list[LayerInfoOut] = Field(default_factory=list)
    fields: list[str] | None = None
