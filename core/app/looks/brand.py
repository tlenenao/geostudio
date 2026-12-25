# SPDX-License-Identifier: Apache-2.0
"""Marque blanche par tenant (refonte UI, T13) : schéma, résolution, contraste, CSS statique.

Une marque est un SOUS-ENSEMBLE TYPÉ du contrat de look (étude d'abstraction §5, option B) :
palettes hexadécimales complètes, enums de forme, polices d'une liste blanche. Aucune chaîne
libre n'atteint le CSS : chaque valeur émise est soit un `#rrggbb` validé, soit une constante de
ce module (protection contre l'injection CSS, étude §8.13 — `background: url()` exfiltrerait).

La résolution part du look par défaut `geostudio` résolu (`base_look.json`, copie de
`resolved.json` du générateur de jetons du shell) et n'écrase que les jetons sémantiques que la
marque pilote. Le CSS émis est un look complet `[data-look="tenant-<id>"]` (les sélecteurs de
look sont mutuellement exclusifs : un look partiel perdrait les jetons du look par défaut).
"""

import hashlib
import json
import re
from pathlib import Path
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationInfo,
    model_validator,
)

Mode = Literal["light", "dark"]
Resolved = dict[str, dict[str, str]]

# Copie du look `geostudio` de shell/src/styles/tokens/build/resolved.json (le cœur ne lit pas
# l'arbre du shell à l'exécution) ; test_looks_brand.py garde la parité exacte.
BASE: Resolved = json.loads((Path(__file__).parent / "base_look.json").read_text("utf-8"))


def _lower(v: str) -> str:
    return v.lower()


# Rust regex (pydantic-core) : `$` = fin de texte stricte, un « \n » final est refusé.
HexColor = Annotated[
    str,
    StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$", min_length=7, max_length=7),
    AfterValidator(_lower),
]


class AccentPalette(BaseModel):
    """Palette d'accent complète (primitive `brand` du contrat)."""

    model_config = ConfigDict(extra="forbid")
    s100: HexColor = Field(alias="100")
    s300: HexColor = Field(alias="300")
    s400: HexColor = Field(alias="400")
    s600: HexColor = Field(alias="600")
    s700: HexColor = Field(alias="700")
    s900: HexColor = Field(alias="900")


class NeutralPalette(BaseModel):
    """Palette neutre complète (primitive `neutral`) : surfaces, encres, filets."""

    model_config = ConfigDict(extra="forbid")
    s0: HexColor = Field(alias="0")
    s25: HexColor = Field(alias="25")
    s50: HexColor = Field(alias="50")
    s75: HexColor = Field(alias="75")
    s100: HexColor = Field(alias="100")
    s150: HexColor = Field(alias="150")
    s200: HexColor = Field(alias="200")
    s300: HexColor = Field(alias="300")
    s400: HexColor = Field(alias="400")
    s500: HexColor = Field(alias="500")
    s550: HexColor = Field(alias="550")
    s600: HexColor = Field(alias="600")
    s700: HexColor = Field(alias="700")
    s800: HexColor = Field(alias="800")
    s820: HexColor = Field(alias="820")
    s840: HexColor = Field(alias="840")
    s860: HexColor = Field(alias="860")
    s900: HexColor = Field(alias="900")
    s950: HexColor = Field(alias="950")
    s1000: HexColor = Field(alias="1000")


# --- Tables constantes : seule source des valeurs non colorimétriques émises ---------------

