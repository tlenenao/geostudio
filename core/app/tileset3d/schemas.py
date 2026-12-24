# SPDX-License-Identifier: Apache-2.0
from pydantic import BaseModel, Field

from app.input_model import InputModel


class Tileset3DUploadCreate(InputModel):
    filename: str = Field(min_length=1, max_length=255)
    title: str = Field(min_length=1)


class Tileset3DUploadCreated(BaseModel):
    jobId: str


class Tileset3DPartPresignResponse(BaseModel):
    uploadUrl: str


class Tileset3DPartInput(InputModel):
    partNumber: int = Field(ge=1)
    etag: str = Field(min_length=1)


class Tileset3DCompleteRequest(InputModel):
    parts: list[Tileset3DPartInput] = Field(min_length=1)


class Tileset3DJobStatus(BaseModel):
    status: str
    errorMessage: str | None
    itemId: str | None


class Tileset3DFromCollectionCreate(InputModel):
    """I06 : tuilage serveur d'une collection de bâtiments (emprises extrudées)."""

    collectionId: str = Field(min_length=1, max_length=255)
    title: str = Field(min_length=1, max_length=255)
    # Champ numérique de hauteur en mètres ; absent, nul ou <= 0 -> defaultHeight.
    heightField: str | None = Field(default=None, min_length=1, max_length=63)
    defaultHeight: float = Field(default=10.0, gt=0, le=1000)
