# SPDX-License-Identifier: Apache-2.0
"""Génère le fragment de configuration dynamique Traefik (provider
fichier) portant la CSP calculée. Gabarit de chaîne plutôt que pyyaml : ce
module tourne en production (worker), et pyyaml n'est aujourd'hui qu'une
dépendance de développement (core/pyproject.toml, [dependency-groups]) —
faire glisser une dépendance nouvelle vers la production pour ce seul
usage n'a pas été jugé justifié (spec SP-48 §2.4). Les origines sont
filtrées par `csp_hosts._origin` (hôte `[a-z0-9.-]`, port valide, AUD-089) et
chaque valeur est émise via `json.dumps` (une chaîne JSON est un scalaire
YAML double-quoté valide) — vérifié par les tests via yaml.safe_load (import
réservé aux tests). Deux middlewares : `csp-dynamic` (avec `frame-ancestors 'self'`)
et `csp-dynamic-sandbox` (routeur `/sandbox/`, frame des extensions isolées, D6).
La CSP de `/embed/` ne passe plus par Traefik (P10/SEC-17) : `customResponseHeaders`
remplacerait le `frame-ancestors` propre au lien que le cœur fournit à nginx
(`app/security/routes.py`)."""

import json

from app.security.service import CspAllowlist

_HEADER_NAMES = {
    "enforce": "Content-Security-Policy",
    "report-only": "Content-Security-Policy-Report-Only",
}


def build_csp_value(allowlist: CspAllowlist, *, frame_ancestors: bool) -> str:
    img = " ".join(sorted({"'self'", "data:", "blob:", *allowlist.img_hosts}))
    connect = " ".join(sorted({"'self'", *allowlist.connect_hosts}))
    # Blocage 3 (spec SP-48 §4) tranché par Tanguy : Option A retenue —
    # script-src s'élargit à l'origine déclarée de chaque extension
    # (Extension.module_url, écriture gardée par
    # Privilege.ADMIN_EXTENSIONS_MANAGE), même patron que connect-src/img-src
    # ci-dessus. Coût marginal quasi nul : extract_extension_hosts() était
    # déjà calculé (§2.2), seul le branchement sur cette directive manquait.
    # Limite de sécurité assumée (spec §4, Option A) : ceci protège contre
    # un hôte non déclaré (une extension compromise servie depuis une autre
    # origine que celle enregistrée), mais NE protège PAS contre un fichier
    # malveillant substitué sur l'origine déclarée elle-même après coup —
    # confiance à la granularité de l'hôte, pas du contenu. Cohérent avec le
    # niveau de confiance déjà accordé à Extension.module_url aujourd'hui
    # (n'importe quel ADMIN_EXTENSIONS_MANAGE peut déjà y pointer vers
    # n'importe quel JS exécuté avec les mêmes droits DOM que le shell) :
    # cette option ne réduit aucune confiance existante, elle empêche
    # seulement qu'un attaquant hors du cercle des administrateurs de
    # l'instance ajoute une origine non voulue par une autre voie.
    script = " ".join(sorted({"'self'", *allowlist.script_hosts}))
    return (
        "default-src 'self'; "
        f"script-src {script}; "
        "style-src 'self' 'unsafe-inline'; "
        f"connect-src {connect}; "
        f"img-src {img}; "
        "worker-src 'self' blob:; "
        "base-uri 'none'; "
        "form-action 'self'; "
        + ("frame-ancestors 'self'; " if frame_ancestors else "")
        + "object-src 'none'"
    )


def _build_sandbox_csp(allowlist: CspAllowlist, shell_origin: str) -> str:
    """D6 : CSP de /sandbox/ (document des extensions isolées, origine opaque). Origines
    explicites : `'self'` n'y est pas fiable. Pas de frame-ancestors : la sandbox est aussi
    cadrée par /embed/ chez un tiers (frame-ancestors vérifie TOUS les ancêtres, `'self'`
    casserait l'embed). `sandbox allow-scripts` force l'origine opaque même hors iframe (ignoré
    en report-only). La CSP propre à chaque extension (ses seuls hôtes) est posée par
    bridge.js en meta ; celle-ci en est l'enveloppe (union des extensions isolées)."""
    script = " ".join(sorted({shell_origin, *allowlist.sandbox_script_hosts}))
    connect = " ".join(sorted(allowlist.sandbox_connect_hosts)) or "'none'"
    img = " ".join(["data:", "blob:", *sorted(allowlist.sandbox_img_hosts)])
    return (
        "default-src 'none'; "
        f"script-src {script}; "
        "style-src 'unsafe-inline'; "
        f"connect-src {connect}; "
        f"img-src {img}; "
        "font-src data:; base-uri 'none'; form-action 'none'; object-src 'none'; "
        "sandbox allow-scripts"
    )


_TLS12_AEAD_SUITES = (
    "TLS_ECDHE_ECDSA_WITH_AES_256_GCM_SHA384",
    "TLS_ECDHE_RSA_WITH_AES_256_GCM_SHA384",
    "TLS_ECDHE_ECDSA_WITH_AES_128_GCM_SHA256",
    "TLS_ECDHE_RSA_WITH_AES_128_GCM_SHA256",
    "TLS_ECDHE_ECDSA_WITH_CHACHA20_POLY1305_SHA256",
    "TLS_ECDHE_RSA_WITH_CHACHA20_POLY1305_SHA256",
)


def render_dynamic_conf(allowlist: CspAllowlist, *, mode: str, shell_origin: str) -> str:
    if mode not in _HEADER_NAMES:
        raise ValueError(f"mode CSP inconnu : {mode!r} (attendu enforce|report-only)")
    header = json.dumps(_HEADER_NAMES[mode])
    values = {
        "csp-dynamic": build_csp_value(allowlist, frame_ancestors=True),
        "csp-dynamic-sandbox": _build_sandbox_csp(allowlist, shell_origin),
    }
    lines = ["http:", "  middlewares:"]
    for name, csp in values.items():
        value = json.dumps(csp)
        lines += [
            f"    {name}:",
            "      headers:",
            "        customResponseHeaders:",
            f"          {header}: {value}",
        ]
    # REV-434 : options TLS par défaut de toute l'entrée (seul le provider fichier peut les
    # poser). TLS 1.2 minimum ; en 1.2, ECDHE + AEAD seulement (TLS 1.3 n'a que des AEAD).
    lines += ["tls:", "  options:", "    default:", "      minVersion: VersionTLS12"]
    lines += ["      cipherSuites:", *(f"        - {suite}" for suite in _TLS12_AEAD_SUITES)]
    return "\n".join(lines) + "\n"
