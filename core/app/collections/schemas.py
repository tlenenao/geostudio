# SPDX-License-Identifier: Apache-2.0
import re
import unicodedata
from datetime import date
from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.catalog.metadata import (
    validate_frequency_id,
    validate_inspire_theme_id,
    validate_language_id,
    validate_license_id,
)
from app.input_model import LONG_TEXT_MAX_LENGTH, InputModel
from app.sql_ident import is_reserved_column

_EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


class CollectionCreate(InputModel):
    # 50 = 63 (limite d'identifiant Postgres) − len("ix_" + "_tenant_id") :
    # garantit que le nom d'index tenant_id généré par le DDL tient en 63 octets
    # sans troncature (cf. app/collections/ddl.py).
    tableName: str = Field(min_length=1, max_length=50)
    title: str | None = None
    description: str = Field(default="", max_length=LONG_TEXT_MAX_LENGTH)
    isPublic: bool = False

    @field_validator("tableName")
    @classmethod
    def _reject_reserved_table_name(cls, v: str) -> str:
        # Id de la collection STAC des rasters (app.stac.serializers.RASTER_COLLECTION_ID,
        # recopié : app.collections ne peut pas importer app.stac) ; une vraie collection
        # homonyme serait masquée par elle sur /stac/collections/{id}.
        if v.lower() == "geostudio-rasters":
            raise ValueError("table name 'geostudio-rasters' is reserved")
        return v


class CollectionPermissions(BaseModel):
    """Miroir d'`ItemPermissions` (`app/items/schemas.py`) pour les
    collections. Calculé depuis `decide()`, jamais recalculé côté client.

    `delete` n'est PAS le verdict générique de `decide()` : `unregister_collection`
    (DELETE /collections/{id}) est gardé par `require_privilege(...,
    "admin.collections.manage")` seul, pas par `can()`/`decide()`. Le calcul de
    `delete` ici (`app/collections/repository.py::_collection_permissions`)
    reflète directement ce même privilège via `has_privilege()`
    (`app/roles/guards.py`), pas `actor_is_admin`/`User.is_admin` — un rôle
    sur mesure qui détiendrait `admin.collections.manage` sans être le rôle
    prédéfini "admin" voit donc `delete: true` ici exactement quand la route
    DELETE le laisserait effectivement passer (SP-35, corrige l'écart
    documenté par SP-31 — l'ancien comportement retournait `actor_is_admin`
    ici).

    `read`, lui, reste le verdict brut de `decide()` (action "read") — il ne
    dit RIEN sur le fait que la réponse qui porte ce bloc `permissions` a été
    servie avec succès. Depuis le correctif `delete` ci-dessus et l'extension
    du bypass `can_manage_collections` à GET/PATCH/DELETE et
    /schema/sharing (fix wave de revue finale SP-35), une réponse 200 tout à
    fait légitime peut porter `read: false` : un porteur du privilège
    `admin.collections.manage` qui n'est ni propriétaire ni bénéficiaire d'un
    partage voit son 404 de visibilité levé par `can_manage_collections`,
    donc reçoit bien la collection, alors que `decide()` — qui ignore ce
    privilège — continue de répondre `False` à la question read. Ce n'est pas
    une incohérence à corriger : `read` répond uniquement « `decide()`
    autoriserait-il un accès classique (propriétaire/partage/public) ? »,
    pas « cette réponse a-t-elle été servie ? ».
    """

    read: bool
    write: bool
    delete: bool
    share: bool


class AttachmentFieldSpec(InputModel):
    """Un champ `attachment` déclaré sur une collection (chantier 4.12) —
    pas une colonne SQL réelle, juste un slot nommé fusionné dans
    GET /collections/{id}/schema (app/collections/schema_json.py)."""

    key: str
    label: str
    # AUD-093 : champ sensible = pièces jointes masquées comme une colonne sensible
    # (collections/sensitive.py::masked_attachment_keys).
    sensitive: bool = False
    # L8 (AUD-071) : nature du média attendu (accept/capture côté shell, familles de types
    # acceptées côté serveur). Absent = champ historique : toute la liste blanche.
    kind: Literal["image", "audio", "video", "file"] | None = None


