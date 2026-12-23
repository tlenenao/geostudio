# SPDX-License-Identifier: Apache-2.0
"""Manifeste de composant v2 (ADR 0042 § 1) : une seule description machine de chaque widget.

Les champs du runtime `webComponent` réutilisent les types annotés d'`ExtensionCreate`
(jamais redéfinis) ; la génération des natifs et l'adaptateur v1 vivent dans `app.configs`
(couches lint-imports, spec C0 § 1.1).
"""

from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.extensions.schemas import (
    ExtensionPermissions,
    ExtensionSize,
    Integrity,
    Isolation,
    ModuleUrl,
    Origin,
    PayloadSchema,
    SdkVersion,
    SelectionCapability,
    Tag,
)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _check_props(schema: dict[str, Any]) -> dict[str, Any]:
    if schema.get("type") != "object" or schema.get("additionalProperties") is not False:
        raise ValueError(
            "props must be a JSON Schema with type 'object' and additionalProperties false"
        )
    return schema


def _unique[T](items: list[T]) -> list[T]:
    keys = [getattr(i, "name", i) for i in items]
    if dups := sorted({str(k) for k in keys if keys.count(k) > 1}):
        raise ValueError(f"duplicate entries: {', '.join(dups)}")
    return items


PropsSchema = Annotated[dict[str, Any], AfterValidator(_check_props)]
NonEmpty = Annotated[str, Field(min_length=1)]
Effect = Literal["writeFeatures", "runJob", "createItem", "openUrl"]


class LocalizedLabel(_Strict):
    fr: NonEmpty
    en: NonEmpty


class DataCapability(_Strict):
    sources: Literal["none", "one", "many"]
    kinds: list[Literal["features", "analytics"]]


class NamedMessage(_Strict):
    name: NonEmpty
    payload: PayloadSchema | None = None


class VariablesCapability(_Strict):
    writes: bool


class Capabilities(_Strict):
    data: DataCapability
    selection: SelectionCapability
    events: Annotated[list[NamedMessage], AfterValidator(_unique)]
    actions: Annotated[list[NamedMessage], AfterValidator(_unique)]
    variables: VariablesCapability
    effects: Annotated[list[Effect], AfterValidator(_unique)]


class Rendering(_Strict):
    minSize: ExtensionSize
    printable: bool
    offline: bool


class A11y(_Strict):
    role: NonEmpty
    labelProp: str | None
    keyboard: bool


class BuiltinRuntime(_Strict):
    kind: Literal["builtin"]


class WebComponentRuntime(_Strict):
    kind: Literal["webComponent"]
    tag: Tag
    moduleUrl: ModuleUrl
    # Requis mais nullable (spec C0 § 2) : null = ligne héritée sans SRI vérifiable.
    integrity: Integrity | None
    isolation: Isolation
    connectHosts: list[Origin] = Field(max_length=20)
    imgHosts: list[Origin] = Field(max_length=20)
    permissions: ExtensionPermissions
    domContract: SdkVersion


class ComponentManifest(_Strict):
    manifestVersion: Literal[2]
    id: str = Field(min_length=1, max_length=100)
    version: str = Field(pattern=r"^\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?$")
    label: LocalizedLabel
    props: PropsSchema
    defaultSize: ExtensionSize
    capabilities: Capabilities
    rendering: Rendering
    a11y: A11y
    runtime: BuiltinRuntime | WebComponentRuntime = Field(discriminator="kind")
