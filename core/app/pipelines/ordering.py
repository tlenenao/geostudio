# SPDX-License-Identifier: Apache-2.0
"""DATA-02 : numérotation stable des lignes d'une vue DuckDB.

`row_number()` sans tri numérote dans l'ordre PHYSIQUE de lecture : il change avec
l'ordre d'insertion, le découpage en fichiers et le parallélisme. Toute numérotation
qui sert à rattacher, échantillonner ou départager passe par ce module : le rang est
celui du tri sur la ligne ENTIÈRE (struct de la ligne, alias de table `__gs_src`).
Deux lignes ex-aequo sont identiques en tout point : les intervertir ne change rien."""

STABLE_SRC = "__gs_src"
STABLE_ROW_NUMBER = f"row_number() OVER (ORDER BY {STABLE_SRC})"


def numbered(source_sql: str, column: str) -> str:
    """Sous-requête `source_sql` augmentée de `column` = rang stable (1-based).
    `source_sql` : nom de vue déjà quoté ou sous-requête parenthésée."""
    return (
        f"(SELECT {STABLE_SRC}.*, {STABLE_ROW_NUMBER} AS {column} FROM {source_sql} {STABLE_SRC})"
    )
