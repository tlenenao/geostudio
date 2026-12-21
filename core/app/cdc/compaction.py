# SPDX-License-Identifier: Apache-2.0
"""Compaction périodique du change-log GeoParquet CDC (SP-11b) : fusionne
les petits fichiers d'une même partition tenant_id=/collection_id=/dt= en
un seul, SANS jamais changer la sémantique de change-log — toujours
append-only en sortie, aucune déduplication ni suppression de tombstone à
l'écriture (cf. spec §Architecture, "approche A"). La réduction à l'état
courant reste entièrement à la charge du lecteur (app.analytics).

Sûreté à l'interruption : le fichier fusionné est TOUJOURS écrit d'abord, puis
ses entrées sont inscrites à la corbeille (`cdc-trash/`) et effacées au premier
cycle après `TRASH_GRACE_SECONDS` (DATA-10 : un lecteur qui a listé la partition
avant la fusion ne lit jamais un fichier disparu). Un crash entre les deux, ou
la grâce elle-même, laisse des doublons inoffensifs (le lecteur réduit par
(pk, max(_lsn), _seq)), jamais de perte ni de suppression partielle
dangereuse — aucun verrou ni coordination avec le worker CDC nécessaire."""

import json
import logging
import re
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from io import BytesIO

import geopandas as gpd
import pandas as pd

from app.cdc import storage
from app.ingestion.storage import download_object

logger = logging.getLogger(__name__)

CDC_PREFIX = "cdc/"
DEFAULT_SIZE_THRESHOLD_BYTES = 32 * 1024 * 1024

# DATA-10 : les entrées fusionnées ne sont effacées qu'après une grâce, pour qu'un lecteur
# qui a listé la partition avant la fusion ne lise jamais un fichier disparu. Hors de `cdc/` :
# jamais listé comme partition. Tant qu'elles sont en grâce, ces entrées sont exclues de la
# compaction (sinon chaque cycle les refusionnerait). ponytail: grâce fixe, 4x le lecteur le
# plus long (snapshot, 900 s) ; un run plus long est couvert par retry_on_vanished_file (une
# relecture), un vrai instantané = DuckLake (post-1.0).
TRASH_PREFIX = "cdc-trash/"
TRASH_GRACE_SECONDS = 3600
UNREADABLE_PREFIX = f"{TRASH_PREFIX}unreadable/"
# Suivi revue t4 : un manifeste dont la lecture S3 échoue plus de 24 h (âge lu dans son nom,
# sans GET) est mis de côté, sinon la compaction serait sautée à vie. Ses entrées restent alors
# en place : refusionnées plus tard, elles ne font que des doublons inoffensifs.
UNREAD_GIVE_UP_SECONDS = 24 * 3600

_PARTITION_RE = re.compile(r"^cdc/tenant_id=[^/]+/collection_id=[^/]+/dt=[^/]+/")


@dataclass
class CompactionReport:
    partitions_scanned: int
    partitions_compacted: int
    files_removed: int
    partitions_failed: int = 0
    files_purged: int = 0


def group_by_partition(objects: list[dict]) -> dict[str, list[dict]]:
    groups: dict[str, list[dict]] = {}
    for obj in objects:
        m = _PARTITION_RE.match(obj["key"])
        if m is None:
            continue
        groups.setdefault(m.group(0), []).append(obj)
    return groups


