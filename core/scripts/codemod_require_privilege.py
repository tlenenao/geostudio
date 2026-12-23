# SPDX-License-Identifier: Apache-2.0
"""ADR 0044 § 3 bis : fixture de parité et codemod des `require_privilege` de tête de handler.

Un contrôle est **mécanique** s'il fait partie des instructions de tête du handler (après la
docstring, contrôles consécutifs),
s'il appelle `require_privilege(session, user, X)` ou `require_any_privilege(session, user, X)`
avec `session`/`user` issus de `get_session`/`get_current_user`, et si `X` s'évalue dans les
globales du module (aucune variable locale). Tout autre appel direct est listé (`--report`) et
reste impératif.

    PYTHONPATH=. uv run python scripts/codemod_require_privilege.py --freeze    # fixture
    PYTHONPATH=. uv run python scripts/codemod_require_privilege.py --report
    PYTHONPATH=. uv run python scripts/codemod_require_privilege.py --apply app/x/routes.py
    PYTHONPATH=. uv run python scripts/codemod_require_privilege.py --strip app/x/routes.py

`--apply` pose `dependencies=[Depends(RequirePrivilege(X))]` et garde le contrôle impératif
(double contrôle) ; `--strip` retire ensuite le contrôle des routes dont la parité est verte.
`--freeze` se lance **avant** `--apply` : après migration, il ne relit que le déclaratif.
"""

import argparse
import ast
import inspect
import subprocess
import sys
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

CORE = Path(__file__).resolve().parent.parent
FIXTURE = CORE / "tests" / "fixtures" / "route_privileges.txt"
FUNCS = {"require_privilege": "RequirePrivilege", "require_any_privilege": "RequireAnyPrivilege"}
ROUTE_DECORATORS = {"get", "post", "put", "patch", "delete", "api_route"}


@dataclass
class Handler:
    file: Path
    func: ast.FunctionDef | ast.AsyncFunctionDef
    routes: list[str] = field(default_factory=list)  # "MÉTHODE /chemin"
    mechanical: list[tuple[ast.Expr, str, Any]] = field(default_factory=list)  # (stmt, cls, valeur)
    other: list[int] = field(default_factory=list)  # lignes des appels non mécaniques
    declared: list[Any] = field(default_factory=list)  # x-required-privilege déjà posés


def _app() -> Any:
    from scripts.export_openapi import contract_env

    with contract_env():
        from app.main import create_app

        return create_app()


def _func_node(endpoint: Any) -> tuple[Path, ast.FunctionDef | ast.AsyncFunctionDef] | None:
    try:
        file = Path(inspect.getsourcefile(endpoint) or "")
    except TypeError:
        return None
    first = endpoint.__code__.co_firstlineno
    for node in ast.walk(ast.parse(file.read_text())):
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        if (
            node.name == endpoint.__name__
            and min([node.lineno, *(d.lineno for d in node.decorator_list)]) == first
        ):
            return file, node
    return None


def _body(func: ast.FunctionDef | ast.AsyncFunctionDef) -> list[ast.stmt]:
    body = func.body
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
        return body[1:]
    return body


def _check_call(stmt: ast.stmt) -> ast.Call | None:
    if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
        fn = stmt.value.func
        if isinstance(fn, ast.Name) and fn.id in FUNCS:
            return stmt.value
    return None


def _static_value(call: ast.Call, endpoint: Any, deps: dict[str, Any]) -> Any:
    """Valeur du privilège si l'appel est mécanique, sinon None."""
    from app.auth.dependency import get_current_user
    from app.db import get_session

    if len(call.args) != 3 or call.keywords:
        return None
    s, u, arg = call.args
    if not (isinstance(s, ast.Name) and deps.get(s.id) is get_session):
        return None
    if not (isinstance(u, ast.Name) and deps.get(u.id) is get_current_user):
        return None
    params = set(inspect.signature(endpoint).parameters)
    if any(isinstance(n, ast.Name) and n.id in params for n in ast.walk(arg)):
        return None
    try:
        value = eval(compile(ast.Expression(arg), "<arg>", "eval"), endpoint.__globals__)  # noqa: S307
    except Exception:
        return None
    if isinstance(value, str):
        return getattr(value, "value", value) if call.func.id == "require_privilege" else None  # type: ignore[attr-defined]
    if call.func.id == "require_any_privilege" and value and all(isinstance(v, str) for v in value):
        return {"anyOf": [getattr(v, "value", v) for v in value]}
    return None


def collect(app: Any | None = None) -> dict[tuple[Path, int], Handler]:
    from fastapi.routing import APIRoute, iter_route_contexts

    from app.roles.guards import PRIVILEGE_DEPENDENCIES

    handlers: dict[tuple[Path, int], Handler] = {}
    for route in iter_route_contexts((app or _app()).routes):
        if not isinstance(route.original_route, APIRoute):
            continue
        endpoint = route.original_route.endpoint
        found = _func_node(endpoint)
        if found is None:
            continue
        file, func = found
        key = (file, func.lineno)
        if key not in handlers:
            handlers[key] = h = Handler(file, func)
            deps = {d.name: d.call for d in route.original_route.dependant.dependencies if d.name}
            mechanical_calls = set()
            for stmt in _body(func):  # contrôles consécutifs en tête du handler
                call = _check_call(stmt)
                value = _static_value(call, endpoint, deps) if call is not None else None
                if value is None:
                    break
                h.mechanical.append((stmt, FUNCS[call.func.id], value))  # type: ignore[arg-type, union-attr]
                mechanical_calls.add(id(call))
            h.other = [
                node.lineno
                for node in ast.walk(func)
                if isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in FUNCS
                and id(node) not in mechanical_calls
            ]
            h.declared = [
                c.x_required_privilege
                for c in (d.call for d in route.original_route.dependant.dependencies)
                if isinstance(c, PRIVILEGE_DEPENDENCIES)
            ]
        for method in sorted(route.methods or ()):
            handlers[key].routes.append(f"{method} {route.path_format}")
    return handlers


