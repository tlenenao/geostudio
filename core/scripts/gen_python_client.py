# SPDX-License-Identifier: Apache-2.0
"""X02 : génère le client Python (`clients/python`) depuis `core/openapi.json`.

Une méthode par `operationId`, paramètres de chemin positionnels, requête et en-têtes en
mots-clés. Le transport (`geostudio_client/__init__.py`) est écrit à la main, bibliothèque
standard seule. Usage (depuis la racine ou core/) :
`python3 core/scripts/gen_python_client.py --write` ; sans argument, sort en erreur si le
fichier committé est périmé (porte de CI, `core/tests/test_python_client.py`)."""

import json
import keyword
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SPEC = ROOT / "core/openapi.json"
OUT = ROOT / "clients/python/src/geostudio_client/_operations.py"
METHODS = ("get", "post", "put", "patch", "delete")
# Le cookie de session d'administration (`gs_admin_session`) n'est pas un usage de client d'API.
LOCATIONS = ("path", "query", "header")
TYPES = {"string": "str", "integer": "int", "number": "float", "boolean": "bool"}


def _ident(name: str) -> str:
    out = re.sub(r"\W", "_", re.sub(r"(?<=[a-z0-9])([A-Z])", r"_\1", name)).lower()
    return out + "_" if keyword.iskeyword(out) else out


def _method_name(operation_id: str) -> str:
    # Les operationId OGC portent des points (`collection.vector.getTile`).
    out = re.sub(r"\W", "_", operation_id)
    return out + "_" if keyword.iskeyword(out) else out


def _type(schema: dict[str, Any]) -> str:
    variants = schema.get("anyOf", [schema])
    names = [TYPES.get(v.get("type", ""), "Any") for v in variants if v.get("type") != "null"]
    if not names or "Any" in names:
        return "Any"
    return " | ".join(dict.fromkeys(names))


def _doc(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"""', '\\"\\"\\"').strip()


def _method(path: str, verb: str, op: dict[str, Any]) -> list[str]:
    name = _method_name(op["operationId"])
    args: list[str] = ["self"]
    kwargs: list[str] = []
    groups: dict[str, list[str]] = {loc: [] for loc in LOCATIONS}
    seen = {"self", "body", "files"}
    for p in op.get("parameters", []):
        if p["in"] not in LOCATIONS:
            continue
        ident = _ident(p["name"])
        if ident in seen:
            raise ValueError(f"{name} : paramètre en double après normalisation : {ident}")
        seen.add(ident)
        hint = _type(p.get("schema", {}))
        if p["in"] == "path":
            args.append(f"{ident}: {hint}")
        elif p.get("required"):
            kwargs.append(f"{ident}: {hint}")
        else:
            kwargs.append(f"{ident}: {hint} | None = None")
        groups[p["in"]].append(f"{p['name']!r}: {ident}")
    body = op.get("requestBody")
    call = [f"{verb.upper()!r}", f"{path!r}"]
    if body:
        multipart = "multipart/form-data" in body.get("content", {})
        arg = "files" if multipart else "body"
        hint = "dict[str, Any]" if multipart else "Any"
        kwargs.append(f"{arg}: {hint}" if body.get("required") else f"{arg}: {hint} | None = None")
        call.append(f"{arg}={arg}")
    for loc, pairs in groups.items():
        if pairs:
            call.append(f"{loc}={{{', '.join(pairs)}}}")
    sig = ", ".join(args + (["*", *kwargs] if kwargs else []))
    summary = _doc(op.get("summary") or "")
    return [
        f"    def {name}({sig}) -> Any:",
        f'        """{verb.upper()} {_doc(path)}{" : " + summary if summary else ""}"""',
        f"        return self._request({', '.join(call)})",
        "",
    ]


def render(spec: dict[str, Any]) -> str:
    lines = [
        "# SPDX-License-Identifier: Apache-2.0",
        "# Fichier GÉNÉRÉ par core/scripts/gen_python_client.py depuis core/openapi.json :",
        "# ne pas l'éditer à la main, un test échoue s'il est périmé.",
        "# ruff: noqa: E501",
        "from typing import Any",
        "",
        f"__version__ = {spec['info']['version']!r}",
        "",
        "",
        "class Operations:",
        '    """Une méthode par opération de l\'API du cœur (nom = `operationId`)."""',
        "",
        "    def _request(self, method: str, route: str, /, **kwargs: Any) -> Any:",
        "        raise NotImplementedError",
        "",
    ]
    ops = sorted(
        (_method_name(op["operationId"]), path, verb, op)
        for path, item in spec["paths"].items()
        for verb, op in item.items()
        if verb in METHODS
    )
    names = [name for name, *_ in ops]
    if len(set(names)) != len(names):
        raise ValueError("deux opérations donnent le même nom de méthode")
    for _, path, verb, op in ops:
        lines += _method(path, verb, op)
    return "\n".join(lines).rstrip() + "\n"


def main(argv: list[str]) -> int:
    text = render(json.loads(SPEC.read_text(encoding="utf-8")))
    if "--write" in argv:
        OUT.write_text(text, encoding="utf-8")
        return 0
    if not OUT.exists() or OUT.read_text(encoding="utf-8") != text:
        print(f"périmé : {OUT.relative_to(ROOT)} (gen_python_client.py --write)")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
