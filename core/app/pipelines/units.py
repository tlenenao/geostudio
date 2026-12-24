# SPDX-License-Identifier: Apache-2.0
"""DATA-01 : unités de distance explicites des op de pipeline.

`meters` = mètres AU SOL (défaut de toute distance exposée depuis v0.3, décision D14) ;
`native` = unité du CRS d'entrée (degrés en EPSG:4326 — comportement antérieur à 0200).

Trois stratégies, choisies par op selon ce que la distance contrôle :
- repère azimutal équidistant (aeqd) LOCAL PAR LIGNE (`with_aeqd`,
  `metric_geometry_select`) : exact au centre, pour les op ligne à ligne ;
- repère aeqd UNIQUE PAR OP (`run_in_local_metric_frame`, `metric_execute`) : pour les
  op qui raisonnent sur l'ensemble (couverture, fusion) ou en Python (densify, chop) ;
- conversion CONSERVATRICE en unités natives (`conservative_native_length`) : pour une
  grille, où la contrainte est « au moins aussi fin que demandé ».

Centre aeqd arrondi au degré (même compromis que transform.buffer, AUD-005) : erreur
d'échelle < 3e-5 à moins de ~80 km du centre."""

from collections.abc import Callable
from functools import lru_cache
from typing import Any, Literal

from pyproj import CRS, Geod

from app.pipelines.errors import PipelineRuntimeError
from app.sql_ident import quote_ident_duckdb as _qi

DistanceUnit = Literal["meters", "native"]

# Longueur d'un degré sur l'ellipsoïde WGS84 : latitude de 110 574 m (équateur) à
# 111 694 m (pôle) ; longitude a·cos(φ)/√(1−e²sin²φ) ≥ 111 319·cos(φ) m.
M_PER_DEG_LAT_MIN = 110_574.0
M_PER_DEG_MAX = 111_694.0
M_PER_DEG_LON_EQUATOR = 111_319.0
# Grille (m) des opérations ensemblistes exécutées dans le repère métrique (snap-rounding GEOS).
METRIC_GRID_M = 1e-6
# Rayon maximal (m) de l'emprise d'une op topologique en repère aeqd unique : échelle
# tangentielle (donc aire) ρ/sin ρ ≈ 1 + ρ²/6, ρ = r/6 371 km — +0,41 % à 1 000 km (mesuré :
# aire et distance d'un carré de 5 km, +0,413 %/+0,411 % ; +11 % à 5 000 km). 1 000 km couvre la
# France métropolitaine Corse comprise (rayon ≈ 795 km, re-revue m-d). Au-delà, un seuil en m²
# dépendrait des autres lignes de l'entrée (revue T12, I2).
METRIC_FRAME_MAX_RADIUS_M = 1_000_000.0
_GEOD = Geod(ellps="WGS84")

_AEQD = (
    "printf('+proj=aeqd +lat_0=%d +lon_0=%d +x_0=0 +y_0=0 +datum=WGS84 +units=m +no_defs', "
    "round(ST_Y({c}))::INT, round(ST_X({c}))::INT)"
)


def require_srid(srid: int | None, op: str) -> int:
    if not srid:
        raise PipelineRuntimeError(
            f"{op} : unit='meters' exige un SRID d'entrée connu — déclarer le SRID "
            "(transform.setSrid) ou passer unit='native'"
        )
    return int(srid)


@lru_cache(maxsize=256)
def meters_per_unit(srid: int) -> float | None:
    """Mètres par unité d'un CRS projeté ; None pour un CRS géographique (pas de facteur
    constant)."""
    crs = CRS.from_epsg(srid)
    if crs.is_geographic:
        return None
    return float(crs.axis_info[0].unit_conversion_factor)


def conservative_native_length(meters: float, srid: int) -> float:
    """Longueur native qui ne représente jamais PLUS que `meters` au sol."""
    mpu = meters_per_unit(srid)
    return meters / M_PER_DEG_MAX if mpu is None else meters / mpu


def with_aeqd(from_sql: str, srid: int) -> str:
    """Sous-requête : chaque ligne de `from_sql` + `__gs_g4` (géométrie en EPSG:4326) +
    `__gs_aeqd` (chaîne PROJ du repère aeqd local, centré sur son centroïde)."""
    src = f"'EPSG:{int(srid)}'"
    return (
        f"(SELECT *, {_AEQD.format(c='ST_Centroid(__gs_g4)')} AS __gs_aeqd FROM "
        f"(SELECT *, ST_Transform(geometry, {src}, 'EPSG:4326', true) AS __gs_g4 "
        f"FROM {from_sql}))"
    )