def fixture_value(value: Any) -> str:
    return value if isinstance(value, str) else "anyOf:" + ",".join(value["anyOf"])


def freeze(handlers: dict[tuple[Path, int], Handler]) -> list[str]:
    """Une ligne `MÉTHODE /chemin privilège` par contrôle mécanique ou déjà déclaratif."""
    lines = set()
    for h in handlers.values():
        values = [v for _, _, v in h.mechanical] + [d for d in h.declared if d != "dynamic"]
        for route in h.routes:
            lines |= {f"{route} {fixture_value(v)}" for v in values}
    return sorted(lines)


def _privilege_args(arg: ast.expr, cls: str) -> str:
    if cls == "RequireAnyPrivilege":
        if isinstance(arg, ast.List | ast.Tuple):
            return ", ".join(ast.unparse(e) for e in arg.elts)
        return f"*{ast.unparse(arg)}"
    return ast.unparse(arg)


def _edits_apply(src: list[str], h: Handler) -> list[tuple[int, int, str]]:
    """(ligne 0-based, colonne, texte à insérer) : `dependencies=` sur chaque décorateur."""
    deps = ", ".join(
        f"Depends({cls}({_privilege_args(stmt.value.args[2], cls)}))"  # type: ignore[attr-defined]
        for stmt, cls, _ in h.mechanical
    )
    edits = []
    for dec in h.func.decorator_list:
        if not (
            isinstance(dec, ast.Call)
            and isinstance(dec.func, ast.Attribute)
            and dec.func.attr in ROUTE_DECORATORS
        ):
            continue
        existing = next((k for k in dec.keywords if k.arg == "dependencies"), None)
        if existing is not None:
            if not isinstance(existing.value, ast.List):
                raise SystemExit(f"{h.file}:{dec.lineno}: dependencies= non littéral")
            value = existing.value
            if value.elts:
                last = value.elts[-1]
                edits.append((last.end_lineno - 1, last.end_col_offset, f", {deps}"))  # type: ignore[operator]
            else:
                edits.append((value.lineno - 1, value.col_offset + 1, deps))
            continue
        last = max([*dec.args, *dec.keywords], key=lambda n: (n.end_lineno, n.end_col_offset))  # type: ignore[arg-type, return-value]
        edits.append((last.end_lineno - 1, last.end_col_offset, f", dependencies=[{deps}]"))  # type: ignore[operator]
    return edits


def _rewrite(file: Path, handlers: list[Handler], strip: bool) -> None:
    src = file.read_text().splitlines(keepends=True)
    inserts: list[tuple[int, int, str]] = []
    removals: list[ast.Expr] = []
    for h in handlers:
        if strip:
            removals += [s for s, _, v in h.mechanical if v in h.declared]
        elif not all(v in h.declared for _, _, v in h.mechanical):
            inserts += _edits_apply(src, h)
    for line, col, text in sorted(inserts, reverse=True):
        src[line] = src[line][:col] + text + src[line][col:]
    for stmt in sorted(removals, key=lambda s: s.lineno, reverse=True):
        del src[stmt.lineno - 1 : stmt.end_lineno]  # commentaire de fin de ligne compris
    text = "".join(src)
    if inserts:
        needed = {cls for h in handlers for _, cls, _ in h.mechanical}
        text = _ensure_imports(text, needed)
    file.write_text(text)
    rel = str(file.relative_to(CORE))
    subprocess.run(["ruff", "check", "--fix", "--quiet", rel], cwd=CORE, check=False)
    subprocess.run(["ruff", "format", "--quiet", rel], cwd=CORE, check=True)


def _ensure_imports(text: str, classes: set[str]) -> str:
    tree = ast.parse(text)
    imported = {
        (n.module, a.name) for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) for a in n.names
    }
    lines = [
        f"from app.roles.guards import {cls}\n"
        for cls in sorted(classes)
        if ("app.roles.guards", cls) not in imported
    ]
    if ("fastapi", "Depends") not in imported:
        lines.append("from fastapi import Depends\n")
    last_import = max(
        n.end_lineno or 0 for n in tree.body if isinstance(n, ast.Import | ast.ImportFrom)
    )
    src = text.splitlines(keepends=True)
    return "".join(src[:last_import] + lines + src[last_import:])


def iter_targets(handlers: dict[tuple[Path, int], Handler], files: list[str]) -> Iterator[Path]:
    wanted = {(CORE / f).resolve() for f in files}
    for file in sorted({h.file.resolve() for h in handlers.values()}):
        if file in wanted:
            yield file


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--freeze", action="store_true")
    mode.add_argument("--report", action="store_true")
    mode.add_argument("--apply", nargs="+", metavar="FILE")
    mode.add_argument("--strip", nargs="+", metavar="FILE")
    args = parser.parse_args(argv)
    handlers = collect()
    if args.freeze:
        FIXTURE.write_text("".join(f"{line}\n" for line in freeze(handlers)))
        return 0
    if args.report:
        for h in sorted(handlers.values(), key=lambda h: (str(h.file), h.func.lineno)):
            for line in h.other:
                rel = h.file.relative_to(CORE)
                print(f"{rel}:{line} {h.func.name} ({', '.join(h.routes)}) non mécanique")
        return 0
    by_file: dict[Path, list[Handler]] = defaultdict(list)
    for h in handlers.values():
        if h.mechanical:
            by_file[h.file.resolve()].append(h)
    for file in iter_targets(handlers, args.apply or args.strip):
        _rewrite(file, by_file[file], strip=bool(args.strip))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
