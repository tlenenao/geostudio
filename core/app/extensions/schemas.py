# SPDX-License-Identifier: Apache-2.0
import base64
import binascii
import re
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from app.input_model import InputModel
from app.settings import get_settings

# Grammaire des custom elements (tiret obligatoire) ; module chargé via
# import() dans le shell : https uniquement (j08-008).
Tag = Annotated[str, Field(min_length=1, pattern=r"^[a-z][a-z0-9._]*-[a-z0-9._-]*$")]
ModuleUrl = Annotated[str, Field(min_length=1, pattern=r"^https://[^\s]+$")]
Label = Annotated[str, Field(min_length=1)]
# AUD-109 : origine https seule (pas de chemin, pas de joker) injectée dans la CSP ;
# SRI (sha256/384/512 en base64) vérifié par le navigateur avant exécution du module.
Origin = Annotated[str, Field(max_length=253, pattern=r"^https://[a-z0-9.-]+(:[0-9]{1,5})?$")]
_SRI_DIGEST_BYTES = {"sha256": 32, "sha384": 48, "sha512": 64}
_SRI_PATTERN = r"^sha(256|384|512)-[A-Za-z0-9+/]+={0,2}$"


def _check_sri_digest(value: str) -> str:
    # Revue T13 : un SRI de longueur invalide est ignoré par le navigateur, qui charge alors le
    # module sans vérification ; l'empreinte décodée doit avoir la taille de son algorithme.
    algo, _, digest = value.partition("-")
    if len(digest) % 4:
        # Revue T14 m6 : la valeur est transmise telle quelle au navigateur ; on refuse plutôt
        # que de normaliser une forme dont l'acceptation par tous les navigateurs n'est pas prouvée.
        raise ValueError("integrity digest must be padded base64 ('=' padding expected)")
    try:
        raw = base64.b64decode(digest, validate=True)
    except binascii.Error as exc:
        raise ValueError("integrity digest is not valid base64") from exc
    if len(raw) != _SRI_DIGEST_BYTES[algo]:
        raise ValueError(f"integrity digest must be {_SRI_DIGEST_BYTES[algo]} bytes for {algo}")
    return value


def is_valid_integrity(value: str | None) -> bool:
    """Revue T14 m5 : une valeur héritée (enregistrée avant la vérification de longueur) peut être
    invalide ; le navigateur l'ignore et charge le module sans vérification."""
    if not value or not re.fullmatch(_SRI_PATTERN, value):
        return False
    try:
        _check_sri_digest(value)
    except ValueError:
        return False
    return True


Integrity = Annotated[
    str,
    Field(max_length=200, pattern=_SRI_PATTERN),
    AfterValidator(_check_sri_digest),
]
# AUD-110 : version du contrat DOM du SDK (préversion, D5). v1 gelée (ADR 0031) ; v2 (P08) ajoute
# la sélection et les payloads typés, déclarés par `capabilities`. Au-delà : refusé.
SdkVersion = Literal[1, 2]

_SCALAR_TYPES = {"string", "number", "integer", "boolean"}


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


PayloadSchema = Annotated[dict[str, Any], AfterValidator(_check_payload)]


class SelectionCapability(BaseModel):
    model_config = ConfigDict(extra="forbid")
    emits: bool
    consumes: bool


class ExtensionCapabilities(BaseModel):
    """P08 : capacités du contrat DOM v2 (ADR 0042 § 8), absentes du contrat v1 gelé."""

    model_config = ConfigDict(extra="forbid")
    selection: SelectionCapability | None = None
    # Payload typé par nom d'événement / d'action déclaré ; non listé = payload libre (comme v1).
    eventPayloads: dict[str, PayloadSchema] = Field(default_factory=dict)
    actionPayloads: dict[str, PayloadSchema] = Field(default_factory=dict)


def capability_errors(
    sdk_version: int | None,
    events: list[str] | None,
    actions: list[str] | None,
    capabilities: dict[str, Any] | None,
) -> str | None:
    """Cohérence des capacités v2 avec le contrat et les noms déclarés (création, modification)."""
    if not capabilities:
        return None
    if sdk_version != 2:
        return "capabilities require sdkVersion 2 (DOM contract v1 is frozen)"
    for key, names in (("eventPayloads", events), ("actionPayloads", actions)):
        if extra := sorted(set(capabilities.get(key) or {}) - set(names or [])):
            return f"{key} declares undeclared names: {', '.join(extra)}"
    return None


# D6 / SEC-09 : mode d'exécution du widget. `trusted` (même realm JS que le shell, jeton compris)
# n'est accordé que si l'origine du module figure dans l'allowlist de l'OPÉRATEUR.
Isolation = Literal["sandbox", "trusted"]