RADIUS: dict[str, tuple[str, str, str]] = {  # sm, md, lg
    "sharp": ("0px", "0px", "2px"),
    "standard": ("2px", "4px", "8px"),
    "rounded": ("8px", "12px", "24px"),
}
SHADOW: dict[str, dict[Mode, tuple[str, str, str]]] = {  # sm, md, lg
    "flat": {"light": ("none", "none", "none"), "dark": ("none", "none", "none")},
    "standard": {
        "light": (
            "0 1px 2px rgba(14, 26, 32, 0.08)",
            "0 4px 12px rgba(14, 26, 32, 0.12)",
            "0 12px 32px rgba(14, 26, 32, 0.18)",
        ),
        "dark": (
            "0 1px 2px rgba(0, 0, 0, 0.4)",
            "0 4px 12px rgba(0, 0, 0, 0.5)",
            "0 12px 32px rgba(0, 0, 0, 0.6)",
        ),
    },
    "pronounced": {
        "light": (
            "0 2px 6px rgba(14, 26, 32, 0.12)",
            "0 8px 24px rgba(14, 26, 32, 0.16)",
            "0 24px 56px rgba(14, 26, 32, 0.24)",
        ),
        "dark": (
            "0 2px 6px rgba(0, 0, 0, 0.5)",
            "0 8px 24px rgba(0, 0, 0, 0.6)",
            "0 24px 56px rgba(0, 0, 0, 0.7)",
        ),
    },
}
DENSITY: dict[str, tuple[str, str, str, str]] = {  # control-h, control-px, gap, panel-pad
    "compact": ("2rem", "0.75rem", "0.5rem", "0.75rem"),
    "standard": ("2.25rem", "1rem", "0.75rem", "1rem"),
    "spacious": ("2.75rem", "1.25rem", "1rem", "1.5rem"),
}
_EASE_STANDARD = "cubic-bezier(0.2, 0, 0, 1)"
_EASE_SNAP = "cubic-bezier(0.5, 0, 0.1, 1)"
_EASE_SPRING = (
    "linear(0, 0.009, 0.035 2.1%, 0.141 4.4%, 0.281 6.7%, 0.723 12.9%, 0.938 16.7%, "
    "1.017 19.4%, 1.077 22.4%, 1.1 25.2%, 1.099 28.4%, 1.042 34.7%, 1.008 39.3%, "
    "0.991 44.8%, 0.992 53.2%, 1.001 64%, 1)"
)
MOTION: dict[str, tuple[str, str, str, str, str]] = {  # fast, base, slow, standard, emphasized
    "brisk": ("60ms", "100ms", "160ms", _EASE_SNAP, _EASE_SNAP),
    "standard": ("120ms", "160ms", "240ms", _EASE_STANDARD, "cubic-bezier(0.3, 0, 0, 1)"),
    "gentle": ("120ms", "240ms", "420ms", _EASE_STANDARD, _EASE_SPRING),
}
FONTS: dict[str, str] = {
    "archivo": '"Archivo Variable", "Helvetica Neue", Arial, sans-serif',
    "plex-sans": '"IBM Plex Sans", "Ubuntu Sans", "Helvetica Neue", Arial, sans-serif',
    "plex-mono": '"IBM Plex Mono", "Ubuntu Mono", "DejaVu Sans Mono", monospace',
    "system-sans": 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif',
    "system-serif": 'Georgia, "Times New Roman", "DejaVu Serif", serif',
    "system-rounded": 'ui-rounded, "Nunito", "Ubuntu", system-ui, sans-serif',
}

RadiusScale = Literal["sharp", "standard", "rounded"]
ShadowScale = Literal["flat", "standard", "pronounced"]
DensityScale = Literal["compact", "standard", "spacious"]
MotionScale = Literal["brisk", "standard", "gentle"]
FontKey = Literal[
    "archivo", "plex-sans", "plex-mono", "system-sans", "system-serif", "system-rounded"
]