def metric_geometry_select(
    from_sql: str, srid: int, metric_expr: str, *, drop: tuple[str, ...] = ()
) -> str:
    """SELECT de `from_sql` où `geometry` est remplacée par `metric_expr`, évaluée dans le
    repère aeqd local de la ligne (géométrie métrique : `__gs_m`), puis ramenée au CRS
    source."""
    src = f"'EPSG:{int(srid)}'"
    dropped = ", ".join(("geometry", "__gs_g4", "__gs_aeqd", "__gs_m", *drop))
    return (
        f"SELECT * EXCLUDE ({dropped}), "
        f"CASE WHEN geometry IS NULL OR ST_IsEmpty(geometry) THEN geometry "
        f"ELSE ST_Transform({metric_expr}, __gs_aeqd, {src}, true) END AS geometry FROM "
        f"(SELECT *, ST_Transform(__gs_g4, 'EPSG:4326', __gs_aeqd, true) AS __gs_m "
        f"FROM {with_aeqd(from_sql, srid)})"
    )


def with_degree_window(from_sql: str, meters: float) -> str:
    """Sous-requête : chaque ligne de `from_sql` (qui porte `__gs_g4`, cf. `with_aeqd`) +
    `__gs_win` = fenêtre EPSG:4326 contenant tout point à moins de `meters` de `__gs_g4`
    (préfiltre conservateur d'un prédicat en mètres, gardé dans un seul ST_Intersects pour
    que DuckDB garde sa jointure spatiale). Fenêtre qui atteint un pôle (latitude ≥ 89,9°
    ou demi-largeur ≥ 180°) : toutes les longitudes. Fenêtre qui dépasse ±180° : enveloppe
    + copie décalée de ∓360° (MULTIPOLYGON ; boîte large pour ces seules lignes).
    Calculs intermédiaires en colonnes (une seule évaluation, SQL lisible), retirées."""
    dlat = meters / M_PER_DEG_LAT_MIN
    g4 = "__gs_g4"
    reach = f"greatest(abs(ST_YMin({g4})), abs(ST_YMax({g4}))) + {dlat}"
    dlon = f"{meters} / ({M_PER_DEG_LON_EQUATOR} * cos(radians(least(89.9, __gs_reach))))"
    y0, y1 = f"ST_YMin({g4}) - {dlat}", f"ST_YMax({g4}) + {dlat}"
    env = f"ST_MakeEnvelope(ST_XMin({g4}) - __gs_dlon, {y0}, ST_XMax({g4}) + __gs_dlon, {y1})"
    win = (
        "CASE WHEN __gs_reach >= 89.9 OR __gs_dlon >= 180 "
        f"THEN ST_MakeEnvelope(-180, {y0}, 180, {y1}) "
        "WHEN ST_XMin(__gs_env) < -180 "
        "THEN ST_Collect([__gs_env, ST_Translate(__gs_env, 360, 0)]) "
        "WHEN ST_XMax(__gs_env) > 180 "
        "THEN ST_Collect([__gs_env, ST_Translate(__gs_env, -360, 0)]) "
        "ELSE __gs_env END"
    )
    return (
        f"(SELECT * EXCLUDE (__gs_reach, __gs_dlon, __gs_env), {win} AS __gs_win FROM "
        f"(SELECT *, {env} AS __gs_env FROM (SELECT *, {dlon} AS __gs_dlon FROM "
        f"(SELECT *, {reach} AS __gs_reach FROM {from_sql}))))"
    )


def meters_distance_sql(a_g4: str, b_g4: str, aeqd: str) -> str:
    return (
        f"ST_Distance(ST_Transform({a_g4}, 'EPSG:4326', {aeqd}, true), "
        f"ST_Transform({b_g4}, 'EPSG:4326', {aeqd}, true))"
    )


