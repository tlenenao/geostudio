# SPDX-License-Identifier: Apache-2.0
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.catalog.metadata import validate_language_id, validate_license_id
from app.input_model import LONG_TEXT_MAX_LENGTH, InputModel

ContentStatus = Literal["none", "authoritative", "deprecated"]
# REV-464 : types d'item écrits par le cœur — genres de config (configs.schemas.ConfigKind)
# + items sans document (moissonnage `external`, `raster`). Un type hors liste lèverait à la
# sérialisation : l'ajouter ici d'abord (le shell le reçoit via le schéma OpenAPI généré).
ResourceType = Literal[
    "app",
    "dashboard",
    "map",
    "site",
    "dataset",
    "external",
    "bookmark",
    "pipeline",
    "alert",
    "report",
    "tileset3d",
    "terrain3d",
    "raster",
]


class ItemPermissions(BaseModel):
    """Ce que l'utilisateur courant a le droit de faire sur cet item.

    Calculé par le cœur depuis `can()` (une seule porte, spec §6.3) et jamais
    recalculé côté client : le shell affiche ou masque à partir de ces quatre
    booléens, ce qui supprime les commandes qui produisaient un 403 après le
    clic. Ce n'est PAS une frontière de sécurité — le cœur reste seul juge à
    chaque écriture.
    """

    read: bool
    write: bool
    delete: bool
    share: bool
    publish: bool = False  # share + privilège `items.publish` (ARC-07)


class ItemRead(BaseModel):
    pk: str
    resourceType: ResourceType
    slug: str | None = None
    title: str
    abstract: str
    owner: str
    thumbnailUrl: str | None
    date: str
    # SP-42 F-shell-api-07 : `date` reste `created_at` (rétrocompatibilité —
    # tout consommateur qui s'y fie aujourd'hui n'est pas affecté).
    # `updatedAt` est le champ distinct que le shell doit lire pour un
    # libellé « Modifié » qui change réellement après une édition.
    updatedAt: str
    configId: str | None
    isPublished: bool
    keywords: list[str] = []
    license: str = ""
    language: str = "fr"
    contentStatus: ContentStatus = "none"
    categories: list[str] = []
    bbox: tuple[float, float, float, float] | None = None
    permissions: ItemPermissions


class ItemPage(BaseModel):
    items: list[ItemRead]
    total: int
    page: int
    pageSize: int


class OwnerFacet(BaseModel):
    username: str
    count: int


class KeywordFacet(BaseModel):
    keyword: str
    count: int


class StatusFacet(BaseModel):
    status: ContentStatus
    count: int


class ItemFacets(BaseModel):
    owners: list[OwnerFacet]
    keywords: list[KeywordFacet]
    statuses: list[StatusFacet] = []


class ItemUpdatePatch(InputModel):
    title: str | None = None
    abstract: str | None = Field(default=None, max_length=LONG_TEXT_MAX_LENGTH)
    keywords: list[str] | None = None
    isPublished: bool | None = Field(default=None)
    slug: str | None = None
    license: str | None = None
    language: str | None = None
    contentStatus: ContentStatus | None = None
    categories: list[str] | None = None

    @field_validator("license")
    @classmethod
    def _validate_license(cls, v: str | None) -> str | None:
        return validate_license_id(v)

    @field_validator("language")
    @classmethod
    def _validate_language(cls, v: str | None) -> str | None:
        return validate_language_id(v)