# jeton sémantique -> pas de la palette (clair, sombre) ; reflet de tokens.json du shell.
NEUTRAL_MAP: dict[str, tuple[str, str]] = {
    "background": ("s50", "s1000"),
    "surface": ("s25", "s900"),
    "raised": ("s0", "s840"),
    "sunken": ("s100", "s860"),
    "ink": ("s950", "s75"),
    "ink-2": ("s700", "s300"),
    "ink-3": ("s600", "s400"),
    "rule": ("s200", "s800"),
    "rule-2": ("s150", "s820"),
    "control": ("s500", "s550"),
    "on-accent": ("s0", "s1000"),
    "scrim": ("s950", "s950"),
    "on-danger": ("s0", "s1000"),
}
ACCENT_MAP: dict[str, tuple[str, str]] = {
    "accent": ("s600", "s400"),
    "accent-soft": ("s100", "s900"),
    "accent-ink": ("s700", "s300"),
}
# alias générés (contrat partagé avec le Theme des apps, couche composant)
ALIASES: dict[str, str] = {
    "primary": "accent",
    "focus": "accent",
    "text": "ink",
    "muted": "ink-3",
    "border": "rule",
    "field-bg": "raised",
}

_SURFACES = ("background", "surface", "raised", "sunken")
# Miroir de shell/scripts/contrast-pairs.json (garde G1, parité testée) : (texte, fond, ratio).
CONTRAST_PAIRS: tuple[tuple[str, str, float], ...] = (
    *((fg, bg, 4.5) for fg in ("ink", "ink-2", "ink-3", "accent", "danger") for bg in _SURFACES),
    *(("ink-3", f"{t}-soft", 4.5) for t in ("accent", "warn", "danger", "ok", "ai")),
    *(("warn", bg, 4.5) for bg in (*_SURFACES, "accent-soft", "warn-soft")),
    ("accent-ink", "accent-soft", 4.5),
    ("on-accent", "accent", 4.5),
    ("on-accent", "accent-ink", 4.5),  # survol du bouton principal
    ("on-danger", "danger", 4.5),
    ("ok", "ok-soft", 4.5),
    ("danger", "danger-soft", 4.5),
    ("ai", "ai-soft", 4.5),
    *(("control", bg, 3.0) for bg in _SURFACES),
    ("focus", "background", 3.0),
    ("focus", "surface", 3.0),
)


def _luminance(hex_color: str) -> float:
    def channel(i: int) -> float:
        c = int(hex_color[i : i + 2], 16) / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * channel(1) + 0.7152 * channel(3) + 0.0722 * channel(5)


def contrast_ratio(a: str, b: str) -> float:
    hi, lo = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def contrast_failures(resolved: Resolved) -> list[str]:
    out = []
    for mode, values in resolved.items():
        for fg, bg, minimum in CONTRAST_PAIRS:
            r = contrast_ratio(values[f"--gs-{fg}"], values[f"--gs-{bg}"])
            if r < minimum:
                out.append(f"{mode} : --gs-{fg} sur --gs-{bg} = {r:.2f}:1 (< {minimum})")
    return out


class TenantBrand(BaseModel):
    """Document déclaratif de marque d'un tenant (sous-ensemble typé du contrat de look)."""

    model_config = ConfigDict(extra="forbid")
    accent: AccentPalette
    neutral: NeutralPalette | None = None
    radius: RadiusScale = "standard"
    shadow: ShadowScale = "standard"
    density: DensityScale = "standard"
    motion: MotionScale = "standard"
    fontUi: FontKey = "archivo"
    fontDisplay: FontKey = "archivo"

    @model_validator(mode="after")
    def _wcag_aa(self, info: ValidationInfo) -> "TenantBrand":
        # Une marque déjà enregistrée reste servie quand la liste de paires se durcit
        # (v0.6.1 -> suivante) : le contraste se juge à l'écriture, la structure toujours.
        if info.context and info.context.get("stored"):
            return self
        failures = contrast_failures(resolve(self))
        if failures:
            raise ValueError("contraste WCAG AA insuffisant : " + " ; ".join(failures))
        return self

    @classmethod
    def from_stored(cls, document: object) -> "TenantBrand":
        return cls.model_validate(document, context={"stored": True})


