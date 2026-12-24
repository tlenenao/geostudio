# SPDX-License-Identifier: Apache-2.0
"""Module de voie F1 — opérations raster (FME : Raster*, WebMapTiler, ImageFetcher,
VectorOnRasterOverlayer, SurfaceDraper).
Plan : docs/archive/v0/superpowers/plans/2026-10-15-fme-fermeture-108-planned.md.

Modèle de donnée raster dans un pipeline (le moteur DuckDB reste tabulaire, aucun changement du
modèle partagé) : un raster n'est jamais une valeur de ligne mais une RÉFÉRENCE vers un item
`raster` hébergé (ARC-33). Une op raster est un `transform` dont chaque ligne d'entrée porte
l'id d'un item dans la colonne `itemColumn` (source : `reader.rasterItems`, ou toute table). Elle
produit soit une sortie tabulaire (stats, GCP, valeurs draguées, tuiles/blobs PNG), soit un
NOUVEL item raster hébergé (colonne `raster_item_id`) publié via `app.raster.publish` : droit
`catalog.manage`, quotas, audit, `limit_collection_id` hérité de la source. Mêmes portes que
`reader.raster` : `can(read)` sur chaque source (404 indistinguable), refus fail-closed des
limites géographiques, flag `CORE_RASTER_ENABLED` revérifié à l'exécution.

Plafonds (le travail dans la boucle Python n'est pas borné par DuckDB) : MAX_PIXELS par raster
d'entrée, MAX_BANDS, MAX_ROWS rasters par nœud, MAX_OUT_ITEMS, MAX_SECONDS (timeout coopératif
vérifié à chaque bloc), lecture et écriture FENÊTRÉES par blocs de BLOCK px. En aperçu : le
calcul est exécuté (bornes identiques) mais RIEN n'est publié (`raster_item_id` NULL).

Découpage (Q02) : `base` (infra `_Run`, plafonds partagés, reader.rasterItems), `cells`,
`bands`, `georef`, `imagery`, `overlay`. Les plafonds vivent dans le module qui les lit
(MAX_PIXELS/MAX_ROWS/MAX_SECONDS/BLOCK… dans `base`) : c'est là qu'on les surcharge, ils ne
sont volontairement pas réexportés ici (un monkeypatch du paquet serait sans effet)."""

from collections.abc import Callable
from typing import Any

from pydantic import BaseModel

from app.auth.dependency import is_raster_enabled
from app.pipelines.ops.operation_contract import OperationContract
from app.pipelines.ops.raster_processing.bands import (
    TransformRasterBandCombineParams,
    TransformRasterBandNodataParams,
    TransformRasterBandRemoveParams,
    TransformRasterBandSeparateParams,
    execute_band_combine,
    execute_band_nodata,
    execute_band_remove,
    execute_band_separate,
)
from app.pipelines.ops.raster_processing.base import ReaderRasterItemsParams, read_raster_items
from app.pipelines.ops.raster_processing.cells import (
    TransformRasterCalcParams,
    TransformRasterConvolveParams,
    TransformRasterMosaicParams,
    TransformRasterPyramidParams,
    TransformRasterStatsParams,
    execute_calc,
    execute_convolve,
    execute_mosaic,
    execute_pyramid,
    execute_stats,
)
from app.pipelines.ops.raster_processing.georef import (
    TransformRasterGcpExtractParams,
    TransformRasterGcpSetParams,
    TransformRasterGeoreferenceParams,
    execute_gcp_extract,
    execute_gcp_set,
    execute_georeference,
)
from app.pipelines.ops.raster_processing.imagery import (
    TransformImageFetchParams,
    TransformRasterExtractParams,
    TransformWebMapTilerParams,
    execute_extract,
    execute_image_fetch,
    execute_tiler,
)
from app.pipelines.ops.raster_processing.overlay import (
    TransformSurfaceDrapeParams,
    TransformVectorOnRasterParams,
    execute_drape,
    execute_vector_on_raster,
)
from app.pipelines.ops.raster_processing.terrain import (
    TransformRasterResampleParams,
    TransformRasterTerrainParams,
    TransformRasterToPolygonsParams,
    execute_raster_to_polygons,
    execute_resample,
    execute_terrain,
)

CONTRACTS: list[OperationContract] = []
READERS: dict[str, Callable[..., Any]] = {}
WRITERS: dict[str, Callable[..., Any]] = {}
READERS["reader.rasterItems"] = read_raster_items

# ------------------------------------------------------------------------ registry

_LIC = "BSD-3-Clause (rasterio) ; GDAL (MIT)"


def _c(op: str, model: type[BaseModel], fn: Callable[..., Any]) -> OperationContract:
    return OperationContract(
        op=op,
        kind="transform",
        params_schema=model,
        engine="python",
        engine_license=_LIC,
        execute=fn,
        needs_runtime_context=True,
        enabled_when=is_raster_enabled,
    )


CONTRACTS.extend(
    [
        OperationContract(
            op="reader.rasterItems",
            kind="reader",
            params_schema=ReaderRasterItemsParams,
            engine="python",
            engine_license=_LIC,
            enabled_when=is_raster_enabled,
        ),
        _c("transform.rasterCalc", TransformRasterCalcParams, execute_calc),
        _c("transform.rasterConvolve", TransformRasterConvolveParams, execute_convolve),
        _c("transform.rasterMosaic", TransformRasterMosaicParams, execute_mosaic),
        _c("transform.rasterPyramid", TransformRasterPyramidParams, execute_pyramid),
        _c("transform.rasterStats", TransformRasterStatsParams, execute_stats),
        _c("transform.rasterBandCombine", TransformRasterBandCombineParams, execute_band_combine),
        _c(
            "transform.rasterBandSeparate", TransformRasterBandSeparateParams, execute_band_separate
        ),
        _c("transform.rasterBandRemove", TransformRasterBandRemoveParams, execute_band_remove),
        _c("transform.rasterBandNodata", TransformRasterBandNodataParams, execute_band_nodata),
        _c("transform.rasterExtract", TransformRasterExtractParams, execute_extract),
        _c("transform.vectorOnRaster", TransformVectorOnRasterParams, execute_vector_on_raster),
        _c("transform.webMapTiler", TransformWebMapTilerParams, execute_tiler),
        _c("transform.imageFetch", TransformImageFetchParams, execute_image_fetch),
        _c("transform.rasterGeoreference", TransformRasterGeoreferenceParams, execute_georeference),
        _c("transform.rasterGcpSet", TransformRasterGcpSetParams, execute_gcp_set),
        _c("transform.rasterGcpExtract", TransformRasterGcpExtractParams, execute_gcp_extract),
        _c("transform.surfaceDrape", TransformSurfaceDrapeParams, execute_drape),
        _c("transform.rasterTerrain", TransformRasterTerrainParams, execute_terrain),
        _c("transform.rasterResample", TransformRasterResampleParams, execute_resample),
        OperationContract(
            op="transform.rasterToPolygons",
            kind="transform",
            params_schema=TransformRasterToPolygonsParams,
            engine="python",
            engine_license=_LIC,
            execute=execute_raster_to_polygons,
            needs_runtime_context=True,
            enabled_when=is_raster_enabled,
            output_srid=lambda params, **_: 4326,
        ),
    ]
)