def select_files_to_merge(files: list[dict], *, size_threshold_bytes: int) -> list[dict]:
    """P25.03 : fusion par niveaux. Seuls les fichiers de moins de la moitié du
    seuil sont éligibles (un fichier proche du seuil n'est jamais réécrit), et
    un lot ne dépasse jamais le seuil en octets (plafond mémoire par fusion)."""
    eligible = sorted(
        (f for f in files if f["size"] < size_threshold_bytes // 2), key=lambda f: f["size"]
    )
    batch: list[dict] = []
    total = 0
    for f in eligible:
        if total + f["size"] > size_threshold_bytes:
            break
        batch.append(f)
        total += f["size"]
    return batch if len(batch) > 1 else []


def list_recent_partition_objects(client, *, bucket: str, recent_days: int) -> list[dict]:
    """P25.03 : ne liste que les partitions dt= récentes (les anciennes ne
    reçoivent plus d'écritures) au lieu de tous les objets du lac."""
    cutoff = (datetime.now(UTC) - timedelta(days=recent_days)).date().isoformat()
    objects: list[dict] = []
    for tenant in storage.list_prefixes(client, bucket=bucket, prefix=CDC_PREFIX):
        for coll in storage.list_prefixes(client, bucket=bucket, prefix=tenant):
            for part in storage.list_prefixes(client, bucket=bucket, prefix=coll):
                if "/dt=" not in part:  # snapshot/ (REV-280a) : jamais compacté
                    continue
                if part.rstrip("/").rsplit("=", 1)[-1] >= cutoff:
                    objects += storage.list_objects(client, bucket=bucket, prefix=part)
    return objects


def _trash(client, *, bucket: str, keys: list[str]) -> None:
    name = f"{TRASH_PREFIX}{int(time.time())}-{uuid.uuid4().hex}.json"
    storage.upload_bytes(client, bucket=bucket, key=name, data=json.dumps({"keys": keys}).encode())


class TrashManifestUnread(Exception):
    """Lecture S3 d'un manifeste de corbeille en échec : ses clés en grâce sont inconnues.
    `removed` : entrées effacées par la purge avant de lever."""

    def __init__(self, key: str, removed: int) -> None:
        super().__init__(key)
        self.removed = removed


def purge_trash(
    client,
    *,
    bucket: str,
    now: float,
    grace_seconds: int = TRASH_GRACE_SECONDS,
    pending: set[str] | None = None,
) -> int:
    """Efface les entrées des manifestes plus vieux que la grâce, puis le manifeste
    (dans cet ordre : un crash entre les deux rejoue la purge au cycle suivant). Les
    entrées encore en corbeille (grâce, ou effacement refusé) sont ajoutées à `pending` ;
    un manifeste illisible en S3 lève alors TrashManifestUnread (`pending` incomplet), après
    avoir purgé les autres."""
    removed = 0
    unread: str | None = None
    for obj in storage.list_objects(client, bucket=bucket, prefix=TRASH_PREFIX):
        name = obj["key"][len(TRASH_PREFIX) :]
        stamp = name.split("-", 1)[0]
        if not stamp.isdigit():  # UNREADABLE_PREFIX, ou objet étranger
            continue
        try:
            raw = download_object(client, bucket=bucket, key=obj["key"])
        except Exception as exc:
            # L'âge testé est celui du manifeste (son horodatage), pas la durée de l'échec de
            # lecture ; les doublons éventuels sont dédoublonnés par PK et `_lsn`.
            if int(stamp) <= now - UNREAD_GIVE_UP_SECONDS:
                logger.error(
                    "compaction: manifeste %s non lu depuis plus de 24 h, mis de côté (%r)",
                    obj["key"],
                    exc,
                )
                marker = json.dumps({"unread": obj["key"], "error": repr(exc)}).encode()
                storage.upload_bytes(
                    client, bucket=bucket, key=f"{UNREADABLE_PREFIX}{name}", data=marker
                )
                storage.delete_objects(client, bucket=bucket, keys=[obj["key"]])
                continue
            # Lecture S3 en échec (transitoire) : rejouée au cycle suivant.
            logger.exception("compaction: manifeste %s non lu", obj["key"])
            unread = obj["key"]
            continue
        try:
            keys = json.loads(raw)["keys"]
            if not isinstance(keys, list) or not all(isinstance(k, str) for k in keys):
                raise TypeError("keys n'est pas une liste de clés")
        except (ValueError, KeyError, TypeError):
            # Journalisé une seule fois : mis de côté, plus jamais relu.
            logger.error("compaction: manifeste %s illisible, déplacé", obj["key"])
            storage.upload_bytes(client, bucket=bucket, key=f"{UNREADABLE_PREFIX}{name}", data=raw)
            storage.delete_objects(client, bucket=bucket, keys=[obj["key"]])
            continue
        if int(stamp) > now - grace_seconds:
            if pending is not None:
                pending.update(keys)
            continue
        failed = storage.delete_objects(client, bucket=bucket, keys=keys)
        removed += len(keys) - len(failed)
        if failed:
            # Effacement partiel : le manifeste garde les clés restantes (même nom, même
            # horodatage), rejouées au cycle suivant.
            logger.warning("compaction: %s entrées non effacées (%s)", len(failed), obj["key"])
            storage.upload_bytes(
                client, bucket=bucket, key=obj["key"], data=json.dumps({"keys": failed}).encode()
            )
            if pending is not None:
                pending.update(failed)
            continue
        storage.delete_objects(client, bucket=bucket, keys=[obj["key"]])
    if unread is not None and pending is not None:
        raise TrashManifestUnread(unread, removed)
    return removed


def merge_geoparquet(byte_blobs: list[bytes]) -> bytes:
    frames = [gpd.read_parquet(BytesIO(b)) for b in byte_blobs]
    merged = gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), crs=frames[0].crs)
    # REV-308 : un fragment tout-NULL (float64/NaN) mêlé à un fragment entier
    # ferait redevenir la colonne double ; elle reste Int64 si un fragment
    # l'était et que les valeurs présentes sont entières.
    for col in merged.columns:
        if merged[col].dtype in ("float64", "object") and any(
            pd.api.types.is_integer_dtype(f[col].dtype) for f in frames if col in f
        ):
            vals = merged[col].dropna()
            if vals.map(lambda v: float(v).is_integer()).all():
                merged[col] = merged[col].astype("Int64")
    buf = BytesIO()
    merged.to_parquet(buf)
    return buf.getvalue()


