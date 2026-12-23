# SPDX-License-Identifier: Apache-2.0
"""Références générées (QDC-15, V12) : variables d'environnement, op de pipeline, CEL,
privilèges par route (REV-428).

  PYTHONPATH=. uv run python scripts/gen_reference_docs.py --write   # régénère docs/reference/
  PYTHONPATH=. uv run python scripts/gen_reference_docs.py --check   # 1 si un fichier est périmé

Le catalogue MCP reste `docs/guides/mcp-outils.md` (`gen_mcp_catalog.py`)."""

import json
import re
import sys
import types
import typing
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "docs" / "reference"
BANNER = (
    "> Fichier **généré** par `core/scripts/gen_reference_docs.py` — ne pas l'éditer ; "
    "`core/tests/test_reference_docs.py` échoue s'il est périmé.\n\n"
)
_SECRET_RE = re.compile(r"secret|password|passphrase|(^|_)(token|key)$|api_key|access_key", re.I)

CEL_EXAMPLES: dict[str, list[tuple[str, str]]] = {
    "visibleWhen": [
        ('vars.mode == "edition"', "visible seulement en mode édition"),
        ('user.name != ""', "visible pour un utilisateur connecté"),
    ],
    "binding": [('"Bonjour " + user.name', "texte dynamique")],
    "computedColumn": [
        ("record.population / record.surface", "densité"),
        ('record.severite >= 4 ? "grave" : "mineur"', "classe"),
    ],
    "actionCondition": [("record.severite >= 4 && vars.alertes", "action conditionnelle")],
}


def _cell(text: object) -> str:
    return " ".join(str(text).split()).replace("|", "\\|")


def _type_name(annotation: object) -> str:
    # `Optional[X]` se nomme `Optional` jusqu'en 3.13 et `Union` en 3.14 : rendu unique `X | None`.
    if typing.get_origin(annotation) is typing.Annotated:
        return _type_name(typing.get_args(annotation)[0])
    if typing.get_origin(annotation) in (typing.Union, types.UnionType):
        return " | ".join(
            "None" if a is type(None) else _type_name(a) for a in typing.get_args(annotation)
        )
    return getattr(annotation, "__name__", None) or str(annotation).replace("typing.", "")


def _env_comments() -> dict[str, str]:
    """Commentaire collé immédiatement au-dessus de chaque `VAR=` de .env.example (bloc contigu
    de lignes `#`, sans ligne vide ni autre variable entre les deux)."""
    out: dict[str, str] = {}
    block: list[str] = []
    for line in (REPO / ".env.example").read_text(encoding="utf-8").splitlines():
        m = re.match(r"^#? ?([A-Z][A-Z0-9_]*)=\S*$", line)
        if m:
            out.setdefault(m.group(1), " ".join(block))
            block = []
        elif line.startswith("#"):
            text = line.lstrip("# ").strip()
            if text and not text.startswith("───"):
                block.append(text)
        else:
            block = []
    return out


def render_env() -> str:
    from app.settings import Settings

    comments = _env_comments()
    rows = []
    for name, f in sorted(Settings.model_fields.items()):
        var = name.upper()
        if _SECRET_RE.search(name):
            default = "(secret, jamais documenté)"
        else:
            default = "" if f.default is None else str(f.default)
        desc = f.description or comments.get(var) or "(non documentée)"
        rows.append(
            f"| `{var}` | `{_cell(_type_name(f.annotation))}` | `{_cell(default)}` "
            f"| {_cell(desc)} |"
        )
    return (
        "# Référence des variables d'environnement\n\n"
        + BANNER
        + "Source : `core/app/settings.py` (types, défauts) et `.env.example` (descriptions). "
        "Toute variable est validée au démarrage du cœur et du worker. Les valeurs secrètes "
        "n'ont pas de défaut documenté.\n\n"
        "| Variable | Type | Défaut | Description |\n|---|---|---|---|\n" + "\n".join(rows) + "\n"
    )


