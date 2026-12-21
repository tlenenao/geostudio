# SPDX-License-Identifier: Apache-2.0
"""Répertoires de travail orphelins du /tmp (suivi revue t24b, piège n°14).

`TemporaryDirectory`/`mkdtemp` ne nettoient rien quand le process meurt (SIGKILL d'un enfant
de pipeline sur échéance ou annulation, `docker stop` au-delà de la grâce, OOM). Chaque
process (API, worker, etl-worker) balaie au démarrage les préfixes connus, et eux seuls :
un répertoire d'un préfixe non listé n'est jamais touché. `tests/test_tmp_sweep.py` refuse
tout nouveau `mkdtemp`/`TemporaryDirectory` de `app/` sans préfixe listé (hors `dir=`, cas
de /scratch, nettoyé par les balayages de jobs raster/terrain3d)."""

import contextlib
import shutil
import tempfile
import time
from pathlib import Path

from app.settings import get_settings

ORPHAN_TMP_DIR_PREFIXES = (
    "inspect-",  # POST /v1/uploads/inspect (API)
    "ingest-",  # import de fichier (worker)
    "dataexport-",  # export de collection (worker)
    "gs-export-",  # export d'agrégat/de lignes (API)
    "appexport-",  # snapshot d'app autoportée (worker)
    "gs-ingest-link-",  # lien vers la source d'un import (API, worker)
    "sp15f-",  # lecteur de connecteur fichier (etl-worker)
    "gs-gdal-readers-",  # lecteurs GDAL (etl-worker)
    "gs-raster-processing-",  # traitements raster (etl-worker)
)

# Un seul seuil, sur le mtime du répertoire. En production le /tmp est propre au conteneur :
# au démarrage, tout répertoire listé est orphelin. Le seuil protège le /tmp partagé (poste de
# dev, suites de tests concurrentes) : il dépasse le plus long travail vivant, un run de
# pipeline (CORE_PIPELINES_RUN_TIMEOUT_S, 6 h par défaut, + grâce d'arrêt), et de loin
# l'ingestion et les exports (reprise à 60 min). 24 h = l'ancien seuil de `ingest-*`
# (scripts.run_worker, suivi revue t3) ; relevé si l'échéance de run est configurée au-delà.
ORPHAN_TMP_DIR_AGE_S = 24 * 3600


def orphan_age_s() -> float:
    s = get_settings()
    return max(ORPHAN_TMP_DIR_AGE_S, s.core_pipelines_run_timeout_s + s.core_etl_kill_grace_s)


def sweep_orphan_tmp_dirs(root: Path | None = None, *, now: float | None = None) -> None:
    root = root or Path(tempfile.gettempdir())
    limit = (now if now is not None else time.time()) - orphan_age_s()
    for prefix in ORPHAN_TMP_DIR_PREFIXES:
        for path in root.glob(f"{prefix}*"):
            with contextlib.suppress(OSError):  # disparu entre-temps ou illisible
                if path.is_dir() and not path.is_symlink() and path.stat().st_mtime < limit:
                    shutil.rmtree(path)
