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
    Tag,
)

_SCALAR_TYPES = {"string", "number", "integer", "boolean"}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _check_props(schema: dict[str, Any]) -> dict[str, Any]:
    if schema.get("type") != "object" or schema.get("additionalProperties") is not False:
        raise ValueError(
            "props must be a JSON Schema with type 'object' and additionalProperties false"
        )
    return schema


def _check_payload(schema: dict[str, Any]) -> dict[str, Any]:
    # Spec C0 § 1.3 : pas de validateur JSON Schema générique (aucune dépendance), donc un
    # sous-ensemble plat que le shell sait valider à la main.
    if set(schema) - {"type", "properties", "required", "additionalProperties"}:
        raise ValueError(
            "payload schema supports only type, properties, required, additionalProperties"
        )
    if schema.get("type") != "object" or schema.get("additionalProperties") is not False:
        raise ValueError("payload schema must have type 'object' and additionalProperties false")
    props = schema.get("properties", {})
    if not isinstance(props, dict):
        raise ValueError("payload properties must be an object")
    for name, prop in props.items():
        if not isinstance(prop, dict) or set(prop) - {"type", "description"}:
            raise ValueError(f"payload property '{name}' supports only type and description")
        # isinstance d'abord : une liste/un dict n'est pas hachable (TypeError, pas 422).
        if not isinstance(prop.get("type"), str) or prop["type"] not in _SCALAR_TYPES:
            raise ValueError(
                f"payload property '{name}' must be string, number, integer or boolean"
            )
    required = schema.get("required", [])
    if (
        not isinstance(required, list)
        or not all(isinstance(r, str) for r in required)
        or not set(required) <= set(props)
    ):
        raise ValueError("payload required must list declared properties")
    return schema


def _unique[T](items: list[T]) -> list[T]:
    keys = [getattr(i, "name", i) for i in items]
    if dups := sorted({str(k) for k in keys if keys.count(k) > 1}):
        raise ValueError(f"duplicate entries: {', '.join(dups)}")
    return items


PropsSchema = Annotated[dict[str, Any], AfterValidator(_check_props)]
PayloadSchema = Annotated[dict[str, Any], AfterValidator(_check_payload)]
NonEmpty = Annotated[str, Field(min_length=1)]
Effect = Literal["writeFeatures", "runJob", "createItem", "openUrl"]


class LocalizedLabel(_Strict):
    fr: NonEmpty
    en: NonEmpty


class DataCapability(_Strict):
    sources: Literal["none", "one", "many"]
    kinds: list[Literal["features", "analytics"]]


class SelectionCapability(_Strict):
    emits: bool
    consumes: bool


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
    domContract: Literal[1]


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
