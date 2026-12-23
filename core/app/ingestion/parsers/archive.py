# SPDX-License-Identifier: Apache-2.0
"""Fichiers temporaires et gardes de conteneur : liste fermée de suffixes, refus des
VRT, signatures, garde anti-bombe des zip (REV-333, REV-450, ARC-23)."""

import re
import tempfile
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from app.ingestion.parsers.base import (
    _UNREADABLE,
    IngestionParseError,
    Source,
    _binary,
    _head,
    _size,
)

# Extensions autorisées comme suffixe de fichier temporaire. Liste fermée
# plutôt qu'une validation par motif : les cinq formats qui ont besoin d'un
# fichier sur disque (GDAL/pyogrio ne lisent pas depuis la mémoire) sont
# connus, et une liste se relit sans avoir à raisonner sur une regex.
_ALLOWED_TEMP_SUFFIXES = frozenset(
    {".gpkg", ".zip", ".kml", ".kmz", ".parquet", ".gml", ".dxf", ".dgn", ".fgb"}
)
_GPKG_MAGIC = b"SQLite format 3\x00"
_FGB_MAGIC = b"fgb"  # AUD-143 : FlatGeobuf = « fgb » + version + « fgb » + 0
_MAX_ZIP_UNCOMPRESSED = 2 * 1024**3  # garde anti zip-bomb (ARC-23)
# REV-450 : ratio et nombre de membres, en plus de la taille totale. Le ratio ne s'applique
# qu'au-delà d'un plancher (un petit classeur très répétitif reste admis) ; deflate plafonne
# vers 1000:1, une bombe se situe donc bien au-dessus de 200.
_MAX_ZIP_RATIO = 200
_ZIP_RATIO_FLOOR = 16 * 1024**2
_MAX_ZIP_MEMBERS = 10_000  # ponytail: plafond fixe, une FileGDB de >1000 tables dépasserait
_GDB_DIR_RE = re.compile(r"^[\w. -]+\.gdb$")


def _reject_vrt_and_check_signature(content: Source, suffix: str) -> None:
    """REV-333 : pyogrio choisit le driver sur le contenu, pas sur l'extension —
    un VRT OGR déguisé référence des fichiers du serveur. Refusé par signature
    (en-tête) et, pour un zip, par nom de membre. GPKG : en-tête `_GPKG_MAGIC` exigé."""
    head = _head(content)
    if b"ogrvrtdatasource" in head.lower():
        raise IngestionParseError("fichier VRT refusé")
    if suffix == ".gpkg" and not head.startswith(_GPKG_MAGIC):
        raise IngestionParseError(_UNREADABLE)
    if suffix == ".fgb" and not head.startswith(_FGB_MAGIC):
        raise IngestionParseError(_UNREADABLE)
    if suffix in (".zip", ".kmz"):
        infos = _check_zip_archive(content)
        if any(i.filename.lower().endswith(".vrt") for i in infos):
            raise IngestionParseError("fichier VRT refusé")


def _check_zip_archive(content: Source) -> list[zipfile.ZipInfo]:
    """REV-450 : garde anti-bombe de tout conteneur zip (zip, KMZ, XLSX), avant toute
    extraction ou analyse — lit seulement le répertoire central. Les tailles déclarées
    bornent la décompression de `zipfile` (openpyxl) ; GDAL `/vsizip` s'y fie aussi."""
    try:
        with _binary(content) as f, zipfile.ZipFile(f) as z:
            infos = z.infolist()
    except zipfile.BadZipFile as exc:
        raise IngestionParseError(_UNREADABLE) from exc
    if len(infos) > _MAX_ZIP_MEMBERS:
        raise IngestionParseError(f"archive de plus de {_MAX_ZIP_MEMBERS} fichiers")
    total = sum(i.file_size for i in infos)
    if total > _MAX_ZIP_UNCOMPRESSED or (
        total > _ZIP_RATIO_FLOOR and total > _MAX_ZIP_RATIO * _size(content)
    ):
        raise IngestionParseError("archive trop volumineuse une fois décompressée")
    return infos


def _zip_dataset_path(tmp_path: str, content: Source, *, require_gdb: bool = False) -> str:
    """Chemin GDAL d'un zip : racine, ou le dossier `X.gdb` de premier niveau
    (FileGDB, que GDAL n'ouvre pas depuis la racine du zip)."""
    with _binary(content) as f, zipfile.ZipFile(f) as z:
        tops = {n.split("/", 1)[0] for n in z.namelist() if "/" in n}
    gdbs = sorted(t for t in tops if _GDB_DIR_RE.match(t))
    if gdbs:  # ponytail: un seul .gdb par archive (le premier), pas de .gdb imbriqué
        return f"/vsizip/{tmp_path}/{gdbs[0]}"
    if require_gdb:
        raise IngestionParseError("aucun dossier .gdb à la racine de l'archive")
    return f"/vsizip/{tmp_path}"


@contextmanager
def _temp_file(content: Source, suffix: str) -> Iterator[str]:
    """Écrit `content` dans un fichier temporaire portant `suffix` — GDAL
    sélectionne son driver depuis l'extension, d'où le besoin d'un vrai
    fichier nommé.

    `suffix` est validé contre une liste fermée : c'est le point de passage
    UNIQUE du domaine où un suffixe devient un chemin réel, et
    `tempfile.NamedTemporaryFile` ne filtre rien du tout — un suffixe
    contenant « / » écrit hors du répertoire temporaire. Aucun appelant
    actuel ne peut y faire entrer une telle valeur (tous passent un
    littéral), ce garde est là pour que le prochain ne le puisse pas
    silencieusement."""
    if suffix not in _ALLOWED_TEMP_SUFFIXES:
        raise ValueError(f"suffixe de fichier temporaire non autorisé : {suffix!r}")
    _reject_vrt_and_check_signature(content, suffix)
    if isinstance(content, Path):
        # DATA-17 : fichier déjà sur disque — lien symbolique portant le suffixe, sans copie.
        with tempfile.TemporaryDirectory(prefix="gs-ingest-link-") as d:
            link = Path(d) / f"source{suffix}"
            link.symlink_to(content.resolve())
            yield str(link)
        return
    with tempfile.NamedTemporaryFile(suffix=suffix) as tmp:
        tmp.write(content)
        tmp.flush()
        yield tmp.name