def render_ops() -> str:
    from app.pipelines.ops.contracts import ESSENTIAL_OPS, OPERATIONS, OPTIONAL_DRIVERS

    sections = []
    for kind, title in (
        ("reader", "Lecteurs"),
        ("transform", "Transformations"),
        ("writer", "Écritures"),
    ):
        rows = []
        for op in sorted(o for o, c in OPERATIONS.items() if c.kind == kind):
            c = OPERATIONS[op]
            schema = c.params_schema.model_json_schema()
            desc = (schema.get("description") or "").split("\n\n")[0]
            required = set(schema.get("required", []))
            params = ", ".join(
                f"`{p}`{'*' if p in required else ''}" for p in schema.get("properties", {})
            )
            flags = [
                m
                for m, on in (
                    ("essentielle", op in ESSENTIAL_OPS),
                    ("pilote optionnel (extra « connectors »)", op in OPTIONAL_DRIVERS),
                    ("conditionnelle (capacité d'instance)", c.enabled_when is not None),
                    ("expérimentale", c.experimental),
                )
                if on
            ]
            rows.append(f"| `{op}` | {_cell(desc)} | {params} | {', '.join(flags)} |")
        sections.append(
            f"## {title}\n\n| Op | Description | Paramètres (* requis) | Notes |\n"
            "|---|---|---|---|\n" + "\n".join(rows) + "\n"
        )
    return (
        "# Référence des opérations de pipeline\n\n"
        + BANNER
        + f"{len(OPERATIONS)} opérations. Les schémas complets des paramètres sont servis par "
        "`GET /v1/pipelines/ops` et l'outil MCP `list_pipeline_ops`.\n\n" + "\n".join(sections)
    )


def render_cel() -> str:
    from app.mcp.tools.query_generation import _CEL_CONTEXT_ROOTS

    parts = [
        "# Référence des expressions CEL\n\n",
        BANNER,
        "GeoStudio évalue des expressions [CEL](https://cel.dev) dans le builder (côté navigateur) "
        "et le cœur. Chaque contexte n'expose que certaines racines.\n\n",
        "| Contexte | Racines disponibles |\n|---|---|\n",
    ]
    parts += [
        f"| `{ctx}` | {', '.join(f'`{r}`' for r in sorted(roots))} |\n"
        for ctx, roots in sorted(_CEL_CONTEXT_ROOTS.items())
    ]
    parts.append(
        "\n## Exemples (vérifiés par le test)\n\n| Contexte | Expression | Usage |\n|---|---|---|\n"
    )
    parts += [
        f"| `{ctx}` | `{_cell(expr)}` | {_cell(why)} |\n"
        for ctx, examples in CEL_EXAMPLES.items()
        for expr, why in examples
    ]
    return "".join(parts)


def _privilege_cell(value: object) -> str:
    if value is None:
        return "—"
    if value == "dynamic":
        return "dans le handler"
    if isinstance(value, dict):
        ((op, items),) = value.items()
        return (" ou " if op == "anyOf" else " et ").join(_privilege_cell(v) for v in items)
    return f"`{value}`"


def render_privileges() -> str:
    """REV-428 (ASVS V8.1.1) : privilège de rôle exigé par route, lu dans `core/openapi.json`
    (`x-required-privilege`, ADR 0044 § 3 bis), lui-même tenu à jour par la porte de dérive."""
    spec = json.loads((REPO / "core" / "openapi.json").read_text(encoding="utf-8"))
    rows = []
    for path, ops in sorted(spec["paths"].items()):
        for method in ("get", "post", "put", "patch", "delete"):
            if method not in ops:
                continue
            op = ops[method]
            security = op.get("security", [])
            schemes = sorted({name for s in security for name in s})
            if not security or {} in security:
                schemes.append("anonyme")
            rows.append(
                f"| {method.upper()} | `{path}` | {', '.join(schemes)} | "
                f"{_privilege_cell(op.get('x-required-privilege'))} |\n"
            )
    return (
        "# Privilèges par route\n\n"
        + BANNER
        + "Source : `x-required-privilege` de `core/openapi.json`. **Authentification** : schémas "
        "acceptés (`bearerAuth` = jeton OIDC, clé d'API ou jeton d'export ; `anonyme` = appel "
        "sans jeton accepté). **Privilège** : privilège de rôle exigé avant le handler ; « dans "
        "le handler » = contrôle conditionnel fait par le handler ou par le service partagé avec "
        "le MCP ; « — » = aucun privilège déclaré à l'export : la porte d'objet `can()` "
        "(propriétaire, partage, publication) décide, et le handler peut encore exiger un "
        "privilège qui dépend de l'objet (privilège du type d'item à l'écriture, "
        "`require_kind_privilege`). La porte d'objet s'ajoute partout où un objet est lu ou "
        "écrit.\n\n"
        f"{len(rows)} opérations.\n\n"
        "| Méthode | Chemin | Authentification | Privilège |\n|---|---|---|---|\n" + "".join(rows)
    )


RENDERERS = {
    "variables-environnement.md": render_env,
    "operations-pipeline.md": render_ops,
    "cel.md": render_cel,
    "privileges-par-route.md": render_privileges,
}


def main(argv: list[str]) -> int:
    stale = []
    for name, render in RENDERERS.items():
        path, text = OUT / name, render()
        if "--write" in argv:
            OUT.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        elif not path.exists() or path.read_text(encoding="utf-8") != text:
            stale.append(name)
    for name in stale:
        print(f"périmé : docs/reference/{name}")
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
