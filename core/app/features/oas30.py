# SPDX-License-Identifier: Apache-2.0
"""Document OpenAPI 3.0 dédié à l'API Features (ADR 0032, décision du 2026-12-07).

Les ETS TeamEngine valident l'OpenAPI en 3.0 ; le document général du cœur (`/openapi.json`,
source des types TS) reste en 3.1. On en dérive ici le sous-ensemble OGC (Features Part 1/2/4,
queryables, Tiles), chemins relatifs à `/v1` (le lien `service-desc` de la page d'accueil),
converti en 3.0.3 : `anyOf [X, null]` / `type: [X, "null"]` → `nullable`, `examples` (liste)
→ `example`, `const` → `enum`, `exclusiveMinimum/Maximum` numériques → booléens."""

import copy
import re
from typing import Any

PREFIX = "/v1"
# Chemins OGC (relatifs à PREFIX) ; l'écriture n'est gardée que sur les items (Part 4) : les
# POST/PATCH/DELETE de /collections et /collections/{id} sont le registre d'administration.
_ITEMS = re.compile(r"^/collections/\{[^}]+\}/items(/\{[^}]+\})?$")
_GET_ONLY = re.compile(
    r"^(/|/conformance|/collections|/collections/\{[^}]+\}(/queryables|/tiles.*)?"
    r"|/tileMatrixSets.*)$"
)
# Clés dont la valeur est une table nom → schéma, ou une valeur littérale (jamais un schéma).
_SCHEMA_MAPS = {"properties", "patternProperties", "$defs", "definitions"}
_LITERALS = {"enum", "default", "example", "examples", "const", "required", "discriminator"}
_METHODS = {"get", "put", "post", "delete", "patch", "head", "options"}


def _keep(path: str, method: str) -> bool:
    return bool(_ITEMS.match(path)) or (method == "get" and bool(_GET_ONLY.match(path)))


def _refs(node: Any, out: set[str]) -> None:
    if isinstance(node, dict):
        ref = node.get("$ref")
        if isinstance(ref, str) and ref.startswith("#/components/schemas/"):
            out.add(ref.rsplit("/", 1)[-1])
        for v in node.values():
            _refs(v, out)
    elif isinstance(node, list):
        for v in node:
            _refs(v, out)


def _is_null(s: Any) -> bool:
    # `{type: null}` déjà converti par la récursion (enfants d'abord) en `{nullable: true}`.
    return s in ({"type": "null"}, {"nullable": True})


def _schema(s: Any) -> Any:
    """Convertit un Schema Object 3.1 (JSON Schema 2020-12) en 3.0, récursivement."""
    if isinstance(s, list):
        return [_schema(x) for x in s]
    if not isinstance(s, dict):
        return s
    s = {
        k: (
            {n: _schema(x) for n, x in v.items()}
            if k in _SCHEMA_MAPS and isinstance(v, dict)
            else v
            if k in _LITERALS
            else _schema(v)
        )
        for k, v in s.items()
    }
    for key in ("anyOf", "oneOf"):
        alts = s.get(key)
        if isinstance(alts, list) and any(_is_null(a) for a in alts):
            rest = [a for a in alts if not _is_null(a)]
            s.pop(key)
            if len(rest) == 1 and "$ref" not in rest[0]:
                s = {**rest[0], **s}
            elif len(rest) == 1:
                s["allOf"] = rest  # pas de frère à côté d'un $ref en 3.0
            else:
                s[key] = rest
            s["nullable"] = True
    t = s.get("type")
    if isinstance(t, list):
        types = [x for x in t if x != "null"]
        if len(types) < len(t):
            s["nullable"] = True
        if len(types) == 1:
            s["type"] = types[0]
        else:
            s.pop("type")
            if types:
                s["anyOf"] = [{"type": x} for x in types]
    elif t == "null":  # schéma « null » seul : pas d'équivalent 3.0
        s.pop("type")
        s["nullable"] = True
    if isinstance(s.get("examples"), list):
        ex = s.pop("examples")
        if ex:
            s.setdefault("example", ex[0])
    if "const" in s:
        s["enum"] = [s.pop("const")]
    for excl, bound in (("exclusiveMinimum", "minimum"), ("exclusiveMaximum", "maximum")):
        v = s.get(excl)
        if isinstance(v, int | float) and not isinstance(v, bool):
            s[bound], s[excl] = v, True
    if "prefixItems" in s:  # tuple : 3.0 n'a qu'un schéma d'items
        items = s.pop("prefixItems")
        s.setdefault("minItems", len(items))
        s.setdefault("maxItems", len(items))
        s["items"] = items[0] if len({repr(i) for i in items}) == 1 else {}
    if "$ref" in s and len(s) > 1:  # 3.0 ignore tout frère d'un $ref : on l'enveloppe
        ref = s.pop("$ref")
        s["allOf"] = [{"$ref": ref}]
    for k in ("$schema", "$id", "contentMediaType", "contentEncoding", "unevaluatedProperties"):
        s.pop(k, None)
    return s