class FieldDomain(InputModel):
    """ARC-13 : domaine `list` (valeurs admises) ou `range` (bornes incluses)."""

    model_config = ConfigDict(extra="forbid")
    type: Literal["list", "range"]
    values: list[str | int | float] | None = None
    # L8 : libellé affiché par valeur (XLSForm `choices.label`), clé = str(valeur) ; la valeur
    # stockée reste la clé. Réservé au type `list`.
    labels: dict[str, str] | None = None
    min: float | None = None
    max: float | None = None

    @model_validator(mode="after")
    def _shape(self) -> "FieldDomain":
        if self.type == "list":
            if not self.values or self.min is not None or self.max is not None:
                raise ValueError("a list domain needs non-empty values (and no min/max)")
            if self.labels is not None and not set(self.labels) <= {str(v) for v in self.values}:
                raise ValueError("domain labels must be keyed by the listed values")
        else:
            if self.labels is not None:
                raise ValueError("labels are only allowed on a list domain")
            if self.values is not None or (self.min is None and self.max is None):
                raise ValueError("a range domain needs min and/or max (and no values)")
            if self.min is not None and self.max is not None and self.min > self.max:
                raise ValueError("range min must not exceed max")
        return self


class SubtypeItem(InputModel):
    model_config = ConfigDict(extra="forbid")
    value: str | int
    label: str = Field(min_length=1)
    defaults: dict[str, Any] = Field(default_factory=dict)
    domains: dict[str, FieldDomain] = Field(default_factory=dict)


class Subtypes(InputModel):
    """Sous-types d'une collection : une colonne discriminante, et par valeur des défauts
    et des domaines propres (qui l'emportent sur ceux du champ)."""

    model_config = ConfigDict(extra="forbid")
    field: str = Field(min_length=1)
    items: list[SubtypeItem] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_values(self) -> "Subtypes":
        values = [i.value for i in self.items]
        if len(values) != len(set(values)):
            raise ValueError("duplicate subtype value(s)")
        return self


class AttributeRule(InputModel):
    """Règle d'attribut CEL (ARC-14). Les colonnes de la collection sont les variables."""

    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,63}$")
    kind: Literal["calculation", "constraint", "batch"]
    field: str | None = None
    expression: str = Field(min_length=1, max_length=2000)
    message: str = Field(default="", max_length=300)
    mode: Literal["default", "derived"] = "default"

    @model_validator(mode="after")
    def _shape(self) -> "AttributeRule":
        if self.kind == "calculation" and not self.field:
            raise ValueError("a calculation rule needs a target field")
        if self.kind != "calculation" and not self.message:
            raise ValueError("a constraint/batch rule needs a message")
        return self


