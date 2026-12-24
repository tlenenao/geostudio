# SPDX-License-Identifier: Apache-2.0
"""Traducteur OpenUI Lang 1.x -> sous-ensemble ``EphemeralUi`` (ADR 0043 § 7, C04).

Écrit d'après la spécification publique (``thesysdev/openui@96cbaec170c2`` : ``spec/language.md``,
bibliothèque ``packages/react-ui/src/genui-lib/openuiLibrary.tsx`` et les ``schema.ts`` des
composants admis) ; table exacte et règles dans
``docs/superpowers/specs/2026-12-22-spike-openui-a2ui.md`` § 6 et § 7.

Entrée : un programme texte ``nom = Expression`` par ligne, entrée = statement ``root``.
Sous-ensemble de syntaxe : littéraux, tableaux, objets, appels de composant, références.
Fermé par défaut, à l'inverse du « drop and render » d'OpenUI : ``$état``, ``@fonction``,
``Query``/``Mutation``/``Action``, opérateurs, accès membre, référence pendante, cyclique ou
partagée, statement orphelin ou redéfini, argument excédentaire, nœud hors table : refus.
Sortie : une page ``dashboard`` en grille de 12 colonnes (conteneurs aplatis).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from app.genui.adapter import (
    GRID_COLUMNS,
    MAX_DEPTH,
    TEXT_HEIGHT,
    TRANSLATORS,
    RefusalReason,
    RefusedNode,
    Translation,
    TranslationRefused,
    grid_item,
)

MAX_NESTING = 64  # imbrication de crochets : borne la récursion du parseur, pas l'arbre

_FLEX: dict[str, set[str] | None] = {
    "direction": {"row", "column"},
    "gap": {"none", "xs", "s", "m", "l", "xl", "2xl"},
    "align": {"start", "center", "end", "stretch", "baseline"},
    "justify": {"start", "center", "end", "between", "around", "evenly"},
    "wrap": None,  # booléen
}
# Arguments positionnels dans l'ordre des clés Zod (révision citée) ; None = valeur libre.
_SIGNATURES: dict[str, list[tuple[str, set[str] | None]]] = {
    "Stack": [("children", None), *_FLEX.items()],
    "Card": [("children", None), ("variant", {"card", "sunk", "clear"}), *_FLEX.items()],
    "CardHeader": [("title", None), ("subtitle", None)],
    "TextContent": [
        ("text", None),
        ("size", {"small", "default", "large", "small-heavy", "large-heavy"}),
    ],
    "MarkDownRenderer": [("textMarkdown", None), ("variant", {"clear", "card", "sunk"})],
    "Tabs": [("items", None)],
    "TabItem": [("value", None), ("trigger", None), ("content", None)],
    "Separator": [("orientation", {"horizontal", "vertical"}), ("decorative", None)],
}
_REQUIRED = {"children", "text", "textMarkdown", "items", "value", "trigger", "content"}
_BOOLEAN = {"wrap", "decorative"}

_REFUSED: dict[str, RefusalReason] = {
    **dict.fromkeys(
        "Table Col BarChart LineChart AreaChart RadarChart HorizontalBarChart Series PieChart"
        " RadialChart SingleStackedBarChart Slice ScatterChart ScatterSeries Point".split(),
        "inline_data",
    ),
    **dict.fromkeys("Image ImageBlock ImageGallery".split(), "url"),
    **dict.fromkeys("Button Buttons IconButton Modal Action".split(), "action"),
    **dict.fromkeys(
        "Form FormControl Input TextArea Select SelectItem DatePicker Slider CheckBoxGroup"
        " CheckBoxItem RadioGroup RadioItem SwitchGroup SwitchItem Chips ChipItem OptionCard"
        " OptionCards EditableTable Query".split(),
        "binding",
    ),
    "Mutation": "action",
}
_ACTIONS = {"@Set", "@Reset", "@Run", "@ToAssistant", "@OpenUrl"}

# --- lexique (language.md § 1.3) ----------------------------------------------------------

_TOKEN = re.compile(
    r"""
    (?P<ws>[ \t]+|//[^\n]*|\#[^\n]*)
  | (?P<nl>\r?\n)
  | (?P<str>"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')
  | (?P<num>-?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?)
  | (?P<state>\$[A-Za-z_][A-Za-z0-9_]*)
  | (?P<fn>@[A-Za-z_][A-Za-z0-9_]*)
  | (?P<name>[A-Za-z_][A-Za-z0-9_]*)
  | (?P<op>==|!=|>=|<=|&&|\|\||[=><+\-*/%!?:.&|])
  | (?P<punct>[()\[\]{},])
    """,
    re.VERBOSE | re.DOTALL,
)
_SINGLE_ESCAPES = {"'": "'", "\\": "\\", "n": "\n", "t": "\t"}


@dataclass(frozen=True)
class _Tok:
    kind: str
    text: str
    line: int


def _syntax(line: int, detail: str) -> TranslationRefused:
    return TranslationRefused([RefusedNode("$", "openui", "syntax", f"line {line}: {detail}")])


def _is_value(tok: _Tok) -> bool:
    return tok.kind in ("str", "num", "name", "state") or tok.text in (")", "]")


def _tokens(source: str) -> list[_Tok]:
    if any(ln.lstrip().startswith("]]>openui:") for ln in source.splitlines()):
        raise TranslationRefused([RefusedNode("$", "openui", "envelope", "host marker lines")])
    out: list[_Tok] = []
    pos, line = 0, 1
    while pos < len(source):
        m = _TOKEN.match(source, pos)
        if m is None:  # OpenUI ignore le caractère ; ici, refus (fermé par défaut)
            raise _syntax(line, f"unexpected character {source[pos]!r}")
        kind = m.lastgroup or ""
        if kind == "num" and m.group()[0] == "-" and out and _is_value(out[-1]):
            out.append(_Tok("op", "-", line))  # `1 -2` est une soustraction (§ 1.3)
            pos += 1
            continue
        if kind != "ws":
            out.append(_Tok(kind, m.group(), line))
        line += m.group().count("\n")
        pos = m.end()
    return out


def _string(tok: _Tok) -> str:
    raw = tok.text
    if raw[0] == '"':
        try:
            value = json.loads(raw, strict=False)  # échappements JSON, retours ligne bruts admis
        except ValueError:
            raise _syntax(tok.line, "invalid string escape") from None
        return str(value)
    return re.sub(r"\\(.)", lambda m: _SINGLE_ESCAPES.get(m[1], m[0]), raw[1:-1], flags=re.DOTALL)


# --- syntaxe (sous-ensemble de language.md § 1.6) -----------------------------------------
# Nœuds : ("lit", v) | ("list", [n]) | ("obj", {k: n}) | ("call", nom, [n]) | ("ref", nom)
#         | ("state", nom) ; nom d'appel préfixé de "@" pour les fonctions et actions.
_Node = tuple[Any, ...]


class _Expression(Exception):
    """Opérateur, ternaire ou accès membre : calcul côté client, jamais traduit."""


class _Parser:
    def __init__(self, toks: list[_Tok]) -> None:
        self.toks, self.i = toks, 0

    def peek(self) -> _Tok | None:
        return self.toks[self.i] if self.i < len(self.toks) else None

    def take(self, text: str | None = None) -> _Tok:
        tok = self.peek()
        if tok is None or (text is not None and tok.text != text):
            line = tok.line if tok else (self.toks[-1].line if self.toks else 1)
            raise _syntax(line, f"expected {text or 'a value'}")
        self.i += 1
        return tok

    def expression(self) -> _Node:
        node = self.primary()
        tok = self.peek()
        if tok is not None and (tok.kind == "op" or tok.text == "["):
            raise _Expression
        return node

    def primary(self) -> _Node:
        tok = self.take()
        if tok.kind == "str":
            return ("lit", _string(tok))
        if tok.kind == "num":
            return ("lit", float(tok.text) if re.search(r"[.eE]", tok.text) else int(tok.text))
        if tok.kind == "state":
            return ("state", tok.text)
        if tok.kind == "name" and tok.text in ("true", "false", "null"):
            return ("lit", {"true": True, "false": False, "null": None}[tok.text])
        if tok.kind == "fn" or (tok.kind == "name" and tok.text[0].isupper()):
            if (nxt := self.peek()) is not None and nxt.text == "(":
                self.i += 1
                return ("call", tok.text, self.items(")"))
        if tok.kind in ("name", "fn"):  # `Count(x)` sans @ : référence (§ 1.5)
            return ("ref", tok.text)
        if tok.text == "[":
            return ("list", self.items("]"))
        if tok.text == "{":
            return ("obj", self.entries())
        if tok.kind == "op" and tok.text in "-!":
            raise _Expression
        raise _syntax(tok.line, f"unexpected {tok.text!r}")

    def items(self, close: str) -> list[_Node]:
        out: list[_Node] = []
        while (tok := self.peek()) is not None and tok.text != close:
            out.append(self.expression())
            if (sep := self.peek()) is not None and sep.text == ",":
                self.i += 1
        self.take(close)
        return out

    def entries(self) -> dict[str, _Node]:
        out: dict[str, _Node] = {}
        while (tok := self.peek()) is not None and tok.text != "}":
            key = self.take()
            if key.kind not in ("name", "str", "num", "state"):
                raise _syntax(key.line, "invalid object key")
            name = _string(key) if key.kind == "str" else key.text.lstrip("$")
            self.take(":")
            out[name] = self.expression()
            if (sep := self.peek()) is not None and sep.text == ",":
                self.i += 1
        self.take("}")
        return out


def _statements(toks: list[_Tok]) -> list[list[_Tok]]:
    """Découpe aux retours ligne hors crochets (§ 1.4) ; borne l'imbrication."""
    out: list[list[_Tok]] = [[]]
    depth = 0
    for tok in toks:
        if tok.text in "([{" and tok.kind == "punct":
            depth += 1
            if depth > MAX_NESTING:
                raise TranslationRefused(
                    [RefusedNode("$", "openui", "limit", f"nesting exceeds {MAX_NESTING}")]
                )
        elif tok.text in ")]}" and tok.kind == "punct":
            depth = max(depth - 1, 0)
        if tok.kind == "nl" and depth == 0:
            out.append([])
        elif tok.kind != "nl":
            out[-1].append(tok)
    return [s for s in out if s]


# --- traduction ----------------------------------------------------------------------------


class _Walker:
    def __init__(self, program: dict[str, _Node]) -> None:
        self.program = program
        self.refusals: list[RefusedNode] = []
        self.seen: set[str] = set()
        self.stack: set[str] = set()
        self.depth = 0

    def refuse(self, path: str, type_: str, reason: RefusalReason, detail: str = "") -> int:
        self.refusals.append(RefusedNode(path, type_, reason, detail))
        return 0

    def deref(self, node: _Node, path: str) -> tuple[_Node, str] | None:
        """Résout une référence (une seule fois par statement) ; ``None`` si refusée."""
        if node[0] != "ref":
            return node, path
        name = node[1]
        if name not in self.program:
            self.refuse(path, name, "syntax", "unresolved reference")
        elif name in self.stack:
            self.refuse(path, name, "syntax", "cycle")
        elif name in self.seen:
            self.refuse(path, name, "syntax", "statement referenced more than once")
        else:
            self.seen.add(name)
            return self.program[name], name
        return None

    def place(
        self, node: _Node, path: str, depth: int, x: int, w: int, y: int, out: list[Any]
    ) -> int:
        """Place ``node`` en (x, y) sur ``w`` colonnes dans ``out`` ; rend sa hauteur."""
        if depth > MAX_DEPTH:  # arrêt immédiat : jamais de récursion au-delà de la borne
            kind = node[1] if isinstance(node[1], str) else node[0]
            limit = RefusedNode(path, kind, "limit", f"depth exceeds {MAX_DEPTH}")
            raise TranslationRefused([*self.refusals, limit])
        if node[0] == "ref":
            resolved = self.deref(node, path)
            if resolved is None:
                return 0
            target, name = resolved
            self.stack.add(name)
            try:  # un alias (`a = b`) compte comme un niveau : chaîne d'alias bornée
                return self.place(target, name, depth + (target[0] == "ref"), x, w, y, out)
            finally:
                self.stack.discard(name)
        wid = path.replace("/", "-")
        if node[0] == "state":
            return self.refuse(path, node[1], "binding")
        if node[0] != "call":
            return self.refuse(path, node[0], "unsupported_prop", "component expected")
        name, args = node[1], node[2]
        self.depth = max(self.depth, depth)
        if name.startswith("@"):
            return self.refuse(path, name, "action" if name in _ACTIONS else "binding")
        if name in _REFUSED:
            return self.refuse(path, name, _REFUSED[name])
        if name not in _SIGNATURES or name == "TabItem":  # TabItem : seulement dans Tabs
            return self.refuse(path, name, "unknown_node")
        props = self._props(name, args, path)
        if props is None:
            return 0
        if name == "TextContent":
            out.append(grid_item(wid, "text", x, y, w, TEXT_HEIGHT, {"text": props["text"]}))
            return TEXT_HEIGHT
        if name in ("MarkDownRenderer", "CardHeader", "Separator"):
            for key in ("textMarkdown", "title", "subtitle"):
                if _LINKISH.search(props.get(key, "")):  # ADR 0043 § 7 : pas d'URL étrangère
                    return self.refuse(f"{path}/{key}", name, "url", "link, image or html")
            markdown = props.get("textMarkdown", "---")
            if name == "CardHeader":
                parts = [f"## {_escape(props.get('title', ''))}" if "title" in props else ""]
                parts.append(_escape(props.get("subtitle", "")))
                markdown = "\n\n".join(p for p in parts if p)
            height = 1 if name == "Separator" else TEXT_HEIGHT
            out.append(grid_item(wid, "richSection", x, y, w, height, {"markdown": markdown}))
            return height
        if name == "Tabs":
            return self._tabs(props["items"], wid, path, depth, x, w, y, out)
        children = props["children"]
        if props.get("direction") == "row":
            if len(children) > w:
                return self.refuse(path, name, "limit", f"{len(children)} children on {w} columns")
            height = 0
            for i, child in enumerate(children):  # parts égales, au moins une colonne chacune
                left, right = w * i // len(children), w * (i + 1) // len(children)
                cp = f"{path}/children/{i}"
                height = max(
                    height, self.place(child, cp, depth + 1, x + left, right - left, y, out)
                )
            return height
        height = 0
        for i, child in enumerate(children):
            height += self.place(child, f"{path}/children/{i}", depth + 1, x, w, y + height, out)
        return height

    def _props(self, name: str, args: list[_Node], path: str) -> dict[str, Any] | None:
        """Arguments positionnels -> props littérales ; ``None`` si refusé."""
        signature = _SIGNATURES[name]
        before = len(self.refusals)
        if len(args) > len(signature):
            self.refuse(path, name, "unsupported_prop", "excess arguments")
        props: dict[str, Any] = {}
        for (key, values), arg in zip(signature, args, strict=False):
            kp = f"{path}/{key}"
            if arg == ("lit", None):  # `null` saute un argument optionnel (§ 1.5)
                continue
            if key in ("children", "items", "content"):
                if arg[0] != "list":
                    self.refuse(kp, name, "unsupported_prop", "list expected")
                else:
                    props[key] = arg[1]
            elif arg[0] == "state":
                self.refuse(kp, name, "binding")
            elif arg[0] == "call" and arg[1].startswith("@"):
                self.refuse(kp, name, "action" if arg[1] in _ACTIONS else "binding")
            elif arg[0] != "lit" or not isinstance(arg[1], bool if key in _BOOLEAN else str):
                self.refuse(kp, name, "unsupported_prop", "literal expected")
            elif values is not None and arg[1] not in values:
                self.refuse(kp, name, "unsupported_prop", f"value {arg[1]!r}")
            elif key == "orientation" and arg[1] == "vertical":
                self.refuse(kp, name, "unsupported_prop", "vertical separator")
            else:
                props[key] = arg[1]
        for key, _ in signature:
            if key in _REQUIRED and key not in props and len(self.refusals) == before:
                self.refuse(f"{path}/{key}", name, "unsupported_prop", "missing required")
        if name == "CardHeader" and not props and len(self.refusals) == before:
            self.refuse(path, name, "unsupported_prop", "title or subtitle required")
        return props if len(self.refusals) == before else None

    def _tabs(
        self,
        items: list[_Node],
        wid: str,
        path: str,
        depth: int,
        x: int,
        w: int,
        y: int,
        out: list[Any],
    ) -> int:
        if not items:
            return self.refuse(f"{path}/items", "Tabs", "unsupported_prop", "non-empty list")
        result, inner_height, ids = [], 0, set()
        if depth + 1 > MAX_DEPTH:
            limit = RefusedNode(f"{path}/items", "TabItem", "limit", f"depth exceeds {MAX_DEPTH}")
            raise TranslationRefused([*self.refusals, limit])
        self.depth = max(self.depth, depth + 1)
        for i, raw in enumerate(items):
            # TabItem nommé : résolu ici ; un retour vers lui depuis son contenu est « partagé ».
            resolved = self.deref(raw, f"{path}/items/{i}")
            if resolved is None:
                continue
            item, ip = resolved
            if not (item[0] == "call" and item[1] == "TabItem"):
                self.refuse(ip, str(item[1]), "unsupported_prop", "TabItem expected")
                continue
            props = self._props("TabItem", item[2], ip)
            if props is None:
                continue
            if props["value"] in ids:
                self.refuse(f"{ip}/value", "TabItem", "unsupported_prop", "duplicate tab value")
                continue
            ids.add(props["value"])
            inner: list[Any] = []
            height = 0
            for j, child in enumerate(props["content"]):
                cp = f"{ip}/content/{j}"
                height += self.place(child, cp, depth + 2, 0, GRID_COLUMNS, height, inner)
            inner_height = max(inner_height, height)
            result.append({"id": props["value"], "label": props["trigger"], "items": inner})
        height = inner_height + 1  # barre d'onglets
        out.append(grid_item(wid, "tabs", x, y, w, height, {"tabs": result}))
        return height


# Tout ce que marked (GFM) peut rendre en lien, image ou HTML brut : lien/image en ligne ou
# par référence (`](`, `] (`, `]:`), balise/autolien `<x`, autolien GFM nu (`://`, `www.`,
# courriel). Sans `\b` : marked lie `_https://…`/`_www.…`, et une partie locale de courriel
# en ponctuation (`-@x.org`). Volontairement large : un faux positif est un refus typé.
_LINKISH = re.compile(r"\]\s*[(:\[]|<[A-Za-z/!?]|://|www\.|\S@\S", re.IGNORECASE)


def _escape(text: str) -> str:
    """Texte littéral dans du Markdown : échappe la ponctuation active."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|<>~])", r"\\\1", text)


def translate_openui(source: str) -> Translation:
    statements = _statements(_tokens(source))
    refusals: list[RefusedNode] = []
    program: dict[str, _Node] = {}
    for toks in statements:
        head = toks[0]
        if len(toks) < 3 or head.kind not in ("name", "state") or toks[1].text != "=":
            refusals.append(RefusedNode("$", "openui", "syntax", f"line {head.line}: statement"))
            continue
        name = head.text
        if name in program:  # « last definition wins » n'est pas admis
            refusals.append(RefusedNode(name, "statement", "syntax", "name defined twice"))
            continue
        parser = _Parser(toks[2:])
        try:
            node = parser.expression()
            if parser.peek() is not None:
                raise _syntax(parser.toks[parser.i].line, "trailing tokens")
        except _Expression:
            refusals.append(RefusedNode(name, "expression", "binding", "operator or member access"))
            continue
        except TranslationRefused as exc:
            refusals.extend(RefusedNode(name, n.type, n.reason, n.detail) for n in exc.nodes)
            continue
        if name.startswith("$"):
            refusals.append(RefusedNode(name, "state", "binding"))
        program[name] = node
    if refusals:
        raise TranslationRefused(refusals)
    if "root" not in program:
        raise TranslationRefused([RefusedNode("$", "openui", "syntax", "no root statement")])
    walker = _Walker(program)
    items: list[dict[str, Any]] = []
    walker.seen.add("root")
    walker.stack.add("root")
    walker.place(program["root"], "root", 1, 0, GRID_COLUMNS, 0, items)
    if not walker.refusals:  # aucun statement ignoré en silence
        for name in program:
            if name not in walker.seen:
                walker.refuse(name, "statement", "syntax", "orphan statement")
    if walker.refusals:
        raise TranslationRefused(walker.refusals)
    document = {"kind": "dashboard", "layout": {"type": "grid", "items": items}}
    return Translation(document, depth=walker.depth)


TRANSLATORS["openui"] = translate_openui