def compact_partition(
    client,
    *,
    bucket: str,
    partition_prefix: str,
    files: list[dict],
    size_threshold_bytes: int,
) -> int:
    removed = 0
    files = list(files)
    while to_merge := select_files_to_merge(files, size_threshold_bytes=size_threshold_bytes):
        blobs = [download_object(client, bucket=bucket, key=f["key"]) for f in to_merge]
        merged_bytes = merge_geoparquet(blobs)
        new_key = f"{partition_prefix}part-{uuid.uuid4().hex}.parquet"
        # Écriture AVANT mise à la corbeille, jamais l'inverse (cf. docstring module).
        storage.upload_bytes(client, bucket=bucket, key=new_key, data=merged_bytes)
        _trash(client, bucket=bucket, keys=[f["key"] for f in to_merge])
        merged_keys = {f["key"] for f in to_merge}
        files = [f for f in files if f["key"] not in merged_keys]
        files.append({"key": new_key, "size": len(merged_bytes)})
        removed += len(to_merge)
    return removed


def run_compaction_cycle(
    client,
    *,
    bucket: str,
    size_threshold_bytes: int = DEFAULT_SIZE_THRESHOLD_BYTES,
    recent_days: int | None = None,
) -> CompactionReport:
    in_trash: set[str] = set()
    try:
        files_purged = purge_trash(client, bucket=bucket, now=time.time(), pending=in_trash)
    except TrashManifestUnread as exc:
        # Suivi revue t3 : sans ses clés, compacter refusionnerait des entrées en corbeille.
        logger.warning("compaction: cycle sauté, manifeste de corbeille non lu")
        return CompactionReport(
            partitions_scanned=0, partitions_compacted=0, files_removed=0, files_purged=exc.removed
        )
    if recent_days is None:
        objects = storage.list_objects(client, bucket=bucket, prefix=CDC_PREFIX)
    else:
        objects = list_recent_partition_objects(client, bucket=bucket, recent_days=recent_days)
    # Suivi revue t2 : une entrée déjà à la corbeille n'est jamais refusionnée.
    objects = [o for o in objects if o["key"] not in in_trash]
    groups = group_by_partition(objects)
    partitions_compacted = 0
    partitions_failed = 0
    files_removed = 0
    for partition_prefix, files in groups.items():
        try:
            merged_count = compact_partition(
                client,
                bucket=bucket,
                partition_prefix=partition_prefix,
                files=files,
                size_threshold_bytes=size_threshold_bytes,
            )
        except Exception:
            # Isolation par partition (REV-025) : une partition trop
            # fragmentée ou corrompue ne doit jamais bloquer la compaction
            # des autres tenants/collections pour tout le cycle.
            partitions_failed += 1
            logger.exception(
                "compaction cycle: échec de la compaction de la partition %s, ignorée",
                partition_prefix,
            )
            continue
        if merged_count:
            partitions_compacted += 1
            files_removed += merged_count
    return CompactionReport(
        partitions_scanned=len(groups),
        partitions_compacted=partitions_compacted,
        files_removed=files_removed,
        partitions_failed=partitions_failed,
        files_purged=files_purged,
    )