class CollectionPatch(InputModel):
    title: str | None = None
    description: str | None = Field(default=None, max_length=LONG_TEXT_MAX_LENGTH)
    isPublic: bool | None = None
    editable: bool | None = None
    geometryRequired: bool | None = None
    owsEnabled: bool | None = None
    offlineEnabled: bool | None = None
    attachmentFields: list[AttachmentFieldSpec] | None = None
    sensitiveFields: list[str] | None = None
    # ARC-13 : null explicite (subtypes) = effacer ; fieldDomains {} = effacer tous.
    fieldDomains: dict[str, FieldDomain] | None = None
    subtypes: Subtypes | None = None
    attributeRules: list[AttributeRule] | None = None
    license: str | None = None
    licenseUri: str | None = None
    producer: str | None = None
    contact: str | None = None
    updateFrequency: str | None = None
    lineage: str | None = Field(default=None, max_length=LONG_TEXT_MAX_LENGTH)
    language: str | None = None
    version: str | None = None
    temporalStart: date | None = None
    temporalEnd: date | None = None
    keywords: list[str] | None = Field(default=None, max_length=50)
    inspireTheme: str | None = None

    @field_validator("keywords")
    @classmethod
    def _validate_keywords(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return v
        cleaned = [k.strip() for k in v]
        if any(not k or len(k) > 100 for k in cleaned):
            raise ValueError("keywords must be non-empty strings of at most 100 characters")
        return list(dict.fromkeys(cleaned))  # dédoublonné, ordre conservé

    @field_validator("inspireTheme")
    @classmethod
    def _validate_inspire_theme(cls, v: str | None) -> str | None:
        return validate_inspire_theme_id(v)

    @field_validator("license")
    @classmethod
    def _validate_license(cls, v: str | None) -> str | None:
        return validate_license_id(v)

    @field_validator("licenseUri")
    @classmethod
    def _validate_license_uri(cls, v: str | None) -> str | None:
        # j07-014 : validé à l'écriture seulement (CollectionPatch ne relit pas
        # les valeurs stockées). "" = effacer.
        if v:
            parts = urlsplit(v)
            if parts.scheme not in ("http", "https") or not parts.hostname:
                raise ValueError("licenseUri must be an http(s) URL")
        return v

    @field_validator("contact")
    @classmethod
    def _validate_contact(cls, v: str | None) -> str | None:
        if v and not _EMAIL_RE.fullmatch(v):
            parts = urlsplit(v)
            if parts.scheme not in ("http", "https") or not parts.hostname:
                raise ValueError("contact must be an email address or an http(s) URL")
        return v

    @field_validator("updateFrequency")
    @classmethod
    def _validate_update_frequency(cls, v: str | None) -> str | None:
        return validate_frequency_id(v)

    @field_validator("language")
    @classmethod
    def _validate_language(cls, v: str | None) -> str | None:
        return validate_language_id(v)

    @model_validator(mode="after")
    def _reject_duplicate_attachment_field_keys(self) -> "CollectionPatch":
        # SP-42/F-coeur-contenu-03 : la collision avec une colonne SQL réelle
        # (ou pk_column/tenant_id/geometry_column) nécessite d'introspecter la
        # table backing — un model_validator Pydantic n'a pas accès à la
        # Session, cette partie-là est donc vérifiée dans patch_collection
        # (app/collections/routes.py). Ce validateur-ci ne couvre que ce qui
        # est vérifiable sans DB : deux entrées attachmentFields ne peuvent
        # pas partager la même key, sans quoi GET /collections/{id}/schema
        # exposerait deux champs "attachment" du même nom.
        if self.attachmentFields is None:
            return self
        keys = [f.key for f in self.attachmentFields]
        if len(keys) != len(set(keys)):
            duplicates = sorted({k for k in keys if keys.count(k) > 1})
            raise ValueError(f"duplicate attachmentFields key(s): {', '.join(duplicates)}")
        return self

    @model_validator(mode="after")
    def _reject_duplicate_sensitive_field_names(self) -> "CollectionPatch":
        # GAP-22 : la collision avec une colonne réservée (pk/tenant_id/geometry)
        # ou inexistante nécessite l'introspecteur — vérifiée dans
        # patch_collection (app/collections/routes.py), pas ici.
        if self.sensitiveFields is None:
            return self
        if len(self.sensitiveFields) != len(set(self.sensitiveFields)):
            duplicates = sorted(
                {f for f in self.sensitiveFields if self.sensitiveFields.count(f) > 1}
            )
            raise ValueError(f"duplicate sensitiveFields name(s): {', '.join(duplicates)}")
        return self


class EmptyCollectionColumn(InputModel):
    # 59 = 63 (limite d'identifiant Postgres) - len('ix__tenant_id') marge la
    # plus courte possible côté nom de colonne ; en pratique une colonne
    # inférée par le wizard ne colle jamais à cette limite.
    name: str = Field(min_length=1, max_length=59)
    sqlType: Literal[
        "text",
        "integer",
        "bigint",
        "double precision",
        "boolean",
        "date",
        "timestamptz",
        "text[]",
        "integer[]",
        "bigint[]",
        "double precision[]",
        "boolean[]",
        "date[]",
        "timestamptz[]",
    ]

    @field_validator("name")
    @classmethod
    def _reject_reserved_names(cls, v: str) -> str:
        # Noms déjà utilisés par create_empty_collection dans le DDL généré
        # (id serial PRIMARY KEY, tenant_id text NOT NULL, geom geometry(...))
        # — une collision produirait un DBAPIError Postgres non catché (500)
        # plutôt qu'un 422 propre.
        if is_reserved_column(v):
            raise ValueError(f"column name '{v}' is reserved")
        # NUL/contrôles : refusés par Postgres ou illisibles ; 63 octets = NAMEDATALEN - 1
        # (au-delà Postgres tronque, et deux noms tronqués peuvent collisionner).
        if any(unicodedata.category(c) in ("Cc", "Cs") for c in v):
            raise ValueError("column name must not contain control characters")
        if len(v.encode("utf-8", "surrogatepass")) > 63:
            raise ValueError("column name must not exceed 63 bytes")
        return v


class EmptyCollectionCreate(InputModel):
    title: str = Field(min_length=1)
    columns: list[EmptyCollectionColumn] = Field(default_factory=list)
    geometryType: (
        Literal[
            "Point",
            "MultiPoint",
            "LineString",
            "MultiLineString",
            "Polygon",
            "MultiPolygon",
        ]
        | None
    ) = None
    # Plage des SRID PostGIS (1..SRID_USER_MAXIMUM) : au-delà d'un int32 le DDL cassait en 500.
    srid: int | None = Field(None, ge=1, le=998999)

    @field_validator("title")
    @classmethod
    def _reject_nul_in_title(cls, v: str) -> str:
        if "\x00" in v:
            raise ValueError("title must not contain NUL characters")
        return v

    @model_validator(mode="after")
    def _reject_duplicate_columns(self) -> "EmptyCollectionCreate":
        names = [c.name.lower() for c in self.columns]
        if len(names) != len(set(names)):
            raise ValueError("column names must be unique (case-insensitive)")
        return self
