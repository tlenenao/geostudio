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
La garantie suppose une vue au contenu stable (pas de `random()`/`now()` par lecture)."""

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


def stable_key(conn, view: str) -> str | None:
    """Première colonne de `view` (quotée) si elle est d'un type scalaire exact, non nulle
    et unique ; sinon None (tri sur la ligne entière). `view` : nom déjà quoté."""
    first = conn.execute(f"DESCRIBE {view}").fetchone()
    if first is None or not str(first[1]).upper().startswith(_KEY_TYPES):
        return None
    col = '"' + first[0].replace('"', '""') + '"'
    (ok,) = conn.execute(f"SELECT count(DISTINCT {col}) = count(*) FROM {view}").fetchone()
    return col if ok else None


def stable_order(key: str | None, alias: str = STABLE_SRC) -> str:
    """Expression de tri stable sur l'alias de table `alias`."""
    return f"{alias}.{key}" if key else alias


def numbered(source_sql: str, column: str, key: str | None = None) -> str:
    """Sous-requête `source_sql` augmentée de `column` = rang stable (1-based).
    `source_sql` : nom de vue déjà quoté ou sous-requête parenthésée ; `key` : résultat
    de `stable_key` (None = tri sur la ligne entière)."""
    return (
        f"(SELECT {STABLE_SRC}.*, row_number() OVER (ORDER BY {stable_order(key)}) AS {column} "
        f"FROM {source_sql} {STABLE_SRC})"
    )