def _operation(op: dict[str, Any]) -> dict[str, Any]:
    op = copy.deepcopy(op)
    for p in op.get("parameters", []):
        if "schema" in p:
            p["schema"] = _schema(p["schema"])
        if p.get("in") == "query" and p.get("name") == "bbox":
            # Forme OGC (/req/core/fc-bbox-definition) : tableau de 4 ou 6 nombres séparés par
            # des virgules (form, explode false) ; FastAPI le reçoit en chaîne et le découpe.
            p["schema"] = {
                "type": "array",
                "items": {"type": "number"},
                "minItems": 4,
                "maxItems": 6,
            }
            p["explode"] = False
        if p.get("in") == "query":  # défauts 3.0 rendus explicites (l'ETS Features les exige)
            p.setdefault("style", "form")
            # FastAPI lit une liste en paramètres répétés (explode) ; un scalaire est neutre.
            p.setdefault("explode", p.get("schema", {}).get("type") == "array")
    containers = [op.get("requestBody", {})] + list(op.get("responses", {}).values())
    for c in containers:
        for media in c.get("content", {}).values():
            if "schema" in media:
                media["schema"] = _schema(media["schema"])
            if isinstance(media.get("examples"), list):
                media["example"] = media.pop("examples")[0]
        for h in c.get("headers", {}).values():
            if "schema" in h:
                h["schema"] = _schema(h["schema"])
    return op


def derive_oas30(doc31: dict[str, Any]) -> dict[str, Any]:
    """Sous-ensemble OGC du document 3.1, converti en 3.0.3, `servers` absent (posé par la
    route, qui connaît l'hôte)."""
    paths: dict[str, dict[str, Any]] = {}
    for full, item in doc31.get("paths", {}).items():
        if not full.startswith(PREFIX + "/"):
            continue
        rel = full[len(PREFIX) :]
        ops = {m: _operation(o) for m, o in item.items() if m in _METHODS and _keep(rel, m)}
        if ops:
            paths[rel] = ops
    all_schemas = doc31.get("components", {}).get("schemas", {})
    keep: set[str] = set()
    _refs(paths, keep)
    todo = list(keep)
    while todo:  # fermeture transitive des $ref
        found: set[str] = set()
        _refs(all_schemas.get(todo.pop(), {}), found)
        todo += [n for n in found - keep]
        keep |= found
    info = {k: v for k, v in doc31.get("info", {}).items() if k in ("title", "version")}
    info["title"] = "GeoStudio OGC API Features"
    out: dict[str, Any] = {"openapi": "3.0.3", "info": info, "paths": paths}
    # ADR 0044 : `security` par opération ; le document 3.0 doit définir les schémas cités.
    used = {
        name
        for ops in paths.values()
        for op in ops.values()
        for req in op.get("security", [])
        for name in req
    }
    all_sec = doc31.get("components", {}).get("securitySchemes", {})
    components: dict[str, Any] = {}
    if keep:
        components["schemas"] = {
            n: _schema(all_schemas[n]) for n in sorted(keep) if n in all_schemas
        }
    if used & all_sec.keys():
        components["securitySchemes"] = {n: all_sec[n] for n in sorted(used) if n in all_sec}
    if components:
        out["components"] = components
    return out