def trusted_extension_origins() -> frozenset[str]:
    # Liste déjà validée et normalisée au démarrage (Settings._https_origins).
    raw = get_settings().core_extensions_trusted_origins
    return frozenset(o for o in raw.split(",") if o)


def module_origin(module_url: str) -> str:
    parts = urlsplit(module_url)
    return f"{parts.scheme}://{parts.netloc}".lower()


def effective_isolation(ext: Any) -> Isolation:
    """Confiance retirée par l'opérateur = sandbox immédiatement, sans réécriture en base."""
    if ext.isolation == "trusted" and module_origin(ext.module_url) in trusted_extension_origins():
        return "trusted"
    return "sandbox"


_DEFAULT_TYPES: dict[str, tuple[type, ...]] = {
    "string": (str,),
    "number": (int, float),
    "boolean": (bool,),
    "dataSource": (str,),
}


class ExtensionProp(InputModel):
    name: str
    type: Literal["string", "number", "boolean", "dataSource"]
    label: str
    default: object = None

    @model_validator(mode="after")
    def _default_matches_type(self) -> "ExtensionProp":
        # Revue T10 m1 : un défaut mal typé pré-remplirait au builder une prop refusée en 422.
        bad_bool = isinstance(self.default, bool) and self.type != "boolean"
        if self.default is not None and (
            bad_bool or not isinstance(self.default, _DEFAULT_TYPES[self.type])
        ):
            raise ValueError(f"default of prop '{self.name}' must be of type {self.type}")
        return self


def _unique_prop_names(props: list[ExtensionProp] | None) -> list[ExtensionProp] | None:
    # Revue T10 m2 : deux descripteurs de même nom, le dernier imposerait son type en silence.
    names = [p.name for p in props or []]
    if dups := sorted({n for n in names if names.count(n) > 1}):
        raise ValueError(f"duplicate prop names: {', '.join(dups)}")
    return props


PropList = Annotated[list[ExtensionProp], AfterValidator(_unique_prop_names)]


class ExtensionPermissions(InputModel):
    collections: list[str] | Literal["all"] = "all"


class ExtensionSize(InputModel):
    w: int = Field(gt=0)
    h: int = Field(gt=0)


class ExtensionCreate(InputModel):
    id: str = Field(min_length=1, max_length=100)
    tag: Tag
    label: Label
    moduleUrl: ModuleUrl
    props: PropList = []
    events: list[str] | None = None
    actions: list[str] | None = None
    defaultSize: ExtensionSize
    permissions: ExtensionPermissions = ExtensionPermissions()
    sdkVersion: SdkVersion = 1
    # SEC-09 (v0.4) : SRI obligatoire tant que les widgets tiers ne sont pas isolés
    # (sandbox iframe, v0.6).
    integrity: Integrity
    connectHosts: list[Origin] = Field(default_factory=list, max_length=20)
    imgHosts: list[Origin] = Field(default_factory=list, max_length=20)
    isolation: Isolation = "sandbox"
    capabilities: ExtensionCapabilities | None = None

    @model_validator(mode="after")
    def _capabilities_match_contract(self) -> "ExtensionCreate":
        caps = self.capabilities.model_dump() if self.capabilities else None
        if error := capability_errors(self.sdkVersion, self.events, self.actions, caps):
            raise ValueError(error)
        return self


class ExtensionPatch(InputModel):
    tag: Tag | None = None
    label: Label | None = None
    moduleUrl: ModuleUrl | None = None
    props: PropList | None = None
    events: list[str] | None = None
    actions: list[str] | None = None
    defaultSize: ExtensionSize | None = None
    permissions: ExtensionPermissions | None = None
    sdkVersion: SdkVersion | None = None
    integrity: Integrity | None = None
    connectHosts: list[Origin] | None = Field(default=None, max_length=20)
    imgHosts: list[Origin] | None = Field(default=None, max_length=20)
    isolation: Isolation | None = None
    # null = retrait des capacités v2 (retour possible au contrat v1).
    capabilities: ExtensionCapabilities | None = None
    enabled: bool | None = None
    # ADR 0043 § 2 : utilisable par `compose_ui` (liste blanche du tenant, faux par défaut).
    composable: bool | None = None

    @field_validator("integrity", mode="before")
    @classmethod
    def _integrity_cannot_be_cleared(cls, value: object) -> object:
        # SEC-09 : `null` explicite retirerait le SRI d'une extension enregistrée.
        if value is None:
            raise ValueError("integrity cannot be removed (SEC-09)")
        return value
