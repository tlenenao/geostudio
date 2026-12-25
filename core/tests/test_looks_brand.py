# SPDX-License-Identifier: Apache-2.0
"""Marque blanche (T13) : schéma typé, contraste AA, CSS déterministe, refus d'injection."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.looks.brand import BASE, TenantBrand, contrast_failures, render_css, resolve

TOKENS = Path(__file__).resolve().parents[2] / "shell" / "src" / "styles" / "tokens"
_PRIMITIVES = json.loads((TOKENS / "tokens.json").read_text("utf-8"))["primitive"]["color"]

# Palettes du look par défaut (tokens.json du shell) : une marque qui les reprend = le défaut.
GEOSTUDIO_ACCENT = {k: v["$value"] for k, v in _PRIMITIVES["brand"].items()}
GEOSTUDIO_NEUTRAL = {k: v["$value"] for k, v in _PRIMITIVES["neutral"].items()}
# Cobalt (look « Cadastre » du prototype), contrasté sur les neutres par défaut.
COBALT = {
    "100": "#dde5fb",
    "300": "#7aa2f7",
    "400": "#5b8af5",
    "600": "#1d4ed8",
    "700": "#1e3fae",
    "900": "#172554",
}


def brand(**overrides) -> TenantBrand:
    return TenantBrand.model_validate({"accent": COBALT, **overrides})


def test_default_palettes_and_scales_reproduce_the_base_look_exactly():
    doc = TenantBrand.model_validate({"accent": GEOSTUDIO_ACCENT, "neutral": GEOSTUDIO_NEUTRAL})
    assert resolve(doc) == BASE


def test_base_look_matches_shell_resolved_json():
    """Dérive : la copie du cœur est exactement le look `geostudio` résolu par le shell."""
    resolved = json.loads((TOKENS / "build" / "resolved.json").read_text("utf-8"))
    assert BASE == resolved["geostudio"]


def test_brand_overrides_accent_and_shape_tokens():
    r = resolve(brand(radius="sharp", density="compact", motion="brisk", fontUi="plex-sans"))
    light = r["light"]
    assert light["--gs-accent"] == light["--gs-primary"] == light["--gs-focus"] == "#1d4ed8"
    assert r["dark"]["--gs-accent"] == "#5b8af5"
    assert (light["--gs-radius-md"], light["--gs-button-radius"], light["--gs-card-radius"]) == (
        "0px",
        "0px",
        "2px",
    )
    assert light["--gs-control-h"] == "max(var(--gs-touch-min), 2rem * var(--gs-density))"
    assert light["--gs-duration-base"] == "max(0.01ms, 100ms * var(--gs-motion))"
    assert light["--gs-font-ui"].startswith('"IBM Plex Sans"')
    assert set(light) == set(BASE["light"])  # look complet, aucun jeton inventé


def test_uppercase_hex_is_normalised():
    doc = brand(accent={k: v.upper() for k, v in COBALT.items()})
    assert doc.accent.s600 == "#1d4ed8"


@pytest.mark.parametrize(
    "value",
    [
        "red",
        "#fff",
        "#1d4ed8\n",
        "#1d4ed8;}body{background:url(https://evil.example/x)",
        "url(https://evil.example/x)",
        "#1d4ed8 !important",
        "var(--x)",
        "expression(alert(1))",
        "#gggggg",
    ],
)
def test_malicious_or_malformed_colour_is_refused(value):
    with pytest.raises(ValidationError):
        brand(accent={**COBALT, "600": value})


@pytest.mark.parametrize(
    "patch",
    [
        {"radius": "0px;}*{background:url(//evil)"},
        {"fontUi": "Comic Sans MS"},
        {"fontDisplay": 'x";}*{color:red'},
        {"density": "huge"},
        {"motion": 3},
        {"css": "body{}"},  # champ libre : refusé (extra=forbid)
        {"accent": {k: v for k, v in COBALT.items() if k != "900"}},  # palette incomplète
        {"neutral": {k: v for k, v in GEOSTUDIO_NEUTRAL.items() if k != "820"}},
        {"accent": {**COBALT, "950": "#000000"}},  # pas inventé
    ],
)
def test_out_of_contract_values_are_refused(patch):
    with pytest.raises(ValidationError):
        brand(**patch)


def test_insufficient_contrast_is_refused_with_the_failing_pairs():
    pale = {k: "#9fc5ff" for k in COBALT}  # accent pâle sur surfaces claires
    with pytest.raises(ValidationError) as exc:
        brand(accent=pale)
    assert "--gs-accent sur --gs-surface" in str(exc.value)


def test_stored_brand_survives_a_stricter_contrast_list_but_not_a_malformed_colour():
    stored = {"accent": {k: "#9fc5ff" for k in COBALT}}
    assert TenantBrand.from_stored(stored).accent.s600 == "#9fc5ff"
    with pytest.raises(ValidationError):
        TenantBrand.from_stored({"accent": {**COBALT, "600": "red;}*{x:url(//e)"}})


def test_base_look_itself_passes_the_contrast_gate():
    assert contrast_failures(BASE) == []


def test_css_is_deterministic_scoped_and_complete():
    doc = brand(shadow="flat")
    css = render_css("acme", doc)
    assert css == render_css("acme", brand(shadow="flat"))
    assert '[data-look="tenant-acme"] {' in css
    assert '[data-look="tenant-acme"]:not([data-theme="light"])' in css
    assert '[data-look="tenant-acme"][data-theme="dark"]' in css
    assert "--gs-accent: #1d4ed8;" in css and "--gs-shadow-sm: none;" in css
    assert css.count("--gs-ink:") == 3  # clair + 2 blocs sombres (valeur différente)
    assert "url(" not in css and "@import" not in css and "<" not in css


@pytest.mark.parametrize("tenant_id", ['x"]{}*{color:red', "a b", "", "a/b", "é", "x" * 65])
def test_unsafe_tenant_id_is_never_emitted(tenant_id):
    with pytest.raises(ValueError):
        render_css(tenant_id, brand())


def test_tampered_value_is_caught_by_the_output_belt(monkeypatch):
    """Falsification de la ceinture : une constante corrompue ne sort jamais en CSS."""
    from app.looks import brand as mod

    monkeypatch.setitem(mod.FONTS, "archivo", "x;}*{background:url(//evil)}")
    with pytest.raises(ValueError, match="unsafe css value"):
        render_css("acme", brand())


def test_shell_brand_scales_mirror_the_core_tables():
    """L'aperçu en direct de l'éditeur de marque (shell, T14) résout avec les mêmes tables."""
    from app.looks import brand as mod

    shell = json.loads(
        (Path(__file__).resolve().parents[2] / "shell/src/lib/brandScales.json").read_text("utf-8")
    )
    assert shell["radius"] == {k: list(v) for k, v in mod.RADIUS.items()}
    assert shell["shadow"] == {k: {m: list(t) for m, t in v.items()} for k, v in mod.SHADOW.items()}
    assert shell["density"] == {k: list(v) for k, v in mod.DENSITY.items()}
    assert shell["motion"] == {k: list(v) for k, v in mod.MOTION.items()}
    assert shell["fonts"] == mod.FONTS
    assert shell["neutralMap"] == {k: [s[1:] for s in v] for k, v in mod.NEUTRAL_MAP.items()}
    assert shell["accentMap"] == {k: [s[1:] for s in v] for k, v in mod.ACCENT_MAP.items()}
    assert shell["aliases"] == mod.ALIASES


def test_contrast_pairs_mirror_the_token_guard():
    """#351 : une paire vérifiée au build des jetons et omise ici laissait enregistrer une marque
    au bouton principal illisible au survol."""
    from app.looks import brand as mod

    shell = json.loads(
        (Path(__file__).resolve().parents[2] / "shell/scripts/contrast-pairs.json").read_text()
    )
    assert {tuple(p) for p in shell} == set(mod.CONTRAST_PAIRS)
