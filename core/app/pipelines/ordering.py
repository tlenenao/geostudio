# SPDX-License-Identifier: Apache-2.0
"""DATA-02 : numérotation stable des lignes d'une vue DuckDB.

`row_number()` sans tri numérote dans l'ordre PHYSIQUE de lecture : il change avec
l'ordre d'insertion, le découpage en fichiers et le parallélisme. Toute numérotation
qui sert à rattacher, échantillonner ou départager passe par ce module.

Clé de tri : la première colonne quand elle est non nulle et unique (la clé primaire,
que `reader.collection` place en tête) — tri sur un scalaire, ~50x moins cher ; à
défaut, la ligne ENTIÈRE (struct de la ligne, alias de table `__gs_src`). Deux lignes
ex-aequo sur la ligne entière sont identiques : les intervertir ne change rien
(limite : `-0.0`/`0.0` et NaN de charges différentes se comparent égaux).
La garantie suppose une vue au contenu stable (pas de `random()`/`now()` par lecture).

Ordre déclaré (`Order`) : un `transform.sort` amont établit `<ses clés>, <ordre amont>` ; les op
qui conservent les lignes et leurs valeurs (`OperationContract.preserves_order`) le transmettent,
les autres le remettent à zéro (runtime `_Orders`). Les consommateurs (premières lignes, tous
les N, numérotation, writers) trient sur l'ordre hérité, sinon sur la clé stable.
Trier sur la ligne entière donne le même ordre que la clé stable quand elle existe (le struct
se compare champ par champ, la première colonne unique décide) : la clé n'est qu'une
optimisation, ce qui permet à l'aperçu de s'en passer sans changer le résultat.
Hors garantie : `sum`/`avg` sur DOUBLE en parallèle ne sont pas déterministes au bit près
(addition flottante non associative)."""

from collections.abc import Callable
from dataclasses import dataclass

from duckdb import DuckDBPyConnection

from app.analytics.duckdb_conn import fetch_row

STABLE_SRC = "__gs_src"
STABLE_ROW_NUMBER = f"row_number() OVER (ORDER BY {STABLE_SRC})"

_KEY_TYPES = (
    "TINYINT",
    "SMALLINT",
    "INTEGER",
    "BIGINT",
    "HUGEINT",
    "UTINYINT",
    "USMALLINT",
    "UINTEGER",
    "UBIGINT",
    "UUID",
    "VARCHAR",
)


def stable_key(conn: DuckDBPyConnection, view: str) -> str | None:
    """Première colonne de `view` (quotée) si elle est d'un type scalaire exact, non nulle
    et unique ; sinon None (tri sur la ligne entière). `view` : nom déjà quoté."""
    first = conn.execute(f"DESCRIBE {view}").fetchone()
    if first is None or str(first[1]).upper() not in _KEY_TYPES:  # pas de LIST/STRUCT
        return None
    col = '"' + first[0].replace('"', '""') + '"'
    (ok,) = fetch_row(conn, f"SELECT count(DISTINCT {col}) = count(*) FROM {view}")
    return col if ok else None


@dataclass(frozen=True)
class Order:
    """Ordre total déclaré : `keys` (expressions qualifiées sur `STABLE_SRC`, avec sens),
    puis `tie` (colonne unique qualifiée ; None = ligne entière). `cols` : colonnes lues."""

    keys: tuple[str, ...] = ()
    tie: str | None = None
    cols: frozenset[str] = frozenset()

    @property
    def sql(self) -> str:
        return ", ".join((*self.keys, self.tie or STABLE_SRC))


# Ordre accepté par les compilateurs : nom de colonne quoté (`stable_key`), `Order`, None
# (ligne entière) ou fonction sans argument qui renvoie l'un des trois (résolution paresseuse :
# le runtime ne calcule une clé que si la compilation la lit réellement).
OrderArg = str | Order | None | Callable[[], "str | Order | None"]


def stable_order(order: OrderArg) -> str:
    """Expression ORDER BY stable sur l'alias de table `STABLE_SRC`."""
    if callable(order):
        order = order()
    if isinstance(order, Order):
        return order.sql
    return f"{STABLE_SRC}.{order}" if order else STABLE_SRC


def numbered(source_sql: str, column: str, order: OrderArg = None) -> str:
    """Sous-requête `source_sql` augmentée de `column` = rang stable (1-based).
    `source_sql` : nom de vue déjà quoté ou sous-requête parenthésée ; `order` : cf. OrderArg."""
    return (
        f"(SELECT {STABLE_SRC}.*, row_number() OVER (ORDER BY {stable_order(order)}) AS {column} "
        f"FROM {source_sql} {STABLE_SRC})"
    )