def resolve(brand: TenantBrand) -> Resolved:
    out: Resolved = {}
    modes: tuple[Mode, Mode] = ("light", "dark")
    for i, mode in enumerate(modes):
        v = dict(BASE[mode])

        def put(name: str, value: str, v: dict[str, str] = v) -> None:
            v[f"--gs-{name}"] = value

        for palette, mapping in ((brand.accent, ACCENT_MAP), (brand.neutral, NEUTRAL_MAP)):
            if palette is not None:
                for name, steps in mapping.items():
                    put(name, getattr(palette, steps[i]))
        for alias, target in ALIASES.items():
            put(alias, v[f"--gs-{target}"])
        sm, md, lg = RADIUS[brand.radius]
        for name, value in (("radius-sm", sm), ("radius-md", md), ("radius-lg", lg)):
            put(name, value)
        for name in ("button-radius", "field-radius"):
            put(name, md)
        for name in ("card-radius", "dialog-radius"):
            put(name, lg)
        ssm, smd, slg = SHADOW[brand.shadow][mode]
        for name, value in (("shadow-sm", ssm), ("shadow-md", smd), ("shadow-lg", slg)):
            put(name, value)
        put("card-shadow", ssm)
        put("dialog-shadow", slg)
        h, px, gap, pad = DENSITY[brand.density]
        put("control-h", f"max(var(--gs-touch-min), {h} * var(--gs-density))")
        put("control-px", f"calc({px} * var(--gs-density))")
        put("gap", f"calc({gap} * var(--gs-density))")
        put("panel-pad", f"calc({pad} * var(--gs-density))")
        fast, base, slow, ease, emphasized = MOTION[brand.motion]
        for name, value in (("fast", fast), ("base", base), ("slow", slow)):
            put(f"duration-{name}", f"max(0.01ms, {value} * var(--gs-motion))")
        put("ease-standard", ease)
        put("ease-emphasized", emphasized)
        put("font-ui", FONTS[brand.fontUi])
        put("font-display", FONTS[brand.fontDisplay])
        out[mode] = v
    return out


# Ceinture après les bretelles : les valeurs émises viennent des tables ci-dessus ou d'un hex
# validé ; on refuse quand même tout caractère qui permettrait de sortir d'une déclaration.
_SAFE_VALUE = re.compile(r'[#0-9A-Za-z .,%()"*+\-]+\Z')
_SAFE_TENANT_ID = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")


def is_safe_tenant_id(tenant_id: str) -> bool:
    return _SAFE_TENANT_ID.match(tenant_id) is not None


def render_css(tenant_id: str, brand: TenantBrand) -> str:
    """CSS déterministe du look `tenant-<id>` : clair, sombre système, sombre explicite."""
    if not is_safe_tenant_id(tenant_id):
        raise ValueError("unsafe tenant id")
    resolved = resolve(brand)
    for values in resolved.values():
        for name, value in values.items():
            if not _SAFE_VALUE.match(value) or "url(" in value.lower():
                raise ValueError(f"unsafe css value for {name}")
    light, dark = resolved["light"], resolved["dark"]
    dark_only = {k: v for k, v in dark.items() if light[k] != v}

    def decls(values: dict[str, str], pad: str) -> str:
        return "\n".join(f"{pad}{k}: {v};" for k, v in values.items())

    sel = f'[data-look="tenant-{tenant_id}"]'
    return (
        "/* GÉNÉRÉ par le cœur GeoStudio (marque blanche du tenant) — ne pas éditer */\n"
        f"{sel} {{\n  color-scheme: light;\n{decls(light, '  ')}\n}}\n\n"
        "@media (prefers-color-scheme: dark) {\n"
        f'  {sel}:not([data-theme="light"]) {{\n    color-scheme: dark;\n'
        f"{decls(dark_only, '    ')}\n  }}\n}}\n\n"
        f'{sel}[data-theme="dark"] {{\n  color-scheme: dark;\n{decls(dark_only, "  ")}\n}}\n'
    )


def css_etag(css: str) -> str:
    return '"' + hashlib.sha256(css.encode("utf-8")).hexdigest()[:32] + '"'