def run_in_local_metric_frame(
    conn: Any,
    *,
    input_view: str,
    view_name: str,
    srid: int,
    run: Callable[[str, str], None],
    keep_untouched: bool = False,
    op: str = "op",
) -> None:
    """Projette `input_view` dans UN repère aeqd centré sur son emprise, exécute
    `run(vue_métrique_entrée, vue_métrique_sortie)`, puis ramène la sortie au CRS source
    dans `view_name`. Op topologiques (`keep_untouched=False` : couverture, fusion) :
    emprise refusée au-delà de `METRIC_FRAME_MAX_RADIUS_M` de rayon (ou traversant
    l'antiméridien) — exact pour une emprise de quelques centaines de km."""
    # ponytail: un seul centre pour toute l'entrée — échelle tangentielle et aire ρ/sin ρ
    # (+0,4 % à 1 000 km, garde pour les op topologiques ; chop/densify, ligne à ligne et
    # conservatrices, non gardées) ; découper par tuiles si des couvertures continentales
    # l'exigent.
    src = f"'EPSG:{int(srid)}'"
    row = conn.execute(
        "SELECT ST_XMin(e), ST_YMin(e), ST_XMax(e), ST_YMax(e) FROM (SELECT "
        f"ST_Extent_Agg(ST_Transform(geometry, {src}, 'EPSG:4326', true)) AS e "
        f"FROM {_qi(input_view)})"
    ).fetchone()
    lon0, lat0 = (
        (0.0, 0.0)
        if row is None or row[0] is None
        else (
            (row[0] + row[2]) / 2,
            (row[1] + row[3]) / 2,
        )
    )
    if not keep_untouched and row is not None and row[0] is not None:
        _check_frame_extent(op, row, lon0, lat0)
    aeqd = (
        f"'+proj=aeqd +lat_0={lat0:.6f} +lon_0={lon0:.6f} +x_0=0 +y_0=0 "
        "+datum=WGS84 +units=m +no_defs'"
    )
    m_in, m_out = f"{view_name}__m_in", f"{view_name}__m_out"
    conn.execute(
        f"CREATE TEMP TABLE {_qi(m_in)} AS SELECT * EXCLUDE (geometry), "
        f"ST_Transform(geometry, {src}, {aeqd}, true) AS geometry FROM {_qi(input_view)}"
    )
    run(m_in, m_out)
    if not keep_untouched:
        conn.execute(
            f"CREATE TEMP TABLE {_qi(view_name)} AS SELECT * EXCLUDE (geometry), "
            f"ST_Transform(geometry, {aeqd}, {src}, true) AS geometry FROM {_qi(m_out)}"
        )
        return
    # Un aller-retour de projection déplace les sommets d'environ 1e-14° : une géométrie que
    # l'op a laissée intacte (même WKB dans le repère métrique) retrouve sa valeur d'ORIGINE,
    # à l'identique. Réservé aux op qui traitent chaque géométrie indépendamment — sur une
    # couverture topologique, mélanger des géométries exactes et reprojetées ouvrirait des
    # micro-interstices. L'ordre de sortie (rowid de la table de l'op) est rétabli par ORDER BY.
    orig = _qi(view_name + "__orig")
    conn.execute(
        f"CREATE TEMP TABLE {orig} AS SELECT k, any_value(g) AS g FROM "
        f"(SELECT ST_AsWKB(ST_Transform(geometry, {src}, {aeqd}, true)) AS k, geometry AS g "
        f"FROM {_qi(input_view)} WHERE geometry IS NOT NULL) GROUP BY k"
    )
    conn.execute(
        f"CREATE TEMP TABLE {_qi(view_name)} AS SELECT * EXCLUDE "
        f"(geometry, __gs_rn, __gs_k, __gs_orig), "
        f"COALESCE(__gs_orig, ST_Transform(geometry, {aeqd}, {src}, true)) AS geometry "
        f"FROM (SELECT o.*, r.g AS __gs_orig FROM (SELECT *, rowid AS __gs_rn, "
        f"ST_AsWKB(geometry) AS __gs_k FROM {_qi(m_out)}) o LEFT JOIN {orig} r "
        "ON o.__gs_k = r.k) ORDER BY __gs_rn"
    )


def _check_frame_extent(op: str, bbox: tuple[Any, ...], lon0: float, lat0: float) -> None:
    xmin, ymin, xmax, ymax = bbox[:4]
    corners = [(xmin, ymin), (xmin, ymax), (xmax, ymin), (xmax, ymax)]
    radius = max(_GEOD.inv(lon0, lat0, x, y)[2] for x, y in corners)
    if radius <= METRIC_FRAME_MAX_RADIUS_M:
        return
    where = " (l'emprise traverse peut-être l'antiméridien)" if xmax - xmin > 180 else ""
    raise PipelineRuntimeError(
        f"{op} : unit='meters' exige une emprise d'au plus "
        f"{METRIC_FRAME_MAX_RADIUS_M / 1000:.0f} km de rayon, celle de l'entrée en fait "
        f"{radius / 1000:.0f}{where} — découper l'entrée (filtre par zone) ou passer "
        "unit='native'"
    )


def metric_execute(
    op: str,
    native: Callable[..., None],
    *,
    keep_untouched: bool = False,
    needs_metric: Callable[[dict[str, Any]], bool] = lambda _params: True,
) -> Callable[..., None]:
    """Enveloppe une op `execute` écrite en unités natives : `unit='meters'` (défaut)
    l'exécute dans un repère aeqd unique (`run_in_local_metric_frame`), `native` telle
    quelle. `needs_metric(params)` faux (aucune distance en jeu) : native aussi.
    `keep_untouched` : voir `run_in_local_metric_frame`. Le contrat doit porter
    `needs_runtime_context=True` (réception d'`input_srid`)."""

    def execute(
        conn: Any,
        *,
        input_view: str,
        view_name: str,
        params: dict[str, Any],
        input_srid: int | None = None,
        **_: Any,
    ) -> None:
        if params.get("unit", "meters") == "native" or not needs_metric(params):
            native(conn, input_view=input_view, view_name=view_name, params=params)
            return
        run_in_local_metric_frame(
            conn,
            input_view=input_view,
            view_name=view_name,
            srid=require_srid(input_srid, op),
            run=lambda i, o: native(conn, input_view=i, view_name=o, params=params),
            keep_untouched=keep_untouched,
            op=op,
        )

    return execute
